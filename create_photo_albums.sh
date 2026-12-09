#!/bin/bash
set -e

# Always move into the directory where this .sh file lives
cd "$(dirname "$0")"

# Sync the latest configuration.txt from GitHub
git fetch origin
git checkout origin/main -- configuration.txt

# Locate an existing .venv (current folder or parent folder), or create one
if [ -f ".venv/bin/python" ]; then
    VENV_DIR=".venv"
elif [ -f "../.venv/bin/python" ]; then
    VENV_DIR="../.venv"
else
    VENV_DIR=".venv"
    python3 -m venv "$VENV_DIR"
fi

# Install or verify required packages inside the .venv
if [ -f "requirements.txt" ]; then
    "$VENV_DIR/bin/pip" install -q -r requirements.txt
else
    "$VENV_DIR/bin/pip" install -q ollama pymysql pillow pillow-heif
fi

# Run the script using the .venv Python interpreter
"$VENV_DIR/bin/python" create_photo_albums.py

# Upload generated HTML files using a relative path
scp ./phto_album_html/*.html fastsnow@fastsnowboarder.com:~/public_html/
