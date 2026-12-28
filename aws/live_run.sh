#!/usr/bin/env bash
# Downloads this repository at one fixed version and starts the live run on a Mac.
set -u
[ -n "${AWS_SESSION_TOKEN:-}" ] || { echo "STOP: paste the 4 export lines from the workshop page first, then run this again."; exit 1; }
[ -d "$HOME/.auralis-aws/cli/aws-cli.pkg/Payload/aws-cli" ] && export PATH="$PATH:$HOME/.auralis-aws/cli/aws-cli.pkg/Payload/aws-cli"
export AWS_PAGER="" no_proxy=127.0.0.1 NO_PROXY=127.0.0.1
d="$HOME/.auralis-run/$REF"; mkdir -p "$d"
curl -fsSL "https://codeload.github.com/Dharamdeep/auralis-enterprise/tar.gz/$REF" | tar -xz -C "$d" --strip-components=1 || { echo "STOP: download failed"; exit 1; }
e="$HOME/.auralis-run/evidence-$(date +%H%M%S).json"
echo "AURALIS LIVE RUN - please leave this window open."
if [ -n "${NATIVE:-}" ]; then python3 -u "$d/scripts/live_native.py" "$e"
elif [ -n "${TYPE_IT:-}" ]; then python3 -u "$d/scripts/live_connect_unomi.py" "$e" --type
else python3 -u "$d/scripts/live_journeys.py" "$e"; fi
command -v pbcopy >/dev/null && pbcopy < "$e" && echo ">>> Copied. Go to Claude and press Command+V."
