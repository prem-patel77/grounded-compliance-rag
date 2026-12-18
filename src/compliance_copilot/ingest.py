"""Section-aware ingestion: PDF / HTML / MD -> chunks with page + section-path metadata.

Each document in data/raw/ is described in data/raw/manifest.json:
{
  "osfi_e23.pdf": {"doc_id": "OSFI E-23", "title": "Guideline E-23 Model Risk Management",
                   "version": "2027-05-01", "clearance": "public"},
  "internal_policy.md": {"doc_id": "INT-001", "title": "...", "version": "1", "clearance": "compliance-only"}
}
"""
import json
import re
import sys

import numpy as np

from . import config
from .embed import embed

# Matches "3.", "3.2", "3.2.1 Title", "Section 4", "Principle 2" style headings.
HEADING = re.compile(
    r"^\s*(?:(?P<num>\d+(?:\.\d+){0,3})[.)]?\s+(?P<t1>[A-Z][^\n]{2,90})"
    r"|(?P<kw>(?:Section|Principle|Annex|Appendix)\s+[\dA-Z]+[^\n]{0,80}))\s*$"
)
MAX_CHARS = 1400


def read_pages(path) -> list[tuple[int, str]]:
    """Return [(page_number, text)]. Non-PDF files are a single page 1."""
    suffix = path.suffix.lower()
    if suffix == ".pdf":
        from pypdf import PdfReader
        return [(i + 1, p.extract_text() or "") for i, p in enumerate(PdfReader(str(path)).pages)]
    raw = path.read_text(encoding="utf-8", errors="ignore")
    if suffix in (".html", ".htm"):
        from bs4 import BeautifulSoup
        soup = BeautifulSoup(raw, "html.parser")
        for tag in soup(["script", "style", "nav", "footer", "header"]):
            tag.decompose()
        for h in soup.find_all(re.compile(r"^h[1-4]$")):
            h.string = "\n" + (h.get_text(" ", strip=True)) + "\n"
        raw = soup.get_text("\n")
    return [(1, raw)]


def chunk_document(pages, meta) -> list[dict]:
    chunks, section, buf, buf_page = [], "Preamble", [], 1

    def flush():
        text = " ".join(" ".join(buf).split())
        buf.clear()
        # split oversized sections on sentence boundaries
        while len(text) > MAX_CHARS:
            cut = text.rfind(". ", 0, MAX_CHARS)
            cut = cut + 1 if cut > 300 else MAX_CHARS
            chunks.append(_make(text[:cut].strip()))
            text = text[cut:].strip()
        if len(text) > 40:
            chunks.append(_make(text))

    def _make(text):
        return {
            "doc_id": meta["doc_id"], "title": meta["title"], "version": meta["version"],
            "clearance": meta.get("clearance", "public"),
            "section": section, "page": buf_page, "text": text,
        }

    for page_no, text in pages:
        for line in text.splitlines():
            m = HEADING.match(line)
            if m:
                flush()
                section = (m.group("kw") or f"{m.group('num')} {m.group('t1')}").strip()
                buf_page = page_no
            elif line.strip():
                if not buf:
                    buf_page = page_no
                buf.append(line.strip())
    flush()
    for n, c in enumerate(chunks):
        c["chunk_id"] = f"{meta['doc_id'].replace(' ', '')}-{n:04d}"
        c["citation"] = f"{meta['doc_id']} (v{meta['version']}), {c['section']}, p.{c['page']}"
    return chunks


def main():
    config.INDEX_DIR.mkdir(parents=True, exist_ok=True)
    if not config.MANIFEST.exists():
        sys.exit(f"Missing {config.MANIFEST}. See the docstring in ingest.py for the format.")
    manifest = json.loads(config.MANIFEST.read_text(encoding="utf-8"))
    all_chunks = []
    for fname, meta in manifest.items():
        path = config.RAW_DIR / fname
        if not path.exists():
            print(f"skip (not found): {fname}")
            continue
        got = chunk_document(read_pages(path), meta)
        print(f"{fname}: {len(got)} chunks")
        all_chunks += got
    if not all_chunks:
        sys.exit("No chunks produced.")
    with open(config.INDEX_DIR / "chunks.jsonl", "w", encoding="utf-8") as f:
        for c in all_chunks:
            f.write(json.dumps(c, ensure_ascii=False) + "\n")
    vecs = embed([f"{c['section']}\n{c['text']}" for c in all_chunks])
    np.save(config.INDEX_DIR / "vectors.npy", vecs)
    print(f"Indexed {len(all_chunks)} chunks -> {config.INDEX_DIR}")


if __name__ == "__main__":
    main()
