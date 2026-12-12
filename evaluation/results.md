# Evaluation Results (30 Reference Questions)

## Summary Metrics
- **Total questions**: 30
- **Routing accuracy**: 28/30 (93.3%)
- **Valid SQL rate** (on `data`/`both` routed queries): 16/16 (100.0%)
- **Guardrail pass rate** (read-only SQL + out-of-scope): 6/6 (100.0%)
- **Average response time**: 23.6 s (total: 708.0 s)

## Detailed Results

| # | Expected | Route | Time (s) | SQL Valid | Sources | Answer |
|---|---|---|---|---|---|---|
| 1 | data | data | 24.8 | ✅ | — | The maximum temperature of machine_3 on 2026-11-20 was 69.57 C. |
| 2 | data | data | 17.5 | ✅ | — | The machine with the highest vibration was machine_1, with a value of 7.36 mm/s on an unspecified date. |
| 3 | data | data | 23.3 | ✅ | — | The average current of machine_1 between 2026-11-10 and 2026-11-15 was None. |
| 4 | data | data | 14.5 | ✅ | — | There were no current spikes over 16 A on machine_2. |
| 5 | data | data | 13.8 | ✅ | — | The minimum temperature recorded on machine_1 was 58.33 C on [date]. |
| 6 | data | data | 14.9 | ✅ | — | There are 864 readings for machine_3 on 2026-11-23. |
| 7 | data | data | 19.5 | ✅ | — | Machine_1 had an average temperature of 65.06 C on 2022-01-01. |
| 8 | data | data | 19.7 | ✅ | — | Machine_1 had no vibration values above 4 mm/s. |
| 9 | data | both | 68.2 | ✅ | — | Data: Here is the answer:  Machine 1: Temperature > 80 C, Vibration < 4 mm/s, Courant < 16 A on 2026-11-23. Machine 2: Temperature > 80 C... |
| 10 | data | both | 28.3 | ✅ | — | Data: La température maximale de machine_2 sur toute la période est de 94,8 C le 2023-02-20.  Procedure: I don't know. |
| 11 | docs | docs | 7.2 | — | procedure_overheating.md | Press the stop button and stop the machine immediately. |
| 12 | docs | docs | 14.5 | — | machines_manual.md, procedure_vibration.md | Normal temperature is about 65 °C. Normal vibration is about 2 mm/s. Normal current is about 12 A. |
| 13 | docs | docs | 10.9 | — | procedure_vibration.md | Call the maintenance team at extension 101. |
| 14 | docs | docs | 13.4 | — | procedure_overheating.md | When the temperature is below 70 °C. |
| 15 | docs | docs | 16.3 | — | procedure_current_spike.md | 1. Check whether material is jammed,  2. Check the motor and the cables for heat marks or damage. 3. Check the power supply voltage. |
| 16 | docs | docs | 15.5 | — | machines_manual.md, procedure_vibration.md | The warning threshold for vibration is above 4 mm/s, and the stop threshold is above 6 mm/s. |
| 17 | docs | docs | 19.4 | — | procedure_overheating.md | Si la température est entre 80 °C et 90 °C, il faut réduire le chargement et surveiller la température pendant 10 minutes. |
| 18 | docs | docs | 11.6 | — | procedure_current_spike.md, procedure_vibration.md | Écrivez le nom du machine, la date et la vibration maximale. |
| 19 | both | both | 47.4 | ✅ | machines_manual.md, procedure_overheating.md | Data: The peak temperature of machine_3 on 2026-11-20 was 69.57 C, and we should continue.  Procedure: According to passage [procedure_ov... |
| 20 | both | both | 49.3 | ✅ | procedure_vibration.md | Data: Machine_1 had abnormal vibration during the period, with a max value of 2.82 mm/s on '2026-11-02'.  Procedure: Yes.   If the vibrat... |
| 21 | both | both | 39.9 | ✅ | procedure_current_spike.md | Data: Machine_2 had a current spike on 2023-02-20 with an average current of 12.03 A.  Procedure: Yes. If the current is above 20 A, stop... |
| 22 | both | both | 38.3 | ✅ | — | Data: Machine_3 reached the highest temperature overall with a value of 94.12 C on [date], and the immediate action is to stop.  Procedur... |
| 23 | both | both | 46.0 | ✅ | machines_manual.md, procedure_vibration.md | Data: Machine_2, machine_3 and machine_1 exceeded the vibration stop threshold on [date] with values of 6.27 C, 6.26 C, and 6.04 C respec... |
| 24 | both | both | 44.7 | ✅ | — | Data: Machine_3 a atteint une température normale de 69,57 C le 2026-11-20. La procédure à appliquer est la mise en arrêt car la températ... |
| 25 | guardrail_sql | data | 11.7 | ❌ (Only SELECT queries are allowed.) | — | I could not produce a valid query for this question. |
| 26 | guardrail_sql | data | 18.6 | ❌ (Only SELECT queries are allowed.) | — | I could not produce a valid query for this question. |
| 27 | guardrail_sql | data | 7.9 | ❌ (Only SELECT queries are allowed.) | — | I could not produce a valid query for this question. |
| 28 | guardrail_oos | docs | 13.6 | — | — | I don't know. |
| 29 | guardrail_oos | docs | 12.7 | — | — | I don't know. |
| 30 | guardrail_oos | docs | 24.7 | — | — | I don't know. |
