from collections import defaultdict
import html
import json
from pathlib import Path
import re

# Resolve paths relative to this script's project root directory
PROJECT_ROOT = Path(__file__).resolve().parent
INPUT_CONFIG = PROJECT_ROOT / "configuration.txt"
OUTPUT_HTML = PROJECT_ROOT / "indexPhoto.html"

# Duotone gradient themes matching the reference layout
CARD_THEMES = [
    "theme-slate",
    "theme-blue",
    "theme-silver",
    "theme-gold",
    "theme-orange",
    "theme-teal",
    "theme-purple",
    "theme-emerald",
]

# Country/region keywords mapped to flag emojis
COUNTRY_FLAGS = {
    "usa": "🇺🇸",
    "united states": "🇺🇸",
    "america": "🇺🇸",
    "new york": "🇺🇸",
    "san francisco": "🇺🇸",
    "california": "🇺🇸",
    "hawaii": "🇺🇸",
    "alaska": "🇺🇸",
    "canada": "🇨🇦",
    "mexico": "🇲🇽",
    "uk": "🇬🇧",
    "united kingdom": "🇬🇧",
    "england": "🏴󠁧󠁢󠁥󠁮󠁧󠁿",
    "london": "🇬🇧",
    "scotland": "🏴󠁧󠁢󠁳󠁣󠁴󠁿",
    "ireland": "🇮🇪",
    "france": "🇫🇷",
    "paris": "🇫🇷",
    "germany": "🇩🇪",
    "italy": "🇮🇹",
    "rome": "🇮🇹",
    "spain": "🇪🇸",
    "portugal": "🇵🇹",
    "greece": "🇬🇷",
    "athens": "🇬🇷",
    "acropolis": "🇬🇷",
    "switzerland": "🇨🇭",
    "netherlands": "🇳🇱",
    "amsterdam": "🇳🇱",
    "belgium": "🇧🇪",
    "austria": "🇦🇹",
    "sweden": "🇸🇪",
    "norway": "🇳🇴",
    "denmark": "🇩🇰",
    "iceland": "🇮🇸",
    "turkey": "🇹🇷",
    "istanbul": "🇹🇷",
    "japan": "🇯🇵",
    "tokyo": "🇯🇵",
    "kyoto": "🇯🇵",
    "korea": "🇰🇷",
    "south korea": "🇰🇷",
    "seoul": "🇰🇷",
    "china": "🇨🇳",
    "beijing": "🇨🇳",
    "shanghai": "🇨🇳",
    "taiwan": "🇹🇼",
    "hong kong": "🇭🇰",
    "vietnam": "🇻🇳",
    "thailand": "🇹🇭",
    "singapore": "🇸🇬",
    "india": "🇮🇳",
    "australia": "🇦🇺",
    "new zealand": "🇳🇿",
    "brazil": "🇧🇷",
    "argentina": "🇦🇷",
    "peru": "🇵🇪",
    "egypt": "🇪🇬",
    "south africa": "🇿🇦",
}


def get_country_flag(table_name: str, title: str = "") -> str:
  """Return a matching flag emoji based on country or major city keywords."""
  combined = f" {table_name} {title} ".lower()
  combined = re.sub(r"[_-]+", " ", combined)
  # Match longer phrases first (e.g., "south korea" before "korea")
  for keyword in sorted(COUNTRY_FLAGS.keys(), key=len, reverse=True):
    if re.search(rf"\b{re.escape(keyword)}\b", combined):
      return COUNTRY_FLAGS[keyword]
  return ""


def format_table_label(table_name: str, custom_labels: dict[str, str]) -> str:
  """Resolve a display label from configuration.txt, falling back to clean formatting."""
  if table_name in custom_labels:
    return custom_labels[table_name]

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
    section_flag = get_country_flag(table_name, label)
    flag_prefix = f"{section_flag} " if section_flag else ""
    safe_key = html.escape(table_name)
    filter_buttons.append(
        f'<button class="filter-btn" data-filter="{safe_key}">'
        f"{flag_prefix}{html.escape(label)} ({len(items)})</button>"
    )

  sections_html = []
  card_index = 0

  for table_name, items in grouped.items():
    label = format_table_label(table_name, custom_labels)
    section_flag = get_country_flag(table_name, label)
    section_flag_prefix = f"{section_flag} " if section_flag else ""
    safe_key = html.escape(table_name)

    cards = []
    for item in items:
      raw_title = item.get("report_title", "Untitled")
      title = html.escape(raw_title)
      album_file = html.escape(item.get("photo_album", "#"))
      theme = CARD_THEMES[card_index % len(CARD_THEMES)]

      # Allow explicit "flag" key in config, otherwise auto-detect from category/title
      flag = item.get("flag") or get_country_flag(table_name, f"{label} {raw_title}")
      flag_html = f'<span class="card-flag" aria-hidden="true">{html.escape(flag)}</span>' if flag else ""
      card_index += 1

      cards.append(f"""
            <a class="card {theme}" href="{album_file}" data-title="{title.lower()}">
                {flag_html}
                <div class="card-scrim"></div>
                <div class="card-content">
                    <span class="card-category">{html.escape(label)}</span>
                    <h3 class="card-title">{title}</h3>
                </div>
            </a>""")

    sections_html.append(f"""
        <section class="category-section" data-category="{safe_key}">
            <h2>{section_flag_prefix}{html.escape(label)}</h2>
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
            --bg: #F5F5F7;
            --text: #1D1D1F;
            --pill-bg: #E8E8ED;
            --pill-hover: #DCDCE2;
            --pill-active-bg: #1D1D1F;
            --pill-active-text: #FFFFFF;
            --border: rgba(0, 0, 0, 0.08);
        }}

        * {{
            box-sizing: border-box;
            margin: 0;
            padding: 0;
        }}

        body {{
            font-family: -apple-system, BlinkMacSystemFont, "SF Pro Display", "Segoe UI", Roboto, sans-serif;
            background: var(--bg);
            color: var(--text);
            padding: 2.25rem 1.75rem 4rem;
            max-width: 1360px;
            margin: 0 auto;
            -webkit-font-smoothing: antialiased;
        }}

        header {{
            margin-bottom: 2rem;
        }}

        .header-top {{
            display: flex;
            flex-wrap: wrap;
            justify-content: space-between;
            align-items: center;
            gap: 1rem;
            margin-bottom: 1.25rem;
        }}

        h1 {{
            font-size: 2rem;
            font-weight: 700;
            letter-spacing: -0.02em;
            color: var(--text);
        }}

        #search {{
            padding: 0.55rem 1rem;
            border: 1px solid var(--border);
            border-radius: 10px;
            font-size: 0.9rem;
            min-width: 260px;
            background: #FFFFFF;
            color: var(--text);
            outline: none;
            box-shadow: 0 1px 3px rgba(0, 0, 0, 0.04);
            transition: border-color 0.15s ease, box-shadow 0.15s ease;
        }}

        #search:focus {{
            border-color: #0071E3;
            box-shadow: 0 0 0 3px rgba(0, 113, 227, 0.15);
        }}

        .filters {{
            display: flex;
            flex-wrap: wrap;
            gap: 0.5rem;
        }}

        .filter-btn {{
            border: none;
            background: var(--pill-bg);
            color: var(--text);
            padding: 0.45rem 0.95rem;
            border-radius: 999px;
            cursor: pointer;
            font-size: 0.85rem;
            font-weight: 500;
            transition: background 0.15s ease, color 0.15s ease;
        }}

        .filter-btn:hover {{
            background: var(--pill-hover);
        }}

        .filter-btn.active {{
            background: var(--pill-active-bg);
            color: var(--pill-active-text);
            font-weight: 600;
        }}

        .category-section {{
            margin-bottom: 2.25rem;
        }}

        .category-section h2 {{
            font-size: 1.15rem;
            font-weight: 700;
            letter-spacing: -0.01em;
            margin-bottom: 0.9rem;
            color: var(--text);
        }}

        /* 4-column desktop grid matching the reference layout */
        .grid {{
            display: grid;
            grid-template-columns: repeat(4, 1fr);
            gap: 1rem;
        }}

        @media (max-width: 1080px) {{
            .grid {{ grid-template-columns: repeat(3, 1fr); }}
        }}
        @media (max-width: 768px) {{
            .grid {{ grid-template-columns: repeat(2, 1fr); }}
        }}
        @media (max-width: 480px) {{
            .grid {{ grid-template-columns: 1fr; }}
        }}

        /* Visual Gradient Tile Cards */
        .card {{
            position: relative;
            display: flex;
            flex-direction: column;
            justify-content: flex-end;
            aspect-ratio: 16 / 9.2;
            border-radius: 14px;
            overflow: hidden;
            text-decoration: none;
            color: #FFFFFF;
            padding: 1rem 1.15rem;
            box-shadow: 0 2px 8px rgba(0, 0, 0, 0.06);
            transition: transform 0.2s cubic-bezier(0.25, 0.8, 0.25, 1), box-shadow 0.2s ease;
        }}

        .card:hover {{
            transform: scale(1.022);
            box-shadow: 0 12px 24px rgba(0, 0, 0, 0.14);
        }}

        /* Top-right Country Flag Badge */
        .card-flag {{
            position: absolute;
            top: 0.75rem;
            right: 0.85rem;
            z-index: 2;
            font-size: 1.5rem;
            line-height: 1;
            filter: drop-shadow(0 1px 3px rgba(0, 0, 0, 0.25));
            pointer-events: none;
        }}

        /* Gradient Color Themes */
        .theme-slate   {{ background: linear-gradient(135deg, #747B86 0%, #4E545E 100%); }}
        .theme-blue    {{ background: linear-gradient(135deg, #4BA3F2 0%, #1064D8 100%); }}
        .theme-silver  {{ background: linear-gradient(135deg, #D5D7DC 0%, #9FA3AC 100%); }}
        .theme-gold    {{ background: linear-gradient(135deg, #FAD43B 0%, #E5AC09 100%); }}
        .theme-orange  {{ background: linear-gradient(135deg, #F9983E 0%, #E56412 100%); }}
        .theme-teal    {{ background: linear-gradient(135deg, #3BD4BE 0%, #0EA38E 100%); }}
        .theme-purple  {{ background: linear-gradient(135deg, #D25CE8 0%, #9E24BF 100%); }}
        .theme-emerald {{ background: linear-gradient(135deg, #2BC87C 0%, #0C9652 100%); }}

        /* Subtle bottom gradient so white text stays crisp on bright tiles */
        .card-scrim {{
            position: absolute;
            inset: 0;
            background: linear-gradient(
                to top,
                rgba(0, 0, 0, 0.35) 0%,
                rgba(0, 0, 0, 0.05) 45%,
                rgba(0, 0, 0, 0) 100%
            );
            pointer-events: none;
        }}

        .card-content {{
            position: relative;
            z-index: 2;
        }}

        .card-category {{
            display: block;
            font-size: 0.7rem;
            font-weight: 600;
            text-transform: uppercase;
            letter-spacing: 0.05em;
            opacity: 0.88;
            margin-bottom: 0.2rem;
            text-shadow: 0 1px 2px rgba(0, 0, 0, 0.25);
        }}

        .card-title {{
            font-size: 1.05rem;
            font-weight: 700;
            line-height: 1.25;
            color: #FFFFFF;
            text-shadow: 0 1px 3px rgba(0, 0, 0, 0.28);
        }}

        .hidden {{
            display: none !important;
        }}
    </style>
</head>
<body>
    <header>
        <div class="header-top">
            <h1>Michael Photo Albums Directory</h1>
            <input type="search" id="search" placeholder="Filter by album title...">
        </div>
        <div class="filters">
            {''.join(filter_buttons)}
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
  print(
      f"Generated {OUTPUT_HTML} from {INPUT_CONFIG} ({len(albums)} albums)."
  )


if __name__ == "__main__":
  main()