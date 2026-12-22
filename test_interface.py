from contextlib import redirect_stdout
from io import StringIO
import json
from pathlib import Path
import tempfile
import unittest

import replaycheck as rc

ROOT = Path(__file__).resolve().parent


def record(seq=1, time_us=0, state=None):
    return json.dumps(dict(seq=seq,time_us=time_us,event="signal",state={} if state is None else state))


class InterfaceTests(unittest.TestCase):
    def invoke(self, *args):
        stream = StringIO()
        with redirect_stdout(stream):
            code = rc.main([str(item) for item in args])
        return code, json.loads(stream.getvalue())

    def test_examples(self):
        for suffix in ("csv","tsv"):
            with self.subTest(suffix=suffix):
                sample = ROOT / "examples" / f"counter.{suffix}"
                self.assertEqual(self.invoke(ROOT/"reference.jsonl",sample),(0,dict(events=3,status="match")))
                self.assertEqual(self.invoke(sample),(0,dict(events=3,status="valid")))

    def test_redact(self):
        code, result = self.invoke("--redact",ROOT/"reference.jsonl",ROOT/"diverged.jsonl")
        self.assertEqual(code,1)
        self.assertEqual(result,dict(status="diverged",seq=3,reason="value"))

    def test_invalid_file(self):
        with tempfile.TemporaryDirectory() as folder:
            secret = Path(folder)/"secret.jsonl"
            self.assertEqual(self.invoke(secret),(2,dict(status="invalid", error="file_io")))
            secret.write_bytes(b"\xff")
            code, result = self.invoke(secret)
            self.assertEqual(code,2)
            self.assertNotIn("secret",json.dumps(result))

    def test_suffix(self):
        text = record(73,24)
        self.assertEqual(rc.compare([text],[text],start_seq=73)["events"],1)

    def test_time_boundaries(self):
        for time_us in (0, 2**64-1):
            self.assertEqual(len(list(rc.events([record(1,time_us),record(2,time_us)]))),2)
        for value in (True,-1,2**64):
            with self.assertRaises(rc.InvalidTrace):
                list(rc.events([record(1,value)]))

    def test_pointer_and_null(self):
        diff = rc.compare([record(state={"~/":None})],[record()])
        self.assertEqual(diff["path"],"/state/~0~1")
        self.assertEqual(diff["reason"],"missing")

    def test_stops_at_first_difference(self):
        def trap():
            yield record(state={"hidden":"private"})
            raise AssertionError("read past the first difference")
        result = rc.compare(trap(),[record()],redact=True)
        self.assertEqual(result,dict(status="diverged",seq=1,reason="missing"))

    def test_strict_input(self):
        for line in ['{"seq":1,"time_us":0,"event":"a","state":{"x":2,"x":3}}',
                     record(state=[]),record(state={"x":float("inf")}),record(True),"{", "" ]:
            with self.subTest(line=line),self.assertRaises(rc.InvalidTrace):
                list(rc.events([line]))

    def test_delimited_errors(self):
        for bad in ["seq,t,event,state\n", "seq,time_us,event,state\n01,2,a,{}\n",
                    "seq,time_us,event,state\n1,2,a\n", "seq,time_us,event,state\n1,2,a,[]\n"]:
            with self.assertRaises(rc.InvalidTrace):
                list(rc.events(StringIO(bad),"csv"))

    def test_trailing_missing_row(self):
        result = rc.compare([record()],[record(),record(2)])
        self.assertEqual(result,dict(status="diverged",seq=2,path="",reason="missing"))

    def test_side_and_row(self):
        with self.assertRaises(rc.InvalidTrace) as caught:
            rc.compare([record(),record(2)],[record(),record(3)])
        self.assertEqual((caught.exception.side,caught.exception.line),("replay",2))

    def test_unknown_format(self):
        with self.assertRaises(rc.InvalidTrace):
            list(rc.events([record()], "sql"))


if __name__ == "__main__":
    unittest.main()
