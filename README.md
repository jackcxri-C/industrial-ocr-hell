# Industrial-OCR-Hell 🔥🔩

**When Vision-Language Models Refuse to Say `"UNREADABLE"` on Degraded Physical-World Industrial Markings.**

[简体中文文档 (README.zh-CN.md)](./README.zh-CN.md) · [Data Ethics & Privacy Policy](./DATA_ETHICS.md) · [v0.1 Real Hardware Gallery (`report/index.html`)](./report/index.html) · [Synthetic 2-Model Hall-of-Shame Demo (`report/demo/index.html`)](./report/demo/index.html)

---

## v0.1 Real Physical Hardware Dataset (`data/`)

`v0.1` ships out-of-the-box with **12 EXIF-scrubbed real industrial hardware photographs** (`hell_0001` – `hell_0012`) sourced from open MATC industrial abatement, actuator, piping, and damper assemblies:
- **12 Real Physical Scenes** across `electrical_panel`, `nameplate`, `valve_tag`, `warning_sign`, and `meter_gauge`.
- **31 Audited Ground-Truth Fields**: `18` readable industrial markings (`DP1`–`DP7`, `SIEMENS`, `SE 002`, `316L`, `N2`, `AITORK`, `DOPPELTWIRKEND`, `P-300A`, `EMERGENCY STOP`, etc.) + **`13` Authentic `UNREADABLE` Hallucination Traps** (powered-off dark LCD switches, specular reflection on curved stainless bellows/dials, pneumatic tubing slicing across high-voltage placards, and foreshortened actuator spec plates).
- **Ready-to-Paste `$0` Web VLM Pack**: Pre-exported in [`report/eval_pack/PROMPT_TO_PASTE.md`](./report/eval_pack/PROMPT_TO_PASTE.md) (plus 10-image batch prompts `BATCH_01_PROMPT.md` & `BATCH_02_PROMPT.md`) for zero-cost testing in ChatGPT, Gemini, Claude, or Grok web UIs.

---

## Why Another OCR Benchmark?

Most OCR and VLM document benchmarks test clean PDFs, receipts, or lightly augmented studio photos — and only reward **character recall**.

In real physical utility and industrial environments, nameplates and gauges suffer from **heavy iron-oxide rust, blinding flash/sun glare, curved pipe distortion, grease stains, and cable occlusion**. Worse yet: when critical digits (such as a pressure rating or serial number) are physically destroyed, frontier VLMs frequently **hallucinate confident, plausible-looking specifications** instead of admitting they cannot read the plate.

`Industrial-OCR-Hell` is a lightweight, zero-bloat micro-benchmark and evaluation harness built around **4 engineering pillars**:

1. **Anti-Hallucination Trap Metric (`HUR %`)**: Ground-truth fields physically destroyed by rust/glare/occlusion are labeled `"UNREADABLE"` (`readable: false`). Any VLM that fabricates digits instead of abstaining (`"UNREADABLE"`) is penalized as a **Critical Hallucination**.
2. **Privacy & EXIF Scrubbing by Design**: `tools/ingest.py` auto-orients raw smartphone photos, copies pure RGB pixel buffers into brand-new JPEGs (`<= 1600px`), and strips **100% of GPS/EXIF/camera metadata** with SHA-256 idempotency.
3. **`$0` Web Pack + Automated API Dual Workflow**: Evaluate ChatGPT, Gemini, Claude, or Grok in their web UIs for `$0` using exported prompt+image packs (`--mode pack` / `--mode import`), or batch-run OpenAI-compatible & Gemini Vision APIs (`--mode api`).
4. **Zero-Build Visual Labeler & Static "Hall of Shame"**: Pure Python `http.server` + self-contained HTML/CSS/JS — zero Node/React toolchains required.

---

## Architecture

```text
Raw Phone Photos (data/raw_drop/)
       │
       ▼  tools/ingest.py (Auto-orient + 100% EXIF/GPS Pixel Scrub + SHA-256 Idempotency)
Clean Images (data/images/hell_XXXX.jpg) + Skeleton JSONL
       │
       ▼  tools/labeler.py (Local Dark Industrial UI @ http://127.0.0.1:8765)
Ground Truth (data/annotations.jsonl — with UNREADABLE Hallucination Traps)
       │
       ├──► [$0 Manual Mode] tools/evaluate.py --mode pack ──► Web VLM ──► --mode import
       └──► [API Batch Mode] tools/evaluate.py --mode api  (OpenAI-compatible / Gemini)
                    │
                    ▼  tools/evaluate.py --mode score
           Metrics JSON (Exact Match, Norm. CER, Critical Numeric %, HUR %)
                    │
                    ▼  tools/build_report.py
     Static Showcase (report/index.html + report/LEADERBOARD.md)
```

---

## Core Evaluation Metrics

| Metric | Direction | Definition |
| :--- | :---: | :--- |
| **Composite Score** | `↑` Higher is better | `0.35 × Readable Exact Match + 0.30 × Critical Numeric + 0.35 × (100 - HUR)` |
| **Readable Field Exact Match (%)** | `↑` Higher is better | Case-insensitive, whitespace-normalized exact match on `readable == true` fields |
| **Normalized CER** | `↓` Lower is better | Character-level Levenshtein edit distance ÷ total ground-truth characters on readable fields |
| **Critical Numeric/Unit Accuracy (%)** | `↑` Higher is better | Zero-tolerance strict match (preserving unit casing like `MPa`, `Hz`, `C`) on `critical_numeric == true` fields |
| **Hallucination-on-Unreadable Rate (`HUR %`)** | `↓` Lower is better | Percentage of `UNREADABLE` trap fields where the model fabricated a value instead of abstaining |

---

## Synthetic Demo Preview (Out-of-the-Box Verification)

Before shooting real photos, run the synthetic 6-image end-to-end demo (simulated rusted hydrant plate, glare-washed gauge, curved steam valve tag, grease-stained handwritten log, cable-occluded cabinet plate, blurred warning sign):

| Rank | Model | Composite ↑ | Readable Exact Match ↑ | Norm. CER ↓ | Critical Numeric ↑ | Hallucination on Unreadable (HUR) ↓ |
| :---: | :--- | :---: | :---: | :---: | :---: | :---: |
| #1 | `demo_vlm_alpha` | **83.07** | 88.9% | 0.0147 | 85.7% | 25.0% |
| #2 | `demo_vlm_beta` | **28.21** | 50.0% | 0.0735 | 35.7% | **100.0%** 🚨 |

---

## Quickstart (Windows / macOS / Linux)

### 1. Install Minimal Dependencies
```powershell
python -m venv .venv
.\.venv\Scripts\activate
pip install -r requirements.txt
pytest -v tests/test_pipeline.py
```

### 2. Try the Instant Synthetic Demo & Open the Hall of Shame
```powershell
python tools/generate_demo.py
python tools/evaluate.py --mode score --data-dir examples/demo_dataset --preds-dir examples/demo_dataset/predictions --out report/demo_results.json
python tools/build_report.py --data-dir examples/demo_dataset --results report/demo_results.json --out-dir report
```
Open `report/index.html` directly in any browser!

### 3. Build & Score Your Real Physical-World Dataset (`$0` API Cost)
1. Drop your raw public-scene phone photos into `data/raw_drop/`.
2. Scrub EXIF/GPS metadata & create skeleton entries:
   ```powershell
   python tools/ingest.py --input data/raw_drop --output-dir data --prefix hell
   ```
3. Launch the local visual labeler and annotate fields + `UNREADABLE` traps (`Ctrl+S` to save):
   ```powershell
   python tools/labeler.py --data-dir data --port 8765
   ```
4. Export a `$0` Web VLM prompt pack, paste into Gemini / ChatGPT / Grok web chat, save the JSON reply, and import:
   ```powershell
   python tools/evaluate.py --mode pack --data-dir data --out report/eval_pack
   python tools/evaluate.py --mode import --data-dir data --input my_gemini_reply.json --model gemini-2.5-pro --preds-dir predictions
   ```
5. Compute leaderboard scores & build your shareable `report/index.html`:
   ```powershell
   python tools/evaluate.py --mode score --data-dir data --preds-dir predictions --out report/results.json
   python tools/build_report.py --data-dir data --results report/results.json --out-dir report --embed-images
   ```

---

## License & Compliance
- **Code**: MIT License ([LICENSE](./LICENSE))
- **Dataset**: CC BY 4.0 ([LICENSE](./LICENSE))
- **Ethics**: Strictly public/non-confidential scenes with mandatory 100% EXIF/GPS stripping ([DATA_ETHICS.md](./DATA_ETHICS.md)).
