import re
import time

import rag
import sql_agent

DATE_PATTERN = re.compile(r"\b20\d\d-\d\d-\d\d\b")

# Words showing the user wants figures from the database
DATA_WORDS = [
    "maximum", "minimum", "average", "highest", "lowest", "peak", "how many",
    "which machine", "delete", "drop", "remove all", "update the",
    "moyenne", "maximale", "minimale", "le plus", "quelle machine", "combien",
    "supprim", "efface",
]

# Words showing the user wants a procedure, a rule or a threshold from the documents
DOC_WORDS = [
    "what should", "what to do", "what do we do", "procedure", "how to", "how do",
    "who can", "who should", "threshold", "normal", "stop level", "must be stopped",
    "contact", "extension", "restart", "bearing", "safety", "manual", "maintenance",
    "que faire", "procédure", "qui peut", "seuil", "redémarr", "contact",
]


def choose_route(question):
    q = question.lower()
    has_data = bool(DATE_PATTERN.search(q)) or any(w in q for w in DATA_WORDS)
    has_docs = any(w in q for w in DOC_WORDS)

    if has_data and has_docs:
        return "both"
    if has_data:
        return "data"
    return "docs"   # default: the RAG answers "I don't know" if nothing is relevant


def ask(question):
    start = time.time()
    route = choose_route(question)
    out = {"question": question, "route": route, "sql": None,
           "sources": [], "error": None, "answer": ""}
    parts = []

    if route in ("data", "both"):
        r = sql_agent.ask(question)
        out["sql"] = r["sql"]
        out["error"] = r["error"]
        parts.append(("Data: " if route == "both" else "") + r["answer"])

    if route in ("docs", "both"):
        d = rag.answer_from_docs(question)
        out["sources"] = d["sources"]
        parts.append(("Procedure: " if route == "both" else "") + d["answer"])

    out["answer"] = "\n\n".join(parts)
    out["seconds"] = round(time.time() - start, 1)
    return out


if __name__ == "__main__":
    print("Assistant ready. Type a question (or 'quit').")
    while True:
        q = input("\nQuestion > ").strip()
        if q.lower() in ("quit", "exit", ""):
            break
        r = ask(q)
        print(f"\nRoute: {r['route']}")
        if r["sql"]:
            print(f"SQL: {r['sql']}")
        if r["error"]:
            print(f"Error: {r['error']}")
        print(f"Answer: {r['answer']}")
        if r["sources"]:
            print("Sources: " + ", ".join(r["sources"]))
        print(f"Time: {r['seconds']} s")