from collections import defaultdict
import html
import json
from pathlib import Path

# Resolve paths relative to this script's project root directory
PROJECT_ROOT = Path(__file__).resolve().parent
INPUT_CONFIG = PROJECT_ROOT / "configuration.txt"
OUTPUT_HTML = PROJECT_ROOT / "indexTest.html"

CATEGORY_LABELS = {
    "newyork": "New York",
    "sanfrancisco": "San Francisco",
    "sandiego": "San Diego",
    "england": "England",
    "asia": "Asia",
    "greece": "Greece",
    "turkey": "Turkey",
    "sports": "Sports",
}


def load_config(config_path: Path) -> list[dict]:
  if not config_path.exists():
    raise FileNotFoundError(f"Configuration file not found: {config_path}")

  raw_text = config_path.read_text(encoding="utf-8").strip()
  # Strip optional "Json" prefix if present before the JSON array
  if raw_text.lower().startswith("json"):
    raw_text = raw_text[4:].lstrip()

  return json.loads(raw_text)


def build_html(albums: list[dict]) -> str:
  grouped = defaultdict(list)
  for item in albums:
    grouped[item.get("table_name", "other")].append(item)

  filter_buttons = [
      '<button class="filter-btn active" data-filter="all">All'
      f" ({len(albums)})</button>"
  ]
  for table_name, items in grouped.items():
    label = CATEGORY_LABELS.get(table_name, table_name.title())
    safe_key = html.escape(table_name)
    filter_buttons.append(
        f'<button class="filter-btn" data-filter="{safe_key}">{html.escape(label)}'
        f" ({len(items)})</button>"
    )

  sections_html = []
  for table_name, items in grouped.items():
    label = CATEGORY_LABELS.get(table_name, table_name.title())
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
  data = load_config(INPUT_CONFIG)
  html_output = build_html(data)
  OUTPUT_HTML.write_text(html_output, encoding="utf-8")
  print(f"Generated {OUTPUT_HTML} from {INPUT_CONFIG} ({len(data)} albums).")


if __name__ == "__main__":
  main()