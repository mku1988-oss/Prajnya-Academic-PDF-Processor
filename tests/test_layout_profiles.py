#!/usr/bin/env python3
"""
The CPU layout model is configuration, not code.

For biology researchers: which layout detector finds the figures and tables on
a page — and at what confidence a box is kept — used to be a file name written
in `src/`, so moving from one model release to the next meant editing Python.
It now names a layout profile in `config/layout_profiles/`, the same way every
other model is named, and switching between two releases is a one-line edit of
`profile_registry.layout_detector`.

These tests never load a model: the detector class is replaced where it is
constructed, so the suite runs on a machine with no ONNX weights and no
onnxruntime session. What they check is the wiring — that the profile the
config names is the profile that reaches the detector, with its own file and its
own settings.
"""

from __future__ import annotations

from pathlib import Path

import pytest

import logging

from src.processing.config.loader import ConfigLoader
from src.processing.strategies.research_article import body_pipeline as bp
from src.processing.strategies.research_article.provider_factory import ProviderFactory

CONFIG_ROOT = Path(__file__).resolve().parents[1] / "config"
FACTORY_ROOT = CONFIG_ROOT / "factory_defaults"

#: What every layout profile must state, and the values the shipped profiles use.
PROFILE_KEYS = ("runtime", "model_file", "score_threshold", "group_panels", "merge_tables")


@pytest.fixture
def loader() -> ConfigLoader:
    return ConfigLoader(CONFIG_ROOT)


def _strategy_with(role_value: str) -> dict:
    """The shipped strategy with `layout_detector` set to `role_value`."""
    strategy = ConfigLoader(CONFIG_ROOT).strategy()
    strategy["profile_registry"]["layout_detector"] = role_value
    return strategy


def _factory(strategy: dict, root: Path = CONFIG_ROOT) -> ProviderFactory:
    """A provider factory over `root`, which is all `_build_layout_detector` needs."""
    return ProviderFactory(ConfigLoader(root), strategy)


def _build(strategy: dict, root: Path = CONFIG_ROOT):
    """Build the layout detector the strategy's `layout_detector` role names."""
    return bp.BodyPipeline._build_layout_detector(
        strategy, _factory(strategy, root), "raw_ocr_extraction",
        logging.getLogger("test_layout_profiles"))


class RecordingDetector:
    """Stands in for `OnnxLayoutDetector`: records how it was built, loads nothing."""

    built: list = []

    def __init__(self, model_path, score_threshold=None, group_panels=None,
                 merge_tables=None):
        type(self).built.append({"model_path": model_path,
                                 "score_threshold": score_threshold,
                                 "group_panels": group_panels,
                                 "merge_tables": merge_tables})

    @classmethod
    def forget(cls) -> None:
        cls.built = []


@pytest.fixture
def detector(monkeypatch):
    """Patch the detector class where it is imported from, and reset its log."""
    RecordingDetector.forget()
    monkeypatch.setattr("src.processing.layout.onnx_detector.OnnxLayoutDetector",
                        RecordingDetector)
    yield RecordingDetector
    RecordingDetector.forget()


class TestTheShippedProfiles:
    def test_both_shipped_profiles_load_and_carry_every_key(self, loader):
        for name in ("pp-doclayoutv3", "pp-doclayoutv4"):
            profile = loader.layout_profile(name)
            assert profile["runtime"] == "onnx_cpu"
            assert all(key in profile for key in PROFILE_KEYS), name

    def test_the_shipped_strategy_names_the_default_layout_profile(self, loader):
        assert loader.strategy()["profile_registry"]["layout_detector"] == "pp-doclayoutv4"

    def test_the_loader_lists_what_is_available(self, loader):
        assert loader.layout_profile_names() == ["pp-doclayoutv3", "pp-doclayoutv4"]

    def test_a_missing_profile_folder_lists_nothing(self, tmp_path):
        assert ConfigLoader(tmp_path).layout_profile_names() == []

    def test_the_factory_defaults_carry_the_same_profiles(self):
        """'Restore Defaults' must write back what runs today (test_factory_defaults)."""
        for name in ("pp-doclayoutv3", "pp-doclayoutv4"):
            assert (FACTORY_ROOT / "layout_profiles" / f"{name}.yaml").read_bytes() == \
                   (CONFIG_ROOT / "layout_profiles" / f"{name}.yaml").read_bytes()


class TestBuildingTheDetector:
    def test_the_default_profile_reaches_the_detector_with_its_own_settings(
            self, detector):
        """The profile's file AND its three settings, not constructor defaults."""
        profile = ConfigLoader(CONFIG_ROOT).layout_profile("pp-doclayoutv4")
        strategy = _strategy_with("pp-doclayoutv4")

        body, extra = _build(strategy)

        assert extra == []            # the CPU detector needs no resident model
        assert len(detector.built) == 1
        built = detector.built[0]
        # A relative model_file is anchored to the repository (see the anchoring
        # test in test_output_anchoring.py for why).
        assert built["model_path"] == bp.REPO_ROOT / profile["model_file"]
        assert built["score_threshold"] == profile["score_threshold"]
        assert built["group_panels"] == profile["group_panels"]
        assert built["merge_tables"] == profile["merge_tables"]

    def test_switching_the_strategy_switches_the_model_file(self, detector):
        """One line of YAML is the whole change: V4 -> V3."""
        profile = ConfigLoader(CONFIG_ROOT).layout_profile("pp-doclayoutv3")
        strategy = _strategy_with("pp-doclayoutv3")

        _build(strategy)

        assert detector.built[0]["model_path"] == bp.REPO_ROOT / profile["model_file"]
        assert detector.built[0]["model_path"] != (bp.REPO_ROOT / "models/layout/"
                                                   "pp-doclayoutv4.onnx")

    def test_a_relative_model_file_is_resolved_against_the_repository(
            self, detector, tmp_path, monkeypatch):
        """A run started from another folder must still find its own model."""
        elsewhere = tmp_path / "elsewhere"
        elsewhere.mkdir()
        (elsewhere / "layout_profiles").mkdir()
        (elsewhere / "layout_profiles" / "local.yaml").write_text(
            "runtime: onnx_cpu\nmodel_file: models/layout/local.onnx\n"
            "score_threshold: 0.4\ngroup_panels: true\nmerge_tables: true\n",
            encoding="utf-8")
        fake_root = tmp_path / "repo"
        fake_root.mkdir()
        monkeypatch.setattr(bp, "REPO_ROOT", fake_root)
        strategy = _strategy_with("local")

        _build(strategy, root=elsewhere)

        assert detector.built[0]["model_path"] == fake_root / "models" / "layout" / "local.onnx"

    def test_an_absolute_model_file_is_used_as_written(self, detector, tmp_path):
        elsewhere = tmp_path / "config"
        (elsewhere / "layout_profiles").mkdir(parents=True)
        (elsewhere / "layout_profiles" / "absolute.yaml").write_text(
            f"runtime: onnx_cpu\nmodel_file: {tmp_path / 'given' / 'layout.onnx'}\n"
            "score_threshold: 0.5\ngroup_panels: true\nmerge_tables: true\n",
            encoding="utf-8")
        strategy = _strategy_with("absolute")

        _build(strategy, root=elsewhere)

        assert detector.built[0]["model_path"] == tmp_path / "given" / "layout.onnx"


class TestRefusals:
    def test_the_retired_onnx_literal_is_rejected_and_names_an_alternative(self, detector):
        """The old value must fail loudly, pointing at the profile that replaced it."""
        strategy = _strategy_with("onnx")

        with pytest.raises(ValueError) as failure:
            _build(strategy)

        message = str(failure.value)
        assert "layout_detector: 'onnx'" in message
        assert "pp-doclayoutv4" in message       # the available profiles are listed

    def test_an_unknown_runtime_is_rejected(self, detector, tmp_path):
        elsewhere = tmp_path / "config"
        (elsewhere / "layout_profiles").mkdir(parents=True)
        (elsewhere / "layout_profiles" / "gpu.yaml").write_text(
            "runtime: onnx_gpu\nmodel_file: models/layout/layout.onnx\n"
            "score_threshold: 0.5\ngroup_panels: true\nmerge_tables: true\n",
            encoding="utf-8")
        strategy = _strategy_with("gpu")

        with pytest.raises(ValueError, match="onnx_gpu"):
            _build(strategy, root=elsewhere)

        assert detector.built == [], "nothing may be constructed for a runtime we cannot run"