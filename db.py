import sqlite3
import json
from pathlib import Path

DB_PATH = Path(__file__).resolve().parent / "fuel_forge.db"


def get_connection():
    connection = sqlite3.connect(DB_PATH, timeout=20)
    connection.row_factory = sqlite3.Row
    connection.execute("PRAGMA foreign_keys = ON")
    connection.execute("PRAGMA busy_timeout = 20000")
    return connection


def add_missing_columns(connection, table, columns):
    existing_columns = {
        row["name"]
        for row in connection.execute(f"PRAGMA table_info({table})").fetchall()
    }
    for column_name, column_type in columns.items():
        if column_name not in existing_columns:
            connection.execute(
                f"ALTER TABLE {table} ADD COLUMN {column_name} {column_type}"
            )


def initialize_database():
    with get_connection() as connection:
        connection.execute("""
            CREATE TABLE IF NOT EXISTS users (
                user_id INTEGER PRIMARY KEY AUTOINCREMENT,
                username TEXT NOT NULL COLLATE NOCASE UNIQUE,
                email TEXT NOT NULL COLLATE NOCASE UNIQUE,
                password_hash TEXT NOT NULL,
                password_salt TEXT NOT NULL,
                email_verified INTEGER NOT NULL DEFAULT 0,
                created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
            )
        """)
        # Safe migration for databases created before email verification existed.
        existing_user_columns = {
            row["name"]
            for row in connection.execute("PRAGMA table_info(users)").fetchall()
        }
        if "email_verified" not in existing_user_columns:
            # Existing accounts predate verification. Preserve their ability to log in
            # by treating them as established accounts during this one-time migration.
            connection.execute(
                "ALTER TABLE users ADD COLUMN email_verified INTEGER NOT NULL DEFAULT 1"
            )

        connection.execute("""
            CREATE TABLE IF NOT EXISTS account_tokens (
                token_id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER NOT NULL,
                purpose TEXT NOT NULL CHECK (purpose IN ('verify_email', 'password_reset')),
                token_hash TEXT NOT NULL,
                token_salt TEXT NOT NULL,
                expires_at TEXT NOT NULL,
                used_at TEXT,
                attempts INTEGER NOT NULL DEFAULT 0,
                created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
                FOREIGN KEY (user_id) REFERENCES users(user_id) ON DELETE CASCADE
            )
        """)
        connection.execute("""
            CREATE INDEX IF NOT EXISTS idx_account_tokens_user_purpose
            ON account_tokens(user_id, purpose, created_at)
        """)

        connection.execute("""
            CREATE TABLE IF NOT EXISTS athlete_profiles (
                profile_id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER NOT NULL UNIQUE,
                full_name TEXT,
                date_of_birth TEXT,
                gender TEXT,
                height_cm REAL,
                weight_kg REAL,
                dominant_hand TEXT,
                dominant_foot TEXT,
                experience_level TEXT,
                training_goal TEXT,
                training_days_per_week INTEGER,
                session_duration_minutes INTEGER,
                training_environment TEXT,
                equipment TEXT,
                health_notes TEXT,
                injuries TEXT,
                allergies TEXT,
                dietary_preferences TEXT,
                coaching_style TEXT,
                language TEXT DEFAULT 'English',
                reminders_enabled INTEGER DEFAULT 1,
                onboarding_completed INTEGER DEFAULT 0,
                updated_at TEXT DEFAULT CURRENT_TIMESTAMP,
                FOREIGN KEY (user_id) REFERENCES users(user_id) ON DELETE CASCADE
            )
        """)
        add_missing_columns(connection, "athlete_profiles", {
            "full_name": "TEXT",
            "training_goal": "TEXT",
            "training_days_per_week": "INTEGER",
            "session_duration_minutes": "INTEGER",
            "training_environment": "TEXT",
            "equipment": "TEXT",
            "health_notes": "TEXT",
            "injuries": "TEXT",
            "allergies": "TEXT",
            "dietary_preferences": "TEXT",
            "coaching_style": "TEXT",
            "language": "TEXT DEFAULT 'English'",
            "reminders_enabled": "INTEGER DEFAULT 1",
            "onboarding_completed": "INTEGER DEFAULT 0",
            "updated_at": "TEXT",
        })

        connection.execute("""
            CREATE TABLE IF NOT EXISTS athlete_sports (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER NOT NULL,
                sport TEXT NOT NULL,
                roles TEXT,
                FOREIGN KEY (user_id) REFERENCES users(user_id) ON DELETE CASCADE
            )
        """)
        connection.execute("""
            CREATE TABLE IF NOT EXISTS athlete_goals (
                goal_id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER NOT NULL,
                goal_name TEXT NOT NULL,
                description TEXT,
                target_date TEXT,
                status TEXT DEFAULT 'active',
                created_at TEXT DEFAULT CURRENT_TIMESTAMP,
                FOREIGN KEY (user_id) REFERENCES users(user_id) ON DELETE CASCADE
            )
        """)
        connection.execute("""
            CREATE TABLE IF NOT EXISTS training_history (
                training_id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER NOT NULL,
                sport TEXT,
                session_date TEXT NOT NULL,
                duration_minutes INTEGER,
                session_type TEXT,
                notes TEXT,
                FOREIGN KEY (user_id) REFERENCES users(user_id) ON DELETE CASCADE
            )
        """)
        connection.execute("""
            CREATE TABLE IF NOT EXISTS coaching_history (
                coaching_id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER NOT NULL,
                feature_name TEXT NOT NULL,
                sport TEXT,
                request_summary TEXT,
                created_at TEXT DEFAULT CURRENT_TIMESTAMP,
                FOREIGN KEY (user_id) REFERENCES users(user_id) ON DELETE CASCADE
            )
        """)
        for index_name, table in (
            ("idx_sports_user", "athlete_sports"),
            ("idx_goals_user", "athlete_goals"),
            ("idx_training_user", "training_history"),
            ("idx_coaching_user", "coaching_history"),
        ):
            connection.execute(
                f"CREATE INDEX IF NOT EXISTS {index_name} ON {table}(user_id)"
            )

        # Additive analytics tables. Existing tables and records are preserved.
        connection.execute("""
            CREATE TABLE IF NOT EXISTS hydration_logs (
                hydration_id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER NOT NULL,
                amount_ml INTEGER NOT NULL CHECK(amount_ml > 0),
                beverage TEXT NOT NULL DEFAULT 'Water',
                logged_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
                log_date TEXT NOT NULL DEFAULT (date('now')),
                notes TEXT,
                FOREIGN KEY(user_id) REFERENCES users(user_id) ON DELETE CASCADE
            )
        """)
        connection.execute("""
            CREATE TABLE IF NOT EXISTS nutrition_logs (
                nutrition_id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER NOT NULL,
                food_name TEXT NOT NULL,
                meal_type TEXT,
                calories_kcal REAL,
                protein_g REAL,
                carbohydrates_g REAL,
                fats_g REAL,
                logged_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
                log_date TEXT NOT NULL DEFAULT (date('now')),
                notes TEXT,
                FOREIGN KEY(user_id) REFERENCES users(user_id) ON DELETE CASCADE
            )
        """)
        connection.execute("""
            CREATE TABLE IF NOT EXISTS recovery_logs (
                recovery_id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER NOT NULL,
                sleep_minutes INTEGER,
                sleep_quality TEXT,
                energy_level INTEGER CHECK(energy_level IS NULL OR energy_level BETWEEN 1 AND 5),
                soreness_level INTEGER CHECK(soreness_level IS NULL OR soreness_level BETWEEN 1 AND 5),
                stress_level INTEGER CHECK(stress_level IS NULL OR stress_level BETWEEN 1 AND 5),
                readiness_score INTEGER CHECK(readiness_score IS NULL OR readiness_score BETWEEN 0 AND 100),
                logged_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
                log_date TEXT NOT NULL DEFAULT (date('now')),
                notes TEXT,
                FOREIGN KEY(user_id) REFERENCES users(user_id) ON DELETE CASCADE,
                CHECK(sleep_minutes IS NULL OR sleep_minutes >= 0)
            )
        """)
        for index_name, table in (
            ("idx_hydration_user_date", "hydration_logs"),
            ("idx_nutrition_user_date", "nutrition_logs"),
            ("idx_recovery_user_date", "recovery_logs"),
        ):
            connection.execute(
                f"CREATE INDEX IF NOT EXISTS {index_name} ON {table}(user_id, log_date)"
            )

        # Additive planner tables. Existing users, profiles and analytics are preserved.
        connection.execute("""
            CREATE TABLE IF NOT EXISTS planner_events (
                event_id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER NOT NULL,
                event_type TEXT NOT NULL,
                title TEXT NOT NULL,
                description TEXT,
                event_date TEXT NOT NULL,
                start_time TEXT,
                duration_minutes INTEGER,
                status TEXT NOT NULL DEFAULT 'planned',
                source TEXT NOT NULL DEFAULT 'user',
                plan_group_id TEXT,
                actual_notes TEXT,
                created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
                updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
                FOREIGN KEY(user_id) REFERENCES users(user_id) ON DELETE CASCADE
            )
        """)
        connection.execute("""
            CREATE INDEX IF NOT EXISTS idx_planner_events_user_date
            ON planner_events(user_id, event_date, start_time)
        """)
        connection.execute("""
            CREATE TABLE IF NOT EXISTS hydration_goal_settings (
                user_id INTEGER PRIMARY KEY,
                target_ml INTEGER NOT NULL CHECK(target_ml BETWEEN 500 AND 6000),
                updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
                FOREIGN KEY(user_id) REFERENCES users(user_id) ON DELETE CASCADE
            )
        """)

        connection.execute("""
            CREATE TABLE IF NOT EXISTS weight_logs (
                weight_id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER NOT NULL,
                weight_kg REAL NOT NULL CHECK(weight_kg > 0 AND weight_kg < 500),
                log_date TEXT NOT NULL DEFAULT (date('now')),
                notes TEXT,
                created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
                FOREIGN KEY(user_id) REFERENCES users(user_id) ON DELETE CASCADE
            )
        """)
        connection.execute("""
            CREATE INDEX IF NOT EXISTS idx_weight_logs_user_date
            ON weight_logs(user_id, log_date)
        """)


def save_athlete_profile(user_id, profile_data):
    allowed_fields = {
        "full_name", "date_of_birth", "gender", "height_cm", "weight_kg",
        "dominant_hand", "dominant_foot", "experience_level", "training_goal",
        "training_days_per_week", "session_duration_minutes",
        "training_environment", "equipment", "health_notes", "injuries",
        "allergies", "dietary_preferences", "coaching_style", "language",
        "reminders_enabled", "onboarding_completed",
    }
    data = {key: value for key, value in profile_data.items() if key in allowed_fields}
    if not data:
        return False

    columns = list(data)
    placeholders = ", ".join("?" for _ in columns)
    columns_sql = ", ".join(columns)
    update_sql = ", ".join(f"{column} = excluded.{column}" for column in columns)

    with get_connection() as connection:
        connection.execute(
            f"""
            INSERT INTO athlete_profiles (user_id, {columns_sql}, updated_at)
            VALUES (?, {placeholders}, CURRENT_TIMESTAMP)
            ON CONFLICT(user_id) DO UPDATE SET
                {update_sql}, updated_at = CURRENT_TIMESTAMP
            """,
            [user_id] + list(data.values()),
        )
    return True


def get_athlete_profile(user_id):
    with get_connection() as connection:
        profile = connection.execute(
            "SELECT * FROM athlete_profiles WHERE user_id = ?", (user_id,)
        ).fetchone()
    return dict(profile) if profile else None


def save_athlete_sports(user_id, sports_data):
    with get_connection() as connection:
        connection.execute("DELETE FROM athlete_sports WHERE user_id = ?", (user_id,))
        for sport in sports_data:
            sport_name = sport.get("sport", "").strip()
            roles = sport.get("roles", [])
            if sport_name:
                connection.execute(
                    "INSERT INTO athlete_sports (user_id, sport, roles) VALUES (?, ?, ?)",
                    (user_id, sport_name, json.dumps(roles)),
                )
    return True


def get_athlete_sports(user_id):
    with get_connection() as connection:
        records = connection.execute(
            "SELECT sport, roles FROM athlete_sports WHERE user_id = ? ORDER BY sport",
            (user_id,),
        ).fetchall()
    result = []
    for record in records:
        try:
            roles = json.loads(record["roles"] or "[]")
        except (json.JSONDecodeError, TypeError):
            roles = []
        result.append({"sport": record["sport"], "roles": roles})
    return result


if __name__ == "__main__":
    initialize_database()
    print("FUEL FORGE DATABASE READY — existing records preserved.")


# ============================================================
# PERFORMANCE ANALYTICS — LOGGING AND READ HELPERS
# ============================================================

def add_hydration_log(user_id, amount_ml, beverage="Water", log_date=None, notes=None):
    amount_ml = int(amount_ml)
    if amount_ml <= 0:
        raise ValueError("amount_ml must be greater than zero")
    with get_connection() as connection:
        cur = connection.execute(
            """INSERT INTO hydration_logs (user_id, amount_ml, beverage, log_date, notes)
               VALUES (?, ?, ?, COALESCE(?, date('now')), ?)""",
            (user_id, amount_ml, beverage or "Water", log_date, notes))
        return cur.lastrowid


def get_hydration_logs(user_id, start_date=None, end_date=None):
    q = "SELECT * FROM hydration_logs WHERE user_id = ?"
    p = [user_id]
    if start_date: q += " AND log_date >= ?"; p.append(start_date)
    if end_date: q += " AND log_date <= ?"; p.append(end_date)
    q += " ORDER BY logged_at"
    with get_connection() as c: rows = c.execute(q, p).fetchall()
    return [dict(r) for r in rows]


def get_hydration_daily_totals(user_id, start_date=None, end_date=None):
    q = "SELECT log_date, SUM(amount_ml) AS total_ml FROM hydration_logs WHERE user_id = ?"
    p = [user_id]
    if start_date: q += " AND log_date >= ?"; p.append(start_date)
    if end_date: q += " AND log_date <= ?"; p.append(end_date)
    q += " GROUP BY log_date ORDER BY log_date"
    with get_connection() as c: rows = c.execute(q, p).fetchall()
    return [dict(r) for r in rows]


def add_nutrition_log(user_id, food_name, meal_type=None, calories_kcal=None,
                      protein_g=None, carbohydrates_g=None, fats_g=None,
                      log_date=None, notes=None):
    if not str(food_name or "").strip(): raise ValueError("food_name is required")
    with get_connection() as c:
        cur = c.execute(
            """INSERT INTO nutrition_logs
               (user_id, food_name, meal_type, calories_kcal, protein_g,
                carbohydrates_g, fats_g, log_date, notes)
               VALUES (?, ?, ?, ?, ?, ?, ?, COALESCE(?, date('now')), ?)""",
            (user_id, str(food_name).strip(), meal_type, calories_kcal, protein_g,
             carbohydrates_g, fats_g, log_date, notes))
        return cur.lastrowid


def get_nutrition_logs(user_id, start_date=None, end_date=None):
    q = "SELECT * FROM nutrition_logs WHERE user_id = ?"
    p = [user_id]
    if start_date: q += " AND log_date >= ?"; p.append(start_date)
    if end_date: q += " AND log_date <= ?"; p.append(end_date)
    q += " ORDER BY logged_at"
    with get_connection() as c: rows = c.execute(q, p).fetchall()
    return [dict(r) for r in rows]


def get_nutrition_daily_totals(user_id, start_date=None, end_date=None):
    q = """SELECT log_date, SUM(calories_kcal) AS calories_kcal,
             SUM(protein_g) AS protein_g, SUM(carbohydrates_g) AS carbohydrates_g,
             SUM(fats_g) AS fats_g FROM nutrition_logs WHERE user_id = ?"""
    p = [user_id]
    if start_date: q += " AND log_date >= ?"; p.append(start_date)
    if end_date: q += " AND log_date <= ?"; p.append(end_date)
    q += " GROUP BY log_date ORDER BY log_date"
    with get_connection() as c: rows = c.execute(q, p).fetchall()
    return [dict(r) for r in rows]


def add_recovery_log(user_id, sleep_minutes=None, sleep_quality=None,
                     energy_level=None, soreness_level=None, stress_level=None,
                     readiness_score=None, log_date=None, notes=None):
    with get_connection() as c:
        cur = c.execute(
            """INSERT INTO recovery_logs
               (user_id, sleep_minutes, sleep_quality, energy_level, soreness_level,
                stress_level, readiness_score, log_date, notes)
               VALUES (?, ?, ?, ?, ?, ?, ?, COALESCE(?, date('now')), ?)""",
            (user_id, sleep_minutes, sleep_quality, energy_level, soreness_level,
             stress_level, readiness_score, log_date, notes))
        return cur.lastrowid


def get_recovery_logs(user_id, start_date=None, end_date=None):
    q = "SELECT * FROM recovery_logs WHERE user_id = ?"
    p = [user_id]
    if start_date: q += " AND log_date >= ?"; p.append(start_date)
    if end_date: q += " AND log_date <= ?"; p.append(end_date)
    q += " ORDER BY logged_at"
    with get_connection() as c: rows = c.execute(q, p).fetchall()
    return [dict(r) for r in rows]


def get_training_history(user_id, start_date=None, end_date=None):
    q = "SELECT * FROM training_history WHERE user_id = ?"
    p = [user_id]
    if start_date: q += " AND session_date >= ?"; p.append(start_date)
    if end_date: q += " AND session_date <= ?"; p.append(end_date)
    q += " ORDER BY session_date"
    with get_connection() as c: rows = c.execute(q, p).fetchall()
    return [dict(r) for r in rows]


def get_performance_summary(user_id, start_date=None, end_date=None):
    return {
        "hydration": get_hydration_daily_totals(user_id, start_date, end_date),
        "nutrition": get_nutrition_daily_totals(user_id, start_date, end_date),
        "recovery": get_recovery_logs(user_id, start_date, end_date),
        "training": get_training_history(user_id, start_date, end_date),
    }


def add_training_log(user_id, sport, session_date, duration_minutes, session_type=None, notes=None):
    duration_minutes = int(duration_minutes)
    if duration_minutes <= 0:
        raise ValueError("duration_minutes must be greater than zero")
    with get_connection() as connection:
        cursor = connection.execute(
            """INSERT INTO training_history
               (user_id, sport, session_date, duration_minutes, session_type, notes)
               VALUES (?, ?, ?, ?, ?, ?)""",
            (user_id, sport, session_date, duration_minutes, session_type, notes),
        )
        return cursor.lastrowid


# ============================================================
# AI PLANNER, EVENT CALENDAR AND WEIGHT HISTORY
# ============================================================

def add_planner_event(user_id, event_type, title, event_date, start_time=None,
                      duration_minutes=None, description=None, source="user",
                      plan_group_id=None):
    allowed_types = {"workout", "meal", "hydration", "competition", "goal", "special", "recovery", "rest"}
    if event_type not in allowed_types:
        raise ValueError("Unsupported planner event type")
    title = str(title or "").strip()
    if not title:
        raise ValueError("Event title is required")
    if duration_minutes is not None:
        duration_minutes = int(duration_minutes)
        if duration_minutes < 1 or duration_minutes > 720:
            raise ValueError("Event duration must be between 1 and 720 minutes")
    with get_connection() as connection:
        cursor = connection.execute(
            """INSERT INTO planner_events
               (user_id, event_type, title, description, event_date, start_time,
                duration_minutes, source, plan_group_id)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)""",
            (user_id, event_type, title, description, str(event_date), start_time,
             duration_minutes, source, plan_group_id),
        )
        return cursor.lastrowid


def get_planner_events(user_id, start_date=None, end_date=None, statuses=None):
    query = "SELECT * FROM planner_events WHERE user_id = ?"
    params = [user_id]
    if start_date:
        query += " AND event_date >= ?"; params.append(str(start_date))
    if end_date:
        query += " AND event_date <= ?"; params.append(str(end_date))
    if statuses:
        values = list(statuses)
        placeholders = ",".join("?" for _ in values)
        query += f" AND status IN ({placeholders})"; params.extend(values)
    query += " ORDER BY event_date, COALESCE(start_time, '23:59'), event_id"
    with get_connection() as connection:
        rows = connection.execute(query, params).fetchall()
    return [dict(row) for row in rows]


def update_planner_event(user_id, event_id, **fields):
    allowed = {"event_type", "title", "description", "event_date", "start_time",
               "duration_minutes", "status", "actual_notes", "plan_group_id"}
    data = {key: value for key, value in fields.items() if key in allowed}
    if not data:
        return False
    if "status" in data and data["status"] not in {"planned", "completed", "skipped", "cancelled", "rescheduled"}:
        raise ValueError("Unsupported event status")
    if "title" in data and not str(data["title"] or "").strip():
        raise ValueError("Event title cannot be empty")
    if "duration_minutes" in data and data["duration_minutes"] is not None:
        data["duration_minutes"] = int(data["duration_minutes"])
        if not 1 <= data["duration_minutes"] <= 720:
            raise ValueError("Event duration must be between 1 and 720 minutes")
    assignments = ", ".join(f"{key} = ?" for key in data)
    values = list(data.values()) + [user_id, int(event_id)]
    with get_connection() as connection:
        cursor = connection.execute(
            f"UPDATE planner_events SET {assignments}, updated_at = CURRENT_TIMESTAMP WHERE user_id = ? AND event_id = ?",
            values,
        )
        return cursor.rowcount > 0


def get_athlete_goals(user_id, status=None):
    query = "SELECT * FROM athlete_goals WHERE user_id = ?"
    params = [user_id]
    if status:
        query += " AND status = ?"; params.append(status)
    query += " ORDER BY COALESCE(target_date, '9999-12-31'), goal_id DESC"
    with get_connection() as connection:
        rows = connection.execute(query, params).fetchall()
    return [dict(row) for row in rows]


def add_athlete_goal(user_id, goal_name, description=None, target_date=None):
    with get_connection() as connection:
        cursor = connection.execute(
            "INSERT INTO athlete_goals (user_id, goal_name, description, target_date) VALUES (?, ?, ?, ?)",
            (user_id, str(goal_name).strip(), description, target_date),
        )
        return cursor.lastrowid


def add_weight_log(user_id, weight_kg, log_date=None, notes=None):
    weight = float(weight_kg)
    if not 0 < weight < 500:
        raise ValueError("Please enter a valid weight measurement")
    day = str(log_date or __import__("datetime").date.today().isoformat())
    with get_connection() as connection:
        cursor = connection.execute(
            "INSERT INTO weight_logs (user_id, weight_kg, log_date, notes) VALUES (?, ?, ?, ?)",
            (user_id, weight, day, notes),
        )
        # Keep the profile's current measurement in sync while retaining the history.
        connection.execute(
            "UPDATE athlete_profiles SET weight_kg = ?, updated_at = CURRENT_TIMESTAMP WHERE user_id = ?",
            (weight, user_id),
        )
        return cursor.lastrowid


def get_weight_logs(user_id, start_date=None, end_date=None):
    query = "SELECT * FROM weight_logs WHERE user_id = ?"
    params = [user_id]
    if start_date:
        query += " AND log_date >= ?"; params.append(str(start_date))
    if end_date:
        query += " AND log_date <= ?"; params.append(str(end_date))
    query += " ORDER BY log_date, weight_id"
    with get_connection() as connection:
        rows = connection.execute(query, params).fetchall()
    return [dict(row) for row in rows]


# ============================================================
# HYDRATION GOAL SETTINGS
# ============================================================

def get_hydration_goal(user_id):
    """Return the athlete-selected daily hydration tracking goal, or None."""
    with get_connection() as connection:
        row = connection.execute(
            "SELECT target_ml FROM hydration_goal_settings WHERE user_id = ?",
            (user_id,),
        ).fetchone()
    return int(row["target_ml"]) if row else None


def set_hydration_goal(user_id, target_ml):
    """Save a flexible tracking goal selected with a parent/guardian or coach."""
    target = int(target_ml)
    if not 500 <= target <= 6000:
        raise ValueError("Hydration tracking goal must be between 500 and 6000 ml")
    with get_connection() as connection:
        connection.execute(
            """INSERT INTO hydration_goal_settings (user_id, target_ml, updated_at)
               VALUES (?, ?, CURRENT_TIMESTAMP)
               ON CONFLICT(user_id) DO UPDATE SET
                 target_ml = excluded.target_ml, updated_at = CURRENT_TIMESTAMP""",
            (user_id, target),
        )
    return target
