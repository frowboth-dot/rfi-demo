# CM AI Lab

Starter files for the Claude Code assignment.

**All data here is synthetic.** The project, companies, and numbers are invented for teaching. Never put real project data, client documents, or personal information in a public repository.

## The project

Canyon View Medical Office Building (fictional)

- 4-story, steel-frame medical office building in the Phoenix area
- Notice to proceed: November 3, 2025
- Data exported: **October 30, 2026** (the latest date in the current file). For any aging or past-due calculation, the "as of" date is the **latest `date_submitted` or `date_answered` in `rfi_log.csv`**, not today's date. For the current export that works out to 2026-10-30, and a future export will move the date forward automatically.

## Files

| File | What it is |
|---|---|
| `rfi_log.csv` | The project's RFI log: 250 RFIs |
| `CLAUDE.md` | Standing instructions that Claude Code reads at the start of every session |
| `requirements.txt` | Python packages the scripts need |
| `rfi_analysis.py` | Analysis script. Run with `python rfi_analysis.py`. Calculates average days to answer (by discipline and by assigned_to, Void excluded), past-due open RFIs, and RFIs per month |
| `REPORT.md` | Written by `rfi_analysis.py`: key findings, tables, and the chart |
| `dashboard.py` | Builds the Weekly RFI Dashboard: `index.html` (one self-contained web page, Inter font embedded) and `outputs/rfi_dashboard.png` (a picture of the same page). Recalculates every number from `rfi_log.csv` (Void left out, calendar days, as-of = latest date in the file). Run with `python dashboard.py`. The first time only, also run `python -m playwright install chromium` to download the browser used for the picture |
| `index.html` | The dashboard web page written by `dashboard.py`. Double-click to open it in any browser |
| `dashboard-design.html` | The original design, saved unchanged for reference. `dashboard.py` reproduces it with live numbers |
| `.github/workflows/update-dashboard.yml` | GitHub Action that rebuilds the report and dashboard and publishes `index.html` to GitHub Pages whenever `rfi_log.csv`, `dashboard.py`, or `rfi_analysis.py` changes on `main` (or when started by hand from the Actions tab). One-time setup: repository Settings > Pages > Source: "GitHub Actions" |
| `fonts/` | Inter font files (trimmed to the characters the page uses) plus their license. `dashboard.py` embeds them in `index.html` |
| `rfi_dashboard.py` | Draws the one-page Weekly RFI Dashboard for the OAC meeting (`outputs/weekly_rfi_dashboard.png`). Run with `python rfi_dashboard.py`. Every number is calculated from the log |
| `outputs/` | Where scripts save charts and tables (created the first time a script runs) |

## Data dictionary: rfi_log.csv

| Column | Meaning |
|---|---|
| `rfi_id` | RFI number |
| `date_submitted` | Date the RFI was sent to the design team |
| `discipline` | Civil, Structural, Architectural, Mechanical, Electrical, Plumbing, Fire Protection |
| `subject` | Short description of the question |
| `submitted_by` | Subcontractor (or the GC) that raised the question |
| `priority` | High (answer due in 3 days), Medium (7 days), Low (10 days) |
| `assigned_to` | Who must answer: Architect, Structural Engineer, MEP Engineer, Civil Engineer, Owner |
| `date_required` | Date the answer is due |
| `date_answered` | Date the answer came back (blank if not answered) |
| `status` | Closed (answered), Open (still waiting), Void (withdrawn or duplicate) |
| `cost_impact` | Yes, No, or TBD |
| `schedule_impact_days` | Calendar days of schedule impact claimed (0 if none) |

Durations are calendar days unless you decide otherwise. Whatever you choose, say which one you used.
