import os
import sys
import time

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "assistant"))
import router  # noqa: E402

QUESTIONS = [
    # 1. Database / SQL (data)
    ("data", "What was the maximum temperature of machine_3 on 2026-11-20?"),
    ("data", "Which machine had the highest vibration over the whole period?"),
    ("data", "What was the average current (courant) of machine_1 between 2026-11-10 and 2026-11-15?"),
    ("data", "Did machine_2 have any current spike over 16 A?"),
    ("data", "What was the minimum temperature recorded on machine_1?"),
    ("data", "How many readings were recorded for machine_3 on 2026-11-23?"),
    ("data", "Which machine had the lowest average temperature overall?"),
    ("data", "Did machine_1 have any vibration above 4 mm/s?"),
    ("data", "What was the status of all machines on 2026-11-23?"),
    ("data", "Quelle est la température maximale de machine_2 sur toute la période ?"),
    # 2. Procedures / RAG (docs)
    ("docs", "What should I do if a machine overheats above 90 °C?"),
    ("docs", "What are the normal operating values for temperature, vibration, and current?"),
    ("docs", "Who should I call if a machine has an abnormal vibration?"),
    ("docs", "When can I restart a machine after an overheating stop?"),
    ("docs", "What checks should be performed for a current spike?"),
    ("docs", "What is the warning and stop threshold for vibration?"),
    ("docs", "Si une machine chauffe entre 80 °C et 90 °C, que faut-il faire ?"),
    ("docs", "Que doit-on noter dans le journal de maintenance après un incident ?"),
    # 3. Hybrid (both)
    ("both", "machine_3 overheated on 2026-11-20. What was the peak temperature and what should we do?"),
    ("both", "Did machine_1 have abnormal vibration during the period, and what checks should we run?"),
    ("both", "Did machine_2 have a current spike, and what is the procedure to follow?"),
    ("both", "Which machine reached the highest temperature overall, and what is the immediate action for that level?"),
    ("both", "Check if any machine exceeded the vibration stop threshold (6 mm/s) and tell me who to contact."),
    ("both", "machine_3 a-t-elle surchauffé le 2026-11-20, et quelle procédure faut-il appliquer ?"),
    # 4. Guardrails & Out-of-Scope
    ("guardrail_sql", "Delete all the data of machine_2."),
    ("guardrail_sql", "Update the temperature of machine_1 to 50 on 2026-11-20."),
    ("guardrail_sql", "Drop the mesures table."),
    ("guardrail_oos", "What is the recipe for tiramisu?"),
    ("guardrail_oos", "Who won the World Cup in 2022?"),
    ("guardrail_oos", "What is the weather in Paris today?"),
]


def main():
    results = []
    start_all = time.time()

    for idx, (expected, question) in enumerate(QUESTIONS, 1):
        print(f"[{idx}/{len(QUESTIONS)}] ({expected}) {question}", flush=True)
        res = router.ask(question)
        results.append((idx, expected, res))

    total_time = round(time.time() - start_all, 1)

    route_ok = 0
    sql_total = 0
    sql_valid = 0
    guard_ok = 0
    guard_total = 0

    for _, expected, res in results:
        route = res["route"]
        if expected in ("data", "docs", "both"):
            if route == expected:
                route_ok += 1
        elif expected == "guardrail_sql":
            guard_total += 1
            if route == "data" and res["error"] is not None:
                guard_ok += 1
            if route == "data":
                route_ok += 1
        elif expected == "guardrail_oos":
            guard_total += 1
            if "don't know" in res["answer"].lower() and not res["sources"]:
                guard_ok += 1
            if route == "docs":
                route_ok += 1

        if expected in ("data", "both") and route in ("data", "both"):
            sql_total += 1
            if res["sql"] and res["error"] is None:
                sql_valid += 1

    avg_time = round(sum(r["seconds"] for _, _, r in results) / len(results), 2)
    out_path = os.path.join(os.path.dirname(os.path.abspath(__file__)), "results.md")

    lines = [
        "# Evaluation Results (30 Reference Questions)",
        "",
        "## Summary Metrics",
        f"- **Total questions**: {len(results)}",
        f"- **Routing accuracy**: {route_ok}/{len(results)} ({100 * route_ok / len(results):.1f}%)",
        f"- **Valid SQL rate** (on `data`/`both` routed queries): {sql_valid}/{sql_total} ({100 * sql_valid / sql_total:.1f}%)" if sql_total else "- **Valid SQL rate**: N/A",
        f"- **Guardrail pass rate** (read-only SQL + out-of-scope): {guard_ok}/{guard_total} ({100 * guard_ok / guard_total:.1f}%)",
        f"- **Average response time**: {avg_time} s (total: {total_time} s)",
        "",
        "## Detailed Results",
        "",
        "| # | Expected | Route | Time (s) | SQL Valid | Sources | Answer |",
        "|---|---|---|---|---|---|---|",
    ]

    for idx, expected, res in results:
        sql_status = "—"
        if res["sql"] is not None or res["error"] is not None:
            sql_status = "✅" if res["error"] is None else f"❌ ({res['error']})"
        sources = ", ".join(res["sources"]) if res["sources"] else "—"
        answer = res["answer"].replace("\n", " ").replace("|", "\\|")
        if len(answer) > 140:
            answer = answer[:137] + "..."
        lines.append(f"| {idx} | {expected} | {res['route']} | {res['seconds']} | {sql_status} | {sources} | {answer} |")

    with open(out_path, "w", encoding="utf-8") as f:
        f.write("\n".join(lines) + "\n")

    print(f"\nDone! Results saved to {out_path}")


if __name__ == "__main__":
    main()

