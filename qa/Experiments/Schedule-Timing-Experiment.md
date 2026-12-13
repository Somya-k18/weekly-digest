# Experiment: Which time of day works best for the scheduled run?

**Status:** Planned (start date: ______ , end date: ______)

## Background
The first scheduled run of the newsletter (Monday 7 December 2026) was planned for 03:30 UTC (09:00 IST). It had not started by 13:00 IST, so a manual run was needed. GitHub then started the scheduled run at 14:01:51 UTC (19:31 IST), **10 hours 32 minutes late** (see OBS-05 in `TESTING.md`). That run took 21 min 57 s and the email was created at 19:53 IST. Two separate things can go wrong around a scheduled run, and they have different causes:

1. **GitHub starts the job late, or not at all.** GitHub does not guarantee the exact start time of scheduled workflows, and busy periods can delay or skip them.
2. **Gemini is overloaded** at the time the job runs (BUG-001 and BUG-002 were both caused by this).

## Objective
Find a time slot where both problems are least likely, using measured data instead of guesses.

## Method
A separate lightweight workflow, **Timing Probe** (`.github/workflows/probe.yml`), runs at six times a day for the length of the experiment. Each run:
- records how many minutes late GitHub started the job (compared with the scheduled time);
- sends **one** realistic request (same kind of prompt as the newsletter, about 1,300 tokens) to the **main model**, with **no retries**, because a failure is the data. Backup models are tested only if `probe_all_models: true` is set in `config.yaml`;
- appends the result to `data/probe-log.csv`.

It sends no email. The run's **Summary** tab and `py probe_report.py` both show the results by time slot and by weekday.

| UTC cron | IST time |
|---|---|
| `17 0 * * *` | 05:47 |
| `17 4 * * *` | 09:47 |
| `17 8 * * *` | 13:47 |
| `17 12 * * *` | 17:47 |
| `17 16 * * *` | 21:47 |
| `17 20 * * *` | 01:47 |

The probe runs **every day**, so after 7 days each time slot has one sample for every weekday. The weekly newsletter itself now runs on Mondays at 00:47 UTC (06:17 IST), 30 minutes after the first probe slot, so the two never overlap.

Odd minutes are used on purpose, because GitHub is busiest at the start of each hour.

## Measures
| Measure | Where it comes from |
|---|---|
| GitHub start delay (minutes) | `github_delay_min` column |
| Run did not start at all | A missing row for an expected slot |
| Gemini result: `ok`, `503`, `429`, `timeout`, `network`, `error` | `result` column |
| Gemini response time (seconds) | `latency_s` column |

## Decision rule
Choose the slot with the highest Gemini success rate for the **main model**. If slots tie, choose the one with the lowest GitHub start delay. Avoid any slot where GitHub skipped runs.

## Limits of this experiment (read before trusting the result)
- A few days of data is a **small sample**. Treat the result as a hint, not a guarantee.
- Gemini load can differ by weekday. Monday is the newsletter day, so a week of data holds only one Monday per slot. Two weeks is better.
- Free-tier behaviour and Google's capacity can change at any time.
- The probe uses a fixed sample prompt, so it approximates but does not exactly match a real newsletter run.

## Quota use
Each probe is one request of about 1,300 tokens in and a few hundred out, so six probes a day is roughly 6 requests and 10,000 tokens a day. The exact free-tier daily limits were not checked; view your real usage at https://aistudio.google.com before and during the experiment.

## How to run and stop it
- **Start:** commit and push `probe.py`, `probe_report.py`, `config.yaml`, `.github/workflows/probe.yml` and `.github/workflows/weekly-digest.yml`. Click **Run workflow** on Timing Probe once to test it. Runs begin at the next slot.
- **Check (no install needed):** Actions → Timing Probe → the latest run → **Summary**. Or open `data/probe-log.csv` on GitHub, which shows as a table.
- **Check (on your PC):** in GitHub Desktop click **Fetch origin** then **Pull origin**, then run `py probe_report.py`.
- **Stop:** Actions → Timing Probe → the **…** menu → **Disable workflow**.

## Results
*(Fill in after the experiment.)*

| IST slot | Runs | Avg GitHub delay (min) | Max delay (min) | Main model success | Avg response time |
|---|---|---|---|---|---|
| 05:47 | | | | | |
| 09:47 | | | | | |
| 13:47 | | | | | |
| 17:47 | | | | | |
| 21:47 | | | | | |
| 01:47 | | | | | |

**Decision:** ______________________

**New newsletter schedule (cron, UTC):** ______________________

**Follow-up:** if GitHub skipped scheduled runs, raise a bug report (BUG-004) with this data as evidence.
