"""Download the pinned public documents listed in data/raw/manifest.json from their official sites.

    uv run python scripts/fetch_docs.py            # fetch what is missing
    uv run python scripts/fetch_docs.py --force    # re-download everything

Sources are the Government of Canada pages named in the manifest (osfi-bsif.gc.ca, fintrac-canafe.canada.ca). The
downloaded copies are git-ignored; this script is how they are obtained. After downloading, it compares each page's
"Date Modified" with the manifest's pinned `version` and warns if the live page has changed since it was pinned
(the golden evaluation set was written against the pinned text).
"""
import argparse
import json
import re
import sys
from pathlib import Path

import requests

ROOT = Path(__file__).resolve().parents[1]
UA = {"User-Agent": "Mozilla/5.0 (compatible; grounded-compliance-rag fetch script)"}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--force", action="store_true")
    ap.add_argument("--dest", default=str(ROOT / "data" / "raw"), help="download directory (default data/raw)")
    a = ap.parse_args()
    dest = Path(a.dest)
    dest.mkdir(parents=True, exist_ok=True)
    manifest = json.loads((ROOT / "data" / "raw" / "manifest.json").read_text(encoding="utf-8"))
    problems = 0
    for fname, meta in manifest.items():
        url = meta.get("pdf_url") or meta.get("source_url")
        if not url:
            continue          # e.g. the synthetic policy, which is committed
        target = dest / fname
        if target.exists() and not a.force:
            print(f"have     {fname}")
            continue
        r = requests.get(url, headers=UA, timeout=60)
        if r.status_code != 200:
            print(f"FAILED   {fname}: HTTP {r.status_code} for {url}")
            problems += 1
            continue
        target.write_bytes(r.content)
        note = ""
        if fname.endswith(".html"):
            m = re.search(rb'dcterms\.modified"[^>]*content="([\d-]+)"', r.content)
            live = m.group(1).decode() if m else "unknown"
            if live != meta["version"]:
                note = f"  WARNING: live Date Modified is {live}, manifest pins {meta['version']}; results may not reproduce"
        elif fname.endswith(".pdf") and b"%PDF" not in r.content[:8]:
            note = "  WARNING: not a PDF"
        print(f"fetched  {fname} ({len(r.content):,} bytes) <- {url}{note}")
    sys.exit(1 if problems else 0)


if __name__ == "__main__":
    main()
