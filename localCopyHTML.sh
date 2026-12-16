#!/usr/bin/env bash
set -euo pipefail

PROJECT_DIR="/Users/michaellau/python2026/photoInformation"
VENV_PYTHON="/Users/michaellau/python2026/.venv/bin/python"
HTML_DIR="${PROJECT_DIR}/phto_album_html"

cd "${PROJECT_DIR}"
"${VENV_PYTHON}" local_create_photo.py

cd "${HTML_DIR}"
scp *.html fastsnow@fastsnowboarder.com:~/public_html/photo_albums/lto/