"""One local measurement specimen; results are not performance guarantees."""
import importlib.metadata
import json
import platform
import statistics
import sys
import time

from pipeline_event import SCHEMAS, event


def measure(iterations=500, repeats=7):
    raw = json.dumps(event("example", seconds=5, views=2),
                     separators=(",", ":")).encode("utf-8")
    validator = SCHEMAS[1]
    if not validator.is_valid(json.loads(raw)):
        raise ValueError("invalid benchmark input")

    def parse():
        return json.loads(raw)

    def parse_and_validate():
        value = json.loads(raw)
        if not validator.is_valid(value):
            raise ValueError("invalid benchmark input")
        return value

    methods = {"parse": parse, "parse_schema": parse_and_validate}
    for function in methods.values():
        for _ in range(50):
            function()
    samples = {name: [] for name in methods}
    for repeat in range(repeats):
        names = list(methods)
        if repeat % 2:
            names.reverse()
        for name in names:
            start = time.perf_counter_ns()
            for _ in range(iterations):
                methods[name]()
            samples[name].append((time.perf_counter_ns() - start)
                                 / iterations)
    return {"python": platform.python_version(), "platform": sys.platform,
            "machine": platform.machine(),
            "jsonschema": importlib.metadata.version("jsonschema"),
            "payload_bytes": len(raw), "iterations_per_sample": iterations,
            "samples": repeats,
            "median_ns_per_operation": {name: round(statistics.median(values))
                                        for name, values in samples.items()}}


if __name__ == "__main__":
    print(json.dumps(measure(), indent=2))
