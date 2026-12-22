"""Compare normalized simulation traces in one pass. No network or engine required."""
from __future__ import annotations

import argparse
import csv
import json
import re
import sys
from contextlib import contextmanager
from itertools import zip_longest
from pathlib import Path
from typing import Any, Iterable, Iterator, TextIO

__version__ = "0.1.0"
FIELDS = ("seq", "time_us", "event", "state")
UINT64_MAX = (1 << 64) - 1
MISSING = object()
Record = dict[str, Any]


class InvalidTrace(ValueError):
    """Stable diagnostic codes only. No raw fields or paths in errors."""

    def __init__(self, reason: str, side: str = "input", line: int = 0):
        self.reason = reason
        self.side = side
        self.line = line
        super().__init__(f"{side} record {line}: {reason}")


def unique_fields(pairs: list[tuple[str, Any]]) -> Record:
    result: Record = {}
    for key, value in pairs:
        if key in result:
            raise InvalidTrace("duplicate_field")
        result[key] = value
    return result


def reject_float(_: str) -> None:
    raise InvalidTrace("use_integer_units")


def decode_json(text: str) -> Any:
    return json.loads(text, object_pairs_hook=unique_fields,
                      parse_float=reject_float, parse_constant=reject_float)


def decode_row(line: str, delimiter: str) -> Record:
    fields = next(csv.reader([line], delimiter=delimiter, strict=True))
    if len(fields) != len(FIELDS):
        raise InvalidTrace("column_count")
    seq, time_us, event, state = fields
    if not all(re.fullmatch(r"0|[1-9][0-9]*", token) for token in (seq, time_us)):
        raise InvalidTrace("invalid_decimal")
    return dict(seq=int(seq), time_us=int(time_us), event=event, state=decode_json(state))


# A delimited profile changes parsing only. Validation and comparison are shared.
FORMATS = {"jsonl": None, "csv": ",", "tsv": "\t"}


def validate_record(row: Any, sequence: int, last_time: int) -> None:
    if type(row) is not dict or set(row) != set(FIELDS):
        raise InvalidTrace("invalid_fields")
    if type(row["seq"]) is not int or row["seq"] != sequence or sequence > UINT64_MAX:
        raise InvalidTrace("sequence_gap")
    time_us = row["time_us"]
    if type(time_us) is not int or not last_time <= time_us <= UINT64_MAX:
        raise InvalidTrace("invalid_clock")
    if not isinstance(row["event"], str) or not row["event"].strip():
        raise InvalidTrace("invalid_event")
    if not isinstance(row["state"], dict):
        raise InvalidTrace("invalid_state")


def events(lines: Iterable[str], fmt: str = "jsonl", side: str = "input",
           start_seq: int = 1) -> Iterator[Record]:
    if fmt not in FORMATS or type(start_seq) is not int or not 1 <= start_seq <= UINT64_MAX:
        raise InvalidTrace("invalid_options", side)
    source = iter(lines)
    delimiter = FORMATS[fmt]
    last_time = 0
    count = 0
    try:
        if delimiter and next(source, "").rstrip("\r\n") != delimiter.join(FIELDS):
            raise InvalidTrace("invalid_header")
        for count, line in enumerate(source, 1):
            row = decode_row(line, delimiter) if delimiter else decode_json(line)
            validate_record(row, start_seq + count - 1, last_time)
            last_time = row["time_us"]
            yield row
        if not count:
            raise InvalidTrace("empty_trace")
    except InvalidTrace as error:
        raise InvalidTrace(error.reason, side, count) from None
    except (ValueError, RecursionError, csv.Error):
        raise InvalidTrace("invalid_encoding_or_record", side, count) from None


def difference(left: Any, right: Any, path: str = "") -> tuple[str, str] | None:
    """Report one JSON Pointer in deterministic order, never a field value."""
    if left is MISSING or right is MISSING:
        return path, "missing"
    if type(left) is not type(right):
        return path, "type"
    if isinstance(left, dict):
        for key in sorted(left.keys() | right.keys()):
            token = key.replace("~", "~0").replace("/", "~1")
            diff = difference(left.get(key, MISSING), right.get(key, MISSING), f"{path}/{token}")
            if diff:
                return diff
    elif isinstance(left, list):
        for index, pair in enumerate(zip_longest(left, right, fillvalue=MISSING)):
            diff = difference(*pair, f"{path}/{index}")
            if diff:
                return diff
    elif left != right:
        return path, "value"
    return None


def compare(reference: Iterable[str], replay: Iterable[str], *, left_format: str = "jsonl",
            right_format: str = "jsonl", start_seq: int = 1, redact: bool = False) -> Record:
    first = events(reference, left_format, "reference", start_seq)
    second = events(replay, right_format, "replay", start_seq)
    count = 0
    for count, pair in enumerate(zip_longest(first, second, fillvalue=MISSING), 1):
        try:
            diff = difference(*pair)
        except RecursionError:
            raise InvalidTrace("excessive_depth", "pair", count) from None
        if diff:
            result = dict(status="diverged", seq=start_seq + count - 1, reason=diff[1])
            if not redact:
                result["path"] = diff[0]
            return result
    return dict(status="match", events=count)


@contextmanager
def open_trace(path: Path) -> Iterator[TextIO]:
    with path.open(encoding="utf-8-sig", newline="") as stream:
        yield stream


def trace_format(path: Path, override: str | None) -> str:
    fmt = override or path.suffix.lower().lstrip(".")
    if fmt not in FORMATS:
        raise InvalidTrace("unknown_format")
    return fmt


def run(args: argparse.Namespace) -> Record:
    with open_trace(args.reference) as first:
        fmt = trace_format(args.reference, args.format)
        if args.replay is None:
            rows = events(first, fmt, "reference", args.start_seq)
            return dict(status="valid", events=sum(1 for _ in rows))
        with open_trace(args.replay) as second:
            return compare(first, second, left_format=fmt,
                           right_format=trace_format(args.replay, args.format),
                           start_seq=args.start_seq, redact=args.redact)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--version", action="version", version=__version__)
    parser.add_argument("reference", type=Path, help="trace to validate or reference trace")
    parser.add_argument("replay", nargs="?", type=Path, help="second trace for comparison")
    parser.add_argument("--format", choices=FORMATS, help="override both filename extensions")
    parser.add_argument("--start-seq", type=int, default=1, help="first expected sequence number")
    parser.add_argument("--redact", action="store_true", help="omit JSON Pointer field names")
    try:
        result = run(parser.parse_args(argv))
    except InvalidTrace as error:
        result = dict(status="invalid", error=error.reason, side=error.side, record=error.line)
    except OSError:
        result = dict(status="invalid", error="file_io")
    print(json.dumps(result, sort_keys=True))
    return {"match": 0, "valid": 0, "diverged": 1, "invalid": 2}[result["status"]]


if __name__ == "__main__":
    sys.exit(main())
