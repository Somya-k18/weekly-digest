# Project log: how the Weekly Digest was built

A chronological record of what was decided, what was done, what went wrong and what changed. The README explains **how to build it**. This file explains **how it actually happened**.

> Built with AI assistance (Claude). Requirements, setup on Windows, running, testing and bug-finding were done by the project owner; the code was written with the assistant. Check the details below against your own memory and edit anything that differs.

## 1. Goal and requirements (2 December 2026)
**Goal:** stay aware of new and trending tools in QA/testing, content creation, AI automation, agentic AI and coding, without writing a prompt every time.

**Requirements:**
- A researched weekly newsletter with a short summary.
- Source links (articles and videos).
- Whether each tool is free, freemium or paid.
- How the tool can be used in the five areas above.
- Fully automatic, and free to run.

## 2. Options considered and the decision
| Option | Idea | Why it was or wasn't chosen |
|---|---|---|
| 1. Scheduled task inside an AI app | Easiest, ten minutes | Often needs a paid plan; limits vary |
| 2. No-code automation (n8n, Make, Zapier) | Visual workflow | Free tiers are tight and still need an API key |
| 3. **GitHub Actions + script** | Own script on a free schedule | **Chosen:** free for as long as wanted, one-time setup, reusable, and doubles as a portfolio project |

**Design decisions made at this point**
- Output as a styled HTML email plus a web archive (GitHub Pages).
- Gemini free tier for the summaries.
- Only items found in RSS feeds can appear, and every link is copied from the feed by the script, never written by the AI. This prevents invented links.
- All topic-specific settings live in `config.yaml` so the project can be reused for other topics.

## 3. Build (2 December)
- Wrote `digest.py` (collect, summarize, render, email, archive), `config.yaml`, the workflow file and the README.
- Tested the logic with fake feeds and a fake Gemini before anything ran on GitHub.

## 4. Setup on Windows (2-3 December)
1. Created the GitHub repository (public, so Pages is free).
2. **Problem:** uploading the files through the browser stalled on "Processing your files". **Change:** switched to GitHub Desktop (clone, copy files, commit, push).
3. GitHub Desktop showed an LF/CRLF warning. **Finding:** harmless; Python and YAML accept both line endings.
4. Created the Gemini API key and a Gmail app password and stored them as GitHub Secrets.
5. Enabled "Read and write" workflow permissions and turned on GitHub Pages from the `/docs` folder.
6. The `pages build and deployment` run failed once before the first newsletter existed. **Finding:** expected, because the archive page is created by the first run.

## 5. First runs (2-3 December)
| Run | Result | What was found | Outcome |
|---|---|---|---|
| 1 | Failed | Gemini replied "503 high demand"; the script gave up after three retries | **BUG-001**: more retries, optional backup models, one failed topic no longer stops the rest |
| 2 | Failed | A request hung and raised `TimeoutError`, which the retry logic did not handle | **BUG-002**: timeouts and network errors are now retried; added a run-time limit |
| 3 | **Passed** | Newsletter email received; a sample of links checked and opened | Core flow working |

A third, smaller defect (**BUG-003**, a misleading error message) was found by code review while fixing BUG-002.

## 6. Quality documentation (3-4 December)
- Wrote a test plan and report (`TESTING.md`) with test cases, results, a defect log and a "Run by" column showing who executed each test.
- Turned the simulated tests into an automated suite (`tests/test_digest.py`), and checked the tests catch real bugs by breaking the code on purpose.
- Wrote a full bug report for each defect in the same format as the SauceDemo project (`qa/Bug-Reports/`).
- **Honesty decision:** the 24 simulated tests were first run by the assistant in a sandbox, so the report says so and asks the owner to re-run them and log the result.

## 7. Missed scheduled run and timing experiment (7 December)
- The first scheduled run (Monday 7 December, planned 09:00 IST) had not started by 13:00 IST. A manual run was needed.
- The scheduled run did eventually start: GitHub began it at 19:31 IST, **10 h 32 min late**. It took about 22 minutes, and the email arrived at 19:53 IST. The runner was ready within 1 second, so the delay was before the job started. The manual run took 25 min 33 s, so both runs were slow (see OBS-06).
- Recorded it as **RW-07 / OBS-05**. GitHub does not guarantee start times for scheduled workflows.
- Moved the weekly newsletter to early morning (Monday 06:17 IST) and avoided the busy minute `:00`.
- Designed a **timing experiment**: a separate workflow runs six times a day, measures how late GitHub starts the job, sends one small request to Gemini, and logs the result. It uses very little quota and does not touch the newsletter.
- Added nine automated tests for the experiment tools (33 in total).

## 8. Current status
| Item | Status |
|---|---|
| Newsletter workflow | Working (manual runs) |
| Scheduled run | Works but started 10 h 32 min late on 7 Dec; timing experiment running |
| Automated tests | 33 written; owner re-run to be logged in `TESTING.md` |
| Web archive (GitHub Pages) | To be verified (RW-06) |
| Pricing accuracy, email on phone | Not yet checked (RW-08, RW-09) |

**Next:** after 1-2 weeks, read the experiment results, choose the best time slot, update the schedule, disable the probe workflow, and fill in the results in `qa/Experiments/Schedule-Timing-Experiment.md`.

## 9. What was learned
- Retry logic has to cover every failure type, not only the documented ones. BUG-002 appeared only in a real run.
- One failing step should not stop the whole job.
- Simulate failures on purpose before relying on a scheduled job.
- Scheduled jobs on GitHub are not exact; measure before choosing a time.
- Write down who ran which test. It keeps a test report honest.
