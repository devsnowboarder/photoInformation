cat << 'EOF' > /Users/michaellau/python2026/photoInformation/localCopyHTML.sh
#!/bin/bash
set -euo pipefail

# Configuration
PROJECT_DIR="/Users/michaellau/python2026/photoInformation"
VENV_PYTHON="$PROJECT_DIR/.venv/bin/python"
LOCAL_HTML_DIR="$PROJECT_DIR/photo_album_html"
REMOTE_USER="fastsnow"
REMOTE_HOST="fastsnowboarder.com"
REMOTE_DIR="~/public_html/photo_albums/lto/"

# 1. Verify project directory and virtual environment
cd "$PROJECT_DIR"

if [ ! -x "$VENV_PYTHON" ]; then
    echo "Error: Virtual environment Python not found at $VENV_PYTHON"
    exit 1
fi

# 2. Run the local photo processing and HTML generation script
echo "=== Starting local_create_photo.py ==="
"$VENV_PYTHON" local_create_photo.py

# 3. Verify HTML files exist before syncing
if ! compgen -G "$LOCAL_HTML_DIR/*.html" > /dev/null; then
    echo "Error: No .html files found in $LOCAL_HTML_DIR"
    exit 1
fi

# 4. Sync generated HTML files to fastsnowboarder.com
echo "=== Syncing HTML albums to ${REMOTE_HOST}:${REMOTE_DIR} ==="
rsync -avz --progress \
    --chmod=Du=rwx,Dg=rx,Do=rx,Fu=rw,Fg=r,Fo=r \
    "$LOCAL_HTML_DIR/"*.html \
    "${REMOTE_USER}@${REMOTE_HOST}:${REMOTE_DIR}"

echo "=== Sync complete! ==="
EOF