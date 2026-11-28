"""Audit the Scholera pilot model-call export. Python 3.11+, standard library."""

import argparse
import hashlib
import json
from collections import Counter, defaultdict
from datetime import datetime
from itertools import pairwise
from pathlib import Path
from statistics import median
from zipfile import ZipFile


def groups(rows, *fields):
    result = defaultdict(list)
    for row in rows:
        result[tuple(row[f] for f in fields)].append(row)
    return result


def usage(rows):
    return {k: sum(r[k] for r in rows) for k in ("prompt_tokens", "completion_tokens")}


def span(values):
    return [min(values), max(values)]


def gap_ms(a, b):
    return round((b["time"] - a["time"]).total_seconds() * 1000)


def bursts(streams, idle_ms):
    for stream in streams:
        start = 0
        for i, (a, b) in enumerate(pairwise(stream), 1):
            if gap_ms(a, b) > idle_ms:
                yield stream[start:i]
                start = i
        yield stream[start:]


def titles(rows):
    streams = groups(rows, "user_id", "course_id").values()
    sessions = list(bursts(streams, 30_000))
    sizes = [len(b) for b in sessions]
    earlier = [r for b in sessions for r in b[:-1]]
    return {
        "distinct_hashes": len(groups(rows, "request_hash")),
        "actors": len(groups(rows, "user_id")),
        "burst_size_range": span(sizes),
        "median_burst_size": median(sizes),
        "duration_ms_range": span([gap_ms(b[0], b[-1]) for b in sessions]),
        "calls_after_trailing_debounce_by_idle_ms": {
            str(ms): sum(1 for _ in bursts(streams, ms))
            for ms in (500, 750, 1000, 5000, 10000, 30000, 60000)
        },
        "one_final_call_per_30s_burst": {"removed_calls": len(earlier), **usage(earlier)},
    }


def attempts(rows):
    work = groups(rows, "feature", "model", "user_id", "course_id", "object_id", "request_hash")
    pairs = [g for g in work.values() if [r["status"] == "ok" for r in g] == [False, True]]
    failed = [r for r in rows if r["status"] != "ok"]
    return {
        "attempts": len(rows),
        "groups": len(work),
        "group_status_sequences": Counter(" -> ".join(r["status"] for r in g) for g in work.values()),
        "failure_then_success_pairs": len(pairs),
        "pairs_with_equal_token_counts": sum(usage([a]) == usage([b]) for a, b in pairs),
        "pair_gap_ms_range": span([gap_ms(a, b) for a, b in pairs]) if pairs else None,
        "failed_latency_ms_range": span([r["latency_ms"] for r in failed]) if failed else None,
        "failed_row_usage": usage(failed),
        "whole_second_timestamps_by_status": Counter(r["status"] for r in rows if not r["time"].microsecond),
    }


def quizzes(ok):
    families = defaultdict(list)
    for r in ok:
        stem, digit = r["object_id"][:-1], r["object_id"][-1]
        if not digit.isascii() or not digit.isdigit():
            raise ValueError(f"Unexpected quiz suffix on line {r['line']}")
        families[stem].append(r)
    later = [r for g in families.values() for r in g[1:]]
    course_hash = groups(ok, "course_id", "request_hash")
    repeats = [r for g in course_hash.values() for r in g[1:]]
    return {
        "successes": len(ok),
        "objects": len(groups(ok, "object_id")),
        "success_latency_ms_range": span([r["latency_ms"] for r in ok]),
        "success_usage": usage(ok),
        "inferred_families": len(families),
        "inferred_family_size_range": span([len(g) for g in families.values()]),
        "families_starting_at_zero": sum(g[0]["object_id"].endswith("0") for g in families.values()),
        "single_actor_and_course_families": sum(len(groups(g, "user_id", "course_id")) == 1 for g in families.values()),
        "later_family_calls": {"calls": len(later), **usage(later)},
        "course_hash_groups": len(course_hash),
        "later_course_hash_calls": {"by_course": Counter(r["course_id"] for r in repeats), **usage(repeats)},
        "later_same_actor_course_hash_calls": len(ok) - len(groups(ok, "user_id", "course_id", "request_hash")),
        "course_hash_groups_shared_by_professors": sum(len(groups(g, "user_id")) > 1 for g in course_hash.values()),
    }


def grading(ok):
    assignments = groups(ok, "object_id")
    ties = {k: sum(a["time"] == b["time"] for a, b in pairwise(g)) for k, g in assignments.items()}
    return {
        "successes": len(ok),
        "distinct_success_hashes": len(groups(ok, "request_hash")),
        "assignments": len(assignments),
        "successes_per_assignment_range": span([len(g) for g in assignments.values()]),
        "calls_after_first_success_per_assignment": len(ok) - len(assignments),
        "adjacent_timestamp_ties": sum(ties.values()),
        "assignments_with_tied_successes": sum(n > 0 for n in ties.values()),
    }


def tutor(rows):
    threads = groups(rows, "object_id")
    mixed = [r for g in threads.values() if len(groups(g, "course_id")) > 1 for r in g]
    scoped = groups(rows, "user_id", "course_id", "object_id", "request_hash")
    repeated = [g for g in scoped.values() if len(g) > 1]
    return {
        "users": len(groups(rows, "user_id")),
        "thread_ids": len(threads),
        "multiple_user_thread_ids": sum(len(groups(g, "user_id")) > 1 for g in threads.values()),
        "multiple_course_thread_ids": len(groups(mixed, "object_id")),
        "multiple_course_thread_rows": len(mixed),
        "multiple_course_thread_users": len(groups(mixed, "user_id")),
        "course_hash_groups": len(groups(rows, "course_id", "request_hash")),
        "same_user_course_thread_hash_groups": len(scoped),
        "repeated_scoped_groups": len(repeated),
        "repeated_groups_with_varying_prompt_length": sum(len(groups(g, "prompt_tokens")) > 1 for g in repeated),
    }


def system_assistant(rows):
    days = defaultdict(list)
    for r in rows:
        days[r["time"].date().isoformat()].append(r)
    later = [r for g in days.values() for r in g[1:]]
    return {
        "calls_per_day": {day: len(g) for day, g in days.items()},
        "first_utc_times": sorted({g[0]["time"].strftime("%H:%M:%S") for g in days.values()}),
        "within_day_gaps_ms": sorted({gap_ms(a, b) for g in days.values() for a, b in pairwise(g)}),
        "course_hash_groups": len(groups(rows, "course_id", "request_hash")),
        "prompt_output_token_pairs": sorted({(r["prompt_tokens"], r["completion_tokens"]) for r in rows}),
        "status_counts": Counter(r["status"] for r in rows),
        "if_one_call_per_day": {"additional_calls": len(later), **usage(later)},
    }


def summarize(rows, digest):
    features = {name: g for (name,), g in groups(rows, "feature").items()}
    ok = [r for r in rows if r["status"] == "ok"]
    return {
        "sha256_jsonl": digest,
        "rows": len(rows),
        "distinct_request_ids": len(groups(rows, "request_id")),
        "utc_bounds": [rows[0]["timestamp"], rows[-1]["timestamp"]],
        "course_ids": sorted({r["course_id"] for r in rows}),
        "distinct_actors": len(groups(rows, "user_id")),
        "status_counts": Counter(r["status"] for r in rows),
        "cached_tokens": sum(r["cached_tokens"] for r in rows),
        "rows_with_zero_cached_tokens": sum(r["cached_tokens"] == 0 for r in rows),
        **usage(rows),
        "by_feature": {
            f: {"calls": len(g), "models": Counter(r["model"] for r in g),
                "statuses": Counter(r["status"] for r in g), **usage(g)}
            for f, g in features.items()
        },
        "title_suggest": titles(features["title_suggest"]),
        "pro_attempts": {f: attempts(features[f]) for f in ("grading", "quiz_generation")},
        "quiz_generation": quizzes([r for r in ok if r["feature"] == "quiz_generation"]),
        "grading": grading([r for r in ok if r["feature"] == "grading"]),
        "tutor": tutor(features["tutor"]),
        "system_assistant": system_assistant([r for r in features["assistant"] if r["user_id"] == "u_system"]),
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("input", type=Path, help="candidate ZIP or extracted api_calls.jsonl")
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--lines", type=int, nargs="+", help="show selected original records (1-based)")
    mode.add_argument("--check", action="store_true", help="compare with the checked-in summary")
    args = parser.parse_args()
    if args.input.suffix.lower() == ".zip":
        with ZipFile(args.input) as archive:
            raw = archive.read("candidate_files/api_calls.jsonl")
    else:
        raw = args.input.read_bytes()
    lines = raw.splitlines()
    if args.lines:
        for number in args.lines:
            if not 1 <= number <= len(lines):
                parser.error(f"line {number} is outside 1..{len(lines)}")
            print(json.dumps({"line": number, **json.loads(lines[number - 1])}))
        return

    rows = []
    for number, line in enumerate(lines, 1):
        row = json.loads(line)
        rows.append({**row, "line": number, "time": datetime.fromisoformat(row["timestamp"])})
    rows.sort(key=lambda r: (r["time"], r["line"]))
    summary = summarize(rows, hashlib.sha256(raw).hexdigest())
    output = json.dumps(summary, indent=2, sort_keys=True)
    if args.check:
        expected = Path(__file__).with_name("summary.json").read_text(encoding="utf-8")
        if json.loads(expected) != json.loads(output):
            raise SystemExit("Results differ from summary.json. Compare the input SHA-256 and generated counts.")
        print(f"Verified {len(rows):,} calls against summary.json.")
    else:
        print(output)


if __name__ == "__main__":
    main()
