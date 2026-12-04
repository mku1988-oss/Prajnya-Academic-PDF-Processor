#!/usr/bin/env python3
"""
Supply chain (v6.12.0, eval/supply_chain/GATE.md): the lock, the SBOM, the
model manifest and what a release ships stay true to one another.

For biology researchers: `requirements.lock` lists every package of a clean
install with its exact version and file hashes; `sbom.cdx.json` lists the
same packages plus the model files, with licences. Both are GENERATED
(`tools/make_lockfile.py`, `tools/make_sbom.py`). These tests fail the
moment a pin in requirements.txt changes and the two machine files are not
regenerated, or the environment drifts from the lock.
"""
from __future__ import annotations

import json
import platform
import re
import sys
from importlib import metadata
from pathlib import Path

import pytest
import yaml

REPO = Path(__file__).resolve().parents[1]
LOCK = REPO / "requirements.lock"
SBOM = REPO / "sbom.cdx.json"
MANIFEST = REPO / "models" / "manifest.yaml"
REQUIREMENT_FILES = (REPO / "requirements.txt", REPO / "benchmark" / "requirements.txt")
#: Installer tools a venv brings with it; never part of the lock.
INSTALLER_TOOLS = {"pip", "setuptools", "wheel"}


def canonical(name: str) -> str:
    return re.sub(r"[-_.]+", "-", name).lower()


def locked() -> dict:
    """{canonical name: (version, [sha256])} from requirements.lock."""
    packages, current = {}, None
    for line in LOCK.read_text(encoding="utf-8").splitlines():
        start = re.match(r"^([A-Za-z0-9_.\-]+)==([^\s\\]+)", line)
        if start:
            current = canonical(start.group(1))
            packages[current] = (start.group(2), [])
        digest = re.search(r"--hash=sha256:([0-9a-f]{64})", line)
        if digest and current:
            packages[current][1].append(digest.group(1))
    return packages


def pinned() -> dict:
    """{canonical name: version} from the human requirement files."""
    found = {}
    for path in REQUIREMENT_FILES:
        for line in path.read_text(encoding="utf-8").splitlines():
            match = re.match(r"^\s*([A-Za-z0-9_.\-]+)==([^\s#]+)", line)
            if match:
                found[canonical(match.group(1))] = match.group(2)
    return found


class TestTheLock:
    def test_every_pin_is_in_the_lock_at_the_same_version(self):
        lock = locked()
        assert {name: lock.get(name, ("missing",))[0] for name in pinned()} == pinned()

    def test_every_locked_package_has_a_hash(self):
        assert [name for name, (_, hashes) in locked().items() if not hashes] == []

    @pytest.mark.skipif(platform.system() != "Windows" or sys.version_info[:2] != (3, 14),
                        reason="the lock is made for Windows and Python 3.14")
    def test_this_environment_is_exactly_the_lock(self):
        installed = {canonical(d.metadata["Name"]): d.version for d in metadata.distributions()}
        lock = {name: version for name, (version, _) in locked().items()}
        wrong = {n: (v, installed.get(n)) for n, v in lock.items() if installed.get(n) != v}
        extra = sorted(set(installed) - set(lock) - INSTALLER_TOOLS)
        assert wrong == {}, "installed differs from requirements.lock: reinstall from it"
        assert extra == [], "installed but not in requirements.lock (regenerate or remove)"


class TestTheSbom:
    def sbom(self):
        return json.loads(SBOM.read_text(encoding="utf-8"))

    def test_it_lists_every_locked_package_at_its_version(self):
        listed = {(c["name"], c["version"]) for c in self.sbom()["components"]
                  if c["type"] == "library"}
        assert listed == {(name, version) for name, (version, _) in locked().items()}

    def test_it_lists_every_model_file_with_its_published_hash(self):
        files = yaml.safe_load(MANIFEST.read_text(encoding="utf-8"))["files"]
        models = {c["name"]: c["hashes"][0]["content"] for c in self.sbom()["components"]
                  if c["type"] == "machine-learning-model"}
        assert models == {f["file"]: f["sha256"] for f in files}

    def test_every_component_has_a_licence(self):
        assert [c["name"] for c in self.sbom()["components"] if not c.get("licenses")] == []

    def test_it_is_cyclonedx_1_6(self):
        bom = self.sbom()
        assert (bom["bomFormat"], bom["specVersion"]) == ("CycloneDX", "1.6")


class TestTheModelManifest:
    def test_every_file_has_source_hash_size_licence_and_url(self):
        for entry in yaml.safe_load(MANIFEST.read_text(encoding="utf-8"))["files"]:
            for key in ("repo", "revision", "sha256", "bytes", "model_licence", "url"):
                assert entry.get(key), f"{entry['file']}: no {key}"
            assert entry["url"].startswith(f"https://huggingface.co/{entry['repo']}/resolve/"
                                           f"{entry['revision']}/")


class TestReleasesCarryThem:
    def test_the_three_files_ship(self):
        # tools/ (the deploy tooling) stays in the Lab; in a release this test
        # has nothing to ask and skips (the three files are simply present).
        deployment = pytest.importorskip("tools.deployment")
        selected = set(deployment.select_files(deployment.REPO_ROOT,
                                               deployment.load_deployment_config()))
        assert {"requirements.lock", "sbom.cdx.json", "SECURITY_REVIEW.md"} <= selected
