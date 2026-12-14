# Model weights

Model binaries are **not** tracked in git (see `.gitignore`). Fetch them here.

## Layout detector (required from Stage 2)

**PP-DocLayoutV4** — the official ONNX export, Apache-2.0, 137 MB. The default
since v6.13.0.

```bash
curl -L -o models/layout/pp-doclayoutv4.onnx \
  https://huggingface.co/PaddlePaddle/PP-DocLayoutV4_onnx/resolve/70eac53301e3c064b848e7c9ec89b30a6f8d65ff/inference.onnx
```

Which layout model runs is set in the config, not in the code:
`profile_registry.layout_detector` in `config/research_article_strategy.yaml`
names a layout profile in `config/layout_profiles/` (`pp-doclayoutv4` by
default), and that profile gives the model file and its settings (confidence
cut-off, panel grouping, table joining). The exact revision, size and sha256
are in `models/manifest.yaml`.

### Why V4 (v6.13.0)

Measured against V3 on the benchmark papers (`eval/doclayout_v4/GATE.md`):
503 of 554 key figures found against 449, and 470 kept whole against 420;
a table found on 183 of 188 olmOCR-bench table pages against 176; ~29% less
CPU time per page. V4 sometimes boxes one table in pieces, so the detector
joins them (`merge_table_parts`, gated on 90 unseen papers with no wrong
join: `eval/table_merge/GATE_R2.md`); with that rule V4 keeps 22 false
figure/table boxes on the 90 key papers against V3's 29. Known weakness:
in a book it can call an abbreviation list a table.

V3 still works: the detector reads either model from its outputs. To go
back to it, fetch it as below and set `layout_detector: pp-doclayoutv3` in
the strategy config.

```bash
curl -L -o models/layout/pp-doclayoutv3.onnx \
  https://huggingface.co/alex-dinh/PP-DocLayoutV3-ONNX/resolve/main/PP-DocLayoutV3.onnx
```

### Why V3 and not the planned PP-DocLayout-S

`plan.md` specified **PP-DocLayout-S** (14.5 ms/page). PaddlePaddle publishes it
only in native Paddle inference format — using it would mean either installing
`paddlex`/`paddle2onnx` (the dependency surface the plan explicitly set out to
avoid) or converting it ourselves. **PP-DocLayoutV3 is already exported to ONNX
under Apache-2.0**, so it needs one `curl` and one wheel, which is what the plan
actually wanted.

The cost is speed: measured **~600 ms/page on CPU**, not the 15 ms budgeted —
about 5 s across the 8-page benchmark. That is still ~28x cheaper than the
~17 s/page VLM grounding it replaces, so the 85 s grounding bucket becomes ~5 s
and the Stage 2 target holds. Revisit only if the pre-pass budget gets tight.

**Verified against the parity baseline** (`tests/test_onnx_layout.py`): all 5
known-good figure boxes at IoU 0.90–0.95 (gate is 0.70), correct figure count
per page, and both page-4 tables detected.

> **Do not substitute DocLayout-YOLO.** It is AGPL-3.0 (built on
> Ultralytics/YOLOv10) and is incompatible with this project's
> permissive-licence rule. See `CLAUDE.md`.

## VLM weights (GGUF)

VLM weights are **not tracked in git** (tens of gigabytes) and are loaded by
llama-server via the `config/vlm_profiles/model.ini` presets, not by this
codebase directly.

**Where to put them.** The released `model.ini` names each file by a path
relative to the repository root:

```
models/allenAI/olmOCR-2-7B-1025.Q5_K_M.gguf
models/allenAI/olmOCR-2-7B-1025.mmproj-f16.gguf
models/GLM/GLM-OCR-f16.gguf
models/GLM/GLM-OCR-mmproj-GLM-OCR-Q8_0.gguf
models/Deepseek/deepseek-ocr-q8_0.gguf
models/Deepseek/mmproj-deepseek-ocr-q8_0.gguf
```

So download each pair into `models/<vendor>/` beneath this repository and the
configuration needs no editing. `python run_llama_server.py --check` lists any
file it cannot find, before starting anything.

Keeping the weights elsewhere — a shared store used by several projects, which
is how the development machine is set up — works too: point the `model` and
`mmproj` keys at absolute paths in `model.ini`. Strategy Lab's **Model Presets**
tab edits that file directly.

**Which file, exactly.** `models/manifest.yaml` lists each file's Hugging
Face repository, the name it has there (two files were renamed on
download), and the sha256 and size the repository publishes. Every output
file copies those hashes into its provenance and checks that your local
file's size matches; Prajnya never hashes the weights itself. After adding
or changing a model, add its `file` and `repo` to the manifest and run
`python tools/update_model_manifest.py` (needs network access);
`--check` compares without writing.

| Model | Role | Licence |
|---|---|---|
| GLM-OCR | `extraction` | MIT (weights), Apache-2.0 (code) |
| olmOCR-2-7B | title page, scanned fallback | Apache-2.0 |
| DeepSeek-OCR (the first version; profile id `deepseek-ocr-v2`, a historical name) | figure second opinion, `layout_detector` fallback | MIT |
