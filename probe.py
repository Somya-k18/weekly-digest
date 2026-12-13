#!/usr/bin/env python3
"""
Timing probe
============
Answers one question: at what time of day do GitHub Actions AND Gemini work best?

Each run it
  1. works out how late GitHub started the job compared with its scheduled time,
  2. sends ONE realistic request (same kind of prompt the newsletter uses, about
     1,300 tokens) to the main model only, to keep quota use small. Set
     `probe_all_models: true` in config.yaml to also test the backup models,
  3. appends the result to data/probe-log.csv.

It never sends email and never retries, because a failure IS the data.
Read the results with:  py probe_report.py

Environment variables (set by the workflow):
    GEMINI_API_KEY   required
    SCHEDULE_CRON    the cron line that started the run (empty for manual runs)
    EVENT_NAME       "schedule" or "workflow_dispatch"
"""
import csv
import json
import os
import re
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

import yaml

import digest

LOG = Path("data/probe-log.csv")
FIELDS = ["utc_time", "ist_slot", "event", "github_delay_min", "model", "result", "latency_s", "detail"]


def slot_info(cron, now_utc):
    """Return (IST slot label, GitHub start delay in minutes) from a cron line like '47 0 * * *'.

    Manual runs have no cron line, so they return ('manual', '').
    A negative delay means GitHub started the job early (rare).
    """
    m = re.match(r"^\s*(\d+)\s+(\d+)\s", cron or "")
    if not m:
        return "manual", ""
    minute, hour = int(m.group(1)), int(m.group(2))
    sched_min = hour * 60 + minute
    now_min = now_utc.hour * 60 + now_utc.minute + now_utc.second / 60
    delay = (now_min - sched_min) % 1440
    if delay > 720:  # the slot belongs to "yesterday" in UTC terms, so this was an early start
        delay -= 1440
    ist_min = (sched_min + 330) % 1440  # IST = UTC + 5:30
    return f"{ist_min // 60:02d}:{ist_min % 60:02d}", round(delay, 1)


def classify(message):
    """Turn an error message into a short result code."""
    if "HTTP 503" in message:
        return "503"
    if "HTTP 429" in message:
        return "429"
    if "HTTP 500" in message:
        return "500"
    if "timed out" in message or "TimeoutError" in message:
        return "timeout"
    if "network error" in message:
        return "network"
    if "HTTP 4" in message:
        return "client_error"  # for example 404 = model name retired
    return "error"


def sample_prompt(cfg):
    """A fixed prompt shaped like the real newsletter prompt (20 candidates in, 4 items out)."""
    candidates = [{"id": i, "source": "Sample Feed", "title": f"Sample tool number {i}",
                   "text": "A short sample description of a developer tool for testing and automation work.",
                   "published": "2026-12-01"} for i in range(20)]
    return digest.render_prompt(
        digest.TOPIC_PROMPT, NAME="Timing probe", READER=cfg["reader_profile"].strip(),
        TOPIC="QA & Testing", DESC="Testing tools and automation", DAYS=8, N=4,
        CANDIDATES=json.dumps(candidates))


def probe_model(model, prompt, api_key):
    """One request, no retries. Returns (result code, latency seconds, detail)."""
    start = time.time()
    try:
        data = digest.gemini_json(prompt, model, api_key, retries=1)
        latency = round(time.time() - start, 1)
        if isinstance(data, dict) and data.get("items"):
            return "ok", latency, ""
        return "bad_response", latency, "reply had no items"
    except RuntimeError as exc:
        latency = round(time.time() - start, 1)
        text = " ".join(str(exc).split())
        return classify(text), latency, text[:120]


def append_rows(rows):
    LOG.parent.mkdir(parents=True, exist_ok=True)
    new_file = not LOG.exists()
    with LOG.open("a", newline="", encoding="utf-8") as fh:
        writer = csv.DictWriter(fh, fieldnames=FIELDS)
        if new_file:
            writer.writeheader()
        writer.writerows(rows)


def main():
    api_key = os.environ.get("GEMINI_API_KEY", "").strip()
    if not api_key:
        sys.exit("GEMINI_API_KEY is not set.")
    cfg = yaml.safe_load(Path("config.yaml").read_text(encoding="utf-8"))
    models = [cfg["model"]]
    if cfg.get("probe_all_models"):  # off by default: every extra model costs one more request per probe
        models += list(cfg.get("fallback_models") or [])

    now = datetime.now(timezone.utc)
    slot, delay = slot_info(os.environ.get("SCHEDULE_CRON", ""), now)
    event = os.environ.get("EVENT_NAME", "") or "manual"
    prompt = sample_prompt(cfg)

    rows = []
    for model in models:
        result, latency, detail = probe_model(model, prompt, api_key)
        rows.append({"utc_time": now.strftime("%Y-%m-%dT%H:%M:%SZ"), "ist_slot": slot, "event": event,
                     "github_delay_min": delay, "model": model, "result": result,
                     "latency_s": latency, "detail": detail})
        print(f"{model}: {result} in {latency}s {detail}")
        time.sleep(3)  # small gap between the requests
    append_rows(rows)
    print(f"slot={slot} github_delay_min={delay} -> logged {len(rows)} row(s) to {LOG}")


if __name__ == "__main__":
    main()
