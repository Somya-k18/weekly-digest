#!/usr/bin/env python3
"""
Weekly Digest
=============
RSS feeds -> Gemini (pick + summarize) -> HTML newsletter -> email + GitHub Pages archive.

Everything topic-specific lives in config.yaml, so you can reuse this script
for any other newsletter by changing the config only.

Usage:
    python digest.py --demo                 # preview layout with sample data (no API key, no network)
    python digest.py --no-email             # real run, but don't send email
    python digest.py                        # real run + email
    python digest.py --config other.yaml    # use a different newsletter config

Secrets (environment variables):
    GEMINI_API_KEY        required for real runs
    GMAIL_ADDRESS         sender address (also the default recipient)
    GMAIL_APP_PASSWORD    Gmail "app password" (not your normal password)
    EMAIL_TO              optional, comma-separated recipients
"""
import argparse
import html
import http.client
import json
import os
import re
import smtplib
import ssl
import sys
import time
import urllib.error
import urllib.request
import xml.etree.ElementTree as ET
from datetime import datetime, timedelta, timezone
from email.header import Header
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText
from email.utils import formataddr, parsedate_to_datetime
from pathlib import Path

import yaml

USER_AGENT = "Mozilla/5.0 (compatible; WeeklyDigestBot/1.0)"
GEMINI_URL = "https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"
SEEN_FILE = Path("data/seen.json")
START_TIME = time.time()
TIME_BUDGET_SECONDS = 22 * 60  # stop asking the AI after this, so the job ends before the 30-minute workflow limit

# pricing label -> (text colour, background colour)
BADGES = {
    "Free": ("#166534", "#dcfce7"),
    "Freemium": ("#92400e", "#fef3c7"),
    "Paid": ("#991b1b", "#fee2e2"),
    "Open source": ("#1e40af", "#dbeafe"),
    "Unknown": ("#374151", "#e5e7eb"),
}


def log(msg):
    print(msg, file=sys.stderr, flush=True)


# --------------------------------------------------------------------------
# 1. Collect: read RSS / Atom feeds
# --------------------------------------------------------------------------
def http_get(url, timeout=25):
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return resp.read()


def strip_tags(text):
    text = re.sub(r"<[^>]+>", " ", text or "")
    return re.sub(r"\s+", " ", html.unescape(text)).strip()


def parse_date(value):
    if not value:
        return None
    value = value.strip()
    parsed = None
    try:
        parsed = parsedate_to_datetime(value)  # RSS style
    except Exception:
        try:
            parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))  # Atom style
        except Exception:
            return None
    if parsed is None:
        return None
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=timezone.utc)
    return parsed


def _local(tag):
    return tag.rsplit("}", 1)[-1]


def parse_feed(xml_bytes):
    """Parse RSS 2.0 or Atom into a list of dicts: title, link, summary, date."""
    root = ET.fromstring(xml_bytes)
    entries = []
    for el in root.iter():
        if _local(el.tag) not in ("item", "entry"):
            continue
        data = {}
        for child in el:
            name = _local(child.tag)
            if name == "link":
                href = child.get("href")
                if href:  # Atom
                    if child.get("rel", "alternate") == "alternate" and "link" not in data:
                        data["link"] = href
                elif child.text and "link" not in data:  # RSS
                    data["link"] = child.text.strip()
            elif name == "group":  # YouTube: <media:group><media:description>
                for sub in child:
                    if _local(sub.tag) == "description":
                        data.setdefault("description", "".join(sub.itertext()))
            elif name in ("title", "description", "summary", "content",
                          "pubDate", "published", "updated", "date"):
                data.setdefault(name, "".join(child.itertext()))
        text = data.get("description") or data.get("summary") or data.get("content") or ""
        date = None
        for key in ("pubDate", "published", "updated", "date"):
            date = parse_date(data.get(key))
            if date:
                break
        entries.append({
            "title": strip_tags(data.get("title", "")),
            "link": (data.get("link") or "").strip(),
            "summary": strip_tags(text)[:400],
            "date": date,
        })
    return entries


def youtube_id(link):
    m = re.search(r"(?:youtube\.com/watch\?v=|youtu\.be/)([\w-]{11})", link or "")
    return m.group(1) if m else ""


def collect_candidates(cfg, topic, seen, now_utc):
    cutoff = now_utc - timedelta(days=cfg.get("days_back", 8))
    keywords = [k.lower() for k in topic.get("keywords", [])]
    per_feed = cfg.get("per_feed_limit", 8)
    cap = cfg.get("max_candidates_per_topic", 40)
    candidates, links = [], set()

    for feed in topic.get("feeds", []):
        try:
            entries = parse_feed(http_get(feed["url"]))
        except Exception as exc:  # a broken feed must never kill the whole run
            log(f"  ! skipped feed '{feed['name']}': {exc}")
            continue
        entries.sort(key=lambda e: e["date"] or datetime.min.replace(tzinfo=timezone.utc), reverse=True)
        taken = 0
        for e in entries:
            if taken >= per_feed:
                break
            if not e["link"] or not e["title"] or e["link"] in links or e["link"] in seen:
                continue
            if e["date"] and e["date"] < cutoff:
                continue
            if feed.get("filter") and keywords:
                blob = f"{e['title']} {e['summary']}".lower()
                if not any(k in blob for k in keywords):
                    continue
            links.add(e["link"])
            candidates.append({
                "source": feed["name"],
                "title": e["title"],
                "link": e["link"],
                "summary": e["summary"],
                "date_str": e["date"].strftime("%Y-%m-%d") if e["date"] else "",
            })
            taken += 1
        log(f"  - {feed['name']}: {taken} candidate(s)")

    candidates = candidates[:cap]
    for i, c in enumerate(candidates):
        c["id"] = i
    return candidates


# --------------------------------------------------------------------------
# 2. Summarize: ask Gemini to choose + describe items (links always come from the feeds)
# --------------------------------------------------------------------------
TOPIC_PROMPT = """You are the editor of a weekly newsletter called "<<NAME>>".

READER: <<READER>>
TOPIC: <<TOPIC>> - <<DESC>>

Below are candidate items collected from RSS feeds over the last <<DAYS>> days.
Pick the <<N>> most useful, genuinely new or noteworthy items for this reader.
Prefer new tools, releases, techniques and tutorials. Skip pure opinion, funding
news, duplicates, ads and spam. If fewer than <<N>> are worth including, return fewer.

RULES
- Use ONLY the candidates below and refer to each by its "id". Never invent items or links.
- "title": short, clean name of the tool or story (max 70 characters).
- "summary": at most 2 sentences, plain language, based on the candidate text.
- "pricing": exactly one of "Free", "Freemium", "Paid", "Open source", "Unknown".
  Use anything other than "Unknown" only if the text or your reliable knowledge of
  this exact tool makes it clear.
- "pricing_note": a few words of detail (e.g. "free tier, paid from $20/mo") or "Check the official site".
- "how_to_use": 1-2 concrete sentences on how THIS reader could use it in this topic's area.

Return JSON only, in this shape:
{"items": [{"id": 0, "title": "", "summary": "", "pricing": "", "pricing_note": "", "how_to_use": ""}]}

CANDIDATES:
<<CANDIDATES>>
"""

OVERVIEW_PROMPT = """You are the editor of a weekly newsletter called "<<NAME>>".
READER: <<READER>>

Here are this week's selected items (JSON, each with an "n" number):
<<ITEMS>>

Write:
- "tldr": a list of exactly 3 short bullet strings (max 25 words each) with the week's biggest takeaways.
- "pick_n": the "n" of the single item most worth trying this week for this reader.
- "pick_reason": 1-2 sentences on why, ending with one small first step to try it.

Return JSON only: {"tldr": ["", "", ""], "pick_n": 0, "pick_reason": ""}
"""


def render_prompt(template, **values):
    for key, val in values.items():
        template = template.replace(f"<<{key}>>", str(val))
    return template


def parse_json_text(text):
    text = text.strip()
    text = re.sub(r"^```(?:json)?\s*|\s*```$", "", text)
    return json.loads(text)


def gemini_json(prompt, model, api_key, retries=5):
    body = json.dumps({
        "contents": [{"parts": [{"text": prompt}]}],
        "generationConfig": {"responseMimeType": "application/json", "temperature": 0.3},
    }).encode()
    last_error = None
    for attempt in range(retries):
        req = urllib.request.Request(
            GEMINI_URL.format(model=model), data=body,
            headers={"Content-Type": "application/json", "x-goog-api-key": api_key},
        )
        try:
            with urllib.request.urlopen(req, timeout=90) as resp:
                data = json.load(resp)
            parts = data["candidates"][0]["content"]["parts"]
            text = "".join(p.get("text", "") for p in parts if not p.get("thought"))
            return parse_json_text(text)
        except urllib.error.HTTPError as exc:
            detail = exc.read().decode(errors="replace")[:300]
            last_error = f"HTTP {exc.code}: {detail}"
            if exc.code in (429, 500, 503) and attempt < retries - 1:
                wait = 15 * (attempt + 1)
                log(f"  ! Gemini {exc.code}, retrying in {wait}s")
                time.sleep(wait)
                continue
            break
        except (urllib.error.URLError, TimeoutError, ConnectionError, OSError, http.client.HTTPException) as exc:
            # timeouts, dropped connections, DNS hiccups (HTTPError is handled above)
            last_error = f"network error ({exc!r})"
            if attempt < retries - 1:
                wait = 15 * (attempt + 1)
                log(f"  ! {last_error}, retrying in {wait}s")
                time.sleep(wait)
                continue
            break
        except (KeyError, IndexError, json.JSONDecodeError) as exc:
            last_error = f"unexpected response ({exc!r})"
            log(f"  ! {last_error}, retrying")
            time.sleep(3)
    raise RuntimeError(f"Gemini request failed: {last_error}")


def ask_gemini(cfg, prompt, api_key):
    """Try the main model; if it stays unavailable, try each model in fallback_models."""
    models = [cfg["model"]] + list(cfg.get("fallback_models") or [])
    last = None
    for i, model in enumerate(models):
        if time.time() - START_TIME > TIME_BUDGET_SECONDS:
            raise RuntimeError("time budget used up, skipping this AI call")
        try:
            return gemini_json(prompt, model, api_key, retries=5 if i == 0 else 2)
        except RuntimeError as exc:
            last = exc
            log(f"  ! model '{model}' failed: {str(exc)[:120]}")
    raise last


def pick_items(cfg, topic, candidates, api_key):
    n = cfg.get("items_per_topic", 4)
    slim = [{"id": c["id"], "source": c["source"], "title": c["title"],
             "text": c["summary"], "published": c["date_str"]} for c in candidates]
    prompt = render_prompt(
        TOPIC_PROMPT, NAME=cfg["newsletter_name"], READER=cfg["reader_profile"].strip(),
        TOPIC=topic["name"], DESC=topic.get("description", ""), DAYS=cfg.get("days_back", 8),
        N=n, CANDIDATES=json.dumps(slim, ensure_ascii=False),
    )
    data = ask_gemini(cfg, prompt, api_key)
    picked, used = [], set()
    for it in data.get("items", []):
        try:
            idx = int(it["id"])
        except (KeyError, TypeError, ValueError):
            continue
        if idx in used or not 0 <= idx < len(candidates):
            continue
        used.add(idx)
        cand = candidates[idx]
        pricing = it.get("pricing", "Unknown")
        picked.append({
            "title": (it.get("title") or cand["title"])[:90],
            "summary": it.get("summary", ""),
            "pricing": pricing if pricing in BADGES else "Unknown",
            "pricing_note": it.get("pricing_note", ""),
            "how_to_use": it.get("how_to_use", ""),
            "link": cand["link"],  # always the real link from the feed
            "source": cand["source"],
            "video_id": youtube_id(cand["link"]),
        })
        if len(picked) >= n:
            break
    return picked


def build_overview(cfg, sections, api_key):
    flat = []
    for sec in sections:
        for item in sec["items"]:
            flat.append({"n": len(flat), "topic": sec["name"], "title": item["title"], "summary": item["summary"]})
    if not flat:
        return [], None
    prompt = render_prompt(OVERVIEW_PROMPT, NAME=cfg["newsletter_name"],
                           READER=cfg["reader_profile"].strip(),
                           ITEMS=json.dumps(flat, ensure_ascii=False))
    data = ask_gemini(cfg, prompt, api_key)
    tldr = [str(x) for x in data.get("tldr", [])][:3]
    pick = None
    try:
        n = int(data.get("pick_n"))
        if 0 <= n < len(flat):
            pick = {"title": flat[n]["title"], "topic": flat[n]["topic"],
                    "reason": data.get("pick_reason", "")}
            link = [it for sec in sections for it in sec["items"]][n]["link"]
            pick["link"] = link
    except (TypeError, ValueError):
        pass
    return tldr, pick


# --------------------------------------------------------------------------
# 3. Render: HTML newsletter (inline CSS so it also works in email clients)
# --------------------------------------------------------------------------
def esc(text):
    return html.escape(str(text or ""), quote=True)


def render_html(cfg, issue):
    name = esc(cfg["newsletter_name"])
    out = [f"""<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{name} - {esc(issue['date_label'])}</title></head>
<body style="margin:0;padding:0;background:#f3f4f6;">
<div style="max-width:640px;margin:0 auto;padding:16px;font-family:-apple-system,Segoe UI,Roboto,Helvetica,Arial,sans-serif;color:#111827;line-height:1.5;">
<div style="background:#111827;color:#ffffff;border-radius:12px;padding:22px 20px;">
  <div style="font-size:22px;font-weight:700;">{name}</div>
  <div style="font-size:13px;color:#9ca3af;margin-top:4px;">{esc(issue['date_label'])}"""]
    if issue.get("view_url"):
        out.append(f' &middot; <a href="{esc(issue["view_url"])}" style="color:#93c5fd;">View online</a>')
    out.append("</div></div>")

    if issue.get("tldr"):
        out.append('<div style="background:#ffffff;border-radius:12px;padding:16px 20px;margin-top:14px;">'
                   '<div style="font-weight:700;margin-bottom:6px;">TL;DR</div><ul style="margin:0;padding-left:20px;">')
        for line in issue["tldr"]:
            out.append(f'<li style="margin-bottom:4px;">{esc(line)}</li>')
        out.append("</ul></div>")

    pick = issue.get("pick")
    if pick:
        out.append(f"""<div style="background:#eef2ff;border:1px solid #c7d2fe;border-radius:12px;padding:16px 20px;margin-top:14px;">
<div style="font-weight:700;color:#3730a3;">&#127919; Try this week</div>
<div style="font-size:16px;font-weight:600;margin-top:4px;"><a href="{esc(pick['link'])}" style="color:#1e1b4b;text-decoration:none;">{esc(pick['title'])}</a></div>
<div style="margin-top:4px;">{esc(pick['reason'])}</div></div>""")

    for sec in issue["sections"]:
        out.append(f'<h2 style="font-size:18px;margin:26px 4px 10px;">{esc(sec.get("emoji", ""))} {esc(sec["name"])}</h2>')
        if not sec["items"]:
            out.append(f'<div style="background:#ffffff;border-radius:12px;padding:14px 18px;color:#6b7280;">{esc(sec.get("note") or "Nothing noteworthy found this week.")}</div>')
        for it in sec["items"]:
            fg, bg = BADGES.get(it["pricing"], BADGES["Unknown"])
            label = "Pricing: check site" if it["pricing"] == "Unknown" else it["pricing"]
            button = "&#9654; Watch video" if it.get("video_id") else "Read article &rarr;"
            card = ['<div style="background:#ffffff;border:1px solid #e5e7eb;border-radius:12px;padding:16px 18px;margin-bottom:12px;">']
            if it.get("video_id"):
                card.append(f'<a href="{esc(it["link"])}"><img src="https://img.youtube.com/vi/{esc(it["video_id"])}/hqdefault.jpg" '
                            f'alt="" width="100%" style="width:100%;border-radius:8px;margin-bottom:10px;display:block;"></a>')
            card.append(f'<div style="font-size:16px;font-weight:700;">{esc(it["title"])}</div>')
            card.append(f'<div style="margin:6px 0;"><span style="display:inline-block;background:{bg};color:{fg};font-size:12px;'
                        f'font-weight:600;padding:2px 9px;border-radius:999px;">{esc(label)}</span>'
                        f'<span style="font-size:12px;color:#6b7280;margin-left:8px;">{esc(it["pricing_note"])}</span></div>')
            card.append(f'<div style="margin-top:6px;">{esc(it["summary"])}</div>')
            if it.get("how_to_use"):
                card.append(f'<div style="margin-top:8px;background:#f9fafb;border-left:3px solid #6366f1;padding:8px 12px;font-size:14px;">'
                            f'<b>How you can use it:</b> {esc(it["how_to_use"])}</div>')
            card.append(f'<div style="margin-top:10px;font-size:13px;"><a href="{esc(it["link"])}" style="display:inline-block;background:#111827;'
                        f'color:#ffffff;text-decoration:none;padding:6px 12px;border-radius:8px;">{button}</a>'
                        f'<span style="color:#6b7280;margin-left:8px;">via {esc(it["source"])}</span></div></div>')
            out.append("".join(card))

    out.append('<div style="text-align:center;font-size:12px;color:#6b7280;margin:22px 0 8px;">'
               "Summaries are AI-generated from public feeds. Pricing labels can be out of date - "
               "always confirm on the tool's official page.</div></div></body></html>")
    return "".join(out)


def render_index(cfg, issue_files):
    items = "".join(
        f'<li style="margin:8px 0;"><a href="issues/{esc(f)}">{esc(Path(f).stem)}</a></li>' for f in issue_files
    ) or "<li>No issues yet.</li>"
    return f"""<!DOCTYPE html><html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1"><title>{esc(cfg['newsletter_name'])} - archive</title></head>
<body style="margin:0;background:#f3f4f6;font-family:-apple-system,Segoe UI,Roboto,Helvetica,Arial,sans-serif;">
<div style="max-width:640px;margin:0 auto;padding:24px 16px;">
<h1 style="font-size:24px;">{esc(cfg['newsletter_name'])}</h1><p style="color:#6b7280;">All past issues</p>
<ul style="background:#fff;border-radius:12px;padding:12px 28px;">{items}</ul></div></body></html>"""


def render_plain(cfg, issue):
    lines = [f"{cfg['newsletter_name']} - {issue['date_label']}", ""]
    if issue.get("tldr"):
        lines += ["TL;DR"] + [f"- {t}" for t in issue["tldr"]] + [""]
    if issue.get("pick"):
        p = issue["pick"]
        lines += [f"TRY THIS WEEK: {p['title']} - {p['reason']}", p["link"], ""]
    for sec in issue["sections"]:
        lines.append(sec["name"].upper())
        for it in sec["items"]:
            lines += [f"* {it['title']} [{it['pricing']}]", f"  {it['summary']}",
                      f"  Use: {it['how_to_use']}", f"  {it['link']}"]
        lines.append("")
    return "\n".join(lines)


# --------------------------------------------------------------------------
# 4. Deliver: email + archive
# --------------------------------------------------------------------------
def send_email(cfg, subject, html_body, plain_body):
    sender = os.environ.get("GMAIL_ADDRESS", "").strip()
    password = os.environ.get("GMAIL_APP_PASSWORD", "").replace(" ", "")
    if not sender or not password:
        log("Email skipped: GMAIL_ADDRESS / GMAIL_APP_PASSWORD not set.")
        return False
    recipients = [r.strip() for r in (os.environ.get("EMAIL_TO") or sender).split(",") if r.strip()]
    msg = MIMEMultipart("alternative")
    msg["Subject"] = Header(subject, "utf-8")
    msg["From"] = formataddr((cfg["newsletter_name"], sender))
    msg["To"] = ", ".join(recipients)
    msg.attach(MIMEText(plain_body, "plain", "utf-8"))
    msg.attach(MIMEText(html_body, "html", "utf-8"))
    with smtplib.SMTP_SSL("smtp.gmail.com", 465, context=ssl.create_default_context()) as server:
        server.login(sender, password)
        server.sendmail(sender, recipients, msg.as_string())
    log(f"Email sent to {', '.join(recipients)}")
    return True


def load_seen():
    try:
        return set(json.loads(SEEN_FILE.read_text()))
    except Exception:
        return set()


def save_seen(seen):
    SEEN_FILE.parent.mkdir(parents=True, exist_ok=True)
    SEEN_FILE.write_text(json.dumps(sorted(seen)[-1500:], indent=0))


def get_now(cfg):
    try:
        from zoneinfo import ZoneInfo
        return datetime.now(ZoneInfo(cfg.get("timezone", "UTC")))
    except Exception:
        return datetime.now(timezone.utc)


def build_issue(cfg, now):
    api_key = os.environ.get("GEMINI_API_KEY", "").strip()
    if not api_key:
        sys.exit("GEMINI_API_KEY is not set. Add it as an environment variable or GitHub secret.")
    seen = load_seen()
    now_utc = now.astimezone(timezone.utc)
    sections, new_links = [], set()
    for topic in cfg["topics"]:
        log(f"Topic: {topic['name']}")
        candidates = collect_candidates(cfg, topic, seen, now_utc)
        items, note = [], ""
        if candidates:
            try:
                items = pick_items(cfg, topic, candidates, api_key)
            except RuntimeError as exc:
                log(f"  ! could not summarize this topic: {exc}")
                note = "This section could not be generated this week (the AI service was busy)."
            time.sleep(cfg.get("pause_seconds", 6))  # stay under free-tier rate limits
        else:
            log("  (no candidates)")
        new_links.update(i["link"] for i in items)
        sections.append({"name": topic["name"], "emoji": topic.get("emoji", ""), "items": items, "note": note})
    if not any(s["items"] for s in sections):
        if any(s.get("note") for s in sections):
            sys.exit("The AI service was unavailable for every topic, so nothing was sent. Run the workflow again later.")
        sys.exit("No items found for any topic - check your feeds and internet access. Nothing was sent.")
    try:
        tldr, pick = build_overview(cfg, sections, api_key)
    except RuntimeError as exc:
        log(f"  ! skipping TL;DR and pick: {exc}")
        tldr, pick = [], None
    save_seen(seen | new_links)
    return {"sections": sections, "tldr": tldr, "pick": pick}


def demo_issue():
    def item(title, pricing, note, video=""):
        return {"title": title, "summary": "Sample summary text showing how a short two-line description will look in your newsletter.",
                "pricing": pricing, "pricing_note": note,
                "how_to_use": "Sample suggestion for how you could apply this in your own work this week.",
                "link": "https://example.com", "source": "Example Source", "video_id": video}
    return {
        "tldr": ["Sample takeaway one about a new testing tool.", "Sample takeaway two about an agent framework.",
                 "Sample takeaway three about a content workflow."],
        "pick": {"title": "Sample Tool", "topic": "QA & Testing", "link": "https://example.com",
                 "reason": "Sample reason. First step: sign up for the free tier and run one test."},
        "sections": [
            {"name": "QA & Testing", "emoji": "\U0001F9EA", "items": [item("Sample Test Tool", "Freemium", "free tier, paid from $20/mo"),
                                                                          item("Sample Open-Source Runner", "Open source", "MIT licence")]},
            {"name": "Content Creation", "emoji": "\U0001F3AC", "items": [item("Sample Video Editor (video)", "Paid", "from $15/mo", "aqz-KE-bpKQ")]},
            {"name": "AI Automation", "emoji": "\u2699\ufe0f", "items": [item("Sample Workflow Builder", "Free", "free to use"),
                                                                          item("Sample Mystery Tool", "Unknown", "Check the official site")]},
        ],
    }


def main():
    parser = argparse.ArgumentParser(description="Generate and send the weekly digest newsletter.")
    parser.add_argument("--config", default="config.yaml")
    parser.add_argument("--demo", action="store_true", help="render sample data to preview.html (no API, no email)")
    parser.add_argument("--no-email", action="store_true", help="build and archive but do not send email")
    parser.add_argument("--out-dir", default="docs")
    args = parser.parse_args()

    cfg = yaml.safe_load(Path(args.config).read_text(encoding="utf-8"))
    now = get_now(cfg)
    date_label = now.strftime("%d %B %Y").lstrip("0")

    if args.demo:
        issue = demo_issue()
        issue["date_label"] = date_label
        Path("preview.html").write_text(render_html(cfg, issue), encoding="utf-8")
        log("Demo written to preview.html - open it in your browser.")
        return

    issue = build_issue(cfg, now)
    issue["date_label"] = date_label

    out_dir = Path(args.out_dir)
    (out_dir / "issues").mkdir(parents=True, exist_ok=True)
    fname = now.strftime("%Y-%m-%d") + ".html"
    if cfg.get("pages_url"):
        issue["view_url"] = cfg["pages_url"].rstrip("/") + "/issues/" + fname
    html_body = render_html(cfg, issue)
    (out_dir / "issues" / fname).write_text(html_body, encoding="utf-8")
    files = sorted((p.name for p in (out_dir / "issues").glob("*.html")), reverse=True)
    (out_dir / "index.html").write_text(render_index(cfg, files), encoding="utf-8")
    log(f"Saved {out_dir / 'issues' / fname}")

    if not args.no_email:
        send_email(cfg, f"{cfg['newsletter_name']} - {date_label}", html_body, render_plain(cfg, issue))


if __name__ == "__main__":
    main()
