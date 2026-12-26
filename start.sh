#!/usr/bin/env bash
# start.sh - run the tutor on Mac or Linux and (optionally) put it on the internet.
# The Windows version is start.bat.
#
#   ./start.sh            app + public link via Cloudflare quick tunnel
#   ./start.sh --local    app on this computer only (http://localhost:8501)
#
# Ctrl+C stops everything. The computer stays awake while this runs.

set -euo pipefail
cd "$(dirname "$0")"
MODE="${1:-public}"
mkdir -p data bin

# ---- 1. settings from .env --------------------------------------------------
if [[ -f .env ]]; then chmod 600 .env; set -a; source .env; set +a; fi
chmod 700 data
NUM_WORKERS="${NUM_WORKERS:-1}"
export NUM_WORKERS
if [[ "$MODE" != "--local" ]]; then
  # Never open a public link with missing, default, short or shared passwords
  export PUBLIC_MODE=1
  bad=""
  for name in APP_PASSWORD ADMIN_PASSWORD; do
    val="${!name:-}"
    if [[ -z "$val" || "$val" == change-me* ]]; then bad="$name is not set"; break; fi
    if (( ${#val} < 10 )); then bad="$name is too short (use at least 10 characters)"; break; fi
  done
  [[ -z "$bad" && "$APP_PASSWORD" == "$ADMIN_PASSWORD" ]] && bad="the two passwords are the same"
  if [[ -n "$bad" ]]; then
    echo "❌ Not opening a public link: $bad."
    echo "   Edit .env (cp .env.example .env if it doesn't exist), then run this again."
    exit 1
  fi
fi

# ---- 2. Python environment --------------------------------------------------
if [[ -z "${VIRTUAL_ENV:-}" ]]; then
  [[ -f venv/bin/activate ]] || { echo "❌ venv not found. See README setup."; exit 1; }
  source venv/bin/activate
fi

# ---- 3. Ollama ---------------------------------------------------------------
ollama_up() { curl -s -m 2 http://127.0.0.1:11434/api/version > /dev/null; }
if [[ "$NUM_WORKERS" -gt 1 && "$(uname)" == "Darwin" ]]; then
  # The Ollama app reads OLLAMA_NUM_PARALLEL from launchctl; restart it to apply.
  if [[ "$(launchctl getenv OLLAMA_NUM_PARALLEL || true)" != "$NUM_WORKERS" ]]; then
    echo "⚙️  Setting Ollama to answer $NUM_WORKERS questions at once (restarting Ollama)..."
    launchctl setenv OLLAMA_NUM_PARALLEL "$NUM_WORKERS"
    osascript -e 'quit app "Ollama"' 2>/dev/null || true
    sleep 3
  fi
fi
if ! ollama_up; then
  echo "🦙 Starting Ollama..."
  if [[ "$(uname)" == "Darwin" ]]; then open -a Ollama; else (ollama serve > data/ollama.log 2>&1 &); fi
  for _ in $(seq 1 30); do ollama_up && break; sleep 1; done
  ollama_up || { echo "❌ Ollama didn't start. Open the Ollama app and try again."; exit 1; }
fi
echo "✅ Ollama is running"

# ---- 4. Streamlit -----------------------------------------------------------
PIDS=()
cleanup() {
  trap - EXIT INT TERM
  echo; echo "🛑 Stopping..."
  for p in "${PIDS[@]}"; do kill "$p" 2>/dev/null || true; done
  rm -f data/public_url.txt
}
trap cleanup EXIT
trap "exit 130" INT TERM

streamlit run server.py > data/streamlit.log 2>&1 &
PIDS+=($!)
APP_PID=$!
for _ in $(seq 1 60); do curl -s -m 2 http://127.0.0.1:8501/_stcore/health > /dev/null && break; sleep 1; done
curl -s -m 2 http://127.0.0.1:8501/_stcore/health > /dev/null || { echo "❌ App didn't start - see data/streamlit.log"; exit 1; }
echo "✅ App running at http://localhost:8501   (admin: http://localhost:8501/admin)"

# Keep the computer awake (display may sleep) for as long as the app runs
if command -v caffeinate > /dev/null; then
  caffeinate -ims -w "$APP_PID" &
  PIDS+=($!)
  echo "☕ This computer will stay awake while the tutor runs (keep it plugged in)"
fi

if [[ "$MODE" == "--local" ]]; then
  echo "Press Ctrl+C to stop."
  wait "$APP_PID"
  exit 0
fi

# ---- 5. Cloudflare quick tunnel (public link, no account needed) -------------
if [[ ! -x bin/cloudflared ]]; then
  OS=$(uname | tr '[:upper:]' '[:lower:]')
  ARCH=$(uname -m); [[ "$ARCH" == "x86_64" ]] && ARCH=amd64; [[ "$ARCH" == "aarch64" ]] && ARCH=arm64
  echo "⬇️  Downloading cloudflared ($OS-$ARCH)..."
  if [[ "$OS" == "darwin" ]]; then
    curl -sL "https://github.com/cloudflare/cloudflared/releases/latest/download/cloudflared-darwin-$ARCH.tgz" | tar -xz -C bin
  else
    curl -sL -o bin/cloudflared "https://github.com/cloudflare/cloudflared/releases/latest/download/cloudflared-linux-$ARCH"
  fi
  chmod +x bin/cloudflared
fi

bin/cloudflared tunnel --no-autoupdate --url http://127.0.0.1:8501 > data/tunnel.log 2>&1 &
PIDS+=($!)
URL=""
for _ in $(seq 1 40); do
  URL=$(grep -o 'https://[a-z0-9-]*\.trycloudflare\.com' data/tunnel.log | head -1 || true)
  [[ -n "$URL" ]] && break
  sleep 1
done
if [[ -z "$URL" ]]; then
  echo "❌ Tunnel didn't come up - see data/tunnel.log. The app still works locally."
  wait "$APP_PID"; exit 1
fi
echo "$URL" > data/public_url.txt
echo
echo "🌍 Public link:   $URL"
echo "📱 Kill switch:   $URL/admin   (open this on your phone)"
echo
echo "The link changes every time you run start.sh. Press Ctrl+C to stop."
wait "$APP_PID"
