"""منطق بررسی علائم حیاتی؛ مستقل از Streamlit و قابل آزمون.

قواعد، نمونهٔ آموزشی برای بزرگسال در حالت استراحت‌اند و جایگزین ارزیابی پزشکی نیستند.
منابع: MedlinePlus (Vital Signs، Pulse Oximetry)، AHA (فشار خون بسیار بالا)، CDC (قند خون پایین).
"""
import random
from dataclasses import dataclass
from datetime import datetime, timedelta

OK, REVIEW, PRIORITY = 0, 1, 2
STATUS_LABELS = {OK: "در محدوده", REVIEW: "خارج از محدوده", PRIORITY: "بحرانی"}


@dataclass(frozen=True)
class Rule:
    label: str
    unit: str
    low: float
    high: float
    crit_low: float | None = None   # مقدار کمتر از این: بحرانی
    crit_high: float | None = None  # مقدار بیشتر از این: بحرانی

    def level(self, value: float) -> int:
        below = self.crit_low is not None and value < self.crit_low
        above = self.crit_high is not None and value > self.crit_high
        if below or above:
            return PRIORITY
        return OK if self.low <= value <= self.high else REVIEW

    def direction(self, value: float) -> str:
        if value < self.low:
            return "پایین‌تر از مرجع"
        return "بالاتر از مرجع" if value > self.high else ""


RULES = {
    "sys": Rule("فشار سیستولیک", "mmHg", 90, 120, 80, 180),
    "dia": Rule("فشار دیاستولیک", "mmHg", 60, 80, None, 120),
    "hr": Rule("ضربان قلب", "bpm", 60, 100, 40, 130),
    "spo2": Rule("اشباع اکسیژن", "%", 95, 100, 89, None),
    "rr": Rule("نرخ تنفس", "/min", 12, 18, 8, 25),
    "temp": Rule("دمای بدن", "°C", 36.5, 37.3, 35.0, 40.0),
    "glucose": Rule("قند خون ناشتا", "mg/dL", 70, 99, 54, None),
}
CONSCIOUSNESS = ["هوشیار", "گیجی جدید", "پاسخ به صدا", "پاسخ به درد", "بدون پاسخ"]

TREND_GROUPS = {
    "فشار خون": ["sys", "dia"],
    "ضربان قلب": ["hr"],
    "اشباع اکسیژن": ["spo2"],
    "نرخ تنفس": ["rr"],
    "دمای بدن": ["temp"],
    "قند خون": ["glucose"],
}

NORMAL_SAMPLE = {
    "sys": 115, "dia": 75, "hr": 72, "spo2": 98, "temp": 36.8,
    "rr": 16, "glucose": 90, "consciousness": CONSCIOUSNESS[0],
}
REVIEW_SAMPLE = {
    **NORMAL_SAMPLE, "sys": 138, "dia": 88, "hr": 108, "spo2": 93,
    "temp": 37.9, "rr": 21, "glucose": 118,
}
ALERT_SAMPLE = {
    **NORMAL_SAMPLE, "sys": 185, "dia": 95, "hr": 112, "spo2": 87,
    "temp": 38.4, "rr": 26,
}
PRESETS = {
    "نمونهٔ پایه": NORMAL_SAMPLE,
    "نمونهٔ خارج از محدوده": REVIEW_SAMPLE,
    "نمونهٔ بحرانی": ALERT_SAMPLE,
}


@dataclass(frozen=True)
class Reading:
    label: str
    value: str
    level: int
    reference: str
    note: str = ""


def validate_vitals(vitals: dict) -> str | None:
    if vitals["sys"] <= vitals["dia"]:
        return "فشار سیستولیک باید بیشتر از دیاستولیک باشد."
    return None


def _reading(key: str, value: float) -> Reading:
    rule = RULES[key]
    text = f"{value:.1f}" if key == "temp" else f"{value:g}"
    return Reading(rule.label, f"{text} {rule.unit}", rule.level(value),
                   f"{rule.low:g}–{rule.high:g} {rule.unit}", rule.direction(value))


def evaluate_vitals(vitals: dict) -> list[Reading]:
    if (error := validate_vitals(vitals)) is not None:
        raise ValueError(error)

    bp_checks = [(RULES[k].level(vitals[k]), RULES[k].direction(vitals[k])) for k in ("sys", "dia")]
    bp_level, bp_note = max(bp_checks, key=lambda check: check[0])
    sys_rule, dia_rule = RULES["sys"], RULES["dia"]
    readings = [Reading(
        "فشار خون", f"{vitals['sys']}/{vitals['dia']} mmHg", bp_level,
        f"{sys_rule.low:g}–{sys_rule.high:g} / {dia_rule.low:g}–{dia_rule.high:g} mmHg", bp_note,
    )]
    readings += [_reading(key, vitals[key]) for key in ("hr", "spo2", "rr", "temp")]

    state = vitals.get("consciousness", CONSCIOUSNESS[0])
    readings.append(Reading("سطح هوشیاری", state, OK if state == CONSCIOUSNESS[0] else PRIORITY,
                            CONSCIOUSNESS[0]))
    if vitals.get("glucose") is not None:
        readings.append(_reading("glucose", vitals["glucose"]))
    return readings


def overall_level(readings: list[Reading]) -> int:
    return max(reading.level for reading in readings)


def flagged(readings: list[Reading], level: int) -> list[str]:
    return [reading.label for reading in readings if reading.level == level]


def rules_table() -> list[dict]:
    def bound(sign, limit):
        return f"{sign} {limit:g}" if limit is not None else "—"

    return [{
        "شاخص": rule.label, "واحد": rule.unit,
        "محدودهٔ مرجع": f"{rule.low:g}–{rule.high:g}",
        "بحرانی (پایین)": bound("<", rule.crit_low),
        "بحرانی (بالا)": bound(">", rule.crit_high),
    } for rule in RULES.values()]


def sample_history(count: int = 8, now: datetime | None = None) -> list[dict]:
    """سابقهٔ ساختگی با روند تدریجی از نمونهٔ پایه به نمونهٔ خارج از محدوده."""
    now = now or datetime.now()
    rng = random.Random(7)
    noise = {"sys": 3, "dia": 2, "hr": 3, "spo2": 0.6, "rr": 1, "glucose": 4}
    records = []
    for i in range(count):
        step = i / (count - 1)
        record = {key: round(NORMAL_SAMPLE[key] + (REVIEW_SAMPLE[key] - NORMAL_SAMPLE[key]) * step
                             + rng.uniform(-spread, spread))
                  for key, spread in noise.items()}
        record["spo2"] = min(record["spo2"], 100)
        record["temp"] = round(36.8 + 1.1 * step + rng.uniform(-0.1, 0.1), 1)
        record["consciousness"] = CONSCIOUSNESS[0]
        record["timestamp"] = (now - timedelta(minutes=15 * (count - 1 - i))).isoformat(timespec="seconds")
        records.append(record)
    return records
