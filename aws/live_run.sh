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
if [ -n "${AUTO:-}" ]; then
  v="$HOME/.auralis-rec"; py=""
  for c in python3 "$v/bin/python" ; do "$c" -c "import playwright.sync_api" 2>/dev/null && { py="$c"; break; }; done
  if [ -z "$py" ]; then
    echo "Getting the recorder (about a minute)..."
    for c in python3.13 python3.12 python3.11 python3 /usr/bin/python3; do
      command -v "$c" >/dev/null || continue
      rm -rf "$v"; "$c" -m venv "$v" >/dev/null 2>&1 && "$v/bin/pip" install -q --only-binary :all: playwright >/dev/null 2>&1 && "$v/bin/python" -c "import playwright.sync_api" 2>/dev/null && { py="$v/bin/python"; break; }
    done
  fi
  [ -n "$py" ] || { echo "STOP: the recorder could not be installed. Tell Claude."; exit 1; }
  [ -n "${AURALIS_TEST_BROWSER:-}" ] || "$py" -m playwright install ffmpeg >/dev/null 2>&1
  mkdir -p "$HOME/Downloads"; "$py" -u "$d/scripts/live_native.py" "$e" "$HOME/Downloads"
elif [ -n "${NATIVE:-}" ]; then python3 -u "$d/scripts/live_native.py" "$e"
elif [ -n "${TYPE_IT:-}" ]; then python3 -u "$d/scripts/live_connect_unomi.py" "$e" --type
else python3 -u "$d/scripts/live_journeys.py" "$e"; fi
command -v pbcopy >/dev/null && pbcopy < "$e" && echo ">>> Copied. Go to Claude and press Command+V."
