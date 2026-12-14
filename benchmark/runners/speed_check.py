"""Is this PC giving a hidden program its full processor speed right now?

For biology researchers: Windows sometimes moves hidden programs to the slow
processor cores, about ten times slower for the layout model. This reads one
blank page with Prajnya's layout model a few times and prints the typical
seconds per page. run_tools.py starts it before the first tool and after every
tool, OUTSIDE the timed part, the same hidden way it starts the tools.

Usage: python speed_check.py <layout model .onnx>      prints e.g. 0.38
"""
import statistics
import sys
import time

import numpy
import onnxruntime

PASSES = 12
WARM_UP = 4        # throttling starts after the first second or so: skip these


def main() -> None:
    """Time the layout model on a blank page and print the median."""
    options = onnxruntime.SessionOptions()
    options.log_severity_level = 3          # errors only
    session = onnxruntime.InferenceSession(
        sys.argv[1], options, providers=["CPUExecutionProvider"])
    page = {item.name: blank_input(item) for item in session.get_inputs()}
    seconds = []
    for _ in range(PASSES):
        started = time.perf_counter()
        session.run(None, page)
        seconds.append(time.perf_counter() - started)
    print(round(statistics.median(seconds[WARM_UP:]), 3))


def blank_input(item) -> numpy.ndarray:
    """A grey 800 x 800 page, or the size/scale numbers the model also asks for."""
    if len(item.shape) == 4:
        return numpy.full((1, 3, 800, 800), 0.5, numpy.float32)
    return numpy.full((1, 2), 800 if "shape" in item.name else 1, numpy.float32)


if __name__ == "__main__":
    main()
