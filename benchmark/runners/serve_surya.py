#!/usr/bin/env python
"""
Start the llama-server Marker's OCR library (Surya) needs, as Surya would.

For biology researchers: Marker reads tables, maths and hard pages with a
vision model served by llama-server, which Surya normally starts itself.
Surya 0.24.0 and 0.24.1 crash there on Windows (`os.WNOHANG` does not exist;
fix proposed in datalab-to/surya pull request 593, not released on
2026-12-13). Surya can also use a server that is already running
(`SURYA_INFERENCE_URL`). This script starts that server with the command,
model files and settings read from the installed Surya, so nothing about the
reading changes and no tool code is edited (PROTOCOL.md A18).

Run inside Marker's own environment:
    <bench_marker env>/python.exe benchmark/runners/serve_surya.py <port>
"""
from __future__ import annotations

import subprocess
import sys


def main() -> int:
    """Run llama-server in the foreground until it is stopped."""
    return subprocess.call(server_command(int(sys.argv[1])))


# --- helpers (after the main function) ---------------------------------------

def server_command(port: int) -> list[str]:
    """The command of surya/inference/backends/llamacpp.py (0.24.1), `spawn_fn`."""
    from surya.inference.backends.llamacpp import LlamaCppBackend, _download_gguf_files
    from surya.settings import settings
    model_path, mmproj_path = _download_gguf_files()
    parallel = settings.SURYA_INFERENCE_PARALLEL or LlamaCppBackend.DEFAULT_PARALLEL
    ctx_size = (settings.SURYA_INFERENCE_CTX_SIZE
                or max(16384, parallel * settings.SURYA_INFERENCE_CTX_PER_SLOT))
    command = [settings.LLAMA_CPP_BINARY, "-m", str(model_path), "--mmproj", str(mmproj_path),
               "-ngl", str(settings.LLAMA_CPP_NGL), "--host", settings.SURYA_INFERENCE_HOST,
               "--port", str(port), "--parallel", str(parallel), "--ctx-size", str(ctx_size),
               "--alias", settings.SURYA_MODEL_CHECKPOINT, "--jinja"]
    if settings.LLAMA_CPP_NO_MMPROJ_OFFLOAD:
        command.append("--no-mmproj-offload")
    if settings.LLAMA_CPP_SPECIAL:
        command.append("--special")
    return command


if __name__ == "__main__":
    sys.exit(main())
