# BUG-002 — A hanging Gemini request raises an unhandled TimeoutError that bypasses retries, backup models and topic isolation

**Bug ID:** BUG-002

**Module:** AI Summarization (Gemini API client, network handling)

**Severity:** High

**Priority:** High

**Status:** Fixed — verified

**Test Type:** Manual Testing (live workflow run on GitHub Actions)

**Related Test Case:** RW-02 (verified by RS-01, RS-02, RS-03, RS-07, RW-03)

**Environment:** GitHub Actions (`ubuntu-latest`), Python 3.12, Gemini API free tier (`gemini-3.8-flash`)

## Title

When a request to the Gemini API hangs and times out, the resulting `TimeoutError` is not handled, so the retry logic, backup models and "skip the failed topic" safety net are all bypassed and the run crashes.

## Preconditions

* The resilience fix for BUG-001 is already in place (longer retries, optional backup models, per-topic failure handling).
* The Gemini service is under high load and some requests hang instead of returning an error.

## Steps to Reproduce

1. Open **Actions → Weekly Digest → Run workflow** and start a manual run.
2. Open the run, then **build-and-send → Build newsletter and send email**.
3. Observe the log after the first `Gemini 503, retrying` line.
4. Wait for the run to finish.

## Expected Result

Any network failure (timeout, dropped connection, DNS problem) should be retried like a 503, then fall back to a backup model, and if it still fails only the affected topic should be skipped while the rest of the newsletter is delivered.

## Actual Result

After one 503 and a 15-second wait, the next request hung until the 120-second limit and raised `TimeoutError: The read operation timed out`. The error was not caught, so the script crashed with a long traceback and the job ended with a red cross. The retry counter, the `fallback_models` setting and the per-topic safety net were never reached.

Log excerpt:

```
Topic: QA & Testing
  - Test Guild: 1 candidate(s)
  - Postman Blog: 5 candidate(s)
  - Playwright releases: 1 candidate(s)
  - Hacker News: 0 candidate(s)
  ! Gemini 503, retrying in 15s
Traceback (most recent call last):
  ...
TimeoutError: The read operation timed out
Error: Process completed with exit code 1.
```

## Impact

* The newsletter is not delivered even though the fix for BUG-001 was supposed to prevent this kind of failure.
* The user sees a long technical traceback instead of a clear message.
* Retries and backup models give a false sense of safety, because they only worked for one type of error.

## Reproducibility

**Reproducible:** Observed once in a live run (depends on Google's service load); **reproducible on demand** by simulating a timeout, and by removing the fix (tests RS-01, RS-02 and RS-03 fail when it is removed).

## Root Cause

Error handling covered two cases only: HTTP error replies (such as 503) and malformed responses. Network-level errors (timeouts, dropped connections, DNS failures) raised a different kind of exception that nothing caught.

## Fix Applied

* Timeouts, connection errors and incomplete responses are now caught and retried like a 503.
* Each request waits at most 90 seconds (previously 120).
* A 22-minute total time budget stops further AI calls so the job cannot run into the workflow limit.
* The workflow time limit was raised from 15 to 30 minutes.

## Verification

* Simulated tests: RS-01 (timeout, reset, then success), RS-02 (DNS error, 503, then success), RS-03 (backup model, then a clean error), RS-07 (time budget).
* Breakage check: removing the fix makes RS-01, RS-02 and RS-03 fail, so the tests do detect this defect.
* Live run: RW-03 completed successfully after the fix.
* Limit of the verification: the live timeout itself has not been re-triggered since the fix.

## Evidence

Screenshots or saved logs are stored in:

`Evidence/BUG-002/`

* `BUG-002-01-Run-Log-Timeout.png` (build-and-send log showing the 503 retry followed by the TimeoutError traceback)

## Related Test Case

**RW-02 — Manual workflow run after the first fix**, documented in `TESTING.md`.

## Classification

**Severity:** High

**Priority:** High

> Note: This defect was only found in a real run. The earlier testing covered HTTP errors but had not simulated a hanging request. This is why the error-handling tests now cover timeouts, connection resets and DNS failures as well.
