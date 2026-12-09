import html
import json
from datetime import datetime
from pathlib import Path

import ollama
import pymysql

SCRIPT_DIR = Path(__file__).resolve().parent
CRED_PATH = SCRIPT_DIR / "credential.txt"


def load_credentials(cred_path: Path = CRED_PATH) -> dict[str, str]:
    if not cred_path.is_file():
        raise FileNotFoundError(f"Credential file not found: {cred_path}")
    creds: dict[str, str] = {}
    with cred_path.open("r", encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            key, val = line.split("=", 1)
            creds[key.strip().lower()] = val.strip()
    return creds


def get_mysql_connection(cred_path: Path = CRED_PATH) -> pymysql.connections.Connection:
    creds = load_credentials(cred_path)
    return pymysql.connect(
        host=creds.get("host", "fastsnowboarder.com"),
        port=int(creds.get("port", 3306)),
        user=creds["user"],
        password=creds["password"],
        database=creds["database"],
        charset="utf8mb4",
        autocommit=False,
    )


def _build_card_html(item: dict) -> str:
    fname = html.escape(item.get("file_name", ""))
    desc = html.escape(item.get("description", ""))
    orientation = item.get("orientation", "landscape")
    card_class = "card card-portrait" if orientation == "portrait" else "card card-landscape"

    objects = item.get("landmarks_or_objects") or []
    tags_html = "".join(
        f'<span class="tag">{html.escape(str(obj))}</span>' for obj in objects
    )
    tags_joined = html.escape(" | ".join(str(o) for o in objects))
    search_blob = html.escape(
        f"{fname} {desc} {' '.join(str(o) for o in objects)}".lower()
    )

    return f"""
        <article class="{card_class}" data-search="{search_blob}">
            <div class="thumb-wrap" onclick="openLightbox(this)"
                 data-full="data:image/jpeg;base64,{item['full_b64']}"
                 data-name="{fname}"
                 data-desc="{desc}"
                 data-tags="{tags_joined}">
                <img src="data:image/jpeg;base64,{item['thumbnail_b64']}" alt="{fname}" loading="lazy">
            </div>
            <div class="card-body">
                <div class="filename">{fname}</div>
                <p class="desc">{desc}</p>
                <div class="tags">{tags_html}</div>
            </div>
        </article>
    """


def export_html_from_mysql(
    conn: pymysql.connections.Connection, output_path: Path, source_folder: Path
) -> None:
    with conn.cursor() as cur:
        cur.execute(
            """
            SELECT file_name, orientation, description, tags_json, thumbnail_b64, full_b64
            FROM hiroshima
            WHERE source_folder = %s
            ORDER BY file_name ASC
            """,
            (str(source_folder),),
        )
        rows = cur.fetchall()

    results = [
        {
            "file_name": row[0],
            "orientation": row[1],
            "description": row[2],
            "landmarks_or_objects": json.loads(row[3]) if isinstance(row[3], str) else row[3],
            "thumbnail_b64": row[4],
            "full_b64": row[5],
        }
        for row in rows
    ]

    generated_at = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    landscape_items = [r for r in results if r.get("orientation") != "portrait"]
    portrait_items = [r for r in results if r.get("orientation") == "portrait"]

    sections_html = []
    if landscape_items:
        landscape_cards = "".join(_build_card_html(item) for item in landscape_items)
        sections_html.append(
            f"""
            <section class="gallery-section" id="section-landscape">
                <h2 class="section-title">Landscape Photos ({len(landscape_items)})</h2>
                <div class="grid">{landscape_cards}</div>
            </section>
            """
        )

    if portrait_items:
        portrait_cards = "".join(_build_card_html(item) for item in portrait_items)
        sections_html.append(
            f"""
            <section class="gallery-section" id="section-portrait">
                <h2 class="section-title">Portrait Photos ({len(portrait_items)})</h2>
                <div class="grid">{portrait_cards}</div>
            </section>
            """
        )

    page_html = f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1.0">
<title>Hiroshima Photo Catalog Report</title>
<style>
    :root {{ --bg: #276FF5; --card: #ffffff; --text: #0f172a; --muted: #475569; --accent: #1d4ed8; --pic-border: #F58B27; --border: rgba(255, 255, 255, 0.35); }}
    * {{ box-sizing: border-box; }}
    body {{ margin: 0; font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif; background: var(--bg); color: var(--text); padding: 24px; }}
    header {{ max-width: 1400px; margin: 0 auto 28px; display: flex; flex-wrap: wrap; justify-content: space-between; align-items: center; gap: 16px; border-bottom: 1px solid var(--border); padding-bottom: 16px; }}
    h1 {{ margin: 0; font-size: 1.5rem; color: #ffffff; }}
    .meta {{ color: rgba(255, 255, 255, 0.88); font-size: 0.9rem; margin-top: 4px; }}
    input[type="search"] {{ padding: 10px 14px; border-radius: 8px; border: 1px solid var(--border); background: var(--card); color: var(--text); width: 320px; max-width: 100%; font-size: 0.95rem; }}
    .gallery-section {{ max-width: 1400px; margin: 0 auto 40px; }}
    .section-title {{ text-align: center; font-size: 1.25rem; color: #ffffff; margin: 0 0 20px; padding-bottom: 10px; border-bottom: 1px solid var(--border); }}
    .grid {{ display: flex; flex-wrap: wrap; justify-content: center; align-items: stretch; gap: 20px; }}
    .card {{ width: 320px; background: var(--card); border: none; border-radius: 12px; overflow: hidden; display: flex; flex-direction: column; box-shadow: 0 6px 18px rgba(15, 23, 42, 0.22); }}
    .thumb-wrap {{ width: 100%; height: 224px; background: #eff6ff; display: flex; align-items: center; justify-content: center; padding: 12px; border-bottom: 1px solid #dbeafe; cursor: zoom-in; }}
    .card-portrait .thumb-wrap {{ height: 384px; }}
    .thumb-wrap img {{ display: block; margin: 0 auto; max-width: 100%; max-height: 100%; width: auto; height: auto; object-fit: contain; border: 4px solid var(--pic-border); border-radius: 8px; box-shadow: 0 2px 8px rgba(15, 23, 42, 0.18); transition: transform 0.18s ease; }}
    .thumb-wrap:hover img {{ transform: scale(1.03); }}
    .card-body {{ padding: 16px; display: flex; flex-direction: column; gap: 10px; flex: 1; }}
    .filename {{ font-size: 0.85rem; font-weight: 600; color: var(--accent); word-break: break-all; text-align: center; }}
    .desc {{ margin: 0; font-size: 0.95rem; line-height: 1.45; white-space: pre-line; }}
    .tags {{ display: flex; flex-wrap: wrap; gap: 6px; }}
    .tag {{ background: #eff6ff; border: 1px solid #bfdbfe; color: #1e40af; font-size: 0.78rem; padding: 3px 8px; border-radius: 999px; }}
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
    .lightbox-tags {{ font-size: 0.85rem; color: var(--muted); text-align: center; }}
</style>
</head>
<body>
<header>
    <div>
        <h1>Hiroshima Photo Catalog Report</h1>
        <div class="meta">Source: {html.escape(str(source_folder))} &bull; {len(results)} unique photos ({len(landscape_items)} landscape, {len(portrait_items)} portrait) &bull; Generated {generated_at}</div>
    </div>
    <input type="search" id="searchBox" placeholder="Filter by filename, description, or tag..." oninput="filterCards()">
</header>
<main id="gallery">
    {''.join(sections_html)}
</main>
<div class="lightbox" id="lightbox" onclick="if (event.target === this) closeLightbox()">
    <div class="lightbox-box">
        <button class="lightbox-close" onclick="closeLightbox()" aria-label="Close">&times;</button>
        <button class="lightbox-nav lightbox-prev" onclick="stepLightbox(-1)" aria-label="Previous">&#10094;</button>
        <button class="lightbox-nav lightbox-next" onclick="stepLightbox(1)" aria-label="Next">&#10095;</button>
        <img id="lbImg" src="" alt="">
        <div class="lightbox-counter" id="lbCounter"></div>
        <div class="lightbox-title" id="lbName"></div>
        <p class="lightbox-desc" id="lbDesc"></p>
        <div class="lightbox-tags" id="lbTags"></div>
    </div>
</div>
<script>
let currentIndex = -1;
function getVisibleThumbs() {{
    return Array.from(document.querySelectorAll('.card:not(.hidden) .thumb-wrap'));
}}
function renderLightbox(thumbs, idx) {{
    if (!thumbs.length) return;
    currentIndex = (idx + thumbs.length) % thumbs.length;
    const el = thumbs[currentIndex];
    document.getElementById('lbImg').src = el.dataset.full;
    document.getElementById('lbCounter').textContent = `${{currentIndex + 1}} / ${{thumbs.length}}`;
    document.getElementById('lbName').textContent = el.dataset.name;
    document.getElementById('lbDesc').textContent = el.dataset.desc;
    document.getElementById('lbTags').textContent = el.dataset.tags;
    document.getElementById('lightbox').classList.add('open');
}}
function openLightbox(el) {{
    const thumbs = getVisibleThumbs();
    const idx = thumbs.indexOf(el);
    renderLightbox(thumbs, idx >= 0 ? idx : 0);
}}
function stepLightbox(delta) {{
    const thumbs = getVisibleThumbs();
    if (!thumbs.length) return;
    renderLightbox(thumbs, currentIndex + delta);
}}
function closeLightbox() {{
    document.getElementById('lightbox').classList.remove('open');
    currentIndex = -1;
}}
function filterCards() {{
    const q = document.getElementById('searchBox').value.trim().toLowerCase();
    document.querySelectorAll('.gallery-section').forEach(section => {{
        let visibleCount = 0;
        section.querySelectorAll('.card').forEach(card => {{
            const isHidden = q && !card.dataset.search.includes(q);
            card.classList.toggle('hidden', isHidden);
            if (!isHidden) visibleCount++;
        }});
        section.classList.toggle('hidden', visibleCount === 0);
    }});
}}
document.addEventListener('keydown', e => {{
    const lb = document.getElementById('lightbox');
    if (!lb.classList.contains('open')) return;
    if (e.key === 'Escape') closeLightbox();
    else if (e.key === 'ArrowRight') stepLightbox(1);
    else if (e.key === 'ArrowLeft') stepLightbox(-1);
}});
</script>
</body>
</html>
"""
    output_path.write_text(page_html, encoding="utf-8")
    print(f"HTML report rebuilt: {output_path.resolve()}")


def shorten_description_in_db(
    file_pattern: str,
    reduction_pct: int = 70,
    model: str = "llava",
    rebuild_html: bool = True,
) -> None:
    """Finds matching row(s) in hiroshima, condenses description by reduction_pct%, updates MySQL, and rebuilds HTML."""
    conn = get_mysql_connection(CRED_PATH)
    try:
        with conn.cursor() as cur:
            cur.execute(
                "SELECT id, file_name, description, source_folder FROM hiroshima WHERE file_name LIKE %s",
                (f"%{file_pattern}%",),
            )
            rows = cur.fetchall()

        if not rows:
            print(f"No record found in hiroshima matching '{file_pattern}'")
            return

        source_folders_to_rebuild: set[Path] = set()

        for row_id, exact_name, old_desc, source_folder in rows:
            target_words = max(3, round(len(old_desc.split()) * (100 - reduction_pct) / 100))
            prompt = (
                f"Shorten the following photo description by {reduction_pct}% "
                f"(aim for roughly {target_words} words, keeping only the core subject). "
                f"Return ONLY the shortened text with no quotes or explanation:\n\n{old_desc}"
            )

            resp = ollama.chat(model=model, messages=[{"role": "user", "content": prompt}])
            new_desc = resp["message"]["content"].strip().strip('"')

            with conn.cursor() as cur:
                cur.execute("UPDATE hiroshima SET description = %s WHERE id = %s", (new_desc, row_id))
            conn.commit()

            source_folders_to_rebuild.add(Path(source_folder))
            print(f"File: {exact_name}")
            print(f"  Old ({len(old_desc)} chars): {old_desc}")
            print(f"  New ({len(new_desc)} chars): {new_desc}\n")

        if rebuild_html:
            for folder in source_folders_to_rebuild:
                export_html_from_mysql(conn, folder / "photo_report.html", folder)
    finally:
        conn.close()


if __name__ == "__main__":
    # Matches IMG_8965.HEIC (or any file containing 8965.HEIC) in fastsnow_photograph.hiroshima
    shorten_description_in_db("8965.HEIC", reduction_pct=70, model="llava", rebuild_html=True)