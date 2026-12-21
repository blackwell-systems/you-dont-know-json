"""Bounded ordered concurrency; running functions must terminate."""
from collections import deque
from concurrent.futures import ThreadPoolExecutor


# tag::window[]
def ordered_map(source, transform, workers=2, window=4):
    if not 1 <= workers <= window:
        raise ValueError("require 1 <= workers <= window")
    pool = ThreadPoolExecutor(max_workers=workers)
    pending = deque()
    iterator = iter(source)
    try:
        for _ in range(window):
            try:
                value = next(iterator)
            except StopIteration:
                break
            pending.append(pool.submit(transform, value))
        while pending:
            yield pending.popleft().result()
            try:
                value = next(iterator)
            except StopIteration:
                continue
            pending.append(pool.submit(transform, value))
    finally:
        for future in pending:
            future.cancel()
        pool.shutdown(wait=True, cancel_futures=True)
# end::window[]
