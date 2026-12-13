# BUG-003 — Misleading exit message tells the user to check their feeds when the AI service is the problem

**Bug ID:** BUG-003

**Module:** Error messaging (run exit handling)

**Severity:** Low

**Priority:** Low

**Status:** Fixed — verified

**Test Type:** Code Review (found while fixing BUG-002)

**Related Test Case:** RS-06

**Environment:** Development sandbox (Python 3.12); the same code runs on GitHub Actions

## Title

When the AI fails for every topic, the final message says "No items found for any topic - check your feeds and internet access", which points the user at the wrong cause.

## Preconditions

* Feeds load correctly and return items.
* The Gemini API fails for every topic (for example, it is down for the whole run).

## Steps to Reproduce

1. Make every AI request fail (simulated 503 or timeout on all models).
2. Run the digest with feeds that return valid items.
3. Read the final message the script prints before it stops.

## Expected Result

The message should state that the AI service was unavailable and that the user should run the workflow again later.

## Actual Result

Because the per-topic failure handling introduced for BUG-001 leaves every topic empty, the script reached the generic "No items found for any topic - check your feeds and internet access" message. The feeds were fine, so the advice was wrong and would send the user to check feeds that were working.

## Impact

* Wastes the user's time checking feeds that are not the problem.
* Makes the log harder to understand.
* No effect on data: nothing was sent either way.

## Reproducibility

**Reproducible:** Yes, from the code path. It was identified by reading the code, not observed in a live run, and it was not captured as a failing test before the fix.

## Root Cause

One generic message was used for two different situations (no feed items versus no AI results).

## Fix Applied

The script now checks whether any topic failed because of the AI. If so, it prints: "The AI service was unavailable for every topic, so nothing was sent. Run the workflow again later." The feed message is kept for the case where the feeds themselves returned nothing.

## Verification

* Simulated test RS-06 confirms the new message appears when the AI fails for every topic.

## Evidence

No screenshot. Evidence is the automated test `RS-06` in `tests/test_digest.py`.

## Related Test Case

**RS-06 — AI down for every topic exits with a clear message.**

## Classification

**Severity:** Low

**Priority:** Low

> Note: The defect is not the failure itself. The defect is that the message gave the user wrong guidance about the cause.
