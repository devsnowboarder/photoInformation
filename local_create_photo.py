import base64
import hashlib
import html
import io
import json
import re
from datetime import datetime
from pathlib import Path

import ollama
import pymysql
from PIL import Image, ImageOps
from pillow_heif import register_heif_opener

register_heif_opener()  # Required to read Apple .HEIC files

ALLOWED_EXTS = {".heic", ".jpg", ".jpeg"}
EXCLUDED_EXTS = {".mp4", ".m4v", ".dng"}
SCRIPT_DIR = Path(__file__).resolve().parent
CRED_PATH = SCRIPT_DIR / "credential.txt"
CONFIG_PATH = SCRIPT_DIR / "local_configuration.txt"
DEFAULT_OUTPUT_DIR = SCRIPT_DIR / "phto_album_html"


def load_key_value_file(file_path: Path) -> dict[str, str]:
    if not file_path.is_file():
        raise FileNotFoundError(f"Required file not found: {file_path}")
    data: dict[str, str] = {}
    with file_path.open("r", encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            key, val = line.split("=", 1)
            data[key.strip().lower()] = val.strip().strip('"').strip("'")
    return data


def read_album_configs(config_path: Path = CONFIG_PATH) -> list[dict[str, str]]:
    if not config_path.is_file():
        raise FileNotFoundError(f"Required file not found: {config_path}")

    raw_text = config_path.read_text(encoding="utf-8").strip()
    if raw_text.startswith("[") or raw_text.startswith("{"):
        parsed = json.loads(raw_text)
        albums = parsed if isinstance(parsed, list) else [parsed]
    else:
        albums = [load_key_value_file(config_path)]

    validated: list[dict[str, str]] = []
    for idx, entry in enumerate(albums, start=1):
        norm = {k.strip().lower(): str(v).strip() for k, v in entry.items()}
        if "location" not in norm or "photo_album" not in norm:
            raise KeyError(
                f"Album entry #{idx} in configuration.txt must define 'location' and 'photo_album'"
            )

        table_name = norm.get("table_name", "photo_catalog")
        if not re.fullmatch(r"[A-Za-z0-9_]+", table_name):
            raise ValueError(f"Invalid MySQL table_name in entry #{idx}: {table_name}")

        validated.append(
            {
                "location": norm["location"],
                "photo_album": norm["photo_album"],
                "table_name": table_name,
                "report_title": norm.get("report_title", "Photo Catalog Report"),
                "output_dir": norm.get("output_dir", str(DEFAULT_OUTPUT_DIR)),
            }
        )
    return validated


def get_mysql_connection(cred_path: Path = CRED_PATH) -> pymysql.connections.Connection:
    creds = load_key_value_file(cred_path)
    return pymysql.connect(
        host=creds.get("host", "fastsnowboarder.com"),
        port=int(creds.get("port", 3306)),
        user=creds["user"],
        password=creds["password"],
        database=creds["database"],
        charset="utf8mb4",
        autocommit=False,
        connect_timeout=30,
        read_timeout=120,
        write_timeout=120,
    )


def init_album_table(conn: pymysql.connections.Connection, table_name: str) -> None:
    create_sql = f"""
    CREATE TABLE IF NOT EXISTS `{table_name}` (
        id              INT UNSIGNED AUTO_INCREMENT PRIMARY KEY,
        sha256          CHAR(64) NOT NULL,
        visual_hash     CHAR(16) NOT NULL,
        file_name       VARCHAR(255) NOT NULL,
        file_size       BIGINT UNSIGNED DEFAULT NULL,
        source_folder   VARCHAR(500) NOT NULL,
        orientation     ENUM('landscape', 'portrait') NOT NULL,
        description     TEXT NOT NULL,
        tags_json       JSON NOT NULL,
        thumbnail_b64   MEDIUMTEXT NOT NULL,
        full_b64        MEDIUMTEXT NOT NULL,
        scanned_at      DATETIME NOT NULL,
        UNIQUE KEY uq_folder_sha (source_folder(255), sha256),
        INDEX idx_visual_hash (visual_hash),
        INDEX idx_orientation (orientation),
        FULLTEXT INDEX ft_desc (description)
    ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;
    """
    with conn.cursor() as cur:
        cur.execute(create_sql)
        cur.execute(f"SHOW COLUMNS FROM `{table_name}` LIKE 'file_size'")
        if cur.fetchone() is None:
            cur.execute(
                f"ALTER TABLE `{table_name}` ADD COLUMN file_size BIGINT UNSIGNED DEFAULT NULL AFTER file_name"
            )
    conn.commit()


def compute_file_sha256(file_path: Path) -> str:
    hasher = hashlib.sha256()
    with file_path.open("rb") as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b""):
            hasher.update(chunk)
    return hasher.hexdigest()


def compute_visual_fingerprint(img: Image.Image) -> str:
    """Computes a 64-bit difference hash (dHash) to catch duplicate images even if re-saved."""
    gray = img.convert("L").resize((9, 8), Image.Resampling.LANCZOS)
    pixels = list(gray.getdata())
    bits = []
    for row in range(8):
        offset = row * 9
        for col in range(8):
            bits.append("1" if pixels[offset + col] > pixels[offset + col + 1] else "0")
    return f"{int(''.join(bits), 2):016x}"


def _encode_jpeg(img: Image.Image, max_edge: int, quality: int) -> bytes:
    copy_img = img.copy()
    copy_img.thumbnail((max_edge, max_edge), Image.Resampling.LANCZOS)
    buf = io.BytesIO()
    copy_img.save(buf, format="JPEG", quality=quality, optimize=True)
    return buf.getvalue()


def prepare_all_variants(image_path: Path) -> tuple[bytes, bytes, str, str]:
    """Opens and transposes the image ONCE, returning (full_bytes, thumb_bytes, orientation, visual_hash)."""
    with Image.open(image_path) as img:
        img = ImageOps.exif_transpose(img)
        orientation = "portrait" if img.height > img.width else "landscape"
        visual_hash = compute_visual_fingerprint(img)
        rgb_img = img.convert("RGB")

        full_bytes = _encode_jpeg(rgb_img, max_edge=1280, quality=84)
        thumb_edge = 640 if orientation == "portrait" else 480
        thumb_bytes = _encode_jpeg(rgb_img, max_edge=thumb_edge, quality=78)
        return full_bytes, thumb_bytes, orientation, visual_hash


def describe_photo(img_bytes: bytes, model: str = "llava") -> str:
    prompt = (
        "Analyze this photo and return a JSON object with this single key:\n"
        "- description: A single, concise sentence (maximum 20 words, one sentence only) describing the main subject or scene."
    )
    response = ollama.chat(
        model=model,
        messages=[{"role": "user", "content": prompt, "images": [img_bytes]}],
        format="json",
    )
    parsed = json.loads(response["message"]["content"])
    return str(parsed.get("description", "")).strip()


def get_valid_photos(folder: Path) -> list[Path]:
    return sorted(
        f
        for f in folder.iterdir()
        if f.is_file()
        and not f.name.startswith("._")
        and f.suffix.lower() not in EXCLUDED_EXTS
        and f.suffix.lower() in ALLOWED_EXTS
    )


def sync_folder_with_mysql(
    conn: pymysql.connections.Connection,
    folder: Path,
    photo_files: list[Path],
    table_name: str,
    model: str = "llava",
) -> None:
    """Prunes deleted local files and inserts newly discovered photos in a single DB metadata pass."""
    conn.ping(reconnect=True)
    folder_str = str(folder)
    current_names = {f.name for f in photo_files}

    with conn.cursor() as cur:
        cur.execute(
            f"SELECT id, file_name, file_size, sha256, visual_hash FROM `{table_name}` WHERE source_folder = %s",
            (folder_str,),
        )
        db_rows = cur.fetchall()

    to_delete = [
        (row_id, fname) for row_id, fname, _, _, _ in db_rows if fname not in current_names
    ]
    if to_delete:
        with conn.cursor() as cur:
            cur.executemany(
                f"DELETE FROM `{table_name}` WHERE id = %s",
                [(row_id,) for row_id, _ in to_delete],
            )
        conn.commit()
        for _, fname in to_delete:
            print(f"Removed erased file from MySQL: {fname}")
        print(f"Pruned {len(to_delete)} erased photo(s) from {table_name}.\n")
    else:
        print("No deleted local files found in MySQL.")

    active_rows = [r for r in db_rows if r[1] in current_names]
    cached_by_name = {r[1]: (r[0], r[2], r[3]) for r in active_rows}  # name -> (id, size, sha256)
    seen_sha256 = {r[3] for r in active_rows}
    seen_visual_hashes = {r[4] for r in active_rows}

    skipped_dupes = 0
    newly_scanned = 0
    total_files = len(photo_files)
    print(
        f"Found {total_files} .heic/.jpg/.jpeg files ({len(seen_sha256)} already in {table_name})\n"
    )

    insert_sql = f"""
    INSERT INTO `{table_name}` (
        sha256, visual_hash, file_name, file_size, source_folder, orientation,
        description, tags_json, thumbnail_b64, full_b64, scanned_at
    ) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
    """

    for index, file_path in enumerate(photo_files, start=1):
        try:
            current_size = file_path.stat().st_size
            cached_entry = cached_by_name.get(file_path.name)

            # Fast path: matching filename and non-null byte size skips SHA-256 disk read
            if cached_entry and cached_entry[1] is not None and cached_entry[1] == current_size:
                skipped_dupes += 1
                continue

            file_sha256 = compute_file_sha256(file_path)
            if file_sha256 in seen_sha256:
                # Backfill file_size for existing legacy rows so future runs hit the fast path
                if cached_entry and cached_entry[1] is None:
                    with conn.cursor() as cur:
                        cur.execute(
                            f"UPDATE `{table_name}` SET file_size = %s WHERE id = %s",
                            (current_size, cached_entry[0]),
                        )
                    conn.commit()
                skipped_dupes += 1
                continue

            full_bytes, thumb_bytes, orientation, visual_hash = prepare_all_variants(file_path)
            if visual_hash in seen_visual_hashes:
                skipped_dupes += 1
                print(f"[{index}/{total_files}] Skipping visual duplicate: {file_path.name}")
                continue

            print(f"[{index}/{total_files}] Analyzing NEW photo: {file_path.name}...")
            description = describe_photo(full_bytes, model=model)

            conn.ping(reconnect=True)
            with conn.cursor() as cur:
                cur.execute(
                    insert_sql,
                    (
                        file_sha256,
                        visual_hash,
                        file_path.name,
                        current_size,
                        folder_str,
                        orientation,
                        description,
                        "[]",
                        base64.b64encode(thumb_bytes).decode("ascii"),
                        base64.b64encode(full_bytes).decode("ascii"),
                        datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
                    ),
                )
            conn.commit()
            seen_sha256.add(file_sha256)
            seen_visual_hashes.add(visual_hash)
            newly_scanned += 1
            print(f"  Inserted into MySQL -> {description}")
        except Exception as e:
            conn.rollback()
            print(f"Failed on {file_path.name}: {e}")

    print(
        f"\nMySQL sync complete: {newly_scanned} new inserted, {skipped_dupes} cached/duplicates skipped."
    )


def _build_card_html(
    file_name: str, orientation: str, description: str, thumb_b64: str, full_b64: str
) -> str:
    fname = html.escape(file_name or "")
    desc = html.escape(description or "")
    card_class = "card card-portrait" if orientation == "portrait" else "card card-landscape"
    search_blob = html.escape(f"{fname} {desc}".lower())

    return f"""
        <article class="{card_class}" data-search="{search_blob}">
            <div class="thumb-wrap" onclick="openLightbox(this)"
                 data-full="data:image/jpeg;base64,{full_b64}"
                 data-name="{fname}"
                 data-desc="{desc}">
                <img src="data:image/jpeg;base64,{thumb_b64}" alt="{fname}" loading="lazy">
            </div>
            <div class="card-body">
                <div class="filename">{fname}</div>
                <p class="desc">{desc}</p>
            </div>
        </article>
    """


def export_html_from_mysql(
    conn: pymysql.connections.Connection,
    output_path: Path,
    source_folder: Path,
    table_name: str,
    report_title: str,
) -> None:
    """Streams rows from MySQL and separates landscape/portrait cards with minimal memory overhead."""
    conn.ping(reconnect=True)
    safe_title = html.escape(report_title)

    landscape_cards: list[str] = []
    portrait_cards: list[str] = []

    with conn.cursor() as cur:
        cur.execute(
            f"""
            SELECT file_name, orientation, description, thumbnail_b64, full_b64
            FROM `{table_name}`
            WHERE source_folder = %s
            ORDER BY file_name ASC
            """,
            (str(source_folder),),
        )
        while True:
            row = cur.fetchone()
            if row is None:
                break
            card = _build_card_html(*row)
            if row[1] == "portrait":
                portrait_cards.append(card)
            else:
                landscape_cards.append(card)

    output_path.parent.mkdir(parents=True, exist_ok=True)
    with output_path.open("w", encoding="utf-8") as out:
        out.write(
            f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1.0">
<title>{safe_title}</title>
<style>
    :root {{ --bg: #276FF5; --card: #ffffff; --text: #0f172a; --muted: #475569; --accent: #1d4ed8; --pic-border: #F58B27; --body-border: #EC3286; --border: rgba(255, 255, 255, 0.35); }}
    * {{ box-sizing: border-box; }}
    body {{ margin: 0; font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif; background: var(--bg); color: var(--text); padding: 24px; }}
    header {{ max-width: 1400px; margin: 0 auto 28px; display: flex; flex-direction: column; align-items: center; text-align: center; gap: 16px; border-bottom: 1px solid var(--border); padding-bottom: 20px; }}
    h1 {{ margin: 0; font-size: 4.5rem; line-height: 1.1; color: #ffffff; text-align: center; }}
    input[type="search"] {{ padding: 10px 14px; border-radius: 8px; border: 1px solid var(--border); background: var(--card); color: var(--text); width: 320px; max-width: 100%; font-size: 0.95rem; }}
    .gallery-section {{ max-width: 1400px; margin: 0 auto 40px; }}
    .grid {{ display: flex; flex-wrap: wrap; justify-content: center; align-items: stretch; gap: 20px; }}
    .card {{ width: 320px; background: var(--card); border: none; border-radius: 12px; overflow: hidden; display: flex; flex-direction: column; box-shadow: 0 6px 18px rgba(15, 23, 42, 0.22); }}
    .thumb-wrap {{ width: 100%; height: 224px; background: #eff6ff; display: flex; align-items: center; justify-content: center; padding: 12px; cursor: zoom-in; }}
    .card-portrait .thumb-wrap {{ height: 384px; }}
    .thumb-wrap img {{ display: block; margin: 0 auto; max-width: 100%; max-height: 100%; width: auto; height: auto; object-fit: contain; border: 4px solid var(--pic-border); border-radius: 8px; box-shadow: 0 2px 8px rgba(15, 23, 42, 0.18); transition: transform 0.18s ease; }}
    .thumb-wrap:hover img {{ transform: scale(1.03); }}
    .card-body {{ padding: 16px; display: flex; flex-direction: column; gap: 10px; flex: 1; border: 9px solid var(--body-border); border-radius: 0 0 12px 12px; }}
    .filename {{ font-size: 0.85rem; font-weight: 600; color: var(--accent); word-break: break-all; text-align: center; }}
    .desc {{ margin: 0; font-size: 0.95rem; line-height: 1.45; white-space: pre-line; }}
    .hidden {{ display: none !important; }}
    .lightbox {{ position: fixed; inset: 0; background: rgba(15, 23, 42, 0.88); display: none; align-items: center; justify-content: center; padding: 24px; z-index: 1000; }}
    .lightbox.open {{ display: flex; }}
    .lightbox-box {{ position: relative; max-width: 92vw; max-height: 92vh; background: #ffffff; border-radius: 14px; padding: 20px 56px; display: flex; flex-direction: column; align-items: center; gap: 10px; box-shadow: 0 20px 50px rgba(0, 0, 0, 0.5); }}
    .lightbox-box img {{ max-width: 82vw; max-height: 68vh; width: auto; height: auto; object-fit: contain; border: 4px solid var(--pic-border); border-radius: 8px; }}
    .lightbox-close {{ position: absolute; top: 10px; right: 14px; background: #1e3a8a; color: #ffffff; border: none; border-radius: 999px; width: 34px; height: 34px; font-size: 1.25rem; line-height: 1; cursor: pointer; }}
    .lightbox-nav {{ position: absolute; top: 50%; transform: translateY(-50%); background: #1e3a8a; color: #ffffff; border: none; border-radius: 999px; width: 40px; height: 40px; font-size: 1.3rem; line-height: 1; cursor: pointer; display: flex; align-items: center; justify-content: center; box-shadow: 0 4px 12px rgba(0, 0, 0, 0.25); }}
    .lightbox-nav:hover, .lightbox-close:hover {{ background: #276FF5; }}
    .lightbox-prev {{ left: 10px; }}
    .lightbox-next {{ right: 10px; }}
    .lightbox-counter {{ font-size: 0.8rem; font-weight: 600; color: var(--muted); }}
    .lightbox-title {{ font-weight: 700; color: var(--accent); font-size: 1rem; }}
    .lightbox-desc {{ margin: 0; text-align: center; max-width: 720px; font-size: 1rem; color: var(--text); white-space: pre-line; }}
</style>
</head>
<body>
<header>
    <h1>{safe_title}</h1>
    <input type="search" id="searchBox" placeholder="Filter by filename or description..." oninput="filterCards()">
</header>
<main id="gallery">
"""
        )

        if landscape_cards:
            out.write('    <section class="gallery-section">\n        <div class="grid">\n')
            out.writelines(landscape_cards)
            out.write("\n        </div>\n    </section>\n")

        if portrait_cards:
            out.write('    <section class="gallery-section">\n        <div class="grid">\n')
            out.writelines(portrait_cards)
            out.write("\n        </div>\n    </section>\n")

        out.write(
            """</main>
<div class="lightbox" id="lightbox" onclick="if (event.target === this) closeLightbox()">
    <div class="lightbox-box">
        <button class="lightbox-close" onclick="closeLightbox()" aria-label="Close">&times;</button>
        <button class="lightbox-nav lightbox-prev" onclick="stepLightbox(-1)" aria-label="Previous">&#10094;</button>
        <button class="lightbox-nav lightbox-next" onclick="stepLightbox(1)" aria-label="Next">&#10095;</button>
        <img id="lbImg" src="" alt="">
        <div class="lightbox-counter" id="lbCounter"></div>
        <div class="lightbox-title" id="lbName"></div>
        <p class="lightbox-desc" id="lbDesc"></p>
    </div>
</div>
<script>
let currentIndex = -1;
function getVisibleThumbs() {
    return Array.from(document.querySelectorAll('.card:not(.hidden) .thumb-wrap'));
}
function renderLightbox(thumbs, idx) {
    if (!thumbs.length) return;
    currentIndex = (idx + thumbs.length) % thumbs.length;
    const el = thumbs[currentIndex];
    document.getElementById('lbImg').src = el.dataset.full;
    document.getElementById('lbCounter').textContent = `${currentIndex + 1} / ${thumbs.length}`;
    document.getElementById('lbName').textContent = el.dataset.name;
    document.getElementById('lbDesc').textContent = el.dataset.desc;
    document.getElementById('lightbox').classList.add('open');
}
function openLightbox(el) {
    const thumbs = getVisibleThumbs();
    const idx = thumbs.indexOf(el);
    renderLightbox(thumbs, idx >= 0 ? idx : 0);
}
function stepLightbox(delta) {
    const thumbs = getVisibleThumbs();
    if (!thumbs.length) return;
    renderLightbox(thumbs, currentIndex + delta);
}
function closeLightbox() {
    document.getElementById('lightbox').classList.remove('open');
    currentIndex = -1;
}
function filterCards() {
    const q = document.getElementById('searchBox').value.trim().toLowerCase();
    document.querySelectorAll('.gallery-section').forEach(section => {
        let visibleCount = 0;
        section.querySelectorAll('.card').forEach(card => {
            const isHidden = q && !card.dataset.search.includes(q);
            card.classList.toggle('hidden', isHidden);
            if (!isHidden) visibleCount++;
        });
        section.classList.toggle('hidden', visibleCount === 0);
    });
}
document.addEventListener('keydown', e => {
    const lb = document.getElementById('lightbox');
    if (!lb.classList.contains('open')) return;
    if (e.key === 'Escape') closeLightbox();
    else if (e.key === 'ArrowRight') stepLightbox(1);
    else if (e.key === 'ArrowLeft') stepLightbox(-1);
});
</script>
</body>
</html>
"""
        )

    output_path.chmod(0o644)
    print(f"HTML report saved to: {output_path.resolve()}")


if __name__ == "__main__":
    albums = read_album_configs(CONFIG_PATH)

    conn = get_mysql_connection(CRED_PATH)
    try:
        for idx, album in enumerate(albums, start=1):
            target_dir = Path(album["location"])
            output_dir = Path(album["output_dir"])
            table_name = album["table_name"]
            report_title = album["report_title"]
            report_file = output_dir / album["photo_album"]


            print(f"=== [{idx}/{len(albums)}] Processing: {report_title} ({target_dir}) ===")
            if not target_dir.is_dir():
                print(f"Skipping missing folder: {target_dir}\n")
                continue

            photo_files = get_valid_photos(target_dir)
            init_album_table(conn, table_name)
            sync_folder_with_mysql(conn, target_dir, photo_files, table_name, model="llava")
            export_html_from_mysql(conn, report_file, target_dir, table_name, report_title)
            print()
    finally:
        conn.close()