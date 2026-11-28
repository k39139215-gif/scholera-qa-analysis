# Scholera model-call audit

A professor's title field produced 19 successful model calls in 10.489 seconds. Across the export, title suggestions consumed 34.1% of all requests and 1.9% of logged tokens. A 750 ms trailing debounce replay leaves 342 of 1,303 calls. The other priority is grading reliability. All 72 failed grading attempts have matching successes, but the export records no grade writes.

[Read the report](REPORT.md) · [Download the four-page PDF](Scholera-QA-report.pdf)

## Reproduce

Use Python 3.11 or later and the original candidate archive. The analysis uses only the standard library. From this directory, pass the path to your copy of the ZIP.

```sh
python analyze.py "/path/to/scholera-qa-candidate-files.zip" --check
python analyze.py "/path/to/scholera-qa-candidate-files.zip" --lines 157 158 159 175
python analyze.py "/path/to/scholera-qa-candidate-files.zip" --lines 267 268 305 306
```

The first command recomputes the entire [summary](summary.json), including the SHA-256 of the uncompressed log. It prints `Verified 3,820 calls against summary.json.` on an exact match and exits nonzero on a difference. Omit `--check` to print the computed JSON. All commands also accept the extracted `api_calls.jsonl`. Line numbers are one-based and refer to the original file order.

## Read the evidence

| Question | Records to inspect | What the comparison tests |
| --- | --- | --- |
| How frequently does the title tool dispatch? | 157–175 | Nineteen distinct requests by one professor and course while a title could be changing. |
| How does a failed call end? | 267–268, 305–306 | Matching grading and quiz pairs have different request IDs and the same logged token counts. |
| Do quiz edits cause full generations? | 563, 570, 612, 616, 641 | Five successful calls for a sequence of quiz IDs. A stable draft ID and action event would resolve the interpretation. |
| What does a quiz hash identify? | 1675, 1708, 1987 | Three objects and two professors share a hash in chemistry. Prompt lengths differ. |
| Can a tutor hash identify the full prompt? | 12, 16 | Same student, course, thread and hash, different prompt lengths. |
| Does a thread identify a single course? | 456–457 | Same student and thread, two course IDs, 17 seconds apart. |
| What repeats in grading? | 265–266, 280–281 | The assignment repeats across different hashes. Two successes even share a timestamp. |
| Who owns the 02:07 UTC traffic? | 1–11, 742–753 | The system actor repeats the same hash every 11 seconds. The schedule's intended sample count is unknown. |

The log covers October 5–10, 2026 UTC, with 3,820 distinct request IDs and three observed courses. The supplied workflow describes a pilot plus three other courses. A course without model traffic would be invisible. Use the three observed IDs for log-based counts.

## Counting conventions

- **Title timing.** Within each user and course, order title calls by UTC timestamp and source line. A gap strictly greater than the threshold ends a burst. Treating call times as input events lets us replay a trailing debounce. An event at the deadline resets the timer. A field identifier would distinguish multiple drafts or tabs.
- **Failures.** Within each feature, model, user, course, object and hash, inspect the status sequence. The log contains 938 such groups across grading and quiz generation. Actual operation IDs, provider receipts and commit records would resolve retry ownership, billing and durable outcomes.
- **Quiz revisions.** Remove the final digit of a quiz object ID and inspect the resulting groups of successes. This is a hypothesis about an undocumented ID format. The separate count by course and request hash can include the same calls.
- **Tokens.** Sum the input and output fields separately, including failed attempts unless the cohort explicitly selects successes. Cached tokens are reported separately. Prices, cache eligibility and unique provider charges require additional records.

The original archive is required for a replay. The repository contains the analysis, report and aggregate results.
