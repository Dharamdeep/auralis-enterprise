#!/usr/bin/env bash
# Read-only: workshop status plus the local Unomi bridge code, with secrets masked.
# On a Mac the result is also placed on the clipboard. Nothing is uploaded.
here=$(mktemp -d); out="$here/status.txt"
base="https://raw.githubusercontent.com/Dharamdeep/auralis-enterprise/${REF:-claude/connect-unomi-link}/aws"
curl -fsS "$base/check_workshop.sh" -o "$here/check.sh" || { echo "STOP: download failed"; exit 1; }
[ -d "$HOME/.auralis-aws/cli/aws-cli.pkg/Payload/aws-cli" ] && export PATH="$PATH:$HOME/.auralis-aws/cli/aws-cli.pkg/Payload/aws-cli"
export AWS_DEFAULT_REGION=us-east-1 AWS_PAGER="" AWS_MAX_ATTEMPTS=2
q(){ echo "== $1"; shift; "$@" --cli-connect-timeout 10 --cli-read-timeout 20 2>&1 | cut -c1-260 | head -40; }
echo "Collecting, please wait about a minute..."
{
  bash "$here/check.sh"
  for i in $(aws connect list-instances --query 'InstanceSummaryList[].Id' --output text 2>/dev/null); do
    q "flows in $i" aws connect list-contact-flows --instance-id "$i" --query 'ContactFlowSummaryList[?!starts_with(Name,`Default`) && !starts_with(Name,`Sample`)].[Id,Name,ContactFlowState]' --output text
    q "bots in $i" aws connect list-bots --instance-id "$i" --lex-version V2 --query 'LexBots[].LexV2Bot.AliasArn' --output text
    q "Lambdas in $i" aws connect list-lambda-functions --instance-id "$i" --output text
  done
  echo "== Unomi on this Mac"
  curl -s -o /dev/null -m 5 -w 'http %{http_code}\n' http://127.0.0.1:8181/cxs/cluster
  echo "== bridge processes"
  ps -axo command | grep -E 'bridge\.py|cloudflared|ngrok' | grep -v grep | cut -c1-160
  for d in "$HOME" "$HOME/Downloads" "$HOME/Desktop" "$HOME/Documents"; do
    f="$d/auralis-unomi-live"; [ -d "$f" ] || continue
    echo "== files in $f"; ls -l "$f" | head -30
    [ -f "$f/bridge.py" ] && { echo "== bridge.py"; head -200 "$f/bridge.py"; }
  done
  echo "ALL DONE"
} 2>&1 | sed -E -e 's/[0-9]{12}/ACCOUNT/g' -e 's#https://[A-Za-z0-9.-]*(trycloudflare\.com|ngrok[a-z.-]*)#https://TUNNEL#g' \
  -e 's#(A[SK]IA)[A-Z0-9]+#MASKED#g' -e 's/[A-Za-z0-9_+\/=]{32,}/MASKED/g' \
  -e 's/(([Tt][Oo][Kk][Ee][Nn]|[Ss][Ee][Cc][Rr][Ee][Tt]|[Pp][Aa][Ss][Ss][Ww][Oo][Rr][Dd])[A-Za-z_]*["'"'"']?[ ]*[=:][ ]*)["'"'"'][^"'"'"']*["'"'"']/\1MASKED/g' > "$out"
cat "$out"
if command -v pbcopy >/dev/null; then pbcopy < "$out"; echo; echo ">>> Copied. Go to Claude and press Command+V."; fi
