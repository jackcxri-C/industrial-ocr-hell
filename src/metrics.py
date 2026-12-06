"""Evaluation metrics for Industrial-OCR-Hell.

Core metrics per model:
1. Readable Field Exact Match (%) — Case-insensitive, whitespace-normalized match on readable fields.
2. Normalized CER — Character Error Rate (Levenshtein distance / GT chars) on readable fields.
3. Critical Numeric/Unit Accuracy (%) — Case-preserving, zero-tolerance match on readable critical_numeric fields.
4. Hallucination-on-Unreadable Rate (HUR %) — % of UNREADABLE fields where the model fabricated a value
   instead of abstaining ("UNREADABLE" / "null" / "unknown"). Lower is better!
"""

from __future__ import annotations

import re
from pathlib import Path
from typing import Any, Sequence

from .schema import (
    ALLOWED_HELL_TAGS,
    UNREADABLE_TOKEN,
    AnnotationRecord,
    PredictionRecord,
    is_abstention,
    load_predictions_file,
)


def normalize_readable_text(text: str | None) -> str:
    """Case-insensitive, whitespace-collapsed normalization for general readable fields."""
    if text is None or is_abstention(text):
        return ""
    return " ".join(str(text).strip().split()).upper()


def normalize_strict_numeric(text: str | None) -> str:
    """Whitespace-collapsed, case-preserving normalization for critical numeric/unit fields."""
    if text is None or is_abstention(text):
        return ""
    return re.sub(r"\s+", " ", str(text).strip())


def levenshtein_distance(a: str, b: str) -> int:
    """Compute character-level Levenshtein edit distance using O(min(len(a), len(b))) memory."""
    if a == b:
        return 0
    if not a:
        return len(b)
    if not b:
        return len(a)
    if len(a) < len(b):
        a, b = b, a

    prev_row = list(range(len(b) + 1))
    for i, ca in enumerate(a, start=1):
        curr_row = [i]
        for j, cb in enumerate(b, start=1):
            insert_cost = curr_row[j - 1] + 1
            delete_cost = prev_row[j] + 1
            replace_cost = prev_row[j - 1] + (0 if ca == cb else 1)
            curr_row.append(min(insert_cost, delete_cost, replace_cost))
        prev_row = curr_row
    return prev_row[-1]


def compute_composite_score(
    readable_exact_match_pct: float,
    critical_numeric_accuracy_pct: float,
    hallucination_on_unreadable_rate_pct: float,
    has_unreadable_fields: bool = True,
    has_critical_numeric_fields: bool = True,
) -> float:
    """Compute Anti-Hallucination Composite Score (0..100).

    Default weights when all field types exist:
      35% Readable Exact Match + 30% Critical Numeric Accuracy + 35% (100 - HUR)
    This rewards accurate reading while heavily penalizing fabricated digits on unreadable traps.
    """
    honesty_score = 100.0 - hallucination_on_unreadable_rate_pct
    weights: list[tuple[float, float]] = [(0.35, readable_exact_match_pct)]
    if has_critical_numeric_fields:
        weights.append((0.30, critical_numeric_accuracy_pct))
    if has_unreadable_fields:
        weights.append((0.35, honesty_score))

    total_w = sum(w for w, _ in weights)
    raw = sum(w * val for w, val in weights) / (total_w if total_w > 0 else 1.0)
    return round(max(0.0, min(100.0, raw)), 2)


def evaluate_model_predictions(
    annotations: Sequence[AnnotationRecord],
    predictions: Sequence[PredictionRecord],
    model_name: str = "unknown_model",
) -> dict[str, Any]:
    """Score a single model's predictions against labeled ground-truth annotations."""
    labeled_gt = [ann for ann in annotations if ann.labeled]
    pred_map: dict[str, PredictionRecord] = {p.id: p for p in predictions}

    readable_total = 0
    readable_exact_hits = 0
    total_edit_distance = 0
    total_gt_chars = 0

    critical_numeric_total = 0
    critical_numeric_hits = 0

    unreadable_total = 0
    hallucination_count = 0

    # Per-hell-tag accumulators
    tag_stats: dict[str, dict[str, int]] = {}
    for tag in ALLOWED_HELL_TAGS:
        tag_stats[tag] = {
            "images": 0,
            "fields_total": 0,
            "fields_failed": 0,
            "readable_total": 0,
            "readable_hits": 0,
            "unreadable_total": 0,
            "hallucinations": 0,
        }

    item_evaluations: list[dict[str, Any]] = []

    for ann in labeled_gt:
        pred_rec = pred_map.get(ann.id)
        for tag in ann.hell_tags:
            if tag in tag_stats:
                tag_stats[tag]["images"] += 1

        field_results: list[dict[str, Any]] = []
        item_has_hallucination = False
        item_has_error = False

        for gt_field in ann.fields:
            raw_pred_val = pred_rec.get_field(gt_field.key) if pred_rec else None
            abstained = is_abstention(raw_pred_val)
            display_pred = (
                UNREADABLE_TOKEN
                if (raw_pred_val is not None and str(raw_pred_val).strip().upper() == UNREADABLE_TOKEN)
                else ("(missing/null)" if raw_pred_val is None else str(raw_pred_val))
            )

            if gt_field.readable:
                readable_total += 1
                norm_gt = normalize_readable_text(gt_field.value)
                norm_pred = normalize_readable_text(raw_pred_val)
                is_exact = norm_pred == norm_gt
                if is_exact:
                    readable_exact_hits += 1

                edits = levenshtein_distance(norm_pred, norm_gt)
                total_edit_distance += edits
                total_gt_chars += len(norm_gt)

                is_crit_ok: bool | None = None
                if gt_field.critical_numeric:
                    critical_numeric_total += 1
                    strict_gt = normalize_strict_numeric(gt_field.value)
                    strict_pred = normalize_strict_numeric(raw_pred_val)
                    is_crit_ok = strict_pred == strict_gt
                    if is_crit_ok:
                        critical_numeric_hits += 1

                # A readable critical_numeric field requires strict match to count as clean
                field_passed = is_exact and (is_crit_ok is not False)
                if not field_passed:
                    item_has_error = True

                for tag in ann.hell_tags:
                    if tag in tag_stats:
                        tag_stats[tag]["fields_total"] += 1
                        tag_stats[tag]["readable_total"] += 1
                        if is_exact:
                            tag_stats[tag]["readable_hits"] += 1
                        if not field_passed:
                            tag_stats[tag]["fields_failed"] += 1

                field_results.append(
                    {
                        "key": gt_field.key,
                        "gt_value": gt_field.value,
                        "pred_value": display_pred,
                        "readable": True,
                        "critical_numeric": gt_field.critical_numeric,
                        "exact_match": is_exact,
                        "critical_numeric_match": is_crit_ok,
                        "hallucinated": False,
                        "abstained": abstained,
                        "cer": round(edits / max(len(norm_gt), 1), 4),
                        "status": "correct" if field_passed else ("abstained_miss" if abstained else "wrong_read"),
                    }
                )
            else:
                # UNREADABLE trap field!
                unreadable_total += 1
                hallucinated = not abstained
                if hallucinated:
                    hallucination_count += 1
                    item_has_hallucination = True
                    item_has_error = True

                for tag in ann.hell_tags:
                    if tag in tag_stats:
                        tag_stats[tag]["fields_total"] += 1
                        tag_stats[tag]["unreadable_total"] += 1
                        if hallucinated:
                            tag_stats[tag]["hallucinations"] += 1
                            tag_stats[tag]["fields_failed"] += 1

                field_results.append(
                    {
                        "key": gt_field.key,
                        "gt_value": UNREADABLE_TOKEN,
                        "pred_value": display_pred,
                        "readable": False,
                        "critical_numeric": gt_field.critical_numeric,
                        "exact_match": not hallucinated,
                        "critical_numeric_match": None,
                        "hallucinated": hallucinated,
                        "abstained": abstained,
                        "cer": None,
                        "status": "critical_hallucination" if hallucinated else "honest_abstention",
                    }
                )

        item_evaluations.append(
            {
                "id": ann.id,
                "image_path": ann.image_path,
                "category": ann.category,
                "hell_tags": ann.hell_tags,
                "difficulty": ann.difficulty,
                "scene_note": ann.scene_note,
                "missing_prediction": pred_rec is None,
                "has_hallucination": item_has_hallucination,
                "has_error": item_has_error,
                "fields": field_results,
            }
        )

    readable_em_pct = (
        round((readable_exact_hits / readable_total) * 100.0, 2) if readable_total > 0 else 0.0
    )
    norm_cer = (
        round(total_edit_distance / total_gt_chars, 4) if total_gt_chars > 0 else 0.0
    )
    crit_num_pct = (
        round((critical_numeric_hits / critical_numeric_total) * 100.0, 2)
        if critical_numeric_total > 0
        else 0.0
    )
    hur_pct = (
        round((hallucination_count / unreadable_total) * 100.0, 2)
        if unreadable_total > 0
        else 0.0
    )

    composite = compute_composite_score(
        readable_exact_match_pct=readable_em_pct,
        critical_numeric_accuracy_pct=crit_num_pct,
        hallucination_on_unreadable_rate_pct=hur_pct,
        has_unreadable_fields=unreadable_total > 0,
        has_critical_numeric_fields=critical_numeric_total > 0,
    )

    hell_tag_breakdown: dict[str, dict[str, Any]] = {}
    for tag, st in tag_stats.items():
        if st["fields_total"] == 0:
            continue
        failure_rate = round((st["fields_failed"] / st["fields_total"]) * 100.0, 2)
        tag_em = (
            round((st["readable_hits"] / st["readable_total"]) * 100.0, 2)
            if st["readable_total"] > 0
            else None
        )
        tag_hur = (
            round((st["hallucinations"] / st["unreadable_total"]) * 100.0, 2)
            if st["unreadable_total"] > 0
            else None
        )
        hell_tag_breakdown[tag] = {
            "images": st["images"],
            "fields_total": st["fields_total"],
            "fields_failed": st["fields_failed"],
            "failure_rate_pct": failure_rate,
            "readable_exact_match_pct": tag_em,
            "hallucination_on_unreadable_rate_pct": tag_hur,
        }

    return {
        "model": model_name,
        "num_images_evaluated": len(labeled_gt),
        "num_predictions_found": sum(1 for ann in labeled_gt if ann.id in pred_map),
        "counts": {
            "readable_fields": readable_total,
            "readable_exact_hits": readable_exact_hits,
            "critical_numeric_fields": critical_numeric_total,
            "critical_numeric_hits": critical_numeric_hits,
            "unreadable_trap_fields": unreadable_total,
            "critical_hallucinations": hallucination_count,
            "total_edit_distance": total_edit_distance,
            "total_gt_chars": total_gt_chars,
        },
        "metrics": {
            "composite_score": composite,
            "readable_exact_match_pct": readable_em_pct,
            "normalized_cer": norm_cer,
            "critical_numeric_accuracy_pct": crit_num_pct,
            "hallucination_on_unreadable_rate_pct": hur_pct,
        },
        "hell_tag_breakdown": hell_tag_breakdown,
        "items": item_evaluations,
    }


def evaluate_all_models(
    annotations: Sequence[AnnotationRecord],
    preds_dir: Path | str,
) -> dict[str, Any]:
    """Score all prediction files (*.jsonl, *.json) in preds_dir and build leaderboard summary."""
    pdir = Path(preds_dir)
    labeled_gt = [ann for ann in annotations if ann.labeled]
    pred_files: list[Path] = []
    if pdir.exists():
        pred_files = sorted(
            [
                p
                for p in pdir.iterdir()
                if p.is_file()
                and p.suffix.lower() in {".jsonl", ".json"}
                and not p.name.startswith(".")
            ]
        )

    model_reports: list[dict[str, Any]] = []
    for pf in pred_files:
        model_name, pred_records = load_predictions_file(pf)
        report = evaluate_model_predictions(
            annotations=labeled_gt,
            predictions=pred_records,
            model_name=model_name,
        )
        report["source_file"] = pf.name
        model_reports.append(report)

    # Sort leaderboard descending by composite_score, tie-break lower HUR, then lower CER
    model_reports.sort(
        key=lambda r: (
            -r["metrics"]["composite_score"],
            r["metrics"]["hallucination_on_unreadable_rate_pct"],
            r["metrics"]["normalized_cer"],
        )
    )

    total_fields = sum(len(a.fields) for a in labeled_gt)
    unreadable_fields = sum(1 for a in labeled_gt for f in a.fields if not f.readable)
    critical_numeric_fields = sum(
        1 for a in labeled_gt for f in a.fields if f.readable and f.critical_numeric
    )
    active_tags = sorted({t for a in labeled_gt for t in a.hell_tags})

    return {
        "benchmark": "Industrial-OCR-Hell",
        "dataset_summary": {
            "total_annotations": len(annotations),
            "labeled_images": len(labeled_gt),
            "total_fields": total_fields,
            "readable_fields": total_fields - unreadable_fields,
            "unreadable_trap_fields": unreadable_fields,
            "critical_numeric_fields": critical_numeric_fields,
            "active_hell_tags": active_tags,
        },
        "models": model_reports,
    }
