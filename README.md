# Weekly Digest: an automated newsletter in your inbox

Every week this project reads RSS feeds, asks a free Gemini model to pick and summarize the best items, builds a styled HTML newsletter, emails it, and saves it to an online archive. It runs on GitHub's servers, so no computer needs to be on.

**Cost: free.** It uses GitHub Actions, GitHub Pages, Gmail and Gemini's free API tier.

> **About this project:** built with AI assistance (Claude) as a hands-on exercise in automation, API integration and QA. The setup, debugging and testing are documented here. See [TESTING.md](TESTING.md) for the test plan, results and defect log. See [PROJECT-LOG.md](PROJECT-LOG.md) for the story of how it was built, step by step.

```
 GitHub Actions (every Monday)
        │
        ▼
 RSS feeds ──► digest.py ──► Gemini (pick + summarize) ──► HTML newsletter
 (config.yaml)                                               │        │
                                                             ▼        ▼
                                                       your email   docs/ archive
                                                                    (GitHub Pages)
```

**Why the links are trustworthy:** the AI only chooses from items that really came out of the feeds. Every link in the newsletter is copied from the feed by the script, never written by the AI.

**Built to survive a busy AI service:** long retries, optional backup models, and if one topic fails the rest of the newsletter is still sent.

## Testing at a glance
<!-- Keep these numbers in sync with TESTING.md whenever you add tests, log a bug, or finish a real-world test. -->

| | |
|---|---|
| **Test cases** | 42 in total: 33 automated, 9 real-world (run on GitHub Actions) |
| **Automated tests** | `py -m unittest -v` → `Ran 33 tests ... OK` |
| **Defects found and fixed** | 3 (2 high, 1 low). Full reports in [`qa/Bug-Reports/`](qa/Bug-Reports/) |
| **Still open** | The first scheduled run did not start (RW-07), so a [timing experiment](qa/Experiments/Schedule-Timing-Experiment.md) is running. The archive page, pricing accuracy and mobile layout are not yet verified (RW-06, RW-08, RW-09) |
| **Full report** | [TESTING.md](TESTING.md): test plan, every test case with who ran it, defect log, lessons learned |

## Files

| File | What it does |
|---|---|
| `config.yaml` | **The only file you edit for a new topic:** name, topics, feeds, keywords, reader profile, backup models |
| `digest.py` | Collect → summarize → render → email → archive |
| `.github/workflows/weekly-digest.yml` | The schedule and the "Run workflow" button |
| `requirements.txt` | One dependency (PyYAML) |
| `PROJECT-LOG.md` | How the project was actually built: decisions, problems and fixes in order |
| `TESTING.md` | Test plan, test cases, results and defect log |
| `tests/test_digest.py`, `tests/test_probe.py` | 33 automated tests (run with `py -m unittest -v`) |
| `qa/Bug-Reports/` | Full reports for the 3 defects found and fixed during setup |
| `qa/Evidence/` | Screenshots and logs backing the bug reports |
| `probe.py`, `probe_report.py`, `.github/workflows/probe.yml` | Optional timing experiment: every 4 hours it measures how late GitHub starts the job and whether Gemini answers (see `qa/Experiments/`). Results go to `data/probe-log.csv` |
| `docs/` | Archive pages (created automatically, served by GitHub Pages) |
| `data/seen.json` | Remembers featured links so they don't repeat (created automatically) |

Folder layout:
```
weekly-digest/
├── .github/workflows/
│   ├── weekly-digest.yml
│   └── probe.yml          (optional timing experiment)
├── data/.gitkeep
├── docs/issues/.gitkeep
├── .gitignore
├── README.md
├── PROJECT-LOG.md
├── TESTING.md
├── tests/
│   ├── __init__.py
│   ├── test_digest.py
│   └── test_probe.py
├── qa/
│   ├── Bug-Reports/   (BUG-001 to BUG-003)
│   ├── Evidence/      (BUG-001/, BUG-002/ screenshots)
│   └── Experiments/   (schedule timing experiment)
├── config.yaml
├── digest.py
├── probe.py            (timing experiment)
├── probe_report.py    (reads the experiment results)
└── requirements.txt
```

---

## Part 1: One-time setup (Windows, about 40 minutes)

### Before you start
You need:
- A **GitHub account** (free) and **GitHub Desktop** (signed in).
- **VS Code** to view and edit files.
- A **Google account** with 2-Step Verification (for the Gemini key and the Gmail app password).
- The project files: **use the latest `weekly-digest-complete.zip`, or your own finished repo as a template (Part 3)**. Do not use an older copy of the project. Early versions of `digest.py` crash when Gemini is busy (see BUG-001 and BUG-002 in `qa/Bug-Reports/`).
- Python is optional. You only need it to preview the design or run the tests on your PC.


### Step 1: Get a Gemini API key (free)
1. Go to **https://aistudio.google.com** and sign in with a Google account.
2. Click **Get API key → Create API key**, and copy it. Keep it private.

### Step 2: Create a Gmail App Password
1. Google Account → **Security** → turn on **2-Step Verification**.
2. Search for **App passwords**, create one named `weekly-digest`, and copy the 16 characters (spaces don't matter).

If App passwords aren't available (some work accounts), use another Gmail address. Email is optional, since the web archive works without it.

### Step 3: Create the repo and put the project in it

**3a. Create the repository**
1. On github.com click **+ → New repository**, name it `weekly-digest`.
2. Choose **Public** (GitHub Pages is free only for public repos; no secrets are stored in the repo).
3. Leave "Add a README", ".gitignore" and "license" **unticked**. Click **Create repository**.

**3b. Upload with GitHub Desktop (recommended)**
Uploading through the browser can stall on "Processing your files…". GitHub Desktop is faster and more reliable.
1. In **GitHub Desktop**: **File → Clone repository → GitHub.com tab → `weekly-digest` → Clone**. Note the local path (usually `C:\Users\YOURNAME\Documents\GitHub\weekly-digest`).
2. Extract the latest project zip (right-click → **Extract All**). If you are rebuilding from your own finished repo, use **Use this template** (Part 3) instead and skip to Step 4.
3. Open the extracted folder, press **Ctrl + A**, **Ctrl + C**, then paste into the cloned folder. The files must sit **directly inside** the cloned `weekly-digest` folder, not in a second folder inside it.
4. Open the folder in **VS Code** (**File → Open Folder**) and check the layout matches the tree above, including `.github/workflows/weekly-digest.yml`.
5. In GitHub Desktop: Summary `Add weekly digest project` → **Commit to main** → **Push origin**.
6. Refresh the repo on github.com and confirm all files appear, including `.github`.

If GitHub Desktop shows "LF will be replaced by CRLF" warnings, ignore them. They're harmless: Python and YAML accept both line endings.

### Step 4: Add the secrets
Repo → **Settings → Secrets and variables → Actions → New repository secret**. Names must match exactly (no quotes, no extra spaces):

| Name | Value |
|---|---|
| `GEMINI_API_KEY` | the key from Step 1 |
| `GMAIL_ADDRESS` | the Gmail address that sends the newsletter |
| `GMAIL_APP_PASSWORD` | the app password from Step 2 (not your normal password) |
| `EMAIL_TO` | *(optional)* recipient(s), comma-separated. Defaults to `GMAIL_ADDRESS` |

### Step 5: Allow the job to save each issue
Repo → **Settings → Actions → General → Workflow permissions → Read and write permissions → Save**.

### Step 6: Turn on the web archive
Repo → **Settings → Pages** → Source **Deploy from a branch** → Branch `main`, folder **/docs** → Save.
Your address will be `https://YOUR-USERNAME.github.io/weekly-digest`. It shows a 404 until the first issue is created, and an early "pages build and deployment" run may show a red cross before that. Both are expected.

Optional: set `pages_url` in `config.yaml` to that address to get a "View online" link in the email.

### Step 7: Run it
1. **Actions** tab → (click **I understand my workflows, go ahead and enable them** if asked) → **Weekly Digest** → **Run workflow → Run workflow**.
2. A yellow dot means running (2-5 minutes). A green tick means success: check your inbox (and Spam).
3. If it fails, open the run → **build-and-send** → the red step, and match the last lines to the table in Part 4.

After this it runs by itself every Monday at about 06:17 IST (00:47 UTC). You never need to run it manually (the button is only for testing or retrying).

### Step 8: Check that it really worked
1. The newsletter email arrived (look in Spam too) and **a few links open** the right pages.
2. **Actions** shows a green tick on **Weekly Digest**. The early `pages build and deployment` run may be red or queued at first. It should turn green after the first issue is saved.
3. Your archive address opens and lists the issue (it can take a few minutes).
4. `docs/issues/` in the repo now contains a file named with today's date.

Expect problems on the first runs. In the original build the first two runs failed because Gemini was busy (a 503 reply, then a timeout), which is why the current `digest.py` retries, uses backup models and skips only the failed topic. If a run fails, use Part 4, then re-run later.

### Optional: preview the design on your PC
```
py -m pip install pyyaml
py digest.py --demo
```
Open the generated `preview.html` in a browser. No API key or internet needed.

---

## Part 2: Customize

All in `config.yaml`:
- **Feeds:** edit a topic's `feeds:` list. Use `filter: true` for broad feeds (Hacker News, Product Hunt) so only keyword matches get through.
- **Topics:** copy a topic block and change its name, emoji, description, keywords and feeds.
- **Length:** `items_per_topic` (default 4), `days_back` (default 8).
- **Backup models:** `fallback_models: ["gemini-3.6-flash", "gemini-3.5-flash-lite"]` are tried only if the main model stays unavailable. Check https://ai.google.dev/gemini-api/docs/pricing for current free-tier models.
- **Schedule:** the `cron:` line in `.github/workflows/weekly-digest.yml` uses UTC (India time is UTC + 5:30). `"47 0 * * 1"` = Monday 06:17 IST; `"47 21 * * 0"` = Monday 03:17 IST. Avoid minute `:00`, because GitHub is busiest at the start of each hour.
- **YouTube channel:** feed URL is `https://www.youtube.com/feeds/videos.xml?channel_id=CHANNEL_ID`.

After any edit in VS Code: save, then in GitHub Desktop write a summary, **Commit to main**, **Push origin**.

---

## Part 3: Reuse for another topic

**Option A: separate repo (cleanest)**
1. In this repo: **Settings → tick "Template repository"**.
2. For a new topic: **Use this template → Create a new repository**.
3. Edit `config.yaml`: `newsletter_name`, `reader_profile`, `topics` (with feeds and keywords), `pages_url`.
4. Repeat Steps 4-7. The same Gemini key and Gmail app password can be reused.
5. Pick a different cron time so two newsletters don't run at the same minute.
6. Clear the records that belong to the old project: delete the files in `qa/Bug-Reports/` and `qa/Experiments/`, and reset the results and defect log in `TESTING.md`. Keep `tests/` and use the old reports as templates.

**Option B: several newsletters in one repo**
1. Copy `config.yaml` to `config-other.yaml` and edit it.
2. Copy the workflow file, change its `name:` and cron time, and use `python digest.py --config config-other.yaml --out-dir docs-other`.
3. Change `git add docs data` to `git add docs-other data` in the new workflow.

**Choosing feeds for a new topic**
1. Find 4-8 sources: official blogs, release pages, newsletters, YouTube channels.
2. Find the RSS URL: try `/feed`, `/rss` or `/feed.xml` after the blog address. GitHub releases use `https://github.com/OWNER/REPO/releases.atom`.
3. Paste the URL in a browser. If you see XML, it works.
4. Give broad sources `filter: true` with fitting keywords.
5. Run `--demo`, then the workflow once, and check the log for `skipped feed`.

---

## Part 4: Troubleshooting

How to read a failure: **Actions → the red run → build-and-send → the step with a red cross**, then read the last lines.

| Message or symptom | Cause and fix |
|---|---|
| `GEMINI_API_KEY is not set` | Secret name misspelled or missing (Step 4) |
| `Gemini request failed: HTTP 404` | Model name outdated. Update `model:` in `config.yaml` |
| `HTTP 503 ... high demand` | Google's service is overloaded. The script retries and tries backup models. If a whole run fails, click **Run workflow** again later |
| `network error ... timed out` | A request hung. It is retried automatically. Run again later if the whole run fails |
| `The AI service was unavailable for every topic` | Gemini was down for the whole run. Nothing is sent. Run again later, or move the cron time |
| `HTTP 429` | Free-tier rate limit. Raise `pause_seconds` or lower `items_per_topic` |
| `No items found for any topic` | All feeds failed or are older than `days_back`. Check lines starting `! skipped feed` |
| A section says "could not be generated this week" | The AI was busy for that topic only. The rest is fine |
| Email not received | Check Spam, the app password, and look for `Email skipped` in the log |
| `Permission denied` on the save step | Step 5 not saved (Read and write permissions) |
| Archive shows 404 | Step 6, or wait a few minutes after the first successful run |
| One feed always skipped | Some sites (Reddit especially) block cloud servers. Remove it or find another |
| Browser upload stuck on "Processing your files" | Use GitHub Desktop (Step 3b) |
| "LF will be replaced by CRLF" in GitHub Desktop | Harmless, ignore |
| Emails stop after a long time | GitHub can pause scheduled workflows in inactive repos. Open Actions and re-enable. Weekly archive commits normally count as activity |
| The scheduled run did not start, or started hours late | GitHub does not guarantee start times for scheduled workflows. Click **Run workflow** to get the issue now, avoid minute `:00` in the cron line, and see the timing experiment below |
| GitHub Desktop says the push was rejected, or asks you to fetch | The probe or the newsletter saved new files to the repo. Click **Fetch origin**, then **Pull origin**, then push again |

## Part 5: Document your testing (QA steps)
This is the process used to document the original build. Repeat it for any new newsletter.

1. **Run the automated tests** (`py -m unittest -v`). Add a row to the execution log in `TESTING.md` (date, who ran them, result).
2. **Log every real run** in the real-world table of `TESTING.md` (RW-xx): what you did, what you expected, what happened.
3. **When a run fails, capture evidence immediately**, because GitHub deletes old logs:
   - Open the run → **build-and-send** → the gear icon → **View raw logs**, copy the text into `qa/Evidence/BUG-00x/BUG-00x-01-Run-Log-<short-name>.txt`.
   - Take one or two cropped screenshots of the key error lines (browser zoom 125-150%, **Win + Shift + S**) and save them in the same folder, for example `BUG-00x-02-<short-name>.png`.
4. **Write the bug report** by copying an existing file in `qa/Bug-Reports/` and renaming it `BUG-00x-<short-title>.md`. Fill in steps, expected and actual result, impact, reproducibility, evidence, and (once fixed) root cause, fix and verification.
5. **Add the bug to the defect log** in `TESTING.md` with a link to its report, and write down anything odd that is not a bug as an observation (OBS-xx).
6. **After a fix:** re-run the workflow and record the result. Add or extend an automated test so the bug cannot come back silently. Check that the test fails when the fix is removed.
7. **Update the status** of the bug, and the "not yet tested" list, whenever something changes. Be honest about what was tested by you and what was not.

## Good to know
- **Pricing labels are best-effort.** The AI sees only short feed snippets, so "Free/Freemium/Paid" can be wrong or "Unknown". Confirm on the tool's pricing page.
- **Free Gemini tier:** Google's pricing page says free-tier content may be used to improve its products. Don't put private information in the config.
- **Public repo:** the config and archive are visible to anyone, so keep `reader_profile` general.
- **Limits change:** free tiers, model names and quotas change over time. Recheck them if something that worked starts failing.

## Timing experiment (optional)
GitHub does not guarantee when a scheduled job starts, and Gemini is sometimes overloaded. `probe.py` measures both so the newsletter time can be chosen from data. It runs six times a day (05:47, 09:47, 13:47, 17:47, 21:47 and 01:47 IST), sends one small request to the main model (about 1,300 tokens, no retries), records how late GitHub started the job, and appends the result to `data/probe-log.csv`. It sends no email and does not touch the newsletter.

### Start it (Windows)
1. Make sure these are in your cloned folder: `probe.py`, `probe_report.py`, `.github/workflows/probe.yml`, `.github/workflows/weekly-digest.yml`, `tests/test_probe.py` and `qa/Experiments/Schedule-Timing-Experiment.md`.
2. In GitHub Desktop click **Fetch origin**, write a Summary such as `Add timing experiment`, click **Commit to main**, then **Push origin**.
3. Open **Actions → Timing Probe → Run workflow** once to test it. A green tick means it works.
4. In `qa/Experiments/Schedule-Timing-Experiment.md` change the status line to `Running` and add your start and planned end dates.
5. Leave it for 1-2 weeks. After each push of your own, **Fetch origin** and **Pull origin** first, because probe results are saved to the repo several times a day.

### Check the results
- **No install needed:** Actions → Timing Probe → the latest run → **Summary**.
- **Raw data:** open `data/probe-log.csv` on GitHub, which shows as a table.
- **On your PC:** **Fetch origin** and **Pull origin** in GitHub Desktop, then run `py probe_report.py`.

### Finish it
1. Pick the time slot with the best Gemini success rate, and if slots tie, the lowest GitHub delay.
2. In `.github/workflows/weekly-digest.yml` change the `cron:` line to that slot (UTC = IST minus 5:30).
3. Actions → Timing Probe → the **...** menu → **Disable workflow**. Keep the files and `data/probe-log.csv` as your evidence.
4. Fill in the Results table, the Decision and the New schedule lines in the experiment document, change its status to `Completed`, and save a screenshot of the Summary in `qa/Evidence/Experiment/`.
5. Commit and push. After a few Mondays, record the outcome of the scheduled runs in `TESTING.md` (RW-07).

Method, limits and the results table: [`qa/Experiments/Schedule-Timing-Experiment.md`](qa/Experiments/Schedule-Timing-Experiment.md).

## Quality and testing
See [TESTING.md](TESTING.md) for the test plan, 42 test cases, real-run results and the defect log, including two real failures found and fixed during setup. Full bug reports are in [`qa/Bug-Reports/`](qa/Bug-Reports/).

### Run the automated tests (Windows)
The 33 automated tests use fake feeds and a fake Gemini, so they need no internet, API key or email account.

1. Open the project folder in File Explorer, click the address bar, type `cmd`, press **Enter**.
2. Run:
```
py -m unittest -v
```
3. Expected result: `Ran 33 tests ... OK`.

Optional, with pytest: `py -m pip install pytest`, then `py -m pytest -v`.

Add a row to the execution log in TESTING.md each time you run them.
