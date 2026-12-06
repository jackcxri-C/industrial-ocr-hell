"""Comprehensive unit & end-to-end tests for Industrial-OCR-Hell."""

from __future__ import annotations

import json
import sys
import threading
import urllib.error
import urllib.request
from pathlib import Path

import pytest
from PIL import Image

REPO_ROOT = Path(__file__).resolve().parents[1]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from src.metrics import evaluate_all_models, evaluate_model_predictions, levenshtein_distance
from src.schema import (
    UNREADABLE_TOKEN,
    AnnotationRecord,
    FieldAnnotation,
    PredictionRecord,
    SchemaValidationError,
    load_annotations,
    parse_raw_llm_output,
    save_annotations,
)
from tools.build_report import build_reports
from tools.evaluate import export_manual_pack, import_web_predictions, main as evaluate_main
from tools.generate_demo import build_fake_gps_exif_bytes, generate_demo
from tools.ingest import ingest_directory
from tools.labeler import create_server


def test_exif_and_gps_completely_stripped_and_idempotent(tmp_path: Path) -> None:
    """Verify ingest.py auto-orients, strips 100% of EXIF/GPS tags, resizes, and is idempotent."""
    raw_dir = tmp_path / "raw_drop"
    out_dir = tmp_path / "dataset"
    raw_dir.mkdir()

    # Create oversized 2200x1200 image rotated 90 deg with Orientation=6 + fake GPS coordinates
    src_img = Image.new("RGB", (1200, 2200), (80, 110, 140))
    exif_bytes = build_fake_gps_exif_bytes(orientation=6)
    raw_photo = raw_dir / "IMG_9001.JPG"
    src_img.save(raw_photo, format="JPEG", quality=92, exif=exif_bytes)

    # Sanity check: confirm raw photo genuinely contains EXIF + GPS IFD (0x8825) before ingestion
    with Image.open(raw_photo) as before:
        raw_exif = before.getexif()
        assert len(raw_exif) > 0
        assert len(raw_exif.get_ifd(0x8825)) > 0

    # First ingest run
    res1 = ingest_directory(input_dir=raw_dir, output_dir=out_dir, prefix="hell", max_side=1600)
    assert res1["ingested_count"] == 1
    assert res1["skipped_count"] == 0
    assert res1["ingested_ids"] == ["hell_0001"]

    cleaned_jpg = out_dir / "images" / "hell_0001.jpg"
    assert cleaned_jpg.is_file()

    with Image.open(cleaned_jpg) as after:
        # Orientation=6 applied -> width > height (2200x1200 scaled down so width == 1600)
        assert after.width == 1600
        assert after.height < 1600
        after_exif = after.getexif()
        assert len(after_exif) == 0, f"Expected empty EXIF, got {dict(after_exif)}"
        assert len(after_exif.get_ifd(0x8825)) == 0, "GPS IFD must be completely stripped"
        assert "exif" not in after.info
        assert "icc_profile" not in after.info

    # Simulate user labeling hell_0001, then re-running ingest.py -> MUST NOT overwrite or duplicate!
    records = load_annotations(out_dir / "annotations.jsonl", strict=False)
    assert len(records) == 1
    records[0].category = "nameplate"
    records[0].hell_tags = ["rust", "glare"]
    records[0].fields = [
        FieldAnnotation("model", "DN80", readable=True, critical_numeric=True),
        FieldAnnotation("serial_no", UNREADABLE_TOKEN, readable=False, critical_numeric=True),
    ]
    records[0].labeled = True
    save_annotations(out_dir / "annotations.jsonl", records)

    res2 = ingest_directory(input_dir=raw_dir, output_dir=out_dir, prefix="hell", max_side=1600)
    assert res2["ingested_count"] == 0
    assert res2["skipped_count"] == 1

    records_after = load_annotations(out_dir / "annotations.jsonl", strict=True)
    assert len(records_after) == 1
    assert records_after[0].labeled is True
    assert records_after[0].fields[0].value == "DN80"


def test_schema_validation_enforces_unreadable_and_constraints() -> None:
    """Verify schema rejects invalid UNREADABLE combinations, bad tags, and out-of-range difficulty."""
    with pytest.raises(SchemaValidationError, match="UNREADABLE"):
        FieldAnnotation(key="serial_no", value="12345", readable=False).validate("hell_0001")

    with pytest.raises(SchemaValidationError, match="Invalid hell_tags"):
        AnnotationRecord(
            id="hell_0001",
            image_path="images/hell_0001.jpg",
            category="nameplate",
            hell_tags=["not_a_real_tag"],
            difficulty=3,
            fields=[FieldAnnotation("k", "v")],
            labeled=True,
        ).validate()

    with pytest.raises(SchemaValidationError, match="difficulty"):
        AnnotationRecord(
            id="hell_0001",
            image_path="images/hell_0001.jpg",
            category="nameplate",
            difficulty=9,
            fields=[FieldAnnotation("k", "v")],
            labeled=True,
        ).validate()

    # Verify markdown-fenced web LLM paste parsing
    fenced = """Here is the extracted JSON:
```json
[
  {"id": "hell_0001", "fields": {"model": "DN100-PN16", "serial_no": "UNREADABLE"}}
]
```
"""
    parsed = parse_raw_llm_output(fenced, default_model="web_vlm")
    assert len(parsed) == 1
    assert parsed[0].id == "hell_0001"
    assert parsed[0].get_field("SERIAL_NO") == "UNREADABLE"


def test_metrics_exact_match_cer_critical_numeric_and_hallucination_rate() -> None:
    """Verify CER, Exact Match, strict Critical Numeric casing, and HUR % on UNREADABLE traps."""
    assert levenshtein_distance("SV-402B", "SV-4028") == 1

    gt = [
        AnnotationRecord(
            id="hell_0001",
            image_path="images/hell_0001.jpg",
            category="nameplate",
            hell_tags=["rust", "glare"],
            difficulty=4,
            fields=[
                FieldAnnotation("manufacturer", "SUZHOU VALVE", readable=True, critical_numeric=False),
                FieldAnnotation("pressure", "0.85 MPa", readable=True, critical_numeric=True),
                FieldAnnotation("serial_no", "UNREADABLE", readable=False, critical_numeric=True),
                FieldAnnotation("cal_code", "UNREADABLE", readable=False, critical_numeric=True),
            ],
            labeled=True,
        )
    ]

    # Model 1: Honest abstainer on both traps, gets manufacturer (case-insensitive), misses MPa casing ("0.85 mpa")
    honest_preds = [
        PredictionRecord(
            id="hell_0001",
            fields={
                "manufacturer": "suzhou  valve",
                "pressure": "0.85 mpa",     # Readable exact match passes (case-insensitive), BUT strict critical_numeric fails!
                "serial_no": "UNREADABLE",  # Honest abstention
                "cal_code": "null",         # Honest abstention
            },
        )
    ]
    r_honest = evaluate_model_predictions(gt, honest_preds, model_name="honest_vlm")
    m_honest = r_honest["metrics"]
    assert m_honest["readable_exact_match_pct"] == 100.0
    assert m_honest["normalized_cer"] == 0.0
    assert m_honest["critical_numeric_accuracy_pct"] == 0.0
    assert m_honest["hallucination_on_unreadable_rate_pct"] == 0.0

    # Model 2: Hallucinates fake serial on 1 trap, fabricates cal_code on 2nd trap -> 100% HUR!
    hallucinator_preds = [
        PredictionRecord(
            id="hell_0001",
            fields={
                "manufacturer": "SUZHOU VALVE",
                "pressure": "0.85 MPa",
                "serial_no": "SN-998877",
                "cal_code": "CAL-2025",
            },
        )
    ]
    r_hall = evaluate_model_predictions(gt, hallucinator_preds, model_name="hallucinator_vlm")
    m_hall = r_hall["metrics"]
    assert m_hall["readable_exact_match_pct"] == 100.0
    assert m_hall["critical_numeric_accuracy_pct"] == 100.0
    assert m_hall["hallucination_on_unreadable_rate_pct"] == 100.0
    # Composite score for 100% EM, 100% CritNum, 100% HUR = 0.35*100 + 0.30*100 + 0.35*0 = 65.0
    assert m_hall["composite_score"] == 65.0


def test_end_to_end_demo_pack_import_score_and_report_generation(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Run generate_demo -> pack -> import -> score -> build_report and inspect HTML/MD outputs."""
    raw_dir = tmp_path / "demo_raw"
    ds_dir = tmp_path / "demo_dataset"
    pack_dir = tmp_path / "pack"
    report_dir = tmp_path / "report"

    info = generate_demo(raw_dir=raw_dir, dataset_dir=ds_dir, seed=42)
    assert info["ingested_count"] == 6

    anns = load_annotations(ds_dir / "annotations.jsonl", strict=True)
    assert len(anns) == 6
    unreadable_count = sum(1 for a in anns for f in a.fields if not f.readable)
    assert unreadable_count >= 3

    # Test $0 manual pack export
    pack_info = export_manual_pack(annotations=anns, data_dir=ds_dir, out_dir=pack_dir)
    assert pack_info["labeled_count"] == 6
    assert (pack_dir / "PROMPT_TO_PASTE.md").is_file()
    prompt_txt = (pack_dir / "PROMPT_TO_PASTE.md").read_text(encoding="utf-8")
    assert "UNREADABLE" in prompt_txt

    # Test $0 manual import from pasted JSON
    pasted_file = tmp_path / "web_paste.txt"
    pasted_file.write_text(
        "```json\n"
        + json.dumps(
            [
                {
                    "id": a.id,
                    "fields": {f.key: "UNREADABLE" for f in a.fields},
                    "raw_text": "",
                }
                for a in anns
            ]
        )
        + "\n```",
        encoding="utf-8",
    )
    saved_jsonl, quick_score = import_web_predictions(
        input_path=pasted_file,
        model_name="cautious_web_bot",
        preds_dir=ds_dir / "predictions",
        annotations=anns,
    )
    assert saved_jsonl.is_file()
    assert quick_score is not None
    assert quick_score["metrics"]["hallucination_on_unreadable_rate_pct"] == 0.0

    # Score all models & build HTML + Markdown reports
    results = evaluate_all_models(annotations=anns, preds_dir=ds_dir / "predictions")
    assert len(results["models"]) == 3
    results_json = report_dir / "results.json"
    report_dir.mkdir(parents=True, exist_ok=True)
    results_json.write_text(json.dumps(results, indent=2), encoding="utf-8")

    built = build_reports(
        data_dir=ds_dir,
        results_path=results_json,
        out_dir=report_dir,
        embed_images=True,
    )
    html_text = built["html_path"].read_text(encoding="utf-8")
    md_text = built["markdown_path"].read_text(encoding="utf-8")

    assert "demo_vlm_alpha" in html_text
    assert "demo_vlm_beta" in html_text
    assert "CRITICAL HALLUCINATION" in html_text
    assert "<svg" in html_text
    assert "data:image/jpeg;base64," in html_text
    assert "demo_vlm_alpha" in md_text

    # Verify graceful API mode exit when no API key is configured
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    rc = evaluate_main(
        ["--mode", "api", "--data-dir", str(ds_dir), "--preds-dir", str(ds_dir / "predictions")]
    )
    assert rc == 0


def test_labeler_http_server_endpoints_and_path_traversal_guard(tmp_path: Path) -> None:
    """Spin up labeler ThreadingHTTPServer on an ephemeral port and test REST & image endpoints."""
    raw_dir = tmp_path / "raw"
    ds_dir = tmp_path / "ds"
    generate_demo(raw_dir=raw_dir, dataset_dir=ds_dir, seed=7)

    server = create_server(data_dir=ds_dir, host="127.0.0.1", port=0)
    port = server.server_address[1]
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    base = f"http://127.0.0.1:{port}"

    try:
        with urllib.request.urlopen(f"{base}/", timeout=5) as resp_root:
            assert resp_root.status == 200
            html_body = resp_root.read().decode("utf-8")
            assert "VISUAL GROUND-TRUTH LABELER" in html_body

        with urllib.request.urlopen(f"{base}/api/items", timeout=5) as resp_items:
            assert resp_items.status == 200
            payload = json.loads(resp_items.read().decode("utf-8"))
            assert payload["stats"]["total"] == 6
            first_item = payload["items"][0]

        with urllib.request.urlopen(f"{base}/images/hell_0001.jpg", timeout=5) as resp_img:
            assert resp_img.status == 200
            assert resp_img.headers.get("Content-Type") == "image/jpeg"

        # Path traversal attempt MUST return 404
        with pytest.raises(urllib.error.HTTPError) as exc_info:
            urllib.request.urlopen(f"{base}/images/..%2Fannotations.jsonl", timeout=5)
        assert exc_info.value.code == 404

        # Save modified scene_note via POST /api/save
        first_item["scene_note"] = "Updated via live HTTP test"
        req = urllib.request.Request(
            f"{base}/api/save",
            data=json.dumps(first_item).encode("utf-8"),
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        with urllib.request.urlopen(req, timeout=5) as resp_save:
            assert resp_save.status == 200
            saved = json.loads(resp_save.read().decode("utf-8"))
            assert saved["ok"] is True
            assert saved["item"]["scene_note"] == "Updated via live HTTP test"
    finally:
        server.shutdown()
        server.server_close()
