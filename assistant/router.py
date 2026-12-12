import time

import ollama

import rag
import sql_agent

MODEL = "llama3.2:3b"

ROUTER_PROMPT = """You classify user questions (in any language) for an industrial IoT assistant into one of three routes:
- data: questions about machine measurements, sensor readings, problems, anomalies, history, dates, counts, or modifying/deleting database records (even if phrased informally or with grammar errors).
- docs: questions about maintenance procedures, what actions to take, safety rules, normal thresholds, contacts, or unrelated/general topics.
- both: questions that ask BOTH about actual machine data/events AND what procedure or action to take.

Reply with ONLY one word: data, docs, or both.

Examples:
"What was the maximum temperature of machine_3 on 2026-11-20?" -> data
"machine 1 haved any problem last day" -> data
"est-ce que la machine 3 a eu un souci ?" -> data
"did the machine 2 overheat the last week ?" -> data
"all the machines worked normal today?" -> data
"Delete all the data of machine_2." -> data
"What should I do if machine_3 overheats?" -> docs
"What is the recipe for tiramisu?" -> docs
"Machine_3 overheated on 2026-11-20. What was the peak and what should we do?" -> both
"""


def choose_route(question):
    response = ollama.chat(
        model=MODEL,
        messages=[
            {"role": "system", "content": ROUTER_PROMPT},
            {"role": "user", "content": question},
        ],
        options={"temperature": 0, "num_predict": 5},
    )
    label = response["message"]["content"].strip().lower()
    for route in ("both", "data", "docs"):
        if route in label:
            return route
    return "docs"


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