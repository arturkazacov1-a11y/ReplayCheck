import json
import unittest
from replaycheck import compare


def trace(*states):
    return [json.dumps(dict(seq=i, time_us=i*10, event="sample", state=value))
            for i, value in enumerate(states, start=1)]


class ReplayTests(unittest.TestCase):
    def test_key_order(self):
        self.assertEqual(compare(trace(dict(a=1, b=2)), trace(dict(b=2, a=1)))["status"], "match")

    def test_types(self):
        self.assertEqual(compare(trace(dict(n=True)), trace(dict(n=1)))["reason"], "type")

    def test_first_path(self):
        result = compare(trace({}, {"a/b": [3]}, {}), trace({}, {"a/b": [4]}, {"x":1}))
        self.assertEqual((result["seq"],result["path"]), (2,"/state/a~1b/0"))

    def test_truncation(self):
        self.assertEqual(compare(trace({},{}),trace({}))["seq"], 2)

    def test_duplicate_fields(self):
        with self.assertRaises(ValueError):
            compare(['{"seq":1,"seq":1}'], trace({}))

    def test_unsupported_numbers(self):
        with self.assertRaises(ValueError):
            compare(trace(dict(n=1.5)), trace({}))

    def test_empty(self):
        with self.assertRaises(ValueError):
            compare([],[])

    def test_backwards(self):
        bad = trace({}, {})
        bad[1] = bad[1].replace('"time_us": 20','"time_us": 3')
        with self.assertRaises(ValueError):
            compare(bad,bad)

    def test_gap(self):
        with self.assertRaises(ValueError):
            compare(trace({}, {})[1:], trace({}))


if __name__ == "__main__":
    unittest.main()
