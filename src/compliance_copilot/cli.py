import argparse
import logging
import sys

from . import config
from .answer import answer
from .retrieve import Index


def main():
    ap = argparse.ArgumentParser(description="Canadian Banking Compliance Copilot")
    ap.add_argument("--role", default="analyst", choices=list(config.ROLES))
    ap.add_argument("--mode", default=config.DEFAULT_MODE, choices=["bm25", "vector", "hybrid"])
    args = ap.parse_args()
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    logging.basicConfig(filename="audit.log", level=logging.INFO, format="%(asctime)s %(message)s")
    index = Index()
    print(f"role={args.role} mode={args.mode} chunks={len(index.chunks)}  (Ctrl+C to quit)\n")
    while True:
        try:
            q = input("Ask: ")
        except (EOFError, KeyboardInterrupt):
            print()
            break
        if not q.strip():
            continue
        r = answer(index, q, args.role, args.mode)
        print("\n" + r["answer"])
        for c in r["citations"]:
            print(f"  [{c['id']}] {c['citation']}")
        print()


if __name__ == "__main__":
    main()
