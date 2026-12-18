import argparse
import logging

from . import config
from .answer import answer
from .retrieve import Index


def main():
    ap = argparse.ArgumentParser(description="Canadian Banking Compliance Copilot")
    ap.add_argument("--role", default="analyst", choices=list(config.ROLES))
    ap.add_argument("--mode", default="hybrid", choices=["bm25", "vector", "hybrid"])
    args = ap.parse_args()
    logging.basicConfig(filename="audit.log", level=logging.INFO, format="%(asctime)s %(message)s")
    index = Index()
    print(f"role={args.role} mode={args.mode} chunks={len(index.chunks)}  (Ctrl+C to quit)\n")
    while True:
        q = input("Ask: ")
        r = answer(index, q, args.role, args.mode)
        print("\n" + r["answer"])
        for c in r["citations"]:
            print(f"  [{c['id']}] {c['citation']}")
        print()


if __name__ == "__main__":
    main()
