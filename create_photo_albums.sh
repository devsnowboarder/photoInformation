#!/bin/bash
set -e

# Always move into the directory where this .sh file lives
cd "$(dirname "$0")"

# Sync the latest configuration.txt from GitHub
git fetch origin
git checkout origin/main -- configuration.txt

# Locate Ollama and start the background server if it isn't running
OLLAMA_BIN=$(command -v ollama || ls /opt/homebrew/bin/ollama /usr/local/bin/ollama /Applications/Ollama.app/Contents/Resources/ollama 2>/dev/null | head -n 1)
if [ -n "$OLLAMA_BIN" ]; then
    if ! curl -s http://127.0.0.1:11434/api/tags > /dev/null; then
        nohup "$OLLAMA_BIN" serve > /tmp/ollama.log 2>&1 &
        sleep 3
    fi

    # Automatically pull the llava vision model if it is missing on this Mac
    if ! curl -s http://127.0.0.1:11434/api/tags | grep -q '"llava'; then
        "$OLLAMA_BIN" pull llava
    fi
fi

# Locate an existing .venv (current folder or parent folder), or create one
if [ -f ".venv/bin/python" ]; then
    VENV_DIR=".venv"
elif [ -f "../.venv/bin/python" ]; then
    VENV_DIR="../.venv"
else
    VENV_DIR=".venv"
    python3 -m venv "$VENV_DIR"
fi

# Upgrade pip and install dependencies from requirements.txt
"$VENV_DIR/bin/python" -m pip install --upgrade pip
if [ -f "requirements.txt" ]; then
    "$VENV_DIR/bin/pip" install -r requirements.txt
else
    "$VENV_DIR/bin/pip" install ollama pymysql pillow pillow-heif
fi

# Run the photo album generator script
"$VENV_DIR/bin/python" create_photo_albums.py

# Upload generated HTML files to fastsnowboarder.com
rsync -avz ./phto_album_html/*.html fastsnow@fastsnowboarder.com:/home2/fastsnow/public_html/photo_albums/
