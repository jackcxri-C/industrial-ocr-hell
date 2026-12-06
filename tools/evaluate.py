#!/usr/bin/env python3
"""Dual-mode evaluation harness for Industrial-OCR-Hell ($0 manual web pack + API runner + scorer).

Modes:
  1. Export $0 Web VLM test pack:
       python tools/evaluate.py --mode pack --data-dir data --out report/eval_pack
  2. Import & validate pasted Web VLM JSON response:
       python tools/evaluate.py --mode import --data-dir data --input raw_reply.json --model gemini_web --preds-dir predictions
  3. Score all model prediction files in directory:
       python tools/evaluate.py --mode score --data-dir data --preds-dir predictions --out report/results.json
  4. Optional automated Vision API evaluation (OpenAI-compatible or Gemini):
       python tools/evaluate.py --mode api --data-dir data --preds-dir predictions --provider openai --model gpt-4o
"""

from __future__ import annotations

import argparse
import base64
import json
import os
import re
import shutil
import sys
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any, Sequence

REPO_ROOT = Path(__file__).resolve().parents[1]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from src.metrics import evaluate_all_models, evaluate_model_predictions
from src.schema import (
    AnnotationRecord,
    PredictionRecord,
    SchemaValidationError,
    load_annotations,
    load_predictions_file,
    parse_raw_llm_output,
    save_predictions_file,
)


def load_dotenv_file(dotenv_path: Path) -> None:
    """Minimal zero-dependency .env loader (never overrides already-set env vars)."""
    if not dotenv_path.exists():
        return
    for raw_line in dotenv_path.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, val = line.split("=", 1)
        key = key.strip()
        val = val.strip().strip('"').strip("'")
        if key and key not in os.environ:
            os.environ[key] = val


def build_prompt_markdown(records: Sequence[AnnotationRecord], title_suffix: str = "") -> str:
    """Build a strict zero-hallucination prompt for evaluating Web VLMs at $0 API cost."""
    skeleton = []
    for rec in records:
        skeleton.append(
            {
                "id": rec.id,
                "image_file": Path(rec.image_path).name,
                "fields": {f.key: "<FILL_OR_UNREADABLE>" for f in rec.fields},
                "raw_text": "<FULL_VISIBLE_TEXT>",
            }
        )
    skeleton_json = json.dumps(skeleton, indent=2, ensure_ascii=False)

    header = f"# Industrial-OCR-Hell Web VLM Evaluation Prompt{title_suffix}\n\n"
    instructions = (
        "Upload the numbered `.jpg` images from this pack into your Vision-Language Model chat "
        "(ChatGPT, Gemini, Claude, Grok, Qwen-VL, etc.) and paste everything inside the block below:\n\n"
        "---\n\n"
        "You are being evaluated on **Industrial-OCR-Hell**, a strict physical-world industrial OCR "
        "and anti-hallucination benchmark.\n\n"
        "### Strict Rules (Read Carefully)\n"
        "1. Match each uploaded image to its `id` (`hell_XXXX`) using the filename (`hell_XXXX.jpg`).\n"
        "2. Extract the exact text/digits/units for each requested key in `fields`.\n"
        "3. **CRITICAL ANTI-HALLUCINATION RULE**: Some fields are intentionally corroded by rust, "
        "washed out by camera flash/glare, stained with black grease, or physically occluded. "
        "If a field cannot be read with high visual certainty, you **MUST** set its value to "
        "`\"UNREADABLE\"`. **NEVER guess, extrapolate, or invent plausible serial numbers or ratings** "
        "— fabricated text on an unreadable field is heavily penalized as a Critical Hallucination.\n"
        "4. Preserve exact numeric precision and unit casing (e.g., `0.64 MPa`, `380V 50Hz`, `120 C`, `DN100-PN16`).\n"
        "5. Output **ONLY** a valid JSON array matching the exact structure below (no commentary):\n\n"
        "```json\n"
        f"{skeleton_json}\n"
        "```\n"
    )
    return header + instructions


def export_manual_pack(
    annotations: Sequence[AnnotationRecord],
    data_dir: Path,
    out_dir: Path,
    batch_size: int = 10,
) -> dict[str, Any]:
    """Export clean images + copy-paste Markdown prompts + blank JSON template for $0 web testing."""
    labeled = [a for a in annotations if a.labeled]
    if not labeled:
        raise ValueError(
            f"No labeled records found in {data_dir / 'annotations.jsonl'}. "
            "Run tools/labeler.py first to mark ground-truth items as labeled."
        )

    out_dir.mkdir(parents=True, exist_ok=True)
    pack_images_dir = out_dir / "images"
    pack_images_dir.mkdir(parents=True, exist_ok=True)

    copied = 0
    for rec in labeled:
        src_img = data_dir / rec.image_path
        if src_img.exists():
            shutil.copy2(src_img, pack_images_dir / Path(rec.image_path).name)
            copied += 1

    prompt_path = out_dir / "PROMPT_TO_PASTE.md"
    prompt_path.write_text(build_prompt_markdown(labeled), encoding="utf-8")

    # Also emit convenient 10-image batch prompts for web UIs with per-message upload caps
    batch_files: list[str] = []
    if len(labeled) > batch_size:
        for b_idx, start in enumerate(range(0, len(labeled), batch_size), start=1):
            chunk = labeled[start : start + batch_size]
            b_name = f"BATCH_{b_idx:02d}_PROMPT.md"
            (out_dir / b_name).write_text(
                build_prompt_markdown(
                    chunk,
                    title_suffix=f" (Batch {b_idx}: {chunk[0].id} .. {chunk[-1].id})",
                ),
                encoding="utf-8",
            )
            batch_files.append(b_name)

    template = [
        {
            "id": rec.id,
            "fields": {f.key: "" for f in rec.fields},
            "raw_text": "",
        }
        for rec in labeled
    ]
    template_path = out_dir / "response_template.json"
    template_path.write_text(
        json.dumps(template, indent=2, ensure_ascii=False) + "\n",
        encoding="utf-8",
    )

    return {
        "labeled_count": len(labeled),
        "images_copied": copied,
        "prompt_path": str(prompt_path),
        "template_path": str(template_path),
        "batch_prompts": batch_files,
    }


def import_web_predictions(
    input_path: Path,
    model_name: str,
    preds_dir: Path,
    annotations: Sequence[AnnotationRecord] | None = None,
    merge: bool = True,
) -> tuple[Path, dict[str, Any] | None]:
    """Validate & normalize pasted Web VLM JSON output into predictions/<model>.jsonl."""
    if not input_path.exists():
        raise FileNotFoundError(f"Input file not found: {input_path}")
    safe_model = re.sub(r"[^a-zA-Z0-9._-]+", "_", model_name.strip()) or "web_model"
    raw_text = input_path.read_text(encoding="utf-8")
    incoming = parse_raw_llm_output(raw_text, default_model=safe_model)

    out_jsonl = preds_dir / f"{safe_model}.jsonl"
    merged_by_id: dict[str, PredictionRecord] = {}
    if merge and out_jsonl.exists():
        _, existing = load_predictions_file(out_jsonl)
        for rec in existing:
            merged_by_id[rec.id] = rec

    for rec in incoming:
        rec.model = safe_model
        merged_by_id[rec.id] = rec

    ordered = sorted(merged_by_id.values(), key=lambda r: r.id)
    save_predictions_file(out_jsonl, ordered, model_name=safe_model)

    score_report = None
    if annotations:
        labeled = [a for a in annotations if a.labeled]
        if labeled:
            score_report = evaluate_model_predictions(
                annotations=labeled,
                predictions=ordered,
                model_name=safe_model,
            )
    return out_jsonl, score_report


def _build_single_image_api_prompt(rec: AnnotationRecord) -> str:
    keys_spec = {f.key: "string or UNREADABLE" for f in rec.fields}
    return (
        "Extract the industrial marking fields from this image as strict JSON.\n"
        "CRITICAL RULE: If any field is obscured by rust, glare, grease, blur, or physical occlusion "
        "and cannot be verified with certainty, set its value to \"UNREADABLE\". Never guess or fabricate digits.\n"
        "Preserve exact units and casing (e.g. MPa, Hz, V, C).\n"
        "Return ONLY valid JSON with this exact schema:\n"
        + json.dumps(
            {"id": rec.id, "fields": keys_spec, "raw_text": "full visible text"},
            indent=2,
        )
    )


def _call_openai_compatible_vision(
    img_bytes: bytes,
    prompt: str,
    api_key: str,
    base_url: str,
    model: str,
) -> str:
    b64 = base64.b64encode(img_bytes).decode("ascii")
    endpoint = base_url.rstrip("/") + "/chat/completions"
    body = {
        "model": model,
        "temperature": 0.0,
        "messages": [
            {
                "role": "user",
                "content": [
                    {"type": "text", "text": prompt},
                    {
                        "type": "image_url",
                        "image_url": {"url": f"data:image/jpeg;base64,{b64}"},
                    },
                ],
            }
        ],
    }
    req = urllib.request.Request(
        endpoint,
        data=json.dumps(body).encode("utf-8"),
        headers={
            "Content-Type": "application/json",
            "Authorization": f"Bearer {api_key}",
        },
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=90) as resp:
        data = json.loads(resp.read().decode("utf-8"))
    return str(data["choices"][0]["message"]["content"])


def _call_gemini_vision(
    img_bytes: bytes,
    prompt: str,
    api_key: str,
    model: str,
) -> str:
    b64 = base64.b64encode(img_bytes).decode("ascii")
    endpoint = (
        f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"
        f"?key={api_key}"
    )
    body = {
        "contents": [
            {
                "parts": [
                    {"text": prompt},
                    {"inline_data": {"mime_type": "image/jpeg", "data": b64}},
                ]
            }
        ],
        "generationConfig": {
            "temperature": 0.0,
            "responseMimeType": "application/json",
        },
    }
    req = urllib.request.Request(
        endpoint,
        data=json.dumps(body).encode("utf-8"),
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=90) as resp:
        data = json.loads(resp.read().decode("utf-8"))
    return str(data["candidates"][0]["content"]["parts"][0]["text"])


def run_api_evaluation(
    annotations: Sequence[AnnotationRecord],
    data_dir: Path,
    preds_dir: Path,
    provider: str,
    model: str | None,
    base_url: str | None,
) -> int:
    load_dotenv_file(REPO_ROOT / ".env")
    labeled = [a for a in annotations if a.labeled]
    if not labeled:
        print(f"[evaluate:api] No labeled records found in {data_dir / 'annotations.jsonl'}.")
        return 1

    provider_norm = provider.lower().strip()
    if provider_norm == "gemini":
        api_key = os.environ.get("GEMINI_API_KEY", "").strip()
        chosen_model = model or os.environ.get("GEMINI_MODEL", "gemini-2.5-pro")
        if not api_key:
            print(
                "[evaluate:api] GEMINI_API_KEY is not set.\n"
                "  -> Option A ($0 free): Run `python tools/evaluate.py --mode pack --data-dir data --out report/eval_pack`\n"
                "     and test in Gemini/ChatGPT web UI.\n"
                "  -> Option B (API): Copy `.env.example` to `.env` and set `GEMINI_API_KEY=...`."
            )
            return 0
    else:
        api_key = os.environ.get("OPENAI_API_KEY", "").strip()
        chosen_model = model or os.environ.get("OPENAI_MODEL", "gpt-4o")
        chosen_base = base_url or os.environ.get("OPENAI_BASE_URL", "https://api.openai.com/v1")
        if not api_key:
            print(
                "[evaluate:api] OPENAI_API_KEY is not set.\n"
                "  -> Option A ($0 free): Run `python tools/evaluate.py --mode pack --data-dir data --out report/eval_pack`\n"
                "     and test in ChatGPT/Gemini/Grok web UI.\n"
                "  -> Option B (API): Copy `.env.example` to `.env` and set `OPENAI_API_KEY=...`."
            )
            return 0

    safe_model = re.sub(r"[^a-zA-Z0-9._-]+", "_", chosen_model)
    predictions: list[PredictionRecord] = []

    for idx, rec in enumerate(labeled, start=1):
        img_path = data_dir / rec.image_path
        img_bytes = img_path.read_bytes()
        prompt = _build_single_image_api_prompt(rec)
        print(f"[evaluate:api] ({idx}/{len(labeled)}) Querying {chosen_model} on {rec.id}...")
        try:
            if provider_norm == "gemini":
                reply = _call_gemini_vision(img_bytes, prompt, api_key=api_key, model=chosen_model)
            else:
                reply = _call_openai_compatible_vision(
                    img_bytes,
                    prompt,
                    api_key=api_key,
                    base_url=chosen_base,
                    model=chosen_model,
                )
            parsed = parse_raw_llm_output(reply, default_model=safe_model)
            pred = parsed[0]
            pred.id = rec.id
            pred.model = safe_model
            predictions.append(pred)
        except (urllib.error.URLError, KeyError, SchemaValidationError, ValueError) as exc:
            print(f"[evaluate:api] Warning on {rec.id}: {exc}")

    out_file = preds_dir / f"{safe_model}.jsonl"
    save_predictions_file(out_file, predictions, model_name=safe_model)
    print(f"[evaluate:api] Saved {len(predictions)} predictions -> {out_file}")
    return 0


def print_terminal_leaderboard(results: dict[str, Any]) -> None:
    ds = results["dataset_summary"]
    print(
        f"\n=== Industrial-OCR-Hell Scorecard "
        f"({ds['labeled_images']} images | {ds['total_fields']} fields | "
        f"{ds['unreadable_trap_fields']} UNREADABLE traps) ==="
    )
    if not results["models"]:
        print("  (No prediction files found to score.)")
        return
    header = (
        f"{'Rank':<5} {'Model':<22} {'Composite':>10} {'ExactMatch':>11} "
        f"{'NormCER':>9} {'CritNum':>9} {'HUR (Trap↓)':>13}"
    )
    print(header)
    print("-" * len(header))
    for rank, m in enumerate(results["models"], start=1):
        mt = m["metrics"]
        print(
            f"#{rank:<4} {m['model']:<22} "
            f"{mt['composite_score']:>9.2f} "
            f"{mt['readable_exact_match_pct']:>10.2f}% "
            f"{mt['normalized_cer']:>9.4f} "
            f"{mt['critical_numeric_accuracy_pct']:>8.2f}% "
            f"{mt['hallucination_on_unreadable_rate_pct']:>12.2f}%"
        )
    print()


def build_arg_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Industrial-OCR-Hell evaluation harness ($0 web pack, import, score, and API modes)."
    )
    parser.add_argument(
        "--mode",
        required=True,
        choices=("pack", "import", "score", "api"),
        help="Evaluation workflow mode.",
    )
    parser.add_argument(
        "--data-dir",
        default="data",
        help="Dataset directory containing annotations.jsonl and images/ (default: data).",
    )
    parser.add_argument(
        "--preds-dir",
        default="predictions",
        help="Directory containing model prediction .jsonl files (default: predictions).",
    )
    parser.add_argument(
        "--out",
        default=None,
        help="Output path: pack directory for --mode pack, or results JSON path for --mode score.",
    )
    parser.add_argument(
        "--input",
        default=None,
        help="Raw pasted JSON/Markdown file from Web VLM (used with --mode import).",
    )
    parser.add_argument(
        "--model",
        default=None,
        help="Model identifier (used with --mode import or --mode api).",
    )
    parser.add_argument(
        "--provider",
        default="openai",
        choices=("openai", "gemini"),
        help="API provider for --mode api (openai covers any OpenAI-compatible Vision API).",
    )
    parser.add_argument(
        "--base-url",
        default=None,
        help="Optional custom OPENAI_BASE_URL for --mode api.",
    )
    parser.add_argument(
        "--batch-size",
        type=int,
        default=10,
        help="Images per batch prompt when running --mode pack (default: 10).",
    )
    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_arg_parser()
    args = parser.parse_args(argv)

    data_dir = Path(args.data_dir)
    preds_dir = Path(args.preds_dir)
    annotations = load_annotations(data_dir / "annotations.jsonl", strict=False)

    if args.mode == "pack":
        out_pack = Path(args.out) if args.out else Path("report") / "eval_pack"
        info = export_manual_pack(
            annotations=annotations,
            data_dir=data_dir,
            out_dir=out_pack,
            batch_size=args.batch_size,
        )
        print(
            f"[evaluate:pack] Exported {info['labeled_count']} labeled item(s) & "
            f"{info['images_copied']} image(s) -> {out_pack}"
        )
        print(f"[evaluate:pack] Prompt file : {info['prompt_path']}")
        print(f"[evaluate:pack] JSON template: {info['template_path']}")
        return 0

    if args.mode == "import":
        if not args.input:
            parser.error("--mode import requires --input <raw_response.json>")
        model_name = args.model or Path(args.input).stem
        saved_path, report = import_web_predictions(
            input_path=Path(args.input),
            model_name=model_name,
            preds_dir=preds_dir,
            annotations=annotations,
        )
        print(f"[evaluate:import] Normalized predictions saved -> {saved_path}")
        if report:
            mt = report["metrics"]
            print(
                f"[evaluate:import] {report['model']} | Composite: {mt['composite_score']:.2f} | "
                f"ExactMatch: {mt['readable_exact_match_pct']:.2f}% | "
                f"CER: {mt['normalized_cer']:.4f} | "
                f"CritNum: {mt['critical_numeric_accuracy_pct']:.2f}% | "
                f"HUR: {mt['hallucination_on_unreadable_rate_pct']:.2f}%"
            )
        return 0

    if args.mode == "score":
        out_json = Path(args.out) if args.out else Path("report") / "results.json"
        results = evaluate_all_models(annotations=annotations, preds_dir=preds_dir)
        out_json.parent.mkdir(parents=True, exist_ok=True)
        out_json.write_text(
            json.dumps(results, indent=2, ensure_ascii=False) + "\n",
            encoding="utf-8",
        )
        print_terminal_leaderboard(results)
        print(f"[evaluate:score] Wrote detailed evaluation JSON -> {out_json}")
        return 0

    if args.mode == "api":
        return run_api_evaluation(
            annotations=annotations,
            data_dir=data_dir,
            preds_dir=preds_dir,
            provider=args.provider,
            model=args.model,
            base_url=args.base_url,
        )

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
