from collections import defaultdict
import html
import json
from pathlib import Path
import re

# Resolve paths relative to this script's project root directory
PROJECT_ROOT = Path(__file__).resolve().parent
INPUT_CONFIG = PROJECT_ROOT / "configuration.txt"
OUTPUT_HTML = PROJECT_ROOT / "indexPhoto.html"


def format_table_label(table_name: str, custom_labels: dict[str, str]) -> str:
  """Resolve a display label from configuration.txt, falling back to clean formatting."""
  if table_name in custom_labels:
    return custom_labels[table_name]

  # Split camelCase/snake_case and common joined prefixes (e.g., "newyork" -> "New York")
  spaced = re.sub(r"[_-]+", " ", table_name)
  spaced = re.sub(
      r"^(new|san|los|las|south|north|east|west)([a-z])",
      r"\1 \2",
      spaced,
      flags=re.IGNORECASE,
  )
  return spaced.title()


def load_config(config_path: Path) -> tuple[list[dict], dict[str, str]]:
  if not config_path.exists():
    raise FileNotFoundError(f"Configuration file not found: {config_path}")

  raw_text = config_path.read_text(encoding="utf-8").strip()
  if raw_text.lower().startswith("json"):
    raw_text = raw_text[4:].lstrip()

  parsed = json.loads(raw_text)

  # Format A: Object with explicit "category_labels" and "albums"
  if isinstance(parsed, dict):
    custom_labels = parsed.get("category_labels", {})
    albums = parsed.get("albums", [])
    return albums, custom_labels

  # Format B: Standard JSON list (reads optional per-item "category_label")
  if isinstance(parsed, list):
    custom_labels = {}
    for item in parsed:
      table_name = item.get("table_name")
      if table_name and item.get("category_label"):
        custom_labels[table_name] = item["category_label"]
    return parsed, custom_labels

  raise ValueError(
      "Unsupported JSON structure in configuration.txt (expected list or"
      " object)."
  )


def build_html(albums: list[dict], custom_labels: dict[str, str]) -> str:
  grouped = defaultdict(list)
  for item in albums:
    grouped[item.get("table_name", "other")].append(item)

  filter_buttons = [
      '<button class="filter-btn active" data-filter="all">All'
      f" ({len(albums)})</button>"
  ]
  for table_name, items in grouped.items():
    label = format_table_label(table_name, custom_labels)
    safe_key = html.escape(table_name)
    filter_buttons.append(
        f'<button class="filter-btn" data-filter="{safe_key}">{html.escape(label)}'
        f" ({len(items)})</button>"
    )

  sections_html = []
  for table_name, items in grouped.items():
    label = format_table_label(table_name, custom_labels)
    safe_key = html.escape(table_name)

    cards = []
    for item in items:
      title = html.escape(item.get("report_title", "Untitled"))
      album_file = html.escape(item.get("photo_album", "#"))

      cards.append(f"""
            <a class="card" href="{album_file}" data-title="{title.lower()}">
                <div class="card-badge">{html.escape(label)}</div>
                <h3>{title}</h3>
                <span class="link-text">Open Album &rarr;</span>
            </a>""")

    sections_html.append(f"""
        <section class="category-section" data-category="{safe_key}">
            <h2>{html.escape(label)}</h2>
            <div class="grid">
                {''.join(cards)}
            </div>
        </section>""")

  return f"""<!DOCTYPE html>
<html lang="en">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>Michael Photo Albums Directory</title>
    <style>
        :root {{
            --bg: #1135ED;
            --card-bg: #ffffff;
            --text: #0f172a;
            --page-text: #ffffff;
            --accent: #1135ED;
            --badge: #74A3CF;
            --border: rgba(255, 255, 255, 0.25);
        }}
        * {{ box-sizing: border-box; margin: 0; padding: 0; }}
        body {{
            font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif;
            background: var(--bg);
            color: var(--page-text);
            padding: 2rem 1.5rem;
            max-width: 1200px;
            margin: 0 auto;
        }}
        header {{
            margin-bottom: 2rem;
            border-bottom: 1px solid var(--border);
            padding-bottom: 1.5rem;
        }}
        h1 {{
            font-size: 2.775rem;
            margin-bottom: 1rem;
            color: #ff0000;
            text-align: center;
        }}
        .controls {{
            display: flex;
            flex-wrap: wrap;
            gap: 0.75rem;
            align-items: center;
            justify-content: space-between;
        }}
        .filters {{ display: flex; flex-wrap: wrap; gap: 0.5rem; }}
        .filter-btn {{
            border: 1px solid var(--border);
            background: rgba(255, 255, 255, 0.12);
            color: var(--page-text);
            padding: 0.45rem 0.9rem;
            border-radius: 999px;
            cursor: pointer;
            font-size: 0.875rem;
            transition: all 0.15s ease;
        }}
        .filter-btn:hover {{ background: rgba(255, 255, 255, 0.24); }}
        .filter-btn.active {{
            background: #ffffff;
            color: var(--accent);
            font-weight: 600;
            border-color: #ffffff;
        }}
        #search {{
            padding: 0.5rem 0.9rem;
            border: 1px solid var(--border);
            border-radius: 8px;
            font-size: 0.9rem;
            min-width: 240px;
            background: #ffffff;
            color: var(--text);
        }}
        .category-section {{ margin-bottom: 2.5rem; }}
        .category-section h2 {{
            font-size: 1.25rem;
            margin-bottom: 1rem;
            color: var(--page-text);
        }}
        .grid {{
            display: grid;
            grid-template-columns: repeat(auto-fill, minmax(260px, 1fr));
            gap: 1rem;
        }}
        .card {{
            display: flex;
            flex-direction: column;
            background: var(--card-bg);
            border: 3px solid #000000;
            border-radius: 10px;
            padding: 1.25rem;
            text-decoration: none;
            color: var(--text);
            transition: transform 0.15s ease, box-shadow 0.15s ease;
        }}
        .card:hover {{
            transform: translateY(-2px);
            box-shadow: 0 10px 24px rgba(0, 0, 0, 0.25);
        }}
        .card-badge {{
            font-size: 0.75rem;
            font-weight: 600;
            text-transform: uppercase;
            letter-spacing: 0.04em;
            color: var(--badge);
            margin-bottom: 0.4rem;
        }}
        .card h3 {{ font-size: 1.1rem; margin-bottom: 1rem; }}
        .link-text {{
            margin-top: auto;
            font-size: 0.85rem;
            font-weight: 500;
            color: var(--accent);
        }}
        .hidden {{ display: none !important; }}
    </style>
</head>
<body>
    <header>
        <h1>Michael Photo Albums Directory</h1>
        <div class="controls">
            <div class="filters">
                {''.join(filter_buttons)}
            </div>
            <input type="search" id="search" placeholder="Filter by album title...">
        </div>
    </header>

    <main>
        {''.join(sections_html)}
    </main>

    <script>
        const buttons = document.querySelectorAll('.filter-btn');
        const sections = document.querySelectorAll('.category-section');
        const searchInput = document.getElementById('search');
        let activeCategory = 'all';

        function applyFilters() {{
            const query = searchInput.value.trim().toLowerCase();
            sections.forEach(section => {{
                const matchesCategory = activeCategory === 'all' || section.dataset.category === activeCategory;
                let visibleCards = 0;

                section.querySelectorAll('.card').forEach(card => {{
                    const matchesText = card.dataset.title.includes(query);
                    const show = matchesCategory && matchesText;
                    card.classList.toggle('hidden', !show);
                    if (show) visibleCards++;
                }});

                section.classList.toggle('hidden', visibleCards === 0);
            }});
        }}

        buttons.forEach(btn => {{
            btn.addEventListener('click', () => {{
                buttons.forEach(b => b.classList.remove('active'));
                btn.classList.add('active');
                activeCategory = btn.dataset.filter;
                applyFilters();
            }});
        }});

        searchInput.addEventListener('input', applyFilters);
    </script>
</body>
</html>
"""


def main():
  albums, custom_labels = load_config(INPUT_CONFIG)
  html_output = build_html(albums, custom_labels)
  OUTPUT_HTML.write_text(html_output, encoding="utf-8")
  print(f"Generated {OUTPUT_HTML} from {INPUT_CONFIG} ({len(albums)} albums).")


if __name__ == "__main__":
  main()