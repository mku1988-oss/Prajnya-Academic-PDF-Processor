"""The benchmark's speed check: a slowed-down PC must not start a timed run."""
import json

import pytest

from benchmark.runners import run_tools


@pytest.fixture
def run_dir(tmp_path, monkeypatch):
    """A run folder, with a stand-in layout model."""
    (tmp_path / "models" / "layout").mkdir(parents=True)
    (tmp_path / "models" / "layout" / "m.onnx").write_bytes(b"x")
    monkeypatch.setattr(run_tools, "PRAJNYA_ROOT", tmp_path)
    return tmp_path


def fake_check(printed):
    def run(command, cwd, env, log_path, timeout):
        log_path.write_text(printed, encoding="utf-8")
        return 0
    return run


@pytest.mark.parametrize("printed, normal, verdict", [
    ("0.38\n", True, "ok"), ("4.03\n", False, "SLOW"),
    ("Traceback: no model", True, "not measured"), ("", True, "not measured")])
def test_verdict_is_logged(run_dir, monkeypatch, printed, normal, verdict):
    monkeypatch.setattr(run_tools, "run_process", fake_check(printed))
    assert run_tools.speed_is_normal(run_dir, "start") is normal
    line = json.loads((run_dir / "timings.jsonl").read_text(encoding="utf-8"))
    assert line["verdict"] == verdict and line["when"] == "start"


def test_slow_pc_starts_no_tool(run_dir, monkeypatch):
    started = []
    monkeypatch.setattr(run_tools, "OUTPUTS", run_dir)
    monkeypatch.setattr(run_tools, "load_papers", lambda *a: [])
    monkeypatch.setattr(run_tools, "keep_full_speed", lambda d: None)
    monkeypatch.setattr(run_tools, "run_process", fake_check("4.0"))
    monkeypatch.setattr(run_tools, "run_batch", lambda *a: started.append(a))
    monkeypatch.setattr("sys.argv", ["run_tools.py", "--batch", "--tools", "prajnya",
                                     "--prajnya-root", str(run_dir)])
    assert run_tools.main() == 4
    assert started == []
