"""
What produced a run: the model files, the runtimes and the machine's GPU (audit D8 + L5).

For biology researchers: two runs of the same Prajnya release can still
differ if a model file, its quantisation, the llama.cpp build or a library
version changed. Without a record of those, two output files cannot be told
apart and a number cannot be traced back to what measured it. This collects
that record once per process; it is written into every output file as
`document_info.provenance` (contract 1.6).

Only FILE NAMES are recorded, never full paths (an output file is meant to
be shareable, audit L1). Every part is best-effort: a missing `nvidia-smi`,
a llama-server that is not running, or an unreadable config gives `null` for
that part and never fails a run.

Contract 1.7 (v6.10.0, audit 2.4) adds two parts:
    source         the Prajnya git commit the code came from, and whether
                   tracked files were changed from it ("dirty"); null for a
                   copy that is not a git checkout (a downloaded zip);
    config_sha256  one hash of the effective configuration: every config
                   file as PARSED (so comments and line endings do not
                   count), model paths reduced to file names (so two
                   machines with the same settings agree), `${VAR}` left
                   unexpanded (so no key or secret is ever hashed), plus
                   the run's own overrides (`--citations`, `--chunk-size`,
                   pages, backend). Same hash = same settings.

Contract 1.8 (v6.12.0, `eval/provenance_rest/GATE.md`) adds:
    run_id         the run's identifier (`RunRequest.run_id`), shared by
                   every document of one run and by its batch summary;
    per model role `request_parameters` (what Prajnya sends with each
                   request, from the profile), `server_settings` (the
                   role's model.ini preset: sampling and runtime keys, as
                   written), `title_page_shots` on the title page's role,
                   `mmproj`, and for each model file the `sha256` and
                   `source` (repo@revision) Hugging Face publishes, read
                   from `models/manifest.yaml`, never computed here, plus
                   `size_matches` (the local file's size against the
                   published one: a cheap check, not a proof);
    not_recorded   {part: reason} for every part that is null or absent:
                   `unavailable` (tried, could not read), `not_applicable`
                   (does not exist for this run), `omitted` (left out on
                   purpose: `paths`, always).
"""
from __future__ import annotations

import configparser
import hashlib
import json
import logging
import platform
import re
import subprocess
import urllib.request
from functools import lru_cache
from importlib.metadata import PackageNotFoundError, version
from pathlib import Path, PureWindowsPath
from typing import Any, Dict, List, Optional, Tuple

LOG = logging.getLogger(__name__)

#: The libraries whose version changes what Prajnya reads from a PDF.
PACKAGES = ("pypdfium2", "onnxruntime", "numpy", "Pillow", "opencv-python-headless")

#: The roles whose model reads or judges the document (profile_registry).
MODEL_ROLES = ("default", "title_detection", "extraction", "understanding", "figure_escalation")

#: How long the optional probes may take before they give up.
SERVER_TIMEOUT_SECONDS = 0.5
GIT_TIMEOUT_SECONDS = 5.0

#: Kept beside the live config as the reset copy; never read by a run.
FACTORY_DEFAULTS = "factory_defaults"
GPU_TIMEOUT_SECONDS = 5.0

#: The model.ini keys recorded as a role's `server_settings`: the ones that
#: change what is read (sampling) or how fast and in how much memory (T36,
#: T40). Paths (`model`, `mmproj`) are never copied.
SERVER_SETTING_KEYS = ("temp", "top-p", "top-k", "min-p", "repeat-penalty", "seed",
                       "ctx-size", "batch-size", "ubatch-size", "parallel", "cache-ram",
                       "cache-type-k", "cache-type-v", "flash-attn")

#: Where each model file comes from (tools/update_model_manifest.py fills it).
MANIFEST_NAME = "manifest.yaml"

#: Why a part of the record is null or absent (`not_recorded`, a closed list).
UNAVAILABLE = "unavailable"
NOT_APPLICABLE = "not_applicable"
OMITTED = "omitted"

#: Left out of every record on purpose: full paths (an output file is meant
#: to be shareable, audit L1). Model hashes are not here: they are recorded,
#: from the manifest, and never computed.
ALWAYS_OMITTED = {"paths": OMITTED}

_QUANTISATION = re.compile(r"(?i)(?<![A-Za-z0-9])((?:IQ|Q)\d(?:_[A-Z0-9]+)*|BF16|F16|F32)(?=[.\-_]|$)")


def run_provenance(config_root: Path | str,
                   overrides: Optional[Dict[str, Any]] = None,
                   run_id: Optional[str] = None) -> Dict[str, Any]:
    """
    The provenance record for runs made with the config tree at `config_root`.

    Cached per process and config tree: the record describes the run, not
    the document, and probing a GPU or a server per document would cost time
    for nothing.

    Args:
        config_root: the config directory the run uses (holds
            `research_article_strategy.yaml` and `vlm_profiles/`).
        overrides: the run's one-run settings that change what is read
            (`RunRequest.config_overrides()`); part of `config_sha256`.
        run_id: the run's identifier (`RunRequest.run_id`); None when the
            caller has none (listed as unavailable).

    Returns:
        `{"run_id", "python", "os", "packages", "pdfium", "layout_model",
        "models", "llama_server", "gpu", "source", "config_sha256",
        "not_recorded"}`; a part that could not be read is None, and
        `not_recorded` says why.
    """
    root = str(Path(config_root).resolve())
    cached = _cached_provenance(root)
    record: Dict[str, Any] = {"run_id": run_id}
    record.update({key: value for key, value in cached.items() if key != "not_recorded"})
    record["config_sha256"] = _safely(
        lambda: effective_config_hash(_cached_config_digest(root), overrides or {}))
    reasons = dict(cached["not_recorded"])
    for key in ("run_id", "config_sha256"):
        if record[key] is None:
            reasons[key] = UNAVAILABLE
    reasons.update(ALWAYS_OMITTED)
    record["not_recorded"] = dict(sorted(reasons.items()))
    return record


@lru_cache(maxsize=4)
def _cached_provenance(config_root: str) -> Dict[str, Any]:
    root = Path(config_root)
    strategy = _safely(lambda: load_strategy(root), {})
    models = _safely(lambda: model_records_and_reasons(root, strategy))
    record = {
        "python": platform.python_version(),
        "os": f"{platform.system()} {platform.version()}",
        "packages": package_versions(),
        "pdfium": _safely(pdfium_build),
        "layout_model": _safely(lambda: layout_model_record(root, strategy)),
        "models": models[0] if models else [],
        "llama_server": _safely(lambda: llama_server_record(strategy)),
        "gpu": _safely(gpu_record),
        "source": _safely(source_record),
    }
    record["not_recorded"] = not_recorded_reasons(root, record, strategy,
                                                  models[1] if models else {"models": UNAVAILABLE})
    return record


@lru_cache(maxsize=4)
def _cached_config_digest(config_root: str) -> Dict[str, Any]:
    """The parsed config tree, read once per process (see `config_tree_digest`)."""
    return config_tree_digest(Path(config_root))


# --- helpers (after the main function, per CLAUDE.md) -----------------------

def package_versions() -> Dict[str, Optional[str]]:
    """{package: installed version or None}."""
    found: Dict[str, Optional[str]] = {}
    for name in PACKAGES:
        try:
            found[name] = version(name)
        except PackageNotFoundError:
            found[name] = None
    return found


def pdfium_build() -> Optional[str]:
    """The PDFium build pypdfium2 bundles ("159.0.8149.0@sourcebuild-...")."""
    import pypdfium2
    info = getattr(pypdfium2, "PDFIUM_INFO", None)
    return str(info) if info is not None else None


def layout_model_record(config_root: Path,
                        strategy: Dict[str, Any]) -> Optional[Dict[str, Any]]:
    """The CPU layout model's file name and size in bytes, as the config names it.

    The size, not a hash: every document runs in its own worker process, and
    hashing the model took 1.2 s each time. Different builds of a model file
    differ in size.

    Which file that is comes from the `layout_detector` role's layout profile
    (`config/layout_profiles/`), never from a constant in `src/`.
    """
    path = layout_model_file(config_root, strategy)
    if path is None or not path.is_file():
        return None
    return {"file": path.name, "bytes": path.stat().st_size, **published_file(path)}


def layout_model_file(config_root: Path, strategy: Dict[str, Any]) -> Optional[Path]:
    """The layout model's file, named by the config's layout profile; None when the role names no layout profile.

    None also covers a role holding a VLM grounding profile: that model runs on
    the GPU through llama-server and has no layout file of its own.
    """
    from .config.loader import ConfigLoader
    role = (strategy.get("profile_registry") or {}).get("layout_detector")
    loader = ConfigLoader(config_root)
    if not isinstance(role, str) or role not in loader.layout_profile_names():
        return None
    model_file = (loader.layout_profile(role) or {}).get("model_file")
    return local_path(str(model_file)) if model_file else None


def model_records(config_root: Path, strategy: Dict[str, Any]) -> List[Dict[str, Any]]:
    """One record per model role (see `model_records_and_reasons`)."""
    return model_records_and_reasons(config_root, strategy)[0]


def model_records_and_reasons(config_root: Path, strategy: Dict[str, Any]) -> Tuple[
        List[Dict[str, Any]], Dict[str, str]]:
    """
    One record per model role, and why any part of one is missing.

    A record: the model id; what Prajnya sends with each request
    (`request_parameters`); for a local model its file, quantisation,
    `mmproj`, published hash and `server_settings`; on the title page's
    role, each shot's own settings (`title_page_shots`).
    """
    registry = strategy.get("profile_registry") or {}
    presets = read_model_presets(config_root, strategy)
    title_role = title_page_role(strategy)
    records: List[Dict[str, Any]] = []
    reasons: Dict[str, str] = {}
    for role in MODEL_ROLES:
        profile = registry.get(role)
        if not isinstance(profile, str):
            continue
        profile_data = _safely(lambda: read_profile(config_root, profile))
        model_name = (profile_data or {}).get("model_name") or profile
        record: Dict[str, Any] = {"role": role, "model": model_name,
                                  "request_parameters": _safely(lambda: request_parameters(profile_data))}
        cloud = str((profile_data or {}).get("model_type") or "").startswith("cloud")
        if not cloud:
            record.update(local_model_parts(presets.get(model_name) or {}))
        if role == title_role:
            record["title_page_shots"] = _safely(lambda: title_page_shots(profile_data))
        records.append(record)
        reasons.update(role_reasons(f"models.{role}", record, cloud))
    return records, reasons


def local_model_parts(preset: Dict[str, str]) -> Dict[str, Any]:
    """File, quantisation, published hash, `mmproj` and `server_settings` of one model.ini preset."""
    parts: Dict[str, Any] = {}
    if preset.get("model"):
        file_name = PureWindowsPath(preset["model"]).name
        parts.update({"file": file_name, "quantisation": quantisation_of(file_name),
                      **published_file(local_path(preset["model"]))})
    if preset.get("mmproj"):
        parts["mmproj"] = {"file": PureWindowsPath(preset["mmproj"]).name,
                           **published_file(local_path(preset["mmproj"]))}
    if preset:
        parts["server_settings"] = {key: preset[key] for key in SERVER_SETTING_KEYS if key in preset}
    return parts


def profile_model_name(config_root: Path, profile: str) -> Optional[str]:
    """`model_name` of `vlm_profiles/<profile>.yaml`, or None."""
    import yaml
    path = config_root / "vlm_profiles" / f"{profile}.yaml"
    if not path.is_file():
        return None
    data = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
    return data.get("model_name")


def read_model_presets(config_root: Path, strategy: Dict[str, Any]) -> Dict[str, Dict[str, str]]:
    """The sections of llama-server's `model.ini`, as {model id: {key: value}}."""
    server = ((strategy.get("vlm_provider") or {}).get("local_server") or {})
    named = server.get("model_profiles")
    candidates = [config_root.parent / named] if named else []
    candidates.append(config_root / "vlm_profiles" / "model.ini")
    path = next((p for p in candidates if p.is_file()), None)
    if path is None:
        return {}
    parser = configparser.ConfigParser(strict=False, inline_comment_prefixes=(";", "#"),
                                       interpolation=None)
    parser.read(path, encoding="utf-8")
    return {section: dict(parser[section]) for section in parser.sections()}


def quantisation_of(file_name: str) -> Optional[str]:
    """"olmOCR-2-7B-1025.Q5_K_M.gguf" -> "Q5_K_M"; None when the name does not say."""
    stem = file_name[:-len(".gguf")] if file_name.lower().endswith(".gguf") else file_name
    found = _QUANTISATION.findall(stem)
    return found[-1].upper() if found else None


def llama_server_record(strategy: Dict[str, Any]) -> Optional[Dict[str, Any]]:
    """llama-server's build, from its `/props`; None when it does not answer."""
    server = ((strategy.get("vlm_provider") or {}).get("local_server") or {})
    if not server.get("enabled"):
        return None
    from ..llm.providers.local_address import prefer_ipv4_loopback
    url = prefer_ipv4_loopback(
        f"http://{server.get('host', 'localhost')}:{server.get('port', 9931)}/props")
    with urllib.request.urlopen(url, timeout=SERVER_TIMEOUT_SECONDS) as response:
        props = json.loads(response.read().decode("utf-8"))
    return {"build": props.get("build_info")}


def gpu_record() -> Optional[Dict[str, Optional[str]]]:
    """The GPU's name, driver and CUDA version, from `nvidia-smi`; None without one."""
    query = subprocess.run(["nvidia-smi", "--query-gpu=name,driver_version", "--format=csv,noheader"],
                           capture_output=True, text=True, timeout=GPU_TIMEOUT_SECONDS)
    if query.returncode != 0 or not query.stdout.strip():
        return None
    name, _, driver = query.stdout.strip().splitlines()[0].partition(",")
    banner = subprocess.run(["nvidia-smi"], capture_output=True, text=True, timeout=GPU_TIMEOUT_SECONDS)
    cuda = re.search(r"CUDA (?:UMD )?Version:\s*([\d.]+)", banner.stdout or "")
    return {"name": name.strip(), "driver": driver.strip(), "cuda": cuda.group(1) if cuda else None}


def source_record() -> Optional[Dict[str, Any]]:
    """The git commit of this checkout and whether tracked files differ from it.

    None when the code is not a git checkout or git is not installed.
    """
    from .paths import REPO_ROOT
    head = _git(REPO_ROOT, "rev-parse", "HEAD")
    if head is None:
        return None
    changed = _git(REPO_ROOT, "status", "--porcelain", "--untracked-files=no")
    return {"commit": head, "dirty": bool(changed) if changed is not None else None}


def _git(repo: Path, *arguments: str) -> Optional[str]:
    """One git command's output, stripped; None when it fails."""
    result = subprocess.run(["git", "-C", str(repo), *arguments], capture_output=True,
                            text=True, timeout=GIT_TIMEOUT_SECONDS)
    return result.stdout.strip() if result.returncode == 0 else None


def config_tree_digest(config_root: Path) -> Dict[str, Any]:
    """
    {relative path: parsed content} for every YAML and INI file of the config tree.

    YAML is parsed (comments and layout do not count) with `${VAR}` left as
    written; an INI value that is a path keeps only its file name. The
    factory-default copy is left out: a run never reads it.
    """
    import yaml
    digest: Dict[str, Any] = {}
    for path in sorted(config_root.rglob("*")):
        relative = path.relative_to(config_root).as_posix()
        if not path.is_file() or relative.split("/")[0] == FACTORY_DEFAULTS:
            continue
        suffix = path.suffix.lower()
        if suffix in (".yaml", ".yml"):
            digest[relative] = yaml.safe_load(path.read_text(encoding="utf-8"))
        elif suffix == ".ini":
            digest[relative] = _ini_without_paths(path)
    return digest


def _ini_without_paths(path: Path) -> Dict[str, Dict[str, str]]:
    """An INI file's sections, each path-like value reduced to its file name."""
    parser = configparser.ConfigParser(strict=False, inline_comment_prefixes=(";", "#"),
                                       interpolation=None)
    parser.read(path, encoding="utf-8")
    sections = {}
    for section in parser.sections():
        values = dict(parser[section])
        sections[section] = {key: (PureWindowsPath(value).name if ("/" in value or "\\" in value)
                                   else value) for key, value in values.items()}
    return sections


def effective_config_hash(digest: Dict[str, Any], overrides: Dict[str, Any]) -> str:
    """sha256 of the config digest and the run's overrides, as canonical JSON."""
    canonical = json.dumps({"config": digest, "overrides": overrides}, sort_keys=True,
                           ensure_ascii=False, separators=(",", ":"), default=str)
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


def load_strategy(config_root: Path) -> Dict[str, Any]:
    """The research-article strategy config, references resolved."""
    from .config.loader import ConfigLoader
    return ConfigLoader(config_root).strategy()


def read_profile(config_root: Path, profile: str) -> Optional[Dict[str, Any]]:
    """`vlm_profiles/<profile>.yaml` as written, or None when there is none."""
    import yaml
    path = config_root / "vlm_profiles" / f"{profile}.yaml"
    if not path.is_file():
        return None
    return yaml.safe_load(path.read_text(encoding="utf-8")) or {}


def request_parameters(profile_data: Optional[Dict[str, Any]]) -> Optional[Dict[str, Any]]:
    """What every request to this model carries, resolved exactly as the provider resolves it."""
    if profile_data is None:
        return None
    from ..llm.providers.schemas import ModelProfile
    return ModelProfile(**profile_data).get_api_params()


def title_page_role(strategy: Dict[str, Any]) -> Optional[str]:
    """The role the title page's `profile` names ('@profile_registry.default' -> 'default')."""
    step = ((strategy.get("vlm_provider") or {}).get("title_page") or {})
    reference = str(step.get("profile") or "")
    prefix = "@profile_registry."
    return reference[len(prefix):] if reference.startswith(prefix) else None


def title_page_shots(profile_data: Optional[Dict[str, Any]]) -> Optional[Dict[str, Any]]:
    """Each title-page shot's settings, resolved as the title page resolves them."""
    if profile_data is None:
        return None
    from .strategies.research_article.title_page import SHOT1, SHOT2, shot_parameters
    given = profile_data.get("two_shot_parameters") or {}
    return {shot: shot_parameters(given, shot) for shot in (SHOT1, SHOT2)}


def published_file(path: Optional[Path]) -> Dict[str, Any]:
    """
    {sha256, source, size_matches} for one model file, from the manifest.

    The hash is the one Hugging Face publishes (never computed here);
    `size_matches` compares the local file's size with the published size.
    Each is None when the manifest does not list the file or the file is
    not on this machine.
    """
    if path is None:
        return {"sha256": None, "source": None, "size_matches": None}
    entry = model_manifest().get(path.name)
    if entry is None:
        return {"sha256": None, "source": None, "size_matches": None}
    size = path.stat().st_size if path.is_file() else None
    return {"sha256": entry.get("sha256"),
            "source": f"{entry['repo']}@{entry['revision']}" if entry.get("revision") else entry.get("repo"),
            "size_matches": (size == entry.get("bytes")) if size is not None and entry.get("bytes") else None}


@lru_cache(maxsize=1)
def model_manifest() -> Dict[str, Dict[str, Any]]:
    """`models/manifest.yaml` as {file name: entry}; a file renamed on download is found under both names."""
    import yaml
    from .paths import REPO_ROOT
    path = REPO_ROOT / "models" / MANIFEST_NAME
    if not path.is_file():
        return {}
    entries = (yaml.safe_load(path.read_text(encoding="utf-8")) or {}).get("files") or []
    found: Dict[str, Dict[str, Any]] = {}
    for entry in entries:
        for name in (entry.get("path"), entry.get("file")):
            if name:
                found[PureWindowsPath(name).name] = entry
    return found


def local_path(value: str) -> Path:
    """A model.ini path as a Path: relative paths are relative to the repository."""
    from .paths import REPO_ROOT
    path = Path(value)
    return path if path.is_absolute() else REPO_ROOT / path


def local_model_paths(config_root: Path) -> Dict[str, Path]:
    """{file name: local path} of every model file the config names, and the layout model."""
    strategy = load_strategy(config_root)
    paths: Dict[str, Path] = {}
    layout_model = layout_model_file(config_root, strategy)
    if layout_model is not None:
        paths[layout_model.name] = layout_model
    for preset in read_model_presets(config_root, strategy).values():
        for key in ("model", "mmproj"):
            if preset.get(key):
                paths[PureWindowsPath(preset[key]).name] = local_path(preset[key])
    return paths


def role_reasons(prefix: str, record: Dict[str, Any], cloud: bool) -> Dict[str, str]:
    """Why each missing part of one role's record is missing."""
    reasons: Dict[str, str] = {}
    if record.get("request_parameters") is None:
        reasons[f"{prefix}.request_parameters"] = UNAVAILABLE
    if "title_page_shots" in record and record["title_page_shots"] is None:
        reasons[f"{prefix}.title_page_shots"] = UNAVAILABLE
    if cloud:                             # a hosted model: no file, no server of ours
        for part in ("file", "mmproj", "server_settings"):
            reasons[f"{prefix}.{part}"] = NOT_APPLICABLE
        return reasons
    if "server_settings" not in record:   # no model.ini preset found for it
        for part in ("file", "server_settings"):
            reasons[f"{prefix}.{part}"] = UNAVAILABLE
        return reasons
    if "file" not in record:
        reasons[f"{prefix}.file"] = UNAVAILABLE
    elif record.get("quantisation") is None:
        reasons[f"{prefix}.quantisation"] = NOT_APPLICABLE      # the file name does not say
    if "mmproj" not in record:
        reasons[f"{prefix}.mmproj"] = NOT_APPLICABLE            # a text-only model
    for owner, part in ((record, prefix), (record.get("mmproj"), f"{prefix}.mmproj")):
        if isinstance(owner, dict) and "file" in owner:
            reasons.update(_published_reasons(part, owner))
    return reasons


def not_recorded_reasons(config_root: Path, record: Dict[str, Any],
                         strategy: Dict[str, Any],
                         model_reasons: Dict[str, str]) -> Dict[str, str]:
    """Why each null or absent part of the per-process record is missing."""
    reasons = dict(model_reasons)
    for key in ("pdfium", "gpu", "source"):
        if record.get(key) is None:
            reasons[key] = UNAVAILABLE
    for name, found in (record.get("packages") or {}).items():
        if found is None:
            reasons[f"packages.{name}"] = UNAVAILABLE
    if record.get("layout_model") is None:
        # A role naming a layout profile means a CPU model file was expected:
        # its absence is worth saying. A VLM grounding role has no such file.
        reasons["layout_model"] = (
            UNAVAILABLE if layout_model_file(config_root, strategy) is not None
            else NOT_APPLICABLE)
    else:
        reasons.update(_published_reasons("layout_model", record["layout_model"]))
    if record.get("llama_server") is None:
        enabled = (((strategy.get("vlm_provider") or {}).get("local_server") or {}).get("enabled"))
        reasons["llama_server"] = UNAVAILABLE if enabled else NOT_APPLICABLE
    return reasons


def _published_reasons(prefix: str, owner: Dict[str, Any]) -> Dict[str, str]:
    """A file's missing hash, source or size check: never computed, so unavailable."""
    return {f"{prefix}.{key}": UNAVAILABLE for key in ("sha256", "source", "size_matches")
            if owner.get(key) is None}


def _safely(read, fallback: Any = None) -> Any:
    """Run one probe; anything it raises gives `fallback` (provenance never fails a run)."""
    try:
        return read()
    except Exception as error:  # noqa: BLE001 - a missing GPU or server is normal
        LOG.debug("Provenance probe %s failed: %s", getattr(read, "__name__", read), error)
        return fallback
