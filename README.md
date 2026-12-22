# ReplayCheck

**Locate the first observable difference between two deterministic simulation runs.** Compare an uninterrupted run with a run restored from a checkpoint, or compare independent exporters in CI. A single input validates a trace. Two inputs compare them in order.

Runs offline on Python 3.10+ using only the standard library. No engine, API token, credentials, or telemetry. The sample data describes a synthetic counter.

## In under a minute

From a downloaded copy of this repository, run:

    python replaycheck.py reference.jsonl
    python replaycheck.py reference.jsonl examples/counter.csv
    python replaycheck.py reference.jsonl diverged.jsonl

The last command intentionally exits 1. In this example a replay increments the counter twice when the simulation resumes.

    {"path": "/state/counter", "reason": "value", "seq": 3, "status": "diverged"}

For a command on PATH, install from a local checkout with `python -m pip install .`. The installed command is `replaycheck`. Build dependencies are listed in pyproject.toml.

## Use in a build

    replaycheck --redact baseline.jsonl restored.tsv
    replaycheck --start-seq 501 segment-a.csv segment-b.jsonl

| Exit | Meaning |
| --- | --- |
| 0 | All compared records match, or the single input is valid. |
| 1 | First mismatch, including a missing tail record. |
| 2 | Invalid input, malformed trace, unreadable file or invalid arguments. |

A successful parse emits one JSON object. Bad command-line syntax uses standard argparse diagnostics. Keep exporter files outside the repository. Diagnostics normally include a JSON Pointer but no field values. Use --redact when object keys might contain private identifiers. Do not upload proprietary logs into public issue trackers.

## Record contract v1

    {"seq":1,"time_us":0,"event":"start","state":{"counter":0}}

* Exactly four fields. Sequence numbers are unsigned 64-bit integers starting at 1 or --start-seq with no gaps. Time is a nondecreasing unsigned 64-bit count of microseconds.
* Event is a nonblank string. State is an object. Use integer quantities in fixed units. Booleans are distinct from integers. Null is distinct from an absent key.
* Use UTF-8. A leading BOM is accepted. JSONL has one object per line. CSV and TSV use header seq,time_us,event,state with the corresponding delimiter. The state column contains JSON escaped using CSV quoting conventions. One physical line per record. See examples/.
* File extensions select the decoder for each input. --format overrides both. Add a delimited profile through FORMATS. All formats share validation, comparison and error handling.
* Arrays preserve element order. Object members compare in sorted key order. Fields are compared literally, with no numerical tolerance, Unicode normalization, timestamp alignment or inferred conversions. The first unequal record and the first differing field in that order are reported.
* Parsing stops at the first discrepancy. Validate each file separately to check its entire tail. Memory depends on the largest pair of records and their nested keys, not total trace length. Individual records must fit memory and Python parser limits.

## What this checks

This compares observations emitted by the caller. It cannot certify unobserved state or identify a root cause. Export the same fields, schema, start position, time units, data revisions, random seed and external inputs for both runs. Binary identity requires a canonical binary exporter and a separate byte-level check.

## Development

    python -m unittest -v
    python benchmark.py --records 100000

Tests use synthetic data only. The benchmark reports Python allocation peak and elapsed time on the current machine. It does not impose a universal performance threshold. The GitHub workflow includes Windows and Linux.

Contributions should include a minimal synthetic trace and a test. Please do not include proprietary code, production traces or credentials. AI tools may help suggest tests, but a deterministic check must establish the expected result.

License: MIT.
