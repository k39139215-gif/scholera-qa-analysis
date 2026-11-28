# Scholera model-call audit

Kartik Bhosale · AI Engineering Intern, Evals & Platform QA

One calculus professor's ID appears on 19 successful title suggestions in 10.489 seconds. Across the trace, this feature made 1,303 calls, more than the student tutor. I would trace the title field first. The highest-stakes follow-up is whether a grading attempt can write a second result after its caller times out.

## Title suggestions arrive at typing speed

Lines 157–175 show one user and course, 19 different request hashes and no object ID. The first three calls landed at 16:25:00.000, 16:25:00.344 and 16:25:00.586 UTC on October 5. All four professor IDs show bursts. A change handler that requests a suggestion as the title evolves would explain this. The export contains neither keystrokes nor draft IDs.

I grouped consecutive title calls by user and course, starting a new burst after a gap over 30 seconds. The 65 bursts contain 14–26 calls each (median 20). A 10-second threshold also gives 65 bursts. Title suggestions account for 34.1% of requests and 1.9% of logged input plus output tokens.

| Title policy replayed on this trace | Calls | Fewer calls |
| --- | ---: | ---: |
| Recorded behavior | 1,303 | — |
| Send after 750 ms of inactivity | 342 | 961 (73.8%) |
| One request per inferred burst | 65 | 1,238 (95.0%) |

The replay treats each logged call as an input change. An input arriving exactly at the deadline resets the timer. One call per burst assumes the professor needs only the final suggestion. To test the change, capture draft revision, input time and dispatch time. Replay lines 157–175, delay an old response, and require that only the latest revision can update the field. In a pilot, track calls per completed title, suggestion acceptance and time to a usable suggestion.

## Trace coverage

| Feature | Calls | Failed | Prompt tokens | Output tokens |
| --- | ---: | ---: | ---: | ---: |
| Title suggestion | 1,303 | 0 | 163,278 | 15,488 |
| Tutor | 1,284 | 0 | 1,980,867 | 386,939 |
| Grading | 906 | 72 | 5,204,124 | 355,992 |
| Assistant | 211 | 0 | 371,336 | 98,562 |
| Quiz generation | 116 | 12 | 475,349 | 296,197 |
| Total | 3,820 | 84 | 8,194,954 | 1,153,178 |

All 3,820 request IDs are distinct. Coverage runs from October 5 at 02:07:00 through October 10 at 00:01:33 UTC, 2026, across three observed course IDs. The tables count model-call records. Dollar costs, UI actions, persisted results and model outputs are absent.

---

# Every failed Pro call has a matching success

The trace contains 49 server errors and 35 timeouts. Every one belongs to grading or quiz generation. I matched on feature, model, user, course, object and request hash. Every failed row has exactly one later success in its group, a different request ID and identical prompt and output token counts.

| Feature | Attempts | Distinct groups | Failed → OK groups |
| --- | ---: | ---: | ---: |
| Grading | 906 | 834 | 72 (8.6% of groups) |
| Quiz generation | 116 | 104 | 12 (11.5% of groups) |
| Combined | 1,022 | 938 | 84 (9.0% of groups) |

**A grading trace.** Lines 267–268 both name assignment `as_1_000` and hash `d45377f58e05b16a`. Both record 6,528 prompt and 427 output tokens. Their timestamps differ by 377 ms.

| October 5 UTC | Request ID | Status | Latency |
| --- | --- | --- | ---: |
| 18:18:17.623 | req_352cc6d853ec8c8c | timeout | 30,664 ms |
| 18:18:18.000 | req_e69097620706baef | ok | 3,631 ms |

Lines 305–306 show the same pattern on quiz `qz_1_022`, 233 ms apart.

The timestamps differ by 123–399 ms, while failed latencies span 28,035–30,997 ms. All 938 Pro successes fall on whole seconds. All 84 failures have fractional timestamps. If both mark request starts on the same clock, the calls overlap. Confirm timestamp semantics and precision before inferring a retry delay. The 84 failed records carry 459,531 prompt and 59,984 output tokens. Provider receipts would establish what was billed.

## Check the write path first

Trace one pair through the gateway, provider and grade store using an operation ID, attempt number, start/end times and commit ID. Delay the first attempt, issue a concurrent retry and require exactly one committed grade. A legitimate regrade under a revised rubric should produce a new version. If both attempts can write, give the grading operation a stable key covering submission, rubric version and grading intent. Enforce it transactionally at commit.

## The serial-grading claim needs a run ID

The workflow describes one submission at a time. Lines 280–281 show two successful, different hashes on the same assignment at precisely 18:19:12 UTC, with latencies of 5.069 and 5.774 seconds. Among successes there are 64 adjacent same-timestamp pairs across 28 of 29 assignments. Concurrent runs on one assignment, or a timestamp taken at enqueue, could explain this. Record run ID, submission ID and provider spans before changing worker limits.

---

# Does editing regenerate the whole quiz?

The workflow describes generating a quiz once, then editing individual questions three to six times. The trace has 104 successful Pro generations on 104 different quiz object IDs. Successful calls take 9.069–15.895 seconds and record 265,256 output tokens in total. The event that triggered each generation is missing.

| Calculus example · October 5 UTC | Source line | Object | Output tokens |
| --- | ---: | --- | ---: |
| 21:55 | 563 | qz_1_030 | 2,323 |
| 22:08 | 570 | qz_1_031 | 2,632 |
| 22:19 | 612 | qz_1_032 | 2,510 |
| 22:28 | 616 | qz_1_033 | 2,717 |
| 22:39 | 641 | qz_1_034 | 2,691 |

The same professor and course produced all five. Removing the last digit of each quiz ID yields 21 candidate families across the trace. Each stays within one professor and course, contains 3–7 successful objects and starts with suffix 0. If these suffixes denote revisions and each family needed one initial full generation, the 83 later calls represent 339,771 prompt and 212,161 output tokens. Independent quizzes or explicit regenerations would reduce that estimate. The ID format is undocumented.

**Deciding test.** Follow a draft through create, reword, delete, regenerate-one and regenerate-all. Record the action, stable draft ID, revision and model scope. A manual reword or deletion should persist exactly the requested change with zero model calls. For explicit single-question regeneration, send the target plus necessary course context, check the replacement against the rubric, and assert that every untouched question retains its ID and content.

## A repeated hash is a separate observation

The 104 successes have 71 distinct course/hash combinations. All 33 later occurrences are on different objects, all in chemistry. Of the 33, 23 remain when user is also part of the grouping key. Lines 1675, 1708 and 1987 reuse one hash for three quizzes, across two professors. Their prompt token counts differ (3,989, 4,129 and 4,014).

Two professors teach that course. Shared material can explain the repeated hash without implying interchangeable quizzes. Check what the hash covers and which generation controls influence the output. Reuse a verified static course-material prefix if eligible. Keep a new seed, changed source version or explicit request for variety capable of generating a fresh quiz. The 33 hash repeats and the 83 possible revisions use different grouping rules and may overlap.

---

# Where to check next

## Tutor threads cross course IDs

Of 953 tutor thread IDs, 115 appear under multiple courses, covering 279 calls by 52 users. Each thread stays with one user. Lines 456–457 show the same student and thread in chemistry and then calculus 17 seconds later. The trace contains no retrieved material or answer text. A shared thread identifier alone does not establish that either answer incorporated the other course.

Check course scoping before adding a response cache. Seed two pilot courses with distinct answer keys, switch one test student between them in the same thread, and inspect the retrieved source IDs and answer. Require every source to belong to the active course and each answer to match its course key. If history crosses the boundary, scope history and retrieval by active course and authenticated user.

All 1,284 tutor calls map to just 30 course/hash combinations. Even lines 12 and 16, in one student's thread with one hash, record different prompt lengths (1,492 and 1,872). The workflow explicitly allows repeated questions and follow-ups. A full-answer cache keyed only on that hash could serve an answer to the wrong conversation state.

## Grading has the largest input footprint

Grading accounts for 5,204,124 of 8,194,954 prompt tokens (63.5%). Every row in the export reports zero cached tokens. Within assignment `as_1_000`, lines 265–266 show distinct hashes and prompt sizes of 5,635 and 5,215. Across 29 assignments there are 834 successful grading hashes. Per-submission work fits the stated grading flow.

Inspect the assembled prompts to measure the exact shared rubric prefix per assignment and version. If it meets provider eligibility and lifetime limits, reuse that prefix. Compare warm versus cold runs on the same submissions, recording provider cache usage, billed inputs, rubric-item agreement with human grades and latency. The logs alone cannot price the opportunity or establish why the cache field is zero.

## A system job calls the assistant every 11 seconds

At 02:07 UTC on five consecutive days, `u_system` starts a sequence in chemistry. It makes 11, 12, 15, 12 and 13 calls respectively. All 63 share a hash, return OK and record 2,048 prompt plus 512 output tokens each. Lines 1–11 show the first sequence, lines 742–753 the second. If one daily result was intended, 58 calls and 148,480 logged tokens were excess. Ask for the schedule, job ID and expected sample count. A deliberate repeated-sample evaluation could account for every call.

## Reproduce

Run `python analyze.py scholera-qa-candidate-files.zip` from the repository and compare its results with `summary.json`. Line references are 1-based positions in the original `api_calls.jsonl`. Workflow expectations come from `flows.md`, lines 16–31. Reductions above apply only to their stated policies and cohorts.
