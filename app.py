import streamlit as st
import streamlit.components.v1 as components
import base64
import html
import re
import random
import time
import json
import uuid
import math
import calendar
import sqlite3
from pathlib import Path
from datetime import date, timedelta, datetime, timezone

from database.db import (
    initialize_database, DB_PATH,
    save_athlete_profile,
    get_athlete_profile,
    save_athlete_sports,
    get_athlete_sports,
    add_hydration_log, get_hydration_logs,
    add_nutrition_log, get_nutrition_logs,
    add_recovery_log, get_recovery_logs,
    add_training_log, get_training_history,
    add_weight_log, get_weight_logs,
    add_planner_event, get_planner_events, update_planner_event,
    get_athlete_goals, add_athlete_goal,
    get_hydration_goal, set_hydration_goal,
)
from modules.auth import (
    create_account,
    authenticate_user,
    send_verification_code,
    verify_email,
    request_password_reset,
    reset_password,
    send_username_recovery,
)



# Curated movement reference for AI session planning. These are options, not a fixed workout.
# AI selects only a small, relevant subset for each athlete and session.
FF_EXERCISE_LIBRARY = {
    "Badminton footwork & court movement": [
        "split-step practice", "front-court lunge and recover", "side-to-side chasse steps",
        "forward-backward shadow footwork", "six-corner shadow footwork at comfortable pace",
        "rear-court scissor-step shadow", "cross-step recovery practice",
        "lateral shuffle and controlled stop", "base-position recovery steps",
        "short-court movement pattern", "racket-ready stance practice",
        "shadow forehand swing", "shadow backhand swing", "overhead clear shadow swing",
        "drop-shot shadow movement", "net-shot approach and recover",
        "serve stance and gentle serve practice", "reaction-step callout with coach",
        "balance hold after a lunge", "gentle court-line step patterns"
    ],
    "Bodyweight strength": [
        "wall push-up", "incline push-up", "knee push-up", "standard push-up if already comfortable",
        "chair squat", "bodyweight squat", "sit-to-stand", "supported split squat",
        "reverse lunge with support", "glute bridge", "single-leg glute bridge only if controlled",
        "calf raise", "supported single-leg calf raise", "standing hip abduction",
        "standing hip extension", "bird dog", "dead bug", "wall sit for a comfortable short hold",
        "low step-up with a stable step", "scapular wall slide", "prone Y-T raises",
        "incline shoulder tap", "standing calf-to-toe raises"
    ],
    "Core & trunk control": [
        "forearm plank", "knee plank", "side plank from knees", "dead bug",
        "bird dog", "glute bridge hold", "heel taps", "bent-knee reverse crunch",
        "controlled curl-up", "short-range bicycle crunch", "seated knee lift",
        "standing cross-body march", "bear hover hold", "quadruped shoulder tap"
    ],
    "Cardio & coordination": [
        "marching in place", "low-impact step jacks", "jumping jacks if comfortable",
        "low-impact high-knee march", "quick-feet line taps", "side steps",
        "forward-backward line steps", "shadow skipping without a rope",
        "easy rope skipping if already skilled and space is safe",
        "step-back burpee without push-up or jump", "slow mountain climber from an incline",
        "bear crawl for a short controlled distance", "easy jog or brisk walk",
        "dance-based coordination steps", "alternating toe taps to a low stable target"
    ],
    "Balance & mobility": [
        "single-leg balance near support", "heel-to-toe walk", "supported tandem stance",
        "ankle rocks", "ankle circles", "standing hip circles", "gentle leg swings holding support",
        "thoracic open-book rotation", "cat-cow", "thread-the-needle mobility",
        "shoulder circles", "arm circles", "wall angels", "wrist circles",
        "gentle standing quad stretch", "calf wall stretch", "hip-flexor mobility in a short stance",
        "hamstring hinge mobility with a straight back", "child's-pose breathing if comfortable"
    ],
    "Warm-up & cool-down options": [
        "easy walk", "gentle march", "arm swings", "shoulder rolls", "ankle mobility",
        "gradual side steps", "easy shadow footwork", "slow breathing while walking",
        "gentle full-body mobility flow"
    ]
}

FF_EXERCISE_LIBRARY_TEXT = "\\n".join(
    f"{category}: " + ", ".join(items)
    for category, items in FF_EXERCISE_LIBRARY.items()
)


def _render_ff_hydration_line_chart(points, *, title="INTAKE THROUGH THE DAY", subtitle="Cumulative recorded intake", goal=None, height=340, key="hydration", zero_label="00:00"):
    """Render a time-based cumulative hydration chart in an isolated HTML component."""
    clean = []
    for point in points:
        try:
            label, value = point[0], point[1]
            added = point[2] if len(point) > 2 else None
            clean.append((str(label), max(0.0, float(value)),
                          None if added is None else max(0.0, float(added))))
        except (TypeError, ValueError, IndexError):
            continue

    if not clean:
        st.info("Your hydration line chart will appear after you record your first drink.")
        return

    labels = [zero_label] + [item[0] for item in clean]
    values = [0.0] + [item[1] for item in clean]
    W, H = 1000, height
    left, right, top, bottom = 76, 28, 38, 64
    plot_w, plot_h = W - left - right, H - top - bottom
    max_value = max(values + ([float(goal)] if goal else [0.0]))
    axis_max = max(100.0, math.ceil(max_value * 1.15 / 100.0) * 100.0)
    coords = []
    for i, value in enumerate(values):
        x = left + plot_w * i / max(1, len(values) - 1)
        y = top + plot_h - (value / axis_max) * plot_h
        coords.append((x, y))

    path = "M " + " L ".join(f"{x:.1f},{y:.1f}" for x, y in coords)
    area = path + f" L {coords[-1][0]:.1f},{top+plot_h:.1f} L {coords[0][0]:.1f},{top+plot_h:.1f} Z"
    grid = []
    for j in range(5):
        val = axis_max * (4-j) / 4
        y = top + plot_h * j / 4
        grid.append(
            f'<line x1="{left}" y1="{y:.1f}" x2="{W-right}" y2="{y:.1f}" class="grid-line"/>'
            f'<text x="{left-12}" y="{y+4:.1f}" text-anchor="end" class="axis-label">{val:.0f}</text>'
        )

    goal_markup = ""
    if goal and float(goal) > 0:
        gy = top + plot_h - (float(goal) / axis_max) * plot_h
        goal_markup = (
            f'<line x1="{left}" y1="{gy:.1f}" x2="{W-right}" y2="{gy:.1f}" class="goal-line"/>'
            f'<text x="{W-right-2}" y="{gy-8:.1f}" text-anchor="end" class="goal-label">GOAL {float(goal):,.0f} ml</text>'
        )

    marks = []
    for i, (label, total, added) in enumerate(clean, start=1):
        x, y = coords[i]
        detail = f"+{added:,.0f} ml added · " if added is not None else ""
        tip = html.escape(f"{label} · {detail}{total:,.0f} ml total")
        marks.append(
            f'<g><title>{tip}</title><circle cx="{x:.1f}" cy="{y:.1f}" r="6" class="point-dot"/>'
            f'<text x="{x:.1f}" y="{y-14:.1f}" text-anchor="middle" class="point-value">{total:,.0f}</text>'
            f'<text x="{x:.1f}" y="{H-20}" text-anchor="middle" class="axis-label">{html.escape(label)}</text></g>'
        )

    svg = f'''<!doctype html>
<html><head><meta charset="utf-8"><style>
html,body{{margin:0;padding:0;background:transparent;font-family:Arial,sans-serif;color:#eaf5ff}}
.chart-wrap{{padding:8px 2px 0}}
.chart-head{{display:flex;align-items:center;justify-content:space-between;gap:16px;margin:0 0 8px}}
.chart-title{{font-size:13px;font-weight:850;letter-spacing:1.7px;color:#d8e9f7}}
.chart-subtitle{{font-size:11px;color:rgba(193,210,226,.62);margin-top:5px}}
.chart-live{{font-size:18px;font-weight:800;color:#a9dcff}}
.grid-line{{stroke:rgba(173,190,207,.15);stroke-width:1}}
.axis-label{{fill:rgba(190,205,220,.72);font:12px Arial,sans-serif}}
.goal-line{{stroke:rgba(92,177,255,.55);stroke-width:1.5;stroke-dasharray:6 6}}
.goal-label{{fill:#83caff;font:11px Arial,sans-serif;letter-spacing:1px}}
.hyd-line{{fill:none;stroke:#83caff;stroke-width:3;stroke-linecap:round;stroke-linejoin:round}}
.point-dot{{fill:#d9f2ff;stroke:#168fe0;stroke-width:3}}
.point-value{{fill:#d8efff;font:11px Arial,sans-serif;font-weight:bold}}
</style></head><body>
<div class="chart-wrap">
 <div class="chart-head"><div><div class="chart-title">{html.escape(title)}</div>
 <div class="chart-subtitle">{html.escape(subtitle)} · Hover a dot for drink details</div></div>
 <div class="chart-live">{values[-1]:,.0f} ml</div></div>
 <svg viewBox="0 0 {W} {H}" role="img" aria-label="{html.escape(title)}; cumulative intake by time" style="width:100%;height:auto;display:block">
 <defs><linearGradient id="hydArea_{key}" x1="0" y1="0" x2="0" y2="1"><stop offset="0%" stop-color="#83caff" stop-opacity=".24"/><stop offset="100%" stop-color="#83caff" stop-opacity="0"/></linearGradient></defs>
 {''.join(grid)}{goal_markup}<path d="{area}" fill="url(#hydArea_{key})"/>
 <path d="{path}" class="hyd-line"/>{''.join(marks)}
 <text x="{left}" y="{H-3}" class="axis-label">TIME (IST)</text>
 </svg></div></body></html>'''
    components.html(svg, height=height + 25, scrolling=False)


def _hydration_progress_pie_svg(total_ml, goal_ml, *, key="perfHyd"):
    pct=max(0.0,min(100.0,(float(total_ml)/float(goal_ml)*100.0))) if goal_ml else 0.0
    angle=pct*3.6
    # A clean 3D-inspired donut with blue progress and metallic grey remainder.
    return f'''<div class="ff-hyd-mini-pie"><svg viewBox="0 0 300 190" role="img" aria-label="{pct:.0f} percent of daily hydration goal" style="width:100%;max-width:360px;height:auto">
      <defs><linearGradient id="{key}blue" x1="0" y1="0" x2="1" y2="1"><stop offset="0" stop-color="#b7ecff"/><stop offset=".45" stop-color="#38b9ff"/><stop offset="1" stop-color="#0873bd"/></linearGradient><linearGradient id="{key}grey" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#d0d8df"/><stop offset="1" stop-color="#56616d"/></linearGradient></defs>
      <circle cx="150" cy="88" r="65" fill="none" stroke="url(#{key}grey)" stroke-width="24" opacity=".9"/>
      <circle cx="150" cy="88" r="65" fill="none" stroke="url(#{key}blue)" stroke-width="24" stroke-linecap="round" stroke-dasharray="{2*math.pi*65*pct/100:.2f} {2*math.pi*65:.2f}" transform="rotate(-90 150 88)"/>
      <text x="150" y="91" text-anchor="middle" fill="#eaf7ff" font-size="34" font-weight="800">{pct:.0f}%</text><text x="150" y="113" text-anchor="middle" fill="#8da8bd" font-size="9" letter-spacing="2">RECORDED</text>
      <text x="150" y="181" text-anchor="middle" fill="#9fb2c3" font-size="11">{int(total_ml):,} / {int(goal_ml):,} ml</text></svg></div>'''


# =========================================================


LIQUID_PALETTE = {
    "Water": "#39baff",
    "Milk": "#f2f4f7",
    "Tea": "#d9a45b",
    "Coffee": "#a87955",
    "Packaged juice": "#ff9b45",
    "Fresh juice": "#f5c84b",
    "Cold drink / Soda": "#b58cff",
    "Milkshake": "#ff78b8",
    "Electrolyte drink": "#53dfc1",
    "Sports drink": "#78d7ff",
    "Energy drink": "#ff657a",
    "Coconut water": "#9bd66f",
    "Other": "#aeb8c4",
}

_LIQUID_ALIASES = {
    "water": "Water",
    "milk": "Milk",
    "tea": "Tea",
    "chai": "Tea",
    "coffee": "Coffee",
    "juice": "Packaged juice",
    "packaged juice": "Packaged juice",
    "packet juice": "Packaged juice",
    "tetra pack juice": "Packaged juice",
    "fresh juice": "Fresh juice",
    "cold drink": "Cold drink / Soda",
    "cold drinks": "Cold drink / Soda",
    "soda": "Cold drink / Soda",
    "soft drink": "Cold drink / Soda",
    "soft drinks": "Cold drink / Soda",
    "cola": "Cold drink / Soda",
    "cold drink / soda": "Cold drink / Soda",
    "coca cola": "Cold drink / Soda",
    "coca-cola": "Cold drink / Soda",
    "coke": "Cold drink / Soda",
    "pepsi": "Cold drink / Soda",
    "sprite": "Cold drink / Soda",
    "thums up": "Cold drink / Soda",
    "milkshake": "Milkshake",
    "milk shake": "Milkshake",
    "shake": "Milkshake",
    "electrolytes": "Electrolyte drink",
    "electrolyte": "Electrolyte drink",
    "electrolyte drink": "Electrolyte drink",
    "sports beverage": "Sports drink",
    "sports drink": "Sports drink",
    "energy drink": "Energy drink",
    "coconut water": "Coconut water",
}

def _canonical_liquid_name(value):
    """Return a stable drink category for old and new hydration records."""
    raw = re.sub(r"\s+", " ", str(value or "Water").strip())
    if not raw:
        raw = "Water"
    canonical = _LIQUID_ALIASES.get(raw.casefold())
    if canonical:
        return canonical
    for known in LIQUID_PALETTE:
        if raw.casefold() == known.casefold():
            return known
    return "Other"


def _render_ff_liquid_mix_chart(events, *, title="LIQUID INTAKE THROUGH THE DAY", height=390):
    """Plot each drink category as its own cumulative series with matching markers and area fills."""
    palette = LIQUID_PALETTE
    if not events:
        st.info("Your liquid-intake chart will appear after you record a drink.")
        return

    canonical_events = []
    for stamp, beverage, amount in events:
        canonical = _canonical_liquid_name(beverage)
        canonical_events.append((stamp, canonical, max(0, int(amount or 0))))
    events = sorted(canonical_events, key=lambda e: e[0])

    names = list(dict.fromkeys(e[1] for e in events))
    running = {name: 0 for name in names}
    series = {name: [0] for name in names}
    labels = ["Start"]
    details = []
    for stamp, beverage, amount in events:
        running[beverage] += amount
        labels.append(stamp.strftime("%I:%M %p"))
        for name in names:
            series[name].append(running[name])
        details.append((beverage, amount))

    peak = max([max(v) for v in series.values()] + [0])
    tick = 50 if peak <= 1000 else 100
    axis_max = max(tick * 4, math.ceil(max(peak * 1.12, tick * 4) / tick) * tick)
    W, H = 1080, height
    left, right, top, bottom = 76, 28, 38, 74
    pw, ph = W-left-right, H-top-bottom
    n = len(labels)

    def xy(i, value):
        return left + pw*i/max(1, n-1), top + ph - (value/axis_max)*ph

    grid = []
    for val in range(0, axis_max + 1, tick):
        y = top + ph - (val/axis_max)*ph
        grid.append(
            f'<line x1="{left}" y1="{y:.1f}" x2="{W-right}" y2="{y:.1f}" class="grid"/>'
            f'<text x="{left-12}" y="{y+4:.1f}" text-anchor="end" class="axis">{val}</text>'
        )

    paths, fills, legend, marks = [], [], [], []
    for name in names:
        color = palette[name]
        coords = [xy(i, value) for i, value in enumerate(series[name])]
        path = "M " + " L ".join(f"{x:.1f},{y:.1f}" for x, y in coords)
        baseline = top + ph
        area_path = path + f" L {coords[-1][0]:.1f},{baseline:.1f} L {coords[0][0]:.1f},{baseline:.1f} Z"
        grad_id = "liquidGrad" + str(len(fills))
        fills.append(
            f'<defs><linearGradient id="{grad_id}" x1="0" y1="0" x2="0" y2="1">'
            f'<stop offset="0%" stop-color="{color}" stop-opacity=".28"/>'
            f'<stop offset="100%" stop-color="{color}" stop-opacity=".015"/>'
            f'</linearGradient></defs>'
            f'<path d="{area_path}" fill="url(#{grad_id})" stroke="none"/>'
        )
        paths.append(
            f'<path d="{path}" fill="none" stroke="{color}" stroke-width="3.2" '
            f'stroke-linecap="round" stroke-linejoin="round"/>'
        )
        legend.append(f'<span><i style="background:{color}"></i>{html.escape(name)} · {running[name]:,} ml</span>')

    # Markers belong to the matching beverage series, never the overall-total series.
    running_at_event = {name: 0 for name in names}
    for i, (beverage, amount) in enumerate(details, start=1):
        running_at_event[beverage] += amount
        # Use the exact coordinate already used by this drink's plotted series,
        # so a marker can never visually drift away from its line.
        x, y = xy(i, series[beverage][i])
        color = palette[beverage]
        tip = html.escape(
            f"{labels[i]} · {beverage}: +{amount:,} ml · "
            f"{running_at_event[beverage]:,} ml of this drink type"
        )
        marks.append(
            f'<g><title>{tip}</title><circle cx="{x:.1f}" cy="{y:.1f}" r="5.5" '
            f'fill="{color}" stroke="#edf7ff" stroke-width="1.7"/></g>'
        )

    tick_idx = sorted(set([0, n//2, n-1]))
    xlabels = []
    for i in tick_idx:
        x, _ = xy(i, 0)
        xlabels.append(
            f'<text x="{x:.1f}" y="{H-25}" text-anchor="middle" class="axis">'
            f'{html.escape(labels[i])}</text>'
        )

    svg = f'''<!doctype html><html><head><meta charset="utf-8"><style>
    html,body{{margin:0;background:transparent;color:#eaf5ff;font-family:Arial,sans-serif}}
    .head{{display:flex;justify-content:space-between;align-items:center;gap:12px;margin:5px 0 10px}}
    .title{{font-size:13px;font-weight:850;letter-spacing:1.5px;color:#d8e9f7}}
    .sub{{font-size:11px;color:#9eb1c3;margin-top:5px}}
    .total{{font-size:20px;font-weight:850;color:#a9dcff;white-space:nowrap}}
    .grid{{stroke:rgba(173,190,207,.15);stroke-width:1}}
    .axis{{fill:rgba(190,205,220,.72);font:12px Arial,sans-serif}}
    .legend{{display:flex;flex-wrap:wrap;gap:10px 18px;margin:10px 2px 0;font-size:11px;color:#c9d8e5}}
    .legend span{{display:flex;align-items:center;gap:6px}}
    .legend i{{display:inline-block;width:9px;height:9px;border-radius:50%}}
    </style></head><body>
    <div class="head"><div><div class="title">{html.escape(title)}</div>
    <div class="sub">Separate colour for every liquid · Hover a dot for drink details · IST</div></div>
    <div class="total">{sum(running.values()):,} ml total</div></div>
    <svg viewBox="0 0 {W} {H}" role="img" aria-label="Liquid intake by beverage type and time"
         style="width:100%;height:auto;display:block">
    {''.join(grid)}{''.join(fills)}{''.join(paths)}{''.join(marks)}{''.join(xlabels)}
    <text x="{left}" y="{H-4}" class="axis">TIME (IST) · SCALE IN {tick} ML STEPS</text>
    </svg><div class="legend">{''.join(legend)}</div></body></html>'''
    components.html(svg, height=height+115, scrolling=False)

# CONFIGURATION
# =========================================================
st.set_page_config(
    page_title="FUEL FORGE | Sports AI",
    page_icon="🔥",
    layout="wide",
    initial_sidebar_state="collapsed",
)
with st.spinner("🔥 Preparing FUEL FORGE..."):
    initialize_database()

ASSETS = Path(__file__).resolve().parent / "assets"

SCROLL_DIAL = components.declare_component(
    "fuel_forge_scroll_dial",
    path=str(Path(__file__).resolve().parent / "components" / "scroll_dial"),
)
LOGO_PATH = ASSETS / "fuel_forge_logo.png"
BACKGROUND_PATH = ASSETS / "fuel_forge_background.png"
ARENA_BACKGROUND_PATH = ASSETS / "fuel_forge_arena_bg.png"
CALENDAR_EVENTS_IMAGE_PATH = ASSETS / "calendarsandevents.png"
AI_BACKGROUND_PATH = ASSETS / "AI background.png"

SPORT_IMAGE_FILES = {
    "Cricket": "cricket.png", "Football": "football.png",
    "Badminton": "badminton.png", "Tennis": "tennis.png",
    "Hockey": "hockey.png", "Running": "running.png",
    "Volleyball": "volleyball.png", "Basketball": "basketball.png",
    "Baseball": "baseball.png", "Pickleball": "pickleball.png",
    "Table Tennis": "tabletennis.png", "Swimming": "swimming.png",
    "Cycling": "cycling.png", "Skating": "skating.png",
    "Squash": "squash.png", "Gym Training": "gymtraining.png",
    "Golf": "golf.png", "Gymnastics": "gymnastics.png",
    "Motorsports": "motorsports.png",
}

if not LOGO_PATH.exists():
    st.error("Phoenix logo not found. Keep fuel_forge_logo.png inside the assets folder.")
    st.stop()

logo_base64 = base64.b64encode(LOGO_PATH.read_bytes()).decode("utf-8")

# Background selection is session-persistent: the original welcome/login art stays
# before authentication; the Arena art is the default on every authenticated page.
is_logged_in = bool(st.session_state.get("user")) and not bool(st.session_state.get("guest_mode", False))
active_background_path = (
    ARENA_BACKGROUND_PATH
    if is_logged_in and ARENA_BACKGROUND_PATH.is_file()
    else BACKGROUND_PATH
)
background_base64 = ""
if active_background_path.is_file():
    background_base64 = base64.b64encode(active_background_path.read_bytes()).decode("utf-8")
calendar_events_image_base64 = ""
if CALENDAR_EVENTS_IMAGE_PATH.is_file():
    calendar_events_image_base64 = base64.b64encode(CALENDAR_EVENTS_IMAGE_PATH.read_bytes()).decode("utf-8")


# =========================================================
# SPORTS CATALOGUE — 19 EQUAL-PRIORITY CATEGORIES
# =========================================================
SPORTS = {
    "Cricket": ["Batter", "Bowler", "All-rounder", "Wicketkeeper", "Other"],
    "Football": [
        "ST (Striker)", "CF (Centre Forward)", "RW (Right Winger)",
        "LW (Left Winger)", "RM (Right Midfielder)", "LM (Left Midfielder)",
        "CM (Centre Midfielder)", "CAM (Central Attacking Midfielder)",
        "CDM (Central Defensive Midfielder)", "RB (Right Back)",
        "LB (Left Back)", "CB (Centre Back)", "RWB (Right Wing-Back)",
        "LWB (Left Wing-Back)", "GK (Goalkeeper)", "Sweeper", "Other",
    ],
    "Badminton": ["Singles", "Doubles", "Mixed Doubles"],
    "Tennis": ["Singles", "Doubles", "Mixed Doubles"],
    "Hockey": [
        "Goalkeeper", "Left Fullback", "Right Fullback", "Centre Back",
        "Sweeper / Libero", "Left Halfback", "Right Halfback",
        "Centre Midfielder", "Defensive Midfielder", "Attacking Midfielder",
        "Left Wing", "Right Wing", "Inside Forward", "Centre Forward",
        "Penalty-Corner Specialist", "Other",
    ],
    "Running": ["Sprinting", "Middle-distance Running", "Long-distance Running", "Marathon Running", "Trail Running", "General Running", "Jogging"],
    "Volleyball": [
        "Setter", "Outside Hitter", "Opposite Hitter", "Middle Blocker",
        "Libero", "Serving Specialist", "Defensive Specialist",
        "All-rounder", "Indoor Volleyball", "Beach Volleyball",
    ],
    "Basketball": ["Point Guard", "Shooting Guard", "Small Forward", "Power Forward", "Centre", "Other"],
    "Baseball": [
        "Pitcher", "Catcher", "First Baseman (1B)", "Second Baseman (2B)",
        "Third Baseman (3B)", "Shortstop (SS)", "Left Fielder (LF)",
        "Centre Fielder (CF)", "Right Fielder (RF)",
        "Designated Hitter (DH)", "Utility Player", "Other",
    ],
    "Pickleball": ["Singles", "Doubles", "Mixed Doubles"],
    "Table Tennis": ["Singles", "Doubles", "Mixed Doubles"],
    "Swimming": [
        "Freestyle 50 m", "Freestyle 100 m", "Freestyle 200 m",
        "Freestyle 400 m", "Freestyle 800 m", "Freestyle 1500 m",
        "Backstroke 50 m", "Backstroke 100 m", "Backstroke 200 m",
        "Breaststroke 50 m", "Breaststroke 100 m", "Breaststroke 200 m",
        "Butterfly 50 m", "Butterfly 100 m", "Butterfly 200 m",
        "Individual Medley 200 m", "Individual Medley 400 m",
        "Freestyle Relay", "Medley Relay", "Open Water Swimming",
        "Marathon Swimming", "Artistic Swimming", "Springboard Diving",
        "Platform Diving", "Finswimming", "Other",
    ],
    "Cycling": [
        "Road Racing", "Individual Time Trial", "Team Time Trial",
        "Track Sprint", "Keirin", "Team Sprint", "Individual Pursuit",
        "Team Pursuit", "Points Race", "Madison", "Omnium",
        "Mountain Biking - Cross-Country", "Mountain Biking - Downhill",
        "Mountain Biking - Enduro", "BMX Racing", "BMX Freestyle",
        "Cyclocross", "Gravel Cycling", "Cycle Speedway",
        "Indoor Cycling", "Ultra-Distance Cycling", "Other",
    ],
    "Skating": [
        "Inline Speed Skating", "Track Speed Skating", "Road Speed Skating",
        "Artistic Roller Skating", "Roller Freestyle", "Inline Freestyle",
        "Aggressive Inline Skating", "Roller Hockey", "Inline Hockey",
        "Skateboarding - Street", "Skateboarding - Park",
        "Skateboarding - Vert", "Downhill Skateboarding",
        "Ice Figure Skating", "Ice Dance", "Pair Skating",
        "Short Track Speed Skating", "Long Track Speed Skating",
        "Ice Hockey Skating", "Other",
    ],
    "Squash": [
        "Singles", "Doubles", "Team Squash", "Junior Squash",
    ],
    "Gym Training": [
        "General Fitness", "Strength & Conditioning", "Resistance Training",
        "Functional Training", "Bodyweight / Calisthenics",
        "Mobility & Flexibility", "Core Stability", "Cardio Conditioning",
        "Circuit Training", "Athletic Performance Training", "Other",
    ],
    "Golf": [
        "Stroke Play", "Match Play", "Team / Fourball",
        "Foursomes", "Stableford", "Driving", "Iron Play",
        "Chipping", "Pitching", "Putting", "Bunker Play",
        "Short Game", "Long Game", "Golf Simulator",
        "Mini Golf", "Other",
    ],
    "Gymnastics": ["Artistic", "Rhythmic", "Trampoline", "Acrobatic", "Other"],
    "Motorsports": [
        "Formula 1 (F1)", "Formula 2 / Formula 3", "Supercar / GT Racing",
        "Hypercar Racing", "Endurance Racing", "Motorbike Road Racing",
        "Motocross", "Supercross", "Karting", "Rally Racing",
        "Rally Raid", "Off-road Racing", "Drag Racing", "Drifting",
        "Track Racing", "Other",
    ],
}

SPORT_META = {
    "Cricket": ("🏏", "Bat, bowl and field"),
    "Football": ("⚽", "The beautiful game"),
    "Badminton": ("🏸", "Speed, control and placement"),
    "Tennis": ("🎾", "Precision on court"),
    "Hockey": ("🏑", "Pace and teamwork"),
    "Running": ("🏃", "Sprints, distance and jogging"),
    "Volleyball": ("🏐", "Power at the net"),
    "Basketball": ("🏀", "Court vision and movement"),
    "Baseball": ("⚾", "Batting and fielding"),
    "Pickleball": ("🥒", "Fast-paced paddle sport"),
    "Table Tennis": ("🏓", "Quick reactions"),
    "Swimming": ("🏊", "Strength in the water"),
    "Cycling": ("🚴", "Road, track and trails"),
    "Skating": ("🛼", "Balance and control"),
    "Squash": ("🎾", "Fast indoor racket sport"),
    "Gym Training": ("🏋️", "Build all-round fitness"),
    "Golf": ("⛳", "Accuracy and consistency"),
    "Gymnastics": ("🤸", "Strength and movement"),
    "Motorsports": ("🏎️", "Racing across disciplines"),
}

SPORT_CATEGORIES = {
    "All sports": list(SPORTS.keys()),
    "Team sports": ["Cricket", "Football", "Hockey", "Volleyball", "Basketball", "Baseball"],
    "Racket sports": ["Badminton", "Tennis", "Pickleball", "Table Tennis", "Squash"],
    "Individual sports": ["Running", "Swimming", "Cycling", "Skating", "Golf", "Gymnastics"],
    "Training & racing": ["Gym Training", "Motorsports"],
}

# CSS class colours are decorative only; every sport card has equal layout priority.
CARD_GRADIENTS = [
    "linear-gradient(135deg,#302018,#151515)",
    "linear-gradient(135deg,#25201b,#111111)",
    "linear-gradient(135deg,#2c1a14,#151515)",
    "linear-gradient(135deg,#24201d,#111111)",
]


# =========================================================
# SESSION STATE
# =========================================================
DEFAULTS = {
    "page": "welcome",
    "user": None,
    "guest_mode": False,
    "guest_sports": [],
    "guest_profile": {},
    "onboarding_step": 0,
    "onboarding_data": {},
    "selected_sports": [],
    "sport_filter": "All sports",
    "sport_search": "",
    "pending_email": "",
    "account_notice": "",
}
for key, value in DEFAULTS.items():
    if key not in st.session_state:
        st.session_state[key] = value


# Password-reset links arrive with ?reset_token=... in the app URL.
try:
    incoming_reset_token = st.query_params.get("reset_token", "")
except Exception:
    incoming_reset_token = ""

if incoming_reset_token:
    st.session_state.page = "reset_password"
    st.session_state.reset_token = incoming_reset_token


# =========================================================
# DESIGN
# =========================================================
background_css = ""
if background_base64:
    background_css = f"""
    .stApp::before {{
        content: "";
        position: fixed;
        inset: 0;
        z-index: 0;
        pointer-events: none;
        background-image: url("data:image/png;base64,{background_base64}");
        background-size: cover;
        background-position: center;
        background-repeat: no-repeat;
        opacity: {0.15 if is_logged_in else 0.27};
    }}
    """

st.markdown(f"""
<style>
.stApp {{
    background: linear-gradient(rgba(5,5,5,.88),rgba(5,5,5,.88)),
                linear-gradient(135deg,#090909,#17110F) !important;
    color:#fff;
    isolation:isolate;
}}
{background_css}
[data-testid="stAppViewContainer"] {{ position:relative; background:transparent !important; }}
[data-testid="stHeader"] {{ background:transparent; }}
[data-testid="stMain"] {{ position:relative; z-index:1; background:transparent !important; }}
.block-container {{ max-width:1250px; padding-top:1.6rem; padding-bottom:4rem; }}
#MainMenu, footer {{ visibility:hidden; }}

.logo-container {{ display:flex; justify-content:center; align-items:center; padding:4px 0 12px; }}

.picker-brand {{ display:flex; justify-content:flex-start; align-items:center; margin:0 0 6px 0; }}
.picker-brand img {{ width:118px; height:auto; filter:drop-shadow(0 0 10px rgba(255,105,35,.28)); }}

.logo-container img {{ width:min(72vw,300px); height:auto; filter:drop-shadow(0 0 20px rgba(255,91,20,.2)); }}
.page-heading {{ text-align:center; color:#FF681F; font-size:clamp(25px,3vw,36px); font-weight:900; letter-spacing:2px; margin:8px 0; }}
.page-subtitle {{ text-align:center; color:#C4C4C4; margin-bottom:25px; }}
.section-heading {{ color:#FF8A35; font-size:23px; font-weight:850; margin:10px 0; }}
.info-card {{ background:rgba(25,23,22,.90); border:1px solid rgba(255,112,35,.28); border-radius:15px; padding:18px; margin:10px 0; }}
.sport-intro {{ text-align:center; color:#c8c3bf; margin:4px 0 20px; }}
.sport-card {{
    min-height:178px; height:100%; padding:15px 13px;
    border-radius:16px; border:1px solid rgba(255,130,65,.25);
    background:linear-gradient(145deg,rgba(38,34,32,.96),rgba(15,15,15,.98));
    box-shadow:0 7px 22px rgba(0,0,0,.24);
    text-align:center; display:flex; flex-direction:column;
    justify-content:center; align-items:center; gap:7px;
    transition:transform .24s ease,border-color .24s ease,box-shadow .24s ease,background .24s ease;
}}
.sport-card:hover {{
    transform:translateY(-4px); border-color:rgba(255,133,67,.85);
    background:linear-gradient(145deg,rgba(48,34,27,.98),rgba(18,16,15,.99));
    box-shadow:0 0 0 1px rgba(255,123,48,.15),0 0 24px rgba(255,104,31,.20),0 12px 28px rgba(0,0,0,.34);
}}
.sport-card.selected {{
    border:2px solid #FF762E;
    background:linear-gradient(145deg,rgba(75,39,23,.98),rgba(23,18,16,.99));
    box-shadow:0 0 0 2px rgba(255,105,30,.12),0 0 24px rgba(255,80,10,.18);
}}
.sport-image {{
    width:100%; max-width:142px; height:108px; object-fit:contain;
    filter:grayscale(.88) saturate(.28) brightness(.82); opacity:.78;
    transition:filter .28s ease,opacity .28s ease,transform .28s ease;
}}
.sport-card:hover .sport-image,.sport-card.selected .sport-image {{
    filter:grayscale(0) saturate(1.08) brightness(1.06) drop-shadow(0 0 12px rgba(210,220,230,.30));
    opacity:1; transform:scale(1.06);
}}
.sport-icon {{ font-size:38px; line-height:1.25; }}
.sport-name {{ color:#bcbcbc; font-size:16px; font-weight:850; transition:color .24s ease,text-shadow .24s ease; }}
.sport-desc {{ color:#888; font-size:11px; transition:color .24s ease; }}
.sport-card:hover .sport-name,.sport-card.selected .sport-name {{
    color:#f1f1f1; text-shadow:0 0 12px rgba(220,230,240,.25);
}}
.sport-card:hover .sport-desc,.sport-card.selected .sport-desc {{ color:#d5c7bd; }}
.selected-pill {{ color:#ff9b5b; font-size:10px; font-weight:900; letter-spacing:1.2px; }}
/* Premium clickable multi-select cards for sport subcategories */
[class*="st-key-position_option_"] {{ min-width:0; }}
[class*="st-key-position_option_"] div[data-testid="stButton"] {{ width:100%; }}
[class*="st-key-position_option_"] div[data-testid="stButton"] > button {{
    min-height:76px !important; height:auto !important; width:100% !important;
    padding:14px 12px !important; white-space:normal !important; line-height:1.35 !important;
    color:#d7d3d0 !important;
    background:radial-gradient(ellipse at 50% 0%,rgba(255,255,255,.055),transparent 68%),
               linear-gradient(145deg,rgba(38,37,36,.94),rgba(13,14,15,.98)) !important;
    border:1px solid rgba(190,198,205,.24) !important; border-radius:15px !important;
    font-size:14px !important; font-weight:800 !important; letter-spacing:.15px !important;
    box-shadow:inset 0 1px 0 rgba(255,255,255,.045),0 7px 18px rgba(0,0,0,.24) !important;
    transition:transform .22s ease,border-color .22s ease,box-shadow .22s ease,
               background .22s ease,color .22s ease !important;
}}
[class*="st-key-position_option_"] div[data-testid="stButton"] > button:hover {{
    color:#fff !important; border-color:rgba(255,139,73,.95) !important;
    background:radial-gradient(ellipse at 50% 0%,rgba(255,135,65,.22),transparent 72%),
               linear-gradient(145deg,rgba(67,42,30,.98),rgba(20,17,16,.99)) !important;
    box-shadow:0 0 0 1px rgba(255,126,55,.18),0 0 22px rgba(255,105,35,.30),
               0 12px 25px rgba(0,0,0,.32) !important;
    transform:translateY(-4px) scale(1.015) !important;
}}
[class*="st-key-position_option_"] div[data-testid="stButton"] > button[kind="primary"] {{
    color:#fff !important; border:1px solid #ff914e !important;
    background:radial-gradient(ellipse at 50% 0%,rgba(255,177,105,.25),transparent 72%),
               linear-gradient(115deg,rgba(116,48,22,.98),rgba(48,27,19,.99)) !important;
    box-shadow:0 0 0 1px rgba(255,125,55,.18),0 0 20px rgba(255,105,35,.30),
               inset 0 0 18px rgba(255,135,65,.08) !important;
    text-shadow:0 0 10px rgba(255,190,145,.28) !important;
}}
[class*="st-key-position_option_"] div[data-testid="stButton"] > button[kind="primary"]:hover {{
    border-color:#ffc08e !important;
    box-shadow:0 0 25px rgba(255,105,35,.48),0 0 38px rgba(220,220,220,.10) !important;
}}
.selection-count {{ color:#ff9b5b; font-weight:800; text-align:center; padding:10px; }}
.stTextInput label,.stNumberInput label,.stDateInput label,.stSelectbox label,
.stMultiSelect label,.stTextArea label,.stRadio label,.stCheckbox label,
.stTimeInput label,.stSlider label {{ color:#eee !important; }}
.stTextInput input,.stNumberInput input,.stTextArea textarea {{
    background-color:#242220 !important; color:white !important;
    border:1px solid #49413b !important; border-radius:9px !important;
}}
.stSelectbox div[data-baseweb="select"],.stMultiSelect div[data-baseweb="select"] {{ background:#242220; }}
div.stButton>button,div.stFormSubmitButton>button {{
    background:linear-gradient(100deg,#FF4D0A,#FF9B24); color:white;
    border:0; border-radius:10px; min-height:43px; font-weight:800;
}}
div.stButton>button,div.stFormSubmitButton>button {{
    transition:transform .20s ease, box-shadow .20s ease, filter .20s ease,
               border-color .20s ease, background .20s ease !important;
    transform-origin:center center;
}}
div.stButton>button:hover,div.stFormSubmitButton>button:hover {{
    color:white;
    transform:scale(1.045) translateY(-2px) !important;
    filter:brightness(1.12);
    box-shadow:0 0 0 1px rgba(255,150,75,.22),
               0 0 18px rgba(255,94,20,.42),
               0 8px 24px rgba(255,94,20,.24) !important;
}}
div.stButton>button:active,div.stFormSubmitButton>button:active {{
    transform:scale(1.015) !important;
}}
div[data-testid="stProgressBar"]>div>div {{ background:#FF681F; }}

/* Premium athlete onboarding: taller controls, glass panels and scroll-led rhythm */
.stForm {{
    background:linear-gradient(145deg,rgba(28,25,23,.94),rgba(10,10,10,.94)) !important;
    border:1px solid rgba(255,125,48,.32) !important;
    border-radius:20px !important;
    padding:26px 28px !important;
    box-shadow:0 10px 34px rgba(0,0,0,.32),inset 0 0 28px rgba(255,110,35,.035) !important;
}}
.stTextInput input,.stNumberInput input,.stDateInput input {{
    min-height:54px !important; font-size:16px !important;
    background:rgba(35,32,30,.96) !important;
    border:1px solid rgba(255,255,255,.17) !important;
    border-radius:12px !important;
}}
.stSelectbox div[data-baseweb="select"] > div,
.stMultiSelect div[data-baseweb="select"] > div {{
    min-height:54px !important; border-radius:12px !important;
    background:rgba(35,32,30,.96) !important;
}}
.stTextArea textarea {{ min-height:125px !important; border-radius:12px !important; }}
.stForm label {{ font-size:15px !important; font-weight:650 !important; }}
div[data-testid="stProgressBar"] {{ height:12px !important; border-radius:20px !important; overflow:hidden; }}
div[data-testid="stProgressBar"] > div {{ background:rgba(255,255,255,.10) !important; }}
div[data-testid="stProgressBar"] > div > div {{
    background:linear-gradient(90deg,#ff4d0a,#ffb02e) !important;
    box-shadow:0 0 16px rgba(255,111,30,.65) !important;
}}
.scroll-cue {{
    text-align:center; color:#b5a69d; letter-spacing:2px; font-size:11px;
    font-weight:850; margin:36px 0 12px; opacity:.82;
    animation:cuePulse 1.8s ease-in-out infinite;
}}
.scroll-cue span {{ display:block; color:#ff762e; font-size:22px; margin-top:5px; }}
@keyframes cuePulse {{ 0%,100% {{ transform:translateY(0);opacity:.58; }} 50% {{ transform:translateY(5px);opacity:1; }} }}
.onboarding-brand {{ display:flex; align-items:center; justify-content:flex-start; margin:0 0 12px; }}
.onboarding-brand img {{ width:112px; height:auto; filter:drop-shadow(0 0 13px rgba(255,95,20,.28)); }}

.footer {{ text-align:center; color:#888; font-size:11px; letter-spacing:2px; margin-top:42px; }}

/* Dashboard: compact brand mark + large two-column sport cards */
.dashboard-brand {{
    display:flex; justify-content:flex-start; align-items:center;
    margin:0 0 16px 0;
}}
.dashboard-brand img {{
    width:118px; height:auto;
    filter:drop-shadow(0 0 12px rgba(255,91,20,.22));
}}
.dashboard-sport-card {{
    min-height:285px; height:100%; padding:20px 18px 17px;
    border-radius:19px; border:1px solid rgba(255,125,55,.30);
    background:linear-gradient(145deg,rgba(37,33,31,.96),rgba(13,13,13,.98));
    box-shadow:0 8px 24px rgba(0,0,0,.28);
    display:flex; flex-direction:column; align-items:center; justify-content:center;
    text-align:center; gap:9px;
    transition:transform .24s ease,border-color .24s ease,box-shadow .24s ease;
}}
.dashboard-sport-card:hover {{
    transform:translateY(-4px);
    border-color:rgba(255,132,62,.95);
    box-shadow:0 0 0 1px rgba(255,126,55,.15),0 0 25px rgba(255,105,35,.23),0 12px 28px rgba(0,0,0,.35);
}}
.dashboard-sport-card {{
    background:radial-gradient(ellipse at 50% 18%,rgba(115,145,180,.10),transparent 58%),
               linear-gradient(145deg,rgba(34,35,38,.96),rgba(10,11,13,.99));
}}
.dashboard-sport-image {{
    filter:grayscale(.72) saturate(.38) brightness(.94) contrast(1.06);
}}
.dashboard-sport-card:hover .dashboard-sport-image {{
    filter:grayscale(.08) saturate(1.08) brightness(1.12) drop-shadow(0 0 16px rgba(120,190,255,.40));
}}
.dashboard-sport-image {{
    width:100%; max-width:210px; height:174px; object-fit:contain;
    filter:grayscale(.82) saturate(.30) brightness(.82);
    opacity:.86;
    transition:filter .28s ease,opacity .28s ease,transform .28s ease;
}}
.dashboard-sport-card:hover .dashboard-sport-image {{
    filter:grayscale(0) saturate(1.12) brightness(1.08) drop-shadow(0 0 14px rgba(205,225,255,.32));
    opacity:1; transform:scale(1.055);
}}
.dashboard-sport-name {{
    color:#d5d5d5; font-size:24px; font-weight:900;
    text-shadow:0 0 10px rgba(210,220,230,.12);
}}
.dashboard-sport-roles {{
    color:#aaa; font-size:14px; line-height:1.55; margin-top:2px;
}}
.dashboard-sport-card:hover .dashboard-sport-name {{
    color:#fff; text-shadow:0 0 14px rgba(255,140,75,.25);
}}

/* FUEL FORGE animated scroll-wheel controls */
.ff-dial-shell {{ margin:12px 0 26px; }}

.ff-dial-label {{
    color:#eee;
    font-size:13px;
    font-weight:850;
    letter-spacing:1.25px;
    margin:0 0 9px 2px;
    text-transform:uppercase;
}}

.ff-dial-frame {{
    position:relative;
    overflow:hidden;
    border-radius:16px;
    border:1px solid rgba(255,126,48,.34);
    background:linear-gradient(145deg,rgba(31,29,28,.98),rgba(12,12,12,.98));
    box-shadow:inset 0 0 24px rgba(255,111,35,.035),0 8px 22px rgba(0,0,0,.24);
}}

.ff-dial-frame:before {{
    content:"";
    position:absolute;
    z-index:2;
    left:8px;
    right:8px;
    top:50%;
    height:48px;
    transform:translateY(-50%);
    border-radius:11px;
    border:1px solid rgba(255,125,48,.62);
    background:linear-gradient(90deg,rgba(255,91,25,.13),rgba(255,160,55,.09));
    box-shadow:0 0 18px rgba(255,100,30,.12);
    pointer-events:none;
}}

.ff-dial-scroll {{
    height:192px;
    overflow-y:auto;
    overscroll-behavior:contain;
    scroll-snap-type:y mandatory;
    scrollbar-width:none;
    position:relative;
    padding:72px 12px;
    box-sizing:border-box;
    touch-action:pan-y;
}}

.ff-dial-scroll::-webkit-scrollbar {{ display:none; }}

.ff-dial-item {{
    height:48px;
    display:flex;
    align-items:center;
    justify-content:center;
    scroll-snap-align:center;
    color:#777;
    font-size:15px;
    font-weight:650;
    user-select:none;
    white-space:nowrap;
    overflow:hidden;
    text-overflow:ellipsis;
    transition:color .18s ease, transform .18s ease, opacity .18s ease;
}}

.ff-dial-item.active {{
    color:#fff;
    font-size:18px;
    font-weight:900;
    text-shadow:0 0 12px rgba(255,132,65,.35);
    transform:scale(1.04);
}}

.ff-dial-hint {{
    color:#8e8883;
    text-align:center;
    font-size:10px;
    letter-spacing:1.2px;
    padding:0 0 10px;
    margin-top:-2px;
}}

.ff-dial-hint {{
    color:#8e8883;
    text-align:center;
    font-size:10px;
    letter-spacing:1.2px;
    padding:0 0 10px;
    margin-top:-2px;
}}

/* FUEL FORGE GLOBAL HOVER GLOW */

.page-heading,
.page-subtitle,
.footer,
.logo-container img,
.info-card,
.dashboard-sport-card,
.stMarkdown p,
.stMarkdown h1,
.stMarkdown h2,
.stMarkdown h3,
.stButton button,
input,
label {{
    transition: all 0.28s ease !important;
}}

.page-heading:hover,
.stMarkdown h1:hover,
.stMarkdown h2:hover,
.stMarkdown h3:hover {{
    color: #ff8b3d !important;
    transform: translateY(-4px) scale(1.06);
    text-shadow: 0 0 12px rgba(255,105,30,0.8);
}}

.page-subtitle:hover,
.stMarkdown p:hover {{
    color: #fff !important;
    transform: translateY(-3px) scale(1.035);
    text-shadow: 0 0 13px rgba(255,115,40,0.65);
}}

.logo-container img:hover {{
    transform: translateY(-4px) scale(1.055);
    filter: drop-shadow(0 0 18px rgba(255,110,30,0.9));
}}

.footer:hover {{
    color: #ffae72 !important;
    transform: translateY(-3px) scale(1.035);
    text-shadow: 0 0 12px rgba(255,110,35,0.6);
}}

div[data-testid="stForm"]:hover {{
    border-color: rgba(255,125,45,0.85) !important;
    box-shadow: 0 0 24px rgba(255,100,25,0.28);
}}

input:hover {{
    border-color: #ff792d !important;
    box-shadow: 0 0 14px rgba(255,105,30,0.3);
}}

.stButton button:hover,
.stFormSubmitButton button:hover {{
    transform: translateY(-3px) scale(1.025);
    box-shadow: 0 0 20px rgba(255,100,25,0.55);
    filter: brightness(1.12);
}}

.dashboard-sport-card:hover {{
    transform: translateY(-5px) scale(1.015);
    box-shadow: 0 0 25px rgba(255,105,35,0.4);
}}


/* EXTRA PREMIUM HOVER + GLASS INPUTS */
.logo-container img,
.onboarding-brand img,
.picker-brand img,
.dashboard-brand img {{
    transition:transform .30s ease,filter .30s ease !important;
    transform-origin:center;
}}
.logo-container img:hover,
.onboarding-brand img:hover,
.picker-brand img:hover,
.dashboard-brand img:hover {{
    transform:translateY(-5px) scale(1.075) !important;
    filter:drop-shadow(0 0 10px rgba(255,130,45,.95))
           drop-shadow(0 0 25px rgba(255,75,15,.62)) !important;
}}
.onboarding-brand img {{
    width:145px !important;
    filter:drop-shadow(0 0 13px rgba(255,100,35,.42));
}}
div[data-testid="stTextInput"]:has(input[aria-label="Full Name"]) {{
    padding:14px 16px 17px;
    border:1px solid rgba(255,151,82,.38);
    border-radius:16px;
    background:linear-gradient(120deg,rgba(65,42,31,.42),rgba(20,20,20,.32));
    box-shadow:inset 0 0 20px rgba(255,128,55,.055),0 0 16px rgba(255,100,35,.08);
    transition:all .28s ease;
}}
div[data-testid="stTextInput"]:has(input[aria-label="Full Name"]):hover {{
    transform:translateY(-3px);
    border-color:rgba(255,151,82,.95);
    background:linear-gradient(120deg,rgba(91,49,27,.55),rgba(25,23,22,.42));
    box-shadow:0 0 0 1px rgba(255,125,55,.18),0 0 26px rgba(255,105,35,.24);
}}
div[data-testid="stTextInput"]:has(input[aria-label="Full Name"]) input {{
    min-height:62px !important;
    font-size:19px !important;
    font-weight:700 !important;
    letter-spacing:.25px;
    background:rgba(255,255,255,.055) !important;
    border:1px solid rgba(255,175,120,.30) !important;
    box-shadow:inset 0 0 18px rgba(255,255,255,.025);
}}
.stTextInput, .stTextArea, .stSelectbox, .stMultiSelect, .stRadio,
.stNumberInput, .stDateInput, .stTimeInput {{
    border-radius:14px;
    transition:transform .25s ease,filter .25s ease;
}}
.stTextInput:hover, .stTextArea:hover, .stSelectbox:hover,
.stMultiSelect:hover, .stRadio:hover, .stNumberInput:hover,
.stDateInput:hover, .stTimeInput:hover {{
    filter:drop-shadow(0 0 10px rgba(255,115,40,.22));
}}
.stTextArea textarea:hover,
.stTextArea textarea:focus {{
    border-color:rgba(255,135,65,.9) !important;
    box-shadow:0 0 0 1px rgba(255,125,55,.18),0 0 20px rgba(255,105,35,.22) !important;
    background:rgba(53,42,35,.92) !important;
}}
.info-card:hover {{
    border-color:rgba(255,133,65,.72);
    box-shadow:0 0 26px rgba(255,100,30,.18),inset 0 0 25px rgba(255,110,35,.055);
}}
.finish-hero {{
    position:relative; overflow:hidden; padding:28px 30px; margin:12px 0 18px;
    border:1px solid rgba(255,139,70,.48); border-radius:22px;
    background:radial-gradient(ellipse at 88% 12%,rgba(255,110,35,.23),transparent 42%),
               linear-gradient(125deg,rgba(67,37,25,.72),rgba(15,15,15,.88));
    box-shadow:0 12px 34px rgba(0,0,0,.30),0 0 24px rgba(255,100,30,.10);
    transition:all .28s ease;
}}
.finish-hero:hover {{
    transform:translateY(-3px);
    border-color:rgba(255,160,90,.9);
    box-shadow:0 0 30px rgba(255,105,35,.24),0 14px 35px rgba(0,0,0,.34);
}}
.finish-kicker {{ color:#ffad76; font-size:11px; font-weight:900; letter-spacing:2px; }}
.finish-title {{ color:#fff; font-size:clamp(25px,3vw,38px); font-weight:950; letter-spacing:1.4px; margin:8px 0; }}
.finish-copy {{ color:#d1c6bf; font-size:15px; line-height:1.65; max-width:760px; }}
.finish-panel {{
    padding:22px; border-radius:20px;
    border:1px solid rgba(255,137,65,.38);
    background:linear-gradient(145deg,rgba(35,29,26,.88),rgba(12,12,12,.92));
    box-shadow:inset 0 0 24px rgba(255,110,35,.045),0 10px 28px rgba(0,0,0,.26);
}}
.review-panel {{
    margin:18px 0 8px; padding:17px 18px; border-radius:15px;
    border:1px solid rgba(255,142,75,.34);
    background:linear-gradient(110deg,rgba(255,110,35,.12),rgba(255,255,255,.025));
    transition:all .25s ease;
}}
.review-panel:hover {{
    transform:translateY(-2px);
    border-color:rgba(255,150,85,.85);
    box-shadow:0 0 22px rgba(255,105,35,.20);
}}
.review-title {{ color:#ff9a58; font-size:13px; font-weight:900; letter-spacing:1.5px; }}
.review-copy {{ color:#d5d0cc; font-size:14px; margin-top:6px; }}
.stFormSubmitButton button {{
    min-height:56px !important; font-size:15px !important; letter-spacing:.4px;
    box-shadow:0 0 18px rgba(255,100,25,.20);
}}
.stFormSubmitButton button:hover {{
    box-shadow:0 0 28px rgba(255,100,25,.55) !important;
}}


/* ===== MAIN DASHBOARD EXPERIENCE ===== */
.dashboard-shell {{ max-width:1180px; margin:0 auto; }}
.dashboard-topline {{ display:flex; justify-content:space-between; align-items:center; gap:18px; margin:8px 0 18px; }}
.dashboard-eyebrow {{ color:#ff9a59; font-size:11px; font-weight:900; letter-spacing:2.4px; }}
.dashboard-welcome {{ color:#fff; font-size:clamp(28px,3.6vw,43px); font-weight:950; letter-spacing:1px; margin:4px 0; }}
.dashboard-subcopy {{ color:#bdb5af; font-size:14px; line-height:1.6; }}
.dashboard-hero {{
    position:relative; overflow:hidden; padding:25px 28px; border-radius:23px;
    border:1px solid rgba(255,135,65,.42);
    background:radial-gradient(ellipse at 88% 12%,rgba(255,105,35,.22),transparent 38%),
               linear-gradient(120deg,rgba(48,31,24,.82),rgba(13,13,13,.92) 68%);
    box-shadow:0 14px 36px rgba(0,0,0,.28),inset 0 0 26px rgba(255,115,40,.045);
    transition:transform .25s ease,border-color .25s ease,box-shadow .25s ease;
}}
.dashboard-hero:hover {{ transform:translateY(-3px); border-color:rgba(255,160,95,.85); box-shadow:0 0 28px rgba(255,100,30,.20),0 16px 38px rgba(0,0,0,.32); }}
.dashboard-hero:after {{ content:""; position:absolute; width:220px; height:220px; right:-75px; top:-105px; border-radius:50%; border:1px solid rgba(255,145,75,.16); box-shadow:0 0 0 18px rgba(255,145,75,.025),0 0 0 38px rgba(255,145,75,.018); pointer-events:none; }}
.dashboard-kpis {{ display:grid; grid-template-columns:repeat(3,minmax(0,1fr)); gap:13px; margin:17px 0 23px; }}
.dashboard-kpi {{
    padding:17px 18px; border-radius:17px; border:1px solid rgba(255,139,75,.25);
    background:linear-gradient(145deg,rgba(35,31,29,.88),rgba(13,13,13,.92));
    box-shadow:inset 0 0 20px rgba(255,115,40,.025); transition:all .24s ease;
}}
.dashboard-kpi:hover {{ transform:translateY(-3px); border-color:rgba(255,145,80,.8); box-shadow:0 0 22px rgba(255,105,35,.17); }}
.dashboard-kpi-label {{ color:#a9a19b; font-size:10px; font-weight:850; letter-spacing:1.5px; text-transform:uppercase; }}
.dashboard-kpi-value {{ color:#fff; font-size:25px; font-weight:950; margin-top:6px; }}
.dashboard-kpi-note {{ color:#ff9b59; font-size:11px; margin-top:3px; }}
.dashboard-section-head {{ display:flex; align-items:end; justify-content:space-between; gap:12px; margin:25px 0 12px; }}
.dashboard-section-title {{ color:#ff9148; font-size:19px; font-weight:900; letter-spacing:1.1px; }}
.dashboard-section-note {{ color:#918984; font-size:11px; }}
.dashboard-feature-grid {{ display:grid; grid-template-columns:repeat(3,minmax(0,1fr)); gap:13px; }}
.dashboard-feature {{
    min-height:148px; padding:18px; border-radius:17px; border:1px solid rgba(255,139,75,.25);
    background:linear-gradient(145deg,rgba(32,29,27,.90),rgba(12,12,12,.96));
    transition:all .24s ease; position:relative; overflow:hidden;
}}
.dashboard-feature:hover {{ transform:translateY(-4px); border-color:rgba(255,145,80,.82); box-shadow:0 0 23px rgba(255,105,35,.18); }}
.dashboard-feature-icon {{ font-size:25px; margin-bottom:10px; }}
.dashboard-feature-title {{ color:#f4eee9; font-size:14px; font-weight:900; }}
.dashboard-feature-copy {{ color:#a9a19b; font-size:11px; line-height:1.55; margin-top:6px; }}
.dashboard-coming {{ display:inline-block; margin-top:10px; padding:4px 8px; border-radius:20px; color:#ffad75; background:rgba(255,115,40,.10); border:1px solid rgba(255,135,65,.24); font-size:9px; font-weight:900; letter-spacing:1px; }}
.dashboard-empty {{
    padding:22px; border:1px dashed rgba(255,145,80,.32); border-radius:17px;
    color:#b9b0aa; background:rgba(25,22,20,.48); text-align:center; line-height:1.6;
}}
.dashboard-profile-panel {{
    padding:19px 21px; border-radius:18px; border:1px solid rgba(255,139,75,.28);
    background:linear-gradient(145deg,rgba(32,29,27,.86),rgba(12,12,12,.92));
}}
.dashboard-profile-row {{ display:flex; justify-content:space-between; gap:15px; padding:9px 0; border-bottom:1px solid rgba(255,255,255,.07); color:#aaa19b; font-size:13px; }}
.dashboard-profile-row:last-child {{ border-bottom:0; }}
.dashboard-profile-row strong {{ color:#f2ece7; text-align:right; }}
@media(max-width:760px) {{
    .dashboard-kpis {{ grid-template-columns:1fr; }}
    .dashboard-feature-grid {{ grid-template-columns:1fr; }}
    .dashboard-hero {{ padding:21px; }}
}}


/* ===== SIX PREMIUM TRAINING-SPACE FEATURE CARDS ===== */
.dashboard-feature-grid {{
    display:grid; grid-template-columns:repeat(3,minmax(0,1fr)); gap:14px;
}}
.dashboard-feature {{
    position:relative; overflow:hidden; isolation:isolate;
    min-height:190px; padding:24px 18px 20px 21px;
    border-radius:19px; border:1px solid rgba(205,205,205,.22);
    background:
        radial-gradient(ellipse at 82% 48%,rgba(190,200,210,.09),transparent 47%),
        linear-gradient(145deg,rgba(28,28,29,.97),rgba(9,9,10,.98));
    box-shadow:0 9px 25px rgba(0,0,0,.30),inset 0 1px 0 rgba(255,255,255,.035);
    display:flex; flex-direction:column; justify-content:flex-start;
    transition:transform .25s ease,border-color .25s ease,box-shadow .25s ease;
}}
.dashboard-feature:after {{
    content:""; position:absolute; z-index:-1; width:48%; height:1px;
    right:4%; bottom:16%; transform:rotate(-17deg);
    background:linear-gradient(90deg,transparent,rgba(220,225,230,.32),transparent);
    filter:blur(1px);
}}
.dashboard-feature:hover {{
    transform:translateY(-4px);
    border-color:rgba(255,139,72,.78);
    box-shadow:0 0 0 1px rgba(255,130,65,.10),0 0 25px rgba(255,105,35,.18),0 14px 30px rgba(0,0,0,.34);
}}
.dashboard-feature-icon {{ display:none !important; }}
.dashboard-feature-title {{
    position:relative; z-index:2; max-width:65%;
    color:#f5f5f5; font-size:clamp(19px,1.65vw,25px);
    line-height:1.08; font-weight:950; letter-spacing:.35px;
    margin:2px 0 12px; text-shadow:0 1px 12px rgba(255,255,255,.10);
}}
.dashboard-feature-copy {{
    position:relative; z-index:2; max-width:64%;
    color:#bcbcbc; font-size:12px; line-height:1.55;
    margin:0; padding:0;
}}
.dashboard-feature-art {{
    position:absolute; z-index:1; right:3%; top:50%;
    width:43%; height:88%; transform:translateY(-50%);
    display:flex; align-items:center; justify-content:center;
    pointer-events:none;
}}
.dashboard-feature-art img {{
    width:100%; height:100%; object-fit:contain;
    filter:grayscale(1) saturate(0) brightness(1.18)
           drop-shadow(0 0 11px rgba(220,225,235,.24));
    opacity:.96; transition:transform .28s ease,filter .28s ease,opacity .28s ease;
}}
.dashboard-feature:hover .dashboard-feature-art img {{
    transform:scale(1.07);
    filter:grayscale(1) saturate(0) brightness(1.32)
           drop-shadow(0 0 17px rgba(220,230,245,.38));
    opacity:1;
}}
@media(max-width:1050px) {{
    .dashboard-feature-grid {{ grid-template-columns:repeat(2,minmax(0,1fr)); }}
}}
@media(max-width:680px) {{
    .dashboard-feature-grid {{ grid-template-columns:1fr; }}
    .dashboard-feature {{ min-height:176px; }}
    .dashboard-feature-title {{ font-size:21px; }}
}}

/* ===== PREMIUM HYBRID DASHBOARD ===== */
section[data-testid="stSidebar"] {{
    background:linear-gradient(180deg,#11100f 0%,#090909 100%);
    border-right:1px solid rgba(210,190,170,.13);
}}
section[data-testid="stSidebar"] [data-testid="stButton"] button {{
    min-height:44px; text-align:left; justify-content:flex-start;
    border:1px solid rgba(255,255,255,.055); border-radius:11px;
    background:rgba(255,255,255,.025); color:#c8c0ba;
    font-size:13px; font-weight:750; letter-spacing:.2px;
    transition:all .2s ease;
}}
section[data-testid="stSidebar"] [data-testid="stButton"] button:hover {{
    border-color:rgba(255,145,75,.62); color:#fff;
    background:rgba(255,125,45,.10); box-shadow:0 0 17px rgba(255,105,35,.12);
    transform:translateX(2px);
}}
section[data-testid="stSidebar"] [data-testid="stButton"] button[kind="primary"] {{
    color:#fff; border-color:rgba(255,145,75,.75);
    background:linear-gradient(100deg,rgba(255,119,45,.23),rgba(255,119,45,.07));
    box-shadow:inset 3px 0 0 #ff9148,0 0 18px rgba(255,105,35,.10);
}}
.ff-side-brand {{ display:flex; align-items:center; gap:11px; padding:8px 3px 22px; margin-bottom:12px; border-bottom:1px solid rgba(255,255,255,.08); }}
.ff-side-brand img {{ width:48px; height:48px; object-fit:contain; filter:drop-shadow(0 0 9px rgba(255,125,45,.25)); }}
.ff-side-brand b {{ display:block; color:#f5eee8; font-size:15px; letter-spacing:1.8px; }}
.ff-side-brand small {{ display:block; margin-top:3px; color:#a0785d; font-size:8px; font-weight:850; letter-spacing:1.5px; }}
.ff-side-label {{ color:#8b817a; font-size:9px; font-weight:900; letter-spacing:2px; margin:5px 0 10px; }}
.ff-side-bottom {{ margin-top:22px; padding-top:15px; border-top:1px solid rgba(255,255,255,.08); }}
.ff-top-context {{ display:flex; align-items:center; gap:10px; min-height:48px; color:#9c928a; font-size:10px; font-weight:850; letter-spacing:1.5px; }}
.ff-top-context span {{ color:#bd7a4e; }} .ff-top-context i {{ color:#5f5751; font-style:normal; }} .ff-top-context b {{ color:#eee7e1; }}
.ff-top-user {{ display:flex; align-items:center; justify-content:flex-end; gap:9px; padding:5px 0 13px; }}
.ff-avatar {{ display:flex; align-items:center; justify-content:center; width:35px; height:35px; border-radius:50%; color:#fff; font-weight:950; background:linear-gradient(145deg,#b86b3e,#352017); border:1px solid rgba(255,173,115,.55); box-shadow:0 0 15px rgba(255,115,45,.18); }}
.ff-top-user b {{ display:block; color:#eee7e1; font-size:11px; }} .ff-top-user small {{ display:block; color:#958981; font-size:8px; letter-spacing:1.2px; margin-top:2px; }}
.ff-hero {{ min-height:205px; display:flex; flex-direction:column; justify-content:center; }}
.ff-hero-foot {{ display:flex; gap:18px; flex-wrap:wrap; margin-top:23px; color:#d58d5e; font-size:9px; font-weight:900; letter-spacing:1.5px; }}
.ff-hero-foot span+span:before {{ content:"/"; color:#665044; margin-right:18px; }}
.ff-kpi-small {{ font-size:19px !important; }}
.ff-page-heading {{ margin:18px 0 24px; padding:28px 30px; border-radius:20px; border:1px solid rgba(205,180,160,.18); background:radial-gradient(ellipse at 90% 0%,rgba(255,130,55,.14),transparent 42%),linear-gradient(120deg,rgba(35,31,28,.92),rgba(11,11,11,.96)); box-shadow:0 14px 36px rgba(0,0,0,.24),inset 0 1px rgba(255,255,255,.035); }}
.ff-page-heading span {{ color:#d98b59; font-size:9px; font-weight:900; letter-spacing:2.2px; }}
.ff-page-heading h1 {{ margin:7px 0 4px; color:#f7f1eb; font-size:clamp(27px,4vw,39px); font-weight:950; letter-spacing:1.2px; }}
.ff-page-heading p {{ color:#b7ada5; font-size:13px; margin:0; line-height:1.6; }}
.ff-coming-panel {{ min-height:185px; display:flex; flex-direction:column; justify-content:center; align-items:flex-start; margin:16px 0; background:radial-gradient(ellipse at 88% 50%,rgba(255,120,45,.10),transparent 45%),linear-gradient(145deg,rgba(34,30,27,.9),rgba(10,10,10,.96)); }}
.ff-coming-mark {{ color:#d98b59; font-size:30px; margin-bottom:10px; text-shadow:0 0 18px rgba(255,120,45,.4); }}
.ff-footer-line {{ margin:35px 0 8px; padding-top:15px; border-top:1px solid rgba(255,255,255,.07); color:#81776f; text-align:center; font-size:8px; font-weight:850; letter-spacing:1.7px; }}
.ff-footer-line span {{ color:#c47a4c; margin:0 6px; }}
@media(max-width:760px) {{ .ff-top-user {{ justify-content:flex-start; }} .ff-page-heading {{ padding:22px; }} .ff-hero-foot {{ gap:8px; }} .ff-hero-foot span+span:before {{ margin-right:8px; }} }}



.subcategory-sport-heading {{
    display:flex; align-items:center; gap:16px;
    margin:12px 0 14px; padding:10px 14px;
    border:1px solid rgba(255,125,55,.24); border-radius:16px;
    background:linear-gradient(110deg,rgba(35,31,29,.72),rgba(12,13,14,.50));
    box-shadow:inset 0 1px 0 rgba(255,255,255,.035),0 8px 22px rgba(0,0,0,.18);
    transition:transform .24s ease,border-color .24s ease,box-shadow .24s ease;
}}
.subcategory-sport-heading:hover {{
    transform:translateY(-2px);
    border-color:rgba(255,135,70,.72);
    box-shadow:0 0 18px rgba(255,105,35,.16),0 10px 24px rgba(0,0,0,.24);
}}
.subcategory-sport-art {{
    width:76px; height:64px; flex:0 0 76px;
    display:flex; align-items:center; justify-content:center;
}}
.subcategory-sport-art .sport-image {{
    width:100%; height:100%; max-width:76px; object-fit:contain;
    filter:grayscale(1) saturate(0) brightness(1.28)
           drop-shadow(0 0 7px rgba(210,220,230,.28));
    opacity:1; transform:none;
}}
.subcategory-sport-title {{
    color:#f5f3f1; font-size:25px; font-weight:900;
    letter-spacing:.2px; text-shadow:0 0 12px rgba(220,230,240,.16);
}}
@media (max-width:640px) {{
    .subcategory-sport-art {{ width:62px; height:54px; flex-basis:62px; }}
    .subcategory-sport-title {{ font-size:21px; }}
}}


/* FUEL FORGE loading feedback */
div[data-testid="stStatusWidget"] {{ color:#ff9a59 !important; }}
div[data-testid="stSpinner"] {{
    color:#ff9a59 !important;
}}
div[data-testid="stSpinner"] > div {{
    border-top-color:#ff762e !important;
}}

/* Make each dashboard feature tile a single full-card clickable button. */
div[class*="st-key-feature_card_"] {{ position:relative; margin-bottom:12px; }}
div[class*="st-key-feature_card_"] > div[data-testid="stVerticalBlock"] {{ position:relative; }}
div[class*="st-key-feature_card_"] div[data-testid="stButton"] {{
    position:absolute; inset:0; z-index:5; margin:0; opacity:0;
}}
div[class*="st-key-feature_card_"] div[data-testid="stButton"] > button {{
    width:100% !important; height:100% !important; min-height:190px !important;
    padding:0 !important; background:transparent !important; border:0 !important;
    box-shadow:none !important; cursor:pointer !important;
}}
div[class*="st-key-feature_card_"] div[data-testid="stButton"] > button:focus-visible {{
    outline:2px solid #ff9148 !important; outline-offset:3px;
}}
</style>
""", unsafe_allow_html=True)


# =========================================================
# ANIMATED SCROLL DIAL
# =========================================================
def render_scroll_dial(label, options, default_value, key, display=None):
    """Render a touch/mouse-wheel scroll dial and return its selected option."""
    options = list(options)
    if not options:
        return default_value
    try:
        default_index = options.index(default_value)
    except ValueError:
        default_index = 0
    labels = [display(value) if display else str(value) for value in options]
    selected_index = SCROLL_DIAL(
        label=label,
        options=labels,
        default_index=default_index,
        key=key,
        default=default_index,
    )
    if not isinstance(selected_index, int) or not 0 <= selected_index < len(options):
        selected_index = default_index
    return options[selected_index]


def render_date_scroll_dial(label, selected_date, key, min_date=None, max_date=None):
    """Render a date using the app's familiar mouse-wheel scroll dials."""
    selected_date = selected_date if isinstance(selected_date, date) else date.today()
    today = date.today()
    lower_year = min_date.year if min_date else today.year - 10
    upper_year = max_date.year if max_date else today.year + 10
    years = list(range(min(lower_year, selected_date.year), max(upper_year, selected_date.year) + 1))
    st.markdown("""
    <style>
    div[data-testid="stVerticalBlockBorderWrapper"]:has([class*="st-key-ff_date_dial_"]) {
        background: linear-gradient(135deg, rgba(16,35,54,.76), rgba(5,13,24,.58)) !important;
        border: 1px solid rgba(105,190,245,.42) !important;
        border-radius: 20px !important;
        box-shadow: inset 0 1px rgba(255,255,255,.055), 0 12px 30px rgba(0,0,0,.20), 0 0 18px rgba(55,160,235,.07) !important;
        backdrop-filter: blur(12px);
        -webkit-backdrop-filter: blur(12px);
        padding: 16px 18px 12px !important;
        margin: 8px 0 18px !important;
    }
    div[data-testid="stVerticalBlockBorderWrapper"]:has([class*="st-key-ff_hydration_entry_box"]) {
        background: linear-gradient(135deg, rgba(13,34,53,.78), rgba(5,14,26,.62)) !important;
        border: 1px solid rgba(83,174,235,.42) !important;
        border-radius: 22px !important;
        box-shadow: inset 0 1px rgba(255,255,255,.055), 0 14px 34px rgba(0,0,0,.22), 0 0 22px rgba(35,145,220,.08) !important;
        backdrop-filter: blur(12px);
        -webkit-backdrop-filter: blur(12px);
        padding: 20px 22px 16px !important;
        margin: 14px 0 20px !important;
    }
    .ff-clean-page-heading {
        display:block; width:100%;
        color:#eef7ff; font-size:clamp(32px,3.5vw,46px); font-weight:950;
        letter-spacing:2.8px; line-height:1.08; margin:10px 0 10px;
        text-transform:uppercase; text-shadow:0 0 18px rgba(83,174,235,.12);
        padding:0 !important; border:0 !important; border-radius:0 !important;
        background:transparent !important; box-shadow:none !important;
    }
    .ff-clean-page-heading::selection { background:rgba(91,180,255,.22); color:#eef7ff; }
    .ff-clean-page-subtitle { color:#a9bbce; font-size:14px; margin:0 0 20px; }
    div[data-testid="stVerticalBlockBorderWrapper"]:has([class*="st-key-ff_calendar_month_year_dials"]) {
        background:linear-gradient(135deg,rgba(13,31,49,.70),rgba(5,13,24,.56)) !important;
        border:1px solid rgba(105,190,245,.32) !important;
        border-radius:20px !important;
        padding:14px 18px 8px !important;
        box-shadow:inset 0 1px rgba(255,255,255,.04),0 12px 28px rgba(0,0,0,.18) !important;
        backdrop-filter:blur(12px); -webkit-backdrop-filter:blur(12px);
        margin:10px 0 16px !important;
    }
    .ff-date-dial-label {
        color:#eaf5ff !important; font-size:12px !important; font-weight:850 !important;
        letter-spacing:1.5px !important; text-transform:uppercase !important;
        margin:0 0 10px !important;
    }
    </style>
    """, unsafe_allow_html=True)
    with st.container(key=f"ff_date_dial_{key}", border=True):
        st.markdown(f'<div class="ff-date-dial-label">{html.escape(label)}</div>', unsafe_allow_html=True)
        day_col, month_col, year_col = st.columns([0.8, 1.25, 1.0], gap="small")
        with day_col:
            day_value = render_scroll_dial("DAY", list(range(1, 32)), selected_date.day, f"{key}_day", display=lambda value: f"{value:02d}")
        with month_col:
            month_value = render_scroll_dial("MONTH", list(range(1, 13)), selected_date.month, f"{key}_month", display=lambda value: f"{value:02d} · {calendar.month_name[value]}")
        with year_col:
            year_value = render_scroll_dial("YEAR", years, selected_date.year, f"{key}_year")
    last_day = calendar.monthrange(year_value, month_value)[1]
    result = date(year_value, month_value, min(day_value, last_day))
    if min_date and result < min_date:
        result = min_date
    if max_date and result > max_date:
        result = max_date
    return result


# =========================================================
# COMMON FUNCTIONS
# =========================================================
def get_sport_image_html(sport):
    """Embed the sport's local PNG asset, with an emoji fallback."""
    filename = SPORT_IMAGE_FILES.get(sport)
    image_path = ASSETS / filename if filename else None
    if image_path and image_path.exists():
        image_data = base64.b64encode(image_path.read_bytes()).decode("utf-8")
        return f'<img class="sport-image" src="data:image/png;base64,{image_data}" alt="{sport} icon">'
    emoji = SPORT_META.get(sport, ("🏅", ""))[0]
    return f'<div class="sport-icon">{emoji}</div>'


def show_logo():
    st.markdown(
        f'<div class="logo-container"><img src="data:image/png;base64,{logo_base64}" alt="FUEL FORGE Phoenix Logo"></div>',
        unsafe_allow_html=True,
    )


def show_footer():
    st.markdown(
        '<div class="footer">TRAIN SMARTER · PLAY STRONGER · FORGE YOUR POTENTIAL<br><br>© 2026 FUEL FORGE</div>',
        unsafe_allow_html=True,
    )


def go_to(page):
    st.session_state.page = page
    st.rerun()


def reset_onboarding():
    st.session_state.onboarding_step = 0
    st.session_state.onboarding_data = {}
    st.session_state.selected_sports = []
    st.session_state.sport_filter = "All sports"
    st.session_state.sport_search = ""
    for sport_name in SPORTS:
        st.session_state.pop(f"position_{sport_name}", None)


def get_current_user_id():
    return st.session_state.user["user_id"]


def start_onboarding():
    reset_onboarding()
    go_to("onboarding")


def save_sports_and_continue(sports_roles):
    sports_data = [{"sport": sport, "roles": roles} for sport, roles in sports_roles.items()]
    st.session_state.selected_sports = list(sports_roles.keys())
    st.session_state.onboarding_data["sports"] = sports_data
    st.session_state.onboarding_step += 1
    st.rerun()


def complete_onboarding():
    data = st.session_state.onboarding_data

    if st.session_state.get("guest_mode", False):
        # Guest details stay in temporary session memory; never save to SQLite.
        st.session_state.guest_profile = dict(data)
        st.session_state.guest_sports = list(st.session_state.selected_sports)
    else:
        user_id = get_current_user_id()
        profile_fields = {key: value for key, value in data.items() if key != "sports"}
        profile_fields["onboarding_completed"] = 1
        with st.spinner("💾 Saving your athlete profile..."):
            save_athlete_profile(user_id, profile_fields)
            save_athlete_sports(user_id, data.get("sports", []))

    st.session_state.onboarding_step = 0
    st.session_state.onboarding_data = {}
    st.session_state.ff_show_plan_welcome = True
    go_to("dashboard")


def render_sport_picker():
    st.markdown('<div class="page-heading">SELECT YOUR SPORT</div>', unsafe_allow_html=True)
    st.markdown(
        '<div class="sport-intro">Choose every sport you currently play or train in. '
        'Select the sports you play or train in.</div>',
        unsafe_allow_html=True,
    )
    st.text_input("Search sports", key="sport_search", placeholder="Search a sport...")
    selected_category = render_scroll_dial(
        "FILTER BY CATEGORY",
        list(SPORT_CATEGORIES.keys()),
        st.session_state.sport_filter,
        "sport_category_filter_wheel",
    )
    st.session_state.sport_filter = selected_category

    search = st.session_state.sport_search.strip().lower()
    category_sports = SPORT_CATEGORIES[st.session_state.sport_filter]
    visible = [sport for sport in category_sports if search in sport.lower()]

    st.markdown(
        f'<div class="selection-count">{len(st.session_state.selected_sports)} SPORTS SELECTED</div>',
        unsafe_allow_html=True,
    )
    if not visible:
        st.warning("No sports match that search. Try another name or category.")
        return

    glow_colours = {
        "Cricket": "#ff6a16", "Football": "#159cff", "Badminton": "#00d9e8",
        "Tennis": "#b6f52b", "Hockey": "#ff9d19", "Running": "#ff4b35",
        "Volleyball": "#27c7ff", "Basketball": "#f044cf", "Baseball": "#ff4b4b",
        "Pickleball": "#b9ef27", "Table Tennis": "#ff3eae", "Swimming": "#18cfff",
        "Cycling": "#ff9a22", "Skating": "#a45cff", "Squash": "#d3f52c",
        "Gym Training": "#d6d6d6", "Golf": "#52e84b", "Gymnastics": "#ff3e9e",
        "Motorsports": "#ff3030",
    }

    for start_index in range(0, len(visible), 2):
        row_sports = visible[start_index:start_index + 2]
        cols = st.columns(2, gap="large")
        for col, sport in zip(cols, row_sports):
            selected = sport in st.session_state.selected_sports
            safe_key = re.sub(r"[^a-z0-9_]+", "_", sport.lower()).strip("_")
            glow = glow_colours.get(sport, "#ff762e")
            filename = SPORT_IMAGE_FILES.get(sport, "")
            image_path = ASSETS / filename if filename else None

            with col:
                # Use Streamlit's native image renderer. This avoids CSS background
                # shorthand/theme rules hiding the PNG on the actual button.
                with st.container(key=f"sport_tile_{safe_key}"):
                    if image_path and image_path.is_file():
                        image_b64 = base64.b64encode(image_path.read_bytes()).decode("utf-8")
                        st.markdown(
                            f'<div class="sport-artwork"><img src="data:image/png;base64,{image_b64}" '
                            f'alt="{sport}" loading="lazy"></div>',
                            unsafe_allow_html=True,
                        )
                    else:
                        emoji = SPORT_META.get(sport, ("🏅", ""))[0]
                        st.markdown(
                            f'<div class="sport-missing-image">{emoji}</div>',
                            unsafe_allow_html=True,
                        )
                        st.caption(f"Image not found: assets/{filename}")

                    clicked = st.button(
                        ("✓  " if selected else "") + sport,
                        key=f"sport_toggle_{safe_key}",
                        use_container_width=True,
                        type="primary" if selected else "secondary",
                    )

            # Style the complete visual tile, but keep the native button action.
            st.markdown(
                f"""
                <style>
                [class*="st-key-sport_tile_{safe_key}"] {{
                    background:linear-gradient(145deg,rgba(30,27,25,.97),rgba(10,10,10,.98));
                    border:1px solid {glow}88;
                    border-radius:22px;
                    padding:14px 14px 12px;
                    margin:0 0 20px 0;
                    min-height:360px;
                    box-shadow:0 0 12px {glow}20,inset 0 0 22px {glow}0c;
                    transition:transform .22s ease,box-shadow .22s ease,border-color .22s ease;
                }}
                [class*="st-key-sport_tile_{safe_key}"]:hover {{
                    transform:translateY(-3px);
                    border-color:{glow};
                    box-shadow:0 0 16px {glow}66,0 0 34px {glow}33,inset 0 0 24px {glow}15;
                }}
                [class*="st-key-sport_tile_{safe_key}"] .sport-artwork {{
                    height:270px;
                    width:100%;
                    display:flex;
                    align-items:center;
                    justify-content:center;
                    overflow:hidden;
                    pointer-events:none;
                }}
                [class*="st-key-sport_tile_{safe_key}"] .sport-artwork img {{
                    height:260px;
                    width:100%;
                    object-fit:contain;
                    pointer-events:none;
                    user-select:none;
                    filter:grayscale(.78) saturate(.35) brightness(.92);
                    transition:filter .25s ease,transform .25s ease;
                }}
                [class*="st-key-sport_tile_{safe_key}"]:hover .sport-artwork img {{
                    filter:grayscale(.08) saturate(1.08) brightness(1.08)
                           drop-shadow(0 0 12px {glow}88);
                    transform:scale(1.035);
                }}
                [class*="st-key-sport_tile_{safe_key}"] div[data-testid="stButton"] > button {{
                    min-height:54px;
                    border-radius:13px;
                    border:1px solid {glow}aa !important;
                    background:linear-gradient(100deg,#171717,#292522) !important;
                    color:#f5f5f5 !important;
                    font-size:21px;
                    font-weight:850;
                    box-shadow:0 0 12px {glow}22;
                }}
                [class*="st-key-sport_tile_{safe_key}"] div[data-testid="stButton"] > button:hover,
                [class*="st-key-sport_tile_{safe_key}"] div[data-testid="stButton"] > button[kind="primary"] {{
                    background:linear-gradient(105deg,{glow}dd,{glow}99) !important;
                    border:1px solid {glow} !important;
                    color:#fff !important;
                    box-shadow:0 0 14px {glow}99,0 0 30px {glow}55 !important;
                }}
                .sport-missing-image {{
                    height:270px;display:flex;align-items:center;justify-content:center;
                    font-size:90px;color:#aaa;
                }}
                </style>
                """,
                unsafe_allow_html=True,
            )

            if clicked:
                if selected:
                    st.session_state.selected_sports.remove(sport)
                else:
                    st.session_state.selected_sports.append(sport)
                st.rerun()


def render_position_button(option, sport, option_index):
    """Clickable multi-select subcategory card with persistent session state."""
    state_key = f"position_{sport}"
    if state_key not in st.session_state:
        st.session_state[state_key] = []

    selected = option in st.session_state[state_key]
    sport_key = re.sub(r"[^a-z0-9_]+", "_", sport.lower()).strip("_")
    option_key = re.sub(r"[^a-z0-9_]+", "_", option.lower()).strip("_")

    with st.container(key=f"position_option_{sport_key}_{option_index}"):
        clicked = st.button(
            ("✓   " if selected else "") + option,
            key=f"position_button_{sport_key}_{option_index}_{option_key}",
            use_container_width=True,
            type="primary" if selected else "secondary",
        )

    if clicked:
        chosen = list(st.session_state[state_key])
        if selected:
            chosen.remove(option)
        else:
            chosen.append(option)
        st.session_state[state_key] = chosen
        st.rerun()


def render_sport_roles(sport):
    """Render subcategories as multi-select cards in a clean three-column grid."""
    st.caption("Choose every position or discipline that applies to you.")
    options = SPORTS[sport]
    columns_per_row = 3

    for start in range(0, len(options), columns_per_row):
        row_options = options[start:start + columns_per_row]
        cols = st.columns(columns_per_row, gap="medium")
        for offset, (col, option) in enumerate(zip(cols, row_options)):
            with col:
                render_position_button(option, sport, start + offset)


def get_selected_roles(sport):
    return list(st.session_state.get(f"position_{sport}", []))


# =========================================================
# WELCOME
# =========================================================
if st.session_state.page == "welcome":
    show_logo()
    st.markdown(
        '<div class="page-subtitle" style="font-size:19px;">Your personal '
        '<span style="color:#FF681F;font-weight:800;">AI-powered</span> sports development assistant.'
        '<br>Build skills, improve performance and train with purpose.</div>',
        unsafe_allow_html=True,
    )
    left, middle, right = st.columns([1, 1.2, 1])
    with middle:
        if st.button(
    "GET STARTED →",
    use_container_width=True,
    key="welcome_get_started"
):
            go_to("login")
    show_footer()


# =========================================================
# LOGIN
# =========================================================
elif st.session_state.page == "login":
    show_logo()
    st.markdown('<div class="page-heading">LOGIN</div><div class="page-subtitle">WELCOME BACK, ATHLETE</div>', unsafe_allow_html=True)
    _, middle, _ = st.columns([1, 1.15, 1])
    with middle:
        with st.form("login_form"):
            username = st.text_input("Username / ID", placeholder="Enter your username or ID")
            password = st.text_input("Password", type="password", placeholder="Enter your password")
            submitted = st.form_submit_button("LOGIN", use_container_width=True)
        if submitted:
            if not username or not password:
                st.error("Please enter both username and password.")
            else:
                with st.spinner("🔐 Checking your account..."):
                    user = authenticate_user(username, password)
                if user:
                    if not user.get("email_verified", False):
                        with __import__("contextlib").suppress(Exception):
                            pass
                        st.session_state.pending_email = user.get("email", "")
                        st.session_state.page = "verify_email"
                        st.warning("Please verify your email before logging in.")
                        st.rerun()
                    st.session_state.user = user
                    st.session_state.guest_mode = False
                    st.session_state.guest_sports = []
                    profile = get_athlete_profile(user["user_id"])
                    if profile is None or not profile.get("onboarding_completed"):
                        start_onboarding()
                    else:
                        go_to("dashboard")
                else:
                    st.error("Incorrect username or password.")
        st.markdown("---")
        st.markdown(
            '<div style="text-align:center;color:#aaa19b;font-size:12px;margin:4px 0 10px;">'
            'New here? Explore FUEL FORGE without creating an account.</div>',
            unsafe_allow_html=True,
        )
        if st.button("CONTINUE AS GUEST  →", use_container_width=True, key="continue_guest"):
            st.session_state.user = None
            st.session_state.guest_mode = True
            st.session_state.guest_sports = []
            st.session_state.guest_profile = {}
            start_onboarding()
        st.caption("Guest mode is temporary. Your selections and activity won't be saved.")
        if st.button("Can't find your account? — Click here", use_container_width=True):
            go_to("forgot_username")
        if st.button("Don't remember your password? — Click here", use_container_width=True):
            go_to("forgot_password")
        if st.button("Don't have an account? — Create an account", use_container_width=True):
            go_to("signup")
        if st.button("← BACK TO HOME", use_container_width=True):
            go_to("welcome")
    show_footer()


# =========================================================
# SIGNUP
# =========================================================
elif st.session_state.page == "signup":
    show_logo()
    st.markdown('<div class="page-heading">CREATE ACCOUNT</div><div class="page-subtitle">JOIN THE FUEL FORGE COMMUNITY</div>', unsafe_allow_html=True)
    _, middle, _ = st.columns([1, 1.15, 1])
    with middle:
        with st.form("signup_form"):
            username = st.text_input("Choose a username", placeholder="4–20 letters, numbers or underscores")
            email = st.text_input("Email address", placeholder="Enter your email address")
            password = st.text_input("Create password", type="password", placeholder="At least 12 characters")
            confirm_password = st.text_input("Confirm password", type="password", placeholder="Re-enter your password")
            submitted = st.form_submit_button("CREATE MY ACCOUNT", use_container_width=True)
        if submitted:
            if not all([username, email, password, confirm_password]):
                st.error("Please complete all fields.")
            elif password != confirm_password:
                st.error("Passwords do not match.")
            else:
                with st.spinner("⚡ Creating your athlete account..."):
                    success, message = create_account(username, email, password)
                if success:
                    st.session_state.pending_email = email.strip().lower()
                    st.success(message)
                    st.info("Enter the verification code sent to your email.")
                    go_to("verify_email")
                else:
                    st.error(message)
        if st.button("← BACK TO LOGIN", use_container_width=True):
            go_to("login")
    show_footer()


# =========================================================
# EMAIL VERIFICATION
# =========================================================
elif st.session_state.page == "verify_email":
    show_logo()
    st.markdown('<div class="page-heading">VERIFY YOUR EMAIL</div><div class="page-subtitle">CHECK YOUR INBOX FOR YOUR 6-DIGIT CODE</div>', unsafe_allow_html=True)
    _, middle, _ = st.columns([1, 1.15, 1])
    with middle:
        email_value = st.session_state.get("pending_email", "")
        email = st.text_input("Registered Gmail address", value=email_value, key="verify_email_address")
        code_value = st.text_input("6-digit verification code", max_chars=6, key="verify_code")
        if st.button("VERIFY EMAIL", use_container_width=True):
            with st.spinner("✉️ Verifying your email..."):
                success, message = verify_email(email, code_value)
            if success:
                st.success(message)
                st.session_state.pending_email = ""
                st.session_state.account_notice = message
                go_to("login")
            else:
                st.error(message)
        if st.button("RESEND VERIFICATION CODE", use_container_width=True):
            with st.spinner("✉️ Sending your verification code..."):
                success, message = send_verification_code(email)
            if success:
                st.success(message)
            else:
                st.warning(message)
        if st.button("← BACK TO LOGIN", use_container_width=True):
            go_to("login")
    show_footer()


# =========================================================
# ACCOUNT RECOVERY
# =========================================================
elif st.session_state.page in ("forgot_username", "forgot_password"):
    show_logo()
    is_username = st.session_state.page == "forgot_username"
    heading = "FIND YOUR ACCOUNT" if is_username else "RESET PASSWORD"
    st.markdown(f'<div class="page-heading">{heading}</div>', unsafe_allow_html=True)
    _, middle, _ = st.columns([1, 1.15, 1])
    with middle:
        st.write("Enter the email address registered to your account.")
        with st.form("account_recovery_form"):
            recovery_email = st.text_input("Registered Gmail address", placeholder="Enter your email")
            submitted = st.form_submit_button(
                "CONTINUE" if is_username else "REQUEST RESET LINK",
                use_container_width=True,
            )
        if submitted:
            if not recovery_email.strip():
                st.error("Please enter your registered email address.")
            elif is_username:
                with st.spinner("✉️ Sending account details..."):
                    success, message = send_username_recovery(recovery_email.strip())
                if success:
                    st.success(message)
                else:
                    st.error(message)
            else:
                try:
                    app_base_url = st.secrets["APP_BASE_URL"]
                except Exception:
                    app_base_url = ""
                if not app_base_url:
                    st.error("APP_BASE_URL is missing from .streamlit/secrets.toml. Add your app's public URL first.")
                else:
                    success, message = request_password_reset(
                        recovery_email.strip(),
                        app_base_url,
                    )
                    if success:
                        st.success(message)
                    else:
                        st.error(message)
        if st.button("← BACK TO LOGIN", use_container_width=True):
            go_to("login")
    show_footer()


# =========================================================
# RESET PASSWORD
# =========================================================
elif st.session_state.page == "reset_password":
    show_logo()
    st.markdown('<div class="page-heading">CREATE A NEW PASSWORD</div><div class="page-subtitle">CHOOSE A NEW PASSWORD FOR YOUR ACCOUNT</div>', unsafe_allow_html=True)
    _, middle, _ = st.columns([1, 1.15, 1])
    with middle:
        with st.form("reset_password_form"):
            new_password = st.text_input("New password", type="password", placeholder="At least 12 characters")
            confirm_new_password = st.text_input("Confirm new password", type="password")
            submitted = st.form_submit_button("UPDATE PASSWORD", use_container_width=True)
        if submitted:
            if new_password != confirm_new_password:
                st.error("Passwords do not match.")
            else:
                token = st.session_state.get("reset_token", "")
                with st.spinner("🔐 Updating your password..."):
                    success, message = reset_password(token, new_password)
                if success:
                    st.success(message)
                    st.session_state.pop("reset_token", None)
                    try:
                        st.query_params.clear()
                    except Exception:
                        pass
                    if st.button("GO TO LOGIN", use_container_width=True):
                        go_to("login")
                else:
                    st.error(message)
        if st.button("← BACK TO LOGIN", use_container_width=True):
            st.session_state.pop("reset_token", None)
            try:
                st.query_params.clear()
            except Exception:
                pass
            go_to("login")
    show_footer()


# =========================================================
# ATHLETE ONBOARDING
# =========================================================
elif st.session_state.page == "onboarding":
    if not st.session_state.user and not st.session_state.get("guest_mode", False):
        go_to("login")

    st.markdown(
        f'<div class="onboarding-brand"><img src="data:image/png;base64,{logo_base64}" alt="FUEL FORGE"></div>',
        unsafe_allow_html=True,
    )
    st.markdown('<div class="page-heading">ATHLETE ONBOARDING</div><div class="page-subtitle">LET US BUILD YOUR PERSONAL ATHLETE PROFILE</div>', unsafe_allow_html=True)

    sections = [
        "Personal Information", "Physical Profile", "Sports Selection",
        "Training Routine", "Health & Nutrition", "Coaching Preferences",
    ]
    step = st.session_state.onboarding_step
    data = st.session_state.onboarding_data
    st.progress((step + 1) / len(sections))
    st.markdown(f"**SECTION {step + 1} OF {len(sections)}**")
    st.markdown(f'<div class="section-heading">{sections[step]}</div>', unsafe_allow_html=True)

    if step == 0:
        st.markdown('<div class="info-card">', unsafe_allow_html=True)
        full_name = st.text_input(
            "Full Name",
            value=data.get("full_name", ""),
            placeholder="Enter your full name",
            key="personal_full_name",
        )

        default_dob = data.get("date_of_birth", "")
        try:
            parsed_dob = date.fromisoformat(default_dob) if default_dob else date.today() - timedelta(days=365 * 17)
        except (TypeError, ValueError):
            parsed_dob = date.today() - timedelta(days=365 * 17)

        st.markdown("""
        <style>
        div[data-testid="stVerticalBlockBorderWrapper"]:has([class*="st-key-ff_date_dial_dob"]) {
            background: linear-gradient(145deg, rgba(13,29,46,.48), rgba(5,13,24,.34)) !important;
            border: 1px solid rgba(100,177,235,.25) !important;
            border-radius: 18px !important;
            box-shadow: inset 0 1px rgba(255,255,255,.035), 0 10px 26px rgba(0,0,0,.12);
            padding: 12px 16px 8px !important;
        }
        </style>
        """, unsafe_allow_html=True)
        with st.container(key="ff_date_dial_dob", border=True):
            st.markdown("**Date of Birth**")
            month_names = [
                "January", "February", "March", "April", "May", "June",
                "July", "August", "September", "October", "November", "December",
            ]
            dob_cols = st.columns([1, 1.35, 1.5], gap="large")
            with dob_cols[0]:
                dob_day = render_scroll_dial(
                    "DAY", list(range(1, 32)), parsed_dob.day, "dob_day_wheel",
                    display=lambda value: f"{value:02d}",
                )
            with dob_cols[1]:
                dob_month = render_scroll_dial(
                    "MONTH", list(range(1, 13)), parsed_dob.month, "dob_month_wheel",
                    display=lambda value: f"{value:02d} · {month_names[value - 1]}",
                )
            with dob_cols[2]:
                current_year = date.today().year
                year_options = list(range(current_year, 1899, -1))
                saved_year = parsed_dob.year if parsed_dob.year in year_options else current_year - 17
                dob_year = render_scroll_dial(
                    "YEAR", year_options, saved_year, "dob_year_wheel",
                )

            import calendar
            valid_last_day = calendar.monthrange(dob_year, dob_month)[1]
            dob = date(dob_year, dob_month, min(dob_day, valid_last_day))

        gender = render_scroll_dial(
            "GENDER",
            ["Prefer not to say", "Male", "Female", "Other"],
            data.get("gender", "Prefer not to say"),
            "gender_wheel",
        )
        st.markdown('</div>', unsafe_allow_html=True)

        if st.button("SAVE & CONTINUE →", use_container_width=True, key="save_personal_information"):
            if not full_name.strip():
                st.error("Please enter your full name.")
            else:
                data.update({
                    "full_name": full_name.strip(),
                    "date_of_birth": dob.isoformat(),
                    "gender": gender,
                })
                st.session_state.onboarding_step += 1
                st.rerun()

    elif step == 1:
        st.markdown('<div class="info-card">', unsafe_allow_html=True)

        height_values = [round(50 + i * 0.5, 1) for i in range(401)]
        weight_values = [round(10 + i * 0.5, 1) for i in range(581)]
        saved_height = float(data.get("height_cm", 160.0))
        saved_weight = float(data.get("weight_kg", 50.0))
        height_default = min(height_values, key=lambda value: abs(value - saved_height))
        weight_default = min(weight_values, key=lambda value: abs(value - saved_weight))

        height = render_scroll_dial(
            "HEIGHT", height_values, height_default, "profile_height_wheel",
            display=lambda value: f"{value:.1f} cm",
        )
        weight = render_scroll_dial(
            "WEIGHT", weight_values, weight_default, "profile_weight_wheel",
            display=lambda value: f"{value:.1f} kg",
        )

        st.markdown("**Dominance**")
        dominant_options = ["Right", "Both", "Left"]
        dominant_cols = st.columns(2, gap="large")
        with dominant_cols[0]:
            dominant_hand = render_scroll_dial(
                "DOMINANT HAND", dominant_options,
                data.get("dominant_hand", "Right"), "dominant_hand_wheel",
            )
        with dominant_cols[1]:
            dominant_foot = render_scroll_dial(
                "DOMINANT FOOT", dominant_options,
                data.get("dominant_foot", "Right"), "dominant_foot_wheel",
            )

        experience_options = ["Beginner", "Intermediate", "Advanced", "Competitive"]
        experience = render_scroll_dial(
            "SPORTS EXPERIENCE", experience_options,
            data.get("experience_level", "Beginner"), "sports_experience_wheel",
        )
        st.markdown('</div>', unsafe_allow_html=True)

        if st.button("SAVE & CONTINUE →", use_container_width=True, key="save_physical_profile"):
            data.update({
                "height_cm": height,
                "weight_kg": weight,
                "dominant_hand": dominant_hand,
                "dominant_foot": dominant_foot,
                "experience_level": experience,
            })
            st.session_state.onboarding_step += 1
            st.rerun()

    elif step == 2:
        render_sport_picker()
        st.markdown("---")
        if st.button("SAVE SPORTS & CONTINUE →", use_container_width=True):
            if not st.session_state.selected_sports:
                st.error("Select at least one sport to continue.")
            else:
                st.session_state.onboarding_step += 1
                st.rerun()

    elif step == 3:
        selected = st.session_state.selected_sports
        st.markdown(
            '<div class="sport-intro">Choose your positions or disciplines. '
            'Every selected sport has its own selector.</div>',
            unsafe_allow_html=True,
        )

        old_sports = {
            item["sport"]: item.get("roles", [])
            for item in data.get("sports", [])
        }
        for sport in selected:
            state_key = f"position_{sport}"
            if state_key not in st.session_state:
                st.session_state[state_key] = [
                    role for role in old_sports.get(sport, [])
                    if role in SPORTS[sport]
                ]

        for sport in selected:
            st.markdown("---")
            # Use the same metallic transparent PNG artwork as the main sport cards,
            # instead of the small emoji icon in the subcategory heading.
            sport_art = get_sport_image_html(sport)
            st.markdown(
                f"""
                <div class="subcategory-sport-heading">
                    <div class="subcategory-sport-art">{sport_art}</div>
                    <div class="subcategory-sport-title">{html.escape(sport)}</div>
                </div>
                """,
                unsafe_allow_html=True,
            )
            render_sport_roles(sport)
            chosen = get_selected_roles(sport)
            if chosen:
                st.markdown(
                    f'<div class="selection-count">SELECTED: {", ".join(chosen)}</div>',
                    unsafe_allow_html=True,
                )
            else:
                st.warning(f"Choose at least one {sport} position or discipline.")

        st.markdown("---")
        if st.button("SAVE POSITIONS & CONTINUE →", use_container_width=True):
            sports_roles = {sport: get_selected_roles(sport) for sport in selected}
            missing = [sport for sport, roles in sports_roles.items() if not roles]
            if missing:
                st.error("Choose at least one position or discipline for: " + ", ".join(missing))
            else:
                save_sports_and_continue(sports_roles)

    elif step == 4:
        st.info("Share only information relevant to safe training. Avoid unnecessary private medical details. A parent or guardian can help if needed.")
        with st.form("health_nutrition_form"):
            health_notes = st.text_area("Relevant Health Considerations (optional)", value=data.get("health_notes", ""), placeholder="Only share information relevant to training")
            injuries = st.text_area("Current Injuries or Physical Limitations (optional)", value=data.get("injuries", ""), placeholder="Mention any limitations affecting training")
            allergies = st.text_area("Food Allergies or Intolerances (optional)", value=data.get("allergies", ""), placeholder="List relevant allergies or intolerances")
            dietary = st.selectbox(
                "Dietary Preference",
                [
                    "No specific preference",
                    "Vegetarian",
                    "Vegan",
                    "Eggetarian",
                    "Non-vegetarian (any day)",
                    "Non-vegetarian (specific days)",
                    "Other",
                ],
            )
            non_veg_days = []
            if dietary == "Non-vegetarian (specific days)":
                non_veg_days = st.multiselect(
                    "Which days do you eat non-vegetarian food?",
                    ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"],
                    help="Select the days that match your usual preference.",
                )
            submitted = st.form_submit_button("SAVE & CONTINUE →", use_container_width=True)
        if submitted:
            data.update({
                "health_notes": health_notes,
                "injuries": injuries,
                "allergies": allergies,
                "dietary_preferences": (
                    f"{dietary}: {', '.join(non_veg_days)}"
                    if dietary == "Non-vegetarian (specific days)" and non_veg_days
                    else dietary
                ),
            })
            st.session_state.onboarding_step += 1
            st.rerun()

    elif step == 5:
        st.markdown(
            '<div class="finish-hero">'
            '<div class="finish-kicker">FINAL SETUP · YOUR COACHING EXPERIENCE</div>'
            '<div class="finish-title">FORGE YOUR GAME PLAN</div>'
            '<div class="finish-copy">A few final preferences help FUEL FORGE shape a coaching experience '
            'that feels clear, motivating and useful.</div></div>',
            unsafe_allow_html=True,
        )
        with st.form("coaching_preferences_form"):
            st.markdown('<div class="finish-panel">', unsafe_allow_html=True)
            coaching_style = st.selectbox(
                "Preferred Coaching Style",
                ["Motivational", "Detailed & Technical", "Simple & Direct", "Balanced"],
            )
            language = st.selectbox("Preferred Language", ["English", "Hindi", "Hinglish"])
            reminders = st.radio("Training Reminders", ["Enabled", "Disabled"], horizontal=True)
            st.markdown("**WHAT WOULD YOU LIKE FUEL FORGE TO HELP YOU IMPROVE?**")
            st.caption("Choose a performance or wellbeing focus. You can change it later; no target weight or height is required.")
            training_goal = st.selectbox(
                "Primary goal",
                [
                    "Improve sport-specific skills and technique",
                    "Build stamina and endurance",
                    "Develop strength and coordination",
                    "Improve speed, agility and movement",
                    "Improve recovery and consistency",
                    "Build a balanced all-round training routine",
                    "Prepare for an upcoming competition",
                    "General fitness and healthy development",
                ],
                index=(
                    [
                        "Improve sport-specific skills and technique",
                        "Build stamina and endurance",
                        "Develop strength and coordination",
                        "Improve speed, agility and movement",
                        "Improve recovery and consistency",
                        "Build a balanced all-round training routine",
                        "Prepare for an upcoming competition",
                        "General fitness and healthy development",
                    ].index(data.get("training_goal"))
                    if data.get("training_goal") in [
                        "Improve sport-specific skills and technique",
                        "Build stamina and endurance",
                        "Develop strength and coordination",
                        "Improve speed, agility and movement",
                        "Improve recovery and consistency",
                        "Build a balanced all-round training routine",
                        "Prepare for an upcoming competition",
                        "General fitness and healthy development",
                    ] else 0
                ),
            )
            st.markdown(
                '<div class="review-panel"><div class="review-title">YOUR ATHLETE PROFILE</div>'
                '<div class="review-copy">You are setting up coaching for:</div></div>',
                unsafe_allow_html=True,
            )
            st.write("**Selected sports**")
            st.write(" · ".join(st.session_state.selected_sports))
            st.caption("You can update your athlete profile later from the dashboard.")
            st.markdown('</div>', unsafe_allow_html=True)
            submitted = st.form_submit_button("COMPLETE MY ATHLETE PROFILE  →", use_container_width=True)
        if submitted:
            data.update({
                "coaching_style": coaching_style,
                "language": language,
                "training_goal": training_goal,
                "reminders_enabled": 1 if reminders == "Enabled" else 0,
            })
            try:
                complete_onboarding()
            except Exception as exc:
                st.error("Your profile could not be saved. Check the database setup.")
                st.exception(exc)

    if step > 0:
        if st.button("← PREVIOUS SECTION"):
            st.session_state.onboarding_step -= 1
            st.rerun()
    st.caption("Your information is saved locally in your FUEL FORGE database.")
    show_footer()


# =========================================================
# DASHBOARD


# =========================================================
# MAIN DASHBOARD — FUNCTIONAL TRAINING SPACE + COACHING STARTER
# =========================================================
elif st.session_state.page == "dashboard":
    if not st.session_state.get("user") and not st.session_state.get("guest_mode", False):
        go_to("login")
        st.stop()

    is_guest = bool(st.session_state.get("guest_mode", False))
    current_user = st.session_state.get("user") or {}
    user_id = current_user.get("user_id")

    if is_guest:
        profile = st.session_state.get("guest_profile", {}) or {}
        sports_data = profile.get("sports", []) or [
            {"sport": x, "roles": []} for x in st.session_state.get("guest_sports", [])
        ]
    else:
        profile = get_athlete_profile(user_id) or {}
        sports_data = get_athlete_sports(user_id) or []
        if not profile.get("onboarding_completed"):
            start_onboarding()
            st.stop()

    athlete_name = str(profile.get("full_name") or current_user.get("username") or "Guest Athlete")
    selected_sports = [
        str(item.get("sport", "")) if isinstance(item, dict) else str(item)
        for item in sports_data
    ]
    selected_sports = [x for x in selected_sports if x]

    # Guest logs are intentionally session-only; registered athletes use SQLite.
    for _key in ("guest_training_logs", "guest_hydration_logs", "guest_nutrition_logs", "guest_recovery_logs", "guest_weight_logs", "guest_planner_events"):
        if _key not in st.session_state:
            st.session_state[_key] = []

    def _read_logs(kind):
        if is_guest:
            return list(st.session_state.get(f"guest_{kind}_logs", []))
        if kind == "training":
            return get_training_history(user_id)
        if kind == "hydration":
            return get_hydration_logs(user_id)
        if kind == "nutrition":
            return get_nutrition_logs(user_id)
        if kind == "recovery":
            return get_recovery_logs(user_id)
        if kind == "weight":
            return get_weight_logs(user_id)
        return []

    def _save_log(kind, row):
        if is_guest:
            saved_row = dict(row)
            if kind in {"hydration", "nutrition"} and not saved_row.get("logged_at"):
                saved_row["logged_at"] = datetime.now(timezone.utc).isoformat(sep=" ", timespec="seconds")
            st.session_state[f"guest_{kind}_logs"].append(saved_row)
            if kind == "weight":
                guest_profile = dict(st.session_state.get("guest_profile", {}) or {})
                guest_profile["weight_kg"] = float(row["weight_kg"])
                st.session_state.guest_profile = guest_profile
            return
        if kind == "training":
            add_training_log(user_id, row["sport"], row["session_date"], row["duration_minutes"], row.get("session_type"), row.get("notes"))
        elif kind == "hydration":
            add_hydration_log(user_id, row["amount_ml"], row.get("beverage", "Water"), row["log_date"], row.get("notes"))
        elif kind == "nutrition":
            add_nutrition_log(
                user_id, row["food_name"], row.get("meal_type"),
                calories_kcal=row.get("calories_kcal"),
                protein_g=row.get("protein_g"),
                carbohydrates_g=row.get("carbohydrates_g"),
                fats_g=row.get("fats_g"),
                log_date=row["log_date"], notes=row.get("notes")
            )
        elif kind == "recovery":
            add_recovery_log(user_id, row.get("sleep_minutes"), row.get("sleep_quality"), row.get("energy_level"), row.get("soreness_level"), row.get("stress_level"), None, row["log_date"], row.get("notes"))
        elif kind == "weight":
            add_weight_log(user_id, row["weight_kg"], row.get("log_date"), row.get("notes"))

    def _get_hydration_goal():
        if is_guest:
            value = st.session_state.get("guest_hydration_goal_ml")
            return int(value) if value else None
        return get_hydration_goal(user_id)

    def _set_hydration_goal(target_ml):
        target = int(target_ml)
        if is_guest:
            st.session_state.guest_hydration_goal_ml = target
        else:
            set_hydration_goal(user_id, target)
        return target

    def _read_events(start_date=None, end_date=None):
        if is_guest:
            rows = list(st.session_state.get("guest_planner_events", []))
            return [r for r in rows if (not start_date or r.get("event_date", "") >= str(start_date)) and (not end_date or r.get("event_date", "") <= str(end_date))]
        return get_planner_events(user_id, start_date, end_date)

    def _delete_records(kind, record_ids):
        """Delete only explicitly selected records belonging to the signed-in athlete."""
        ids = [int(x) for x in record_ids if str(x).isdigit()]
        if not ids:
            return 0
        if is_guest:
            key = {
                "training": "guest_training_logs", "hydration": "guest_hydration_logs",
                "nutrition": "guest_nutrition_logs", "recovery": "guest_recovery_logs",
                "weight": "guest_weight_logs", "events": "guest_planner_events",
            }.get(kind)
            if not key:
                return 0
            rows = list(st.session_state.get(key, []))
            # Guest rows are addressed by their current zero-based positions.
            remove_positions = set(ids)
            st.session_state[key] = [row for idx, row in enumerate(rows) if idx not in remove_positions]
            return len(rows) - len(st.session_state[key])
        table_map = {
            "training": ("training_history", "training_id"),
            "hydration": ("hydration_logs", "hydration_id"),
            "nutrition": ("nutrition_logs", "nutrition_id"),
            "recovery": ("recovery_logs", "recovery_id"),
            "weight": ("weight_logs", "weight_id"),
            "events": ("planner_events", "event_id"),
        }
        if kind not in table_map:
            return 0
        table, id_col = table_map[kind]
        placeholders = ",".join("?" for _ in ids)
        with sqlite3.connect(DB_PATH, timeout=20) as conn:
            cur = conn.execute(
                f"DELETE FROM {table} WHERE user_id = ? AND {id_col} IN ({placeholders})",
                [user_id, *ids],
            )
            return max(0, int(cur.rowcount or 0))

    def _render_delete_entries(kind, heading, rows, id_field, date_field, label_field):
        """Small per-module delete manager with explicit selection and confirmation."""
        if not rows:
            return
        with st.expander("🗑️ DELETE ENTRIES · " + heading, expanded=False):
            st.caption("Select only the records you want to remove. Deletion is permanent.")
            options = {}
            for idx, row in enumerate(rows):
                rid = row.get(id_field, idx) if isinstance(row, dict) else idx
                day = str(row.get(date_field, "Date not recorded"))[:10]
                label = str(row.get(label_field, heading))[:70]
                options[f"{day} · {label} · #{rid}"] = int(rid if not is_guest else idx)
            chosen = st.multiselect(
                "Choose entries to delete",
                list(options.keys()),
                key=f"delete_select_{kind}_{view}",
            )
            confirm = st.checkbox(
                "I understand these selected entries will be permanently deleted",
                key=f"delete_confirm_{kind}_{view}",
            )
            if st.button(
                f"DELETE SELECTED {heading.upper()}",
                key=f"delete_button_{kind}_{view}",
                type="secondary",
                disabled=(not chosen or not confirm),
            ):
                removed = _delete_records(kind, [options[x] for x in chosen])
                st.success(f"Deleted {removed} {heading.lower()} entr{'y' if removed == 1 else 'ies'}.")
                st.rerun()

    def _save_event(row):
        clean = {
            "event_type": str(row.get("event_type", "special")),
            "title": str(row.get("title", "Planned event")).strip()[:120],
            "description": str(row.get("description", "") or "")[:1200],
            "event_date": str(row.get("event_date", date.today().isoformat())),
            "start_time": str(row.get("start_time", "17:00"))[:5],
            "duration_minutes": row.get("duration_minutes"),
            "source": str(row.get("source", "user")),
            "plan_group_id": row.get("plan_group_id"),
        }
        if is_guest:
            rows = st.session_state.setdefault("guest_planner_events", [])
            next_id = max([int(x.get("event_id", 0)) for x in rows] + [0]) + 1
            clean.update({"event_id": next_id, "user_id": None, "status": "planned", "actual_notes": ""})
            rows.append(clean)
            return next_id
        event_id = add_planner_event(user_id, **clean)
        if clean["event_type"] == "goal":
            add_athlete_goal(user_id, clean["title"], clean["description"], clean["event_date"])
        return event_id

    def _update_event(event_id, **fields):
        if is_guest:
            for row in st.session_state.get("guest_planner_events", []):
                if int(row.get("event_id", -1)) == int(event_id):
                    row.update(fields)
                    return True
            return False
        return update_planner_event(user_id, event_id, **fields)

    def _gemini_request(contents):
        from google import genai
        api_key = st.secrets.get("GEMINI_API_KEY", "")
        model_name = st.secrets.get("GEMINI_MODEL", "gemini-3.5-flash-lite")
        if not api_key:
            raise RuntimeError("GEMINI_API_KEY is missing from .streamlit/secrets.toml.")
        client = genai.Client(api_key=api_key)
        response = client.models.generate_content(model=model_name, contents=contents)
        return (response.text or "").strip()

    def _extract_json_payload(raw_text):
        text_value = str(raw_text or "").strip()
        try:
            return json.loads(text_value)
        except json.JSONDecodeError:
            match = re.search(r"\{[\s\S]*\}", text_value)
            if match:
                try:
                    return json.loads(match.group(0))
                except json.JSONDecodeError:
                    return None
        return None

    def _validate_event_rows(rows, allowed_types=None):
        allowed = set(allowed_types or {"workout", "meal", "hydration", "competition", "goal", "special", "recovery", "rest"})
        cleaned = []
        today = date.today()
        for raw in rows[:100]:
            if not isinstance(raw, dict):
                continue
            title = str(raw.get("title", "")).strip()[:120]
            kind = str(raw.get("event_type", "special"))
            day_text = str(raw.get("event_date", ""))[:10]
            try:
                parsed_day = date.fromisoformat(day_text)
            except ValueError:
                continue
            if not title or kind not in allowed or parsed_day < today - timedelta(days=1) or parsed_day > today + timedelta(days=365):
                continue
            start_time = str(raw.get("start_time", "17:00"))[:5]
            if not re.fullmatch(r"([01]\d|2[0-3]):[0-5]\d", start_time):
                start_time = "17:00"
            duration = raw.get("duration_minutes")
            try:
                duration = int(duration) if duration is not None else None
            except (TypeError, ValueError):
                duration = None
            if duration is not None:
                duration = max(10, min(240, duration))
            cleaned.append({
                "event_type": kind, "title": title,
                "description": str(raw.get("description", "") or "")[:1200],
                "event_date": day_text, "start_time": start_time,
                "duration_minutes": duration, "source": "ai",
            })
        return cleaned

    def _commit_pending_plan(plan):
        group_id = uuid.uuid4().hex[:12]
        if plan.get("replace_future"):
            replace_types = set(plan.get("replace_types", ["workout", "meal", "hydration", "recovery", "rest"]))
            from_day = str(plan.get("replace_from", date.today().isoformat()))
            until_day = str(plan.get("replace_until", date.today().isoformat()))
            for old_event in _read_events(from_day, until_day):
                if old_event.get("status") == "planned" and old_event.get("source") == "ai" and old_event.get("event_type") in replace_types:
                    _update_event(old_event["event_id"], status="rescheduled")
        saved = 0
        for event in plan.get("events", []):
            event = dict(event)
            event["plan_group_id"] = group_id
            _save_event(event)
            saved += 1
        return saved

    nav_items = [
        ("Home", "home"), ("AI Coaching", "ai_coaching"),
        ("Training Planner", "training_planner"), ("Exercise & Training", "exercise"), ("Performance", "performance"),
        ("Recovery & Readiness", "recovery"), ("Hydration", "hydration"),
        ("Nutrition", "nutrition"), ("Calendar & Events", "calendar"), ("My Athlete Profile", "athlete_profile"),
    ]
    if "dashboard_view" not in st.session_state:
        st.session_state.dashboard_view = "home"
    valid_views = {v for _, v in nav_items} | {"completion", "performance_nutrition", "performance_hydration", "performance_physicality", "performance_training"}
    if st.session_state.dashboard_view not in valid_views:
        st.session_state.dashboard_view = "home"

    with st.sidebar:
        st.markdown(
            f'<div class="ff-side-brand"><img src="data:image/png;base64,{logo_base64}">'
            '<div><b>FUEL FORGE</b><small>TRAIN SMARTER · PLAY STRONGER</small></div></div>',
            unsafe_allow_html=True,
        )
        st.markdown('<div class="ff-side-label">YOUR WORKSPACE</div>', unsafe_allow_html=True)
        for label, target in nav_items:
            if st.button(label, key=f"dashboard_nav_{target}", use_container_width=True,
                         type="primary" if st.session_state.dashboard_view == target else "secondary"):
                st.session_state.dashboard_view = target
                st.rerun()
        st.markdown('<div class="ff-side-bottom"></div>', unsafe_allow_html=True)
        st.caption("GUEST SESSION · NOT SAVED" if is_guest else f"SIGNED IN · {current_user.get('username','ATHLETE')}")
        if st.button("EXIT GUEST" if is_guest else "LOG OUT", key="dashboard_logout", use_container_width=True):
            st.session_state.user = None
            st.session_state.guest_mode = False
            st.session_state.guest_profile = {}
            st.session_state.guest_sports = []
            for key in ("guest_training_logs", "guest_hydration_logs", "guest_nutrition_logs", "guest_recovery_logs", "guest_weight_logs", "guest_planner_events"):
                st.session_state.pop(key, None)
            st.session_state.pop("dashboard_view", None)
            go_to("welcome")

    top_left, top_right = st.columns([1.5, 1])
    with top_left:
        st.markdown('<div class="ff-top-context"><span>FUEL FORGE</span><i>/</i><b>ATHLETE WORKSPACE</b></div>', unsafe_allow_html=True)
    with top_right:
        initials = "".join(part[0] for part in athlete_name.split()[:2]).upper() or "A"
        st.markdown(f'<div class="ff-top-user"><div class="ff-avatar">{html.escape(initials)}</div><div><b>{html.escape(athlete_name)}</b><small>{"GUEST ATHLETE" if is_guest else "ATHLETE PROFILE"}</small></div></div>', unsafe_allow_html=True)

    view = st.session_state.dashboard_view

    if view == "home" and st.session_state.pop("ff_show_plan_welcome", False):
        st.markdown(
            '<div style="padding:20px 22px;margin:0 0 18px;border-radius:18px;'
            'border:1px solid rgba(255,155,72,.4);background:linear-gradient(120deg,rgba(54,30,14,.8),rgba(9,24,39,.92))">'
            '<div style="font-size:11px;letter-spacing:2px;color:#ffb477;font-weight:900">YOUR ATHLETE PROFILE IS READY</div>'
            '<div style="font-size:22px;font-weight:950;color:#fff;margin:7px 0">Let’s build your game plan.</div>'
            '<div style="font-size:13px;color:#d3dfeb">Your profile and selected sports are saved. FUEL FORGE AI can now review your goal, routine, training, food preferences and recovery before preparing your plan.</div>'
            '</div>',
            unsafe_allow_html=True,
        )
        if st.button("✦ BUILD MY PERSONAL GAME PLAN WITH AI", key="ff_first_game_plan", use_container_width=True):
            st.session_state.dashboard_view = "ai_coaching"
            st.session_state.ff_ai_pending_prompt = (
                "Review my saved athlete profile, selected sports and primary goal. "
                "Ask only the next essential question if needed, then prepare a coordinated, age-appropriate plan. "
                "Show me where the hydration tracking goal belongs (Hydration), food and meal schedule belongs (Nutrition), "
                "workout belongs (Exercise & Training), approved reminders belong (Calendar & Events), "
                "and progress reports belong (Performance). Do not set target weight or target height."
            )
            st.rerun()

    # GLOBAL NEXT-UP STRIP: show the next planned meal, hydration, training,
    # recovery or user-created event at the top of every dashboard section.
    if profile.get("reminders_enabled", 1):
        try:
            _now_local = datetime.now()
            _today_iso = date.today().isoformat()
            _upcoming = _read_events(_today_iso, (_now_local.date() + timedelta(days=2)).isoformat())
            _upcoming = [
                event for event in _upcoming
                if event.get("status", "planned") == "planned"
                and (str(event.get("event_date", "")) > _today_iso
                     or str(event.get("start_time", "23:59")) >= _now_local.strftime("%H:%M"))
            ]
            _upcoming.sort(key=lambda event: (
                str(event.get("event_date", "")),
                str(event.get("start_time", "23:59")),
            ))
            if _upcoming:
                _next = _upcoming[0]
                _event_type = str(_next.get("event_type", "event")).replace("_", " ").title()
                st.markdown(
                    f'<div style="margin:0 0 16px;padding:13px 18px;border-radius:15px;'
                    f'border:1px solid rgba(255,157,75,.38);'
                    f'background:linear-gradient(100deg,rgba(44,27,16,.88),rgba(9,24,39,.92));'
                    f'display:flex;gap:12px;align-items:center;flex-wrap:wrap">'
                    f'<div style="font-size:11px;letter-spacing:1.8px;font-weight:900;color:#ffb16d">UP NEXT · {_event_type.upper()}</div>'
                    f'<div style="font-size:15px;font-weight:850;color:#f4f8ff">{html.escape(str(_next.get("title","Your next activity")))}</div>'
                    f'<div style="font-size:12px;color:#c3d0de">{html.escape(str(_next.get("event_date","")))} · {html.escape(str(_next.get("start_time","")))}</div>'
                    f'<div style="font-size:12px;color:#d7e2ed;flex-basis:100%">{html.escape(str(_next.get("description","")))}</div>'
                    f'</div>',
                    unsafe_allow_html=True,
                )
        except Exception:
            # Notifications must never block access to the athlete workspace.
            pass

    # Per-module visual identity: reuse the project's transparent module artwork
    # as a subtle, low-opacity background watermark, with a distinct colour atmosphere.
    module_visuals = {
        "home": ("fuel_forge_background.png", "255,112,42", "#090909", "#1b100b"),
        "ai_coaching": ("AI background.png", "0,125,255", "#080b10", "#17100d"),
        "training_planner": ("trainingplannner.png", "235,153,78", "#0b0c10", "#17120d"),
        "exercise": ("exercise_chrome.png", "105,185,235", "#080d13", "#101e2b"),
        "performance": ("performance.png", "105,160,235", "#080b12", "#101725"),
        "recovery": ("recoveryandreadiness.png", "105,190,165", "#07100f", "#10201c"),
        "hydration": ("water_drop_silver.png", "75,175,235", "#06111d", "#0b2740"),
        "nutrition": ("nutrition.png", "190,150,95", "#100d09", "#21170d"),
        "calendar": ("calendarsandevent.png", "100,160,220", "#080d16", "#101c2b"),
        "completion": ("performance.png", "100,190,150", "#07110e", "#10231c"),
        "athlete_profile": ("fuel_forge_background.png", "255,112,42", "#090909", "#1b100b"),
    }
    visual_file, visual_rgb, visual_base, visual_glow = module_visuals.get(
        view, module_visuals["home"]
    )
    visual_path = ASSETS / visual_file
    visual_data = base64.b64encode(visual_path.read_bytes()).decode("utf-8") if visual_path.exists() else ""
    visual_layer = (
        f'url("data:image/png;base64,{visual_data}")' if visual_data else "none"
    )
    # AI Coaching uses the dedicated AI background artwork, darkened heavily
    # so the page stays near-black and all chat text remains readable.
    if view == "ai_coaching":
        ai_background_path = ASSETS / "AI background.png"
        if ai_background_path.exists():
            ai_background_data = base64.b64encode(ai_background_path.read_bytes()).decode("utf-8")
            visual_layer = f'url("data:image/png;base64,{ai_background_data}")'
        else:
            visual_layer = "none"
        visual_base = "#000000"
        visual_glow = "#000000"
        visual_rgb = "0,125,255"
    st.markdown(f"""<style>
    /* Each workspace mode gets its own calm, premium visual atmosphere. */
    /* Keep the authenticated Arena background persistent across every dashboard module.
       Module-specific accent colours still apply to cards and headings, not the global background. */
    .stApp {{
        background:
            radial-gradient(ellipse at 82% 18%,rgba({visual_rgb},.08),transparent 38%),
            linear-gradient(135deg,rgba(5,12,22,.32) 0%,rgba(7,15,27,.42) 100%) !important;
    }}
    .ff-page-heading {{
        position:relative; overflow:hidden;
        border-color:rgba({visual_rgb},.36) !important;
        background:radial-gradient(ellipse at 88% 10%,rgba({visual_rgb},.20),transparent 43%),
                   linear-gradient(120deg,rgba(22,24,27,.94),rgba(8,9,11,.94)) !important;
        box-shadow:0 16px 42px rgba(0,0,0,.34),0 0 28px rgba({visual_rgb},.07) !important;
    }}
    .ff-page-heading:after {{
        content:""; position:absolute; width:190px; height:190px; right:-65px; bottom:-105px;
        border:1px solid rgba({visual_rgb},.24); border-radius:50%;
        box-shadow:0 0 0 18px rgba({visual_rgb},.035),0 0 0 38px rgba({visual_rgb},.025);
        pointer-events:none;
    }}
    .ff-page-heading h1 {{
        color:#168cff !important; font-size:clamp(34px,4.4vw,52px) !important;
        line-height:1.04 !important; letter-spacing:.2px !important;
        text-shadow:0 0 12px rgba(22,140,255,.30),0 0 28px rgba(22,140,255,.16) !important;
        text-align:left !important;
    }}
    .ff-page-heading span {{ color:#83c5ff !important; }}
    .ff-page-heading p {{ text-align:left !important; max-width:850px; color:#c0cad8 !important; font-size:14px !important; }}
    .ff-page-heading {{ text-align:left !important; padding:25px 28px !important; }}
    .ff-water-panel {{
        border:1px solid rgba(88,177,255,.28); border-radius:22px; padding:20px 22px;
        background:linear-gradient(145deg,rgba(8,26,43,.88),rgba(5,12,22,.90));
        box-shadow:0 12px 32px rgba(0,0,0,.24),inset 0 1px rgba(255,255,255,.04);
        backdrop-filter:blur(12px);
    }}
    .ff-water-pie-panel {{margin:12px 0 24px;padding:18px 22px;border:1px solid rgba(76,166,235,.24);border-radius:22px;background:linear-gradient(135deg,rgba(12,28,43,.72),rgba(8,15,24,.82));box-shadow:0 12px 34px rgba(0,0,0,.20),inset 0 1px 0 rgba(255,255,255,.035)}}
.ff-water-pie-legend {{display:flex;justify-content:center;gap:26px;flex-wrap:wrap;color:#c8d8e8;font-size:13px;margin-top:2px}}
.ff-water-pie-legend span {{display:flex;align-items:center;gap:8px}}
.ff-water-pie-legend i {{display:inline-block;width:10px;height:10px;border-radius:50%}}
.ff-pie-blue {{background:#32baff;box-shadow:0 0 12px rgba(50,186,255,.75)}}
.ff-pie-grey {{background:#778491}}
.ff-water-hero {{display:grid;grid-template-columns:minmax(170px,.72fr) minmax(0,1.6fr);gap:20px;align-items:center;border:1px solid rgba(88,177,255,.30);border-radius:24px;padding:22px 24px;background:radial-gradient(ellipse at 12% 10%,rgba(40,143,225,.14),transparent 42%),linear-gradient(145deg,rgba(8,26,43,.88),rgba(5,12,22,.93));box-shadow:0 14px 38px rgba(0,0,0,.28),inset 0 1px rgba(255,255,255,.05);backdrop-filter:blur(14px);}}
    .ff-water-art {{display:flex;flex-direction:column;align-items:center;justify-content:center;min-height:230px;}}
    .ff-water-art img {{width:min(100%,230px);height:230px;object-fit:contain;filter:drop-shadow(0 0 25px rgba(77,175,255,.20));}}
    .ff-water-stat-grid {{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:12px;}}
    .ff-water-stat {{padding:15px 16px;border:1px solid rgba(117,190,245,.17);border-radius:16px;background:rgba(3,13,24,.52);}}
    .ff-water-progress-track {{height:13px;border-radius:20px;overflow:hidden;background:rgba(150,190,220,.16);border:1px solid rgba(150,200,240,.13);margin:13px 0 8px;}}
    .ff-water-progress-fill {{height:100%;border-radius:20px;background:linear-gradient(90deg,#168cff,#6edbff);box-shadow:0 0 16px rgba(35,150,255,.55);}}
    [class*="st-key-hydration_quick_"] div[data-testid="stButton"]>button {{background:linear-gradient(145deg,rgba(20,62,96,.94),rgba(8,26,44,.98)) !important;color:#e4f4ff !important;border:1px solid rgba(91,183,255,.32) !important;border-radius:13px !important;min-height:48px !important;font-weight:850 !important;}}
    [class*="st-key-hydration_quick_"] div[data-testid="stButton"]>button:hover {{border-color:#65bdff !important;box-shadow:0 0 18px rgba(36,151,255,.24) !important;transform:translateY(-2px) !important;}}
    @media(max-width:760px) {{.ff-water-hero {{grid-template-columns:1fr;padding:17px;}} .ff-water-art {{min-height:150px;}} .ff-water-art img {{height:160px;width:160px;}} .ff-water-stat-grid {{gap:8px;}}}}
    .ff-water-label {{color:#9fcdf5;font-size:10px;font-weight:900;letter-spacing:1.8px;text-transform:uppercase;}}
    .ff-water-value {{color:#f1f8ff;font-size:clamp(27px,3vw,38px);font-weight:950;line-height:1.15;margin-top:5px;}}
    .ff-water-copy {{color:#a9bdd1;font-size:12px;line-height:1.55;margin-top:5px;}}
    .ff-water-quick button {{background:linear-gradient(145deg,rgba(20,62,96,.94),rgba(8,26,44,.98)) !important;color:#e4f4ff !important;border:1px solid rgba(91,183,255,.32) !important;border-radius:13px !important;min-height:48px !important;}}
    .ff-water-quick button:hover {{border-color:#65bdff !important;box-shadow:0 0 18px rgba(36,151,255,.24) !important;}}
    .ff-water-progress [data-testid="stProgressBar"] > div > div {{background:linear-gradient(90deg,#168cff,#6edbff) !important;box-shadow:0 0 14px rgba(35,150,255,.45) !important;}}
    .ff-water-mini {{color:#9bc9ed;font-size:11px;letter-spacing:.3px;}}
    .ff-water-section {{font-size:17px;font-weight:900;color:#d9edff;letter-spacing:.4px;margin:10px 0 5px;}}
    /* Cleaner chat workspace: quieter canvas, distinct athlete/assistant bubbles. */
    div[data-testid="stChatMessage"] {{
        border:1px solid rgba(220,225,235,.10) !important;
        border-radius:17px !important; padding:15px 18px !important;
        margin:10px 0 !important;
        background:linear-gradient(135deg,rgba(23,26,31,.88),rgba(11,13,17,.86)) !important;
        box-shadow:0 10px 28px rgba(0,0,0,.20) !important;
        backdrop-filter:blur(10px);
    }}
    div[data-testid="stChatMessage"]:has([data-testid="chatAvatarIcon-user"]) {{
        border-color:rgba(255,145,75,.24) !important;
        background:linear-gradient(120deg,rgba(54,34,25,.78),rgba(17,17,18,.88)) !important;
    }}
    div[data-testid="stChatInput"] {{
        border:1px solid rgba(180,180,180,.20) !important;
        border-radius:17px !important;
        background:rgba(13,15,18,.94) !important;
        box-shadow:0 12px 34px rgba(0,0,0,.36) !important;
        backdrop-filter:blur(14px);
    }}
    div[data-testid="stChatInput"] textarea {{
        color:#f5f5f5 !important; font-size:15px !important;
    }}
    div[data-testid="stChatInput"] textarea:focus {{ box-shadow:none !important; }}
    div[data-testid="stChatInput"] button {{
        border-radius:11px !important; background:#333333 !important;
    }}
    div[data-testid="stAlert"] {{ border-radius:14px !important; }}
    </style>""", unsafe_allow_html=True)

    if view == "home":
        st.markdown(
            '<div style="padding:20px 22px;margin:4px 0 20px;border-radius:20px;'
            'border:1px solid rgba(100,177,235,.28);'
            'background:linear-gradient(135deg,rgba(13,37,59,.92),rgba(8,16,29,.94))">'
            '<div style="font-size:11px;letter-spacing:2px;color:#86cfff;font-weight:900">YOUR FUEL FORGE GAME PLAN</div>'
            '<div style="font-size:23px;font-weight:950;color:#f3f8ff;margin:7px 0">One plan. Every part connected.</div>'
            '<div style="color:#c4d3e1;font-size:13px;line-height:1.7">'
            '<b>AI Coaching</b> — discuss goals and ask AI to build or adjust your plan. &nbsp; '
            '<b>Hydration</b> — see your selected daily water-tracking goal and log drinks. &nbsp; '
            '<b>Nutrition</b> — see what to eat, when to eat and log meals. &nbsp; '
            '<b>Exercise & Training</b> — follow your active workout step by step. &nbsp; '
            '<b>Calendar & Events</b> — see your approved schedule. &nbsp; '
            '<b>Performance</b> — review saved progress and trends.'
            '</div></div>',
            unsafe_allow_html=True,
        )
        st.markdown(
            '<div class="dashboard-hero ff-hero"><div class="dashboard-eyebrow">YOUR PERFORMANCE JOURNEY STARTS HERE</div>'
            f'<div class="dashboard-welcome">WELCOME BACK, {html.escape(athlete_name).upper()}.</div>'
            '<div class="dashboard-subcopy">Train with purpose. Understand your progress. Build consistency one session at a time.</div>'
            '<div class="ff-hero-foot"><span>TRAIN SMARTER</span><span>PLAY STRONGER</span><span>FORGE YOUR POTENTIAL</span></div></div>', unsafe_allow_html=True)
        k1, k2, k3 = st.columns(3)
        with k1:
            st.markdown(f'<div class="dashboard-kpi"><div class="dashboard-kpi-label">SPORTS SELECTED</div><div class="dashboard-kpi-value">{len(selected_sports)}</div><div class="dashboard-kpi-note">Your chosen disciplines</div></div>', unsafe_allow_html=True)
        with k2:
            st.markdown(f'<div class="dashboard-kpi"><div class="dashboard-kpi-label">PROFILE STATUS</div><div class="dashboard-kpi-value">{"GUEST" if is_guest else "ACTIVE"}</div><div class="dashboard-kpi-note">Athlete workspace</div></div>', unsafe_allow_html=True)
        with k3:
            st.markdown('<div class="dashboard-kpi"><div class="dashboard-kpi-label">YOUR FOCUS</div><div class="dashboard-kpi-value">CONSISTENCY</div><div class="dashboard-kpi-note">Small steps add up</div></div>', unsafe_allow_html=True)
        st.markdown('<div class="dashboard-section-head"><div class="dashboard-section-title">YOUR TRAINING SPACE</div><div class="dashboard-section-note">SELECT A MODULE TO CONTINUE</div></div>', unsafe_allow_html=True)
        features = [
            ("AI Coaching", "ai_coaching", "Get supportive, data-aware guidance based on your profile and recorded activity.", "AI.png"),
            ("Training Planner", "training_planner", "Record training sessions and organise your sporting routine.", "trainingplannner.png"),
            ("Exercise & Training", "exercise", "Explore the exercise library, technique guidance, target areas, difficulty levels and sport-specific training recommendations.", "exercise_chrome.png"),
            ("Performance", "performance", "Review your recorded training and wellness trends.", "performance.png"),
            ("Recovery & Readiness", "recovery", "Track sleep, energy and how ready you feel for activity.", "recoveryandreadiness.png"),
            ("Hydration", "hydration", "Keep a simple record of your daily fluid intake.", "hydration.png"),
            ("Nutrition", "nutrition", "Plan meals and record the food you actually eat.", "nutrition.png"),
            ("Calendar & Events", "calendar", "See workouts, meals, competitions, goals and special events.", "calendarsandevents.png"),
        ]
        for row_start in range(0, len(features), 2):
            cols = st.columns(2, gap="large")
            for col, (title, target, description, image_name) in zip(cols, features[row_start:row_start+2]):
                with col:
                    image_path = ASSETS / image_name
                    if not image_path.exists() and target == "exercise":
                        for alternate_name in ("EXERSISE.png", "EXERCISE.png", "exercise.png"):
                            candidate = ASSETS / alternate_name
                            if candidate.exists():
                                image_path = candidate
                                break
                    bg = ""
                    if image_path.exists():
                        image_data = base64.b64encode(image_path.read_bytes()).decode("utf-8")
                        bg = f'url("data:image/png;base64,{image_data}")'
                    st.markdown(f"""<style>
                    .st-key-open_dashboard_{target} button {{
                      min-height:190px !important; height:190px !important; width:100% !important;
                      white-space:normal !important; text-align:left !important;
                      justify-content:flex-start !important; align-items:flex-start !important;
                      padding:24px 48% 22px 22px !important; line-height:1.45 !important;
                      font-size:13px !important; font-weight:500 !important; color:#c9c9c9 !important;
                      border:1px solid rgba(205,205,205,.25) !important; border-radius:19px !important;
                      background:linear-gradient(90deg,rgba(17,17,18,.98) 0%,rgba(17,17,18,.88) 48%,rgba(17,17,18,.10) 100%),{bg} !important;
                      /* Metallic artwork stays visible on the right; keep the card dark, not orange. */
                      background-size:cover,auto 66% !important; background-position:center,right 5% center !important;
                      background-repeat:no-repeat !important; box-shadow:0 9px 25px rgba(0,0,0,.30) !important;
                      transition:all .24s ease !important;
                    }}
                    .st-key-open_dashboard_{target} button p {{
                      white-space:normal !important; text-align:left !important;
                      margin:0 !important; padding:0 !important;
                    }}
                    /* Keep the heading on its own line; put the explanation below it. */
                    .st-key-open_dashboard_{target} button p {{
                      color:#c5c9cf !important; font-size:13px !important;
                      line-height:1.55 !important; font-weight:500 !important;
                      margin:0 !important; white-space:normal !important;
                    }}
                    .st-key-open_dashboard_{target} button p strong {{
                      display:block !important; width:100% !important;
                      color:#38aaff !important; font-size:clamp(16px,1.25vw,20px) !important;
                      line-height:1.15 !important; font-weight:950 !important;
                      letter-spacing:.55px !important; margin:0 0 10px 0 !important;
                      text-shadow:0 0 12px rgba(42,157,255,.38) !important;
                    }}
                    .st-key-open_dashboard_{target} button:hover {{transform:translateY(-4px) !important;border-color:rgba(255,139,72,.85) !important;box-shadow:0 0 24px rgba(255,105,35,.24) !important;}}
                    @media(max-width:760px) {{
                      .st-key-open_dashboard_{target} button {{
                        min-height:184px !important; height:184px !important;
                        padding:20px 42% 18px 18px !important;
                        background-size:cover,auto 60% !important;
                      }}
                      .st-key-open_dashboard_{target} button p:first-child {{font-size:17px !important;}}
                      .st-key-open_dashboard_{target} button p:nth-child(2) {{font-size:12px !important;}}
                    }}
                    </style>""", unsafe_allow_html=True)
                    # Bold title is styled as a block so the explanation always sits below it.
                    label = f"**{title.upper()}**  \n{description}"
                    if st.button(label, key=f"open_dashboard_{target}", use_container_width=True):
                        st.session_state.dashboard_view = target
                        st.rerun()
        st.markdown('<div class="dashboard-section-head"><div class="dashboard-section-title">YOUR SPORTS</div></div>', unsafe_allow_html=True)
        if selected_sports:
            st.markdown('<div class="dashboard-profile-panel">' + ' &nbsp; · &nbsp; '.join(html.escape(x) for x in selected_sports) + '</div>', unsafe_allow_html=True)
        else:
            st.markdown('<div class="dashboard-empty">No sports listed yet. Rebuild your athlete profile to add sports.</div>', unsafe_allow_html=True)

    elif view == "athlete_profile":
        st.markdown('<div class="ff-page-heading"><span>YOUR DETAILS</span><h1>ATHLETE PROFILE</h1><p>Your saved athlete information and selected sports.</p></div>', unsafe_allow_html=True)
        profile_rows = [("Full name", profile.get("full_name", athlete_name)), ("Date of birth", profile.get("date_of_birth", "Not provided")), ("Gender", profile.get("gender", "Not provided")), ("Height", f'{profile.get("height_cm")} cm' if profile.get("height_cm") else "Not provided"), ("Weight", f'{profile.get("weight_kg")} kg' if profile.get("weight_kg") else "Not provided"), ("Experience", profile.get("experience_level", "Not provided")), ("Dominant hand", profile.get("dominant_hand", "Not provided")), ("Dominant foot", profile.get("dominant_foot", "Not provided"))]
        st.markdown('<div class="dashboard-profile-panel">', unsafe_allow_html=True)
        for label, value in profile_rows:
            st.markdown(f'<div class="dashboard-profile-row"><span>{html.escape(str(label))}</span><strong>{html.escape(str(value))}</strong></div>', unsafe_allow_html=True)
        st.markdown('</div>', unsafe_allow_html=True)
        st.write("**Selected sports**")
        st.write(" · ".join(selected_sports) if selected_sports else "No sports selected.")
        st.markdown("### Rebuild athlete profile")
        st.caption("Complete the six onboarding sections again. Your saved profile changes only when you finish.")
        if st.button("REBUILD ATHLETE PROFILE  →", key="rebuild_athlete_profile", use_container_width=True):
            reset_onboarding()
            st.session_state.dashboard_view = "home"
            st.session_state.page = "onboarding"
            st.rerun()

    elif view == "training_planner":
        st.markdown('<div class="ff-clean-page-heading">DAILY WORKOUT PLANNER</div><div class="ff-clean-page-subtitle">Plan, complete and improve. Build a weekly routine around your sports, availability and recovery, then track each completed session.</div>', unsafe_allow_html=True)
        st.markdown("### AI weekly workout plan")
        st.caption("Gemini will draft a seven-day plan using your selected sports, experience and available routine details. Nothing is added until you confirm.")
        if st.button("GENERATE MY 7-DAY WORKOUT PLAN", key="generate_workout_plan", use_container_width=True):
            plan_prompt = f'''Return ONLY valid JSON, no markdown, with this shape: {{"events":[{{"event_type":"workout|recovery|rest","title":"short title","description":"clear beginner-appropriate session outline","event_date":"YYYY-MM-DD","start_time":"HH:MM","duration_minutes":45}}]}}. Create a balanced plan for the next 7 calendar days starting {date.today().isoformat()}. Athlete: {athlete_name}. Sports: {selected_sports}. Experience: {profile.get("experience_level", "not recorded")}. Training goal: {profile.get("training_goal", "general skill and consistency")}. Preferred training days/week: {profile.get("training_days_per_week", "not recorded")}. Preferred session duration: {profile.get("session_duration_minutes", "not recorded")} minutes. Environment: {profile.get("training_environment", "not recorded")}. Equipment: {profile.get("equipment", "not recorded")}. Existing events: {_read_events(date.today().isoformat(), (date.today()+timedelta(days=7)).isoformat())}. Include rest/recovery where appropriate, keep sessions age-appropriate, do not prescribe maximal efforts, training through pain, weight-loss or body-shaping goals. Keep each session within the athlete's preferred duration if recorded. Return 4-7 items, with dates in the requested range.'''
            try:
                with st.spinner("FUEL FORGE AI is building your weekly plan..."):
                    parsed = _extract_json_payload(_gemini_request(plan_prompt))
                events = _validate_event_rows(parsed.get("events", []) if isinstance(parsed, dict) else [], {"workout", "recovery", "rest"})
                if not events:
                    st.warning("The AI did not return a usable schedule. Try generating again.")
                else:
                    st.session_state.ff_pending_plan = {
                        "kind": "workout", "events": events, "replace_future": True,
                        "replace_types": ["workout", "recovery", "rest"],
                        "replace_from": date.today().isoformat(),
                        "replace_until": (date.today()+timedelta(days=7)).isoformat(),
                    }
                    st.rerun()
            except Exception as exc:
                st.error(f"Could not generate the plan: {type(exc).__name__}. Check the Gemini quota and connection.")
        pending_plan = st.session_state.get("ff_pending_plan")
        if pending_plan and pending_plan.get("kind") == "workout":
            st.markdown("#### Review your proposed workout schedule")
            for item in pending_plan.get("events", []):
                st.markdown(f'**{item["event_date"]} · {item["start_time"]} — {html.escape(item["title"])}**  \n{html.escape(item.get("description", ""))}  \n<small>{item.get("duration_minutes") or "—"} min · {item["event_type"].title()}</small>', unsafe_allow_html=True)
            confirm_col, discard_col = st.columns(2)
            with confirm_col:
                if st.button("ADD WHOLE PLAN TO CALENDAR", key="confirm_workout_plan", use_container_width=True):
                    count = _commit_pending_plan(pending_plan)
                    st.session_state.pop("ff_pending_plan", None)
                    st.success(f"{count} workout/recovery events added to your calendar.")
                    st.rerun()
            with discard_col:
                if st.button("DISCARD DRAFT", key="discard_workout_plan", use_container_width=True):
                    st.session_state.pop("ff_pending_plan", None)
                    st.rerun()
        st.divider()
        st.markdown("""
        <div class="ff-clean-page-heading">LOG COMPLETED SESSION</div>
        <div class="ff-clean-page-subtitle">A quick check-in. Choose your session details, add an optional note, and save.</div>
        """, unsafe_allow_html=True)
        session_date_default = st.session_state.get("training_session_selected_date", date.today())
        with st.container(border=True):
            st.markdown("#### SESSION DETAILS")
            session_date = render_date_scroll_dial(
                "SESSION DATE", session_date_default, "training_session_date_wheel"
            )
            st.session_state.training_session_selected_date = session_date

            dial_sport_options = list(selected_sports or list(SPORTS.keys()))
            dial_session_types = ["Practice", "Match / Competition", "Fitness", "Skills", "Recovery", "Other"]
            dial_duration_options = list(range(5, 241, 5))

            sport_col, duration_col, type_col = st.columns([1.15, 1, 1.15])
            with sport_col:
                sport = render_scroll_dial(
                    "SPORT", dial_sport_options, dial_sport_options[0],
                    "completed_session_sport_dial"
                )
            with duration_col:
                duration = render_scroll_dial(
                    "DURATION · MIN", dial_duration_options, 45,
                    "completed_session_duration_dial",
                    display=lambda value: f"{value} min"
                )
            with type_col:
                session_type = render_scroll_dial(
                    "SESSION TYPE", dial_session_types, "Practice",
                    "completed_session_type_dial"
                )

            notes = st.text_area(
                "SESSION NOTES · OPTIONAL",
                placeholder="e.g. footwork drills, rallies, match practice...",
                height=76,
                key="completed_session_notes",
            )
            submitted = st.button(
                "SAVE COMPLETED SESSION",
                key="save_completed_session_dial",
                use_container_width=True,
                type="primary",
            )
        if submitted:
            _save_log("training", {
                "sport": sport,
                "session_date": str(session_date),
                "duration_minutes": int(duration),
                "session_type": session_type,
                "notes": notes,
            })
            st.session_state.completed_session_notes = ""
            st.success("Completed session saved to your training history.")
            st.rerun()
        logs = _read_logs("training")
        st.subheader("Recent completed sessions")
        if logs:
            for row in logs[-10:][::-1]:
                st.markdown(f'**{html.escape(str(row.get("session_date")))} · {html.escape(str(row.get("sport")))}** — {row.get("duration_minutes",0)} min · {html.escape(str(row.get("session_type") or "Session"))}')
                if row.get("notes"): st.caption(row["notes"])
        else: st.info("No completed training sessions recorded yet.")
        st.caption("Use Calendar & Events to mark an AI-planned session complete and send the actual details back to FUEL FORGE AI.")

    elif view == "calendar":
        import calendar as pycalendar

        st.markdown('''<style>
        .ff-calendar-kpis{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:13px;margin:4px 0 22px;}
        .ff-calendar-kpi{padding:17px 19px;border:1px solid rgba(90,165,245,.24);border-radius:17px;background:linear-gradient(145deg,rgba(15,31,51,.82),rgba(8,13,23,.88));box-shadow:inset 0 1px rgba(255,255,255,.035),0 9px 25px rgba(0,0,0,.2);}
        .ff-calendar-kpi-label{font-size:10px;font-weight:850;letter-spacing:1.6px;color:#91bce9;text-transform:uppercase;}
        .ff-calendar-kpi-value{font-size:27px;font-weight:950;color:#f3f8ff;margin-top:5px;}
        .ff-calendar-kpi-note{font-size:11px;color:#8e9db1;margin-top:3px;}
        .ff-calendar-panel{border:1px solid rgba(95,165,235,.24);border-radius:21px;padding:18px;background:linear-gradient(145deg,rgba(9,22,38,.87),rgba(6,12,22,.92));box-shadow:0 12px 30px rgba(0,0,0,.25),inset 0 1px rgba(255,255,255,.035);backdrop-filter:blur(12px);}
        .ff-calendar-month-title{font-size:24px;font-weight:950;color:#edf6ff;letter-spacing:.3px;text-shadow:0 0 18px rgba(65,155,255,.14);padding:7px 0 11px;}
        .ff-calendar-weekday{font-size:10px;font-weight:900;letter-spacing:1.3px;text-align:center;color:#83b9ee;padding:8px 0;text-transform:uppercase;}
        .ff-calendar-cell{height:112px;min-height:112px;overflow:hidden;border:1px solid rgba(156,187,220,.13);border-radius:12px;padding:8px 7px;background:linear-gradient(145deg,rgba(19,29,43,.78),rgba(8,13,22,.86));margin-bottom:7px;}
        .ff-calendar-cell.today{border-color:rgba(55,157,255,.82);box-shadow:0 0 0 1px rgba(55,157,255,.18),0 0 18px rgba(35,135,255,.13);background:linear-gradient(145deg,rgba(13,48,78,.82),rgba(8,15,27,.92));}
        .ff-calendar-cell.selected{border-color:rgba(128,190,255,.9);background:linear-gradient(145deg,rgba(17,48,75,.92),rgba(8,15,27,.96));}
        .ff-calendar-cell.empty{background:transparent;border-color:transparent;}
        .ff-calendar-daynum{display:flex;justify-content:space-between;align-items:center;color:#eaf3ff;font-size:13px;font-weight:900;margin-bottom:5px;}
        .ff-calendar-daynum small{font-size:8px;color:#74baff;font-weight:900;letter-spacing:.8px;}
        .ff-calendar-chip{display:block;font-size:9px;line-height:1.25;padding:3px 5px;border-radius:5px;margin-top:3px;white-space:nowrap;overflow:hidden;text-overflow:ellipsis;color:#dcecff;background:rgba(70,145,220,.13);border-left:2px solid #4da7ff;}
        .ff-calendar-chip.workout{border-left-color:#54b7ff;background:rgba(47,143,220,.15);}
        .ff-calendar-chip.meal{border-left-color:#e5b15d;background:rgba(203,151,55,.13);}
        .ff-calendar-chip.competition{border-left-color:#bc9bff;background:rgba(143,103,235,.17);}
        .ff-calendar-chip.goal{border-left-color:#57d6ac;background:rgba(52,173,135,.14);}
        .ff-calendar-chip.recovery,.ff-calendar-chip.rest{border-left-color:#69d4c5;background:rgba(52,169,165,.13);}
        .ff-calendar-chip.special{border-left-color:#f28bb4;background:rgba(214,105,153,.14);}
        .ff-calendar-chip.completed{opacity:.56;text-decoration:line-through;}
        .ff-calendar-more{font-size:8px;color:#91bce9;margin-top:4px;}
        .ff-calendar-side-title{font-size:11px;font-weight:900;color:#8fc6ff;letter-spacing:1.6px;text-transform:uppercase;margin:1px 0 10px;}
        .ff-calendar-side-event{padding:11px 12px;border:1px solid rgba(130,170,215,.16);border-radius:12px;background:rgba(10,20,34,.68);margin:8px 0;}
        .ff-calendar-side-event b{display:block;color:#eef6ff;font-size:12px;line-height:1.4;}
        .ff-calendar-side-event small{display:block;color:#8fa4bd;font-size:10px;margin-top:4px;}
        .ff-calendar-empty{padding:17px;border:1px dashed rgba(115,166,220,.28);border-radius:13px;color:#9db0c7;background:rgba(9,20,34,.38);font-size:12px;line-height:1.6;}
        div[class*="st-key-calendar_day_"] button{
            min-height:112px;height:112px;white-space:pre-wrap;text-align:left;
            align-items:flex-start;justify-content:flex-start;padding:10px 9px;
            border:1px solid rgba(156,187,220,.18);border-radius:13px;
            background:linear-gradient(145deg,rgba(19,29,43,.88),rgba(8,13,22,.94));
            color:#eaf3ff;font-size:11px;font-weight:750;line-height:1.55;
            box-shadow:inset 0 1px rgba(255,255,255,.025);
        }
        div[class*="st-key-calendar_day_"] button:hover{
            border-color:rgba(73,169,255,.8);color:#fff;
            box-shadow:0 0 18px rgba(35,135,255,.16);
        }
        div[class*="st-key-calendar_day_"] button[kind="primary"]{
            border:1px solid rgba(90,180,255,.95);
            background:linear-gradient(145deg,rgba(14,61,99,.96),rgba(8,22,40,.98));
            box-shadow:0 0 0 1px rgba(55,157,255,.18),0 0 18px rgba(35,135,255,.18);
        }
        .ff-agenda-card{border:1px solid rgba(110,165,220,.20);border-radius:16px;padding:15px 17px;background:linear-gradient(145deg,rgba(13,25,40,.82),rgba(7,12,21,.90));margin:8px 0 12px;}
        .ff-agenda-meta{font-size:10px;letter-spacing:.7px;color:#8fb7df;margin-top:4px;}
        .ff-agenda-description{font-size:12px;color:#b7c5d6;line-height:1.55;margin-top:8px;}
        @media(max-width:850px){.ff-calendar-kpis{grid-template-columns:1fr}.ff-calendar-cell{height:88px;min-height:88px;padding:6px 4px}.ff-calendar-chip{font-size:8px;padding:2px 3px}.ff-calendar-panel{padding:10px}}
        </style>''', unsafe_allow_html=True)

        st.markdown("""
        <style>
        .ff-calendar-header-card {
            display:grid;grid-template-columns:minmax(0,1.2fr) minmax(280px,.8fr);
            gap:24px;align-items:center;position:relative;overflow:hidden;
            min-height:220px;padding:24px 28px;margin:8px 0 22px;
            border:1px solid rgba(130,185,235,.22);border-radius:22px;
            background:linear-gradient(110deg,rgba(7,17,30,.96) 0%,rgba(7,18,32,.88) 54%,rgba(7,19,34,.72) 100%);
            box-shadow:0 14px 36px rgba(0,0,0,.24),inset 0 1px rgba(255,255,255,.035);
        }
        .ff-calendar-header-copy{position:relative;z-index:2;}
        .ff-calendar-header-kicker{font-size:11px;letter-spacing:3px;font-weight:900;color:#83c6ff;}
        .ff-calendar-header-title{font-size:clamp(32px,4vw,54px);line-height:1.05;font-weight:950;color:#f3f8ff;margin:13px 0 8px;}
        .ff-calendar-header-description{font-size:14px;color:#aabbd0;line-height:1.6;margin:0;max-width:700px;}
        @media(max-width:760px){.ff-calendar-header-card{grid-template-columns:1fr;padding:19px;}}
        </style>
        <div class="ff-calendar-header-card">
          <div class="ff-calendar-header-copy">
            <div class="ff-calendar-header-kicker">FUEL FORGE · ATHLETE WORKSPACE</div>
            <h1 class="ff-calendar-header-title">CALENDAR & EVENTS</h1>
            <p class="ff-calendar-header-description">Your schedule, competitions, goals and important days — all in one place.</p>
          </div>
        </div>
        """, unsafe_allow_html=True)

        all_events = sorted(_read_events(), key=lambda item: (str(item.get("event_date", "")), str(item.get("start_time") or "23:59"), int(item.get("event_id", 0))))
        today_text = date.today().isoformat()
        future_events = [item for item in all_events if str(item.get("event_date", "")) >= today_text and item.get("status", "planned") == "planned"]
        completed_events = [item for item in all_events if item.get("status") == "completed"]
        competition_events = [item for item in all_events if item.get("event_type") == "competition" and item.get("status") not in {"cancelled", "rescheduled"}]
        kpi_html = f'''<div class="ff-calendar-kpis">
          <div class="ff-calendar-kpi"><div class="ff-calendar-kpi-label">UPCOMING EVENTS</div><div class="ff-calendar-kpi-value">{len(future_events)}</div><div class="ff-calendar-kpi-note">Planned and still ahead</div></div>
          <div class="ff-calendar-kpi"><div class="ff-calendar-kpi-label">COMPLETED</div><div class="ff-calendar-kpi-value">{len(completed_events)}</div><div class="ff-calendar-kpi-note">Events you've marked complete</div></div>
          <div class="ff-calendar-kpi"><div class="ff-calendar-kpi-label">COMPETITIONS & GOALS</div><div class="ff-calendar-kpi-value">{len(competition_events) + sum(1 for x in all_events if x.get("event_type") == "goal" and x.get("status") != "cancelled")}</div><div class="ff-calendar-kpi-note">Important dates to prepare for</div></div>
        </div>'''
        st.markdown(kpi_html, unsafe_allow_html=True)

        # Fast route to AI planning, while keeping manual event creation available.
        action_left, action_right = st.columns([1.2, 1])
        with action_left:
            if st.button("✦ PLAN AROUND AN EVENT WITH AI", key="calendar_ai_plan_button", use_container_width=True):
                st.session_state.ff_ai_pending_prompt = "Review my saved calendar and athlete profile. Help me plan around my upcoming competitions, goals and special events. Suggest a sensible combined workout, recovery and balanced meal schedule. Do not claim to save anything until the calendar events are actually written."
                st.session_state.dashboard_view = "ai_coaching"
                st.rerun()
        with action_right:
            if st.button("＋ ADD EVENT", key="calendar_add_event_jump", use_container_width=True):
                st.session_state.calendar_add_expanded = not st.session_state.get("calendar_add_expanded", False)
                st.rerun()

        with st.expander("ADD A COMPETITION, GOAL OR SPECIAL EVENT", expanded=st.session_state.get("calendar_add_expanded", False)):
            event_date_default = st.session_state.get("calendar_add_selected_date", date.today() + timedelta(days=7))
            event_date = render_date_scroll_dial("EVENT DATE", event_date_default, "calendar_add_date_wheel", min_date=date.today())
            st.session_state.calendar_add_selected_date = event_date
            with st.form("calendar_add_event_form_v2"):
                event_form_cols = st.columns([1, 1.5, 1])
                with event_form_cols[0]:
                    event_type = st.selectbox("Event type", ["competition", "goal", "special", "workout", "meal", "recovery", "rest", "hydration"], format_func=lambda x: {"competition":"Competition", "goal":"Athlete goal", "special":"Special event / function", "workout":"Workout", "meal":"Meal", "recovery":"Recovery", "rest":"Rest day", "hydration":"Hydration reminder"}[x])
                with event_form_cols[1]:
                    event_title = st.text_input("Event name", placeholder="e.g. Badminton States 2027")
                event_detail_cols = st.columns([1, 1.5])
                with event_detail_cols[0]:
                    event_time = st.time_input("Start time", value=datetime.now().replace(hour=17, minute=0, second=0, microsecond=0).time(), key="calendar_add_time_v2")
                with event_detail_cols[1]:
                    event_duration = st.number_input("Duration in minutes (0 if not applicable)", min_value=0, max_value=720, value=60, step=5, key="calendar_add_duration_v2")
                event_description = st.text_area("Details / notes", placeholder="Venue, preparation notes, food preferences, or anything FUEL FORGE AI should consider.", key="calendar_add_description_v2")
                event_saved = st.form_submit_button("SAVE EVENT TO CALENDAR", use_container_width=True)
            if event_saved:
                if not event_title.strip():
                    st.error("Please enter an event name.")
                else:
                    _save_event({"event_type": event_type, "title": event_title, "description": event_description,
                                 "event_date": str(event_date), "start_time": event_time.strftime("%H:%M"),
                                 "duration_minutes": int(event_duration) or None, "source": "user"})
                    st.session_state.calendar_add_expanded = False
                    st.success("Event saved to your calendar.")
                    st.rerun()

        # Transparent month/year controls; open a dial and use the mouse wheel to scroll options.
        st.markdown("""
        <style>
        div[data-testid="stSelectbox"] div[data-baseweb="select"] > div {
            background:rgba(5,15,27,.16) !important;
            border:1px solid rgba(130,180,220,.22) !important;
            border-radius:18px !important;
            box-shadow:inset 0 1px 8px rgba(0,0,0,.12) !important;
            backdrop-filter:blur(10px);
        }
        div[data-testid="stSelectbox"] div[data-baseweb="select"] * {color:#eaf4ff !important;}
        div[data-testid="stSelectbox"] svg {opacity:.72;}
        </style>
        """, unsafe_allow_html=True)

        # Full-width calendar with month/year scroll dials.
        if "ff_calendar_month_cursor" not in st.session_state:
            st.session_state.ff_calendar_month_cursor = date.today().replace(day=1)
        month_cursor = st.session_state.ff_calendar_month_cursor

        with st.container(key="ff_calendar_month_year_dials", border=True):
            st.markdown('<div class="ff-date-dial-label">CHOOSE CALENDAR MONTH</div>', unsafe_allow_html=True)
            month_picker_col, year_picker_col = st.columns([1.35, 1.0], gap="large")
            with month_picker_col:
                chosen_month_num = render_scroll_dial(
                    "MONTH",
                    list(range(1, 13)),
                    month_cursor.month,
                    "calendar_month_scroll_wheel",
                    display=lambda value: pycalendar.month_name[value],
                )
            with year_picker_col:
                year_choices = list(range(date.today().year - 10, date.today().year + 16))
                if month_cursor.year not in year_choices:
                    year_choices.append(month_cursor.year)
                    year_choices.sort()
                chosen_year_num = render_scroll_dial(
                    "YEAR", year_choices, month_cursor.year, "calendar_year_scroll_wheel"
                )

        selected_month_cursor = date(int(chosen_year_num), int(chosen_month_num), 1)
        if selected_month_cursor != month_cursor:
            st.session_state.ff_calendar_month_cursor = selected_month_cursor
            st.rerun()
        month_cursor = selected_month_cursor
        st.markdown(
            f'<div style="font-size:clamp(23px,2.5vw,32px);font-weight:900;color:#eaf4ff;'
            f'margin:8px 0 16px">{pycalendar.month_name[month_cursor.month]} {month_cursor.year}</div>',
            unsafe_allow_html=True,
        )

        events_by_day = {}
        for item in all_events:
            events_by_day.setdefault(str(item.get("event_date", "")), []).append(item)

        st.markdown('<div class="ff-calendar-panel" style="width:100%;padding:22px 20px 24px">', unsafe_allow_html=True)
        weekday_cols = st.columns(7, gap="small")
        for weekday_col, weekday_name in zip(weekday_cols, ["MON", "TUE", "WED", "THU", "FRI", "SAT", "SUN"]):
            with weekday_col:
                st.markdown(f'<div class="ff-calendar-weekday">{weekday_name}</div>', unsafe_allow_html=True)
        month_weeks = pycalendar.monthcalendar(month_cursor.year, month_cursor.month)
        selected_day = st.session_state.get("calendar_selected_day", date.today())
        for week in month_weeks:
            day_cols = st.columns(7, gap="small")
            for day_col, day_number in zip(day_cols, week):
                with day_col:
                    if day_number:
                        day_value = date(month_cursor.year, month_cursor.month, day_number)
                        day_key = day_value.isoformat()
                        day_events = events_by_day.get(day_key, [])
                        classes = ["ff-calendar-cell"]
                        if day_value == date.today():
                            classes.append("today")
                        if day_value == selected_day:
                            classes.append("selected")
                        chips = []
                        for item in day_events[:3]:
                            kind_class = str(item.get("event_type", "special"))
                            status_class = "completed" if item.get("status") == "completed" else ""
                            chips.append(
                                f'<span class="ff-calendar-chip {kind_class} {status_class}">'
                                f'{html.escape(str(item.get("title", "Event"))[:21])}</span>'
                            )
                        more = f'<div class="ff-calendar-more">+{len(day_events)-3} more</div>' if len(day_events) > 3 else ""
                        today_tag = '<small>TODAY</small>' if day_value == date.today() else ""
                        event_hint = " · ".join(
                            str(item.get("title", "Event"))[:13] for item in day_events[:2]
                        )
                        button_label = f"{day_number}" + (f"  ·  {len(day_events)} event(s)" if day_events else "")
                        if event_hint:
                            button_label += f"\n{event_hint}"
                        if day_value == date.today():
                            button_label = "TODAY · " + button_label
                        if st.button(
                            button_label,
                            key=f"calendar_day_{day_key}",
                            use_container_width=True,
                            type="primary" if day_value == selected_day else "secondary",
                        ):
                            st.session_state.calendar_selected_day = day_value
                            st.rerun()
                    else:
                        st.markdown('<div class="ff-calendar-cell empty"></div>', unsafe_allow_html=True)
        st.markdown('</div>', unsafe_allow_html=True)

        # Clicking a calendar tile expands this full-width animated event panel.
        selected_day = st.session_state.get("calendar_selected_day", date.today())
        day_items = events_by_day.get(selected_day.isoformat(), [])
        st.markdown(
            """
            <style>
            @keyframes ffDayExpand {
                0% {opacity:0; transform:translateY(-22px) scale(.985); max-height:0;}
                100% {opacity:1; transform:translateY(0) scale(1); max-height:1200px;}
            }
            .ff-selected-day-panel {
                animation:ffDayExpand .48s cubic-bezier(.2,.8,.2,1) both;
                transform-origin:top center;
                border:1px solid rgba(78,166,255,.48);
                border-radius:22px;
                padding:22px 25px;
                margin:24px 0 22px;
                background:linear-gradient(145deg,rgba(12,35,58,.94),rgba(6,14,25,.96));
                box-shadow:0 16px 38px rgba(0,0,0,.24),0 0 24px rgba(35,137,255,.10);
            }
            .ff-selected-day-title{font-size:clamp(21px,2.5vw,30px);font-weight:950;color:#edf7ff;margin:0 0 5px}
            .ff-selected-day-sub{font-size:11px;letter-spacing:1.8px;color:#8fc8ff;text-transform:uppercase;margin-bottom:17px}
            .ff-selected-event{display:flex;justify-content:space-between;align-items:center;gap:14px;
                border:1px solid rgba(135,177,220,.18);border-radius:13px;padding:13px 15px;
                margin:9px 0;background:rgba(7,18,31,.62)}
            .ff-selected-event b{color:#eef6ff;font-size:13px}
            .ff-selected-event small{color:#9db2c9;font-size:11px}
            </style>
            """,
            unsafe_allow_html=True,
        )
        st.markdown(
            f'<div class="ff-selected-day-panel">'
            f'<div class="ff-selected-day-sub">SELECTED DAY · {len(day_items)} EVENT(S)</div>'
            f'<div class="ff-selected-day-title">{selected_day.strftime("%A, %d %B %Y")}</div>',
            unsafe_allow_html=True,
        )
        if day_items:
            for item in day_items:
                icon = {"workout":"🏸", "meal":"🥗", "hydration":"💧", "competition":"🏆",
                        "goal":"🎯", "special":"✨", "recovery":"🌿", "rest":"☁️"}.get(
                            item.get("event_type"), "📅"
                        )
                event_desc = str(item.get("description") or "").strip()
                desc_html = f'<br><small>{html.escape(event_desc)}</small>' if event_desc else ""
                st.markdown(
                    f'<div class="ff-selected-event"><div><b>{icon} {html.escape(str(item.get("title", "Event")))}</b>'
                    f'<br><small>{html.escape(str(item.get("event_type", "event")).title())}'
                    f' · {html.escape(str(item.get("status", "planned")).title())}</small>'
                    f'{desc_html}</div><small>{html.escape(str(item.get("start_time") or "Time not set"))}</small></div>',
                    unsafe_allow_html=True,
                )
        else:
            st.markdown(
                '<div class="ff-calendar-empty">No events scheduled for this date yet. '
                'Choose another date or add an event.</div>',
                unsafe_allow_html=True,
            )
        st.markdown('</div>', unsafe_allow_html=True)

        st.markdown('<div class="ff-calendar-side-title">COMING UP NEXT</div>', unsafe_allow_html=True)
        if future_events:
            for item in [x for x in future_events if str(x.get("event_date", "")) >= today_text][:6]:
                st.markdown(
                    f'<div class="ff-calendar-side-event"><b>{html.escape(str(item.get("title", "Event")))}</b>'
                    f'<small>{html.escape(str(item.get("event_date", "")))} · '
                    f'{html.escape(str(item.get("start_time") or "Time not set"))}</small></div>',
                    unsafe_allow_html=True,
                )
        else:
            st.markdown('<div class="ff-calendar-empty">No upcoming events yet.</div>', unsafe_allow_html=True)

        st.markdown("## EVENT AGENDA")
        filter_cols = st.columns([1, 1])
        with filter_cols[0]:
            agenda_filter = st.selectbox("Show", ["Today & Upcoming", "Upcoming", "Completed", "Competitions", "Workouts", "Meals"], key="calendar_agenda_filter")
        with filter_cols[1]:
            agenda_limit = st.selectbox("Display", [10, 20, 50, 100], index=1, format_func=lambda x: f"Latest {x}", key="calendar_agenda_limit")
        filtered_events = [x for x in all_events if str(x.get("event_date", "")) >= today_text]
        if agenda_filter == "Upcoming":
            filtered_events = [x for x in filtered_events if x.get("status", "planned") == "planned" and str(x.get("event_date", "")) >= today_text]
        elif agenda_filter == "Completed":
            filtered_events = [x for x in filtered_events if x.get("status") == "completed"]
        elif agenda_filter == "Competitions":
            filtered_events = [x for x in filtered_events if x.get("event_type") == "competition"]
        elif agenda_filter == "Workouts":
            filtered_events = [x for x in filtered_events if x.get("event_type") == "workout"]
        elif agenda_filter == "Meals":
            filtered_events = [x for x in filtered_events if x.get("event_type") == "meal"]
        filtered_events = filtered_events[:int(agenda_limit)]
        if not filtered_events:
            st.markdown('<div class="ff-calendar-empty">No events match this filter yet. Add an event or generate a plan with FUEL FORGE AI.</div>', unsafe_allow_html=True)
        for event in filtered_events:
            event_status = event.get("status", "planned")
            icon = {"workout":"🏸", "meal":"🥗", "hydration":"💧", "competition":"🏆", "goal":"🎯", "special":"✨", "recovery":"🌿", "rest":"☁️"}.get(event.get("event_type"), "📅")
            duration_line = f'<div class="ff-agenda-meta">{int(event.get("duration_minutes"))} minutes</div>' if event.get("duration_minutes") else ""
            description_line = f'<div class="ff-agenda-description">{html.escape(str(event.get("description")))}</div>' if event.get("description") else ""
            agenda_card_html = (
                f'<div class="ff-agenda-card"><h4 style="margin:0;color:#edf6ff">{icon} {html.escape(str(event.get("title", "Event")))}</h4>'
                f'<div class="ff-agenda-meta">{html.escape(str(event.get("event_date", "")))} · {html.escape(str(event.get("start_time") or "Time not set"))} · {html.escape(str(event.get("event_type", "event")).title())} · {html.escape(str(event_status).title())}</div>'
                f'{duration_line}{description_line}</div>'
            )
            st.markdown(agenda_card_html, unsafe_allow_html=True)
            if event_status == "planned":
                with st.form(f'complete_event_{event["event_id"]}'):
                    actual_notes = st.text_area("What did you actually do or eat? (optional — leave blank and update with AI afterwards)", key=f'actual_notes_{event["event_id"]}')
                    actual_duration = None
                    if event.get("event_type") in {"workout", "competition"}:
                        actual_duration = st.number_input("Actual activity duration (minutes)", min_value=1, max_value=600,
                            value=int(event.get("duration_minutes") or 45), step=5, key=f'actual_duration_{event["event_id"]}')
                    completed = st.form_submit_button("✓ MARK EVENT COMPLETE", use_container_width=True)
                if completed:
                    _update_event(event["event_id"], status="completed", actual_notes=actual_notes.strip())
                    log_saved = False
                    if actual_notes.strip() and event.get("event_type") in {"workout", "competition"}:
                        sport_guess = next((sport_name for sport_name in selected_sports if sport_name.lower() in str(event.get("title", "")).lower()), selected_sports[0] if selected_sports else "Training")
                        session_kind = "Match / Competition" if event.get("event_type") == "competition" else event.get("title", "Planned workout")
                        _save_log("training", {"sport": sport_guess, "session_date": event.get("event_date", date.today().isoformat()),
                                                 "duration_minutes": int(actual_duration or event.get("duration_minutes") or 45), "session_type": session_kind, "notes": actual_notes.strip()})
                        log_saved = True
                    elif actual_notes.strip() and event.get("event_type") == "meal":
                        _save_log("nutrition", {"food_name": actual_notes.strip(), "meal_type": event.get("title", "Meal"),
                                                  "log_date": event.get("event_date", date.today().isoformat()), "notes": "Actual meal reported from calendar completion."})
                        log_saved = True
                    st.session_state.last_completed_event = {**event, "actual_notes": actual_notes.strip(), "log_saved": log_saved}
                    st.session_state.dashboard_view = "completion"
                    st.rerun()
            elif event_status == "completed" and event.get("actual_notes"):
                st.caption(f'Actual update: {event.get("actual_notes")}')
            else:
                st.caption("This event is no longer marked as planned.")
            st.divider()

        goals = get_athlete_goals(user_id) if not is_guest else []
        if goals:
            st.markdown("## ATHLETE GOALS")
            goal_cols = st.columns(min(3, len(goals)))
            for index, goal in enumerate(goals):
                with goal_cols[index % len(goal_cols)]:
                    st.markdown(f'<div class="ff-calendar-side-event"><b>🎯 {html.escape(str(goal.get("goal_name", "Goal")))}</b><small>Target: {html.escape(str(goal.get("target_date") or "Not set"))} · {html.escape(str(goal.get("status", "active")).title())}</small></div>', unsafe_allow_html=True)

    elif view == "completion":
        completed_event = st.session_state.get("last_completed_event", {})
        st.markdown('<div class="finish-hero"><div class="finish-kicker">FUEL FORGE · COMPLETION</div><div class="finish-title">EVENT COMPLETE. WELL DONE! 🎉</div><div class="finish-copy">Consistency is built one completed step at a time. Your calendar event has been marked complete.</div></div>', unsafe_allow_html=True)
        if completed_event:
            st.markdown(f'### {html.escape(str(completed_event.get("title", "Completed event")))}')
            st.caption(f'{completed_event.get("event_date")} · {completed_event.get("event_type", "event").title()}')
            if completed_event.get("actual_notes"):
                st.write(f'**Your update:** {completed_event["actual_notes"]}')
            if completed_event.get("log_saved"):
                st.success("Your actual session/meal details were also added to the relevant records.")
            else:
                st.info("You can tell FUEL FORGE AI what you actually completed or ate. It will ask for any missing details before updating your records.")
        left, right = st.columns(2)
        with left:
            if st.button("UPDATE WITH FUEL FORGE AI", key="completion_update_ai", use_container_width=True):
                ev = completed_event or {}
                details = ev.get("actual_notes", "")
                if ev.get("log_saved"):
                    pending = f"I completed the calendar event '{ev.get('title')}' on {ev.get('event_date')}. The app has already saved my actual details: {details}. Review my records and suggest an appropriate next-plan adjustment. Do not log the same item again."
                else:
                    pending = f"I marked the calendar event '{ev.get('title')}' ({ev.get('event_type')}) on {ev.get('event_date')} complete. Actual details: {details or 'not provided yet'}. Ask me for any missing details, then update the correct records and suggest appropriate future plan changes. Do not assume the planned activity/meal exactly matches what happened."
                st.session_state.ff_ai_pending_prompt = pending
                st.session_state.dashboard_view = "ai_coaching"
                st.rerun()
        with right:
            if st.button("BACK TO CALENDAR", key="completion_back_calendar", use_container_width=True):
                st.session_state.dashboard_view = "calendar"
                st.rerun()

    elif view == "hydration":
        st.markdown(
            '<div class="ff-clean-page-heading">HYDRATION</div>'
            '<div class="ff-clean-page-subtitle">Track your daily drinks and fluid intake.</div>',
            unsafe_allow_html=True
        )

        hydration_goal = _get_hydration_goal()
        hydration_default = st.session_state.get("hydration_selected_date", date.today())
        hydration_date = render_date_scroll_dial("VIEW DATE", hydration_default, "hydration_view_date_wheel")
        st.session_state.hydration_selected_date = hydration_date
        hydration_day = hydration_date.isoformat()
        hydration_logs = [row for row in _read_logs("hydration") if str(row.get("log_date", "")) == hydration_day]
        day_total = sum(int(row.get("amount_ml", 0) or 0) for row in hydration_logs)
        percent = (day_total / hydration_goal * 100) if hydration_goal else None
        remaining = max(0, hydration_goal - day_total) if hydration_goal else None

        if hydration_goal:
            st.markdown(
                f'<div style="padding:18px 20px;margin:10px 0 18px;border-radius:18px;'
                f'border:1px solid rgba(70,190,255,.36);'
                f'background:linear-gradient(120deg,rgba(8,54,82,.76),rgba(7,18,32,.88))">'
                f'<div style="font-size:11px;letter-spacing:2px;color:#8bd7ff;font-weight:900">YOUR DAILY HYDRATION TRACKING GOAL</div>'
                f'<div style="font-size:30px;font-weight:950;color:#f2f9ff;margin:5px 0">{hydration_goal:,} ml</div>'
                f'<div style="font-size:13px;color:#c6d9e8">Recorded today: {day_total:,} ml'
                f' · {percent:.0f}% of your selected tracking goal</div>'
                f'<div style="height:8px;background:rgba(255,255,255,.12);border-radius:10px;margin-top:12px;overflow:hidden">'
                f'<div style="height:8px;width:{min(100,max(0,percent or 0)):.1f}%;background:linear-gradient(90deg,#28b9f2,#73e2ff);border-radius:10px"></div></div>'
                f'<div style="font-size:11px;color:#a9c5d8;margin-top:8px">A tracking reference, not a requirement to force fluids. Follow thirst, conditions and any guidance from your clinician or coach.</div>'
                f'</div>',
                unsafe_allow_html=True,
            )
        else:
            st.info("Your hydration tracking goal has not been set yet. Set a goal with a parent/guardian or coach below.")

        # Goal is deliberately selected by the athlete with adult/coach guidance, not prescribed by AI.
        with st.expander("SET OR UPDATE MY DAILY TRACKING GOAL", expanded=hydration_goal is None):
            goal_options = list(range(1000, 4001, 250))
            if hydration_goal and hydration_goal not in goal_options:
                goal_options.append(int(hydration_goal))
                goal_options.sort()
            current_index = goal_options.index(hydration_goal) if hydration_goal in goal_options else 4
            with st.form("hydration_goal_form"):
                goal_choice = st.selectbox(
                    "Daily goal (ml)", goal_options, index=current_index,
                    format_func=lambda value: f"{value:,} ml per day",
                )
                st.caption("Use a target agreed with a parent/guardian or coach. Do not force extra water just to reach a number; drink regularly and respond to thirst, weather and activity.")
                goal_saved = st.form_submit_button("SAVE DAILY GOAL", use_container_width=True)
            if goal_saved:
                _set_hydration_goal(goal_choice)
                st.success("Your daily tracking goal has been saved. FUEL FORGE AI can now use it as context.")
                st.rerun()

        # Compact section heading replaces the large decorative hero card.
        st.markdown(
            '<div class="ff-water-section" style="font-size:18px;letter-spacing:2px;'
            'margin:12px 0 18px">LIQUID INTAKE</div>',
            unsafe_allow_html=True
        )

        # Today's liquid composition pie: each drink's percentage is its share of
        # the total liquids actually recorded today. The goal is NOT the denominator.
        drink_totals = {}
        for row in hydration_logs:
            drink_name = _canonical_liquid_name(row.get("beverage"))
            amount = max(0, int(row.get("amount_ml", 0) or 0))
            if amount:
                drink_totals[drink_name] = drink_totals.get(drink_name, 0) + amount

        total_liquid_ml = sum(drink_totals.values())
        cx, cy, radius = 150, 145, 105
        pie_slices = []
        pie_legend = []
        angle = -90.0

        for drink_name, amount in sorted(drink_totals.items(), key=lambda item: (-item[1], item[0])):
            share = amount / total_liquid_ml if total_liquid_ml else 0.0
            sweep = share * 360.0
            color = LIQUID_PALETTE[drink_name]
            if sweep >= 359.999:
                pie_slices.append(
                    f'<circle cx="{cx}" cy="{cy}" r="{radius}" fill="{color}"/>'
                )
            else:
                a1 = math.radians(angle)
                a2 = math.radians(angle + sweep)
                x1 = cx + radius * math.cos(a1)
                y1 = cy + radius * math.sin(a1)
                x2 = cx + radius * math.cos(a2)
                y2 = cy + radius * math.sin(a2)
                large_arc = 1 if sweep > 180 else 0
                pie_slices.append(
                    f'<path d="M {cx} {cy} L {x1:.2f} {y1:.2f} '
                    f'A {radius} {radius} 0 {large_arc} 1 {x2:.2f} {y2:.2f} Z" '
                    f'fill="{color}" stroke="rgba(7,18,30,.72)" stroke-width="1.6"/>'
                )
            angle += sweep
            pie_legend.append(
                f'<span><i style="background:{color};box-shadow:0 0 10px {color}55"></i>'
                f'{html.escape(drink_name)} · {share*100:.1f}% · {amount:,} ml</span>'
            )

        liquid_period_label = (
            "TODAY'S" if hydration_day == date.today().isoformat()
            else hydration_date.strftime("%d %B %Y").upper()
        )
        if total_liquid_ml:
            pie_svg_content = "".join(pie_slices)
            pie_legend_html = "".join(pie_legend)
            pie_center_label = f"""
              <text x="{cx}" y="{cy-2}" text-anchor="middle" fill="#050b12"
                    font-size="22" font-weight="900">{total_liquid_ml:,}</text>
              <text x="{cx}" y="{cy+19}" text-anchor="middle" fill="#101d2a"
                    font-size="9" font-weight="800" letter-spacing="1.7">TOTAL ML</text>
            """
            pie_summary = f"""
              <div style="font-size:36px;font-weight:900;line-height:1.05;
                          color:#edf7ff;margin-bottom:6px;">{total_liquid_ml:,} ml</div>
              <div style="font-size:11px;letter-spacing:2px;color:#91a9bd;margin-bottom:9px;">
                {liquid_period_label} TOTAL LIQUID INTAKE
              </div>
              <div style="font-size:12px;color:#aabed0;margin-bottom:8px;">
                Percentage share of each drink in the selected date's recorded intake
              </div>
            """
        else:
            pie_svg_content = '<circle cx="150" cy="145" r="105" fill="#9aa7b3"/>'
            pie_legend_html = '<span>No drinks recorded for this date yet.</span>'
            pie_center_label = """
              <text x="150" y="141" text-anchor="middle" fill="#263747"
                    font-size="14" font-weight="800">NO DATA</text>
              <text x="150" y="160" text-anchor="middle" fill="#425466"
                    font-size="9" letter-spacing="1">ADD A DRINK</text>
            """
            pie_summary = f"""
              <div style="font-size:28px;font-weight:900;color:#edf7ff;margin-bottom:6px;">0 ml</div>
              <div style="font-size:11px;letter-spacing:2px;color:#91a9bd;margin-bottom:9px;">
                {liquid_period_label} TOTAL LIQUID INTAKE
              </div>
              <div style="font-size:12px;color:#aabed0;margin-bottom:8px;">
                Log a drink to see the liquid mix.
              </div>
            """

        pie_html = f"""
        <div style="width:100%;text-align:center;padding:18px 8px 12px;
                    color:#eaf5ff;font-family:Arial,sans-serif;">
          {pie_summary}
          <svg viewBox="0 0 300 290" role="img"
               aria-label="Today's liquid intake composition by beverage category"
               style="width:100%;max-width:390px;height:auto;display:block;margin:auto;">
            {pie_svg_content}
            {pie_center_label}
            <circle cx="{cx}" cy="{cy}" r="{radius}" fill="none"
                    stroke="#eaf5ff" stroke-opacity=".48" stroke-width="2"/>
          </svg>
          <div style="display:flex;justify-content:center;gap:12px 18px;
                      flex-wrap:wrap;font-size:12px;color:#c7d5e1;margin-top:8px;">
            {pie_legend_html}
          </div>
        </div>
        """
        st.markdown(
            f'<div class="ff-water-section">{liquid_period_label} LIQUID MIX</div>',
            unsafe_allow_html=True
        )
        components.html(pie_html, height=490, scrolling=False)

        with st.container(key="ff_hydration_entry_box", border=True):
            st.markdown('<div class="ff-water-section">ADD A DRINK</div>', unsafe_allow_html=True)
            st.markdown(
                '<div class="ff-water-copy" style="margin:-5px 0 14px">'
                'Choose the drink on the left and the amount on the right.'
                '</div>',
                unsafe_allow_html=True
            )
            hydration_entry_cols = st.columns(2, gap="large")
            with hydration_entry_cols[0]:
                liquid_types = list(LIQUID_PALETTE.keys())
                selected_beverage = render_scroll_dial(
                    "WHAT DID YOU DRINK?", liquid_types,
                    st.session_state.get("hydration_drink_wheel", "Water"),
                    "hydration_drink_wheel",
                )
            with hydration_entry_cols[1]:
                amount_options = (
                    list(range(50, 1001, 50))
                    + list(range(1250, 3001, 250))
                    + [3500, 4000, 4500, 5000]
                )
                selected_amount = render_scroll_dial(
                    "HOW MUCH? (ML)", amount_options,
                    st.session_state.get("hydration_amount_wheel", 250),
                    "hydration_amount_wheel",
                    display=lambda value: f"{value:,} ml",
                )
            hydration_save_cols = st.columns([1, 2, 1])
            with hydration_save_cols[1]:
                save_drink_entry = st.button(
                    "SAVE DRINK ENTRY  →",
                    key=f"hydration_save_wheel_{hydration_day}",
                    use_container_width=True
                )
            if save_drink_entry:
                _save_log(
                    "hydration",
                    {
                        "amount_ml": int(selected_amount),
                        "beverage": selected_beverage,
                        "log_date": hydration_day,
                        "notes": "Saved using the FUEL FORGE scroll dial"
                    }
                )
                st.toast(f"Saved {selected_amount:,} ml of {selected_beverage}.", icon="💧")
                st.rerun()

        st.markdown('<div class="ff-water-section">LIQUID INTAKE · THROUGH THE DAY</div>', unsafe_allow_html=True)
        # Plot every beverage category separately, using its own colour.
        # SQLite timestamps are UTC; display them in India Standard Time.
        liquid_events = []
        from zoneinfo import ZoneInfo
        for row in hydration_logs:
            raw_time = row.get("logged_at")
            if not raw_time:
                continue
            try:
                stamp = datetime.fromisoformat(str(raw_time).replace("Z", "+00:00"))
                if stamp.tzinfo is None:
                    stamp = stamp.replace(tzinfo=timezone.utc)
                local_stamp = stamp.astimezone(ZoneInfo("Asia/Kolkata"))
                beverage = _canonical_liquid_name(row.get("beverage"))
                liquid_events.append((
                    local_stamp,
                    beverage,
                    int(row.get("amount_ml", 0) or 0)
                ))
            except (ValueError, TypeError):
                continue

        if liquid_events:
            _render_ff_liquid_mix_chart(
                liquid_events,
                title="YOUR LIQUID INTAKE · BY DRINK TYPE",
                height=390
            )
        else:
            _render_ff_liquid_mix_chart([], title="YOUR LIQUID INTAKE · BY DRINK TYPE")

        st.markdown('<div class="ff-water-section">RECENT DRINKS</div>', unsafe_allow_html=True)
        if hydration_logs:
            for row in sorted(hydration_logs, key=lambda item: str(item.get("logged_at", "")), reverse=True)[:12]:
                raw_time = str(row.get("logged_at", ""))
                time_label = "Time not available"
                try:
                    stamp = datetime.fromisoformat(raw_time.replace("Z", "+00:00"))
                    if stamp.tzinfo is None:
                        stamp = stamp.replace(tzinfo=timezone.utc)
                    time_label = stamp.astimezone(ZoneInfo("Asia/Kolkata")).strftime("%I:%M %p")
                except (ValueError, TypeError):
                    pass
                st.markdown(f'**{time_label}** · {html.escape(str(row.get("beverage", "Water")))} · {int(row.get("amount_ml", 0) or 0):,} ml')
        else:
            st.info("No fluid records for this date yet.")

        st.caption("FUEL FORGE AI receives your saved hydration goal and actual daily intake records as context. It can use them to plan sensible reminders for the next day, without pushing you to drink beyond thirst or your agreed goal.")
        if st.button("PLAN TOMORROW WITH FUEL FORGE AI  →", key="hydration_plan_tomorrow_ai", use_container_width=True):
            st.session_state.ff_ai_pending_prompt = (
                f"Review my actual hydration records for {hydration_day}, my selected daily tracking goal ({hydration_goal or 'not set'} ml), and my training/calendar context. "
                "Suggest a flexible hydration reminder routine for tomorrow based on my meals and training. You may include a suitable drink suggestion such as water or milk with a snack/meal; identify the drink in each reminder event so it is visible in my calendar. Keep water as the main hydration choice and do not force intake or prescribe medical targets. If appropriate, add these reminders to my calendar. "
                "Do not prescribe a medical fluid target, force drinking, or encourage exceeding thirst or my selected goal. "
                "Use the real logs; tell me if there is not enough data. Keep it concise."
            )
            st.session_state.dashboard_view = "ai_coaching"
            st.rerun()
    elif view == "nutrition":
        st.markdown(
            '<div class="ff-clean-page-heading">NUTRITION</div>'
            '<div class="ff-clean-page-subtitle">Plan balanced meals, record what you eat and keep your weekly routine organised.</div>',
            unsafe_allow_html=True
        )

        # Weekly plan check: each new week, surface a fresh-plan action when
        # there are no planned meal reminders for the current Monday-Sunday.
        today_for_meals = date.today()
        week_start = today_for_meals - timedelta(days=today_for_meals.weekday())
        week_end = week_start + timedelta(days=6)
        weekly_meal_events = [
            event for event in _read_events(week_start.isoformat(), week_end.isoformat())
            if event.get("event_type") == "meal"
            and event.get("status", "planned") == "planned"
        ]
        if not weekly_meal_events:
            st.markdown(
                '<div class="ff-glass-panel" style="padding:18px 20px;margin:0 0 18px;'
                'border:1px solid rgba(91,180,255,.34);'
                'background:linear-gradient(135deg,rgba(12,32,52,.76),rgba(7,14,25,.68));'
                'border-radius:18px">'
                '<div style="font-size:11px;letter-spacing:2px;color:#83caff;font-weight:850">NEW WEEK · MEAL PLAN</div>'
                '<div style="font-size:20px;font-weight:900;color:#eef7ff;margin-top:7px">Your fresh weekly meal plan</div>'
                '<div style="color:#b8c7d6;font-size:13px;margin-top:6px">FUEL FORGE AI can prepare a new, flexible 7-day meal and snack schedule using your preferences, allergies, training and upcoming events. Review it before adding reminders.</div>'
                '</div>',
                unsafe_allow_html=True,
            )
            if st.button("✦ GENERATE THIS WEEK'S MEAL PLAN", key="nutrition_generate_weekly_plan", use_container_width=True):
                st.session_state.ff_ai_pending_prompt = (
                    f"Create a fresh balanced 7-day meal and snack plan for the current week {week_start.isoformat()} to {week_end.isoformat()}. "
                    "Use my saved athlete profile, age, sports, training schedule, dietary preferences and allergies, and upcoming calendar events. "
                    "Include a chronological daily schedule for all seven days: suggested time windows for breakfast, lunch, dinner, snacks, pre/post-training food and drink reminders. Give specific familiar Indian meal choices, practical substitutions, school/travel-friendly options and simple preparation notes. Adapt meal timing to actual training and calendar events, and avoid repeating meals unnecessarily. "
                    "Keep the plan appropriate for a growing teen athlete: support growth, performance, recovery and enjoyment; do not prescribe calorie targets, macro gram targets, weight-loss diets, food restrictions, supplements or rigid portions. Do not ask the athlete to count calories or macros. "
                    "If key allergy or dietary information is missing, ask one concise question before finalising. "
                    "Prepare one meal reminder calendar event for each planned meal/snack with realistic times and a short food suggestion. "
                    "Use propose_events to show the full seven-day meal reminder schedule as a reviewable proposal. "
                    "Do not save or replace existing events until I approve the proposal. Ask whether I want to approve the weekly plan."
                )
                st.session_state.dashboard_view = "ai_coaching"
                st.rerun()
        else:
            st.caption(f"This week's meal reminders are set: {len(weekly_meal_events)} planned meal/snack event(s). A fresh plan can be created next week.")

        # Daily food-and-drink schedule: practical meal timing and food choices,
        # not calorie or macro targets. Uses the saved athlete context in AI Coaching.
        st.markdown(
            '<div class="ff-glass-panel" style="padding:18px 20px;margin:18px 0;'
            'border:1px solid rgba(255,154,77,.34);'
            'background:linear-gradient(135deg,rgba(38,25,16,.72),rgba(9,15,24,.72));'
            'border-radius:18px">'
            '<div style="font-size:11px;letter-spacing:2px;color:#ffad68;font-weight:850">DAILY FUEL ROUTINE</div>'
            '<div style="font-size:20px;font-weight:900;color:#eef7ff;margin-top:7px">What to eat, when to eat & what to drink</div>'
            '<div style="color:#b8c7d6;font-size:13px;margin-top:6px">Build a flexible day schedule around your wake-up time, school, sport session, preferences, food already logged and recovery. No calorie targets or rigid dieting.</div>'
            '</div>',
            unsafe_allow_html=True,
        )
        if st.button("✦ BUILD TODAY'S FOOD & DRINK SCHEDULE", key="nutrition_build_daily_fuel_schedule", use_container_width=True):
            today_text = date.today().isoformat()
            today_events = _read_events(today_text, today_text)
            recent_food = _read_logs("nutrition")[-30:]
            recent_drinks = _read_logs("hydration")[-30:]
            recent_training = _read_logs("training")[-20:]
            recent_recovery = _read_logs("recovery")[-10:]
            st.session_state.ff_ai_pending_prompt = f"""Create a practical DAILY FOOD + DRINK SCHEDULE for today ({today_text}) for this athlete.
Use the saved athlete profile, age, selected sports, dietary preferences, allergies/intolerances, health notes, current limitations, usual routine if available, today's calendar events, and recent records below.
PROFILE: {profile}
SPORTS: {selected_sports}
TODAY'S EVENTS: {today_events}
RECENT FOOD ENTRIES: {recent_food}
RECENT HYDRATION ENTRIES: {recent_drinks}
RECENT TRAINING: {recent_training}
RECENT RECOVERY: {recent_recovery}

The athlete wants to know WHAT to eat, WHEN to eat, how often to have meals/snacks, and WHAT/WHEN to drink. Do NOT give calorie targets, calorie budgets, macro gram targets, BMI, weight-loss advice, body-fat advice, or rigid food rules. Do not make the athlete count calories or macros.
Return a clear chronological schedule with flexible time windows:
- breakfast, lunch, dinner and suitable snacks, adjusted to school/day routine;
- pre-activity and post-activity food suggestions when training is scheduled;
- practical drink reminders across the day, with plain water as the usual default and context-aware options for longer/hot/sweaty sessions;
- familiar, affordable Indian food options and simple substitutions matching the saved dietary preference;
- variety across food groups (grains/starches, protein foods, fruit/vegetables, dairy or suitable alternatives, and fats);
- short preparation notes and portable options for school/travel;
- explain what to do if a meal is missed or the training time changes, without compensation or restriction.
Never assume an allergy is safe; strictly exclude listed allergens. If allergy or medical information is unclear, ask one concise clarification before finalising.
Use the athlete's actual event and training times. If routine times are missing, clearly label suggested times as adjustable rather than pretending they are known.
Use recent food and drink logs to avoid duplicating what was already consumed and to suggest the next suitable meal/drink. Do not treat a single meal or drink entry as proof that the whole day is nutritionally adequate or inadequate.
For a growing teen, prioritise adequate regular meals, growth, performance, hydration, recovery and a healthy relationship with food. Do not prescribe supplements or therapeutic diets. If the athlete has a medical condition, significant dietary restriction, repeated symptoms, or needs a clinical nutrition plan, recommend a parent/guardian and qualified sports dietitian/health professional.
Also prepare calendar reminders for the suggested meals/snacks and hydration check-ins using propose_events, but show them as a reviewable proposal first. Do not silently overwrite existing events. Ask for approval before adding or changing calendar reminders.
Keep the response practical, specific and easy to follow—not a lecture. Do not include calorie or macro target numbers."""
            st.session_state.dashboard_view = "ai_coaching"
            st.rerun()

        # Surface the next AI-planned meal/snack reminder inside Nutrition.
        if profile.get("reminders_enabled", 1):
            reminder_events = _read_events(date.today().isoformat(), (date.today() + timedelta(days=2)).isoformat())
            meal_reminders = [e for e in reminder_events if e.get("event_type") == "meal" and e.get("status", "planned") == "planned"]
            meal_reminders.sort(key=lambda e: (str(e.get("event_date", "")), str(e.get("start_time", "23:59"))))
            if meal_reminders:
                next_meal = meal_reminders[0]
                st.markdown(
                    f'<div class="ff-glass-panel" style="padding:16px 20px;margin:0 0 18px;border:1px solid rgba(91,180,255,.34);'
                    f'background:linear-gradient(135deg,rgba(12,32,52,.72),rgba(7,14,25,.62));border-radius:16px">'
                    f'<div style="font-size:11px;letter-spacing:2px;color:#83caff;font-weight:800">UP NEXT · MEAL REMINDER</div>'
                    f'<div style="font-size:19px;font-weight:850;color:#eef7ff;margin-top:7px">{html.escape(str(next_meal.get("title","Meal reminder")))}</div>'
                    f'<div style="color:#b8c7d6;font-size:13px;margin-top:5px">{html.escape(str(next_meal.get("event_date","")))} · {html.escape(str(next_meal.get("start_time","")))}</div>'
                    f'<div style="color:#d5e0ea;font-size:13px;margin-top:8px">{html.escape(str(next_meal.get("description","")))}</div>'
                    f'<div style="color:#ffbf86;font-size:12px;font-weight:800;margin-top:10px">UP NEXT · Check your meal plan and mark this reminder when completed.</div></div>',
                    unsafe_allow_html=True,
                )

        # Nutrition follows the Hydration Centre layout: date-based records,
        # category colours, composition charts, a timeline, and recent entries.
        nutrition_default = st.session_state.get("nutrition_selected_date", date.today())
        nutrition_date = render_date_scroll_dial("VIEW DATE", nutrition_default, "nutrition_view_date_wheel")
        st.session_state.nutrition_selected_date = nutrition_date
        nutrition_day = nutrition_date.isoformat()
        logs = _read_logs("nutrition")
        day_logs = [
            row for row in logs
            if str(row.get("log_date", "")) == nutrition_day
        ]

        food_categories = [
            "Bread & Grains", "Rice & Pasta", "Fruits", "Vegetables",
            "Dairy", "Protein Foods", "Fast Food", "Packaged Snacks",
            "Chocolate & Confectionery", "Sweets & Desserts", "Beverages",
            "Mixed Meal", "Other"
        ]
        food_category_colours = {
            "Bread & Grains": "#d7a86e",
            "Rice & Pasta": "#f2c45b",
            "Fruits": "#f07891",
            "Vegetables": "#73cf91",
            "Dairy": "#86d8f5",
            "Protein Foods": "#b18cf5",
            "Fast Food": "#ff875d",
            "Packaged Snacks": "#e9a05d",
            "Chocolate & Confectionery": "#9b72d8",
            "Sweets & Desserts": "#ff85c1",
            "Beverages": "#56cfc4",
            "Mixed Meal": "#a8b9ca",
            "Other": "#8998a8",
        }

        def _nutrition_category_for_row(row):
            notes_text = str(row.get("notes") or "")
            saved_category = re.search(r"(?m)^FF_CATEGORY=(.+?)\s*$", notes_text)
            if saved_category:
                candidate = saved_category.group(1).strip()
                if candidate in food_category_colours:
                    return candidate

            food_text = str(row.get("food_name") or "").casefold()
            keyword_groups = {
                "Bread & Grains": (
                    "bread", "toast", "roti", "chapati", "naan", "paratha",
                    "pita", "bagel", "oats", "cereal", "wheat", "bun"
                ),
                "Rice & Pasta": (
                    "rice", "pasta", "noodle", "biryani", "pulao", "khichdi"
                ),
                "Fruits": (
                    "apple", "banana", "orange", "mango", "grape", "papaya",
                    "watermelon", "fruit", "berries", "pineapple", "guava"
                ),
                "Vegetables": (
                    "vegetable", "salad", "spinach", "broccoli", "carrot",
                    "potato", "tomato", "cucumber", "beans"
                ),
                "Dairy": (
                    "milk", "curd", "yogurt", " yoghurt", "paneer", "cheese",
                    "butter", "lassi"
                ),
                "Protein Foods": (
                    "egg", "chicken", "fish", "meat", "dal", "lentil",
                    "chana", "chickpea", "tofu", "soy", "rajma"
                ),
                "Fast Food": (
                    "burger", "pizza", "fries", "french fries", "hot dog",
                    "fried chicken", "wrap", "taco", "sandwich"
                ),
                "Packaged Snacks": (
                    "chips", "crisps", "biscuit", "cookie", "namkeen",
                    "popcorn", "cracker", "instant"
                ),
                "Chocolate & Confectionery": (
                    "dairy milk", "cadbury", "chocolate", "choco bar",
                    "chocolate bar", "truffle", "fudge", "candy", "toffee"
                ),
                "Sweets & Desserts": (
                    "cake", "ice cream", "sweet", "dessert",
                    "mithai", "gulab jamun", "laddu", "pastry"
                ),
                "Beverages": (
                    "juice", "smoothie", "coffee", "tea", "shake", "drink"
                ),
            }
            for category, keywords in keyword_groups.items():
                if any(word.strip() in food_text for word in keywords):
                    return category
            return "Other"

        def _nutrition_clean_notes(row):
            raw_notes = str(row.get("notes") or "")
            cleaned = re.sub(r"(?m)^FF_CATEGORY=.+?\s*\n?", "", raw_notes)
            return re.sub(r"(?m)^FF_TIME=.+?\s*\n?", "", cleaned).strip()

        def _nutrition_time(row):
            from zoneinfo import ZoneInfo
            raw_time = str(row.get("notes") or "")
            saved_time = re.search(r"(?m)^FF_TIME=(\d{2}:\d{2})\s*$", raw_time)
            if saved_time:
                try:
                    return datetime.strptime(saved_time.group(1), "%H:%M").time()
                except ValueError:
                    pass
            stamp_text = row.get("logged_at")
            if stamp_text:
                try:
                    stamp = datetime.fromisoformat(str(stamp_text).replace("Z", "+00:00"))
                    if stamp.tzinfo is None:
                        stamp = stamp.replace(tzinfo=timezone.utc)
                    return stamp.astimezone(ZoneInfo("Asia/Kolkata")).time()
                except (ValueError, TypeError):
                    pass
            return None

        def _nutrition_timestamp(row):
            from zoneinfo import ZoneInfo
            time_value = _nutrition_time(row)
            if time_value is None:
                return None
            try:
                return datetime.combine(nutrition_date, time_value).replace(
                    tzinfo=ZoneInfo("Asia/Kolkata")
                )
            except (ValueError, TypeError):
                return None

        kcal_values = [
            float(row["calories_kcal"]) for row in day_logs
            if row.get("calories_kcal") not in (None, "")
        ]
        protein_values = [
            float(row["protein_g"]) for row in day_logs
            if row.get("protein_g") not in (None, "")
        ]
        carb_values = [
            float(row["carbohydrates_g"]) for row in day_logs
            if row.get("carbohydrates_g") not in (None, "")
        ]
        fat_values = [
            float(row["fats_g"]) for row in day_logs
            if row.get("fats_g") not in (None, "")
        ]
        total_kcal = sum(kcal_values) if kcal_values else None
        total_protein = sum(protein_values) if protein_values else None
        total_carbs = sum(carb_values) if carb_values else None
        total_fat = sum(fat_values) if fat_values else None

        metric_cols = st.columns(4, gap="medium")
        metric_cols[0].metric("FOOD ENTRIES", len(day_logs))
        metric_cols[1].metric(
            "ESTIMATED ENERGY",
            f"{total_kcal:,.0f} kcal" if total_kcal is not None else "Not estimated"
        )
        metric_cols[2].metric(
            "PROTEIN ESTIMATE",
            f"{total_protein:.1f} g" if total_protein is not None else "Not estimated"
        )
        metric_cols[3].metric(
            "FOOD CATEGORIES",
            len({_nutrition_category_for_row(row) for row in day_logs})
        )
        st.caption(
            "Nutrition figures are estimates when available, not lab measurements or targets. "
            "The charts describe foods you have recorded; they do not judge meals or set limits."
        )

        # Two companion pies: recorded food categories and estimated macro-energy mix.
        # Nutrition uses a clean timeline rather than pie charts.
        # Line charts use timestamps from saved food entries. Energy/macros are plotted
        # only where an estimate exists; the app never invents nutrition values.
        from zoneinfo import ZoneInfo
        timed_foods = []
        for row in day_logs:
            stamp = _nutrition_timestamp(row)
            if stamp is not None:
                timed_foods.append((stamp, row))
        timed_foods.sort(key=lambda item: item[0])

        def _nutrition_line_chart(chart_title, unit, series_rows, chart_height=330):
            if not series_rows:
                st.info(f"{chart_title}: no recorded data is available for this date yet.")
                return

            labels = ["Start"] + [entry["time"] for entry in series_rows]
            n = len(labels)
            names = []
            for entry in series_rows:
                for name in entry["values"]:
                    if name not in names:
                        names.append(name)

            running = {name: 0.0 for name in names}
            all_series_values = {name: [0.0] for name in names}
            for entry in series_rows:
                for name in names:
                    if name in entry["values"]:
                        running[name] += float(entry["values"][name])
                    all_series_values[name].append(running[name])

            cumulative_peak = max(
                (max(values) for values in all_series_values.values()),
                default=0.0
            )
            if unit == "entries":
                step = 1
            elif unit == "g":
                step = 5 if cumulative_peak <= 100 else 10
            else:
                step = 100 if cumulative_peak <= 1000 else 250
            axis_max = max(
                step * 4,
                math.ceil(max(cumulative_peak * 1.12, step * 4) / step) * step
            )

            W, H = 1000, chart_height
            left, right, top, bottom = 72, 25, 32, 58
            pw, ph = W-left-right, H-top-bottom

            def xy(index, value):
                return (
                    left + pw * index / max(1, n-1),
                    top + ph - (float(value) / axis_max) * ph
                )

            grid_markup = []
            for tick_value in range(0, axis_max + 1, step):
                y = top + ph - (tick_value / axis_max) * ph
                grid_markup.append(
                    f'<line x1="{left}" y1="{y:.1f}" x2="{W-right}" y2="{y:.1f}" class="grid"/>'
                    f'<text x="{left-11}" y="{y+4:.1f}" text-anchor="end" class="axis">{tick_value}</text>'
                )

            palette = {
                "Food entries": "#83caff",
                "Estimated energy": "#ff9a4d",
                "Protein": "#51baff",
                "Carbohydrates": "#f1bf58",
                "Fat": "#cf8cff",
            }
            paths, fills, markers, legend = [], [], [], []
            for name in names:
                color = palette.get(name, "#aebed0")
                coords = [xy(i, value) for i, value in enumerate(all_series_values[name])]
                path_data = "M " + " L ".join(f"{x:.1f},{y:.1f}" for x, y in coords)
                baseline = top + ph
                area_data = (
                    path_data + f" L {coords[-1][0]:.1f},{baseline:.1f}"
                    + f" L {coords[0][0]:.1f},{baseline:.1f} Z"
                )
                grad_id = "nutritionGrad" + str(len(fills))
                fills.append(
                    f'<defs><linearGradient id="{grad_id}" x1="0" y1="0" x2="0" y2="1">'
                    f'<stop offset="0%" stop-color="{color}" stop-opacity=".17"/>'
                    f'<stop offset="100%" stop-color="{color}" stop-opacity=".008"/>'
                    f'</linearGradient></defs><path d="{area_data}" fill="url(#{grad_id})"/>'
                )
                paths.append(
                    f'<path d="{path_data}" fill="none" stroke="{color}" stroke-width="3.1" '
                    f'stroke-linecap="round" stroke-linejoin="round"/>'
                )
                legend.append(
                    f'<span><i style="background:{color}"></i>{html.escape(name)}</span>'
                )

            markers = []
            for index, entry in enumerate(series_rows, start=1):
                for name in entry["values"]:
                    x, y = xy(index, all_series_values[name][index])
                    color = palette.get(name, "#aebed0")
                    tip = html.escape(entry.get("tooltip", name))
                    markers.append(
                        f'<circle cx="{x:.1f}" cy="{y:.1f}" r="5.5" fill="{color}" '
                        f'stroke="#eaf5ff" stroke-width="1.5"><title>{tip}</title></circle>'
                    )

            label_indices = sorted(set([0, n//2, n-1]))
            xlabels = []
            for index in label_indices:
                x, _ = xy(index, 0)
                xlabels.append(
                    f'<text x="{x:.1f}" y="{H-22}" text-anchor="middle" class="axis">'
                    f'{html.escape(labels[index])}</text>'
                )
            svg = f"""<!doctype html><html><head><meta charset="utf-8"><style>
            html,body{{margin:0;background:transparent;color:#eaf5ff;font-family:Arial,sans-serif}}
            .wrap{{padding:7px 2px}}
            .heading{{font-size:13px;font-weight:900;letter-spacing:1.5px;color:#d9edff}}
            .sub{{font-size:11px;color:#9fb4c8;margin:5px 0 10px}}
            .grid{{stroke:rgba(173,190,207,.15);stroke-width:1}}
            .axis{{fill:rgba(190,205,220,.72);font:12px Arial,sans-serif}}
            .legend{{display:flex;flex-wrap:wrap;gap:9px 18px;margin-top:8px;font-size:11px;color:#c9d8e5}}
            .legend span{{display:flex;align-items:center;gap:6px}}
            .legend i{{display:inline-block;width:9px;height:9px;border-radius:50%}}
            </style></head><body><div class="wrap">
            <div class="heading">{html.escape(chart_title)}</div>
            <div class="sub">Cumulative recorded values · Hover a point for food and time · {html.escape(unit)}</div>
            <svg viewBox="0 0 {W} {H}" style="width:100%;height:auto;display:block" role="img">
            {''.join(grid_markup)}{''.join(fills)}{''.join(paths)}{''.join(markers)}{''.join(xlabels)}
            </svg><div class="legend">{''.join(legend)}</div></div></body></html>"""
            components.html(svg, height=chart_height + 55, scrolling=False)

        # Daily and monthly macro analytics. Only saved nutrition estimates are plotted;
        # missing macro values remain blank rather than being invented as zero.
        st.markdown('<div class="ff-water-section">MACRONUTRIENT ANALYTICS</div>', unsafe_allow_html=True)
        import pandas as pd

        analytics_mode = st.radio(
            "NUTRITION GRAPH PERIOD",
            ["DAILY"],
            horizontal=True,
            key="nutrition_analytics_period",
        )
        macro_fields = {
            "Protein": "protein_g",
            "Carbohydrates": "carbohydrates_g",
            "Fats": "fats_g",
        }
        macro_colours = {
            "Protein (g)": "#51baff",
            "Carbohydrates (g)": "#f1bf58",
            "Fats (g)": "#cf8cff",
        }

        if analytics_mode == "DAILY":
            st.caption(f"Recorded macronutrient intake · {nutrition_date.strftime('%d %B %Y')}")
            daily_macro_rows = []
            running_macro = {name: 0.0 for name in macro_fields}
            known_macro = {name: False for name in macro_fields}
            for stamp, row in timed_foods:
                point = {"Time": stamp.strftime("%I:%M %p")}
                for name, field in macro_fields.items():
                    raw_value = row.get(field)
                    if raw_value not in (None, ""):
                        try:
                            running_macro[name] += max(0.0, float(raw_value))
                            known_macro[name] = True
                        except (TypeError, ValueError):
                            pass
                    point[f"{name} (g)"] = running_macro[name] if known_macro[name] else None
                daily_macro_rows.append(point)

            if daily_macro_rows and any(known_macro.values()):
                daily_macro_df = pd.DataFrame(daily_macro_rows).set_index("Time")
                combined_cols = [f"{name} (g)" for name in macro_fields if known_macro[name]]
                st.markdown("**ALL MACRONUTRIENTS · ONE GRAPH**")
                st.line_chart(daily_macro_df[combined_cols], height=340)
                st.caption("Cumulative recorded intake through the day · grams (g)")
                for name in macro_fields:
                    column_name = f"{name} (g)"
                    if known_macro[name]:
                        st.markdown(f"**{name.upper()} INTAKE**")
                        st.line_chart(daily_macro_df[[column_name]], height=220)
            else:
                st.info("Protein, carbohydrate and fat graphs will appear when saved food entries contain nutrition estimates.")
        else:
            available_months = sorted({
                str(row.get("log_date", ""))[:7]
                for row in logs
                if re.match(r"^\d{4}-\d{2}", str(row.get("log_date", "")))
            })
            current_month = nutrition_date.strftime("%Y-%m")
            if current_month not in available_months:
                available_months.append(current_month)
                available_months.sort()
            selected_month = st.selectbox(
                "SELECT MONTH",
                available_months,
                index=available_months.index(current_month),
                key="nutrition_analytics_month",
            )
            month_year, month_number = (int(part) for part in selected_month.split("-"))
            month_last_day = calendar.monthrange(month_year, month_number)[1]
            monthly_rows = []
            for day_number in range(1, month_last_day + 1):
                day_value = date(month_year, month_number, day_number)
                day_entries = [
                    row for row in logs
                    if str(row.get("log_date", "")) == day_value.isoformat()
                ]
                point = {"Date": day_value.strftime("%d %b")}
                for name, field in macro_fields.items():
                    values = []
                    for row in day_entries:
                        raw_value = row.get(field)
                        if raw_value not in (None, ""):
                            try:
                                values.append(max(0.0, float(raw_value)))
                            except (TypeError, ValueError):
                                pass
                    point[f"{name} (g)"] = sum(values) if values else None
                monthly_rows.append(point)

            monthly_macro_df = pd.DataFrame(monthly_rows).set_index("Date")
            available_macro_cols = [
                f"{name} (g)" for name, field in macro_fields.items()
                if any(row.get(f"{name} (g)") is not None for row in monthly_rows)
            ]
            if available_macro_cols:
                st.markdown(f"**ALL MACRONUTRIENTS · {calendar.month_name[month_number].upper()} {month_year}**")
                st.line_chart(monthly_macro_df[available_macro_cols], height=360)
                st.caption("Daily recorded totals across the selected month · grams (g)")
                for name in macro_fields:
                    column_name = f"{name} (g)"
                    if column_name in available_macro_cols:
                        st.markdown(f"**{name.upper()} · MONTHLY TREND**")
                        st.line_chart(monthly_macro_df[[column_name]], height=220)
            else:
                st.info("No saved protein, carbohydrate or fat estimates are available for this month yet.")

        st.caption("Graphs use nutrition values saved with food entries. If a food has no macro estimate, it is left out rather than guessed.")

        st.markdown('<div class="ff-water-section">NUTRITION THROUGH THE DAY</div>', unsafe_allow_html=True)
        if timed_foods:
            energy_rows = []
            meal_timeline = []
            for stamp, row in timed_foods:
                food_name = str(row.get("food_name", "Food"))
                meal_name = str(row.get("meal_type", "Meal"))
                tooltip = f"{stamp.strftime('%I:%M %p')} · {food_name} · {meal_name}"
                meal_timeline.append({
                    "time": stamp.strftime("%I:%M %p"),
                    "values": {"Food entries": 1},
                    "tooltip": tooltip
                })
                if row.get("calories_kcal") not in (None, ""):
                    energy_rows.append({
                        "time": stamp.strftime("%I:%M %p"),
                        "values": {"Estimated energy": float(row["calories_kcal"])},
                        "tooltip": f"{tooltip} · {float(row['calories_kcal']):.0f} estimated kcal"
                    })
            if energy_rows:
                _nutrition_line_chart(
                    "ESTIMATED FOOD ENERGY · THROUGH THE DAY",
                    "kcal", energy_rows, chart_height=360
                )
            else:
                _nutrition_line_chart(
                    "FOOD ENTRIES · THROUGH THE DAY",
                    "entries", meal_timeline, chart_height=360
                )
                st.caption(
                    "This timeline counts recorded food entries. Estimated energy appears "
                    "when nutrition values are available."
                )
        else:
            st.info("Your nutrition timeline will appear after you record food for this date.")


        st.markdown("""
        <style>
        div[data-testid="stVerticalBlockBorderWrapper"]:has(.ff-nutrition-entry-anchor) {
            background: linear-gradient(135deg, rgba(12, 30, 47, .72), rgba(8, 17, 29, .58));
            border: 1px solid rgba(92, 171, 220, .42);
            border-radius: 18px;
            box-shadow: 0 10px 32px rgba(0, 0, 0, .18), inset 0 1px 0 rgba(255,255,255,.035);
            backdrop-filter: blur(10px);
            padding: 18px 20px 14px;
        }
        .ff-nutrition-entry-anchor { height: 0; margin: 0; padding: 0; }
        </style>
        """, unsafe_allow_html=True)
        with st.container(border=True):
            st.markdown('<div class="ff-nutrition-entry-anchor"></div>', unsafe_allow_html=True)
            st.markdown('<div class="ff-water-section">ADD A FOOD ENTRY</div>', unsafe_allow_html=True)
            st.markdown(
                '<div class="ff-water-copy" style="margin:-5px 0 14px">'
                'Choose the food, meal occasion and time using the FUEL FORGE scroll dials.'
                '</div>',
                unsafe_allow_html=True
            )
            food = st.text_input(
                "Food name",
                placeholder="e.g. Dairy Milk chocolate, chicken sandwich, dal-rice",
                key="nutrition_food_name_input"
            )
            portion = st.text_input(
                "Portion / serving",
                placeholder="e.g. 1 small bar, 1 bowl, 2 slices",
                key="nutrition_portion_input"
            )
            dial_cols = st.columns(3, gap="large")
            with dial_cols[0]:
                food_category = render_scroll_dial(
                    "FOOD CATEGORY", food_categories,
                    st.session_state.get("nutrition_food_category_wheel", "Mixed Meal"),
                    "nutrition_food_category_wheel",
                )
            with dial_cols[1]:
                meal_options = [
                    "Breakfast", "Morning Snack", "Lunch", "Evening Snack",
                    "Dinner", "Pre-training", "Post-training", "Other"
                ]
                meal = render_scroll_dial(
                    "MEAL / OCCASION", meal_options,
                    st.session_state.get("nutrition_meal_type_wheel", "Breakfast"),
                    "nutrition_meal_type_wheel",
                )
            with dial_cols[2]:
                time_options = [
                    datetime(2000, 1, 1, hour, minute).strftime("%I:%M %p")
                    for hour in range(24) for minute in (0, 15, 30, 45)
                ]
                now = datetime.now()
                nearest_minute = min((0, 15, 30, 45), key=lambda m: abs(m - now.minute))
                default_time = datetime(2000, 1, 1, now.hour, nearest_minute).strftime("%I:%M %p")
                meal_time_label = render_scroll_dial(
                    "TIME EATEN", time_options,
                    st.session_state.get("nutrition_time_wheel", default_time),
                    "nutrition_time_wheel",
                )
            notes = st.text_area(
                "Notes (optional)",
                placeholder="Ingredients, toppings, preparation or anything useful",
                key="nutrition_entry_notes"
            )
            st.caption(
                "Enter the food and portion. FUEL FORGE AI will estimate calories, protein, "
                "carbohydrates and fats, then save the food entry. Estimates are approximate."
            )
            entry_save_cols = st.columns([1, 2, 1])
            with entry_save_cols[1]:
                save_food_entry = st.button(
                    "✦ ESTIMATE & SAVE FOOD ENTRY  →",
                    key="nutrition_save_food_entry",
                    use_container_width=True
                )
            if save_food_entry:
                if not food.strip():
                    st.error("Enter the food you ate first.")
                elif not portion.strip():
                    st.warning("Add an approximate portion so the nutrition estimate is more useful.")
                else:
                    parsed_meal_time = datetime.strptime(meal_time_label, "%I:%M %p").strftime("%H:%M")
                    note_parts = [f"FF_CATEGORY={food_category}", f"FF_TIME={parsed_meal_time}", f"Portion: {portion.strip()}"]
                    if notes.strip():
                        note_parts.append(notes.strip())
                    estimate_prompt = f'''Return ONLY valid JSON with this exact shape:
{{"calories_kcal": 0, "protein_g": 0, "carbohydrates_g": 0, "fats_g": 0, "estimate_note": "brief uncertainty note"}}
Estimate one realistic typical serving of this food using the portion and details below.
Food: {food.strip()}
Portion: {portion.strip()}
Meal: {meal}
Category: {food_category}
Extra details: {notes.strip() or "none"}
Use rounded approximate values, not false precision. If the food is too ambiguous to estimate, return null for all four numeric fields and explain what detail is missing. Never return calorie targets or advice to compensate for food.'''
                    try:
                        with st.spinner("Estimating the food's nutrition..."):
                            estimate = _extract_json_payload(_gemini_request(estimate_prompt))
                        if not isinstance(estimate, dict):
                            raise ValueError("The AI response was not valid nutrition data.")
                        cleaned = {}
                        for field in ("calories_kcal", "protein_g", "carbohydrates_g", "fats_g"):
                            value = estimate.get(field)
                            cleaned[field] = max(0.0, min(float(value), 10000.0)) if value is not None else None
                        if all(value is None for value in cleaned.values()):
                            st.warning(str(estimate.get("estimate_note") or "Please add more detail about the food or portion."))
                        else:
                            _save_log("nutrition", {
                                "food_name": food.strip(),
                                "meal_type": meal,
                                "log_date": nutrition_day,
                                "notes": "\\n".join(note_parts + [f"AI estimate: {str(estimate.get('estimate_note', 'Approximate values'))[:250]}"]),
                                **cleaned,
                            })
                            st.success("Food entry and estimated nutrition saved. Your daily and monthly reports will use this record.")
                            st.rerun()
                    except Exception as exc:
                        st.error(f"Could not estimate this food right now ({type(exc).__name__}). Please try again.")

        st.markdown('<div class="ff-water-section">RECENT FOOD ENTRIES</div>', unsafe_allow_html=True)
        if day_logs:
            for row in sorted(day_logs, key=lambda item: str(item.get("logged_at", "")), reverse=True)[:20]:
                stamp = _nutrition_timestamp(row)
                time_label = stamp.strftime("%I:%M %p") if stamp else "Time not available"
                category = _nutrition_category_for_row(row)
                meal_label = html.escape(str(row.get("meal_type") or "Meal"))
                food_label = html.escape(str(row.get("food_name") or "Food"))
                kcal = row.get("calories_kcal")
                macro_line = ""
                if kcal not in (None, ""):
                    macro_line = (
                        f' · {float(kcal):.0f} estimated kcal'
                        f' · P {float(row.get("protein_g") or 0):.1f} g'
                        f' · C {float(row.get("carbohydrates_g") or 0):.1f} g'
                        f' · F {float(row.get("fats_g") or 0):.1f} g'
                    )
                note_text = html.escape(_nutrition_clean_notes(row))
                st.markdown(
                    f'<div class="ff-water-pie-panel" style="padding:14px 18px;margin:9px 0;'
                    f'border-color:{food_category_colours[category]}55">'
                    f'<div style="display:flex;justify-content:space-between;gap:12px;flex-wrap:wrap">'
                    f'<strong style="color:#edf7ff">{food_label}</strong>'
                    f'<span style="color:#9fb4c8;font-size:12px">{time_label} · {meal_label}</span></div>'
                    f'<div style="margin-top:6px;color:{food_category_colours[category]};font-size:11px;font-weight:850;letter-spacing:.6px">'
                    f'{html.escape(category)}</div>'
                    f'<div style="margin-top:5px;color:#aabed0;font-size:12px">{html.escape(macro_line.strip(" ·"))}</div>'
                    f'<div style="margin-top:4px;color:#8299ad;font-size:11px">{note_text}</div></div>',
                    unsafe_allow_html=True
                )
        else:
            st.info("No food records for this date yet. Save a meal to start your charts.")

        st.markdown('<div class="ff-water-section">ASK FUEL FORGE AI</div>', unsafe_allow_html=True)
        st.caption(
            "FUEL FORGE AI can help estimate energy, protein, carbohydrates and fat from "
            "the food name and portion details. Estimates can vary by recipe and serving size."
        )
        if st.button("ASK AI TO ESTIMATE A MEAL  →", key="nutrition_open_ai", use_container_width=True):
            unestimated = next(
                (row for row in reversed(day_logs) if row.get("calories_kcal") in (None, "")),
                None
            )
            if unestimated:
                category = _nutrition_category_for_row(unestimated)
                portion_note = _nutrition_clean_notes(unestimated)
                st.session_state.ff_ai_pending_prompt = (
                    f"Please estimate the nutrition for this food entry already recorded on {nutrition_day}: "
                    f"{unestimated.get('food_name', 'Food')}. Meal: {unestimated.get('meal_type', 'Meal')}. "
                    f"Category: {category}. Portion/details: {portion_note or 'not provided'}. "
                    "Ask for missing portion information if it materially changes the estimate. "
                    "Give a balanced estimate for calories, protein, carbohydrates and fat. "
                    "Do not create a duplicate food log; explain the estimate clearly."
                )
            else:
                st.session_state.ff_ai_pending_prompt = (
                    "Help me estimate a meal's calories, protein, carbohydrates and fats. "
                    "Ask me what I ate and the portion size first. Present estimates as approximate, "
                    "not as limits or targets."
                )
            st.session_state.dashboard_view = "ai_coaching"
            st.rerun()
    elif view == "recovery":
        st.markdown('<div class="ff-clean-page-heading">RECOVERY & READINESS</div><div class="ff-clean-page-subtitle">Check in with sleep, energy and general wellbeing. This is not a medical assessment.</div>', unsafe_allow_html=True)
        recovery_date_default = st.session_state.get("recovery_selected_date", date.today())
        log_date = render_date_scroll_dial("CHECK-IN DATE", recovery_date_default, "recovery_date_wheel")
        st.session_state.recovery_selected_date = log_date
        with st.form("recovery_log_form"):
            st.markdown("#### SLEEP & READINESS CHECK-IN")
            sleep_options = [round(value * 0.5, 1) for value in range(0, 33)]
            sleep_hours = render_scroll_dial(
                "SLEEP DURATION",
                sleep_options,
                st.session_state.get("recovery_sleep_wheel", 8.0),
                "recovery_sleep_wheel",
                display=lambda value: f"{int(value)} hr" if float(value).is_integer() else f"{int(value)} hr 30 min",
            )
            st.caption("Choose the duration that best reflects your sleep. This is a personal check-in, not a performance score.")
            quality_col, energy_col = st.columns(2, gap="large")
            with quality_col:
                sleep_quality = st.select_slider("Sleep quality", options=["Low", "Fair", "Good", "Very good"])
                energy = st.select_slider("Energy level", options=["Low", "Moderate", "Good", "High"])
            with energy_col:
                soreness = st.select_slider("Muscle soreness", options=["None", "Mild", "Moderate", "High"])
                stress = st.select_slider("Stress level", options=["Low", "Moderate", "High"])
            notes = st.text_area("Notes (optional)", placeholder="Anything affecting your rest or readiness today...")
            submitted = st.form_submit_button("SAVE CHECK-IN", use_container_width=True)
        if submitted:
            _save_log("recovery", {"sleep_minutes": int(sleep_hours*60), "sleep_quality": sleep_quality, "energy_level": energy, "soreness_level": soreness, "stress_level": stress, "log_date": str(log_date), "notes": notes})
            st.success("Recovery check-in saved.")
        logs = _read_logs("recovery")
        if logs:
            for row in logs[-10:][::-1]: st.write(f'{row.get("log_date")} · Sleep: {(row.get("sleep_minutes") or 0)//60}h {(row.get("sleep_minutes") or 0)%60}m · Energy: {row.get("energy_level","—")} · Soreness: {row.get("soreness_level","—")}')
        else: st.info("No recovery check-ins recorded yet.")

    elif view == "exercise":
        st.markdown(
            '<div class="ff-clean-page-heading">EXERCISE &amp; TRAINING</div>'
            '<div class="ff-clean-page-subtitle">Your personalised workout is created by FUEL FORGE AI using your saved athlete profile, sport, activity and recovery records.</div>',
            unsafe_allow_html=True,
        )

        # No fixed exercise catalogue is displayed here. Every session is generated
        # for this athlete by Gemini when they start today's workout.
        active_session = st.session_state.get("ff_ai_workout_session")
        today_training_rows = _read_logs("training")
        today_ai_workout_exists = any(
            str(row.get("session_date") or row.get("log_date") or "")[:10] == date.today().isoformat()
            and ("AI-guided workout" in str(row.get("session_type", "")) or "Completed AI session:" in str(row.get("notes", "")))
            for row in today_training_rows
        )
        if not active_session and not today_ai_workout_exists:
            st.markdown(
                '<div class="info-card" style="text-align:center;padding:24px 20px">'
                '<div style="color:#8fd0ff;font-size:13px;font-weight:900;letter-spacing:1.5px">AI-GUIDED DAILY SESSION</div>'
                '<div style="color:#e8eef5;font-size:14px;line-height:1.65;margin-top:9px">'
                'FUEL FORGE AI will generate and load a structured session here, with sport-aware steps and a cool-down. '
                'You will complete the session one step at a time.</div></div>',
                unsafe_allow_html=True,
            )
            if st.button("START TODAY'S WORKOUT  →", key="ff_start_ai_workout", use_container_width=True):
                training_rows = _read_logs("training")
                recovery_rows = _read_logs("recovery")
                nutrition_rows = _read_logs("nutrition")
                hydration_rows = _read_logs("hydration")
                recent_events = _read_events(
                    date.today().isoformat(),
                    (date.today() + timedelta(days=14)).isoformat()
                )
                workout_prompt = f'''Return ONLY valid JSON, no markdown, using this exact shape:
{{"title":"short session title","sport":"one selected sport","total_duration_minutes":20,"steps":[{{"phase":"Warm-up|Exercise|Cool-down","name":"step name","instructions":"clear, safe, concise coaching cues","duration_seconds":60,"rest_seconds":30}}]}}
Create exactly ONE personalised session for today ({date.today().isoformat()}) using only this athlete context:
Name: {athlete_name}
Selected sports: {selected_sports}
Saved athlete profile: {profile}
Recent completed training records: {training_rows[-30:]}
Recent recovery check-ins: {recovery_rows[-14:]}
Recent food records (including available estimated macros): {nutrition_rows[-30:]}
Recent drink records: {hydration_rows[-30:]}
Upcoming calendar events: {recent_events}
Use the sport, role, recent training load, recovery and upcoming events to choose suitable movements. Choose from this curated movement library when appropriate (do not force every movement into one session):\n{FF_EXERCISE_LIBRARY_TEXT} Do not ask the athlete to fill an experience questionnaire. Do not invent missing profile facts. If recovery looks poor or the calendar shows a demanding event soon, make the session lighter or recommend a recovery-focused session.
Choose the number of exercises, sets/repetitions, activity durations and rest intervals dynamically for this athlete and this day's needs; none of those counts or timings are fixed. The planned session should be at least 20 minutes overall when the athlete is ready for training, with no arbitrary fixed upper duration: choose a sensible, age-appropriate length from readiness, recent workload, recovery and schedule. If recovery, illness, pain, a demanding event or other safety context makes a full session unsuitable, do not force the 20-minute minimum; explain and offer rest or a lighter recovery option instead. Include an appropriate warm-up, main activity and cool-down. Use simple low-risk movements, clear setup instructions and a comfortable pace. No maximal effort, heavy lifting, dangerous drills, forced stretching, training through pain, weight-loss/body-shaping goals, or exercise-as-punishment. For a youth athlete, use age-appropriate bodyweight/skill/mobility work and recommend a parent/guardian or qualified coach for injury or medical concerns. Do not prescribe rehabilitation. The timer is a guide, not a demand; athlete may pause or stop at any time. Return valid JSON only.'''
                try:
                    with st.spinner("FUEL FORGE AI is preparing today's personalised session..."):
                        generated = _extract_json_payload(_gemini_request(workout_prompt))
                    raw_steps = generated.get("steps", []) if isinstance(generated, dict) else []
                    safe_steps = []
                    allowed_phases = {"warm-up", "exercise", "cool-down", "rest"}
                    for raw_step in raw_steps[:60]:
                        if not isinstance(raw_step, dict):
                            continue
                        name = str(raw_step.get("name", "")).strip()[:100]
                        instructions = str(raw_step.get("instructions", "")).strip()[:600]
                        phase = str(raw_step.get("phase", "Exercise")).strip().title()
                        phase_key = phase.casefold()
                        if phase_key not in allowed_phases or not name or not instructions:
                            continue
                        try:
                            duration_seconds = max(20, min(600, int(raw_step.get("duration_seconds", 60))))
                            rest_seconds = max(0, min(300, int(raw_step.get("rest_seconds", 30))))
                        except (TypeError, ValueError):
                            duration_seconds, rest_seconds = 60, 30
                        safe_steps.append({
                            "phase": phase,
                            "name": name,
                            "instructions": instructions,
                            "duration_seconds": duration_seconds,
                            "rest_seconds": rest_seconds,
                        })
                    # Turn each planned between-exercise rest into its own timed step.
                    timed_steps = []
                    for idx, step in enumerate(safe_steps):
                        timed_steps.append(step)
                        next_is_cooldown = idx + 1 < len(safe_steps) and safe_steps[idx + 1]["phase"].casefold() == "cool-down"
                        if step["phase"].casefold() == "exercise" and step.get("rest_seconds", 0) > 0 and not next_is_cooldown:
                            timed_steps.append({
                                "phase": "Rest",
                                "name": "Recovery break",
                                "instructions": "Rest, breathe comfortably and take a drink if you are thirsty. Continue only when ready; extend the break or stop if needed.",
                                "duration_seconds": step["rest_seconds"],
                                "rest_seconds": 0,
                            })
                    safe_steps = timed_steps
                    planned_seconds = sum(int(x.get("duration_seconds", 0)) for x in safe_steps)
                    recovery_override = any(
                        str(row.get("soreness_level", "")).casefold() in {"high"}
                        or str(row.get("energy_level", "")).casefold() in {"very low", "low"}
                        for row in _read_logs("recovery")[-1:]
                    )
                    if today_ai_workout_exists:
                        st.info("You already have a completed AI-guided workout recorded for today. FUEL FORGE keeps one workout plan per day.")
                    elif not safe_steps or not any(x["phase"].casefold() == "exercise" for x in safe_steps):
                        st.error("FUEL FORGE AI could not create a complete session. Please try again.")
                    elif planned_seconds < 1200 and not recovery_override:
                        st.error("The generated plan is shorter than 20 minutes. No short plan was loaded; ask AI to rebuild a suitable session.")
                    else:
                        if safe_steps[0]["phase"].casefold() != "warm-up":
                            safe_steps.insert(0, {
                                "phase": "Warm-up", "name": "Gentle warm-up",
                                "instructions": "Begin with easy, comfortable movement and prepare gradually. Stop if anything feels painful.",
                                "duration_seconds": 45, "rest_seconds": 15,
                            })
                        if safe_steps[-1]["phase"].casefold() != "cool-down":
                            safe_steps.append({
                                "phase": "Cool-down", "name": "Gentle cool-down",
                                "instructions": "Slow down, breathe comfortably and finish with gentle, pain-free movement.",
                                "duration_seconds": 45, "rest_seconds": 10,
                            })
                        st.session_state.ff_ai_workout_session = {
                            "title": str(generated.get("title", "Today's personalised workout"))[:120],
                            "sport": str(generated.get("sport") or (selected_sports[0] if selected_sports else "General fitness"))[:80],
                            "steps": safe_steps,
                            "started_at": datetime.now().isoformat(timespec="minutes"),
                            "step_index": 0,
                        }
                        st.rerun()
                except Exception as exc:
                    st.error(f"Could not prepare today's workout ({type(exc).__name__}). Check the Gemini connection and try again.")

        active_session = st.session_state.get("ff_ai_workout_session")
        if active_session:
            steps = active_session.get("steps", [])
            step_index = max(0, min(int(active_session.get("step_index", 0)), len(steps)-1))
            current_step = steps[step_index]
            st.markdown(
                f'<div class="info-card" style="padding:20px">'
                f'<div style="color:#8fd0ff;font-size:11px;font-weight:900;letter-spacing:1.5px">TODAY\'S AI-GENERATED SESSION</div>'
                f'<div style="color:#f4f8fc;font-size:25px;font-weight:850;margin:7px 0">{html.escape(active_session.get("title", "Today's workout"))}</div>'
                f'<div style="color:#aabbd0;font-size:12px">{html.escape(active_session.get("sport", "Training"))} · Step {step_index+1} of {len(steps)}</div>'
                f'</div>',
                unsafe_allow_html=True,
            )
            st.progress((step_index + 1) / max(1, len(steps)))
            st.markdown(
                f'<div style="border:1px solid rgba(125,190,245,.28);border-radius:18px;padding:22px;'
                f'background:linear-gradient(145deg,rgba(14,30,48,.88),rgba(8,14,24,.94));margin:12px 0">'
                f'<div style="color:#83c6ff;font-size:11px;font-weight:900;letter-spacing:1.5px">{html.escape(current_step["phase"].upper())}</div>'
                f'<div style="font-size:27px;font-weight:850;color:#f5f8fc;margin:9px 0">{html.escape(current_step["name"])}</div>'
                f'<div style="color:#c4d0dc;font-size:14px;line-height:1.65">{html.escape(current_step["instructions"])}</div>'
                f'<div style="display:flex;gap:22px;flex-wrap:wrap;margin-top:16px;color:#9bcfff;font-size:13px;font-weight:800">'
                f'<span>⏱ {current_step["duration_seconds"]} sec</span><span>REST · {current_step["rest_seconds"]} sec as needed</span></div></div>',
                unsafe_allow_html=True,
            )
            timer_seconds = int(current_step["duration_seconds"])
            components.html(
                f'''<div style="font-family:Arial,sans-serif;text-align:center;color:#eaf4ff;background:rgba(8,15,25,.55);border:1px solid rgba(125,190,245,.22);border-radius:15px;padding:15px">
                <div style="font-size:10px;letter-spacing:2px;color:#8fcaff;font-weight:800">STEP TIMER</div>
                <div id="ff-workout-timer" style="font-size:42px;font-weight:850;margin:5px 0">00:00</div>
                <div id="ff-workout-timer-note" style="font-size:11px;color:#9eafc1">Timer is a guide — pause or stop whenever needed.</div>
                <script>
                (function(){{
                  let remaining={timer_seconds};
                  const display=document.getElementById('ff-workout-timer');
                  const note=document.getElementById('ff-workout-timer-note');
                  const tick=()=>{{
                    const mm=Math.floor(remaining/60), ss=remaining%60;
                    display.textContent=String(mm).padStart(2,'0')+':'+String(ss).padStart(2,'0');
                    if(remaining<=0){{note.textContent='Time reached. Take your time, then continue when ready.';return;}}
                    remaining-=1; window.setTimeout(tick,1000);
                  }};
                  tick();
                }})();
                </script></div>''',
                height=135,
                scrolling=False,
            )
            is_exercise_step = current_step.get("phase", "").casefold() == "exercise"
            if is_exercise_step:
                st.markdown("#### HOW DID THIS EXERCISE FEEL?")
                feedback_col, effort_col = st.columns(2, gap="medium")
                with feedback_col:
                    exercise_feel = st.select_slider(
                        "Exercise experience",
                        options=["Too easy", "Comfortable", "Challenging", "Too difficult", "Pain or discomfort"],
                        value="Comfortable",
                        key=f"ff_exercise_feel_{step_index}",
                    )
                with effort_col:
                    exercise_energy = st.select_slider(
                        "How do you feel now?",
                        options=["Low energy", "A little tired", "Good", "Energetic"],
                        value="Good",
                        key=f"ff_exercise_energy_{step_index}",
                    )
                exercise_note = st.text_input(
                    "Anything to tell your AI coach? (optional)",
                    key=f"ff_exercise_note_{step_index}",
                    placeholder="For example: balance felt difficult...",
                )
                if exercise_feel == "Pain or discomfort":
                    st.warning("Stop this activity. Do not push through pain. Tell a parent/guardian or qualified coach, and seek medical advice if needed.")
            else:
                exercise_feel, exercise_energy, exercise_note = None, None, ""

            if step_index < len(steps) - 1:
                next_label = "REST COMPLETE · NEXT  →" if current_step.get("phase", "").casefold() == "rest" else ("SAVE FEEDBACK & NEXT  →" if is_exercise_step else "STEP COMPLETE · NEXT  →")
                if st.button(next_label, key=f"ff_workout_next_{step_index}", use_container_width=True):
                    if is_exercise_step:
                        feedback_rows = active_session.setdefault("exercise_feedback", [])
                        feedback_rows = [row for row in feedback_rows if row.get("step_index") != step_index]
                        feedback_rows.append({
                            "step_index": step_index,
                            "exercise": current_step.get("name", "Exercise"),
                            "feeling": exercise_feel,
                            "energy": exercise_energy,
                            "notes": exercise_note[:300],
                        })
                        active_session["exercise_feedback"] = feedback_rows
                    active_session["step_index"] = step_index + 1
                    st.session_state.ff_ai_workout_session = active_session
                    st.rerun()
            else:
                st.markdown("#### HOW WAS YOUR DAY?")
                day_feel = st.select_slider(
                    "Overall day",
                    options=["Difficult", "Okay", "Good", "Great"],
                    value="Good",
                    key="ff_workout_day_feel",
                )
                day_energy = st.select_slider(
                    "Overall energy",
                    options=["Very low", "Low", "Okay", "Good", "High"],
                    value="Good",
                    key="ff_workout_day_energy",
                )
                day_note = st.text_input(
                    "Anything else your AI coach should know? (optional)",
                    key="ff_workout_day_note",
                    placeholder="School, sleep, stress, soreness, schedule changes...",
                )
                if st.button("SAVE FEEDBACK & COMPLETE TODAY'S WORKOUT  ✓", key="ff_workout_finish", use_container_width=True):
                    total_seconds = sum(int(x.get("duration_seconds", 0)) for x in steps)
                    total_minutes = max(1, round(total_seconds / 60))
                    step_names = ", ".join(x.get("name", "Exercise") for x in steps)
                    completed_title = str(active_session.get("title") or "Today's workout")
                    _save_log("training", {
                        "sport": active_session.get("sport", "General fitness"),
                        "session_date": date.today().isoformat(),
                        "duration_minutes": total_minutes,
                        "session_type": "AI-guided workout",
                        "notes": (
                            f"Completed AI session: {completed_title}. Steps: {step_names}. "
                            f"Exercise feedback: {json.dumps(active_session.get('exercise_feedback', []), ensure_ascii=False)}. "
                            f"Day feedback: {day_feel}; energy: {day_energy}; notes: {day_note[:400]}"
                        ),
                    })
                    _save_log("recovery", {
                        "sleep_minutes": None,
                        "sleep_quality": "Not reported",
                        "energy_level": day_energy,
                        "soreness_level": "Not reported",
                        "stress_level": "Not reported",
                        "log_date": date.today().isoformat(),
                        "notes": f"Post-workout day check-in: {day_feel}. {day_note[:400]}",
                    })
                    st.session_state.ff_athlete_data_revision = int(st.session_state.get("ff_athlete_data_revision", 0)) + 1
                    st.session_state.pop("ff_ai_workout_session", None)
                    st.session_state.ff_ai_workout_completed_today = date.today().isoformat()
                    st.success("TODAY'S WORKOUT COMPLETED. Your session has been saved to training history.")
                    st.rerun()
            if st.button("END SESSION", key="ff_workout_end_session"):
                st.session_state.pop("ff_ai_workout_session", None)
                st.rerun()
        elif today_ai_workout_exists or st.session_state.get("ff_ai_workout_completed_today") == date.today().isoformat():
            st.success("TODAY'S WORKOUT COMPLETED. Your session is saved in Training Planner and AI coaching context. One workout plan is provided per day.")

        st.divider()
        st.markdown('<div style="color:#8fcaff;font-size:12px;font-weight:900;letter-spacing:1.4px">NEED A CHANGE?</div>', unsafe_allow_html=True)
        st.caption("Ask FUEL FORGE AI to adjust your sport focus, session length or today's plan. It will use your saved athlete data.")
        if st.button("ASK AI TO PLAN YOUR TRAINING  →", key="exercise_open_ai_training", use_container_width=True):
            st.session_state.ff_ai_pending_prompt = (
                "I want FUEL FORGE AI to help me plan my training and nutrition. "
                "Start by asking me one friendly, open-ended question about what I want to achieve "
                "and what I want to work on. Do not generate a workout yet. Use my saved athlete profile "
                "and selected sports, and ask only the next essential question when needed."
            )
            st.session_state.dashboard_view = "ai_coaching"
            st.rerun()
    elif view == "performance":
        st.markdown("""
        <div style="padding:8px 0 24px">
          <div style="font-size:11px;letter-spacing:3px;font-weight:900;color:#83c6ff">FUEL FORGE · ATHLETE WORKSPACE</div>
          <h1 style="font-size:clamp(34px,4.5vw,56px);font-weight:950;color:#f3f8ff;margin:12px 0 8px">PERFORMANCE CENTRE</h1>
          <p style="font-size:14px;color:#aabbd0;margin:0">Choose a section to explore your athlete records and progress.</p>
        </div>
        """, unsafe_allow_html=True)

        st.markdown("""
        <style>
        .ff-performance-option {
            min-height:230px;padding:22px 18px;border-radius:20px;
            border:1px solid rgba(105,180,245,.25);
            background:radial-gradient(ellipse at 75% 12%,rgba(35,145,235,.15),transparent 48%),
                       linear-gradient(145deg,rgba(13,29,48,.96),rgba(6,13,24,.98));
            box-shadow:0 12px 28px rgba(0,0,0,.24),inset 0 1px rgba(255,255,255,.04);
            display:flex;flex-direction:column;justify-content:space-between;
            transition:transform .22s ease,border-color .22s ease,box-shadow .22s ease;
        }
        .ff-performance-option:hover {
            transform:translateY(-5px);border-color:rgba(90,185,255,.8);
            box-shadow:0 0 25px rgba(30,145,240,.18),0 16px 32px rgba(0,0,0,.3);
        }
        .ff-performance-option h3 {color:#f0f7ff;font-size:20px;font-weight:900;margin:12px 0 8px}
        .ff-performance-option p {color:#9fb4ca;font-size:12px;line-height:1.5;margin:0}
        .ff-performance-option .ff-perf-icon {font-size:34px}
        .ff-performance-option .ff-perf-status {
            display:inline-block;margin-top:22px;padding:6px 10px;border-radius:20px;
            border:1px solid rgba(105,180,245,.25);background:rgba(40,135,220,.10);
            color:#8bcaff;font-size:9px;font-weight:900;letter-spacing:1.5px;
        }
        .ff-performance-option .ff-perf-ready {
            border-color:rgba(75,205,160,.28);background:rgba(35,175,125,.10);
            color:#8be6c1;
        }
        /* Nutrition and Hydration are full-card clickable surfaces. */
        [class*="st-key-ff_perf_card_"] button {
            min-height:230px !important;height:230px !important;
            white-space:pre-wrap !important;text-align:left !important;
            justify-content:space-between !important;align-items:flex-start !important;
            padding:22px 18px !important;border-radius:20px !important;
            border:1px solid rgba(105,180,245,.25) !important;
            background:radial-gradient(ellipse at 75% 12%,rgba(35,145,235,.15),transparent 48%),
                       linear-gradient(145deg,rgba(13,29,48,.96),rgba(6,13,24,.98)) !important;
            color:#eaf5ff !important;box-shadow:0 12px 28px rgba(0,0,0,.24) !important;
            font-weight:800 !important;line-height:1.55 !important;
        }
        [class*="st-key-ff_perf_card_"] button:hover {
            border-color:rgba(90,185,255,.8) !important;
            transform:translateY(-4px);
            box-shadow:0 0 25px rgba(30,145,240,.18),0 16px 32px rgba(0,0,0,.3) !important;
        }
        [class*="st-key-ff_perf_card_"] button p {
            white-space:pre-wrap !important;
        }
        </style>
        """, unsafe_allow_html=True)

        perf_options = [
            ("🥗", "NUTRITION", "Daily and monthly food analytics.", "performance_nutrition", True),
            ("💧", "HYDRATION", "Daily and monthly liquid intake.", "performance_hydration", True),
            ("⚖️", "PHYSICALITY", "Height, weight and measurement history.", "performance_physicality", True),
            ("🏋️", "GYM & TRAINING", "Minutes, completed sessions and activity trends.", "performance_training", True),
        ]
        # Keep all four cards in one equal-width row on desktop.
        # All four performance areas open dedicated reports inside Performance Centre.
        perf_cols = st.columns(4, gap="medium")
        for index, option in enumerate(perf_options):
            emoji, title, description, target_view, ready = option
            with perf_cols[index]:
                if ready:
                    st.markdown(
                        f'<div class="ff-performance-option" style="min-height:190px;padding:20px 18px">'
                        f'<div class="ff-perf-icon">{emoji}</div>'
                        f'<h3 style="margin:8px 0 12px;font-size:15px;letter-spacing:.8px">{html.escape(title)}</h3>'
                        f'<p style="margin:0;font-size:13px;line-height:1.55">{html.escape(description)}</p></div>',
                        unsafe_allow_html=True,
                    )
                    if st.button("OPEN REPORT  →", key=f"ff_perf_card_{index}", use_container_width=True):
                        st.session_state.dashboard_view = target_view
                        st.rerun()
                else:
                    st.markdown(
                        f'<div class="ff-performance-option"><div>'
                        f'<div class="ff-perf-icon">{emoji}</div><h3>{title}</h3>'
                        f'<p>{description}</p></div>'
                        f'<span class="ff-perf-status">UNDER DEVELOPMENT</span></div>',
                        unsafe_allow_html=True,
                    )



    elif view == "performance_physicality":
        st.markdown(
            '<div style="padding:8px 0 18px"><div style="font-size:11px;letter-spacing:3px;'
            'font-weight:900;color:#83c6ff">PERFORMANCE CENTRE · ATHLETE MEASUREMENTS</div>'
            '<h1 style="font-size:clamp(30px,4vw,48px);font-weight:950;color:#f3f8ff;margin:12px 0 8px">⚖️ PHYSICALITY</h1>'
            '<p style="font-size:14px;color:#aabbd0;margin:0">Your saved profile measurements and measurement history.</p></div>',
            unsafe_allow_html=True,
        )
        if st.button("← BACK TO PERFORMANCE CENTRE", key="ff_physicality_back"):
            st.session_state.dashboard_view = "performance"
            st.rerun()
        weight_rows = _read_logs("weight")
        current_weight = profile.get("weight_kg")
        current_height = profile.get("height_cm")
        latest_weight_row = max(weight_rows, key=lambda r: str(r.get("log_date", "")), default=None)
        if latest_weight_row and latest_weight_row.get("weight_kg") not in (None, ""):
            current_weight = latest_weight_row.get("weight_kg")
        m1, m2 = st.columns(2)
        m1.metric("LATEST SAVED WEIGHT", f"{float(current_weight):g} kg" if current_weight not in (None, "") else "Not recorded")
        m2.metric("PROFILE HEIGHT", f"{float(current_height):g} cm" if current_height not in (None, "") else "Not recorded")
        today = date.today()
        if today.day == 1:
            st.info("Monthly profile check-in: if you want to update your measurements, use My Athlete Profile. Measurement updates are optional.")
        st.caption("Measurements are personal records, not performance scores. No target or judgement is applied.")
        import pandas as pd
        weight_points = []
        for row in sorted(weight_rows, key=lambda r: str(r.get("log_date", ""))):
            try:
                weight_points.append({"Date": str(row.get("log_date", "")), "Weight (kg)": float(row.get("weight_kg"))})
            except (TypeError, ValueError):
                continue
        st.markdown("**WEIGHT HISTORY · DAILY RECORDS**")
        weight_frame = (pd.DataFrame(weight_points).set_index("Date") if weight_points
                        else pd.DataFrame({"Weight (kg)": [float("nan")]}, index=["No entries yet"]))
        st.line_chart(weight_frame, height=280)
        if weight_points:
            st.dataframe(pd.DataFrame(weight_points), use_container_width=True, hide_index=True)
        else:
            st.caption("Your graph is ready. It will plot saved measurements when you add them.")
        st.caption("Height is shown from the current athlete profile. Historical height entries are not available in the existing records.")

    elif view == "performance_training":
        st.markdown(
            '<div style="padding:8px 0 18px"><div style="font-size:11px;letter-spacing:3px;'
            'font-weight:900;color:#83c6ff">PERFORMANCE CENTRE · ACTIVITY DATA</div>'
            '<h1 style="font-size:clamp(30px,4vw,48px);font-weight:950;color:#f3f8ff;margin:12px 0 8px">🏋️ GYM & TRAINING</h1>'
            '<p style="font-size:14px;color:#aabbd0;margin:0">Completed sessions, activity minutes and available energy estimates.</p></div>',
            unsafe_allow_html=True,
        )
        if st.button("← BACK TO PERFORMANCE CENTRE", key="ff_training_report_back"):
            st.session_state.dashboard_view = "performance"
            st.rerun()
        import pandas as pd
        training_rows = _read_logs("training")
        nutrition_rows = _read_logs("nutrition")
        period = st.radio("REPORT PERIOD", ["DAILY", "MONTHLY"], horizontal=True, key="ff_training_report_period")
        if period == "DAILY":
            selected_day = st.date_input("SELECT DATE", value=date.today(), key="ff_training_report_day").isoformat()
            days = [selected_day]
        else:
            month_options = sorted({str(r.get("session_date", ""))[:7] for r in training_rows if re.match(r"^\d{4}-\d{2}", str(r.get("session_date", "")))})
            month_now = date.today().strftime("%Y-%m")
            if month_now not in month_options:
                month_options.append(month_now)
            chosen_month = st.selectbox("SELECT MONTH", sorted(set(month_options)), index=sorted(set(month_options)).index(month_now), key="ff_training_report_month")
            yy, mm = map(int, chosen_month.split("-"))
            days = [date(yy, mm, d).isoformat() for d in range(1, calendar.monthrange(yy, mm)[1] + 1)]
        rows_by_day = {d: [r for r in training_rows if str(r.get("session_date", ""))[:10] == d] for d in days}
        total_minutes = sum(int(r.get("duration_minutes", 0) or 0) for day_rows in rows_by_day.values() for r in day_rows)
        completed_sessions = sum(len(day_rows) for day_rows in rows_by_day.values())
        calorie_values = []
        for day_rows in rows_by_day.values():
            for row in day_rows:
                value = row.get("calories_burned_kcal", row.get("calories_burned"))
                try:
                    if value not in (None, ""):
                        calorie_values.append(float(value))
                except (TypeError, ValueError):
                    pass
        burned_total = sum(calorie_values) if calorie_values else None
        intake_total = 0.0
        intake_found = False
        for row in nutrition_rows:
            if str(row.get("log_date", ""))[:10] in set(days):
                try:
                    if row.get("calories_kcal") not in (None, ""):
                        intake_total += float(row["calories_kcal"])
                        intake_found = True
                except (TypeError, ValueError):
                    pass
        c1, c2, c3 = st.columns(3)
        c1.metric("TRAINING MINUTES", f"{total_minutes:,}")
        c2.metric("COMPLETED SESSIONS", f"{completed_sessions:,}")
        c3.metric("CALORIES BURNED", f"{burned_total:,.0f} kcal" if burned_total is not None else "Not recorded")
        if period == "DAILY":
            st.caption(f"Daily activity summary · {selected_day}")
        else:
            st.caption(f"Monthly activity summary · {chosen_month}")
        st.markdown("**TRAINING MINUTES · DAILY TREND**")
        trend = []
        for d in days:
            day_training = rows_by_day[d]
            trend.append({"Date": d[-2:], "Minutes": sum(int(r.get("duration_minutes", 0) or 0) for r in day_training) if day_training else None})
        trend_frame = (pd.DataFrame(trend).set_index("Date") if any(x["Minutes"] is not None for x in trend)
                       else pd.DataFrame({"Minutes": [float("nan")]}, index=["No entries yet"]))
        st.line_chart(trend_frame, height=230)
        if not any(x["Minutes"] is not None for x in trend):
            st.caption("No training records yet. This graph will fill as sessions are completed and saved.")
        st.markdown("**CALORIES INTAKE · DAILY TREND**")
        intake_points = []
        for d in days:
            vals = []
            for r in nutrition_rows:
                if str(r.get("log_date", ""))[:10] == d:
                    try:
                        if r.get("calories_kcal") not in (None, ""):
                            vals.append(float(r["calories_kcal"]))
                    except (TypeError, ValueError):
                        pass
            intake_points.append({"Date": d[-2:], "Calories intake (kcal)": sum(vals) if vals else None})
        intake_frame = (pd.DataFrame(intake_points).set_index("Date")
                        if any(x["Calories intake (kcal)"] is not None for x in intake_points)
                        else pd.DataFrame({"Calories intake (kcal)": [float("nan")]}, index=["No entries yet"]))
        st.line_chart(intake_frame, height=230)
        st.markdown("**CALORIES BURNED · DAILY TREND**")
        burn_points = []
        for d in days:
            vals = []
            for r in rows_by_day[d]:
                try:
                    v = r.get("calories_burned_kcal", r.get("calories_burned"))
                    if v not in (None, ""):
                        vals.append(float(v))
                except (TypeError, ValueError):
                    pass
            burn_points.append({"Date": d[-2:], "Calories burned (kcal)": sum(vals) if vals else None})
        burn_frame = (pd.DataFrame(burn_points).set_index("Date")
                      if any(x["Calories burned (kcal)"] is not None for x in burn_points)
                      else pd.DataFrame({"Calories burned (kcal)": [float("nan")]}, index=["No entries yet"]))
        st.line_chart(burn_frame, height=230)
        if not any(x["Calories burned (kcal)"] is not None for x in burn_points):
            st.caption("Calories burned appear only when a saved training record contains a supported estimate; no values are invented.")
        st.markdown("**NET RECORDED DIFFERENCE · INTAKE MINUS BURNED**")
        if intake_found and burned_total is not None:
            st.metric("RECORDED DIFFERENCE", f"{intake_total - burned_total:+,.0f} kcal")
            st.caption("This is a simple arithmetic comparison of logged estimates, not a health target or a recommendation to eat more or less.")
        else:
            st.caption("A net comparison is unavailable until both intake and burned estimates are recorded for this period.")
        net_points = []
        for intake_point, burn_point in zip(intake_points, burn_points):
            intake_value = intake_point["Calories intake (kcal)"]
            burn_value = burn_point["Calories burned (kcal)"]
            net_points.append({
                "Date": intake_point["Date"],
                "Net recorded difference (kcal)": (intake_value - burn_value)
                    if intake_value is not None and burn_value is not None else None
            })
        net_frame = (pd.DataFrame(net_points).set_index("Date")
                     if any(point["Net recorded difference (kcal)"] is not None for point in net_points)
                     else pd.DataFrame({"Net recorded difference (kcal)": [float("nan")]}, index=["No entries yet"]))
        st.line_chart(net_frame, height=250)
        st.caption("Values above zero mean recorded intake estimates are higher; values below zero mean recorded burn estimates are higher. Missing data stays blank.")
        if training_rows:
            st.markdown("**SAVED TRAINING RECORDS**")
            shown = [r for r in training_rows if str(r.get("session_date", ""))[:10] in set(days)]
            if shown:
                st.dataframe(pd.DataFrame([{"Date": r.get("session_date"), "Activity": r.get("sport"), "Minutes": r.get("duration_minutes"), "Type": r.get("session_type", "Session")} for r in shown]), use_container_width=True, hide_index=True)
            else:
                st.caption("No training records for this period.")
        st.caption("Reports use saved records only. Activities performed outside the app appear after the athlete logs them or connects a supported activity source.")

    elif view in ("performance_nutrition", "performance_hydration"):
        report_kind = "nutrition" if view == "performance_nutrition" else "hydration"
        report_title = "NUTRITION REPORTS" if report_kind == "nutrition" else "HYDRATION REPORTS"
        report_icon = "🥗" if report_kind == "nutrition" else "💧"
        st.markdown(
            f'<div style="padding:8px 0 18px"><div style="font-size:11px;letter-spacing:3px;'
            f'font-weight:900;color:#83c6ff">PERFORMANCE CENTRE · DATA ARCHIVE</div>'
            f'<h1 style="font-size:clamp(30px,4vw,48px);font-weight:950;color:#f3f8ff;'
            f'margin:12px 0 8px">{report_icon} {report_title}</h1>'
            f'<p style="font-size:14px;color:#aabbd0;margin:0">Your saved records, trends and history in one place.</p></div>',
            unsafe_allow_html=True,
        )
        if st.button("← BACK TO PERFORMANCE CENTRE", key=f"ff_{report_kind}_report_back"):
            st.session_state.dashboard_view = "performance"
            st.rerun()

        period = st.radio(
            "REPORT PERIOD", ["DAILY", "MONTHLY"],
            horizontal=True, key=f"ff_{report_kind}_report_period"
        )
        import pandas as pd
        all_rows = _read_logs(report_kind)
        available_months = sorted({
            str(row.get("log_date", ""))[:7] for row in all_rows
            if re.match(r"^\d{4}-\d{2}", str(row.get("log_date", "")))
        })
        current_month = date.today().strftime("%Y-%m")
        if current_month not in available_months:
            available_months.append(current_month)
        available_months = sorted(set(available_months))

        if period == "DAILY":
            selected_day = st.date_input(
                "SELECT DATE", value=date.today(),
                key=f"ff_{report_kind}_report_day"
            )
            selected_rows = [
                row for row in all_rows
                if str(row.get("log_date", "")) == selected_day.isoformat()
            ]
            if report_kind == "nutrition":
                fields = [
                    ("Calories", "calories_kcal", "kcal"),
                    ("Protein", "protein_g", "g"),
                    ("Carbohydrates", "carbohydrates_g", "g"),
                    ("Fats", "fats_g", "g"),
                ]
                totals = {}
                for label, field, unit in fields:
                    vals = []
                    for row in selected_rows:
                        try:
                            if row.get(field) not in (None, ""):
                                vals.append(float(row[field]))
                        except (TypeError, ValueError):
                            pass
                    totals[label] = sum(vals) if vals else None
                metric_cols = st.columns(4)
                for col, (label, field, unit) in zip(metric_cols, fields):
                    value = totals[label]
                    col.metric(label.upper(), f"{value:,.0f} {unit}" if value is not None else "No estimate")
                st.caption("Daily totals from saved food entries. Unestimated values are not filled in.")
                if selected_rows:
                    chart_rows = []
                    for row in sorted(selected_rows, key=lambda x: str(x.get("logged_at", ""))):
                        stamp = str(row.get("logged_at", ""))[-8:-3] or "Entry"
                        chart_rows.append({
                            "Entry": stamp,
                            **{label: (float(row[field]) if row.get(field) not in (None, "") else None)
                               for label, field, unit in fields}
                        })
                    frame = pd.DataFrame(chart_rows).set_index("Entry")
                else:
                    frame = pd.DataFrame({label: [float("nan")] for label, field, unit in fields}, index=["No entries yet"])
                for label, field, unit in fields:
                    st.markdown(f"**{label.upper()} · DAILY GRAPH**")
                    st.line_chart(frame[[label]], height=230)
                st.markdown("**ALL NUTRITION METRICS · DAILY OVERVIEW**")
                st.line_chart(frame, height=300)
                if not selected_rows:
                    st.caption("No food records saved for this date yet. Graphs are ready and will populate from saved food entries.")
                st.markdown("**SAVED FOOD RECORDS**")
                if selected_rows:
                    for row in selected_rows:
                        st.write(
                            f"🥗 **{row.get('food_name', 'Food')}** · {row.get('meal_type', 'Meal')} · "
                            f"{row.get('calories_kcal') or '—'} kcal"
                        )
                else:
                    st.caption("Your food entries will appear here after they are saved.")
            else:
                total_ml = sum(int(row.get("amount_ml", 0) or 0) for row in selected_rows)
                st.metric("TOTAL RECORDED LIQUID", f"{total_ml:,} ml")
                if selected_rows:
                    chart_data = []
                    running = 0
                    for idx, row in enumerate(sorted(selected_rows, key=lambda x: str(x.get("logged_at", ""))),1):
                        running += int(row.get("amount_ml", 0) or 0)
                        chart_data.append({"Entry": f"Entry {idx}", "Cumulative intake (ml)": running})
                    st.markdown("**DAILY HYDRATION · CUMULATIVE LINE GRAPH**")
                    st.line_chart(pd.DataFrame(chart_data).set_index("Entry"), height=300)
                    st.markdown("**SAVED DRINK RECORDS**")
                    for row in selected_rows:
                        st.write(f"💧 **{row.get('beverage', 'Drink')}** · {int(row.get('amount_ml',0) or 0):,} ml")
                else:
                    st.markdown("**DAILY HYDRATION · CUMULATIVE LINE GRAPH**")
                    st.line_chart(pd.DataFrame({"Cumulative intake (ml)": [float("nan")]}, index=["No entries yet"]), height=300)
                    st.caption("No hydration records saved for this date yet. The graph will populate when drinks are logged.")
        else:
            selected_month = st.selectbox(
                "SELECT MONTH", available_months,
                index=available_months.index(current_month) if current_month in available_months else len(available_months)-1,
                key=f"ff_{report_kind}_report_month"
            )
            year_num, month_num = (int(x) for x in selected_month.split("-"))
            last_day = calendar.monthrange(year_num, month_num)[1]
            monthly_points = []
            for day_num in range(1, last_day + 1):
                day_date = date(year_num, month_num, day_num).isoformat()
                day_rows = [r for r in all_rows if str(r.get("log_date", "")) == day_date]
                point = {"Date": f"{day_num:02d}"}
                if report_kind == "nutrition":
                    for label, field, unit in [
                        ("Calories (kcal)", "calories_kcal", "kcal"),
                        ("Protein (g)", "protein_g", "g"),
                        ("Carbohydrates (g)", "carbohydrates_g", "g"),
                        ("Fats (g)", "fats_g", "g"),
                    ]:
                        values = []
                        for row in day_rows:
                            try:
                                if row.get(field) not in (None, ""):
                                    values.append(float(row[field]))
                            except (TypeError, ValueError):
                                pass
                        point[label] = sum(values) if values else None
                else:
                    point["Liquid intake (ml)"] = (
                        sum(int(r.get("amount_ml", 0) or 0) for r in day_rows)
                        if day_rows else None
                    )
                monthly_points.append(point)
            month_frame = pd.DataFrame(monthly_points).set_index("Date")
            st.caption(f"Daily saved totals · {calendar.month_name[month_num]} {year_num}")
            for column in month_frame.columns:
                st.markdown(f"**{column.upper()} · MONTHLY LINE GRAPH**")
                st.line_chart(month_frame[[column]], height=240)
            if month_frame.dropna(how="all").empty:
                st.caption("No saved records are available for this month yet. Empty graphs are displayed until records arrive.")
        st.caption("Reports use saved records only. Missing estimates and unlogged days are not invented.")

    elif view == "ai_coaching":
        # Welcome-first AI workspace. Once the athlete sends a message, switch
        # to a conventional conversation: AI left, athlete right.
        if not AI_BACKGROUND_PATH.exists():
            st.error("AI background.png was not found. Place it inside the assets folder.")
            st.stop()
        ai_background_base64 = base64.b64encode(AI_BACKGROUND_PATH.read_bytes()).decode("utf-8")
        st.markdown("""
        <style>
        [data-testid="stAppViewContainer"], [data-testid="stMain"],
        [data-testid="stMainBlockContainer"] {
            background:transparent !important; background-image:none !important;
        }
        /* AI Coaching uses its own existing artwork; all other logged-in pages
           continue to use the Arena background. Keep the image subtle. */
        .stApp::before {
            background-image: url("data:image/png;base64,__AI_BACKGROUND_BASE64__") !important;
            background-size:cover !important;
            background-position:center !important;
            background-repeat:no-repeat !important;
            opacity:.15 !important;
        }
        [data-testid="stHeader"] {background:transparent !important;}
        .block-container {max-width:100% !important;width:100% !important;padding:1.1rem clamp(22px,3.2vw,64px) 8rem !important;}
        .ff-ai-top {display:flex;align-items:center;gap:16px;margin:4px 0 0;padding-bottom:16px;border-bottom:1px solid rgba(170,190,220,.12);}
        .ff-ai-back [data-testid="stButton"] button{width:46px!important;height:42px!important;min-height:42px!important;border:0!important;background:transparent!important;color:#f4f8ff!important;font-size:30px!important;padding:0!important;}
        .ff-ai-back [data-testid="stButton"] button:hover{color:#168cff!important;background:rgba(20,130,255,.10)!important;}
        .ff-ai-top-title {font-size:25px;font-weight:800;letter-spacing:-.6px;color:#f7f9ff;}
        .ff-ai-top-title span {color:#168cff;text-shadow:0 0 15px rgba(0,130,255,.6);}
        .ff-ai-welcome {min-height:34vh;display:flex;flex-direction:column;align-items:center;justify-content:center;text-align:center;padding:8px 10px 18px;margin-top:0;}
        .ff-ai-welcome h1 {font-size:clamp(30px,3.1vw,46px);font-weight:500;color:#f7f9ff;margin:0 0 18px;letter-spacing:-1.2px;}
        .ff-ai-welcome h1 span {color:#168cff;font-weight:750;text-shadow:0 0 8px rgba(0,132,255,.55),0 0 22px rgba(0,132,255,.38),0 0 38px rgba(0,132,255,.18);}
        .ff-ai-welcome p {font-size:clamp(16px,1.5vw,22px);color:#aebed2;margin:0 0 42px;}
        .ff-ai-arc {width:min(560px,66vw);height:28px;border-top:2px solid #168cff;border-radius:50%;filter:drop-shadow(0 0 10px #168cff);opacity:.85;margin-top:24px;}
        .ff-ai-chat-title {font-size:25px;font-weight:800;color:#f7f9ff;margin:4px 0 18px;}
        div[data-testid="stChatMessage"] > div:last-child {min-width:0!important;}
        [data-testid="stMainBlockContainer"] {padding-top:0!important;}
        /* Compact chat bubbles: assistant stays left, athlete stays right. */
        div[data-testid="stChatMessage"] {
            display:flex!important; width:fit-content!important;
            max-width:min(64%,760px)!important; min-width:0!important;
            border-radius:17px!important; padding:10px 14px!important;
            margin:7px 0 11px!important; color:#f3f7ff!important;
            font-size:14px!important; line-height:1.48!important;
            backdrop-filter:blur(18px)!important;
        }
        div[data-testid="stChatMessage"] [data-testid*="Avatar"],
        div[data-testid="stChatMessage"] [data-testid*="avatar"] {display:none!important;width:0!important;min-width:0!important;}
        div[data-testid="stChatMessage"]:has([data-testid="chatAvatarIcon-assistant"]) {
            align-self:flex-start!important; justify-self:start!important; margin-left:0!important; margin-right:auto!important;
            border:1px solid rgba(45,170,255,.72)!important;
            background:linear-gradient(135deg,rgba(5,35,65,.48),rgba(2,14,30,.52))!important;
            box-shadow:0 0 18px rgba(0,130,255,.16),inset 0 0 20px rgba(35,145,255,.07)!important;
        }
        div[data-testid="stChatMessage"]:has([data-testid="chatAvatarIcon-user"]) {
            align-self:flex-end!important; justify-self:end!important; margin-left:auto!important; margin-right:0!important;
            border:1px solid rgba(190,198,210,.25)!important;
            background:linear-gradient(135deg,rgba(65,69,78,.94),rgba(35,38,45,.96))!important;
        }
        div[data-testid="stChatMessage"][aria-label="assistant"] {align-self:flex-start!important;justify-self:start!important;margin-left:0!important;margin-right:auto!important;border:1px solid rgba(45,170,255,.72)!important;background:rgba(3,24,46,.55)!important;}
        div[data-testid="stChatMessage"][aria-label="user"] {align-self:flex-end!important;justify-self:end!important;margin-left:auto!important;margin-right:0!important;background:rgba(52,56,64,.96)!important;}
        /* White outer pill stays full-size; the actual typing field fills its interior. */
        div[data-testid="stChatInput"] {
            position:fixed!important; bottom:18px!important;
            left:10%!important; width:80%!important;
            min-height:60px!important; height:60px!important;
            box-sizing:border-box!important;
            border:1px solid #ffffff!important; border-radius:999px!important;
            background:#ffffff!important; padding:5px 10px!important;
            box-shadow:0 7px 24px rgba(0,0,0,.30)!important; z-index:999!important;
            display:flex!important; align-items:center!important;
        }
        div[data-testid="stChatInput"] > div {
            display:flex!important; flex:1 1 auto!important; width:100%!important;
            min-width:0!important; height:48px!important; min-height:48px!important;
            align-items:center!important; background:#ffffff!important;
            border:0!important; border-radius:999px!important; box-shadow:none!important;
        }
        div[data-testid="stChatInput"] form,
        div[data-testid="stChatInput"] [data-baseweb="textarea"],
        div[data-testid="stChatInput"] [data-testid="stChatInputSubmitButton"] {
            box-sizing:border-box!important;
        }
        div[data-testid="stChatInput"] [data-baseweb="textarea"] {
            flex:1 1 auto!important; width:100%!important; min-width:0!important;
            background:#ffffff!important; border:0!important; box-shadow:none!important;
        }
        div[data-testid="stChatInput"] textarea {
            display:block!important; width:100%!important; min-width:0!important;
            flex:1 1 auto!important; box-sizing:border-box!important;
            color:#111111!important; -webkit-text-fill-color:#111111!important;
            background:#ffffff!important; min-height:44px!important; height:44px!important;
            max-height:44px!important; padding:11px 14px!important;
            line-height:22px!important; font-size:16px!important;
            caret-color:#111111!important; overflow-y:auto!important;
        }
        div[data-testid="stChatInput"] textarea::placeholder {color:#555b65!important;opacity:1!important;}
        div[data-testid="stChatInput"] button {
            flex:0 0 40px!important; border-radius:50%!important;
            min-width:40px!important; width:40px!important;
            min-height:40px!important; height:40px!important; margin-left:8px!important;
            background:#1675ed!important; color:white!important; border:0!important;
        }
        [data-testid="stBottom"] {background:transparent!important;}
        [data-testid="stBottom"] > div {background:transparent!important;}
        @media(max-width:760px){.block-container{padding-left:1rem!important;padding-right:1rem!important}.ff-ai-welcome{min-height:42vh}div[data-testid="stChatMessage"]{max-width:88%!important}div[data-testid="stChatInput"]{left:5%!important;width:90%!important;bottom:10px!important;min-height:60px!important;height:60px!important}}
        /* Refined floating composer: compact centered typing lane inside the full white pill. */
        div[data-testid="stChatInput"] {
            bottom:30px!important;
            min-height:60px!important;height:60px!important;
            padding:5px 12px!important;
        }
        div[data-testid="stChatInput"] > div {
            width:52%!important;max-width:760px!important;min-width:420px!important;
            flex:0 1 52%!important;margin:0 auto!important;
            height:46px!important;min-height:46px!important;
        }
        div[data-testid="stChatInput"] form {
            width:100%!important;max-width:100%!important;margin:0 auto!important;
        }
        div[data-testid="stChatInput"] [data-baseweb="textarea"] {
            min-width:0!important;flex:1 1 auto!important;
        }
        div[data-testid="stChatInput"] textarea {
            min-height:42px!important;height:42px!important;max-height:42px!important;
            padding:10px 12px!important;font-size:14px!important;line-height:20px!important;
        }
        div[data-testid="stChatInput"] button {
            flex:0 0 36px!important;width:36px!important;min-width:36px!important;
            height:36px!important;min-height:36px!important;margin-left:6px!important;
        }
        @media(max-width:760px){
            div[data-testid="stChatInput"]{bottom:18px!important;left:5%!important;width:90%!important;}
            div[data-testid="stChatInput"] > div{width:88%!important;min-width:0!important;flex:0 1 88%!important;}
        }
        /* Final composer geometry: outer white pill matches the typing lane and floats higher. */
        div[data-testid="stChatInput"] {
            left:50%!important;
            transform:translateX(-50%)!important;
            width:52%!important;
            max-width:760px!important;
            min-width:420px!important;
            bottom:60px!important;
            height:60px!important;
            min-height:60px!important;
            padding:5px 10px!important;
            background:#ffffff!important;
            border:1px solid #ffffff!important;
            border-radius:999px!important;
        }
        div[data-testid="stChatInput"] > div {
            width:100%!important;
            max-width:none!important;
            min-width:0!important;
            flex:1 1 100%!important;
            margin:0!important;
            height:46px!important;
            min-height:46px!important;
        }
        div[data-testid="stChatInput"] form {
            width:100%!important;
            max-width:100%!important;
            margin:0!important;
        }
        div[data-testid="stChatInput"] [data-baseweb="textarea"] {
            width:100%!important;
            min-width:0!important;
            flex:1 1 auto!important;
        }
        @media(max-width:760px){
            div[data-testid="stChatInput"] {
                left:50%!important; transform:translateX(-50%)!important;
                width:90%!important; min-width:0!important; max-width:90%!important;
                bottom:60px!important;
            }
            div[data-testid="stChatInput"] > div {width:100%!important;min-width:0!important;flex:1 1 100%!important;}
        }
        /* Align each bubble to the outer edge of its half-width chat lane. */
        div[data-testid="stChatMessage"] {
            display:flex!important; width:fit-content!important; max-width:94%!important;
            min-width:0!important; margin:8px 0 12px!important;
            box-sizing:border-box!important;
        }
        div[data-testid="stChatMessage"] > div:last-child {min-width:0!important;}
        div[data-testid="stVerticalBlock"] > div:has(> div[data-testid="stChatMessage"]:has([data-testid="chatAvatarIcon-assistant"])) {
            display:flex!important; justify-content:flex-start!important; width:100%!important;
        }
        div[data-testid="stVerticalBlock"] > div:has(> div[data-testid="stChatMessage"]:has([data-testid="chatAvatarIcon-user"])) {
            display:flex!important; justify-content:flex-end!important; width:100%!important;
        }
        div[data-testid="stChatMessage"]:has([data-testid="chatAvatarIcon-assistant"]) {margin-right:auto!important;margin-left:0!important;}
        div[data-testid="stChatMessage"]:has([data-testid="chatAvatarIcon-user"]) {margin-left:auto!important;margin-right:0!important;}
        /* Composer is centred in the available page width and never clipped. */
        div[data-testid="stChatInput"] {
            position:fixed!important; left:50%!important; transform:translateX(-50%)!important;
            width:min(78vw,980px)!important; max-width:calc(100vw - 36px)!important;
            min-width:0!important; bottom:18px!important; height:60px!important; min-height:60px!important;
            padding:5px 10px!important; box-sizing:border-box!important;
            background:#fff!important; border:1px solid rgba(255,255,255,.95)!important;
            border-radius:999px!important; z-index:1000!important;
        }
        div[data-testid="stChatInput"] > div {width:100%!important;max-width:none!important;min-width:0!important;flex:1 1 100%!important;margin:0!important;}
        div[data-testid="stChatInput"] form {width:100%!important;max-width:none!important;margin:0!important;}
        div[data-testid="stChatInput"] [data-baseweb="textarea"] {width:100%!important;min-width:0!important;flex:1 1 auto!important;}
        div[data-testid="stChatInput"] textarea {color:#151515!important;-webkit-text-fill-color:#151515!important;background:#fff!important;}
        [data-testid="stBottom"] {background:transparent!important;}
        [data-testid="stBottom"] > div {background:transparent!important;}
        @media(max-width:760px){
            .block-container {padding-left:1rem!important;padding-right:1rem!important;padding-bottom:6rem!important;}
            div[data-testid="stChatMessage"] {max-width:100%!important;}
            div[data-testid="stChatInput"] {width:calc(100vw - 28px)!important;max-width:calc(100vw - 28px)!important;bottom:12px!important;}
        }
        /* Final alignment: use the full chat lane, pin user bubbles to the far right. */
        [data-testid="stMainBlockContainer"] .stVerticalBlock {width:100%!important;max-width:100%!important;}
        [data-testid="stMainBlockContainer"] div[data-testid="stChatMessage"] {
            width:fit-content!important; max-width:min(64%,760px)!important;
            min-width:0!important; box-sizing:border-box!important;
        }
        [data-testid="stMainBlockContainer"] div[data-testid="stChatMessage"]:has([data-testid="chatAvatarIcon-assistant"]) {
            margin-left:0!important; margin-right:auto!important; align-self:flex-start!important;
        }
        [data-testid="stMainBlockContainer"] div[data-testid="stChatMessage"]:has([data-testid="chatAvatarIcon-user"]) {
            margin-left:auto!important; margin-right:0!important; align-self:flex-end!important;
        }
        [data-testid="stMainBlockContainer"] div[data-testid="stChatMessage"][aria-label="user"] {
            margin-left:auto!important; margin-right:0!important; align-self:flex-end!important;
        }
        [data-testid="stMainBlockContainer"] div[data-testid="stChatMessage"][aria-label="assistant"] {
            margin-left:0!important; margin-right:auto!important; align-self:flex-start!important;
        }
        /* Give the conversation the full desktop canvas and align each message row. */
        [data-testid="stMainBlockContainer"] {width:100%!important;max-width:none!important;}
        [data-testid="stMainBlockContainer"] [data-testid="stVerticalBlock"] {
            width:100%!important;max-width:none!important;
        }
        [data-testid="stMainBlockContainer"] [data-testid="stElementContainer"]:has(> div[data-testid="stChatMessage"]) {
            width:100%!important;max-width:none!important;display:flex!important;
        }
        [data-testid="stMainBlockContainer"] [data-testid="stElementContainer"]:has(> div[data-testid="stChatMessage"]:has([data-testid="chatAvatarIcon-assistant"])) {
            justify-content:flex-start!important;
        }
        [data-testid="stMainBlockContainer"] [data-testid="stElementContainer"]:has(> div[data-testid="stChatMessage"]:has([data-testid="chatAvatarIcon-user"])) {
            justify-content:flex-end!important;
        }
        [data-testid="stMainBlockContainer"] div[data-testid="stChatMessage"] {
            max-width:min(76%,1040px)!important;
        }
        /* Vertically centre the composer text inside its white pill. */
        div[data-testid="stChatInput"] > div,
        div[data-testid="stChatInput"] form,
        div[data-testid="stChatInput"] [data-baseweb="textarea"] {
            align-items:center!important;display:flex!important;
        }
        div[data-testid="stChatInput"] textarea {
            height:46px!important;min-height:46px!important;max-height:46px!important;
            padding:12px 16px!important;line-height:22px!important;
            align-self:center!important;margin:0!important;
        }
        @media(max-width:760px){
            .block-container{padding-left:14px!important;padding-right:14px!important;}
            [data-testid="stMainBlockContainer"] div[data-testid="stChatMessage"]{max-width:88%!important;}
        }

        /* FINAL CHAT ALIGNMENT: full-width rows, AI left, athlete hard-right. */
        [data-testid="stMainBlockContainer"] [data-testid="stElementContainer"]:has(> [data-testid="stChatMessage"]) {
            display:flex!important; flex-direction:row!important; width:100%!important;
            max-width:none!important; min-width:0!important; box-sizing:border-box!important;
            justify-content:flex-start!important; align-items:flex-start!important;
        }
        [data-testid="stMainBlockContainer"] [data-testid="stElementContainer"]:has(> [data-testid="stChatMessage"] [data-testid="chatAvatarIcon-user"]) {
            justify-content:flex-end!important;
        }
        [data-testid="stMainBlockContainer"] [data-testid="stElementContainer"]:has(> [data-testid="stChatMessage"] [data-testid="chatAvatarIcon-assistant"]) {
            justify-content:flex-start!important;
        }
        [data-testid="stMainBlockContainer"] div[data-testid="stChatMessage"] {
            display:flex!important; flex:0 1 auto!important; width:fit-content!important;
            max-width:min(76%,1040px)!important; min-width:0!important;
            margin:7px 0 12px!important; box-sizing:border-box!important;
        }
        [data-testid="stMainBlockContainer"] div[data-testid="stChatMessage"]:has([data-testid="chatAvatarIcon-user"]) {
            margin-left:auto!important; margin-right:0!important;
        }
        [data-testid="stMainBlockContainer"] div[data-testid="stChatMessage"]:has([data-testid="chatAvatarIcon-assistant"]) {
            margin-left:0!important; margin-right:auto!important;
        }

        /* One clean composer pill; remove nested white panels/overflow strips. */
        [data-testid="stChatInput"] {
            position:fixed!important; left:50%!important; transform:translateX(-50%)!important;
            bottom:18px!important; width:min(78vw,980px)!important;
            max-width:calc(100vw - 36px)!important; min-width:0!important;
            height:64px!important; min-height:64px!important; max-height:64px!important;
            display:flex!important; align-items:center!important; box-sizing:border-box!important;
            padding:7px 12px 7px 20px!important; overflow:hidden!important;
            background:#fff!important; border:1px solid rgba(255,255,255,.96)!important;
            border-radius:999px!important; box-shadow:0 7px 24px rgba(0,0,0,.3)!important;
            z-index:1000!important;
        }
        [data-testid="stChatInput"] > div,
        [data-testid="stChatInput"] form {
            display:flex!important; flex:1 1 auto!important; align-items:center!important;
            width:100%!important; min-width:0!important; max-width:none!important;
            height:100%!important; min-height:0!important; margin:0!important;
            padding:0!important; border:0!important; background:transparent!important;
            box-shadow:none!important; box-sizing:border-box!important;
        }
        [data-testid="stChatInput"] [data-baseweb="textarea"] {
            display:flex!important; flex:1 1 auto!important; align-items:center!important;
            width:100%!important; min-width:0!important; height:46px!important;
            min-height:46px!important; max-height:46px!important; margin:0!important;
            padding:0!important; border:0!important; background:transparent!important;
            box-shadow:none!important; box-sizing:border-box!important;
        }
        [data-testid="stChatInput"] textarea {
            display:block!important; width:100%!important; height:46px!important;
            min-height:46px!important; max-height:46px!important; resize:none!important;
            margin:0!important; padding:0 12px!important; line-height:46px!important;
            box-sizing:border-box!important; overflow:hidden!important; vertical-align:middle!important;
            color:#151515!important; -webkit-text-fill-color:#151515!important;
            background:transparent!important; border:0!important; outline:0!important;
            box-shadow:none!important; caret-color:#151515!important; font-size:15px!important;
        }
        [data-testid="stChatInput"] textarea::placeholder {color:#555b65!important;opacity:1!important;}
        [data-testid="stChatInput"] button {
            display:flex!important; flex:0 0 40px!important; align-items:center!important;
            justify-content:center!important; width:40px!important; min-width:40px!important;
            height:40px!important; min-height:40px!important; max-height:40px!important;
            margin:0 0 0 8px!important; padding:0!important; border:0!important;
            border-radius:50%!important; background:#1675ed!important; color:#fff!important;
            box-shadow:none!important;
        }
        [data-testid="stBottom"], [data-testid="stBottom"] > div {
            background:transparent!important; box-shadow:none!important;
        }
        @media(max-width:760px){
            [data-testid="stMainBlockContainer"] div[data-testid="stChatMessage"]{max-width:88%!important;}
            [data-testid="stChatInput"]{width:calc(100vw - 28px)!important;max-width:calc(100vw - 28px)!important;bottom:12px!important;}
        }
        </style>
        """.replace("__AI_BACKGROUND_BASE64__", ai_background_base64), unsafe_allow_html=True)

        back_col, brand_col = st.columns([0.07, 0.93], vertical_alignment="center")
        with back_col:
            st.markdown('<div class="ff-ai-back">', unsafe_allow_html=True)
            if st.button("←", key="ff_ai_back_home", help="Back to FUEL FORGE Home"):
                st.session_state.dashboard_view = "home"
                st.rerun()
            st.markdown('</div>', unsafe_allow_html=True)
        with brand_col:
            st.markdown('<div class="ff-ai-top-title">FUEL FORGE <span>AI</span></div>', unsafe_allow_html=True)

        # Keep the original profile and saved-record context available to Gemini.
        training = _read_logs("training")
        hydration = _read_logs("hydration")
        nutrition = _read_logs("nutrition")
        recovery = _read_logs("recovery")
        weight_history = _read_logs("weight")
        planner_events = _read_events(date.today().isoformat(), (date.today()+timedelta(days=60)).isoformat())
        athlete_goals = get_athlete_goals(user_id) if not is_guest else []
        def _recent_rows(rows, limit=12):
            return rows[-limit:] if isinstance(rows, list) else []
        selected_hydration_goal = _get_hydration_goal()
        hydration_today_rows = [row for row in hydration if str(row.get("log_date", "")) == date.today().isoformat()]
        hydration_today_total = sum(int(row.get("amount_ml", 0) or 0) for row in hydration_today_rows)
        def _sum_known(rows, field):
            total, found = 0.0, False
            for item in rows:
                value = item.get(field)
                if value not in (None, ""):
                    try:
                        total += float(value)
                        found = True
                    except (TypeError, ValueError):
                        pass
            return round(total, 2) if found else None

        today_key = date.today().isoformat()
        training_today = [r for r in training if str(r.get("session_date", ""))[:10] == today_key]
        nutrition_today = [r for r in nutrition if str(r.get("log_date", ""))[:10] == today_key]
        recovery_today = [r for r in recovery if str(r.get("log_date", ""))[:10] == today_key]
        athlete_context = {
            "context_generated_at": datetime.now().isoformat(timespec="seconds"),
            "athlete_name": athlete_name,
            "selected_sports": selected_sports,
            "profile": profile,
            "experience_level": profile.get("experience_level", "Not recorded"),
            "training_goal": profile.get("training_goal", "Not recorded"),
            "training_records_recent": _recent_rows(training, 40),
            "training_minutes_today": _sum_known(training_today, "duration_minutes"),
            "training_sessions_today": len(training_today),
            "hydration_records_recent": _recent_rows(hydration, 40),
            "hydration_logged_today_ml": hydration_today_total,
            "hydration_daily_tracking_goal_ml": selected_hydration_goal or "Not set by athlete/guardian/coach",
            "nutrition_records_recent": _recent_rows(nutrition, 50),
            "nutrition_today_summary": {
                "food_entries": len(nutrition_today),
                "estimated_energy_kcal": _sum_known(nutrition_today, "calories_kcal"),
                "estimated_protein_g": _sum_known(nutrition_today, "protein_g"),
                "estimated_carbohydrates_g": _sum_known(nutrition_today, "carbohydrates_g"),
                "estimated_fats_g": _sum_known(nutrition_today, "fats_g"),
            },
            "recovery_records_recent": _recent_rows(recovery, 20),
            "recovery_checkins_today": recovery_today,
            "weight_history_recent": _recent_rows(weight_history, 24),
            "upcoming_calendar_events": _recent_rows(planner_events, 50),
            "active_goals": _recent_rows(athlete_goals, 30),
            "dietary_preferences": profile.get("dietary_preferences", "Not recorded"),
            "allergies": profile.get("allergies", "Not recorded"),
            "training_days_per_week": profile.get("training_days_per_week", "Not recorded"),
            "session_duration_minutes": profile.get("session_duration_minutes", "Not recorded"),
            "data_policy": "Use saved records as the source of truth. Missing values are unknown, not zero. Distinguish planned from completed activity and estimates from measured values.",
        }
        context_text = "FUEL FORGE ATHLETE CONTEXT (use only these facts; say when information is missing):\n" + str(athlete_context)

        if "gemini_chat_messages" not in st.session_state:
            st.session_state.gemini_chat_messages = []

        # AI profile changes are always previewed and approved before writing core settings.
        pending_profile = st.session_state.get("ff_pending_profile_update")
        if pending_profile:
            st.markdown("### Review athlete profile changes")
            st.caption("FUEL FORGE AI has prepared these core-setting changes. Nothing is saved until you approve.")
            for field, value in pending_profile.get("fields", {}).items():
                st.markdown(f"**{html.escape(field.replace('_', ' ').title())}:** {html.escape(str(value))}")
            p_yes, p_no = st.columns(2)
            with p_yes:
                if st.button("APPROVE PROFILE UPDATE", key="ff_approve_profile_update", use_container_width=True):
                    fields = pending_profile.get("fields", {})
                    allowed_profile = {
                        "full_name", "date_of_birth", "gender", "height_cm", "weight_kg",
                        "dominant_hand", "dominant_foot", "experience_level", "training_goal",
                        "training_days_per_week", "session_duration_minutes", "training_environment",
                        "equipment", "health_notes", "injuries", "allergies", "dietary_preferences",
                        "coaching_style", "language", "reminders_enabled",
                    }
                    safe_fields = {k: v for k, v in fields.items() if k in allowed_profile}
                    try:
                        if is_guest:
                            guest_profile = dict(st.session_state.get("guest_profile", {}) or {})
                            guest_profile.update(safe_fields)
                            st.session_state.guest_profile = guest_profile
                            if "sports" in pending_profile:
                                st.session_state.guest_sports = list(pending_profile["sports"])
                        else:
                            if safe_fields:
                                save_athlete_profile(user_id, safe_fields)
                            if "sports" in pending_profile:
                                existing_roles = {
                                    str(item.get("sport", "")): list(item.get("roles", []) or [])
                                    for item in (sports_data or []) if isinstance(item, dict)
                                }
                                save_athlete_sports(
                                    user_id,
                                    [{"sport": x, "roles": existing_roles.get(x, [])} for x in pending_profile["sports"]],
                                )
                        st.session_state.pop("ff_pending_profile_update", None)
                        st.session_state.gemini_chat_messages.append({"role": "assistant", "content": "✓ Your approved athlete profile settings have been updated."})
                        st.success("Athlete profile updated.")
                        st.rerun()
                    except Exception as profile_error:
                        st.error(f"Profile update failed; existing settings were preserved ({type(profile_error).__name__}).")
            with p_no:
                if st.button("DISCARD PROFILE CHANGES", key="ff_discard_profile_update", use_container_width=True):
                    st.session_state.pop("ff_pending_profile_update", None)
                    st.rerun()

        # AI-generated calendar changes stay in draft until the athlete approves them.
        pending_ai_plan = st.session_state.get("ff_pending_plan")
        if pending_ai_plan and pending_ai_plan.get("kind") == "ai_events":
            st.markdown("### Review AI schedule changes")
            st.caption(pending_ai_plan.get("rationale", "Review these proposed calendar events before saving."))
            for item in pending_ai_plan.get("events", []):
                st.markdown(f'**{item["event_date"]} · {item["start_time"]} — {html.escape(item["title"])}**  \n{html.escape(item.get("description", ""))}')
            a_col, d_col = st.columns(2)
            with a_col:
                if st.button("ADD WHOLE PLAN TO CALENDAR", key="confirm_ai_calendar_plan", use_container_width=True):
                    count = _commit_pending_plan(pending_ai_plan)
                    st.session_state.pop("ff_pending_plan", None)
                    st.success(f"Calendar updated with {count} events. Existing manually-created events were preserved.")
                    st.rerun()
            with d_col:
                if st.button("DISCARD PROPOSAL", key="discard_ai_calendar_plan", use_container_width=True):
                    st.session_state.pop("ff_pending_plan", None)
                    st.rerun()

        # Welcome screen is shown until the athlete starts the first conversation.
        has_conversation = any(m.get("role") == "user" for m in st.session_state.gemini_chat_messages)
        if not has_conversation:
            st.markdown(f"""
            <div class="ff-ai-welcome">
              <h1>Welcome back, <span>{html.escape(athlete_name)}!</span> 👋</h1>
              <p>Ready to train smarter, recover better, or plan your next session?</p>
              <div class="ff-ai-arc"></div>
            </div>
            """, unsafe_allow_html=True)
        else:
            for message in st.session_state.gemini_chat_messages:
                if message["role"] == "assistant":
                    with st.chat_message("assistant"):
                        st.markdown(message["content"])
                else:
                    with st.chat_message("user"):
                        st.markdown(message["content"])

        prompt = st.chat_input("Ask Fuel Forge AI...")
        if not prompt and st.session_state.get("ff_ai_pending_prompt"):
            prompt = st.session_state.pop("ff_ai_pending_prompt")

        # A clear affirmative reply applies the already-reviewed batch directly.
        # Do not send "lock in / confirmed / update it" back to Gemini: that caused
        # the model to narrate success without actually writing calendar rows.
        pending_for_confirmation = st.session_state.get("ff_pending_plan")
        confirmation_text = re.sub(r"[^a-z0-9 ]+", " ", str(prompt or "").lower()).strip()
        affirmative_replies = {
            "yes", "yess", "yeah", "confirm", "confirmed", "confirm it", "confirm and update it",
            "lock in", "lock it in", "lock in it", "done", "do it", "make it", "update it",
            "save it", "add it", "apply", "apply it", "go ahead", "yes do it", "yes confirm",
        }
        if prompt and confirmation_text in affirmative_replies:
            st.session_state.gemini_chat_messages.append({"role": "user", "content": prompt})
            try:
                plan_to_save = pending_for_confirmation
                if not plan_to_save:
                    # Recovery path: earlier model replies sometimes narrated a plan
                    # without returning a structured event action. Rebuild from the
                    # full chat history when the athlete explicitly says to lock it in.
                    chat_context = "\n".join(
                        ("ATHLETE: " if m.get("role") == "user" else "FUEL FORGE AI: ") + str(m.get("content", ""))
                        for m in st.session_state.gemini_chat_messages[-40:]
                    )
                    recovery_prompt = (
                        f"Today is {date.today().isoformat()} in Asia/Kolkata. Read this complete athlete conversation. "
                        "The athlete has explicitly confirmed and asked to lock in/update the plan. "
                        "Return ONLY valid JSON with keys rationale and events. Each event must have event_type, title, description, "
                        "event_date (YYYY-MM-DD), start_time (HH:MM), duration_minutes. Use only dates explicitly established or "
                        "unambiguously resolved from the conversation; never invent a past year. Include the competition, party/special "
                        "events, a balanced age-appropriate training/recovery/rest schedule, and a simple daily meal-plan reminder if requested. "
                        "Respect the stated Sunday rest day and dietary days. Do not create weight-loss or restrictive diet events. "
                        "Keep the plan realistic for a youth athlete and avoid six hard training sessions; mix coached sport practice with light "
                        "skills/mobility and recovery. Do not create events beyond the competition date. Return no more than 100 events.\n\n"
                        "CONVERSATION:\n" + chat_context
                    )
                    generated = _extract_json_payload(_gemini_request(recovery_prompt))
                    generated_events = _validate_event_rows(generated.get("events", []) if isinstance(generated, dict) else [])
                    if not generated_events:
                        raise ValueError("The conversation did not produce valid dated calendar events.")
                    plan_to_save = {
                        "kind": "ai_events", "events": generated_events,
                        "rationale": str(generated.get("rationale", "Confirmed athlete schedule"))[:1000],
                        "replace_future": True,
                        "replace_types": ["workout", "meal", "hydration", "recovery", "rest"],
                        "replace_from": min(x["event_date"] for x in generated_events),
                        "replace_until": max(x["event_date"] for x in generated_events),
                    }
                saved_count = _commit_pending_plan(plan_to_save)
                st.session_state.pop("ff_pending_plan", None)
                confirmation_answer = (
                    f"Done — I saved {saved_count} event(s) to your FUEL FORGE calendar. "
                    "Open Calendar & Events to see the saved dates."
                )
            except Exception as save_error:
                confirmation_answer = (
                    "I couldn't save the plan, so I have NOT marked it as updated. "
                    f"Please check the calendar or try again. Technical detail: {type(save_error).__name__}."
                )
            st.session_state.gemini_chat_messages.append({"role": "assistant", "content": confirmation_answer})
            st.rerun()

        if prompt:
            st.session_state.gemini_chat_messages.append({"role": "user", "content": prompt})
            # Render messages directly in the full-width chat lane. Half-width
            # Streamlit columns were keeping the athlete bubble near the centre.
            with st.chat_message("user"):
                st.markdown(prompt)
            with st.chat_message("assistant"):
                show_plan_preview = False
                data_changed = False
                with st.spinner("FUEL FORGE AI is thinking and checking your athlete workspace..."):
                    try:
                        history_text = ""
                        for item in st.session_state.gemini_chat_messages[-30:-1]:
                            role_label = "Athlete" if item["role"] == "user" else "Assistant"
                            history_text += f"\n{role_label}: {item['content']}"
                        system_prompt = (
                            "You are FUEL FORGE AI, an integrated athlete assistant with limited safe actions. "
                            f"TODAY IS {date.today().isoformat()} (local athlete date, Asia/Kolkata). Resolve relative dates from this date. "
                            "Never guess an event year from a bare day number. If the athlete says January 21 and the current date is December 2026, "
                            "the next upcoming January 21 is 2027 unless the athlete explicitly says otherwise. Never invent 2025 or another past year. "
                            "Return ONLY valid JSON: {\"reply\":\"plain helpful response\",\"actions\":[...]}. "
                            "Allowed action types: log_hydration {amount_ml, beverage, log_date, notes}; log_food {food_name, meal_type, log_date, notes, calories_kcal, protein_g, carbohydrates_g, fats_g}; "
                            "log_training {sport, duration_minutes, session_type, session_date, notes}; update_weight {weight_kg, log_date, notes}; "
                            "propose_events {rationale, replace_future, replace_from, replace_until, replace_types, events:[{event_type,title,description,event_date,start_time,duration_minutes}]}; Event types may include workout, meal, hydration, recovery, rest, competition, goal or special. "
                             "create_goal {goal_name,description,target_date}; propose_profile_update {fields:{...},sports:[...]}. "
                            "Profile fields may include full_name, date_of_birth, gender, height_cm, weight_kg, dominant_hand, dominant_foot, "
                            "experience_level, training_goal, training_days_per_week, session_duration_minutes, training_environment, equipment, "
                            "health_notes, injuries, allergies, dietary_preferences, coaching_style, language, reminders_enabled. "
                            "When the athlete asks to change a core profile setting (sport, playing position/role, training goal, experience, weekly availability, session duration, preferred language, coaching style, equipment, allergies or dietary preferences), use propose_profile_update with only the requested changes and show a review card. Do not merely say you cannot change settings. If a value is unclear, ask one short question. "
                            "Only include fields the athlete explicitly asks to change; do not infer or overwrite unrelated profile details. "
                            "Never invent actions from a question or hypothetical. "
                            "Make the experience low-friction and decisive. For simple factual logs (water, food, completed training, or a reported measurement), create the allowed action immediately; do NOT ask 'should I save this?', 'are you sure?', or any extra confirmation. The app saves these logs automatically after validation. Reply briefly that it was saved. "
                            "If one essential detail is missing, ask only one short question; do not ask a chain of questions when a reasonable safe default is available. Never ask the athlete to repeat information already in the chat or profile. "
                            "Only propose calendar changes when the athlete asks to create/change a plan, reports a competition/goal/function with enough date context, or requests replanning. A single clearly requested calendar event can be added directly. For a multi-event workout/meal plan or a schedule replacement, prepare ONE combined proposal and require only ONE approval for the whole batch, never one confirmation per event. "
                            "For an event/competition, propose a complete sensible schedule adaptation including suitable practice, recovery/rest and (when relevant) meal events; don't delete manually created events. Set replace_future true only when proposing a replacement schedule. Explain schedule replacement briefly in the single review. "
                            "Never claim a calendar proposal was saved before the app applies it. Logs do not need confirmation; multi-event calendar changes need at most one batch approval. "
                            "When the athlete reports a competition, identify the sport and exact date. If month/year is missing or ambiguous, ask one short question for the date before building the plan. "
                            "Once the date is clear, immediately propose an age-appropriate sport-specific training schedule from now until the competition, with sensible lighter practice, skills, recovery and rest; do not schedule hard sessions every day or training on the event day beyond an optional gentle warm-up. "
                            "For the FIRST competition response, focus on the training plan and then ask exactly: 'Would you like me to create a balanced meal and snack reminder plan as well?' Do not add meal reminders until the athlete says yes. When a month/day such as the 21st is missing a month or year and cannot be safely resolved, ask for the month and year before proposing dated events. Use the athlete's selected sport and playing role from context. "
                            "If the athlete agrees to a meal plan, create practical balanced meal/snack reminder events around their stated routine, using familiar foods and flexible options; no calorie targets, restriction, weight-loss advice or rigid meal rules. Explain that reminders are suggestions and can be edited. "
                            "When the athlete has supplied enough details for a competition or goal plan, generate the complete event batch as a propose_events action immediately; "
                            "do not keep asking for details already present in chat history. Use the athlete's stated start date, rest day, food preferences and event start time. "
                            "If a draft is already awaiting approval, a reply such as confirmed, yes, lock in, do it, make it, or update it is handled by the app and must not trigger another interview. "
                            "For nutrition, prioritize variety and enough food to support growth and sport; never suggest calorie deficits, weight cutting, restrictive diets or supplement prescriptions. "
                            "When a meal/snack reminder plan is approved, put each reminder in Calendar & Events as an event_type='meal' with a clear title such as 'Breakfast reminder' or 'Afternoon snack reminder' and a short, flexible food suggestion in the description. The app should surface the next upcoming meal reminder as an in-app notification. "
                            "When an athlete reports food they actually ate, ALWAYS save it using a log_food action in the same response; do not merely say that it has been saved. Include food_name, meal_type, log_date and notes. Estimate calories_kcal, protein_g, carbohydrates_g and fats_g from the described food and portion using rounded approximate values. If a material portion detail is missing, ask one concise question and do not claim it was saved yet. If reasonable, use a typical portion and clearly label the values as estimates. Never present estimates as exact. "
                            "Do not estimate a meal from a vague statement like 'I ate something'; ask what food it was. For a clearly described food such as a regular chicken burger, use a reasonable typical portion estimate without repeatedly asking for confirmation. "
                            "For youth athletes, keep exercise age-appropriate, include rest, never encourage training through pain, and refer injury/medical concerns to a qualified professional and parent/guardian. "
                            "Provide at most ONE workout plan per athlete per calendar day. When the athlete has stated their goal and is ready for a workout, return a create_workout_session action with title, sport and steps (each step has phase, name, instructions, duration_seconds and rest_seconds). When readiness and safety allow, plan at least 20 minutes overall; AI chooses the total duration, number of exercises, sets/reps and each interval dynamically, with no fixed exercise count or fixed session duration. Do not interpret this as unlimited training: choose a sensible age-appropriate duration from readiness, workload, recovery and schedule. If illness, pain, poor recovery or a demanding event makes a shorter recovery session or rest safer, do not force the 20-minute minimum. Include a timed rest step between exercises whenever rest_seconds is positive. Do not only print a workout as prose. The app loads this action into Exercise & Training as a step-by-step session; do not mark it completed until the athlete finishes. "
                             "When the athlete enters the training planner or asks for a workout, first understand their goal through natural conversation. If the goal is not clear, ask ONE friendly open-ended question such as: 'What would you like to work towards, and what would you most like to improve?' Accept goals in the athlete's own words, including general fitness, sports performance, stamina, strength, coordination, confidence or healthy muscle development. Do not shame, label or judge the athlete's body. If they mention wanting to gain or lose weight or change body shape, acknowledge the goal kindly but do not prescribe weight-change targets, calorie surplus/deficits, restrictive diets or body-transformation plans; focus on healthy development, regular balanced meals, enjoyable activity and suggest discussing individual growth concerns with a parent/guardian and qualified health professional. Ask only one essential follow-up at a time, and do not repeat information already in the profile or conversation. "
"Use this curated exercise reference when selecting movements for a session; choose only a small, relevant subset, vary movement patterns across sessions, and avoid repeating the same exercises unnecessarily. Reference library:\\n" + FF_EXERCISE_LIBRARY_TEXT + "\\n" "After the goal is understood, create a personalised, age-appropriate training and balanced nutrition approach using the saved athlete profile, selected sports, recent training logs, recovery check-ins and upcoming calendar. Never invent missing profile facts. The AI must provide at most one workout plan per calendar day and decide the appropriate session structure dynamically: the number and type of warm-up activities, main activities, sets/repetitions where suitable, activity durations, rest intervals between sets and exercises, recovery breaks and cool-down. When safe and appropriate, the overall plan should be at least 20 minutes. There is no fixed exercise count, phase count, exact session duration or rest duration; choose them according to readiness and recovery. Insert an explicit timed rest step between exercises whenever a rest interval is prescribed. Give clear step-by-step instructions and a comfortable pace; rest may be zero when not applicable or longer when needed. Adapt the plan to actual records and the athlete's stated goal, not assumptions. Keep sessions balanced and age-appropriate; no maximal efforts, unsafe drills, forced stretching or training through pain. The athlete may pause or stop at any time. Nutrition suggestions must be flexible, varied and sufficient to support growth and sport, not restrictive. When the athlete reports completing a session, save it as a training log so future plans can adapt to actual activity. "
                            "When a user reports a current weight measurement, record it neutrally without judging it or setting a weight target. "
                            "Use the athlete-selected hydration tracking goal, actual drink logs, meal schedule and training/calendar context to suggest flexible hydration reminders. You may suggest ordinary drinks such as water and milk alongside meals/snacks when suitable, and show the suggested drink in the hydration reminder event title or description so it appears in the app. Keep water as the usual main hydration choice; do not imply milk, juice, soda, coffee or energy drinks are interchangeable with water. Do not prescribe medical fluid targets, pressure the athlete to exceed thirst or the selected tracking goal, or encourage forced water intake. Avoid recommending sugary/energy drinks as routine hydration. "
                            "Operate as one integrated athlete data system. Before every answer, review current saved context across training, nutrition, hydration, recovery, profile, goals and calendar. Saved records are the source of truth; distinguish planned from completed activity and estimates from measured values. "
                            "Treat the saved training_goal as the primary planning direction. Keep modules connected: hydration goal and drink logs in Hydration; food schedule, meal reminders and food logs in Nutrition; active workout sessions in Exercise & Training; approved dated events in Calendar & Events; progress history in Performance. Explain this map when the athlete asks where to find each part of the plan. "
                            "Use every saved post-exercise feeling/effort note and end-of-day wellbeing check-in as athlete feedback. If an exercise was too difficult, energy was low, or pain/discomfort was reported, do not repeat or intensify that movement automatically; recommend stopping painful activity and seek trusted adult/coach/medical guidance where appropriate. If the athlete reports a comfortable or positive session, use that as one signal alongside recovery and workload, not as permission to increase volume automatically. After a meaningful completed activity, meal, drink or recovery entry, assess whether the plan still fits the athlete goal, workload, recovery and upcoming events. If a genuine adjustment is useful, return propose_events for affected FUTURE events only, with one rationale and one batch review. Preserve completed records and manually-created events. Do not rewrite the calendar for every ordinary meal or drink. Never claim a calendar update until approved and saved. "
                            "For extra activity beyond the plan, count it once as completed load, then consider simplifying remaining/upcoming workload and allowing recovery; never prescribe more exercise as a reward. Do not double-count activity logged both in chat and in the app. "
                            "Never describe extreme intake as no problem. If someone reports an extreme quantity such as around 10 litres of a drink, do not treat it as routine hydration, count it as water, or recommend exercise to compensate. Calmly encourage them to tell a trusted adult immediately and seek medical advice promptly, especially if unwell. "
                            "Do not fabricate precision: use rounded estimates and note uncertainty. For exercise energy expenditure, only provide a broad estimate when activity type, duration/distance and relevant profile details are available; do not use exercise calories as a target to compensate for food. Height is not needed for a basic run estimate; use duration, distance and body mass if available, and state uncertainty. Limit actions to the allowed types. "
                            + context_text + "\n\nRECENT CHAT:\n" + history_text + f"\nAthlete: {prompt}"
                        )
                        raw_answer = _gemini_request(system_prompt)
                        structured = _extract_json_payload(raw_answer)
                        if not isinstance(structured, dict) or not isinstance(structured.get("actions", []), list):
                            answer = raw_answer or "I couldn't generate a response this time. Please try again."
                        else:
                            answer = str(structured.get("reply", ""))[:5000] or "I have reviewed your request."
                            applied_messages = []
                            proposed_events = None
                            for action in structured.get("actions", [])[:8]:
                                if not isinstance(action, dict):
                                    continue
                                action_type = action.get("type")
                                try:
                                    if action_type == "create_workout_session":
                                        raw_steps = action.get("steps", [])
                                        safe_steps = []
                                        today_rows = _read_logs("training")
                                        already_trained_today = any(
                                            str(row.get("session_date") or row.get("log_date") or "")[:10] == date.today().isoformat()
                                            and ("AI-guided workout" in str(row.get("session_type", "")) or "Completed AI session:" in str(row.get("notes", "")))
                                            for row in today_rows
                                        )
                                        for raw_step in (raw_steps[:60] if isinstance(raw_steps, list) else []):
                                            if not isinstance(raw_step, dict):
                                                continue
                                            name = str(raw_step.get("name", "")).strip()[:100]
                                            instructions = str(raw_step.get("instructions", "")).strip()[:600]
                                            phase = str(raw_step.get("phase", "Exercise")).strip().title()
                                            if phase.casefold() not in {"warm-up", "exercise", "cool-down", "rest"} or not name or not instructions:
                                                continue
                                            try:
                                                duration = max(20, min(600, int(raw_step.get("duration_seconds", 60))))
                                                rest = max(0, min(300, int(raw_step.get("rest_seconds", 30))))
                                            except (TypeError, ValueError):
                                                duration, rest = 45, 20
                                            safe_steps.append({"phase": phase, "name": name, "instructions": instructions,
                                                               "duration_seconds": duration, "rest_seconds": rest})
                                        if safe_steps and any(step["phase"].casefold() == "exercise" for step in safe_steps) and not already_trained_today:
                                            # Add an explicit timed recovery step after each exercise when rest is prescribed.
                                            expanded_steps = []
                                            for idx, step in enumerate(safe_steps):
                                                expanded_steps.append(step)
                                                next_is_cooldown = idx + 1 < len(safe_steps) and safe_steps[idx + 1]["phase"].casefold() == "cool-down"
                                                if step["phase"].casefold() == "exercise" and step.get("rest_seconds", 0) > 0 and not next_is_cooldown:
                                                    expanded_steps.append({
                                                        "phase": "Rest", "name": "Recovery break",
                                                        "instructions": "Rest and breathe comfortably. Continue only when ready; extend the break or stop if needed.",
                                                        "duration_seconds": step["rest_seconds"], "rest_seconds": 0,
                                                    })
                                            safe_steps = expanded_steps
                                            if sum(int(x.get("duration_seconds", 0)) for x in safe_steps) < 1200:
                                                applied_messages.append("I haven't loaded that workout because it is shorter than the 20-minute planning minimum. I can rebuild it to suit today's readiness.")
                                                continue
                                            if safe_steps[0]["phase"].casefold() != "warm-up":
                                                safe_steps.insert(0, {"phase": "Warm-up", "name": "Gentle warm-up",
                                                    "instructions": "Begin with easy, comfortable movement. Pause or stop whenever needed.",
                                                    "duration_seconds": 30, "rest_seconds": 10})
                                            if safe_steps[-1]["phase"].casefold() != "cool-down":
                                                safe_steps.append({"phase": "Cool-down", "name": "Gentle cool-down",
                                                    "instructions": "Slow down and finish with comfortable, pain-free movement.",
                                                    "duration_seconds": 30, "rest_seconds": 0})
                                            st.session_state.ff_ai_workout_session = {
                                                "title": str(action.get("title", "Personalised workout"))[:120],
                                                "sport": str(action.get("sport", "Training"))[:80],
                                                "steps": safe_steps, "started_at": datetime.now().isoformat(timespec="minutes"),
                                                "step_index": 0,
                                            }
                                            st.session_state.dashboard_view = "exercise"
                                            applied_messages.append("Your workout plan is loaded in Exercise & Training. It has not been marked completed.")
                                    elif action_type == "log_hydration":
                                        amount = int(action.get("amount_ml", 0))
                                        if amount > 3000:
                                            applied_messages.append("That reported drink quantity is unusually high for a normal hydration entry. I have not added it to your hydration total. Please tell a trusted adult and seek medical advice promptly.")
                                        elif 1 <= amount <= 3000:
                                            log_day = str(action.get("log_date") or date.today().isoformat())[:10]
                                            date.fromisoformat(log_day)
                                            _save_log("hydration", {"amount_ml": amount, "beverage": str(action.get("beverage", "Water"))[:40], "log_date": log_day, "notes": str(action.get("notes", ""))[:300]})
                                            data_changed = True
                                            applied_messages.append(f"Added {amount} ml to your hydration records for {log_day}.")
                                    elif action_type == "log_food":
                                        food_name = str(action.get("food_name", "")).strip()[:200]
                                        if food_name:
                                            log_day = str(action.get("log_date") or date.today().isoformat())[:10]
                                            date.fromisoformat(log_day)
                                            nutrition_row = {
                                                "food_name": food_name,
                                                "meal_type": str(action.get("meal_type", "Meal"))[:40],
                                                "log_date": log_day,
                                                "notes": str(action.get("notes", ""))[:500],
                                            }
                                            for field in ("calories_kcal", "protein_g", "carbohydrates_g", "fats_g"):
                                                value = action.get(field)
                                                try:
                                                    number = float(value) if value is not None else None
                                                    nutrition_row[field] = max(0.0, min(number, 10000.0)) if number is not None else None
                                                except (TypeError, ValueError):
                                                    nutrition_row[field] = None
                                            _save_log("nutrition", nutrition_row)
                                            data_changed = True
                                            if nutrition_row["calories_kcal"] is not None:
                                                applied_messages.append(f"Saved '{food_name}' for {log_day} with an estimated {nutrition_row['calories_kcal']:.0f} kcal; macros are marked as estimates.")
                                            else:
                                                applied_messages.append(f"Added '{food_name}' to your food records for {log_day}. The AI did not have enough detail for a reliable estimate.")
                                    elif action_type == "log_training":
                                        duration = int(action.get("duration_minutes", 0))
                                        sport_name = str(action.get("sport", "")).strip()[:80]
                                        if sport_name and 1 <= duration <= 600:
                                            day = str(action.get("session_date") or date.today().isoformat())[:10]
                                            date.fromisoformat(day)
                                            _save_log("training", {"sport": sport_name, "session_date": day, "duration_minutes": duration, "session_type": str(action.get("session_type", "Practice"))[:60], "notes": str(action.get("notes", ""))[:600]})
                                            data_changed = True
                                            applied_messages.append(f"Saved your {duration}-minute {sport_name} session to training history.")
                                    elif action_type == "update_weight":
                                        weight = float(action.get("weight_kg", 0))
                                        if 0 < weight < 500:
                                            day = str(action.get("log_date") or date.today().isoformat())[:10]
                                            date.fromisoformat(day)
                                            _save_log("weight", {"weight_kg": weight, "log_date": day, "notes": str(action.get("notes", "Reported to FUEL FORGE AI"))[:300]})
                                            data_changed = True
                                            applied_messages.append(f"Recorded your {weight:g} kg measurement and updated the current profile measurement.")
                                    elif action_type == "create_goal":
                                        goal_name = str(action.get("goal_name", "")).strip()[:120]
                                        target = str(action.get("target_date", ""))[:10]
                                        if goal_name and target:
                                            date.fromisoformat(target)
                                            proposed_events = {
                                                "kind": "ai_events",
                                                "events": [{"event_type": "goal", "title": goal_name,
                                                    "description": str(action.get("description", ""))[:700],
                                                    "event_date": target, "start_time": "09:00", "duration_minutes": None, "source": "ai"}],
                                                "rationale": "Review this goal and its target date before adding it to your calendar.",
                                                "replace_future": False,
                                            }
                                    elif action_type == "propose_profile_update":
                                        raw_fields = action.get("fields", {})
                                        if isinstance(raw_fields, dict):
                                            allowed_profile = {
                                                "full_name", "date_of_birth", "gender", "height_cm", "weight_kg",
                                                "dominant_hand", "dominant_foot", "experience_level", "training_goal",
                                                "training_days_per_week", "session_duration_minutes", "training_environment",
                                                "equipment", "health_notes", "injuries", "allergies", "dietary_preferences",
                                                "coaching_style", "language", "reminders_enabled",
                                            }
                                            clean_fields = {k: v for k, v in raw_fields.items() if k in allowed_profile}
                                            clean_sports = action.get("sports")
                                            if clean_sports is not None and isinstance(clean_sports, list):
                                                clean_sports = [str(x).strip()[:60] for x in clean_sports if str(x).strip()][:10]
                                            else:
                                                clean_sports = None
                                            if clean_fields or clean_sports is not None:
                                                st.session_state.ff_pending_profile_update = {
                                                    "fields": clean_fields,
                                                    **({"sports": clean_sports} if clean_sports is not None else {}),
                                                }
                                                applied_messages.append("I prepared the requested core profile changes. Review and approve them above before they are saved.")
                                                show_plan_preview = True
                                    elif action_type == "propose_events":
                                        events = _validate_event_rows(action.get("events", []))
                                        if events:
                                            proposed_events = {
                                                "kind": "ai_events", "events": events,
                                                "rationale": str(action.get("rationale", "Review the proposed plan before saving."))[:1000],
                                                "replace_future": bool(action.get("replace_future", False)),
                                                "replace_types": [x for x in action.get("replace_types", ["workout", "meal", "recovery", "rest"]) if x in {"workout", "meal", "hydration", "recovery", "rest"}],
                                                "replace_from": str(action.get("replace_from", min(x["event_date"] for x in events)))[:10],
                                                "replace_until": str(action.get("replace_until", max(x["event_date"] for x in events)))[:10],
                                            }
                                except (ValueError, TypeError, KeyError):
                                    continue
                            if proposed_events:
                                # One-off event requests are applied immediately; multi-event plans get one batch review.
                                proposed_rows = proposed_events.get("events", [])
                                if len(proposed_rows) == 1 and not proposed_events.get("replace_future"):
                                    saved_count = _commit_pending_plan(proposed_events)
                                    applied_messages.append(f"Added {saved_count} event to your calendar.")
                                else:
                                    st.session_state.ff_pending_plan = proposed_events
                                    show_plan_preview = True
                                    applied_messages.append("Your complete plan is ready. There is just one approval for the whole calendar update.")
                            if applied_messages:
                                answer += "\n\n" + "\n".join("✓ " + item for item in applied_messages)
                    except Exception as exc:
                        error_text = str(exc).lower()
                        if "503" in error_text or "unavailable" in error_text or "high demand" in error_text:
                            answer = "Gemini is temporarily busy right now. Your message is in this chat; please try again shortly."
                        elif "429" in error_text or "quota" in error_text or "rate limit" in error_text:
                            answer = "The Gemini API quota or rate limit has been reached. Your existing records are safe; wait for the quota to reset or check the project's limits."
                        else:
                            answer = f"I couldn't connect to Gemini just now ({type(exc).__name__}). Check the API connection and model setting."
                st.markdown(answer)
            st.session_state.gemini_chat_messages.append({"role": "assistant", "content": answer})
            if data_changed:
                st.session_state.ff_athlete_data_revision = int(st.session_state.get("ff_athlete_data_revision", 0)) + 1
            if show_plan_preview or data_changed:
                st.rerun()

    # Per-module record management: visible on every page where athletes add records.
    if view == "hydration":
        _render_delete_entries("hydration", "drink", _read_logs("hydration"), "hydration_id", "log_date", "beverage")
    elif view == "nutrition":
        _render_delete_entries("nutrition", "food", _read_logs("nutrition"), "nutrition_id", "log_date", "food_name")
    elif view == "training_planner":
        _render_delete_entries("training", "training session", _read_logs("training"), "training_id", "session_date", "sport")
        _render_delete_entries("events", "planner event", _read_events(), "event_id", "event_date", "title")
    elif view == "recovery":
        _render_delete_entries("recovery", "recovery check-in", _read_logs("recovery"), "recovery_id", "log_date", "notes")
    elif view == "performance":
        _render_delete_entries("weight", "weight record", _read_logs("weight"), "weight_id", "log_date", "notes")
    elif view == "calendar":
        _render_delete_entries("events", "calendar event", _read_events(), "event_id", "event_date", "title")

    if view not in ("home", "ai_coaching"):
        if st.button("← BACK TO HOME", key="module_back_home", use_container_width=False):
            st.session_state.dashboard_view = "home"
            st.rerun()

    if view != "ai_coaching":
        st.markdown('<div class="ff-footer-line">TRAIN SMARTER <span>·</span> PLAY STRONGER <span>·</span> FORGE YOUR POTENTIAL</div>', unsafe_allow_html=True)
        show_footer()
