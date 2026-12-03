"""
Rebuild output/grid_map.html from the Vite single-file shell + JSON data.

Does not need pandas. Run after:
  npm ci && npm run build
  python source/build_demo_pack.py
"""

from __future__ import annotations

import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SHELL = ROOT / "web" / "grid_map" / "built" / "index.html"
MAP_JSON = ROOT / "output" / "grid_map.json"
DEMO_JSON = ROOT / "output" / "demo_pack.json"
OUT_HTML = ROOT / "output" / "grid_map.html"


def embed(page: str, script_id: str, data_text: str) -> str:
    marker = f'<script id="{script_id}" type="application/json">null</script>'
    if marker not in page:
        raise SystemExit(f"Missing {marker} in built page. Rebuild with npm run build.")
    safe = data_text.replace("</", "<\\/")
    tag = f'<script id="{script_id}" type="application/json">{safe}</script>'
    return page.replace(marker, tag, 1)


def main():
    if not SHELL.exists():
        raise SystemExit(f"Missing {SHELL}. Run: npm ci && npm run build")
    if not MAP_JSON.exists():
        raise SystemExit(f"Missing {MAP_JSON}")
    if not DEMO_JSON.exists():
        raise SystemExit(f"Missing {DEMO_JSON}. Run: python source/build_demo_pack.py")

    page = SHELL.read_text()
    page = embed(page, "map-data", MAP_JSON.read_text())
    page = embed(page, "demo-data", DEMO_JSON.read_text())
    OUT_HTML.write_text(page)
    print(f"wrote {OUT_HTML} ({OUT_HTML.stat().st_size / 1_000_000:.1f} MB)")


if __name__ == "__main__":
    main()
