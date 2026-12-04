"""
The operations report (v6.12.0; gate `eval/operations_report/GATE.md`).

For biology researchers: a folder run writes, beside its other totals, where
the time and memory went. These tests pin the bookkeeping (nested stages are
not counted twice, "other" is the honest remainder), the spill warning, and
that a machine without Windows counters, nvidia-smi or psutil simply reports
"unavailable" and runs as before.
"""
from __future__ import annotations

import json
import logging
import time
from types import SimpleNamespace

from src.processing import operations, operations_memory
from src.processing.batch import write_batch_summary


class FakeReader:
    def __init__(self, readings):
        self.readings = list(readings)

    def read(self, include_nvidia_smi=True):
        return self.readings.pop(0) if self.readings else {}

    def unavailable(self):
        return []


def recorder(readings=()):
    return operations.OperationsRecorder(reader=FakeReader(readings), sample_seconds=60)


def test_a_nested_stage_is_not_counted_twice_and_other_is_the_rest():
    rec = recorder()
    with rec.document("a.pdf"):
        with rec.stage("body_pages"):
            time.sleep(0.05)
            with rec.stage("figure_second_opinion"):
                time.sleep(0.05)
    report = rec.document_report("a.pdf", seconds=0.5)
    stages = report["stages"]
    assert 0.04 <= stages["body_pages"] < 0.09
    assert 0.04 <= stages["figure_second_opinion"] < 0.09
    assert abs(sum(stages.values()) - 0.5) < 0.02          # other = 0.5 - measured


def test_calls_count_by_model_and_retries_are_read_from_the_provider():
    rec = recorder()
    operations.activate(rec)
    try:
        provider = SimpleNamespace(model_profile=SimpleNamespace(model_name="glm-ocr"), retry_count=0)

        def read_with_two_retries():
            provider.retry_count += 2
            return "text"
        with rec.document("a.pdf"):
            assert operations.model_call("full_page_read", provider, read_with_two_retries) == "text"
            operations.model_call("full_page_read", provider, lambda: "more")
    finally:
        operations.activate(None)
    calls = rec.document_report("a.pdf", seconds=None)["calls"]
    assert calls["full_page_read"]["glm-ocr"]["count"] == 2
    assert calls["retry"]["glm-ocr"]["count"] == 2


def test_with_no_report_running_every_call_does_nothing():
    operations.activate(None)
    rec = operations.current()
    with rec.document("a.pdf"), rec.stage("x"), rec.timed_call("k", "n"):
        rec.call("k", "n", 1.0)
        rec.add_stage("x", 1.0)
    assert operations.model_call("full_page_read", object(), lambda: 7) == 7


def test_peaks_are_kept_per_document_and_for_the_run():
    rec = recorder([{"gpu_used_mb": 3000.0}, {"gpu_used_mb": 5000.0}, {"gpu_used_mb": 4000.0}])
    with rec.document("a.pdf"):
        rec._take_sample()
        rec._take_sample()
    with rec.document("b.pdf"):
        rec._take_sample()
    assert rec.document_report("a.pdf", None)["memory"]["gpu_used_mb_peak"] == 5000
    assert rec.document_report("b.pdf", None)["memory"]["gpu_used_mb_peak"] == 4000
    assert rec.report()["memory"]["gpu_used_mb_peak"] == 5000


def test_a_spill_is_warned_about_once_per_document(caplog):
    rec = recorder([{"llama_server_shared_mb": 110.0},          # normal: GLM idle
                    {"llama_server_shared_mb": 566.0},
                    {"llama_server_shared_mb": 600.0}])
    with caplog.at_level(logging.WARNING), rec.document("a.pdf"):
        for _ in range(3):
            rec._take_sample()
    warnings = [r for r in caplog.records if "spilled" in r.getMessage()]
    assert len(warnings) == 1
    assert rec.report()["spills"] == [{"document": "a.pdf", "shared_mb": 600}]


def test_a_failed_reading_never_stops_the_run():
    class Broken(FakeReader):
        def read(self, include_nvidia_smi=True):
            raise RuntimeError("no counters")
    rec = operations.OperationsRecorder(reader=Broken([]), sample_seconds=60)
    rec._take_sample()
    assert rec.report()["sampler"]["samples"] == 1


def test_without_counters_nvidia_smi_or_psutil_everything_is_unavailable(monkeypatch):
    monkeypatch.setattr(operations_memory.sys, "platform", "linux")
    monkeypatch.setattr(operations_memory.shutil, "which", lambda name: None)
    monkeypatch.setattr(operations_memory, "psutil", None)
    reader = operations_memory.MemoryReader()
    assert reader.read() == {"gpu_used_mb": None, "prajnya_ram_mb": None,
                             "llama_server_ram_mb": None,
                             "llama_server_dedicated_mb": None, "llama_server_shared_mb": None}
    assert len(reader.unavailable()) == 3


def test_windows_counter_instances_name_their_process():
    assert operations_memory._pid_from_instance("pid_1234_luid_0x0_0xD1C5_phys_0") == 1234
    assert operations_memory._pid_from_instance("_Total") is None


def test_the_batch_summary_carries_the_report(tmp_path):
    rec = recorder()
    pdf = tmp_path / "a.pdf"
    with rec.document(str(pdf)), rec.stage("body_pages"):
        pass
    entry = SimpleNamespace(path=pdf, document_type=None, confidence=None, page_count=1,
                            error=None, decision=None)
    results = {str(pdf): {"elapsed": 1.0, "status": "success"}}
    path = write_batch_summary([entry], results, tmp_path, 1.0, operations=rec)
    data = json.loads(path.read_text(encoding="utf-8"))
    assert "operations" in data["run"]
    assert set(data["documents"][0]["operations"]) == {"seconds", "stages", "calls", "memory"}
    plain = json.loads(write_batch_summary([entry], results, tmp_path, 1.0).read_text(encoding="utf-8"))
    assert "operations" not in plain["run"] and "operations" not in plain["documents"][0]
