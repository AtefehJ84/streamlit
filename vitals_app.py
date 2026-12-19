"""چک سریع علائم حیاتی | Streamlit
Run: streamlit run vitals_app.py
"""
from datetime import datetime

import altair as alt
import pandas as pd
import streamlit as st

from vitals_logic import (
    CONSCIOUSNESS, NORMAL_SAMPLE, OK, PRESETS, PRIORITY, REVIEW, RULES, STATUS_LABELS,
    TREND_GROUPS, evaluate_vitals, flagged, overall_level, rules_table, sample_history,
    validate_vitals,
)

LEVEL_ICON = {OK: "🟢", REVIEW: "🟠", PRIORITY: "🔴"}
LEVEL_CLASS = {OK: "ok", REVIEW: "review", PRIORITY: "critical"}
PALETTE = ["#0F766E", "#C2410C"]

STYLE = """
<style>
[data-testid="stMainBlockContainer"], .block-container {
    max-width: 1280px; padding-top: 4.25rem; padding-bottom: 3rem;
}
[data-testid="stMarkdownContainer"], [data-testid="stWidgetLabel"],
[data-testid="stCaptionContainer"], [data-testid="stMetricLabel"] {
    direction: rtl; text-align: right;
}
[data-testid="stWidgetLabel"] { justify-content: flex-start; }
[data-testid="stMarkdownContainer"] :is(h1, h2, h3, h4, p, ul, ol),
[data-testid="stWidgetLabel"] p, [data-testid="stCaptionContainer"] p { text-align: right; }
[data-testid="stNumberInput"] input { direction: ltr; text-align: right; }
[data-baseweb="select"], [role="option"], [data-testid="stRadio"] [role="radiogroup"],
[data-testid="stCheckbox"] label { direction: rtl; text-align: right; }
[data-testid="stMetricValue"] { direction: ltr; text-align: right; font-size: clamp(1.05rem, 2vw, 1.6rem); }
[data-testid="stAlert"] [data-testid="stMarkdownContainer"] { direction: rtl; text-align: right; }
.stButton > button, .stDownloadButton > button { width: 100%; }

@media (min-width: 769px) {
    [data-testid="stHorizontalBlock"] { flex-direction: row-reverse; }
}
.stTabs [data-baseweb="tab-list"] { direction: ltr; flex-direction: row-reverse; justify-content: flex-start; gap: 12px; }
.stTabs [data-baseweb="tab"] { font-weight: 600; white-space: nowrap; }
.stTabs [data-baseweb="tab"] p { direction: rtl; text-align: center; }

.app-header {
    direction: rtl; text-align: right; color: #FFFFFF; margin-bottom: 8px;
    background: linear-gradient(110deg, #0F766E, #164E63); padding: 26px 30px; border-radius: 18px;
}
.app-header h1 { color: #FFFFFF; font-size: 2rem; margin: 0; padding: 0; line-height: 1.65; text-align: right; }
.app-header p { color: #E0F2FE; margin: 4px 0 0; line-height: 1.8; }

.badge { display: inline-block; padding: 2px 10px; border-radius: 999px; font-size: .85rem; font-weight: 600; }
.badge.ok { background: #DCFCE7; color: #166534; }
.badge.review { background: #FFEDD5; color: #9A3412; }
.badge.critical { background: #FEE2E2; color: #991B1B; }

@media (max-width: 768px) {
    .app-header { padding: 18px 20px; }
    .app-header h1 { font-size: 1.6rem; }
    .stTabs [data-baseweb="tab-list"] { flex-direction: row; gap: 6px; }
}
</style>
<div class="app-header">
    <h1>🩺 چک سریع علائم حیاتی</h1>
    <p>ثبت اندازه‌گیری، شناسایی مقادیر بحرانی و پیگیری روند تغییرات</p>
</div>
"""


# ── Session State ────────────────────────────────────────────────────
def initialize_state():
    st.session_state.setdefault("history", [])
    st.session_state.setdefault("include_glucose", False)
    for key, value in NORMAL_SAMPLE.items():
        st.session_state.setdefault(f"v_{key}", value)


def load_preset(sample):
    for key, value in sample.items():
        st.session_state[f"v_{key}"] = value


def load_sample_history():
    st.session_state["history"] = sample_history()


def clear_history():
    st.session_state["history"] = []


def history_frame() -> pd.DataFrame:
    frame = pd.DataFrame(st.session_state["history"])
    frame["timestamp"] = pd.to_datetime(frame["timestamp"])
    numeric = [key for key in RULES if key in frame]
    frame[numeric] = frame[numeric].apply(pd.to_numeric, errors="coerce")
    return frame


# ── نوار کناری ───────────────────────────────────────────────────────
def render_sidebar():
    history = st.session_state["history"]
    with st.sidebar:
        st.header("نمونه‌های آماده")
        for label, sample in PRESETS.items():
            st.button(label, on_click=load_preset, args=(sample,))
        st.divider()
        st.header("سابقه")
        st.button("بارگذاری سابقهٔ نمونه", on_click=load_sample_history)
        st.button("پاک‌کردن سابقه", on_click=clear_history, disabled=not history)
        if history:
            st.download_button("دریافت CSV", export_csv(), "vitals_history.csv", "text/csv")


# ── بررسی سریع ───────────────────────────────────────────────────────
def render_inputs() -> dict:
    col1, col2, col3 = st.columns(3)
    with col1:
        sys_bp = st.number_input("فشار سیستولیک (mmHg)", 40, 260, key="v_sys")
        dia_bp = st.number_input("فشار دیاستولیک (mmHg)", 20, 160, key="v_dia")
    with col2:
        hr = st.number_input("ضربان قلب (bpm)", 20, 220, key="v_hr")
        spo2 = st.number_input("اشباع اکسیژن SpO₂ (%)", 50, 100, key="v_spo2")
    with col3:
        rr = st.number_input("تعداد تنفس در دقیقه", 4, 60, key="v_rr")
        temp = st.number_input("دمای بدن (°C)", 32.0, 43.0, step=0.1, key="v_temp")

    state_col, glucose_col = st.columns(2)
    consciousness = state_col.selectbox("سطح هوشیاری", CONSCIOUSNESS, key="v_consciousness")
    with glucose_col:
        include_glucose = st.checkbox("افزودن قند خون ناشتا", key="include_glucose")
        glucose = st.number_input("قند خون ناشتا (mg/dL)", 20, 600, key="v_glucose") if include_glucose else None

    return {"sys": sys_bp, "dia": dia_bp, "hr": hr, "spo2": spo2, "rr": rr,
            "temp": temp, "consciousness": consciousness, "glucose": glucose}


def render_summary(readings):
    level = overall_level(readings)
    if level == PRIORITY:
        st.error(f"**مقدار بحرانی:** {'، '.join(flagged(readings, PRIORITY))}. "
                 "در اندازه‌گیری واقعی، بررسی فوری پزشکی لازم است.")
    elif level == REVIEW:
        st.warning(f"**خارج از محدودهٔ مرجع:** {'، '.join(flagged(readings, REVIEW))}.")
    else:
        st.success("همهٔ شاخص‌ها در محدودهٔ مرجع‌اند.")


def render_cards(readings):
    columns = st.columns(4)
    for index, reading in enumerate(readings):
        with columns[index % 4].container(border=True):
            st.metric(reading.label, reading.value)
            status = STATUS_LABELS[reading.level] + (f" · {reading.note}" if reading.note else "")
            st.markdown(f'<span class="badge {LEVEL_CLASS[reading.level]}">'
                        f'{LEVEL_ICON[reading.level]} {status}</span>', unsafe_allow_html=True)
            st.caption(f"مرجع: {reading.reference}")


def render_check():
    current = render_inputs()
    if error := validate_vitals(current):
        st.error(error)
        return

    readings = evaluate_vitals(current)
    render_summary(readings)
    render_cards(readings)

    if st.button("ذخیرهٔ این اندازه‌گیری", type="primary"):
        st.session_state["history"].append(
            {**current, "timestamp": datetime.now().isoformat(timespec="seconds")})
        st.toast("اندازه‌گیری ذخیره شد.", icon="✅")

    with st.expander("آستانه‌های بررسی"):
        st.dataframe(pd.DataFrame(rules_table()), hide_index=True)
        st.caption("قواعد نمونهٔ آموزشی برای بزرگسال در حالت استراحت‌اند و جایگزین ارزیابی پزشکی نیستند.")


# ── روند و سابقه ─────────────────────────────────────────────────────
def history_table() -> pd.DataFrame:
    frame = history_frame()
    status = [STATUS_LABELS[overall_level(evaluate_vitals(record))]
              for record in st.session_state["history"]]
    frame.insert(1, "وضعیت", status)
    names = {key: f"{rule.label} ({rule.unit})" for key, rule in RULES.items()}
    return frame.rename(columns={**names, "timestamp": "زمان", "consciousness": "هوشیاری"})


def export_csv() -> bytes:
    """خروجی CSV با ستون‌های مرتب و برچسب انگلیسی تا در Excel و ابزارهای دیگر به‌هم نریزد."""
    english_states = ["Alert", "New confusion", "Voice", "Pain", "Unresponsive"]
    english_status = {OK: "In range", REVIEW: "Out of range", PRIORITY: "Critical"}
    rows = []
    for record in st.session_state["history"]:
        level = overall_level(evaluate_vitals(record))
        rows.append({
            "timestamp": record["timestamp"].replace("T", " "),
            "systolic_mmHg": record["sys"], "diastolic_mmHg": record["dia"],
            "heart_rate_bpm": record["hr"], "spo2_percent": record["spo2"],
            "resp_rate_per_min": record["rr"], "temperature_C": record["temp"],
            "glucose_mg_dL": record.get("glucose"),
            "consciousness": english_states[CONSCIOUSNESS.index(record["consciousness"])],
            "status": english_status[level],
        })
    frame = pd.DataFrame(rows)
    frame["glucose_mg_dL"] = frame["glucose_mg_dL"].astype("Int64")
    return frame.to_csv(index=False).encode("utf-8")


def trend_chart(frame: pd.DataFrame, keys: list[str]) -> alt.Chart:
    labels = {key: RULES[key].label for key in keys}
    long = (frame.melt("timestamp", keys, var_name="key", value_name="value").dropna()
            .assign(name=lambda d: d["key"].map(labels)))
    bands = pd.DataFrame([{"name": labels[key], "low": RULES[key].low, "high": RULES[key].high}
                          for key in keys])
    color = alt.Color("name:N", title=None, scale=alt.Scale(
        domain=list(labels.values()), range=PALETTE[:len(keys)]))
    band_layer = alt.Chart(bands).mark_rect(opacity=0.12).encode(
        y="low:Q", y2="high:Q", color=color)
    line_layer = alt.Chart(long).mark_line(point=True, strokeWidth=2.5).encode(
        x=alt.X("timestamp:T", title=None, axis=alt.Axis(format="%H:%M")),
        y=alt.Y("value:Q", title=RULES[keys[0]].unit, scale=alt.Scale(zero=False)),
        color=color,
        tooltip=[alt.Tooltip("name:N", title="شاخص"), alt.Tooltip("value:Q", title="مقدار"),
                 alt.Tooltip("timestamp:T", title="زمان", format="%H:%M")],
    )
    return (band_layer + line_layer).properties(height=320, width="container")


def render_trends():
    if len(st.session_state["history"]) < 2:
        st.info("برای مشاهدهٔ روند، دست‌کم دو اندازه‌گیری ذخیره کنید یا سابقهٔ نمونه را بارگذاری کنید.")
        return

    frame = history_frame()
    group = st.radio("شاخص", list(TREND_GROUPS), horizontal=True)
    keys = TREND_GROUPS[group]
    values = frame[keys].dropna(how="all")
    if len(values) < 2:
        st.info("برای این شاخص دست‌کم دو مقدار ثبت‌شده لازم است.")
    else:
        columns = st.columns(len(keys))
        for column, key in zip(columns, keys):
            series = frame[key].dropna()
            delta = f"{series.iloc[-1] - series.iloc[-2]:+g}"
            column.metric(f"{RULES[key].label} (آخرین مقدار)",
                          f"{series.iloc[-1]:g} {RULES[key].unit}", delta, delta_color="off")
        st.altair_chart(trend_chart(frame, keys))
        st.caption("ناحیهٔ رنگی، محدودهٔ مرجع هر شاخص است.")

    with st.expander("جدول سابقه"):
        st.dataframe(history_table(), hide_index=True)


# ── نقطهٔ ورود ───────────────────────────────────────────────────────
def main():
    st.set_page_config(page_title="چک سریع علائم حیاتی", page_icon="🩺", layout="wide")
    st.markdown(STYLE, unsafe_allow_html=True)
    initialize_state()
    render_sidebar()

    check_tab, trends_tab = st.tabs(["⚡ بررسی سریع", "📈 روند و سابقه"])
    with check_tab:
        render_check()
    with trends_tab:
        render_trends()


if __name__ == "__main__":
    main()
