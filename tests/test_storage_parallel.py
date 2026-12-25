"""Four processes append while a fifth reads: no half file is ever seen."""

from __future__ import annotations

import multiprocessing
import time
from pathlib import Path

from crypto_quant.storage import Store
from tests.table_samples import HOUR, T0, sample_bars

WRITERS, BATCHES, LIMIT = 4, 25, 120.0  # LIMIT: seconds that no wait exceeds


def _write(root: Path, writer: int, started) -> None:
    if not started.wait(LIMIT):
        raise TimeoutError("the reader did not start")
    store = Store(root)
    for batch in range(BATCHES):
        start = T0 + (writer * BATCHES + batch) * HOUR
        store.append("bars", sample_bars().head(1).assign(period_start=start, period_end=start + HOUR))


def _read(root: Path, started, stop, results) -> None:
    store, counts, deadline = Store(root), [], time.monotonic() + LIMIT
    while not stop.is_set() and time.monotonic() < deadline:
        counts.append(len(store.read("bars")))
        started.set()
    counts.append(len(store.read("bars")))
    results.put((counts, [str(path) for path in store.unreadable()]))


def test_four_writers_and_a_reader(tmp_path):
    context = multiprocessing.get_context("spawn")
    started, stop, results = context.Event(), context.Event(), context.Queue()
    reader = context.Process(target=_read, args=(tmp_path, started, stop, results), daemon=True)
    writers = [context.Process(target=_write, args=(tmp_path, n, started), daemon=True) for n in range(WRITERS)]
    everyone = [reader, *writers]
    try:
        for process in everyone:
            process.start()
        for process in writers:
            process.join(LIMIT)
        stop.set()
        counts, unreadable = results.get(timeout=LIMIT)
        reader.join(LIMIT)
        assert [process.exitcode for process in everyone] == [0] * len(everyone)
    finally:
        for process in everyone:
            if process.is_alive():
                process.terminate()
    assert unreadable == []
    assert counts == sorted(counts)
    assert counts[-1] == WRITERS * BATCHES
    assert Store(tmp_path).unreadable() == ()
    assert len(Store(tmp_path).read("bars")) == WRITERS * BATCHES
