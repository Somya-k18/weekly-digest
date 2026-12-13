# BUG-001 — A temporary Gemini "503 high demand" error crashes the whole run and no newsletter is sent

**Bug ID:** BUG-001

**Module:** AI Summarization (Gemini API client)

**Severity:** High

**Priority:** High

**Status:** Fixed — verified

**Test Type:** Manual Testing (live workflow run on GitHub Actions)

**Related Test Case:** RW-01 (verified by RS-02, RS-03, RS-04, RS-06, RW-03)

**Environment:** GitHub Actions (`ubuntu-latest`), Python 3.12, Gemini API free tier (`gemini-3.8-flash`)

## Title

A temporary "503 UNAVAILABLE / high demand" reply from the Gemini API stops the entire workflow after a few retries, so no newsletter is generated, emailed or archived.

## Preconditions

* Repository, secrets (`GEMINI_API_KEY`, Gmail secrets), workflow permissions and `config.yaml` are set up correctly.
* The Gemini service is under high load and answers with HTTP 503.

## Steps to Reproduce

1. Open **Actions → Weekly Digest → Run workflow** and start a manual run.
2. Open the run, then **build-and-send → Build newsletter and send email**.
3. Observe the log while the script collects feed items and asks Gemini to pick and summarize them.
4. Wait for the run to finish.

## Expected Result

A short-lived overload of the AI service should be handled gracefully: the script should retry, switch to a backup model if one is configured, and still deliver the newsletter (at least the topics that could be processed).

## Actual Result

The feeds loaded correctly, but Gemini answered with HTTP 503 on every attempt. After three retries (20 s, 40 s and 60 s) the script raised an unhandled `RuntimeError` and the job ended with a red cross. No email was sent and no archive page was saved.

Log excerpt:

```
Topic: QA & Testing
  - Test Guild: 2 candidate(s)
  - Postman Blog: 5 candidate(s)
  - Playwright releases: 1 candidate(s)
  - Hacker News: 0 candidate(s)
  ! Gemini 503, retrying in 20s
  ! Gemini 503, retrying in 40s
  ! Gemini 503, retrying in 60s
...
RuntimeError: Gemini request failed: HTTP 503: {
  "error": {
    "code": 503,
    "message": "This model is currently experiencing high demand. Spikes in demand are usually temporary. Please try again later.",
    "status": "UNAVAILABLE"
  }
}
Error: Process completed with exit code 1.
```

The failure happened on the **first topic**, so none of the five topics was delivered.

## Impact

* The weekly newsletter is not delivered.
* The user must notice the failure and re-run the workflow manually.
* One failed AI call wipes out the work already done for every other topic.

## Reproducibility

**Reproducible:** Intermittent in live runs (depends on Google's service load); **reproducible on demand with simulated 503 responses** (RS-02, RS-06).

## Root Cause

* Only 3 retries with a short total wait.
* No backup model to switch to.
* A single failed AI call aborted the whole job instead of affecting only one topic.

## Fix Applied

* 5 retries with longer waits (15 s, 30 s, 45 s, 60 s).
* Optional `fallback_models` setting in `config.yaml`, tried when the main model stays unavailable.
* A topic that still fails is shown as "could not be generated this week" while the other topics are delivered.

## Verification

* Simulated tests: RS-02 (503 then success), RS-03 (fallback model), RS-04 (one failed topic does not stop the others), RS-06 (AI down for every topic gives a clear message).
* Live run: RW-03 completed successfully after the fixes.
* Limit of the verification: the live 503 condition itself has not been re-triggered since the fix.

## Evidence

Screenshots are stored in:

`Evidence/BUG-001/`

* `BUG-001-01-Run-Log-503.png` (build-and-send log showing the three retries and the 503 error)

## Related Test Case

**RW-01 — Manual workflow run (first attempt)**, documented in `TESTING.md`.

## Classification

**Severity:** High

**Priority:** High

> Note: The defect is not that Google's service was busy. The defect is that the application had no resilient way to cope with a temporary service outage.
