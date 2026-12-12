import re
import time

import ollama

import rag
import sql_agent

MODEL = "llama3.2:3b"

# Fast deterministic regexes for zero-latency routing & normalization (FR + EN)
FRENCH_HINT_RE = re.compile(
    r"\b(est[- ]ce|quel|quelle|quels|quelles|comment|pourquoi|combien|hier|aujourd|semaine|derni[eè]re|travail\w*|fonctionn\w*|souci|panne|probl[eè]me|temp[eé]rature|courant|surchauffe|alerte|seuils?|proc[eé]dure|faire|dois|faut|donne|affiche|combien|derniers?)\b",
    re.IGNORECASE,
)

DATA_RE = re.compile(
    r"\b(machine[_\s]?[123]|temp[eé]rature|vibration|courant|current|max|min|avg|moyenne|hier|yesterday|semaine|week|dernier|derni[eè]re|last|today|aujourd|travail\w*|fonctionn\w*|worked|panne|souci|problem|overheat\w*|surchauff\w*|alert\w*|historique|history|delete|supprim\w*|combien|how many|count)\b",
    re.IGNORECASE,
)

DOCS_RE = re.compile(
    r"\b((what|why)\s+(should\s+i|i\s+should|to)\s+do|how\s+to|procedure|proc[eé]dure|que\s+faire|quoi\s+faire|comment\s+(r[eé]gler|faire|arr[eê]ter)|seuil|threshold|contact|safety|s[eé]curit[eé]|r[eè]gle|rule|action|check|v[eé]rifier|recipe|tiramisu)\b",
    re.IGNORECASE,
)


# Lightweight zero-LLM bilingual term normalization for SQL & RAG retrieval
NORMALIZE_SUBS = [
    (re.compile(r"\bmachine[\s_-]*([123])\b", re.IGNORECASE), r"machine_\1"),
    (re.compile(r"\b(la\s+)?semaine\s+derni[eè]re\b", re.IGNORECASE), "last week"),
    (re.compile(r"\b(les?\s+)?(\d+)\s+derniers?\s+jours?\b", re.IGNORECASE), r"last \2 days"),
    (re.compile(r"\bhier\b", re.IGNORECASE), "yesterday"),
    (re.compile(r"\baujourd['’]?hui\b", re.IGNORECASE), "today"),
    (re.compile(r"\btemp[eé]rature\b", re.IGNORECASE), "temperature"),
    (re.compile(r"\bcourant\b", re.IGNORECASE), "courant (current)"),
    (re.compile(r"\bsurchauffe\b", re.IGNORECASE), "overheat"),
]

FALLBACK_ROUTER_PROMPT = (
    "Classify the IoT question into ONE word: data (sensor readings/history/DB), "
    "docs (procedures/rules/general), or both. Reply ONLY with: data, docs, or both."
)


def is_french(text):
    return bool(FRENCH_HINT_RE.search(text))


def fast_normalize(question):
    """Instant regex normalization (0 ms) so SQL/RAG see exact machine IDs & English time hints."""
    q = question
    for pattern, repl in NORMALIZE_SUBS:
        q = pattern.sub(repl, q)
    return q


def fast_choose_route(question):
    """Deterministic keyword router (0 ms). Calls Ollama ONLY if intent is completely ambiguous."""
    has_data = bool(DATA_RE.search(question))
    has_docs = bool(DOCS_RE.search(question))

    if has_data and has_docs:
        return "both"
    if has_data:
        return "data"
    if has_docs:
        return "docs"

    # Ambiguous query fallback (rare)
    response = ollama.chat(
        model=MODEL,
        messages=[
            {"role": "system", "content": FALLBACK_ROUTER_PROMPT},
            {"role": "user", "content": question},
        ],
        keep_alive="30m",
        options={"temperature": 0, "num_ctx": 512, "num_predict": 4},
    )
    label = response["message"]["content"].strip().lower()
    for route in ("both", "data", "docs"):
        if route in label:
            return route
    return "docs"


def ask(question):
    start = time.time()
    french = is_french(question)
    norm_q = fast_normalize(question)
    route = fast_choose_route(norm_q)

    # Instruct downstream SQL/RAG agent to answer directly in the user's language (no extra translation pass)
    lang_hint = " (Réponds brièvement en français.)" if french else ""
    agent_question = norm_q + lang_hint

    out = {
        "question": question,
        "route": route,
        "sql": None,
        "sources": [],
        "error": None,
        "answer": "",
    }
    parts = []

    if route in ("data", "both"):
        r = sql_agent.ask(agent_question)
        out["sql"] = r["sql"]
        out["error"] = r["error"]
        prefix = ("Données : " if french else "Data: ") if route == "both" else ""
        parts.append(prefix + r["answer"])

    if route in ("docs", "both"):
        d = rag.answer_from_docs(agent_question)
        out["sources"] = d["sources"]
        prefix = ("Procédure : " if french else "Procedure: ") if route == "both" else ""
        parts.append(prefix + d["answer"])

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