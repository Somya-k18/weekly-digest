#!/usr/bin/env python3
"""
Summarize data/probe-log.csv: which time slot works best?

Usage (Windows):   py probe_report.py
Only scheduled runs are counted (manual test runs are ignored).
"""
import csv
import sys
from collections import defaultdict
from datetime import datetime, timedelta
from pathlib import Path

LOG = Path("data/probe-log.csv")


def load(path=LOG):
    with path.open(newline="", encoding="utf-8") as fh:
        return [r for r in csv.DictReader(fh) if r["event"] == "schedule"]


def table(rows, headers):
    widths = [max(len(str(x)) for x in col) for col in zip(headers, *rows)] if rows else [len(h) for h in headers]
    line = "  ".join(h.ljust(w) for h, w in zip(headers, widths))
    out = [line, "-" * len(line)]
    for r in rows:
        out.append("  ".join(str(x).ljust(w) for x, w in zip(r, widths)))
    return "\n".join(out)


def report(rows):
    if not rows:
        return "No scheduled runs in the log yet."
    # 1) GitHub start delay (one value per run, not per model)
    runs = {}
    for r in rows:
        runs[(r["ist_slot"], r["utc_time"])] = float(r["github_delay_min"])
    by_slot = defaultdict(list)
    for (slot, _), delay in runs.items():
        by_slot[slot].append(delay)
    delay_rows = [(s, len(v), f"{sum(v) / len(v):.1f}", f"{max(v):.1f}") for s, v in sorted(by_slot.items())]
    text = ["GITHUB START DELAY (minutes late; lower is better)",
            table(delay_rows, ["IST slot", "runs", "avg delay", "max delay"]), ""]

    # 2) Gemini results per model and slot
    models = sorted({r["model"] for r in rows})
    for model in models:
        grouped = defaultdict(list)
        for r in rows:
            if r["model"] == model:
                grouped[r["ist_slot"]].append(r)
        res_rows = []
        for slot, items in sorted(grouped.items()):
            ok = [i for i in items if i["result"] == "ok"]
            fails = defaultdict(int)
            for i in items:
                if i["result"] != "ok":
                    fails[i["result"]] += 1
            avg = f"{sum(float(i['latency_s']) for i in ok) / len(ok):.1f}s" if ok else "-"
            res_rows.append((slot, f"{len(ok)}/{len(items)}", f"{100 * len(ok) // len(items)}%", avg,
                             ", ".join(f"{k} x{v}" for k, v in sorted(fails.items())) or "-"))
        text += [f"GEMINI MODEL: {model}",
                 table(res_rows, ["IST slot", "ok", "success", "avg time", "failures"]), ""]
    # 3) Weekday view, main model only (IST weekday of the moment the job started)
    main_model = models[0] if len(models) == 1 else None
    weekday_rows = []
    order = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"]
    per_day = defaultdict(list)
    for r in rows:
        if main_model is not None and r["model"] != main_model:
            continue
        try:
            started = datetime.strptime(r["utc_time"], "%Y-%m-%dT%H:%M:%SZ") + timedelta(hours=5, minutes=30)
        except ValueError:
            continue
        per_day[started.strftime("%a")].append(r)
    for day in order:
        items = per_day.get(day)
        if items:
            ok = sum(1 for i in items if i["result"] == "ok")
            weekday_rows.append((day, f"{ok}/{len(items)}", f"{100 * ok // len(items)}%"))
    if weekday_rows:
        text += ["BY WEEKDAY (IST)" + ("" if main_model else " - main model only needs one model in the log; skipped"),
                 table(weekday_rows, ["day", "ok", "success"]), ""]
    text.append("Pick the slot with the highest success for your main model, then the lowest GitHub delay.")
    text.append("A few days of data is a small sample: treat the result as a hint, not a guarantee.")
    return "\n".join(text)


if __name__ == "__main__":
    if not LOG.exists():
        sys.exit("data/probe-log.csv not found. Pull the latest changes in GitHub Desktop first.")
    print(report(load()))
