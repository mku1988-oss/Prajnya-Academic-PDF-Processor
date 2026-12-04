"""
Provenance, the rest (contract 1.8; gate `eval/provenance_rest/GATE.md`).

For biology researchers: every output file now says which run made it
(`run_id`), what settings each model ran with, which published model file
it was (the sha256 Hugging Face publishes, never computed here), and why
any part of the record is missing.
"""
from __future__ import annotations

import json
import re
from pathlib import Path

import pytest

from src.processing import run_provenance as provenance_module
from src.processing.run_provenance import run_provenance
from src.processing.run_request import RunRequest, new_run_id

RUN_ID = re.compile(r"^\d{8}T\d{6}Z-[0-9a-f]{8}$")

STRATEGY = """\
profile_registry:
  default: reader
  extraction: reader
  understanding: cloud
vlm_provider:
  local_server:
    enabled: true
    host: 127.0.0.1
    port: 9
  title_page:
    profile: '@profile_registry.default'
"""

READER = """\
model_name: "reader-ocr"
model_type: "specialized_ocr"
api_parameters:
  temperature: 0.02
  seed: 3407
  max_tokens: 4096
two_shot_parameters:
  shot1_ocr:
    temperature: 0.1
"""

CLOUD = """\
model_name: "cloud-model"
model_type: "cloud_api_gemini"
api_parameters:
  temperature: 0.0
"""


def config_tree(tmp_path: Path, mmproj: bool = True, model_bytes: int = 10) -> Path:
    """A small config tree: one local model with an mmproj, one cloud model."""
    root = tmp_path / "config"
    (root / "vlm_profiles").mkdir(parents=True)
    weights = tmp_path / "weights"
    weights.mkdir()
    (weights / "Reader-OCR.Q4_K_M.gguf").write_bytes(b"x" * model_bytes)
    (weights / "mmproj-reader.gguf").write_bytes(b"y" * 4)
    (root / "research_article_strategy.yaml").write_text(STRATEGY, encoding="utf-8")
    (root / "vlm_profiles" / "reader.yaml").write_text(READER, encoding="utf-8")
    (root / "vlm_profiles" / "cloud.yaml").write_text(CLOUD, encoding="utf-8")
    ini = (f"[reader-ocr]\nmodel = {(weights / 'Reader-OCR.Q4_K_M.gguf').as_posix()}\n"
           + (f"mmproj = {(weights / 'mmproj-reader.gguf').as_posix()}\n" if mmproj else "")
           + "temp = 0.02\nseed = 3407\nubatch-size = 1024\nhost = 127.0.0.1\n")
    (root / "vlm_profiles" / "model.ini").write_text(ini, encoding="utf-8")
    return root


@pytest.fixture
def manifest(monkeypatch):
    """The published hashes, as tools/update_model_manifest.py would have written them."""
    entries = {
        "Reader-OCR.Q4_K_M.gguf": {"file": "Reader-OCR.Q4_K_M.gguf", "repo": "org/Reader-GGUF",
                                   "revision": "a" * 40, "sha256": "1" * 64, "bytes": 10},
        "mmproj-reader.gguf": {"file": "mmproj-reader.gguf", "repo": "org/Reader-GGUF",
                               "revision": "a" * 40, "sha256": "2" * 64, "bytes": 4},
    }
    monkeypatch.setattr(provenance_module, "model_manifest", lambda: entries)
    monkeypatch.setattr(provenance_module, "gpu_record", lambda: None)
    provenance_module._cached_provenance.cache_clear()
    yield entries
    provenance_module._cached_provenance.cache_clear()


def role(record, name):
    return next(entry for entry in record["models"] if entry["role"] == name)


class TestRunId:
    def test_a_run_id_is_sortable_readable_and_new_each_time(self):
        first, second = new_run_id(), new_run_id()
        assert RUN_ID.match(first) and RUN_ID.match(second) and first != second

    def test_every_document_of_a_run_shares_it_and_a_worker_receives_it(self):
        request = RunRequest(paths=[Path("a.pdf"), Path("b.pdf")])
        assert RUN_ID.match(request.run_id)
        assert RunRequest.from_dict(request.to_dict()).run_id == request.run_id
        assert RunRequest().run_id != request.run_id

    def test_the_record_and_the_batch_summary_carry_it(self, tmp_path):
        from types import SimpleNamespace
        from src.processing.batch import write_batch_summary
        record = run_provenance(tmp_path, run_id="20261202T143005Z-3f9a1c07")
        assert record["run_id"] == "20261202T143005Z-3f9a1c07"
        entry = SimpleNamespace(path=tmp_path / "a.pdf", document_type=None, confidence=None,
                                page_count=1, error=None, decision=None)
        summary = write_batch_summary([entry], {}, tmp_path, 1.0, run_id=record["run_id"])
        assert json.loads(summary.read_text(encoding="utf-8"))["run"]["run_id"] == record["run_id"]

    def test_without_one_it_is_null_and_listed_as_unavailable(self, tmp_path):
        record = run_provenance(tmp_path)
        assert record["run_id"] is None and record["not_recorded"]["run_id"] == "unavailable"


class TestModelSettings:
    def test_request_parameters_are_resolved_as_the_provider_resolves_them(self, tmp_path, manifest):
        record = run_provenance(config_tree(tmp_path))
        assert role(record, "extraction")["request_parameters"] == {
            "temperature": 0.02, "seed": 3407, "max_tokens": 4096}
        assert role(record, "understanding")["request_parameters"] == {"temperature": 0.0}

    def test_server_settings_are_the_preset_keys_as_written_never_a_path(self, tmp_path, manifest):
        reader = role(run_provenance(config_tree(tmp_path)), "extraction")
        assert reader["server_settings"] == {"temp": "0.02", "seed": "3407", "ubatch-size": "1024"}
        assert ":/" not in json.dumps(reader)

    def test_only_the_title_page_role_carries_the_shots(self, tmp_path, manifest):
        from src.processing.strategies.research_article.title_page import SHOT_DEFAULTS
        record = run_provenance(config_tree(tmp_path))
        shots = role(record, "default")["title_page_shots"]
        assert shots["shot1_ocr"] == {**SHOT_DEFAULTS["shot1_ocr"], "temperature": 0.1}
        assert shots["shot2_analysis"] == SHOT_DEFAULTS["shot2_analysis"]
        assert "title_page_shots" not in role(record, "extraction")

    def test_the_title_page_sends_exactly_the_recorded_shot_settings(self):
        """The record and the request come from one function, with the factory's four keys."""
        import inspect
        from src.processing.strategies.research_article.provider_factory import ProviderFactory
        from src.processing.strategies.research_article.title_page import SHOT1, shot_parameters
        taken = set(inspect.signature(ProviderFactory.build_shot).parameters) - {"self", "base_profile_data", "task"}
        assert set(shot_parameters({}, SHOT1)) == taken


class TestPublishedHashes:
    def test_each_file_carries_the_published_hash_and_source(self, tmp_path, manifest):
        reader = role(run_provenance(config_tree(tmp_path)), "extraction")
        assert reader["sha256"] == "1" * 64 and reader["source"] == "org/Reader-GGUF@" + "a" * 40
        assert reader["size_matches"] is True
        assert reader["mmproj"] == {"file": "mmproj-reader.gguf", "sha256": "2" * 64,
                                    "source": "org/Reader-GGUF@" + "a" * 40, "size_matches": True}

    def test_a_file_of_another_size_is_caught(self, tmp_path, manifest):
        reader = role(run_provenance(config_tree(tmp_path, model_bytes=11)), "extraction")
        assert reader["size_matches"] is False and reader["sha256"] == "1" * 64

    def test_a_file_not_in_the_manifest_has_no_hash_and_says_why(self, tmp_path, manifest):
        manifest.pop("Reader-OCR.Q4_K_M.gguf")
        record = run_provenance(config_tree(tmp_path))
        assert role(record, "extraction")["sha256"] is None
        assert record["not_recorded"]["models.extraction.sha256"] == "unavailable"

    def test_a_renamed_download_is_found_by_its_published_name(self, monkeypatch, tmp_path):
        import yaml
        from src.processing import paths
        (tmp_path / "models").mkdir()
        (tmp_path / "models" / "manifest.yaml").write_text(yaml.safe_dump({"files": [
            {"file": "Local-name.gguf", "repo": "org/r", "path": "mmproj-published.gguf",
             "revision": "b" * 40, "sha256": "3" * 64, "bytes": 1}]}), encoding="utf-8")
        monkeypatch.setattr(paths, "REPO_ROOT", tmp_path)
        provenance_module.model_manifest.cache_clear()
        try:
            found = provenance_module.model_manifest()
        finally:
            provenance_module.model_manifest.cache_clear()
        assert found["Local-name.gguf"]["sha256"] == found["mmproj-published.gguf"]["sha256"]

    def test_the_shipped_manifest_lists_every_production_model_file(self):
        """P3b, first half: every file the live config names has a published hash."""
        provenance_module.model_manifest.cache_clear()
        listed = provenance_module.model_manifest()
        config = Path(__file__).resolve().parent.parent / "config"
        strategy = provenance_module.load_strategy(config)
        records = provenance_module.model_records(config, strategy)
        names = {r["file"] for r in records if "file" in r} | {
            r["mmproj"]["file"] for r in records if "mmproj" in r} | {"pp-doclayoutv3.onnx"}
        for name in names:
            assert re.fullmatch(r"[0-9a-f]{64}", listed[name]["sha256"]), name


class TestNotRecorded:
    def test_paths_are_always_listed_as_omitted(self, tmp_path):
        assert run_provenance(tmp_path)["not_recorded"]["paths"] == "omitted"

    def test_a_server_that_does_not_answer_is_unavailable(self, tmp_path, manifest):
        record = run_provenance(config_tree(tmp_path))      # port 9: nothing listens
        assert record["llama_server"] is None
        assert record["not_recorded"]["llama_server"] == "unavailable"

    def test_a_disabled_server_is_not_applicable(self, tmp_path, manifest):
        root = config_tree(tmp_path)
        strategy = root / "research_article_strategy.yaml"
        strategy.write_text(strategy.read_text(encoding="utf-8").replace("enabled: true", "enabled: false"),
                            encoding="utf-8")
        assert run_provenance(root)["not_recorded"]["llama_server"] == "not_applicable"

    def test_a_cloud_role_has_no_file_or_server_settings_and_says_so(self, tmp_path, manifest):
        record = run_provenance(config_tree(tmp_path))
        cloud = role(record, "understanding")
        assert "file" not in cloud and "server_settings" not in cloud
        reasons = record["not_recorded"]
        assert {reasons[f"models.understanding.{part}"] for part in ("file", "mmproj", "server_settings")} \
            == {"not_applicable"}

    def test_a_text_only_model_has_no_mmproj_and_a_plain_file_name_no_quantisation(
            self, tmp_path, manifest):
        root = config_tree(tmp_path, mmproj=False)
        ini = root / "vlm_profiles" / "model.ini"
        ini.write_text(ini.read_text(encoding="utf-8").replace("Reader-OCR.Q4_K_M.gguf", "reader.gguf"),
                       encoding="utf-8")
        (tmp_path / "weights" / "reader.gguf").write_bytes(b"x")
        reasons = run_provenance(root)["not_recorded"]
        assert reasons["models.extraction.mmproj"] == "not_applicable"
        assert reasons["models.extraction.quantisation"] == "not_applicable"

    def test_no_preset_means_file_and_settings_are_unavailable(self, tmp_path, manifest):
        root = config_tree(tmp_path)
        (root / "vlm_profiles" / "model.ini").write_text("[other]\nmodel = x.gguf\n", encoding="utf-8")
        reasons = run_provenance(root)["not_recorded"]
        assert reasons["models.extraction.file"] == "unavailable"
        assert reasons["models.extraction.server_settings"] == "unavailable"

    def test_outside_git_and_without_a_gpu_they_are_unavailable(self, tmp_path, manifest, monkeypatch):
        monkeypatch.setattr(provenance_module, "_git", lambda repo, *arguments: None)
        reasons = run_provenance(config_tree(tmp_path))["not_recorded"]
        assert reasons["source"] == "unavailable" and reasons["gpu"] == "unavailable"

    def test_a_probe_that_raises_is_unavailable(self, tmp_path, manifest, monkeypatch):
        def broken():
            raise RuntimeError("pypdfium2 is broken")
        monkeypatch.setattr(provenance_module, "pdfium_build", broken)
        assert run_provenance(config_tree(tmp_path))["not_recorded"]["pdfium"] == "unavailable"

    def test_nothing_with_a_value_is_listed(self, tmp_path, manifest):
        record = run_provenance(config_tree(tmp_path))
        for part in record["not_recorded"]:
            if part == "paths":
                continue
            assert _value_at(record, part) is None, part


def _value_at(record, dotted):
    """The value at 'models.extraction.sha256' (None when null or absent)."""
    head, *rest = dotted.split(".")
    value = record.get(head)
    if head == "models" and rest:
        value = next((entry for entry in value if entry["role"] == rest[0]), None)
        rest = rest[1:]
    for key in rest:
        value = value.get(key) if isinstance(value, dict) else None
    return value
