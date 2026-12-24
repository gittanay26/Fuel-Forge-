"""
FUEL FORGE Safety & Fitness Intelligence Engine.
Deterministic, conservative helper calculations. Not a medical device.
""": (5.0, 8.0),
    "football": (5.0, 9.0),
    "soccer": (5.0, 9.0),
    "cricket": (3.0, 6.
from __future__ import annotations
from datetime import date
from typing import Any

# Conservative broad MET approximations for session-level estimates.
# These are ranges, not individualized measurements.
SPORT_MET_RANGES = {
    "badminton": (4.5, 7.0),
    "basketball"0),
    "running": (6.0, 10.0),
    "cycling": (4.0, 8.0),
    "swimming": (5.0, 9.0),
    "tennis": (5.0, 8.0),
    "volleyball": (3.0, 6.0),
    "gym": (3.0, 6.0),
    "strength": (3.0, 6.0),
    "walking": (2.5, 4.0),
}

RED_FLAG_TERMS = (
    "chest pain", "fainted", "fainting", "passed out", "confusion",
    "severe breathlessness", "can't breathe", "cannot breathe",
    "heat stroke", "severe dizziness", "concussion",
)
CAUTION_TERMS = (
    "asthma", "diabetes", "heart condition", "heart disease",
    "seizure", "epilepsy", "pregnan", "eating disorder",
    "kidney disease", "kidney condition", "medication",
    "injury", "pain", "swelling", "allergy",
)

def age_from_dob(dob: Any, today: date | None = None) -> int | None:
    if not dob:
        return None
    try:
        born = date.fromisoformat(str(dob)[:10])
        today = today or date.today()
        if born > today:
            return None
        return today.year - born.year - ((today.month, today.day) < (born.month, born.day))
    except (TypeError, ValueError):
        return None

def athlete_safety_mode(age: int | None) -> str:
    if age is None:
        return "AGE_NOT_VERIFIED"
    return "YOUTH" if age < 18 else "ADULT"

def screen_health_notes(*values: Any) -> dict:
    text = " ".join(str(v or "") for v in values).lower()
    red_flags = [term for term in RED_FLAG_TERMS if term in text]
    cautions = [term for term in CAUTION_TERMS if term in text]
    return {
        "red_flag_terms_detected": red_flags,
        "medical_caution_terms_detected": cautions,
        "requires_professional_review": bool(red_flags or cautions),
        "note": (
            "Potential urgent symptom terms detected. Stop exercise and seek urgent medical assessment."
            if red_flags else
            "Health or injury information needs individualized review by a qualified healthcare professional before modifying exercise."
            if cautions else
            "No caution terms detected in the supplied notes; this does not prove medical clearance."
        )
    }

def estimate_session_energy_kcal(weight_kg: Any, duration_minutes: Any,
                                 sport: str, age: int | None) -> dict:
    """Broad MET range; youth estimates are intentionally withheld."""
    try:
        weight = float(weight_kg)
        minutes = float(duration_minutes)
    except (TypeError, ValueError):
        return {"available": False, "reason": "Valid body mass and session duration are required."}
    if age is None:
        return {"available": False, "reason": "Date of birth is needed to select age-appropriate estimation rules."}
    if age < 18:
        return {
            "available": False,
            "reason": "FUEL FORGE does not calculate calorie-burn targets for youth athletes. Focus on skill, enjoyment, recovery and adequate food.",
        }
    if not (30 <= weight <= 250 and 1 <= minutes <= 600):
        return {"available": False, "reason": "Values are outside the supported estimation range."}
    sport_key = str(sport or "").lower()
    met_range = next((v for k, v in SPORT_MET_RANGES.items() if k in sport_key), None)
    if not met_range:
        return {"available": False, "reason": "No suitable activity-intensity estimate is available for this sport."}
    low_met, high_met = met_range
    # Gross energy estimate: MET × 3.5 × kg / 200 × minutes.
    low = low_met * 3.5 * weight / 200 * minutes
    high = high_met * 3.5 * weight / 200 * minutes
    return {
        "available": True,
        "estimate_kcal_range": [round(low / 10) * 10, round(high / 10) * 10],
        "method": "Broad MET-based gross-energy estimate",
        "uncertainty": "Substantial individual variation; intensity, breaks, technique, fitness and environment affect results.",
        "safety": "Informational only. Never use exercise calories to compensate for food or set a calorie restriction target.",
    }

def build_safety_context(profile: dict, selected_sports: list[str] | None = None) -> dict:
    profile = profile or {}
    age = age_from_dob(profile.get("date_of_birth"))
    mode = athlete_safety_mode(age)
    screening = screen_health_notes(
        profile.get("health_notes"), profile.get("injuries"),
        profile.get("allergies")
    )
    return {
        "age_years": age if age is not None else "Not verified",
        "age_safety_mode": mode,
        "sports": selected_sports or [],
        "health_screen": screening,
        "calculation_policy": {
            "youth": "No calorie deficit, weight-loss target, body-composition target, calorie-burn goal, adult BMI interpretation or fixed water prescription. Prioritize growth, adequate varied food, skill development, enjoyable age-appropriate activity, rest and guardian/coach support.",
            "adult": "Use validated adult equations only when all required inputs are available; present estimates as ranges with uncertainty, never diagnoses or rigid prescriptions.",
            "unknown_age": "Do not calculate age-dependent targets or prescribe a training load until date of birth is verified.",
            "hydration": "Do not prescribe a universal ml/kg or fixed daily target. Use thirst, access to fluids, conditions, session duration, sweat losses and clinician guidance; never encourage rapid/excessive drinking.",
            "medical": "Do not diagnose, clear an athlete, prescribe treatment or alter medication. With injury, illness, medical condition or red-flag symptoms, recommend stopping/adjusting activity and professional assessment as appropriate.",
        },
        "energy_estimation": "Adult-only, broad MET range when sport, duration and body mass are available. Withhold youth estimates.",
    }


def summarize_training_load(training_logs: list[dict] | None, today: date | None = None) -> dict:
    """Summarize recorded sessions; descriptive only, not a training prescription."""
    today = today or date.today()
    rows = []
    for row in training_logs or []:
        try:
            d = date.fromisoformat(str(row.get("session_date", ""))[:10])
            mins = float(row.get("duration_minutes", 0) or 0)
            if mins > 0 and d <= today:
                rows.append((d, mins))
        except (TypeError, ValueError):
            continue
    week_start = today - __import__("datetime").timedelta(days=6)
    recent = [(d, m) for d, m in rows if week_start <= d <= today]
    return {
        "sessions_last_7_days": len(recent),
        "recorded_minutes_last_7_days": round(sum(m for _, m in recent)),
        "average_session_minutes_last_7_days": round(sum(m for _, m in recent) / len(recent)) if recent else 0,
        "latest_session_date": max((d for d, _ in rows), default=None).isoformat() if rows else None,
        "interpretation": "Recorded activity only; missing logs are not assumed to mean inactivity. This is not a readiness score or a recommended training load.",
    }

def summarize_hydration(hydration_logs: list[dict] | None, selected_goal_ml: Any,
                        today: date | None = None) -> dict:
    """Compare logged intake only with the athlete's own selected tracking goal."""
    today = today or date.today()
    total = 0
    for row in hydration_logs or []:
        if str(row.get("log_date", ""))[:10] == today.isoformat():
            try:
                total += max(0, int(float(row.get("amount_ml", 0) or 0)))
            except (TypeError, ValueError):
                continue
    try:
        goal = int(float(selected_goal_ml))
        if goal <= 0:
            goal = None
    except (TypeError, ValueError):
        goal = None
    return {
        "logged_today_ml": total,
        "athlete_selected_tracking_goal_ml": goal,
        "progress_percent_of_selected_goal": round(100 * total / goal, 1) if goal else None,
        "remaining_to_selected_goal_ml": max(0, goal - total) if goal else None,
        "interpretation": "A tracking comparison only, not a medical fluid requirement. Do not force fluids or drink beyond thirst to reach a number.",
    }

def build_calculation_summary(profile: dict, training_logs: list[dict] | None = None,
                              hydration_logs: list[dict] | None = None,
                              selected_hydration_goal_ml: Any = None,
                              selected_sports: list[str] | None = None,
                              today: date | None = None) -> dict:
    """Single safe summary used by the app dashboard and AI context."""
    today = today or date.today()
    safety = build_safety_context(profile or {}, selected_sports)
    training = summarize_training_load(training_logs, today)
    hydration = summarize_hydration(hydration_logs, selected_hydration_goal_ml, today)
    age_value = safety["age_years"]
    age_number = age_value if isinstance(age_value, int) else None
    latest_energy = {"available": False, "reason": "No recorded training session is available."}
    if training_logs:
        valid_rows = []
        for row in training_logs:
            try:
                d = date.fromisoformat(str(row.get("session_date", ""))[:10])
                mins = float(row.get("duration_minutes", 0) or 0)
                if mins > 0 and d <= today:
                    valid_rows.append((d, row, mins))
            except (TypeError, ValueError):
                continue
        if valid_rows:
            _, latest_row, latest_minutes = max(valid_rows, key=lambda x: x[0])
            latest_energy = estimate_session_energy_kcal(
                (profile or {}).get("weight_kg"),
                latest_minutes,
                latest_row.get("sport", ""),
                age_number,
            )
    return {
        "age_years": safety["age_years"],
        "age_safety_mode": safety["age_safety_mode"],
        "health_screen": safety["health_screen"],
        "training_summary": training,
        "hydration_summary": hydration,
        "latest_session_energy_estimate": latest_energy,
        "calculation_policy": safety["calculation_policy"],
        "energy_estimation_policy": safety["energy_estimation"],
    }
