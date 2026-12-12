import html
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
THRESHOLDS = {
    "temperature": (80.0, 90.0, "°C", "Overheating Alert"),
    "vibration": (4.0, 6.0, "mm/s", "Vibration Alert"),
    "courant": (16.0, 20.0, "A", "Current Spike"),
}

st.set_page_config(
    page_title="IoT Operations Assistant",
    layout="wide",
    initial_sidebar_state="collapsed",
)


def inject_styles():
    st.markdown(
        """
        <style>
        /* Hide default Streamlit sidebar & header */
        section[data-testid="stSidebar"],
        div[data-testid="stSidebarCollapsedControl"],
        button[data-testid="collapsedControl"],
        header[data-testid="stHeader"] {
            display: none !important;
        }
        .block-container {
            padding-top: 0.75rem !important;
            padding-bottom: 0.6rem !important;
            padding-left: 1.25rem !important;
            padding-right: 1.25rem !important;
            max-width: 100% !important;
        }
        .stApp {
            background-color: #F4F6F9;
            color: #0F172A;
        }

        /* Tighten vertical block spacing */
        div[data-testid="stVerticalBlock"] > div {
            gap: 0.55rem;
        }

        /* Unified Top App Header */
        .top-header-bar {
            background: #FFFFFF;
            border: 1px solid #E2E8F0;
            border-radius: 12px;
            height: 60px;
            box-sizing: border-box;
            padding: 0 16px;
            display: flex;
            align-items: center;
            justify-content: space-between;
            box-shadow: 0 1px 3px rgba(15, 23, 42, 0.05);
        }
        .top-header-left {
            display: flex;
            align-items: center;
            gap: 12px;
        }
        .app-logo-badge {
            width: 38px;
            height: 38px;
            border-radius: 10px;
            background: #EFF6FF;
            border: 1px solid #BFDBFE;
            color: #1D4ED8;
            display: flex;
            align-items: center;
            justify-content: center;
            font-size: 0.85rem;
            font-weight: 800;
            letter-spacing: 0.03em;
        }
        .app-main-title {
            font-size: 1.25rem;
            font-weight: 700;
            color: #0F172A;
            line-height: 1.15;
            margin: 0;
        }
        .app-main-sub {
            font-size: 0.76rem;
            color: #64748B;
            margin: 2px 0 0 0;
            line-height: 1.1;
        }
        .status-pill-live {
            display: inline-flex;
            align-items: center;
            gap: 6px;
            background: #DCFCE7;
            border: 1px solid #86EFAC;
            color: #15803D;
            font-size: 0.76rem;
            font-weight: 600;
            padding: 5px 12px;
            border-radius: 999px;
            white-space: nowrap;
        }
        .status-pill-offline {
            display: inline-flex;
            align-items: center;
            gap: 6px;
            background: #FEE2E2;
            border: 1px solid #FCA5A5;
            color: #B91C1C;
            font-size: 0.76rem;
            font-weight: 600;
            padding: 5px 12px;
            border-radius: 999px;
            white-space: nowrap;
        }
        .dot-live {
            width: 7px;
            height: 7px;
            border-radius: 50%;
            background: #16A34A;
            display: inline-block;
        }
        .dot-offline {
            width: 7px;
            height: 7px;
            border-radius: 50%;
            background: #DC2626;
            display: inline-block;
        }

        /* Section Cards (Left Alert History & Center Live Telemetry) */
        .section-card-header {
            background: #FFFFFF;
            border: 1px solid #E2E8F0;
            border-radius: 12px;
            padding: 10px 14px;
            display: flex;
            align-items: center;
            justify-content: space-between;
            box-shadow: 0 1px 2px rgba(15, 23, 42, 0.04);
        }
        .section-card-title {
            font-size: 0.80rem;
            font-weight: 700;
            letter-spacing: 0.05em;
            color: #334155;
            text-transform: uppercase;
        }
        .count-pills {
            display: flex;
            align-items: center;
            gap: 6px;
        }
        .pill-crit-sm {
            background: #FEE2E2;
            color: #B91C1C;
            border: 1px solid #FECACA;
            font-size: 0.70rem;
            font-weight: 700;
            padding: 2px 8px;
            border-radius: 999px;
        }
        .pill-warn-sm {
            background: #FEF3C7;
            color: #B45309;
            border: 1px solid #FDE68A;
            font-size: 0.70rem;
            font-weight: 700;
            padding: 2px 8px;
            border-radius: 999px;
        }

        /* Left Alert History Feed Items */
        .history-item {
            background: #FFFFFF;
            border: 1px solid #E2E8F0;
            border-radius: 10px;
            padding: 9px 12px;
            margin-bottom: 8px;
            box-shadow: 0 1px 2px rgba(15, 23, 42, 0.03);
        }
        .history-item.critical {
            border-left: 4px solid #DC2626;
            background: #FEF2F2;
        }
        .history-item.warning {
            border-left: 4px solid #D97706;
            background: #FFFBEB;
        }
        .history-top {
            display: flex;
            align-items: center;
            justify-content: space-between;
            margin-bottom: 4px;
        }
        .history-machine {
            font-size: 0.85rem;
            font-weight: 700;
            color: #0F172A;
        }
        .history-sev {
            font-size: 0.65rem;
            font-weight: 700;
            padding: 2px 7px;
            border-radius: 999px;
        }
        .history-sev.critical {
            background: #FEE2E2;
            color: #B91C1C;
            border: 1px solid #FCA5A5;
        }
        .history-sev.warning {
            background: #FEF3C7;
            color: #B45309;
            border: 1px solid #FCD34D;
        }
        .history-detail {
            font-size: 0.78rem;
            color: #334155;
            margin-bottom: 4px;
        }
        .history-time {
            font-size: 0.69rem;
            color: #64748B;
        }

        /* Center Machine Telemetry Cards */
        .machine-card {
            background: #FFFFFF;
            border: 1px solid #E2E8F0;
            border-radius: 14px;
            padding: 13px 16px;
            margin-bottom: 10px;
            box-shadow: 0 1px 3px rgba(15, 23, 42, 0.05);
        }
        .machine-card:last-child {
            margin-bottom: 0;
        }
        .machine-card-top {
            display: flex;
            align-items: center;
            justify-content: space-between;
            padding-bottom: 9px;
            margin-bottom: 10px;
            border-bottom: 1px solid #F1F5F9;
        }
        .machine-title-group {
            display: flex;
            align-items: center;
            gap: 10px;
        }
        .machine-name {
            font-size: 1.02rem;
            font-weight: 700;
            color: #0F172A;
        }
        .machine-age {
            font-size: 0.72rem;
            color: #64748B;
        }
        .m-pill-ok {
            background: #DCFCE7;
            border: 1px solid #86EFAC;
            color: #15803D;
            font-size: 0.72rem;
            font-weight: 600;
            padding: 3px 10px;
            border-radius: 999px;
        }
        .m-pill-alert {
            background: #FEE2E2;
            border: 1px solid #FCA5A5;
            color: #B91C1C;
            font-size: 0.72rem;
            font-weight: 600;
            padding: 3px 10px;
            border-radius: 999px;
        }
        .m-pill-warn {
            background: #FEF3C7;
            border: 1px solid #FCD34D;
            color: #B45309;
            font-size: 0.72rem;
            font-weight: 600;
            padding: 3px 10px;
            border-radius: 999px;
        }
        .gauges-grid {
            display: grid;
            grid-template-columns: repeat(3, 1fr);
            gap: 12px;
        }
        .gauge-box {
            background: #F8FAFC;
            border: 1px solid #E2E8F0;
            border-radius: 12px;
            padding: 8px 6px;
            display: flex;
            flex-direction: column;
            align-items: center;
            text-align: center;
        }
        .gauge-title {
            font-size: 0.76rem;
            font-weight: 600;
            color: #334155;
            margin-top: 4px;
        }
        .gauge-thresh {
            font-size: 0.67rem;
            color: #64748B;
            margin-top: 1px;
        }

        /* Right RAG Chat Drawer — Dark surface so white text is crisp & legible */
        .chat-drawer-header {
            background: #1E293B;
            border: 1px solid #334155;
            border-radius: 12px;
            height: 50px;
            box-sizing: border-box;
            padding: 0 14px;
            display: flex;
            align-items: center;
            justify-content: space-between;
            box-shadow: 0 1px 2px rgba(15, 23, 42, 0.08);
        }
        .chat-drawer-title {
            font-size: 0.84rem;
            font-weight: 700;
            color: #FFFFFF;
            margin: 0;
            line-height: 1.2;
            letter-spacing: 0.03em;
        }
        .chat-drawer-sub {
            font-size: 0.71rem;
            color: #86EFAC;
            font-weight: 600;
            margin: 1px 0 0 0;
            line-height: 1.1;
        }

        /* Style the RAG chat scroll container as dark slate with white text */
        .rag-panel-wrap div[data-testid="stVerticalBlockBorderWrapper"] {
            background-color: #0F172A !important;
            border-color: #334155 !important;
            border-radius: 12px !important;
        }
        .rag-empty-hint {
            color: #FFFFFF;
            opacity: 0.85;
            font-size: 0.84rem;
            line-height: 1.45;
            padding: 6px 4px;
        }

        /* Chat Bubbles — White text */
        .bubble-user-wrap {
            display: flex;
            justify-content: flex-end;
            align-items: flex-end;
            gap: 8px;
            margin-bottom: 10px;
        }
        .bubble-user {
            background: #2563EB;
            border: 1px solid #3B82F6;
            color: #FFFFFF;
            border-radius: 14px 14px 4px 14px;
            padding: 9px 13px;
            max-width: 82%;
            font-size: 0.88rem;
            line-height: 1.45;
        }
        .avatar-user {
            width: 28px;
            height: 28px;
            border-radius: 50%;
            background: #1D4ED8;
            border: 1px solid #60A5FA;
            color: #FFFFFF;
            display: flex;
            align-items: center;
            justify-content: center;
            font-size: 0.68rem;
            font-weight: 700;
            flex-shrink: 0;
        }
        .bubble-bot-wrap {
            display: flex;
            justify-content: flex-start;
            align-items: flex-start;
            gap: 8px;
            margin-bottom: 6px;
        }
        .avatar-bot {
            width: 28px;
            height: 28px;
            border-radius: 50%;
            background: #1E293B;
            border: 1px solid #475569;
            color: #FFFFFF;
            display: flex;
            align-items: center;
            justify-content: center;
            font-size: 0.68rem;
            font-weight: 700;
            flex-shrink: 0;
            margin-top: 2px;
        }
        .bubble-bot {
            background: #1E293B;
            border: 1px solid #334155;
            color: #FFFFFF;
            border-radius: 14px 14px 14px 4px;
            padding: 9px 13px;
            max-width: 86%;
            font-size: 0.88rem;
            line-height: 1.5;
        }

        /* Expander & status text inside RAG drawer in white */
        .rag-panel-wrap [data-testid="stExpander"] summary,
        .rag-panel-wrap [data-testid="stExpander"] p,
        .rag-panel-wrap [data-testid="stExpander"] span,
        .rag-panel-wrap .stSpinner > div {
            color: #FFFFFF !important;
        }
        .rag-panel-wrap [data-testid="stExpander"] {
            background-color: #1E293B !important;
            border: 1px solid #334155 !important;
            border-radius: 8px !important;
        }

        /* Light-mode Streamlit buttons & containers */
        div[data-testid="stButton"] > button {
            background-color: #FFFFFF;
            border: 1px solid #CBD5E1;
            color: #0F172A;
            border-radius: 10px;
            font-weight: 600;
            font-size: 0.82rem;
            box-shadow: 0 1px 2px rgba(15, 23, 42, 0.04);
            transition: all 0.15s ease;
        }
        div[data-testid="stButton"] > button:hover {
            border-color: #2563EB;
            color: #2563EB;
            background-color: #F8FAFC;
        }
        div[data-testid="stVerticalBlockBorderWrapper"] {
            background-color: #FFFFFF;
            border-color: #E2E8F0;
            border-radius: 12px;
        }
        </style>
        """,
        unsafe_allow_html=True,
    )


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
                    WHERE capteur IN ('temperature', 'vibration', 'courant')
                      AND temps <= now()
                ) AS recent
                WHERE reading_rank <= 2
                ORDER BY machine, capteur, reading_rank
                """
            )
            rows = cursor.fetchall()

        for machine, sensor, measured_at, value, source, _rank in rows:
            if machine in machines:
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
                if latest_temperature["value"] > 80:
                    status = "Alert"
                elif source == "simulator":
                    status = "Simulated"
                elif source == "legacy":
                    status = "Verified"
                elif age > TELEMETRY_STALE_SECONDS:
                    status = "Stale"
                else:
                    status = "Normal"
                readings["status"] = status
                readings["age_seconds"] = max(0, int(age))
                readings["temp_delta"] = (
                    latest_temperature["value"] - previous_temperature["value"]
                    if previous_temperature
                    else None
                )
            else:
                readings["status"] = "Offline"
                readings["age_seconds"] = None
                readings["temp_delta"] = None

        return {"machines": machines, "error": None}
    except Exception as error:
        return {"machines": machines, "error": str(error)}
    finally:
        if connection is not None:
            connection.close()


@st.cache_data(ttl=4, show_spinner=False)
def fetch_alerts_history(limit=100):
    connection = None
    records = []
    try:
        connection = sql_agent.get_connection()
        with connection.cursor() as cursor:
            cursor.execute(
                """
                SELECT temps, machine, capteur, valeur, source
                FROM mesures
                WHERE ((capteur = 'temperature' AND valeur > 80)
                   OR (capteur = 'vibration' AND valeur > 4)
                   OR (capteur = 'courant' AND valeur > 16))
                  AND temps <= now()
                ORDER BY temps DESC
                LIMIT %s
                """,
                (limit,),
            )
            for measured_at, machine, sensor, val, source in cursor.fetchall():
                val = float(val)
                warn_th, crit_th, unit, alert_name = THRESHOLDS.get(
                    sensor, (80.0, 90.0, "", "Alert")
                )
                severity = "CRITICAL" if val > crit_th else "WARNING"
                records.append(
                    {
                        "timestamp": measured_at.strftime("%Y-%m-%d %H:%M:%S")
                        if hasattr(measured_at, "strftime")
                        else str(measured_at),
                        "machine": machine,
                        "machine_label": machine.replace("_", " ").title(),
                        "capteur": sensor,
                        "alert_name": alert_name,
                        "valeur": f"{val:.2f} {unit}".strip(),
                        "seuil": f"{warn_th:.1f} {unit}".strip(),
                        "severite": severity,
                        "source": source or "legacy",
                    }
                )
    except Exception:
        pass
    finally:
        if connection is not None:
            connection.close()
    return records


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


def render_radial_gauge(value, max_val, unit, label, threshold_txt, color):
    pct = max(0.0, min(1.0, value / max_val)) if max_val else 0.0
    radius = 28
    circumference = 2 * 3.14159 * radius
    dash = circumference * pct
    display_val = f"{value:.0f}" if unit == "RPM" else f"{value:.1f}"
    return (
        f'<div class="gauge-box">'
        f'<svg width="72" height="72" viewBox="0 0 72 72">'
        f'<circle cx="36" cy="36" r="{radius}" fill="none" stroke="#E2E8F0" stroke-width="6"/>'
        f'<circle cx="36" cy="36" r="{radius}" fill="none" stroke="{color}" stroke-width="6" '
        f'stroke-linecap="round" stroke-dasharray="{dash:.1f} {circumference:.1f}" '
        f'transform="rotate(-90 36 36)"/>'
        f'<text x="36" y="34" text-anchor="middle" fill="#0F172A" font-size="13.5" font-weight="700">{display_val}</text>'
        f'<text x="36" y="47" text-anchor="middle" fill="#64748B" font-size="9.5" font-weight="600">{html.escape(unit)}</text>'
        f'</svg>'
        f'<div class="gauge-title">{html.escape(label)}</div>'
        f'<div class="gauge-thresh">{html.escape(threshold_txt)}</div>'
        f'</div>'
    )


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
        return

    temperature_lines = alt.Chart(history).mark_line().encode(
        x=alt.X("measured_at:T", title="Time"),
        y=alt.Y("temperature:Q", title="Temperature (°C)"),
        color=alt.Color("machine:N", title="Machine"),
        tooltip=["measured_at:T", "machine:N", alt.Tooltip("temperature:Q", format=".1f")],
    )
    threshold = alt.Chart(pd.DataFrame({"threshold": [80]})).mark_rule(
        color="#D97706",
        strokeDash=[6, 4],
    ).encode(y=alt.Y("threshold:Q"))
    st.altair_chart(temperature_lines + threshold, use_container_width=True)


def source_label(result):
    sources = result.get("sources", [])
    if result.get("sql") and sources:
        return "TimescaleDB + " + ", ".join(sources)
    if result.get("sql"):
        return "TimescaleDB"
    return ", ".join(sources) if sources else "No source"


def render_grafana_view():
    st.markdown(
        """
        <div class="section-card-header" style="margin-bottom: 8px;">
            <span class="section-card-title">Grafana Historical Dashboards</span>
        </div>
        """,
        unsafe_allow_html=True,
    )
    st.link_button("Open Full Grafana in Browser", GRAFANA_URL)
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
                "&refresh=5s&theme=light&kiosk=tv"
            )
            st.iframe(panel_url, height=450)


@st.fragment(run_every="1s")
def render_alert_history_column():
    records = fetch_alerts_history(limit=80)
    crit_count = sum(1 for r in records if r["severite"] == "CRITICAL")
    warn_count = sum(1 for r in records if r["severite"] == "WARNING")

    st.markdown(
        f"""
        <div class="section-card-header">
            <span class="section-card-title">Historique Alertes</span>
            <div class="count-pills">
                <span class="pill-crit-sm">{crit_count} Crit</span>
                <span class="pill-warn-sm">{warn_count} Warn</span>
            </div>
        </div>
        """,
        unsafe_allow_html=True,
    )

    f1, f2 = st.columns(2, gap="small")
    with f1:
        sev_filter = st.selectbox(
            "Severity",
            ["All", "CRITICAL", "WARNING"],
            label_visibility="collapsed",
            key="hist_sev_filter",
        )
    with f2:
        mach_filter = st.selectbox(
            "Machine",
            ["All Machines"] + MACHINES,
            label_visibility="collapsed",
            key="hist_mach_filter",
        )

    filtered = [
        r
        for r in records
        if (sev_filter == "All" or r["severite"] == sev_filter)
        and (mach_filter == "All Machines" or r["machine"] == mach_filter)
    ]

    feed_box = st.container(height=470, border=True)
    with feed_box:
        if not filtered:
            st.caption("Aucune alerte enregistrée pour ce filtre.")
        else:
            items_html = []
            for item in filtered:
                cls = item["severite"].lower()
                items_html.append(
                    f'<div class="history-item {cls}">'
                    f'<div class="history-top">'
                    f'<span class="history-machine">{html.escape(item["machine_label"])}</span>'
                    f'<span class="history-sev {cls}">{item["severite"]}</span>'
                    f'</div>'
                    f'<div class="history-detail">'
                    f'<strong>{html.escape(item["alert_name"])}</strong>: '
                    f'{html.escape(item["valeur"])} (Max {html.escape(item["seuil"])})'
                    f'</div>'
                    f'<div class="history-time">{html.escape(item["timestamp"])}</div>'
                    f'</div>'
                )
            st.markdown("".join(items_html), unsafe_allow_html=True)


@st.fragment(run_every="3s")
def render_center_telemetry_column():
    telemetry = fetch_machine_telemetry()
    stream_text = "Live data streaming" if not telemetry["error"] else "Database offline"
    stream_color = "#16A34A" if not telemetry["error"] else "#DC2626"

    st.markdown(
        f"""
        <div class="section-card-header">
            <span class="section-card-title">Live Telemetry • 3 Machines</span>
            <span style="font-size:0.75rem; font-weight:600; color:{stream_color};">{stream_text}</span>
        </div>
        """,
        unsafe_allow_html=True,
    )

    cards_html = []
    for idx, machine in enumerate(MACHINES, 1):
        readings = telemetry["machines"][machine]
        temp_val = readings["temperature"][0]["value"] if readings.get("temperature") else 0.0
        vib_val = readings["vibration"][0]["value"] if readings.get("vibration") else 0.0
        cur_val = readings["courant"][0]["value"] if readings.get("courant") else 0.0

        status = readings.get("status", "Offline")
        age_sec = readings.get("age_seconds")
        age_label = f"Updated {age_sec}s ago" if age_sec is not None else "No recent signal"

        if temp_val > 80:
            pill_cls, pill_text = "m-pill-alert", "Alert • High Temp"
        elif vib_val > 4:
            pill_cls, pill_text = "m-pill-alert", "Alert • High Vibration"
        elif cur_val > 16:
            pill_cls, pill_text = "m-pill-alert", "Alert • Current Spike"
        elif status == "Offline":
            pill_cls, pill_text = "m-pill-warn", "Offline • No Data"
        elif status == "Simulated":
            pill_cls, pill_text = "m-pill-ok", "Simulated • Running"
        else:
            pill_cls, pill_text = "m-pill-ok", f"{status} • Running"

        temp_color = "#DC2626" if temp_val > 90 else ("#D97706" if temp_val > 80 else "#16A34A")
        vib_color = "#DC2626" if vib_val > 6 else ("#D97706" if vib_val > 4 else "#0284C7")
        cur_color = "#DC2626" if cur_val > 20 else ("#D97706" if cur_val > 16 else "#2563EB")

        gauges = "".join(
            [
                render_radial_gauge(temp_val, 120.0, "°C", "Temperature", "Max 80 °C", temp_color),
                render_radial_gauge(vib_val, 10.0, "mm/s", "Vibration", "Max 4.0 mm/s", vib_color),
                render_radial_gauge(cur_val, 25.0, "A", "Courant", "Max 16 A", cur_color),
            ]
        )

        cards_html.append(
            f'<div class="machine-card">'
            f'<div class="machine-card-top">'
            f'<div class="machine-title-group">'
            f'<span class="machine-name">Machine {idx}</span>'
            f'<span class="{pill_cls}">{html.escape(pill_text)}</span>'
            f'</div>'
            f'<span class="machine-age">{html.escape(age_label)}</span>'
            f'</div>'
            f'<div class="gauges-grid">{gauges}</div>'
            f'</div>'
        )

    st.markdown("".join(cards_html), unsafe_allow_html=True)


def render_chat_messages():
    for message in st.session_state.messages:
        if message["role"] == "user":
            st.markdown(
                f'<div class="bubble-user-wrap">'
                f'<div class="bubble-user">{html.escape(message["content"])}</div>'
                f'<div class="avatar-user">U</div>'
                f'</div>',
                unsafe_allow_html=True,
            )
        else:
            result = message.get("result", {})
            st.markdown(
                f'<div class="bubble-bot-wrap">'
                f'<div class="avatar-bot">AI</div>'
                f'<div class="bubble-bot">{html.escape(message["content"])}</div>'
                f'</div>',
                unsafe_allow_html=True,
            )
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


# --- Main App State ---
inject_styles()

if "messages" not in st.session_state:
    st.session_state.messages = []
if "chat_open" not in st.session_state:
    st.session_state.chat_open = True
if "center_view" not in st.session_state:
    st.session_state.center_view = "live"

# --- 1. Unified Top App Header Bar ---
telemetry_check = fetch_machine_telemetry()
if telemetry_check["error"]:
    status_badge = '<span class="status-pill-offline"><span class="dot-offline"></span>DB Offline</span>'
else:
    status_badge = '<span class="status-pill-live"><span class="dot-live"></span>System Operational • Live</span>'

hdr_brand_col, hdr_grafana_col, hdr_chat_col = st.columns([4.2, 1.1, 1.0], gap="small")

with hdr_brand_col:
    st.markdown(
        f"""
        <div class="top-header-bar">
            <div class="top-header-left">
                <div>
                    <div class="app-main-title">IoT Operations Assistant</div>
                    <div class="app-main-sub">SCADA Telemetry, Alert Logs & RAG Copilot</div>
                </div>
            </div>
            {status_badge}
        </div>
        """,
        unsafe_allow_html=True,
    )

with hdr_grafana_col:
    st.markdown("<div style='height:8px'></div>", unsafe_allow_html=True)
    if st.session_state.center_view == "live":
        if st.button("Graphes Grafana", use_container_width=True):
            st.session_state.center_view = "grafana"
            st.rerun()
    else:
        if st.button("Retour Live SCADA", use_container_width=True):
            st.session_state.center_view = "live"
            st.rerun()

with hdr_chat_col:
    st.markdown("<div style='height:8px'></div>", unsafe_allow_html=True)
    chat_btn_label = "Fermer Chat" if st.session_state.chat_open else "Ouvrir Chat"
    if st.button(chat_btn_label, use_container_width=True):
        st.session_state.chat_open = not st.session_state.chat_open
        st.rerun()

# --- 2. Main 3-Zone (or 2-Zone when Chat Collapsed) Workspace ---
if st.session_state.chat_open:
    col_hist, col_stats, col_chat = st.columns([1.05, 1.85, 1.15], gap="medium")
else:
    col_hist, col_stats = st.columns([1.05, 2.75], gap="medium")
    col_chat = None

# Left Zone: Alert & Warning History
with col_hist:
    render_alert_history_column()

# Center Zone: Upgraded Machine Stats (or Grafana View)
with col_stats:
    if st.session_state.center_view == "grafana":
        render_grafana_view()
    else:
        render_center_telemetry_column()

# Right Zone: Collapsible RAG Conversation Drawer
if col_chat is not None:
    with col_chat:
        ch_title_col, ch_clear_col, ch_close_col = st.columns([3.2, 1.2, 0.9], gap="small")
        with ch_title_col:
            st.markdown(
                f"""
                <div class="chat-drawer-header">
                    <div>
                        <div class="chat-drawer-title">RAG Assistant</div>
                        <div class="chat-drawer-sub">Online • {html.escape(router.MODEL)}</div>
                    </div>
                </div>
                """,
                unsafe_allow_html=True,
            )
        with ch_clear_col:
            st.markdown("<div style='height:4px'></div>", unsafe_allow_html=True)
            if st.button("Clear", help="Clear conversation", use_container_width=True):
                st.session_state.messages = []
                st.rerun()
        with ch_close_col:
            st.markdown("<div style='height:4px'></div>", unsafe_allow_html=True)
            if st.button("X", help="Close RAG chat", use_container_width=True):
                st.session_state.chat_open = False
                st.rerun()

        st.markdown('<div class="rag-panel-wrap">', unsafe_allow_html=True)
        chat_box = st.container(height=450, border=True)
        with chat_box:
            if not st.session_state.messages:
                st.markdown(
                    '<div class="rag-empty-hint">'
                    'Ask about live telemetry, historical anomalies, or maintenance procedures.'
                    '</div>',
                    unsafe_allow_html=True,
                )
            render_chat_messages()
        st.markdown("</div>", unsafe_allow_html=True)

        question = st.chat_input("Ask about machine data or procedures...")
        if question:
            st.session_state.messages.append({"role": "user", "content": question})
            with chat_box:
                st.markdown(
                    f'<div class="bubble-user-wrap">'
                    f'<div class="bubble-user">{html.escape(question)}</div>'
                    f'<div class="avatar-user">U</div>'
                    f'</div>',
                    unsafe_allow_html=True,
                )
                with st.spinner("Thinking..."):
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