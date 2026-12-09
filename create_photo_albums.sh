#!/bin/bash
set -e
cd "$(dirname "$0")"
git fetch origin
git checkout origin/main -- configuration.txt
/Users/michaellau/photoinformation/.venv/bin/python create_photo_albums.py
scp ./phto_album_html/*.html fastsnowboarder.com:/your/remote/path/