#!/bin/bash
set -e

cd "$(dirname "$0")"

git fetch origin
git checkout origin/main -- configuration.txt

# Start Ollama if installed and not already running
OLLAMA_BIN=$(command -v ollama || ls /opt/homebrew/bin/ollama /usr/local/bin/ollama 2>/dev/null | head -n 1)
if [ -n "$OLLAMA_BIN" ] && ! curl -s http://127.0.0.1:11434/api/tags > /dev/null; then
    nohup "$OLLAMA_BIN" serve > /tmp/ollama.log 2>&1 &
    sleep 3
fi

if [ -f ".venv/bin/python" ]; then
    VENV_DIR=".venv"
elif [ -f "../.venv/bin/python" ]; then
    VENV_DIR="../.venv"
else
    VENV_DIR=".venv"
    python3 -m venv "$VENV_DIR"
fi

"$VENV_DIR/bin/python" -m pip install --upgrade pip
"$VENV_DIR/bin/pip" install -r requirements.txt

"$VENV_DIR/bin/python" create_photo_albums.py

# Use rsync (or scp -O) to avoid remote shell startup banner errors
rsync -avz ./phto_album_html/*.html fastsnow@fastsnowboarder.com:/home2/fastsnow/public_html/photo_albums/
