import json
import math
import os
import sys
from glob import glob

import ollama

MODEL = "llama3.2:3b"
EMBED_MODEL = "nomic-embed-text"
DOCS_DIR = "docs"
INDEX_FILE = "rag_index.json"
TOP_K = 3
MAX_DISTANCE = 0.6   # passages farther than this are considered not relevant


def embed(texts):
    return ollama.embed(model=EMBED_MODEL, input=texts, keep_alive="30m")["embeddings"]


def cosine_distance(a, b):
    dot = sum(x * y for x, y in zip(a, b))
    norm_a = math.sqrt(sum(x * x for x in a))
    norm_b = math.sqrt(sum(y * y for y in b))
    if norm_a == 0 or norm_b == 0:
        return 1.0
    return 1.0 - dot / (norm_a * norm_b)


def split_document(path):
    """Return (title, chunks). One chunk per '## ' section."""
    with open(path, encoding="utf-8") as f:
        lines = f.read().splitlines()
    title = lines[0].lstrip("# ").strip()
    chunks, current = [], []
    for line in lines[1:]:
        if line.startswith("## ") and current:
            chunks.append("\n".join(current).strip())
            current = []
        current.append(line)
    if current:
        chunks.append("\n".join(current).strip())
    return title, [c for c in chunks if c]


def index_documents():
    passages = []
    for path in sorted(glob(os.path.join(DOCS_DIR, "*.md"))):
        name = os.path.basename(path)
        title, chunks = split_document(path)
        for i, chunk in enumerate(chunks):
            passages.append({"id": f"{name}-{i}", "source": name, "text": f"{title}\n{chunk}"})

    embeddings = embed(["search_document: " + p["text"] for p in passages])
    for p, e in zip(passages, embeddings):
        p["embedding"] = e

    with open(INDEX_FILE, "w", encoding="utf-8") as f:
        json.dump(passages, f)
    print(f"Indexed {len(passages)} passages from {len(set(p['source'] for p in passages))} documents.")


_INDEX_CACHE = None


def load_index():
    global _INDEX_CACHE
    if _INDEX_CACHE is not None:
        return _INDEX_CACHE
    if not os.path.exists(INDEX_FILE):
        raise FileNotFoundError("No index found. Run: python assistant\\rag.py --index")
    with open(INDEX_FILE, encoding="utf-8") as f:
        _INDEX_CACHE = json.load(f)
    return _INDEX_CACHE


_NON_EN_HINTS = (
    "quel", "quelle", "quels", "quelles", "quoi", "comment", "pourquoi", "quand",
    "est-ce", "faut", "faire", "chauffe", "surchauffe", "courant",
    "que ", "si ", "les ", "des ", "une ", "pour ", "dans ", "avec ",
)


def needs_translation(question):
    """Fast check so English queries skip an extra LLM translation call."""
    if not question.isascii():
        return True
    low = f" {question.lower()} "
    return any(hint in low for hint in _NON_EN_HINTS)


def to_english_query(question):
    """Translate the search query to English so it matches the English document index."""
    if not needs_translation(question):
        return question
    response = ollama.chat(
        model=MODEL,
        messages=[{
            "role": "user",
            "content": (
                "Translate the following question to English for document search. "
                "If it is already in English, return it unchanged. "
                "Reply with ONLY the translated question, nothing else.\n\n"
                f"{question}"
            ),
        }],
        keep_alive="30m",
        options={"temperature": 0, "num_ctx": 1024, "num_predict": 40},
    )
    return response["message"]["content"].strip() or question


def retrieve(question):
    passages = load_index()
    search_query = to_english_query(question)
    q_emb = embed(["search_query: " + search_query])[0]
    scored = [
        {"text": p["text"], "source": p["source"], "distance": cosine_distance(q_emb, p["embedding"])}
        for p in passages
    ]
    scored.sort(key=lambda h: h["distance"])
    return scored[:TOP_K]


def answer_from_docs(question):
    hits = retrieve(question)
    relevant = [h for h in hits if h["distance"] <= MAX_DISTANCE]

    if not relevant:
        return {"answer": "I don't know: no relevant document found.", "sources": [], "hits": hits}

    context = "\n\n".join(f"[{h['source']}]\n{h['text']}" for h in relevant)
    prompt = (
        "Answer the question using ONLY the passages below. "
        "If the passages do not contain the answer, reply exactly: I don't know. "
        "Be short and precise, and keep numbers and thresholds exactly as written. "
        "Answer in the same language as the question.\n\n"
        f"Passages:\n{context}\n\nQuestion: {question}"
    )
    response = ollama.chat(
        model=MODEL,
        messages=[{"role": "user", "content": prompt}],
        keep_alive="30m",
        options={"temperature": 0, "num_ctx": 1024, "num_predict": 120},
    )
    text = response["message"]["content"].strip()

    if text.lower().startswith("i don't know"):
        sources = []
    else:
        sources = sorted({h["source"] for h in relevant})
    return {"answer": text, "sources": sources, "hits": hits}


if __name__ == "__main__":
    if "--index" in sys.argv:
        index_documents()
    else:
        print("Document assistant ready. Type a question (or 'quit').")
        while True:
            q = input("\nQuestion > ").strip()
            if q.lower() in ("quit", "exit", ""):
                break
            r = answer_from_docs(q)
            print("\nRetrieved:")
            for h in r["hits"]:
                print(f"  {h['source']}  (distance {h['distance']:.2f})")
            print(f"\nAnswer: {r['answer']}")
            if r["sources"]:
                print("Sources: " + ", ".join(r["sources"]))