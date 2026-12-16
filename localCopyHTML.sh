#!/usr/bin/env bash
set -euo pipefail

PROJECT_DIR="/Users/michaellau/python2026/photoInformation"
VENV_PYTHON="/Users/michaellau/python2026/.venv/bin/python"
HTML_DIR="${PROJECT_DIR}/photo_album_html"

cd "${PROJECT_DIR}"
"${VENV_PYTHON}" local_create_photo.py


if compgen -G "${HTML_DIR}/*.html" >/dev/null; then
    scp "${HTML_DIR}"/*.html fastsnow@fastsnowboarder.com:~/public_html/photo_albums/lto/
    echo "Uploaded HTML albums from ${HTML_DIR}"
else
    echo "No .html files found in ${HTML_DIR}"
    exit 1
fi