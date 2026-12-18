"""Section-aware ingestion: PDF / HTML / MD -> chunks with page + hierarchical section-path metadata.

Each document in data/raw/ is described in data/raw/manifest.json:
{
  "osfi_e23.pdf": {"doc_id": "OSFI E-23", "title": "...", "version": "2027, effective 2027-05-01",
                   "clearance": "public", "source_url": "..."},
  "internal_policy.md": {"doc_id": "INT-001", "title": "...", "version": "1", "clearance": "compliance-only"}
}

Section paths are hierarchical ("D. Model lifecycle management > D.2 Components of the model lifecycle
> Model design"). HTML uses the real <h2>-<h6> structure; PDF uses letter/number headings
("A.1 Purpose") plus a conservative short-line heuristic for unnumbered sub-headings; Markdown uses
"#" headings.
"""
import json
import re
import sys
import unicodedata
from collections import Counter

import numpy as np

from . import config
from .embed import embed

MAX_CHARS = 1400
MIN_CHARS = 40
SEP = " > "

# PDF heading patterns (OSFI style): "A. Overview" / "A.1 Purpose" / "Appendix 1: Title" / "Footnotes"
PDF_H_LETTER = re.compile(r"^(?P<num>[A-F](?:\.\d{1,2})?\.?)\s+(?P<t>[A-Z][^\n]{2,90})$")
PDF_H_KW = re.compile(r"^(?P<kw>(?:Appendix|Annex)\s+[\dA-Z]+\s*[:.-]\s*[^\n]{2,90}|Footnotes)$")
# Unnumbered sub-heading heuristic (short Capitalised line, no sentence punctuation)
PDF_H_SUB = re.compile(r"^[A-Z][A-Za-z/&,'() -]{2,55}$")
SKIP_PDF_LINES = {"Table of Contents"}
HTML_NAV_H2 = {"in this guidance", "related links", "in this section", "in this annex", "language selection",
               "search", "menu", "you are here:", "you are here"}

_MAP = str.maketrans({
    "\u2010": "-", "\u2011": "-", "\u2013": "-", "\u2014": "-", "\u2212": "-", "\u2018": "'", "\u2019": "'", "\u201c": '"', "\u201d": '"',
    "\u00a0": " ", "\u2009": " ", "\u202f": " ", "\u200b": "", "\u00ad": "", "\ufeff": "", "\u2022": "-",
    "\u25cf": "-", "\u2026": "...",
})


def clean(s: str) -> str:
    """Normalise typography to plain ASCII-ish text; U+FFFD (decode errors) must never survive."""
    s = unicodedata.normalize("NFKC", s).translate(_MAP)
    return re.sub(r"[ \t]+", " ", s.replace("\ufffd", "")).strip()


# --------------------------------------------------------------------------- readers
# Each reader returns a list of blocks: {"level": int, "heading": str} or {"page": int, "text": str}.

def _read_pdf(path):
    from pypdf import PdfReader
    pages = [[clean(l) for l in (p.extract_text() or "").splitlines()] for p in PdfReader(str(path)).pages]
    freq = Counter(l for pg in pages for l in set(pg) if l)
    boiler = {l for l, n in freq.items() if len(pages) >= 3 and n >= 0.6 * len(pages)}
    lines = []  # (page, line)
    for i, pg in enumerate(pages, 1):
        for l in pg:
            if l and l not in boiler and not re.fullmatch(r"Page \d+", l) and l not in SKIP_PDF_LINES:
                lines.append((i, l))

    def heading_of(idx):
        l = lines[idx][1]
        m = PDF_H_LETTER.match(l)
        if m:
            return (2 if "." in m.group("num").rstrip(".") else 1), f"{m.group('num').rstrip('.')}{'.' if '.' not in m.group('num').rstrip('.') else ''} {m.group('t')}".replace("  ", " ")
        m = PDF_H_KW.match(l)
        if m:
            return 1, m.group("kw")
        return None

    hidx = [i for i in range(len(lines)) if heading_of(i)]
    # Drop a table of contents: the first heading text recurring later marks where the real body starts.
    start_body = hidx[0] if hidx else 0
    toc_end = None
    if hidx:
        first = heading_of(hidx[0])[1]
        for j in hidx[1:]:
            if heading_of(j)[1] == first:
                toc_end = j
                break
    blocks = []
    i = 0
    while i < len(lines):
        if toc_end is not None and start_body <= i < toc_end:
            i = toc_end
            continue
        pg, l = lines[i]
        h = heading_of(i)
        if h:
            blocks.append({"level": h[0], "heading": h[1]})
        elif (PDF_H_SUB.match(l) and not re.search(r"[.;:,]$", l) and len(l.split()) <= 7
              and i > 0 and i + 1 < len(lines)
              and (re.search(r"[.]$", lines[i - 1][1]) or heading_of(i - 1))
              and lines[i + 1][1][:1].isupper() and len(lines[i + 1][1]) > len(l)
              and blocks and any("heading" in b for b in blocks)):
            blocks.append({"level": 3, "heading": l})
        else:
            blocks.append({"page": pg, "text": l})
        i += 1
    return blocks


def _read_html(path):
    from bs4 import BeautifulSoup
    soup = BeautifulSoup(path.read_bytes(), "html.parser")  # bytes: bs4 honours the declared charset
    root = soup.find("main") or soup.body or soup
    for t in root(["script", "style", "nav", "footer", "header", "form", "noscript"]):
        t.decompose()
    for t in root.select(".wb-inv"):   # screen-reader-only duplicates
        t.decompose()
    for fn in root.select("aside.wb-fnote"):   # footnote block: give it its own heading
        h = soup.new_tag("h2")
        h.string = "Footnotes"
        fn.insert(0, h)
    blocks, skip_section = [], False
    for el in root.find_all(["h2", "h3", "h4", "h5", "h6", "p", "li", "tr", "summary", "dt", "dd", "caption"]):
        if el.name[0] == "h":
            txt = clean(el.get_text(" ", strip=True))
            lvl = int(el.name[1])
            skip_section = txt.lower() in HTML_NAV_H2   # nav/link-list blocks, any heading level
            if skip_section or not txt:
                continue
            blocks.append({"level": lvl - 1, "heading": txt, "anchor": el.get("id")})
            continue
        if skip_section:
            continue
        if el.name in ("p", "li", "dt", "dd", "summary", "caption") and el.find_parent(["td", "th", "tr"]):
            continue
        if el.name == "p" and el.find_parent(["li", "dd", "dt", "summary"]):
            continue
        if el.name == "tr":
            if el.find_parent("tr") is not None:
                continue
            cells = [clean(c.get_text(" ", strip=True)) for c in el.find_all(["th", "td"], recursive=False)]
            txt = " | ".join(c for c in cells if c)
        elif el.name == "li":
            own = [c for c in el.children if not (getattr(c, "name", None) in ("ul", "ol"))]
            txt = clean(" ".join(c.get_text(" ", strip=True) if hasattr(c, "get_text") else str(c) for c in own))
        else:
            txt = clean(el.get_text(" ", strip=True))
        if txt:
            blocks.append({"page": None, "text": txt})
    return blocks


def _read_md(path):
    blocks = []
    for line in path.read_text(encoding="utf-8").splitlines():
        m = re.match(r"^(#{1,6})\s+(.*\S)\s*$", line)
        n = re.match(r"^(\d+(?:\.\d+)*)\.?\s+([A-Z][^\n]{2,90}[^.\s])$", line)   # plain "1. Title" lines
        if n and not m:
            blocks.append({"level": 1 + n.group(1).count("."), "heading": clean(f"{n.group(1)}. {n.group(2)}")})
        elif m:
            blocks.append({"level": len(m.group(1)), "heading": clean(m.group(2))})
        elif line.strip():
            blocks.append({"page": None, "text": clean(line)})
    return blocks


def read_blocks(path):
    s = path.suffix.lower()
    if s == ".pdf":
        return _read_pdf(path)
    if s in (".html", ".htm"):
        return _read_html(path)
    return _read_md(path)


# --------------------------------------------------------------------------- chunking
def chunk_document(blocks, meta) -> list[dict]:
    chunks, stack = [], []          # stack: [(level, heading)]
    seg = []                        # [(page, text)] for the current section
    anchor = [None]

    skip = {x.lower() for x in meta.get("skip_sections", [])}
    is_pdf = any(b.get("page") for b in blocks)
    first_name = "Document information" if is_pdf else "Introduction"

    def path():
        return SEP.join(h for _, h in stack) or first_name

    def flush():
        if not seg:
            return
        text, offs, pos = "", [], 0
        for pg, t in seg:
            offs.append((pos, pg))
            text += t + " "
            pos += len(t) + 1
        seg.clear()
        text = text.strip()
        if any(h.lower() in skip for _, h in stack):   # e.g. boilerplate glossary listed in manifest
            return

        def page_at(o):
            p = offs[0][1]
            for so, pg in offs:
                if so <= o:
                    p = pg
            return p

        base, sec = 0, path()
        while len(text) > MIN_CHARS:
            if len(text) <= MAX_CHARS:
                cut = len(text)
            else:
                cut = max(text.rfind(". ", 0, MAX_CHARS), text.rfind("; ", 0, MAX_CHARS))
                cut = cut + 1 if cut > 400 else (text.rfind(" ", 0, MAX_CHARS) or MAX_CHARS)
            piece = text[:cut].strip()
            if piece:
                chunks.append({
                    "doc_id": meta["doc_id"], "title": meta["title"], "version": meta["version"],
                    "clearance": meta.get("clearance", "public"),
                    "section": sec, "page": page_at(base), "text": piece,
                    "url": (meta.get("source_url", "") + (f"#{anchor[0]}" if anchor[0] else "")) or None,
                })
            base += cut + (len(text[cut:]) - len(text[cut:].lstrip()))
            text = text[cut:].strip()

    for b in blocks:
        if "heading" in b:
            flush()
            while stack and stack[-1][0] >= b["level"]:
                stack.pop()
            stack.append((b["level"], b["heading"]))
            anchor[0] = b.get("anchor")
        else:
            seg.append((b["page"] or 1, b["text"]))
    flush()
    for n, c in enumerate(chunks):
        c["chunk_id"] = f"{meta['doc_id'].replace(' ', '')}-{n:04d}"
        if not is_pdf:
            c["page"] = None
        pg = f", p.{c['page']}" if c["page"] else ""
        c["citation"] = f"{meta['doc_id']} (v{meta['version']}), {c['section']}{pg}"
    return chunks


def main():
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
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
        got = chunk_document(read_blocks(path), meta)
        print(f"{fname}: {len(got)} chunks")
        all_chunks += got
    if not all_chunks:
        sys.exit("No chunks produced.")
    bad = [c["chunk_id"] for c in all_chunks if "\ufffd" in c["text"] or "\ufffd" in c["section"]]
    if bad:
        sys.exit(f"U+FFFD found in chunks: {bad[:5]}")
    with open(config.INDEX_DIR / "chunks.jsonl", "w", encoding="utf-8") as f:
        for c in all_chunks:
            f.write(json.dumps(c, ensure_ascii=False) + "\n")
    vecs = embed([f"{c['section']}\n{c['text']}" for c in all_chunks])
    np.save(config.INDEX_DIR / "vectors.npy", vecs)
    print(f"Indexed {len(all_chunks)} chunks -> {config.INDEX_DIR}")


if __name__ == "__main__":
    main()
