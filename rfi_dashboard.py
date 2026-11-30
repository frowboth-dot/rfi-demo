"""Weekly RFI dashboard (one-page image for the OAC meeting).

Draws a 1920 x 1080 picture, outputs/weekly_rfi_dashboard.png, that matches the
approved design: header, four big-number tiles, average days by discipline,
who is holding the open RFIs, the oldest open RFIs, and a cost-impact strip.

Every number is calculated from rfi_log.csv (nothing is typed in by hand),
so a future export updates the dashboard automatically.

Run it with:  python rfi_dashboard.py
"""

import math
from pathlib import Path

import matplotlib

matplotlib.use("Agg")  # draw to a file only (no pop-up window)
import matplotlib.pyplot as plt
import pandas as pd
from matplotlib.patches import FancyBboxPatch, Rectangle

# ---------------------------------------------------------------- file locations
BASE = Path(__file__).resolve().parent
CSV_PATH = BASE / "rfi_log.csv"
OUT_DIR = BASE / "outputs"
OUT_DIR.mkdir(exist_ok=True)

# Heading text on the dashboard (the project name is not stored in the CSV).
EYEBROW = "4-STORY MEDICAL OFFICE BUILDING · OAC MEETING"

# ---------------------------------------------------------------- colors from the design
BG, INK, MUTED = "#F3F5F8", "#1B2433", "#4A5568"
BLUE, BLUE_LIGHT = "#1F5FA8", "#8DB0DD"
ORANGE, ORANGE_BG, ORANGE_EDGE, ORANGE_TEXT = "#B3390A", "#FDEBDD", "#F0B995", "#8F3009"
CARD_EDGE, TRACK, ROW_LINE = "#D5DBE5", "#E8ECF2", "#E1E6EE"

# ================================================================ 1. calculate the numbers
df = pd.read_csv(CSV_PATH, parse_dates=["date_submitted", "date_required", "date_answered"])

# "As of" date = latest date anywhere in the log (same rule as rfi_analysis.py).
as_of = max(df["date_submitted"].max(), df["date_answered"].max())

# Counts by status.
n_total = len(df)
n_closed = int((df["status"] == "Closed").sum())
n_void = int((df["status"] == "Void").sum())
open_rfis = df[df["status"] == "Open"].copy()
n_open = len(open_rfis)

# Past due = Open and required date before the as-of date (due ON the as-of date is not late yet).
open_rfis["days_open"] = (as_of - open_rfis["date_submitted"]).dt.days
open_rfis["days_overdue"] = (as_of - open_rfis["date_required"]).dt.days
open_rfis["is_past_due"] = open_rfis["days_overdue"] > 0
n_past_due = int(open_rfis["is_past_due"].sum())
due_today = open_rfis[open_rfis["date_required"] == as_of]  # due exactly on the as-of date

# Average calendar days to answer: answered, non-Void RFIs only (same rule as rfi_analysis.py).
answered = df[(df["status"] != "Void") & df["date_answered"].notna()].copy()
answered["days_to_answer"] = (answered["date_answered"] - answered["date_submitted"]).dt.days
overall_avg = answered["days_to_answer"].mean()
by_discipline = answered.groupby("discipline")["days_to_answer"].mean().sort_values(ascending=False)

# Who is holding the open RFIs: open and past-due counts per assigned_to (includes people with 0).
holding = pd.DataFrame({
    "open": open_rfis.groupby("assigned_to").size(),
    "past_due": open_rfis[open_rfis["is_past_due"]].groupby("assigned_to").size(),
}).reindex(df["assigned_to"].unique()).fillna(0).astype(int)
holding = holding.reset_index().rename(columns={"index": "assigned_to"})
holding = holding.sort_values(["open", "past_due", "assigned_to"], ascending=[False, False, True])

# Oldest open RFIs = the 6 submitted longest ago.
oldest = open_rfis.sort_values("days_open", ascending=False).head(6)

# Cost impact among the open RFIs, and any claimed schedule impact.
cost_counts = open_rfis["cost_impact"].value_counts()
open_schedule_days = int(open_rfis["schedule_impact_days"].sum())


def short_date(d):
    """Format a date like 'Oct 30' (avoids platform-specific strftime codes)."""
    return f"{d:%b} {d.day}"


# ================================================================ 2. set up the drawing board
# One axes covers the whole picture. Its units are PIXELS with (0, 0) at the top-left,
# so positions below can be read straight off the design.
fig = plt.figure(figsize=(19.2, 10.8), dpi=100)  # 19.2 in x 100 dpi = 1920 px
fig.patch.set_facecolor(BG)
ax = fig.add_axes([0, 0, 1, 1])
ax.set_xlim(0, 1920)
ax.set_ylim(1080, 0)  # flipped so y grows downward, like a web page
ax.axis("off")
plt.rcParams["font.family"] = ["Inter", "DejaVu Sans"]  # Inter (design font) if installed
renderer = fig.canvas.get_renderer()
PT = 0.72  # one pixel = 0.72 points at 100 dpi; font sizes in the design are in pixels


def box(x, y, w, h, fill, edge=None, radius=12):
    """Draw a rounded rectangle (a card, a pill, a bar track)."""
    patch = FancyBboxPatch(
        (x, y), w, h, boxstyle=f"round,pad=0,rounding_size={radius}",
        fc=fill, ec=edge if edge else "none", lw=PT if edge else 0,
    )
    ax.add_patch(patch)
    return patch


def text(x, y, s, size, color=INK, weight="normal", ha="left", max_w=None):
    """Write text centred vertically on y. If max_w is set, shrink the font until it fits."""
    t = ax.text(x, y, s, fontsize=size * PT, color=color, fontweight=weight,
                ha=ha, va="center")
    if max_w:
        while width(t) > max_w and size > 11:
            size -= 0.5
            t.set_fontsize(size * PT)
    return t


def width(t):
    """Width of a piece of text in pixels."""
    return t.get_window_extent(renderer).width


def card(x, y, w, h, fill="#FFFFFF", edge=CARD_EDGE):
    box(x, y, w, h, fill, edge)


def legend(x, y, items):
    """Row of small legend keys. items = [(color, label, is_line), ...]."""
    for color, label, is_line in items:
        if is_line:
            ax.add_patch(Rectangle((x, y - 10), 3, 20, fc=color, ec="none"))
            x += 11
        else:
            box(x, y - 8, 16, 16, color, radius=3)
            x += 24
        t = text(x, y, label, 18, MUTED)
        x += width(t) + 22


# ================================================================ 3. header
text(40, 50, EYEBROW, 22, BLUE, "bold")
text(40, 90, "Weekly RFI Dashboard", 46, INK, "bold")
text(1880, 76, f"RFI log as of {short_date(as_of)}, {as_of.year}", 32, INK, "bold", ha="right")
# Status line: the "open" count is bold, so draw it in pieces from the right edge.
t_open = text(1880, 106, f"{n_open} open", 20, INK, "bold", ha="right")
text(1880 - width(t_open), 106,
     f"{n_total} logged · {n_closed} closed · {n_void} void · ", 20, MUTED, ha="right")

# ================================================================ 4. KPI tiles
kpis = [
    (str(n_past_due), "Past due",
     f"{round(100 * n_past_due / n_open)}% of open"
     + (f" · {len(due_today)} more due today" if len(due_today) else ""), True),
    (str(n_open), "Open RFIs", "Awaiting a response", False),
    (f"{overall_avg:.1f}", "Avg days to answer",
     f"All disciplines, {len(answered)} closed", False),
    (str(int(oldest.iloc[0]["days_open"])), "Days: oldest open",
     f"{oldest.iloc[0]['rfi_id']} · {oldest.iloc[0]['discipline']}", False),
]
for i, (big, label, sub, alert) in enumerate(kpis):
    x = 40 + i * 465  # four tiles, 445 wide, 20 apart
    card(x, 136, 445, 110, ORANGE_BG if alert else "#FFFFFF", ORANGE_EDGE if alert else CARD_EDGE)
    text(x + 24, 191, big, 72, ORANGE if alert else BLUE, "bold")
    text(x + 154, 177, label, 24, INK, "bold", max_w=270)
    text(x + 154, 205, sub, 19, MUTED, max_w=270)

# ================================================================ 5. left column: two chart cards
LEFT_X, LEFT_W = 40, 770
PAD = 28


def card_frame(y, title, subtitle):
    """Draw a left-column card with its title; return (rows_top, rows_bottom, legend_y)."""
    card(LEFT_X, y, LEFT_W, 358)
    text(LEFT_X + PAD, y + 37, title, 28, INK, "bold")
    text(LEFT_X + LEFT_W - PAD, y + 37, subtitle, 19, MUTED, ha="right")
    return y + 66, y + 358 - 54, y + 358 - 31


# ---- 5a. average days by discipline
top, bottom, leg_y = card_frame(266, "Average days to answer", "by discipline")
bar_x, bar_w = LEFT_X + PAD + 180 + 14, 442
scale = math.ceil(by_discipline.max() * 1.05)  # a little headroom beyond the longest bar
row_h = (bottom - top) / len(by_discipline)
for i, (name, value) in enumerate(by_discipline.items()):
    cy = top + (i + 0.5) * row_h
    text(LEFT_X + PAD, cy, name, 22, INK, max_w=175)
    box(bar_x, cy - 12, bar_w, 24, TRACK, radius=4)
    slower = value > overall_avg  # dark blue = slower than the overall average
    box(bar_x, cy - 12, bar_w * value / scale, 24, BLUE if slower else BLUE_LIGHT, radius=4)
    ax.add_patch(Rectangle((bar_x + bar_w * overall_avg / scale - 1.5, cy - 16), 3, 32,
                           fc=INK, ec="none"))  # the overall-average marker line
    text(LEFT_X + LEFT_W - PAD, cy, f"{value:.1f}", 24, INK, "bold", ha="right")
legend(LEFT_X + PAD, leg_y, [(BLUE, "Slower than avg", False), (BLUE_LIGHT, "Faster than avg", False),
                             (INK, f"Overall avg {overall_avg:.1f} days", True)])

# ---- 5b. who is holding the open RFIs
top, bottom, leg_y = card_frame(644, "Who is holding the open RFIs", f"{n_open} open")
bar_x, bar_w = LEFT_X + PAD + 200 + 14, 442 - 20 + 0  # leave room for the count labels
bar_w = LEFT_X + LEFT_W - PAD - 190 - 14 - bar_x
max_open = holding["open"].max()
row_h = (bottom - top) / len(holding)
for i, row in enumerate(holding.itertuples()):
    cy = top + (i + 0.5) * row_h
    text(LEFT_X + PAD, cy, row.assigned_to, 22, INK, "bold" if row.open else "normal", max_w=195)
    track = box(bar_x, cy - 13, bar_w, 26, TRACK, radius=4)
    # Red segment = past due, light blue = open but not yet due. Clipped to the rounded track.
    pd_w = bar_w * row.past_due / max_open
    ok_w = bar_w * (row.open - row.past_due) / max_open
    for seg_x, seg_w, color in ((bar_x, pd_w, ORANGE), (bar_x + pd_w, ok_w, BLUE_LIGHT)):
        if seg_w > 0:
            seg = Rectangle((seg_x, cy - 13), seg_w, 26, fc=color, ec="none")
            ax.add_patch(seg)
            seg.set_clip_path(track)
    label_x = bar_x + bar_w + 14
    t = text(label_x, cy, str(row.open), 26, INK, "bold")
    if row.past_due:
        text(label_x + width(t) + 8, cy, f"({row.past_due} past due)", 18, MUTED)
legend(LEFT_X + PAD, leg_y, [(ORANGE, "Past due", False), (BLUE_LIGHT, "Not yet due", False)])

# ================================================================ 6. right column
RX, RW = 830, 1050
# ---- 6a. oldest open RFIs table
card(RX, 266, RW, 626)
text(RX + PAD, 303, "Oldest open RFIs", 28, INK, "bold")
text(RX + RW - PAD, 303, f"{len(oldest)} oldest of {n_open} · ranked by days open", 19, MUTED, ha="right")

# Column left edges (and right edges for the number columns).
c_rfi, c_subj = RX + PAD, RX + PAD + 114
c_hold = c_subj + 418 + 14
c_days_r = c_hold + 160 + 14 + 120
c_pd_r = RX + RW - PAD
text(c_rfi, 348, "RFI", 18, MUTED, "bold")
text(c_subj, 348, "SUBJECT", 18, MUTED, "bold")
text(c_hold, 348, "HOLDING", 18, MUTED, "bold")
text(c_days_r, 348, "DAYS OPEN", 18, MUTED, "bold", ha="right")
text(c_pd_r, 348, "PAST DUE", 18, MUTED, "bold", ha="right")
ax.add_patch(Rectangle((RX + PAD, 365), RW - 2 * PAD, 2, fc=INK, ec="none"))

rows_top, rows_bottom = 376, 872
row_h = (rows_bottom - rows_top) / len(oldest)
for i, r in enumerate(oldest.itertuples()):
    cy = rows_top + (i + 0.5) * row_h
    text(c_rfi, cy, r.rfi_id, 22, INK, "bold")
    text(c_subj, cy - 13, r.subject, 22, INK, max_w=418)
    text(c_subj, cy + 15, f"{r.discipline} · {r.submitted_by}", 18, MUTED, max_w=418)
    text(c_hold, cy, r.assigned_to, 22, INK, max_w=160)
    text(c_days_r, cy, str(r.days_open), 30, INK, "bold", ha="right")
    if r.is_past_due:  # orange pill with the number of days overdue
        label = text(c_pd_r - 12, cy, f"{r.days_overdue} days", 22, ORANGE_TEXT, "bold", ha="right")
        pill_w = width(label) + 24
        box(c_pd_r - pill_w, cy - 17, pill_w, 34, ORANGE_BG, radius=17).set_zorder(1)
        label.set_zorder(2)
    else:
        text(c_pd_r, cy, "not yet due", 20, MUTED, ha="right")
    if i < len(oldest) - 1:  # thin line between rows
        ax.add_patch(Rectangle((RX + PAD, rows_top + (i + 1) * row_h - 0.5), RW - 2 * PAD, 1,
                               fc=ROW_LINE, ec="none"))

# ---- 6b. cost-impact strip
card(RX, 912, RW, 90)
text(RX + PAD, 936, "Cost impact on open RFIs", 24, INK, "bold")
if open_schedule_days == 0:
    note = "No schedule impact recorded on any open RFI"
else:
    note = f"{open_schedule_days} days of schedule impact claimed on open RFIs"
text(RX + PAD, 966, note, 19, MUTED)
x = RX + RW - PAD  # draw the three counts from the right edge going left
for key in ("No", "Yes", "TBD"):
    count = int(cost_counts.get(key, 0))
    lab = text(x, 960, key, 22, INK, "bold", ha="right")
    x -= width(lab) + 10
    num = text(x, 957, str(count), 48, ORANGE if key == "TBD" and count else INK, "bold", ha="right")
    x -= width(num) + 36

# ================================================================ 7. footer note and save
footer = (f"Past due = open with response-required date before {short_date(as_of)}"
          + (f" ({', '.join(due_today['rfi_id'])} {'is' if len(due_today) == 1 else 'are'} due "
             f"{short_date(as_of)})" if len(due_today) else "")
          + ". Avg days = submitted to answered, closed RFIs only; void excluded. Source: RFI log.")
text(40, 1033, footer, 18, MUTED)

out_path = OUT_DIR / "weekly_rfi_dashboard.png"
fig.savefig(out_path, dpi=100, facecolor=BG)
plt.close(fig)

# ================================================================ 8. print the key numbers
print(f"As of {as_of:%Y-%m-%d}: {n_total} logged, {n_closed} closed, {n_void} void, {n_open} open")
print(f"Past due: {n_past_due} of {n_open} open; due on the as-of date: {list(due_today['rfi_id'])}")
print(f"Average days to answer: {overall_avg:.1f} ({len(answered)} RFIs)")
print("Open RFIs by assigned_to:\n", holding.to_string(index=False))
print("Oldest open:\n", oldest[["rfi_id", "days_open", "days_overdue"]].to_string(index=False))
print("Cost impact on open RFIs:", cost_counts.to_dict(), "| schedule days:", open_schedule_days)
print(f"Saved {out_path}")
