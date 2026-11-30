"""RFI log analysis for the Canyon View Medical Office Building (synthetic data).

What this script does:
  1. Reads rfi_log.csv (it never changes that file).
  2. Works out the "as of" date = the latest date_submitted or date_answered in the file.
  3. Average calendar days to answer, by discipline and by assigned_to (Void RFIs left out).
  4. Lists Open RFIs that are past due as of that date.
  5. Counts RFIs submitted per month.
  6. Saves tables (CSV) and a bar chart to outputs/, and writes REPORT.md.

Run it with:  python rfi_analysis.py
"""

from pathlib import Path

import matplotlib

matplotlib.use("Agg")  # draw charts to files only (no pop-up window needed)
import matplotlib.pyplot as plt
import pandas as pd

# ---------------------------------------------------------------- file locations
# Everything is found relative to this script, so it works from any folder.
BASE = Path(__file__).resolve().parent
CSV_PATH = BASE / "rfi_log.csv"
OUT_DIR = BASE / "outputs"
OUT_DIR.mkdir(exist_ok=True)  # create outputs/ if it doesn't exist yet

# ---------------------------------------------------------------- 1. load the data
# parse_dates turns the date text into real dates so we can subtract them.
df = pd.read_csv(
    CSV_PATH,
    parse_dates=["date_submitted", "date_required", "date_answered"],
)

# ---------------------------------------------------------------- 2. "as of" date
# Instead of typing a date in, use the latest date anywhere in the log.
# A future export will automatically move this date forward.
as_of = max(df["date_submitted"].max(), df["date_answered"].max())
as_of_text = as_of.strftime("%Y-%m-%d")


# ---------------------------------------------------------------- 3. days to answer
# Judgment calls:
#   * Calendar days (weekends count), matching the README's default.
#   * Void RFIs are left out (withdrawn/duplicate, so no real turnaround).
#   * Only RFIs that actually have an answer date can be averaged, so Open RFIs
#     drop out naturally (they have no date_answered yet).
answered = df[(df["status"] != "Void") & df["date_answered"].notna()].copy()
answered["days_to_answer"] = (answered["date_answered"] - answered["date_submitted"]).dt.days


def summarize(group_col):
    """Average / median / count of days to answer for each value of group_col."""
    table = (
        answered.groupby(group_col)["days_to_answer"]
        .agg(avg_days="mean", median_days="median", rfis_counted="count")
        .round(1)
        .sort_values("avg_days", ascending=False)  # slowest first
        .reset_index()
    )
    return table


by_discipline = summarize("discipline")
by_assigned = summarize("assigned_to")

# ---------------------------------------------------------------- 4. past-due open RFIs
# Past due = still Open AND the required date is before the as-of date.
# (An RFI due exactly on the as-of date is not yet late.)
open_rfis = df[df["status"] == "Open"].copy()
past_due = open_rfis[open_rfis["date_required"] < as_of].copy()
past_due["days_overdue"] = (as_of - past_due["date_required"]).dt.days
past_due = past_due.sort_values("days_overdue", ascending=False)
past_due_cols = [
    "rfi_id", "discipline", "subject", "assigned_to", "priority",
    "date_submitted", "date_required", "days_overdue",
]
past_due = past_due[past_due_cols]

# ---------------------------------------------------------------- 5. RFIs per month
# Judgment call: every submitted RFI counts, Void included (it was still
# submitted). A separate Void column lets you subtract them if you prefer.
df["month"] = df["date_submitted"].dt.to_period("M").astype(str)  # e.g. "2025-11"
per_month = (
    df.groupby("month")
    .agg(rfis_submitted=("rfi_id", "count"), of_which_void=("status", lambda s: (s == "Void").sum()))
    .reset_index()
)

# ---------------------------------------------------------------- 6. save the tables
by_discipline.to_csv(OUT_DIR / "avg_days_by_discipline.csv", index=False)
by_assigned.to_csv(OUT_DIR / "avg_days_by_assigned_to.csv", index=False)
past_due.to_csv(OUT_DIR / "past_due_open_rfis.csv", index=False)
per_month.to_csv(OUT_DIR / "rfis_per_month.csv", index=False)

# ---------------------------------------------------------------- 7. bar chart
chart_path = OUT_DIR / "avg_days_by_discipline.png"
plot_data = by_discipline.sort_values("avg_days", ascending=True)  # biggest bar ends up on top

fig, ax = plt.subplots(figsize=(8, 4.5), dpi=150)
bars = ax.barh(plot_data["discipline"], plot_data["avg_days"], color="#257de0", height=0.6)

# Put the number at the end of each bar so no one has to read it off the axis.
for bar, value in zip(bars, plot_data["avg_days"]):
    ax.text(value + 0.1, bar.get_y() + bar.get_height() / 2, f"{value:.1f}",
            va="center", ha="left", fontsize=10, color="#191919")

ax.set_title("Average calendar days to answer an RFI, by discipline", loc="left",
             fontsize=12, color="#191919")
ax.set_xlabel(f"Days from submitted to answered (Void excluded; as of {as_of_text})",
              fontsize=9, color="#666666")
ax.set_xlim(0, plot_data["avg_days"].max() * 1.12)
# Quiet the chart: light grid, no box lines except the baseline.
ax.xaxis.grid(True, color="#e5e5e5", linewidth=0.8)
ax.set_axisbelow(True)
for side in ("top", "right", "left"):
    ax.spines[side].set_visible(False)
ax.spines["bottom"].set_color("#c8c8c8")
ax.tick_params(length=0, colors="#444444")
fig.tight_layout()
fig.savefig(chart_path)
plt.close(fig)


# ---------------------------------------------------------------- 8. write REPORT.md
def md_table(table):
    """Turn a DataFrame into a Markdown table (so we need no extra packages)."""
    cols = list(table.columns)
    lines = ["| " + " | ".join(cols) + " |", "|" + "|".join(["---"] * len(cols)) + "|"]
    for _, row in table.iterrows():
        cells = [v.strftime("%Y-%m-%d") if isinstance(v, pd.Timestamp) else str(v) for v in row]
        lines.append("| " + " | ".join(cells) + " |")
    return "\n".join(lines)


overall_avg = answered["days_to_answer"].mean()
slow_d, fast_d = by_discipline.iloc[0], by_discipline.iloc[-1]
slow_a, fast_a = by_assigned.iloc[0], by_assigned.iloc[-1]
busiest = per_month.loc[per_month["rfis_submitted"].idxmax()]

findings = [
    f"**As-of date:** {as_of_text} (latest date_submitted or date_answered in the log).",
    f"**Size of the log:** {len(df)} RFIs: {(df['status'] == 'Closed').sum()} Closed, "
    f"{(df['status'] == 'Open').sum()} Open, {(df['status'] == 'Void').sum()} Void.",
    f"**Overall turnaround:** {overall_avg:.1f} calendar days on average across "
    f"{len(answered)} answered, non-Void RFIs.",
    f"**By discipline:** slowest is {slow_d['discipline']} ({slow_d['avg_days']} days); "
    f"fastest is {fast_d['discipline']} ({fast_d['avg_days']} days).",
    f"**By assigned_to:** slowest is {slow_a['assigned_to']} ({slow_a['avg_days']} days); "
    f"fastest is {fast_a['assigned_to']} ({fast_a['avg_days']} days).",
]
if len(past_due):
    worst = past_due.iloc[0]
    findings.append(
        f"**Past due:** {len(past_due)} of {len(open_rfis)} Open RFIs are past due; the worst is "
        f"{worst['rfi_id']} ({worst['subject']}, assigned to {worst['assigned_to']}), "
        f"{worst['days_overdue']} days overdue."
    )
else:
    findings.append(f"**Past due:** none of the {len(open_rfis)} Open RFIs are past due.")
findings.append(
    f"**Busiest month:** {busiest['month']} with {busiest['rfis_submitted']} RFIs submitted."
)

report = f"""# RFI Log Report: Canyon View Medical Office Building

As of **{as_of_text}**. Generated by `rfi_analysis.py` from `rfi_log.csv` (synthetic data).

## Key findings

{chr(10).join("- " + f for f in findings)}

## Average days to answer by discipline

![Average days to answer by discipline](outputs/avg_days_by_discipline.png)

{md_table(by_discipline)}

## Average days to answer by assigned_to

{md_table(by_assigned)}

## Open RFIs that are past due

{md_table(past_due) if len(past_due) else "None."}

## RFIs submitted per month

{md_table(per_month)}

## Method and judgment calls

- **Days to answer** = `date_answered` minus `date_submitted`, in **calendar days** (weekends count).
- **Void RFIs are excluded** from the averages, and Open RFIs have no answer date, so only answered RFIs are averaged.
- **Past due** = status Open and `date_required` earlier than the as-of date. Days overdue = as-of date minus `date_required`.
- **Per-month counts include Void RFIs** (they were still submitted); the `of_which_void` column shows how many.
- **As-of date** is the latest `date_submitted` or `date_answered` in the file, so a future export updates it automatically.

Tables are also saved as CSV files in `outputs/`.
"""
(BASE / "REPORT.md").write_text(report, encoding="utf-8")

# ---------------------------------------------------------------- 9. print the key numbers
print(f"As of: {as_of_text}")
print(f"\nAverage days to answer, overall: {overall_avg:.1f} ({len(answered)} RFIs)")
print("\nBy discipline:\n", by_discipline.to_string(index=False))
print("\nBy assigned_to:\n", by_assigned.to_string(index=False))
print(f"\nPast-due open RFIs: {len(past_due)} of {len(open_rfis)} open")
print(past_due.to_string(index=False))
print("\nRFIs per month:\n", per_month.to_string(index=False))
print("\nSaved tables, chart and REPORT.md.")
