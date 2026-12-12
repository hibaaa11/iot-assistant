import os
import re
from datetime import datetime

import ollama
import psycopg2

MODEL = "llama3.2:3b"


# ---------- Configuration from .env (no extra library needed) ----------
def load_env(path=".env"):
    if os.path.exists(path):
        with open(path, encoding="utf-8") as f:
            for line in f:
                line = line.strip()
                if line and not line.startswith("#") and "=" in line:
                    key, value = line.split("=", 1)
                    os.environ.setdefault(key.strip(), value.strip())


load_env()


def get_connection():
    return psycopg2.connect(
        host=os.getenv("DB_HOST", "localhost"),
        port=os.getenv("DB_PORT", "5433"),
        dbname=os.getenv("DB_NAME", "iot"),
        user=os.getenv("DB_USER", "admin"),
        password=os.getenv("DB_PASSWORD", "admin123"),
    )


# ---------- Prompt ----------
def build_system_prompt():
    today = datetime.now().strftime("%Y-%m-%d")
    return f"""You are a PostgreSQL expert. Write ONE SQL query answering the user's question.

Schema:
  mesures(temps TIMESTAMPTZ, machine TEXT, capteur TEXT, valeur DOUBLE PRECISION)
  machine: 'machine_1', 'machine_2', 'machine_3'
  capteur: 'temperature' (~65C, warn>80, stop>90), 'vibration' (~2, warn>4, stop>6), 'courant' (~12A, warn>16, stop>20)

Facts:
  - Today is {today} (UTC). Data covers the last 21 days up to tomorrow.
  - "today" -> DATE(temps) = CURRENT_DATE; "yesterday" -> DATE(temps) = CURRENT_DATE - 1; "last week" -> temps >= CURRENT_DATE - 7.
  - If an hour is asked (e.g. "2 am"), filter with EXTRACT(HOUR FROM temps) = 2 (use 24h format).

Rules:
  1. Return ONLY the SQL inside a ```sql block. No explanation.
  2. Only SELECT queries. Never modify data.
  3. Specific symptom ("overheat"->'temperature', "spike"->'courant') -> filter capteur. No sensor mentioned ("status","problem") -> GROUP BY capteur with MIN(valeur), MAX(valeur), AVG(valeur).
  4. Single value or yes/no (highest, peak, max, min, avg, how many) -> MUST use MAX, MIN, AVG, or COUNT.
  5. Single day -> DATE(temps) = 'YYYY-MM-DD' or CURRENT_DATE - 1. Date range -> DATE(temps) BETWEEN 'YYYY-MM-DD' AND 'YYYY-MM-DD'.
  6. Use only table mesures.

Examples:

Question: What was the temperature yesterday at 2 am?
```sql
SELECT machine, AVG(valeur) AS avg_temp
FROM mesures
WHERE capteur = 'temperature'
  AND DATE(temps) = CURRENT_DATE - 1
  AND EXTRACT(HOUR FROM temps) = 2
GROUP BY machine;
```

Question: Which machine had the highest vibration over the whole period?
```sql
SELECT machine, MAX(valeur) AS max_vibration
FROM mesures
WHERE capteur = 'vibration'
GROUP BY machine
ORDER BY max_vibration DESC
LIMIT 1;
```

Question: Did machine 2 overheat last week?
```sql
SELECT MAX(valeur) AS max_temp
FROM mesures
WHERE machine = 'machine_2' AND capteur = 'temperature'
  AND temps >= CURRENT_DATE - 7;
```

Question: Did machine 1 have any problem yesterday?
```sql
SELECT capteur, MIN(valeur) AS min_val, MAX(valeur) AS max_val, AVG(valeur) AS avg_val
FROM mesures
WHERE machine = 'machine_1'
  AND DATE(temps) = CURRENT_DATE - 1
GROUP BY capteur;
```
"""


# ---------- LLM calls ----------
def ask_llm(messages, num_predict=160):
    response = ollama.chat(
        model=MODEL,
        messages=messages,
        keep_alive="30m",
        options={"temperature": 0, "num_ctx": 1024, "num_predict": num_predict},
    )
    return response["message"]["content"]


def extract_sql(text):
    match = re.search(r"```(?:sql)?\s*(.*?)```", text, re.DOTALL | re.IGNORECASE)
    sql = match.group(1) if match else text
    return sql.strip()


# ---------- Guardrails ----------
FORBIDDEN = [
    "insert", "update", "delete", "drop", "alter", "create", "grant",
    "revoke", "truncate", "copy", "pg_sleep", "execute", "call",
]


def validate_sql(sql):
    """Return (clean_sql, error). error is None if the query is accepted."""
    clean = sql.strip().rstrip(";").strip()
    lowered = clean.lower()

    if not (lowered.startswith("select") or lowered.startswith("with")):
        return None, "Only SELECT queries are allowed."
    if ";" in clean:
        return None, "Only one statement is allowed."
    if "--" in clean or "/*" in clean:
        return None, "SQL comments are not allowed."
    for word in FORBIDDEN:
        if re.search(rf"\b{word}\b", lowered):
            return None, f"Forbidden keyword: {word}."
    if "mesures" not in lowered:
        return None, "The query must use the table mesures."
    if not re.search(r"\blimit\b", lowered):
        clean += " LIMIT 100"
    return clean, None


# ---------- Execution ----------
def run_sql(sql):
    conn = get_connection()
    try:
        conn.set_session(readonly=True, autocommit=True)
        with conn.cursor() as cur:
            cur.execute(sql)
            columns = [d[0] for d in cur.description]
            rows = cur.fetchall()
        return columns, rows
    finally:
        conn.close()


def format_value(v):
    if isinstance(v, float):
        return str(round(v, 2))
    return str(v)


def format_result(columns, rows, max_rows=20):
    lines = [" | ".join(columns)]
    for row in rows[:max_rows]:
        lines.append(" | ".join(format_value(v) for v in row))
    if len(rows) > max_rows:
        lines.append(f"... ({len(rows)} rows in total)")
    return "\n".join(lines)


# ---------- Full pipeline ----------
def ask(question):
    result = {"question": question, "sql": None, "answer": None, "error": None}

    messages = [
        {"role": "system", "content": build_system_prompt()},
        {"role": "user", "content": question},
    ]

    columns, rows, sql = None, None, None
    last_error = None

    for attempt in range(2):  # one retry if the SQL fails
        raw = ask_llm(messages)
        candidate = extract_sql(raw)
        sql, error = validate_sql(candidate)

        if error is None:
            try:
                columns, rows = run_sql(sql)
                result["sql"] = sql
                last_error = None
                break
            except Exception as exc:
                last_error = str(exc).strip()
                result["sql"] = sql
        else:
            last_error = error
            result["sql"] = candidate

        messages.append({"role": "assistant", "content": raw})
        messages.append({
            "role": "user",
            "content": f"That query failed: {last_error}\nWrite a corrected SQL query. Return ONLY the SQL in a ```sql block.",
        })

    if last_error is not None:
        result["error"] = last_error
        result["answer"] = "I could not produce a valid query for this question."
        return result

    if not rows:
        result["answer"] = "The query returned no data."
        return result

    explain_prompt = (
        "You are given the final result of a database query that already answers the question. "
        "The query was already filtered and sorted, so the rows shown are the answer: "
        "do not comment on how many rows there are and do not say that data is missing.\n"
        "Reference thresholds: temperature normal ~65 C (warning > 80, stop > 90); "
        "vibration normal ~2 mm/s (warning > 4, stop > 6); courant normal ~12 A (warning > 16, stop > 20).\n"
        "Write one or two short sentences that state the answer directly, "
        "quoting the machine names and values exactly as they appear in the data "
        "(only mention a date if a date is in the Result; never write '[date]' or invent a date). "
        "Answer in the same language as the question.\n\n"
        f"Question: {question}\n\n"
        f"SQL used:\n{sql}\n\n"
        f"Result:\n{format_result(columns, rows)}"
    )
    result["answer"] = ask_llm([{"role": "user", "content": explain_prompt}]).strip()
    return result


if __name__ == "__main__":
    print("Assistant ready. Type a question (or 'quit').")
    while True:
        q = input("\nQuestion > ").strip()
        if q.lower() in ("quit", "exit", ""):
            break
        r = ask(q)
        print(f"\nSQL: {r['sql']}")
        if r["error"]:
            print(f"Error: {r['error']}")
        print(f"Answer: {r['answer']}")