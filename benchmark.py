"""Exercise a late divergence with a generated input and bounded working set."""
import argparse
import json
import time
import tracemalloc

from replaycheck import compare


def generate(count, alter_last):
    for seq in range(1, count+1):
        value = seq + int(alter_last and seq==count)
        yield json.dumps(dict(seq=seq,time_us=seq*10,event="tick",state={"n":value}))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--records", type=int, default=100000)
    n = parser.parse_args().records
    if n < 1:
        parser.error("--records must be positive")
    tracemalloc.start()
    start = time.perf_counter()
    result = compare(generate(n,False), generate(n,True))
    elapsed = time.perf_counter()-start
    peak = tracemalloc.get_traced_memory()[1]
    tracemalloc.stop()
    if result != dict(status="diverged",seq=n,path="/state/n",reason="value"):
        raise RuntimeError("incorrect comparison")
    print(json.dumps(dict(records_per_trace=n, elapsed_s=round(elapsed,3),
                          peak_python_bytes=peak, result=result)))


if __name__=="__main__":
    main()
