git fetch origin
git checkout origin/main -- configuration.txt
python3 create_photo_albums.py
scp /Users/michaellau/python2026/photoInformation/phto_album_html/*.html fastsnow@fastsnowboarder.com:/home2/fastsnow/public_html/photo_albums/