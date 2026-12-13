# Test Plan & Report: Weekly Digest

**Project:** Weekly Digest, an automated newsletter (RSS feeds → Gemini → HTML email + web archive)
**Test period:** December 2026
**Status:** Core flow passing in real runs. The first scheduled run started about 10.5 hours late (RW-07, OBS-05), so a timing experiment is under way. Other items still to verify are listed in section 6.

## 1. Scope and approach

**In scope:** feed collection, AI selection and summarizing, newsletter rendering, error handling and retries, email delivery, scheduled and manual runs on GitHub Actions.

**Out of scope:** the quality of the AI's editorial choices, the accuracy of pricing labels (see risks), and performance testing.

Testing was done in two layers:

| Layer | How | Test IDs |
|---|---|---|
| **Simulated tests** | Run in a development sandbox with fake (mocked) feeds and a fake Gemini API, so failures such as 503s, timeouts and malformed feeds could be triggered on demand | FC, AI, RN, RS, DL |
| **Real-world tests** | Run by the project owner on GitHub Actions with real feeds, the real Gemini API and real email | RW |

The 33 automated tests (24 for the newsletter in `tests/test_digest.py` and 9 for the timing-experiment tools in `tests/test_probe.py`) are saved as an automated suite, so anyone can re-run them (see section 2a). The "Run by" column in section 3 shows who executed each case.

**Important:** the simulated tests were first run by Claude (the AI assistant used to build this project) in a sandbox. They have not yet been run by the project owner. Once the owner runs them and records the result in section 2a, update the "Run by" column.

## 2. Test environment

| Item | Value |
|---|---|
| Runtime (real runs) | GitHub Actions `ubuntu-latest`, Python 3.12 |
| Runtime (simulated) | Python 3.12 in a sandbox, network disabled |
| Owner's machine | Windows, GitHub Desktop, VS Code |
| AI | Gemini API, free tier (`gemini-3.8-flash`) |
| Email | Gmail SMTP with an app password |
| Config under test | 5 topics, 21 feeds |

## 2a. Re-running the automated tests

From the project folder on Windows:

```
py -m unittest -v
```

Optional, with pytest (same tests, different output): `py -m pip install pytest`, then `py -m pytest -v`.

Expected result: `Ran 33 tests ... OK`.

**Do the tests catch real bugs?** Three deliberate breakages were tried to check:

| Deliberate breakage | Tests that failed |
|---|---|
| HTML escaping switched off | RN-02 |
| Network-error retry removed (this re-creates BUG-002) | RS-01, RS-02, RS-03 |
| AI-supplied links trusted instead of feed links | AI-03, AI-04 |

**Execution log** (add a row each time the suite is run):

| Date | Run by | Environment | Result |
|---|---|---|---|
| 4 Dec 2026 | Claude (sandbox) | Python 3.12, `unittest` | 24 passed |
| 7 Dec 2026 | Claude (sandbox) | Python 3.12, `unittest` | 33 passed (24 newsletter + 9 timing probe) |
| *(owner: add your first run here)* | | | |

## 3. Test cases and results

### Feed collection
| ID | Scenario | Expected result | Result | Run by |
|---|---|---|---|---|
| FC-01 | RSS 2.0 feed with HTML in the description | Title, link and date parsed; HTML tags removed from the summary | Pass | Claude (sandbox); owner re-run pending |
| FC-02 | Atom feed with a YouTube-style entry | Link taken from `rel=alternate`; description read from `media:group` | Pass | Claude (sandbox); owner re-run pending |
| FC-03 | Entry older than `days_back` | Entry excluded | Pass | Claude (sandbox); owner re-run pending |
| FC-04 | Broad feed with `filter: true` | Only entries matching the topic keywords kept | Pass | Claude (sandbox); owner re-run pending |
| FC-05 | A feed URL that fails to load | Feed skipped with a log line; run continues | Pass | Claude (sandbox); owner re-run pending |
| FC-06 | A "feed" that returns invalid XML | Feed skipped; run continues | Pass | Claude (sandbox); owner re-run pending |
| FC-07 | Entry with no date; entry with no link | No-date entry kept; no-link entry dropped | Pass | Claude (sandbox); owner re-run pending |
| FC-08 | Load the real `config.yaml` | Required settings present; every topic has a name and feeds with a name and URL | Pass | Claude (sandbox); owner re-run pending |

### AI selection
| ID | Scenario | Expected result | Result | Run by |
|---|---|---|---|---|
| AI-01 | AI returns an item id that doesn't exist | That item ignored; valid items kept | Pass | Claude (sandbox); owner re-run pending |
| AI-02 | AI returns an unknown pricing label | Label replaced with "Unknown" | Pass | Claude (sandbox); owner re-run pending |
| AI-03 | Check every link in the generated issue | All links come from the feed, none from AI text | Pass | Claude (sandbox); owner re-run pending |
| AI-04 | Two consecutive runs on the same feed | An item featured in run 1 is not repeated in run 2 | Pass | Claude (sandbox); owner re-run pending |

### Rendering
| ID | Scenario | Expected result | Result | Run by |
|---|---|---|---|---|
| RN-01 | `--demo` with sample data | `preview.html` generated without errors | Pass (generated; owner's visual review pending) | Claude (sandbox); owner re-run pending |
| RN-02 | Feed text containing `<script>` and `<img onerror=...>` | Characters escaped; no raw tags in the output | Pass | Claude (sandbox); owner re-run pending |
| RN-03 | Archive index with several issues and with none | Newest first; "No issues yet" when empty | Pass | Claude (sandbox); owner re-run pending |
| RN-04 | Plain-text version of the email | Generated with TL;DR, items and links | Pass | Claude (sandbox); owner re-run pending |

### Resilience (error handling)
| ID | Scenario | Expected result | Result | Run by |
|---|---|---|---|---|
| RS-01 | Request times out, then the connection resets, then succeeds | Retried automatically; request succeeds | Pass | Claude (sandbox); owner re-run pending |
| RS-02 | DNS error, then HTTP 503, then success | Retried automatically; request succeeds | Pass | Claude (sandbox); owner re-run pending |
| RS-03 | Main model times out on every attempt; one fallback model configured | Fallback model tried; clean error if it also fails (no raw traceback) | Pass | Claude (sandbox); owner re-run pending |
| RS-04 | One topic fails on all models | Other topics still delivered; failed section shows a notice | Pass | Claude (sandbox); owner re-run pending |
| RS-05 | TL;DR / "Try this week" step fails | Newsletter still produced without those parts | Pass | Claude (sandbox); owner re-run pending |
| RS-06 | AI fails for every topic | Clean exit with an explanatory message; no email sent | Pass | Claude (sandbox); owner re-run pending |
| RS-07 | Run time budget (22 min) exceeded | Further AI calls skipped immediately | Pass | Claude (sandbox); owner re-run pending |

### Delivery
| ID | Scenario | Expected result | Result | Run by |
|---|---|---|---|---|
| DL-01 | Email credentials not set | Email skipped with a warning; no crash | Pass | Claude (sandbox); owner re-run pending |

### Timing experiment tools (PB)
| ID | Scenario | Expected result | Result | Run by |
|---|---|---|---|---|
| PB-01 | Job starts 5 minutes after its scheduled time | Delay 5.0 minutes; slot shown in IST | Pass | Claude (sandbox); owner re-run pending |
| PB-02 | Job starts after midnight UTC, and one starts before its slot | Late start measured correctly across midnight; early start shown as a negative number | Pass | Claude (sandbox); owner re-run pending |
| PB-03 | Manual run (no cron line) | Labelled "manual", no delay value | Pass | Claude (sandbox); owner re-run pending |
| PB-04 | Error messages (503, 429, 500, timeout, network, 404, other) | Each becomes the right short code | Pass | Claude (sandbox); owner re-run pending |
| PB-05 | Gemini answers, answers empty, returns 503, times out | Recorded as ok, bad_response, 503, timeout; no crash | Pass | Claude (sandbox); owner re-run pending |
| PB-06 | Results appended twice | CSV header written once; every row kept | Pass | Claude (sandbox); owner re-run pending |
| PB-07 | Probe with backup models configured | Only the main model is called, once, with no retries, unless `probe_all_models: true` | Pass | Claude (sandbox); owner re-run pending |
| PB-08 | Probe started without an API key | Stops with a message naming `GEMINI_API_KEY` | Pass | Claude (sandbox); owner re-run pending |
| PB-09 | Report on a log with scheduled and manual runs | Manual runs ignored; delay, success rate, failure counts and weekday table correct | Pass | Claude (sandbox); owner re-run pending |

### Real-world tests (GitHub Actions)
| ID | Scenario | Expected result | Result | Run by |
|---|---|---|---|---|
| RW-01 | Manual run, first attempt | Newsletter built and sent | **Fail** → BUG-001 | Owner (GitHub Actions) |
| RW-02 | Manual run after the first fix | Newsletter built and sent | **Fail** → BUG-002 | Owner (GitHub Actions) |
| RW-03 | Manual run after the second fix | Newsletter built and sent | Pass | Owner (GitHub Actions) |
| RW-04 | Newsletter email arrives | Email received | Pass | Owner (GitHub Actions) |
| RW-05 | Click links in the email | Links open the correct pages | Pass (a sample of links, not all) | Owner (GitHub Actions) |
| RW-06 | Web archive (GitHub Pages) shows the issue | Issue page loads at the Pages address | Not yet verified | n/a (not run yet) |
| RW-07 | First scheduled (Monday) run | Runs on its own, email arrives | **Pass with issue:** it ran on its own and the email arrived, but GitHub started it 10 h 32 min late (planned 03:30 UTC / 09:00 IST, started 14:01:51 UTC / 19:31 IST on 7 December 2026). See OBS-05 | Owner (GitHub Actions) |
| RW-08 | Pricing labels vs. official pricing pages | Labels match | Not done | n/a (not run yet) |
| RW-09 | Email layout on phone and other email apps | Readable single-column layout | Not done | n/a (not run yet) |

## 4. Defect log

Each defect has a full report (steps, expected and actual result, root cause, fix, verification) in [`qa/Bug-Reports/`](qa/Bug-Reports/). Evidence such as screenshots and log excerpts is kept in `qa/Evidence/`.

| ID | Severity | Found in | Summary | Root cause | Fix | Status |
|---|---|---|---|---|---|---|
| [BUG-001](qa/Bug-Reports/BUG-001-Gemini-503-crashes-whole-run.md) | High | RW-01 | The AI service answered "503: high demand". After 3 retries the script gave up and the whole run failed, so no newsletter was sent | Few retries, no fallback model, and one failed AI call aborted the entire run | 5 retries with longer waits; optional fallback models; a failed topic no longer stops the others | Fixed; verified by RS-02 to RS-06 and RW-03 |
| [BUG-002](qa/Bug-Reports/BUG-002-Request-timeout-not-retried.md) | High | RW-02 | After a 503 retry the request hung and raised `TimeoutError`. The error was not handled, so retries, fallback models and topic isolation were all bypassed | Error handling covered HTTP errors and bad responses only, not network errors and timeouts | Network errors and timeouts now retried; request timeout reduced to 90 s; 22-minute total time budget; workflow limit raised to 30 min | Fixed; verified by RS-01, RS-03, RS-07 and RW-03 |
| [BUG-003](qa/Bug-Reports/BUG-003-Misleading-message-when-AI-fails.md) | Low | Code review during the BUG-002 fix | When the AI failed for every topic, the exit message told the user to "check your feeds", which was misleading | One generic message for two different causes | Separate, accurate message for AI failure | Fixed; verified by RS-06 |

## 5. Observations (not defects)

| ID | Observation | Action |
|---|---|---|
| OBS-01 | The Hacker News feed returned 0 candidates in the first run, and Test Guild only 1-2. Keyword filtering on a top-stories feed gives a low yield | Tune keywords; add more QA feeds |
| OBS-02 | GitHub Desktop warned that files use LF line endings and Git would convert them to CRLF | No functional impact: Python and YAML accept both |
| OBS-03 | A `pages build and deployment` run failed once and another was queued before the first archive page existed | Expected before the first issue is saved. Final state to confirm in RW-06 |
| OBS-04 | Uploading the project through the browser stalled on "Processing your files" | Used GitHub Desktop (clone, copy files, commit, push) instead |
| OBS-05 | The first scheduled run (Monday 7 December 2026) was planned for 03:30 UTC (09:00 IST). Evidence: run #7 "Scheduled" shows 19:31 IST and the *Set up job* log starts at 14:01:51 GMT, so GitHub started it 10 h 32 min late. The job took 21 min 57 s, and the email was created at 14:23:38 UTC (19:53 IST). The runner itself was ready within 1 s, so the delay happened before the job started. GitHub does not guarantee the start time of scheduled workflows. | Run the timing experiment ([qa/Experiments](qa/Experiments/Schedule-Timing-Experiment.md)) to measure how often and how long GitHub delays runs, by time of day. Raise BUG-004 if long delays or skipped runs keep happening |
| OBS-06 | Both runs on 7 December were slow: manual run #6 took 25 min 33 s and scheduled run #7 took 21 min 57 s, against about 2-5 minutes earlier. This suggests Gemini was slow or busy and the retries and waits added up (not confirmed yet). With the 22-minute AI time budget and the 30-minute workflow limit there is little margin, and a run that hits the budget can leave sections marked "could not be generated" | Open both run logs and search for `retrying` and `network error`. Check the manual run's email for "could not be generated" sections. If long runs repeat, shorten the retry waits or raise `timeout-minutes` |

## 6. Not yet tested, and risks

- **RW-06, RW-07, RW-08, RW-09** above.
- **Secret handling:** the design keeps all keys in GitHub Secrets. A final check that no key appears in the repo's files or history has not been done.
- **Pricing accuracy:** the AI sees only short feed snippets, so Free/Freemium/Paid labels can be wrong. The newsletter footer tells readers to confirm on the official page.
- **Feed availability:** feeds can disappear or block cloud servers. The skip behaviour is tested (FC-05, FC-06), but a quarterly check of the log is advised.
- **Free-tier limits and model names** can change and cause failures (see README troubleshooting).

## 7. Suggested next tests
1. Owner runs the automated suite (section 2a) and logs the result.
2. Add a GitHub Actions job that runs the tests on every push.
3. Run the timing experiment, pick the best slot, and re-check the first scheduled run (RW-07).
4. Review a few issues against official pricing pages (RW-08) and note the accuracy rate.

## 8. Lessons learned
- Retry logic must cover **every** failure type, not just the ones the API documents. BUG-002 only appeared in a real run, which mocked tests had not predicted.
- One failing step should not take the whole job down. Isolate failures so partial results still get delivered.
- Simulate failures on purpose (503s, timeouts, bad data) before relying on a scheduled job.
- Log clearly. The retry and `skipped feed` lines made both real failures quick to diagnose.
