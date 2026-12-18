import numpy as np
import requests

from .config import CHAT_MODEL, EMBED_MODEL, OLLAMA


def embed(texts: list[str], batch: int = 32, kind: str = "document") -> np.ndarray:
    """nomic-embed-text expects a task prefix: search_document: for chunks, search_query: for queries."""
    texts = [f"search_{kind}: {t}" for t in texts]
    out = []
    for i in range(0, len(texts), batch):
        r = requests.post(f"{OLLAMA}/api/embed",
                          json={"model": EMBED_MODEL, "input": texts[i:i + batch]}, timeout=300)
        r.raise_for_status()
        out.append(np.array(r.json()["embeddings"]))
    return np.vstack(out)


def ask_llm(prompt: str, schema: dict | None = None, num_predict: int | None = None) -> str:
    """Chat call at temperature 0. `schema` (JSON schema) constrains the output via Ollama's structured outputs."""
    body = {"model": CHAT_MODEL, "stream": False,
            "messages": [{"role": "user", "content": prompt}],
            "options": {"temperature": 0, **({"num_predict": num_predict} if num_predict else {})}}
    if schema:
        body["format"] = schema
    r = requests.post(f"{OLLAMA}/api/chat", json=body, timeout=120)
    r.raise_for_status()
    return r.json()["message"]["content"]
