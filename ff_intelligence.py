"""FUEL FORGE adaptive planning, exercise catalogue and notification helpers.

Conservative deterministic starter planner. It does not diagnose, prescribe
calories, set weight-loss goals, or calculate fixed fluid requirements.
"""
from __future__ import annotations

import json
import sqlite3
import uuid
from datetime import date, datetime, timedelta
from pathlib import Path
from typing import Any

try:
    from database.db import DB_PATH
except Exception:
    DB_PATH = Path(__file__).resolve().parent / "fuel_forge.db"

def _db():
    return sqlite3.connect(str(DB_PATH), timeout=25)

def initialize_intelligence_tables():
    with _db() as conn:
        conn.executescript("""
        CREATE TABLE IF NOT EXISTS ff_exercise_library (
            exercise_id INTEGER PRIMARY KEY AUTOINCREMENT,
            title TEXT NOT NULL,
            category TEXT NOT NULL DEFAULT 'General',
            level TEXT NOT NULL DEFAULT 'Beginner',
            description TEXT NOT NULL DEFAULT '',
            equipment TEXT NOT NULL DEFAULT 'None',
            sport_tags TEXT NOT NULL DEFAULT '[]',
            safety_notes TEXT NOT NULL DEFAULT '',
            active INTEGER NOT NULL DEFAULT 1,
            created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
        );
        CREATE TABLE IF NOT EXISTS ff_user_plans (
            plan_id TEXT PRIMARY KEY,
            user_id TEXT NOT NULL,
            start_date TEXT NOT NULL,
            end_date TEXT NOT NULL,
            plan_json TEXT NOT NULL,
            status TEXT NOT NULL DEFAULT 'active',
            created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
            updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
        );
        CREATE INDEX IF NOT EXISTS idx_ff_plans_user_dates ON ff_user_plans(user_id, start_date, end_date);
        CREATE TABLE IF NOT EXISTS ff_notifications (
            notification_id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id TEXT NOT NULL,
            title TEXT NOT NULL,
            body TEXT NOT NULL DEFAULT '',
            scheduled_at TEXT NOT NULL,
            category TEXT NOT NULL DEFAULT 'general',
            source_key TEXT NOT NULL,
            read_at TEXT,
            created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
            UNIQUE(user_id, source_key)
        );
        CREATE INDEX IF NOT EXISTS idx_ff_notifications_user_time ON ff_notifications(user_id, scheduled_at);
        """)
        # Additive migration for installations created by an earlier version.
        columns = {row[1] for row in conn.execute("PRAGMA table_info(ff_notifications)").fetchall()}
        if "push_sent_at" not in columns:
            conn.execute("ALTER TABLE ff_notifications ADD COLUMN push_sent_at TEXT")
        conn.executescript("""
        CREATE TABLE IF NOT EXISTS ff_push_subscriptions (
            subscription_id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id TEXT NOT NULL,
            endpoint TEXT NOT NULL,
            p256dh TEXT NOT NULL,
            auth TEXT NOT NULL,
            created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
            UNIQUE(user_id, endpoint)
        );
        CREATE TABLE IF NOT EXISTS ff_cycle_preferences (
            user_id TEXT PRIMARY KEY,
            consent INTEGER NOT NULL DEFAULT 0,
            last_period_start TEXT,
            cycle_regularity TEXT,
            updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
        );
        """)

def age_from_dob(dob_value: Any, today: date | None = None):
    if not dob_value:
        return None
    try:
        dob = date.fromisoformat(str(dob_value)[:10])
        now = today or date.today()
        if dob > now:
            return None
        return now.year - dob.year - ((now.month, now.day) < (dob.month, dob.day))
    except Exception:
        return None

def _meal_templates(preference: str):
    pref = (preference or "").lower()
    if "vegan" in pref:
        protein = ["dal with rice", "chana or rajma with roti", "tofu and vegetable bowl", "sprouts with a balanced meal"]
    elif "vegetarian" in pref or "eggetarian" in pref:
        protein = ["dal with rice and vegetables", "paneer/tofu with roti", "curd with a balanced thali", "egg bhurji with roti" if "eggetarian" in pref else "chickpea salad with roti"]
    else:
        protein = ["dal and rice with vegetables", "chicken or paneer with roti and vegetables", "egg curry with rice", "beans or fish with a balanced thali"]
    breakfasts = ["poha with curd or a protein side", "vegetable upma with milk/curd", "idli-sambar", "oats with fruit and nuts (if safe for allergies)"]
    lunches = protein
    dinners = ["roti, dal and seasonal vegetables", "rice, dal and vegetables", "vegetable khichdi with curd", "balanced home-cooked thali"]
    snacks = ["fruit with curd", "roasted chana", "milk or fortified alternative with a snack", "peanut-free trail mix if allergies allow"]
    return breakfasts, lunches, dinners, snacks

def _build_personal_goals(profile: dict, sports: list[str], age: int | None):
    try:
        sessions = int(profile.get("training_days_per_week") or 3)
    except Exception:
        sessions = 3
    sessions = max(1, min(5, sessions))
    sport_label = ", ".join(sports[:2]) if sports else "your chosen activity"
    return [
        {"title": "Consistent training", "description": f"Follow your existing routine of up to {sessions} planned training days per week for {sport_label}; keep recovery days and do not add extra sessions just to hit a number.", "tracking": "Planned vs completed sessions"},
        {"title": "Balanced everyday meals", "description": "Include a variety of familiar foods across meals, with a mix of energy foods, protein foods, fruit/vegetables and suitable dairy or alternatives. Eat according to appetite.", "tracking": "Meal variety and user check-ins"},
        {"title": "Hydration awareness", "description": "Keep drinks accessible, check thirst, and include drink breaks around meals and activity. No fixed volume target is prescribed by this starter plan.", "tracking": "Optional drink logs and check-ins"},
        {"title": "Recovery routine", "description": "Keep regular sleep and recovery opportunities, and adjust training when tired, unwell or uncomfortable.", "tracking": "Sleep and recovery check-ins"},
    ]

def _filter_meals_for_allergies(items: list[str], allergy_text: str):
    text = (allergy_text or "").lower()
    aliases = {
        "peanut": ("peanut", "groundnut"),
        "nut": ("nut", "almond", "cashew", "walnut", "pistachio"),
        "dairy": ("dairy", "milk", "curd", "yogurt", "yoghurt", "paneer", "cheese"),
        "milk": ("milk", "curd", "yogurt", "yoghurt", "paneer", "cheese"),
        "egg": ("egg",),
        "gluten": ("gluten", "wheat", "roti", "upma", "bread"),
        "wheat": ("wheat", "roti", "upma", "bread"),
        "soy": ("soy", "tofu"),
        "fish": ("fish",),
        "shellfish": ("shellfish", "prawn", "shrimp", "crab"),
    }
    blocked = set()
    for key, words in aliases.items():
        if key in text:
            blocked.update(words)
    safe = [item for item in items if not any(word in item.lower() for word in blocked)]
    return safe or ["Choose a familiar meal confirmed safe for your allergies with a parent/guardian or qualified clinician."]

def _level_key(level: str):
    s = (level or "").strip().lower()
    if any(x in s for x in ("beginner", "new", "novice")):
        return "Beginner"
    if any(x in s for x in ("advanced", "competitive", "expert")):
        return "Advanced"
    return "Intermediate"

def list_exercises(level: str | None = None, sport: str | None = None):
    initialize_intelligence_tables()
    query = "SELECT exercise_id,title,category,level,description,equipment,sport_tags,safety_notes FROM ff_exercise_library WHERE active=1"
    params = []
    if level:
        query += " AND level=?"
        params.append(_level_key(level))
    query += " ORDER BY category,title"
    with _db() as conn:
        rows = conn.execute(query, params).fetchall()
    result = []
    for row in rows:
        item = dict(zip(["exercise_id","title","category","level","description","equipment","sport_tags","safety_notes"], row))
        try:
            tags = json.loads(item["sport_tags"] or "[]")
        except Exception:
            tags = []
        item["sport_tags"] = tags
        if sport and tags and sport.lower() not in [str(t).lower() for t in tags] and "general" not in [str(t).lower() for t in tags]:
            continue
        result.append(item)
    return result

def add_curated_exercise(title: str, category: str, level: str, description: str,
                         equipment: str = "None", sport_tags=None, safety_notes: str = ""):
    title = str(title or "").strip()[:100]
    if not title:
        raise ValueError("Exercise title is required.")
    level = _level_key(level)
    tags = json.dumps([str(x)[:40] for x in (sport_tags or [])][:12])
    with _db() as conn:
        cur = conn.execute(
            """INSERT INTO ff_exercise_library(title,category,level,description,equipment,sport_tags,safety_notes)
               VALUES(?,?,?,?,?,?,?)""",
            (title, str(category or "General")[:50], level, str(description or "")[:1200],
             str(equipment or "None")[:120], tags, str(safety_notes or "")[:600])
        )
        return cur.lastrowid

def generate_14_day_plan(user_id: str, profile: dict, sports: list[str], start: date | None = None, events: list[dict] | None = None):
    """Create a balanced 14-day starter plan using profile preferences and team-curated exercises."""
    if not user_id:
        raise ValueError("A registered user is required to save a 14-day plan.")
    initialize_intelligence_tables()
    start = start or date.today()
    dob_age = age_from_dob(profile.get("date_of_birth"), start)
    youth_or_unknown = dob_age is None or dob_age < 18
    experience = _level_key(str(profile.get("experience_level", "Beginner")))
    try:
        sessions_per_week = int(profile.get("training_days_per_week") or 3)
    except Exception:
        sessions_per_week = 3
    sessions_per_week = max(1, min(5, sessions_per_week))
    pref = str(profile.get("dietary_preferences") or "")
    allergy_text = str(profile.get("allergies") or "")
    allergies = allergy_text.strip()
    breakfasts, lunches, dinners, snacks = _meal_templates(pref)
    breakfasts = _filter_meals_for_allergies(breakfasts, allergy_text)
    lunches = _filter_meals_for_allergies(lunches, allergy_text)
    dinners = _filter_meals_for_allergies(dinners, allergy_text)
    snacks = _filter_meals_for_allergies(snacks, allergy_text)
    catalogue = list_exercises(level=experience)
    day_rows = []
    event_by_day = {}
    for event in events or []:
        event_day = str(event.get("event_date", ""))[:10]
        if event_day:
            event_by_day.setdefault(event_day, []).append(event)
    for offset in range(14):
        day = start + timedelta(days=offset)
        day_events = event_by_day.get(day.isoformat(), [])
        has_competition = any(str(e.get("event_type", "")).lower() in {"competition", "tournament", "match"} for e in day_events)
        prior_competition = any(
            str(e.get("event_type", "")).lower() in {"competition", "tournament", "match"}
            and str(e.get("event_date", ""))[:10] == (day + timedelta(days=1)).isoformat()
            for e in (events or [])
        )
        training_day = (offset % 7) < sessions_per_week
        if has_competition:
            workout = {
                "title": "Competition / event day",
                "category": "Event",
                "level": experience,
                "description": "Follow your coach's event-day guidance. Keep warm-up, food, fluids and recovery familiar and comfortable; do not add extra training.",
                "equipment": "As directed by coach",
                "source": "calendar_event",
                "safety_notes": "No additional exercise prescription on competition day."
            }
        elif prior_competition:
            workout = {
                "title": "Pre-event recovery",
                "category": "Recovery",
                "level": "All levels",
                "description": "Prioritise recovery and familiar light movement or rest before the upcoming event, following coach guidance.",
                "equipment": "None",
                "source": "event_adaptation",
                "safety_notes": "Avoid adding extra training before an event."
            }
        elif training_day:
            if catalogue:
                chosen = catalogue[(offset // 7 * 3 + offset) % len(catalogue)]
                workout = {
                    "title": chosen["title"], "category": chosen["category"],
                    "level": chosen["level"], "description": chosen["description"],
                    "equipment": chosen["equipment"], "source": "team_curated_library",
                    "safety_notes": chosen["safety_notes"],
                }
            else:
                workout = {
                    "title": "Sport practice / coach-approved session",
                    "category": "Sport practice", "level": experience,
                    "description": "Follow your coach/team programme and keep the session comfortable. Add team-approved exercises to the Exercise Library to personalise this slot.",
                    "equipment": "As directed by coach", "source": "coach_programme",
                    "safety_notes": "No exercise prescription has been invented; use a qualified coach's guidance."
                }
        else:
            workout = {
                "title": "Recovery / light movement or rest",
                "category": "Recovery", "level": "All levels",
                "description": "Choose rest or comfortable everyday movement according to how you feel.",
                "equipment": "None", "source": "recovery_guidance", "safety_notes": ""
            }
        idx = offset % 4
        day_rows.append({
            "date": day.isoformat(),
            "training": workout,
            "meals": {
                "breakfast": breakfasts[idx % len(breakfasts)],
                "lunch": lunches[(idx + offset // 3) % len(lunches)],
                "dinner": dinners[(idx + offset // 2) % len(dinners)],
                "snack": snacks[(idx + offset) % len(snacks)],
                "allergy_note": ("Check every ingredient and cross-contact risk against the saved allergy information: " + allergies) if allergies else "Check personal preferences and allergies before eating."
            },
            "hydration": [
                {"time": "08:00", "label": "Morning drink check-in", "guidance": "Have a drink with your morning routine if thirsty."},
                {"time": "12:30", "label": "Midday drink check-in", "guidance": "Check thirst and drink with lunch."},
                {"time": "16:00", "label": "Afternoon drink check-in", "guidance": "Keep fluids accessible, especially around activity."},
            ],
            "calendar_events": [{"title": str(e.get("title", "Event")), "type": str(e.get("event_type", "special")), "time": str(e.get("start_time", ""))} for e in day_events],
            "notes": "Flexible starter suggestions, not a rigid prescription. Adjust for appetite, access, culture, health needs and coach/clinician advice."
        })
    plan = {
        "plan_id": uuid.uuid4().hex,
        "start_date": start.isoformat(),
        "end_date": (start + timedelta(days=13)).isoformat(),
        "age_years": dob_age,
        "safety_mode": "YOUTH" if youth_or_unknown else "ADULT",
        "experience_level": experience,
        "sports": sports or [],
        "goals": _build_personal_goals(profile, sports, dob_age),
        "days": day_rows,
        "created_at": datetime.now().isoformat(timespec="seconds"),
        "version": 1
    }
    with _db() as conn:
        conn.execute(
            "INSERT INTO ff_user_plans(plan_id,user_id,start_date,end_date,plan_json,status) VALUES(?,?,?,?,?,'active')",
            (plan["plan_id"], str(user_id), plan["start_date"], plan["end_date"], json.dumps(plan))
        )
    create_plan_notifications(str(user_id), plan)
    return plan

def get_current_plan(user_id: str, today: date | None = None):
    initialize_intelligence_tables()
    day = (today or date.today()).isoformat()
    with _db() as conn:
        row = conn.execute(
            """SELECT plan_json FROM ff_user_plans
               WHERE user_id=? AND start_date<=? AND end_date>=? AND status='active'
               ORDER BY created_at DESC LIMIT 1""", (str(user_id), day, day)
        ).fetchone()
    if not row:
        return None
    try:
        return json.loads(row[0])
    except Exception:
        return None

def create_plan_notifications(user_id: str, plan: dict):
    initialize_intelligence_tables()
    rows = []
    for day in plan.get("days", []):
        day_text = day.get("date", "")
        workout = day.get("training", {})
        rows.append((f"{day_text}T07:30:00", "Training plan", workout.get("title", "Training / recovery"), "training", f"plan:{plan['plan_id']}:{day_text}:training"))
        for meal_key, tm, label in [
            ("breakfast","08:00","Breakfast suggestion"),
            ("lunch","12:30","Lunch suggestion"),
            ("snack","16:00","Snack suggestion"),
            ("dinner","19:30","Dinner suggestion"),
        ]:
            rows.append((f"{day_text}T{tm}:00", label, day.get("meals", {}).get(meal_key, ""), "meal", f"plan:{plan['plan_id']}:{day_text}:{meal_key}"))
        for drink in day.get("hydration", []):
            rows.append((f"{day_text}T{drink['time']}:00", drink.get("label","Drink check-in"), drink.get("guidance",""), "hydration", f"plan:{plan['plan_id']}:{day_text}:drink:{drink['time']}"))
    with _db() as conn:
        conn.executemany(
            """INSERT OR IGNORE INTO ff_notifications(user_id,title,body,scheduled_at,category,source_key)
               VALUES(?,?,?,?,?,?)""",
            [(user_id, title, body, when, category, key) for when,title,body,category,key in rows]
        )

def sync_event_notifications(user_id: str, events: list[dict]):
    initialize_intelligence_tables()
    rows = []
    for event in events or []:
        event_id = event.get("event_id") or event.get("id") or f"{event.get('event_date')}:{event.get('title')}"
        day = str(event.get("event_date",""))[:10]
        tm = str(event.get("start_time","09:00"))[:5]
        if len(day) != 10:
            continue
        title = str(event.get("title","Upcoming event"))[:120]
        body = str(event.get("description",""))[:500]
        rows.append((user_id, title, body, f"{day}T{tm}:00", str(event.get("event_type","event")), f"event:{event_id}"))
    with _db() as conn:
        conn.executemany(
            """INSERT INTO ff_notifications(user_id,title,body,scheduled_at,category,source_key)
               VALUES(?,?,?,?,?,?)
               ON CONFLICT(user_id,source_key) DO UPDATE SET
               title=excluded.title, body=excluded.body, scheduled_at=excluded.scheduled_at,
               category=excluded.category, read_at=NULL, push_sent_at=NULL""", rows
        )

def list_notifications(user_id: str, limit: int = 200):
    initialize_intelligence_tables()
    with _db() as conn:
        rows = conn.execute(
            """SELECT notification_id,title,body,scheduled_at,category,read_at
               FROM ff_notifications WHERE user_id=?
               ORDER BY scheduled_at ASC LIMIT ?""", (str(user_id), int(limit))
        ).fetchall()
    keys = ["notification_id","title","body","scheduled_at","category","read_at"]
    return [dict(zip(keys, row)) for row in rows]

def mark_notification_read(user_id: str, notification_id: int):
    initialize_intelligence_tables()
    with _db() as conn:
        conn.execute(
            "UPDATE ff_notifications SET read_at=? WHERE user_id=? AND notification_id=?",
            (datetime.now().isoformat(timespec="seconds"), str(user_id), int(notification_id))
        )

def get_cycle_preference(user_id: str):
    initialize_intelligence_tables()
    with _db() as conn:
        row = conn.execute(
            "SELECT consent,last_period_start,cycle_regularity FROM ff_cycle_preferences WHERE user_id=?",
            (str(user_id),)
        ).fetchone()
    if not row or not row[0]:
        return None
    return {"consent": True, "last_period_start": row[1], "cycle_regularity": row[2]}

def save_cycle_preference(user_id: str, consent: bool, last_period_start: str | None = None,
                          regularity: str | None = None):
    initialize_intelligence_tables()
    with _db() as conn:
        conn.execute(
            """INSERT INTO ff_cycle_preferences(user_id,consent,last_period_start,cycle_regularity,updated_at)
               VALUES(?,?,?,?,CURRENT_TIMESTAMP)
               ON CONFLICT(user_id) DO UPDATE SET consent=excluded.consent,
               last_period_start=excluded.last_period_start,cycle_regularity=excluded.cycle_regularity,
               updated_at=CURRENT_TIMESTAMP""",
            (str(user_id), 1 if consent else 0, last_period_start if consent else None, regularity if consent else None)
        )

def save_push_subscription(user_id: str, subscription: dict):
    initialize_intelligence_tables()
    keys = subscription.get("keys", {})
    endpoint = subscription.get("endpoint")
    p256dh, auth = keys.get("p256dh"), keys.get("auth")
    if not all([endpoint, p256dh, auth]):
        raise ValueError("Incomplete push subscription.")
    with _db() as conn:
        conn.execute(
            """INSERT OR REPLACE INTO ff_push_subscriptions(user_id,endpoint,p256dh,auth)
               VALUES(?,?,?,?)""", (str(user_id), endpoint, p256dh, auth)
        )
