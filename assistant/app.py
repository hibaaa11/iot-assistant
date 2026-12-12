import os
import re
import sys
from datetime import datetime, timezone
from urllib.error import URLError
from urllib.request import urlopen

import altair as alt
import pandas as pd
import streamlit as st

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import router  # noqa: E402
import sql_agent  # noqa: E402

ROOT_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DOCS_DIR = os.path.join(ROOT_DIR, "docs")
MACHINES = ["machine_1", "machine_2", "machine_3"]
TELEMETRY_STALE_SECONDS = int(os.getenv("TELEMETRY_STALE_SECONDS", "300"))
GRAFANA_URL = os.getenv("GRAFANA_URL", "http://localhost:3000").rstrip("/")
GRAFANA_PANELS = {
    "Temperature": ("adc8nhv", 2),
    "Vibration": ("adbjg2p", 1),
    "Courant": ("adq76bb", 1),
}

st.set_page_config(page_title="IoT operations assistant", layout="wide")

EXAMPLES = [
    "What was the maximum temperature of machine_3 on 2026-11-20?",
    "Which machine had the highest vibration over the whole period?",
    "What should I do if machine_3 overheats?",
    "Machine_3 overheated on 2026-11-20. What was the peak and what should we do?",
    "Delete all the data of machine_2.",
    "What is the recipe for tiramisu?",
]


@st.cache_data(ttl=2, show_spinner=False)
def fetch_machine_telemetry():
    machines = {machine: {} for machine in MACHINES}
    connection = None
    try:
        connection = sql_agent.get_connection()
        with connection.cursor() as cursor:
            cursor.execute(
                """
                SELECT machine, capteur, temps, valeur, source, reading_rank
                FROM (
                    SELECT machine, capteur, temps, valeur, source,
                           row_number() OVER (
                               PARTITION BY machine, capteur ORDER BY temps DESC
                           ) AS reading_rank
                    FROM mesures
                    WHERE capteur IN ('temperature', 'vibration')
                ) AS recent
                WHERE reading_rank <= 2
                ORDER BY machine, capteur, reading_rank
                """
            )
            rows = cursor.fetchall()

        for machine, sensor, measured_at, value, source, _rank in rows:
            machines[machine].setdefault(sensor, []).append(
                {
                    "time": measured_at,
                    "value": float(value),
                    "source": source or "legacy",
                }
            )

        now = datetime.now(timezone.utc)
        for readings in machines.values():
            temperatures = readings.get("temperature", [])
            latest_temperature = temperatures[0] if temperatures else None
            previous_temperature = temperatures[1] if len(temperatures) > 1 else None
            if latest_temperature:
                measured_at = latest_temperature["time"]
                if measured_at.tzinfo is None:
                    measured_at = measured_at.replace(tzinfo=timezone.utc)
                age = (now - measured_at).total_seconds()
                source = latest_temperature["source"]
                if source == "simulator":
                    status = "Simulated"
                elif source == "legacy":
                    status = "Unverified"
                elif age > TELEMETRY_STALE_SECONDS:
                    status = "Stale"
                elif latest_temperature["value"] > 80:
                    status = "Alert"
                else:
                    status = "Normal"
                readings["status"] = status
                readings["temp_delta"] = (
                    latest_temperature["value"] - previous_temperature["value"]
                    if previous_temperature
                    else None
                )
            else:
                readings["status"] = "Offline"
                readings["temp_delta"] = None

        return {"machines": machines, "error": None}
    except Exception as error:
        return {"machines": machines, "error": str(error)}
    finally:
        if connection is not None:
            connection.close()


@st.cache_data(ttl=2, show_spinner=False)
def fetch_temperature_history(selected_machines):
    connection = None
    try:
        connection = sql_agent.get_connection()
        with connection.cursor() as cursor:
            cursor.execute(
                """
                SELECT date_trunc('minute', temps) AS measured_at,
                       machine,
                       avg(valeur) AS temperature
                FROM mesures
                WHERE capteur = 'temperature'
                  AND temps >= now() - interval '24 hours'
                  AND machine = ANY(%s)
                GROUP BY 1, 2
                ORDER BY 1, 2
                """,
                (list(selected_machines),),
            )
            rows = cursor.fetchall()
        return pd.DataFrame(rows, columns=["measured_at", "machine", "temperature"])
    except Exception:
        return pd.DataFrame(columns=["measured_at", "machine", "temperature"])
    finally:
        if connection is not None:
            connection.close()


def read_markdown_source(source):
    path = os.path.join(DOCS_DIR, os.path.basename(source))
    if not os.path.isfile(path):
        return None
    with open(path, encoding="utf-8") as markdown_file:
        return markdown_file.read()


def get_active_procedures():
    for message in reversed(st.session_state.messages):
        result = message.get("result")
        if message["role"] == "assistant" and result and result.get("sources"):
            return result["sources"]
    return []


def render_temperature_chart(question):
    if not re.search(r"temp|overheat|heat|chauff|chaud|°c", question, re.IGNORECASE):
        return

    mentioned_machines = [
        machine
        for machine in MACHINES
        if re.search(rf"\b{machine.replace('_', r'[_ ]?')}\b", question, re.IGNORECASE)
    ]
    selected_machines = mentioned_machines or MACHINES
    history = fetch_temperature_history(tuple(selected_machines))
    if history.empty:
        st.caption("No recent temperature history is available for this chart.")
        return

    temperature_lines = alt.Chart(history).mark_line().encode(
        x=alt.X("measured_at:T", title="Time"),
        y=alt.Y("temperature:Q", title="Temperature (°C)"),
        color=alt.Color("machine:N", title="Machine"),
        tooltip=["measured_at:T", "machine:N", alt.Tooltip("temperature:Q", format=".1f")],
    )
    threshold = alt.Chart(pd.DataFrame({"threshold": [80]})).mark_rule(
        color="#F59E0B",
        strokeDash=[6, 4],
    ).encode(y=alt.Y("threshold:Q"))
    st.altair_chart(temperature_lines + threshold, width="stretch")


def source_label(result):
    sources = result.get("sources", [])
    if result.get("sql") and sources:
        return "TimescaleDB + " + ", ".join(sources)
    if result.get("sql"):
        return "TimescaleDB"
    return ", ".join(sources) if sources else "No source"


def render_assistant_message(message):
    result = message.get("result", {})
    st.markdown(message["content"])
    render_temperature_chart(result.get("question", ""))

    route = result.get("route", "unknown")
    elapsed_time = float(result.get("seconds") or 0)
    with st.expander(f"Route: {route} • {elapsed_time:.1f}s • {source_label(result)}"):
        sources = result.get("sources", [])
        if sources:
            st.caption("Sources: " + ", ".join(sources))
        if result.get("sql"):
            st.code(result["sql"], language="sql")
        if result.get("error"):
            st.warning(result["error"])


def render_chat_history():
    for message in st.session_state.messages:
        with st.chat_message(message["role"]):
            if message["role"] == "user":
                st.markdown(message["content"])
            else:
                render_assistant_message(message)


@st.fragment(run_every="2s")
def render_kpis():
    telemetry = fetch_machine_telemetry()
    if telemetry["error"]:
        st.warning("Telemetry is unavailable. Check the TimescaleDB connection.")

    columns = st.columns(3)
    for index, machine in enumerate(MACHINES):
        readings = telemetry["machines"][machine]
        temperature_readings = readings.get("temperature", [])
        temperature = temperature_readings[0] if temperature_readings else None
        status = readings.get("status", "Offline")
        if temperature:
            value = f"{temperature['value']:.1f} °C"
            if status == "Alert":
                delta = f"+{max(0, temperature['value'] - 80):.1f} °C (Alert)"
                delta_color = "inverse"
            elif status == "Normal":
                delta = "Normal"
                delta_color = "normal"
            else:
                delta = status
                delta_color = "off"
        else:
            value = "—"
            delta = "Offline"
            delta_color = "off"

        with columns[index]:
            st.metric(
                f"Machine {index + 1}",
                value,
                delta=delta,
                delta_color=delta_color,
                border=True,
            )


@st.fragment(run_every="2s")
def render_telemetry_table():
    telemetry = fetch_machine_telemetry()
    rows = []
    for index, machine in enumerate(MACHINES):
        readings = telemetry["machines"][machine]
        temperature_readings = readings.get("temperature", [])
        temperature = temperature_readings[0] if temperature_readings else None
        vibration = readings.get("vibration")
        rows.append(
            {
                "Machine": f"Machine {index + 1}",
                "Status": readings.get("status", "Offline"),
                "Temp": f"{temperature['value']:.1f} °C" if temperature else "—",
                "Vibration": f"{vibration[0]['value']:.2f} mm/s" if vibration else "—",
            }
        )
    st.dataframe(pd.DataFrame(rows), hide_index=True, width="stretch")
    if telemetry["error"]:
        st.caption("Could not load live data from TimescaleDB.")


def render_grafana_view():
    st.title("Grafana dashboards")
    st.link_button("Open Grafana", GRAFANA_URL)
    try:
        with urlopen(f"{GRAFANA_URL}/api/health", timeout=2) as response:
            if response.status != 200:
                raise URLError(f"Grafana returned HTTP {response.status}")
    except (OSError, URLError):
        st.warning("Grafana is not reachable. Start it with `docker compose up -d grafana`.")
        return

    tabs = st.tabs(list(GRAFANA_PANELS))
    for tab, (dashboard_uid, panel_id) in zip(tabs, GRAFANA_PANELS.values()):
        with tab:
            panel_url = (
                f"{GRAFANA_URL}/d-solo/{dashboard_uid}/panel"
                f"?orgId=1&panelId={panel_id}&from=now-24h&to=now"
                "&refresh=5s&theme=dark&kiosk=tv"
            )
            st.iframe(panel_url, height=520)


if "messages" not in st.session_state:
    st.session_state.messages = []

with st.sidebar:
    st.title("Examples")
    st.caption("Click to ask")
    for example in EXAMPLES:
        if st.button(example, use_container_width=True):
            st.session_state.pending_question = example

    st.divider()
    workspace = st.radio("Workspace", ["Assistant", "Grafana"])
    st.caption("Model: llama3.2:3b (Ollama)")
    st.caption("Data: 3 machines, 02 to 23 Nov 2026")
    st.caption("Database access: read-only")
    if st.button("Clear conversation", use_container_width=True):
        st.session_state.messages = []
        st.rerun()

if workspace == "Grafana":
    render_grafana_view()
    st.stop()

st.title("IoT operations assistant")
st.caption(
    "Ask about machine data (database) or about procedures (documents). "
    "Everything runs locally on this laptop."
)
render_kpis()

col_chat, col_panel = st.columns([2, 1], gap="medium")
with col_chat:
    render_chat_history()

with col_panel:
    with st.container(border=True):
        st.subheader("Live Telemetry & Procedures")
        render_telemetry_table()
        st.divider()
        active_procedures = get_active_procedures()
        if active_procedures:
            for procedure in active_procedures:
                st.markdown(f"#### {procedure}")
                procedure_markdown = read_markdown_source(procedure)
                if procedure_markdown:
                    st.markdown(procedure_markdown)
                else:
                    st.caption("Procedure file is not available in the local docs folder.")
        else:
            st.caption("A retrieved procedure will appear here alongside the conversation.")

prompt = st.chat_input("Ask about machine data or about procedures...")
pending_question = st.session_state.pop("pending_question", None)
question = prompt or pending_question

if question:
    st.session_state.messages.append({"role": "user", "content": question})
    with st.spinner("Working..."):
        try:
            result = router.ask(question)
        except Exception as error:
            result = {
                "question": question,
                "route": "error",
                "answer": "Something went wrong while processing the question.",
                "sql": None,
                "sources": [],
                "error": str(error),
                "seconds": 0,
            }
    st.session_state.messages.append(
        {"role": "assistant", "content": result.get("answer", ""), "result": result}
    )
    st.rerun()