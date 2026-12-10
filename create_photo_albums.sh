#!/bin/bash
set -euo pipefail

# Resolve the directory where this script lives (works in both Jenkins & local runs)
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$SCRIPT_DIR"

echo "=== 0. Syncing Latest Code & configuration.txt from GitHub ==="
if [ -d "$SCRIPT_DIR/.git" ]; then
    # Fetch latest remote commits
    git fetch origin main
    # Update specifically configuration.txt (or use 'git pull --ff-only origin main' to update the entire repo)
    if git cat-file -e origin/main:configuration.txt 2>/dev/null; then
        echo "Pulling latest configuration.txt from GitHub (origin/main)..."
        git checkout origin/main -- configuration.txt
    else
        echo "configuration.txt not found on origin/main; checking local fallback..."
    fi
fi

# Fallback: copy local configuration.txt if stored outside git workspace and not pulled from GitHub
if [ ! -f "$SCRIPT_DIR/configuration.txt" ] && [ -f "$HOME/.config/photoInformation/configuration.txt" ]; then
    echo "Copying fallback configuration.txt from ~/.config/photoInformation/..."
    cp -f "$HOME/.config/photoInformation/configuration.txt" "$SCRIPT_DIR/configuration.txt"
fi

# Verify configuration.txt exists before proceeding
if [ ! -f "$SCRIPT_DIR/configuration.txt" ]; then
    echo "Error: configuration.txt not found in GitHub or $HOME/.config/photoInformation/"
    exit 1
fi

echo "=== 1. Setting up Python Virtual Environment ==="
# Prefer Homebrew Python 3.12+ if available, otherwise fallback to system python3
PYTHON_BIN="$(command -v python3)"
for candidate in /opt/homebrew/bin/python3.14 /opt/homebrew/bin/python3.13 /opt/homebrew/bin/python3.12 /opt/homebrew/bin/python3; do
    if [ -x "$candidate" ]; then
        PYTHON_BIN="$candidate"
        break
    fi
done

if [ -d "$SCRIPT_DIR/.venv" ]; then
    VENV_DIR="$SCRIPT_DIR/.venv"
elif [ -d "$SCRIPT_DIR/venv" ]; then
    VENV_DIR="$SCRIPT_DIR/venv"
else
    VENV_DIR="$SCRIPT_DIR/.venv"
    echo "Creating virtual environment at $VENV_DIR using $PYTHON_BIN..."
    "$PYTHON_BIN" -m venv "$VENV_DIR"
fi

# Activate virtual environment
source "$VENV_DIR/bin/activate"

echo "=== 2. Installing / Verifying Dependencies ==="
pip install --upgrade pip --quiet
if [ -f "$SCRIPT_DIR/requirements.txt" ]; then
    pip install -r "$SCRIPT_DIR/requirements.txt" --quiet
fi
# Ensure core packages exist even if requirements.txt is incomplete
pip install ollama pymysql pillow pillow-heif --quiet

echo "=== 3. Checking Local Ollama Service & Model ==="
export PATH="/opt/homebrew/bin:/usr/local/bin:$PATH"
OLLAMA_STARTED_BY_JOB=0

cleanup() {
    if [ "$OLLAMA_STARTED_BY_JOB" -eq 1 ] && [ -n "${OLLAMA_PID:-}" ]; then
        echo "Stopping job-scoped Ollama server (PID: $OLLAMA_PID)..."
        kill "$OLLAMA_PID" 2>/dev/null || true
    fi
}
trap cleanup EXIT

if ! curl -sf http://127.0.0.1:11434/api/tags >/dev/null 2>&1; then
    echo "Ollama server not running. Starting temporary Ollama instance..."
    ollama serve >/tmp/ollama_jenkins.log 2>&1 &
    OLLAMA_PID=$!
    OLLAMA_STARTED_BY_JOB=1
    sleep 5
fi

# Verify llava model is pulled
if ! ollama list | grep -q "^llava"; then
    echo "Pulling llava model..."
    ollama pull llava
fi

echo "=== 4. Running Photo Album Pipeline ==="
if [ -f "$SCRIPT_DIR/describe_photo.py" ]; then
    echo "Running describe_photo.py..."
    python "$SCRIPT_DIR/describe_photo.py"
fi

echo "Running create_photo_albums.py..."
python "$SCRIPT_DIR/create_photo_albums.py"

echo "=== 5. Deploying Generated Albums to fastsnowboarder.com ==="
# Update LOCAL_OUTPUT_DIR and REMOTE_DEST_DIR to match your exact output and cPanel paths
LOCAL_OUTPUT_DIR="$SCRIPT_DIR/albums/"
REMOTE_DEST_DIR="fastsnow@fastsnowboarder.com:~/public_html/photo_albums/"

if [ -d "$LOCAL_OUTPUT_DIR" ]; then
    rsync -avz --partial --bwlimit=2000 \
        --exclude='*.HEIC' --exclude='*.heic' --exclude='*.MOV' --exclude='*.mov' \
        -e "ssh -o ServerAliveInterval=15 -o ServerAliveCountMax=4 -o ConnectTimeout=30 -o BatchMode=yes" \
        "$LOCAL_OUTPUT_DIR" "$REMOTE_DEST_DIR"
else
    echo "Warning: Output directory $LOCAL_OUTPUT_DIR not found; skipping rsync."
fi

echo "=== Build & Deployment Complete ==="
