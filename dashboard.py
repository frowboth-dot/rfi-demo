"""Weekly RFI dashboard: builds index.html and outputs/rfi_dashboard.png.

What this script does:
  1. Reads rfi_log.csv (it never changes that file).
  2. Recalculates every number on the dashboard from the log. Nothing is typed in.
       - "As of" date = the latest date_submitted or date_answered in the file.
       - Durations are calendar days (weekends count).
       - Void RFIs are left out of every calculation.
  3. Fills the design (dashboard-design.html) with those numbers and writes
     index.html: ONE self-contained file (the Inter font is embedded inside it,
     so it looks right with no internet connection).
  4. Opens index.html in a headless browser (a browser with no window) and
     takes a picture: outputs/rfi_dashboard.png.

Run it with:  python dashboard.py
(First time only: python -m playwright install chromium   <- downloads the browser used for the picture)
"""

import base64
import html
import math
import os
from pathlib import Path

import pandas as pd

# ---------------------------------------------------------------- file locations
BASE = Path(__file__).resolve().parent
CSV_PATH = BASE / "rfi_log.csv"
FONT_DIR = BASE / "fonts"
HTML_PATH = BASE / "index.html"
OUT_DIR = BASE / "outputs"
PNG_PATH = OUT_DIR / "rfi_dashboard.png"
OUT_DIR.mkdir(exist_ok=True)

# Words that are not stored in the CSV.
EYEBROW = "4-STORY MEDICAL OFFICE BUILDING · OAC MEETING"
# The picture is 1920 x 1080 at 1x. 2 makes it twice as sharp (3840 x 2160) for a projector or print.
PNG_SCALE = 2

# ================================================================ 1. calculate the numbers
df = pd.read_csv(CSV_PATH, parse_dates=["date_submitted", "date_required", "date_answered"])

# "As of" date = latest date anywhere in the log. A future export moves it forward automatically.
as_of = max(df["date_submitted"].max(), df["date_answered"].max())

# Void RFIs (withdrawn or duplicate) are dropped from every calculation below.
# We still count them once, only so the header can show how many were left out.
n_logged = len(df)
n_void = int((df["status"] == "Void").sum())
live = df[df["status"] != "Void"].copy()

n_closed = int((live["status"] == "Closed").sum())
open_rfis = live[live["status"] == "Open"].copy()
n_open = len(open_rfis)

# Calendar days since the RFI was submitted, and calendar days past its required date.
open_rfis["days_open"] = (as_of - open_rfis["date_submitted"]).dt.days
open_rfis["days_overdue"] = (as_of - open_rfis["date_required"]).dt.days
# Past due = still Open and required date is BEFORE the as-of date (due on the as-of date is not late yet).
open_rfis["is_past_due"] = open_rfis["days_overdue"] > 0
n_past_due = int(open_rfis["is_past_due"].sum())
due_today = open_rfis[open_rfis["date_required"] == as_of]

# Average calendar days to answer: RFIs that have an answer date (Open ones have none yet).
answered = live[live["date_answered"].notna()].copy()
answered["days_to_answer"] = (answered["date_answered"] - answered["date_submitted"]).dt.days
overall_avg = answered["days_to_answer"].mean()
by_discipline = answered.groupby("discipline")["days_to_answer"].mean().sort_values(ascending=False)

# Open and past-due counts for everyone who is assigned RFIs (people with 0 open still get a row).
holding = pd.DataFrame({
    "open": open_rfis.groupby("assigned_to").size(),
    "past_due": open_rfis[open_rfis["is_past_due"]].groupby("assigned_to").size(),
}).reindex(sorted(live["assigned_to"].unique())).fillna(0).astype(int)
holding = holding.reset_index().rename(columns={"assigned_to": "who"})
holding = holding.sort_values(["open", "past_due"], ascending=False, kind="stable")  # alphabetical on ties

# The 6 open RFIs that have been waiting longest.
oldest = open_rfis.sort_values("days_open", ascending=False).head(6)

# Cost impact (Yes / No / TBD) and any claimed schedule impact, open RFIs only.
cost_counts = open_rfis["cost_impact"].value_counts()
open_schedule_days = int(open_rfis["schedule_impact_days"].sum())


# ================================================================ 2. small helpers for building HTML
def esc(value):
    """Make text safe to place inside HTML (turns < and & into harmless codes)."""
    return html.escape(str(value))


def short_date(d):
    """Like 'Oct 30'."""
    return f"{d:%b} {d.day}"


def font_face_css():
    """Embed the five Inter font files right inside the page as text (base64)."""
    weights = {400: "Regular", 500: "Medium", 600: "SemiBold", 700: "Bold", 800: "ExtraBold"}
    rules = []
    for weight, name in weights.items():
        data = base64.b64encode((FONT_DIR / f"Inter-{name}.woff").read_bytes()).decode("ascii")
        rules.append(
            "@font-face{font-family:'Inter';font-style:normal;font-weight:%d;"
            "src:url(data:font/woff;base64,%s) format('woff')}" % (weight, data)
        )
    return "\n".join(rules)


# ---- colors, taken from dashboard-design.html
INK, MUTED, BLUE, BLUE_LIGHT, ORANGE = "#1B2433", "#4A5568", "#1F5FA8", "#8DB0DD", "#B3390A"


def kpi(big, label, sub, alert=False):
    """One of the four big-number tiles across the top."""
    bg, border = ("#FDEBDD", "#F0B995") if alert else ("#fff", "#D5DBE5")
    color = ORANGE if alert else BLUE
    return (
        f'<div style="background:{bg};border:1px solid {border};border-radius:12px;padding:18px 24px;'
        f'display:flex;align-items:center;gap:20px;height:72px">'
        f'<div style="font-size:72px;font-weight:800;line-height:1;color:{color};min-width:110px">{esc(big)}</div>'
        f'<div style="display:flex;flex-direction:column;gap:2px">'
        f'<div style="font-size:24px;font-weight:700;white-space:nowrap">{esc(label)}</div>'
        f'<div style="font-size:19px;color:{MUTED};line-height:1.25;white-space:nowrap">{esc(sub)}</div></div></div>'
    )


def legend_item(color, label, line=False):
    """One key in a chart legend (a square swatch, or a thin line for the average marker)."""
    swatch = (f'<div style="width:3px;height:20px;background:{color}"></div>' if line else
              f'<div style="width:16px;height:16px;background:{color};border-radius:3px"></div>')
    return f'<div style="display:flex;align-items:center;gap:8px">{swatch}{esc(label)}</div>'


# ================================================================ 3. build each section
# ---- KPI tiles
pct_past_due = round(100 * n_past_due / n_open) if n_open else 0
past_due_sub = f"{pct_past_due}% of open" + (f" · {len(due_today)} more due today" if len(due_today) else "")
top = oldest.iloc[0] if len(oldest) else None
kpis_html = "".join([
    kpi(n_past_due, "Past due", past_due_sub, alert=True),
    kpi(n_open, "Open RFIs", "Awaiting a response"),
    kpi(f"{overall_avg:.1f}", "Avg days to answer", f"All disciplines, {len(answered)} closed"),
    kpi(int(top["days_open"]) if top is not None else "–", "Days: oldest open",
        f"{top['rfi_id']} · {top['discipline']}" if top is not None else "No open RFIs"),
])

# ---- Average days by discipline: horizontal bars. Bar length = days / scale.
scale = math.ceil(by_discipline.max() * 1.05)  # a little headroom beyond the longest bar
marker_pct = 100 * overall_avg / scale
discipline_rows = ""
for name, value in by_discipline.items():
    shade = BLUE if value > overall_avg else BLUE_LIGHT  # dark = slower than the overall average
    discipline_rows += (
        f'<div style="display:flex;align-items:center;gap:14px;flex:1"><div style="width:180px;font-size:22px">{esc(name)}</div>'
        f'<div style="flex:1;height:24px;background:#E8ECF2;border-radius:4px;position:relative">'
        f'<div style="width:{100 * value / scale:.1f}%;height:100%;background:{shade};border-radius:4px"></div>'
        f'<div style="position:absolute;left:{marker_pct:.1f}%;top:-4px;bottom:-4px;width:3px;background:{INK}"></div></div>'
        f'<div style="width:64px;text-align:right;font-size:24px;font-weight:700">{value:.1f}</div></div>'
    )
discipline_legend = "".join([
    legend_item(BLUE, "Slower than avg"), legend_item(BLUE_LIGHT, "Faster than avg"),
    legend_item(INK, f"Overall avg {overall_avg:.1f} days", line=True),
])

# ---- Who is holding the open RFIs: red = past due, light blue = open but not yet due.
max_open = max(int(holding["open"].max()), 1)
holding_rows = ""
for r in holding.itertuples():
    name_style = "font-size:22px;font-weight:600" if r.open else "font-size:22px"
    if r.open:
        segs = ""
        if r.past_due:
            segs += f'<div style="width:{100 * r.past_due / max_open:.2f}%;background:{ORANGE}"></div>'
        if r.open - r.past_due:
            segs += f'<div style="width:{100 * (r.open - r.past_due) / max_open:.2f}%;background:{BLUE_LIGHT}"></div>'
        bar = f'<div style="flex:1;height:26px;background:#E8ECF2;border-radius:4px;display:flex;overflow:hidden">{segs}</div>'
    else:
        bar = '<div style="flex:1;height:26px;background:#E8ECF2;border-radius:4px"></div>'
    note = (f' <span style="font-size:18px;font-weight:500;color:{MUTED}">({r.past_due} past due)</span>'
            if r.past_due else "")
    holding_rows += (
        f'<div style="display:flex;align-items:center;gap:14px;flex:1"><div style="width:200px;{name_style}">{esc(r.who)}</div>{bar}'
        f'<div style="width:190px;font-size:26px;font-weight:700;white-space:nowrap">{r.open}{note}</div></div>'
    )
holding_legend = legend_item(ORANGE, "Past due") + legend_item(BLUE_LIGHT, "Not yet due")

# ---- Oldest open RFIs table
# Column widths: RFI, Subject (takes the rest), Holding, Days open, Past due.
# Holding and Past due are 10 px narrower than the design so long subjects stay on one line.
COLS = "grid-template-columns:100px minmax(0,1fr) 150px 120px 130px;column-gap:14px"
table_rows = ""
for i, r in enumerate(oldest.itertuples()):
    last = i == len(oldest) - 1
    line = "" if last else ";border-bottom:1px solid #E1E6EE"
    if r.is_past_due:
        pill = (f'<span style="display:inline-block;background:#FDEBDD;color:#8F3009;font-size:22px;font-weight:700;'
                f'padding:4px 12px;border-radius:999px">{r.days_overdue} days</span>')
    else:
        pill = f'<span style="font-size:20px;color:{MUTED}">not yet due</span>'
    table_rows += (
        f'<div style="display:grid;{COLS};align-items:center;flex:1{line}">'
        f'<div style="font-size:22px;font-weight:700">{esc(r.rfi_id)}</div>'
        f'<div><div style="font-size:22px;line-height:1.2">{esc(r.subject)}</div>'
        f'<div style="font-size:18px;color:{MUTED}">{esc(r.discipline)} · {esc(r.submitted_by)}</div></div>'
        f'<div style="font-size:22px">{esc(r.assigned_to)}</div>'
        f'<div style="text-align:right;font-size:30px;font-weight:800">{r.days_open}</div>'
        f'<div style="text-align:right">{pill}</div></div>'
    )

# ---- Cost-impact strip
impact_note = ("No schedule impact recorded on any open RFI" if open_schedule_days == 0
               else f"{open_schedule_days} days of schedule impact claimed on open RFIs")
impact_numbers = ""
for key in ("TBD", "Yes", "No"):
    count = int(cost_counts.get(key, 0))
    color = f"color:{ORANGE};" if key == "TBD" and count else ""
    impact_numbers += (f'<div style="display:flex;align-items:baseline;gap:10px"><span style="font-size:48px;'
                       f'font-weight:800;line-height:1;{color}">{count}</span>'
                       f'<span style="font-size:22px;font-weight:600">{key}</span></div>')

# ---- Footer note
due_note = ""
if len(due_today):
    names = ", ".join(due_today["rfi_id"])
    due_note = f" ({names} {'is' if len(due_today) == 1 else 'are'} due {short_date(as_of)})"
footer = (f"Past due = open with response-required date before {short_date(as_of)}{due_note}. "
          "Avg days = submitted to answered, closed RFIs only; void excluded. Source: RFI log.")

# ================================================================ 4. assemble index.html
CARD = "background:#fff;border:1px solid #D5DBE5;border-radius:12px;padding:20px 28px;display:flex;flex-direction:column"
TITLE = '<div style="display:flex;align-items:baseline;justify-content:space-between">'

page = f"""<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Weekly RFI Dashboard</title>
<style>
{font_face_css()}
html,body{{margin:0;background:#F3F5F8}}
</style>
</head>
<body>
<div id="frame" style="overflow:hidden">
<div id="dash" style="width:1920px;height:1080px;box-sizing:border-box;padding:36px 40px;background:#F3F5F8;font-family:Inter,system-ui,sans-serif;color:{INK};display:flex;flex-direction:column;gap:20px">

  <div style="display:flex;justify-content:space-between;align-items:flex-end;flex:0 0 auto">
    <div style="display:flex;flex-direction:column;gap:2px">
      <div style="font-size:22px;font-weight:700;letter-spacing:0.08em;color:{BLUE}">{esc(EYEBROW)}</div>
      <h1 style="margin:0;font-size:46px;line-height:1.1;font-weight:800">Weekly RFI Dashboard</h1>
    </div>
    <div style="display:flex;flex-direction:column;align-items:flex-end;gap:2px">
      <div style="font-size:32px;font-weight:800;line-height:1.1">RFI log as of {short_date(as_of)}, {as_of.year}</div>
      <div style="font-size:20px;color:{MUTED}">{n_logged} logged · {n_closed} closed · {n_void} void · <b style="color:{INK}">{n_open} open</b></div>
    </div>
  </div>

  <div style="display:grid;grid-template-columns:repeat(4,minmax(0,1fr));gap:20px;flex:0 0 auto">{kpis_html}</div>

  <div style="display:flex;gap:20px;flex:1 1 0;min-height:0">

    <div style="width:770px;flex:0 0 770px;display:flex;flex-direction:column;gap:20px;min-height:0">
      <div style="{CARD};gap:12px;flex:1 1 auto;min-height:0">
        {TITLE}<div style="font-size:28px;font-weight:700">Average days to answer</div><div style="font-size:19px;color:{MUTED}">by discipline</div></div>
        <div style="display:flex;flex-direction:column;flex:1;justify-content:space-between;gap:6px">{discipline_rows}</div>
        <div style="display:flex;gap:22px;align-items:center;font-size:18px;color:{MUTED};flex-wrap:wrap">{discipline_legend}</div>
      </div>
      <div style="{CARD};gap:12px;flex:1 1 auto;min-height:0">
        {TITLE}<div style="font-size:28px;font-weight:700">Who is holding the open RFIs</div><div style="font-size:19px;color:{MUTED}">{n_open} open</div></div>
        <div style="display:flex;flex-direction:column;flex:1;justify-content:space-between;gap:6px">{holding_rows}</div>
        <div style="display:flex;gap:22px;align-items:center;font-size:18px;color:{MUTED}">{holding_legend}</div>
      </div>
    </div>

    <div style="flex:1 1 0;min-width:0;display:flex;flex-direction:column;gap:20px;min-height:0">
      <div style="{CARD};gap:10px;flex:1 1 auto;min-height:0">
        {TITLE}<div style="font-size:28px;font-weight:700">Oldest open RFIs</div><div style="font-size:19px;color:{MUTED}">{len(oldest)} oldest of {n_open} · ranked by days open</div></div>
        <div style="display:grid;{COLS};font-size:18px;font-weight:700;color:{MUTED};letter-spacing:0.06em;padding:6px 0;border-bottom:2px solid {INK}">
          <div>RFI</div><div>SUBJECT</div><div>HOLDING</div><div style="text-align:right">DAYS OPEN</div><div style="text-align:right">PAST DUE</div>
        </div>
        <div style="display:flex;flex-direction:column;flex:1;justify-content:space-between">{table_rows}</div>
      </div>
      <div style="background:#fff;border:1px solid #D5DBE5;border-radius:12px;padding:16px 28px;display:flex;align-items:center;justify-content:space-between;gap:24px;flex:0 0 auto">
        <div style="display:flex;flex-direction:column;gap:2px">
          <div style="font-size:24px;font-weight:700">Cost impact on open RFIs</div>
          <div style="font-size:19px;color:{MUTED}">{esc(impact_note)}</div>
        </div>
        <div style="display:flex;gap:36px;align-items:baseline">{impact_numbers}</div>
      </div>
    </div>
  </div>

  <div style="font-size:18px;color:{MUTED};flex:0 0 auto">{esc(footer)}</div>
</div>
</div>
<script>
/* On a screen narrower than 1920 px, shrink the whole dashboard to fit (no effect at 1920 px). */
function fit(){{
  var s = Math.min(1, window.innerWidth / 1920);
  var dash = document.getElementById('dash'), frame = document.getElementById('frame');
  dash.style.transformOrigin = 'top left';
  dash.style.transform = 'scale(' + s + ')';
  frame.style.width = (1920 * s) + 'px';
  frame.style.height = (1080 * s) + 'px';
}}
window.addEventListener('resize', fit);
fit();
</script>
</body>
</html>
"""
HTML_PATH.write_text(page, encoding="utf-8")
print(f"Wrote {HTML_PATH.name} ({HTML_PATH.stat().st_size / 1024:.0f} KB, fonts embedded)")

# ================================================================ 5. picture of the page
try:
    from playwright.sync_api import sync_playwright

    with sync_playwright() as p:
        # A headless (windowless) Chromium browser. Normally Playwright finds the one it downloaded.
        # If you already have a Chromium elsewhere, set CHROMIUM_PATH to its location instead.
        browser = p.chromium.launch(executable_path=os.environ.get("CHROMIUM_PATH") or None)
        tab = browser.new_page(viewport={"width": 1920, "height": 1080}, device_scale_factor=PNG_SCALE)
        tab.set_content(page, wait_until="load")
        tab.evaluate("document.fonts.ready.then(() => true)")  # wait until the fonts are ready
        tab.screenshot(path=str(PNG_PATH))
        browser.close()
    print(f"Wrote {PNG_PATH.relative_to(BASE)}")
except Exception as error:  # the page is still saved; only the picture failed
    print("Could not make the picture:", error)
    print("Fix: run  pip install -r requirements.txt  then  python -m playwright install chromium")

# ================================================================ 6. print the key numbers
print(f"\nAs of {as_of:%Y-%m-%d} | {n_logged} logged, {n_void} void left out, {n_closed} closed, {n_open} open")
print(f"Past due: {n_past_due} of {n_open} open ({pct_past_due}%); due on the as-of date: {list(due_today['rfi_id'])}")
print(f"Average days to answer: {overall_avg:.1f} calendar days over {len(answered)} RFIs")
print("Average days by discipline:", by_discipline.round(1).to_dict())
print("Open RFIs by assigned_to:\n", holding.to_string(index=False))
print("Oldest open:\n", oldest[["rfi_id", "days_open", "days_overdue"]].to_string(index=False))
print("Cost impact on open RFIs:", cost_counts.to_dict(), "| schedule-impact days:", open_schedule_days)
