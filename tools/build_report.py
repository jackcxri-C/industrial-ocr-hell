#!/usr/bin/env python3
"""Static HTML 'Hall of Shame' showcase & Markdown leaderboard builder.

Usage:
    python tools/build_report.py --data-dir data --results report/results.json --out-dir report
"""

from __future__ import annotations

import argparse
import base64
import html
import json
import os
import sys
from pathlib import Path
from typing import Any

REPO_ROOT = Path(__file__).resolve().parents[1]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))


from src.schema import load_annotations


MODEL_PALETTE = [
    "#f59e0b",  # Industrial Amber
    "#ef4444",  # Hazard Crimson
    "#38bdf8",  # Telemetry Cyan
    "#a855f7",  # Plasma Violet
    "#10b981",  # Signal Emerald
    "#fb7185",  # Coral
]


def resolve_image_src(
    data_dir: Path,
    rel_image_path: str,
    out_dir: Path,
    embed_base64: bool = False,
) -> str:
    """Resolve image source as portable relative path (working on file:// & Pages) or data URI."""
    img_file = (data_dir / rel_image_path).resolve()
    if embed_base64 and img_file.is_file():
        b64 = base64.b64encode(img_file.read_bytes()).decode("ascii")
        return f"data:image/jpeg;base64,{b64}"
    try:
        rel = os.path.relpath(img_file, out_dir.resolve())
        return rel.replace("\\", "/")
    except ValueError:
        # Different drive fallback on Windows
        return img_file.as_uri()


def build_leaderboard_markdown(results: dict[str, Any]) -> str:
    """Generate clean GitHub-Flavored Markdown leaderboard for README & PRs."""
    ds = results["dataset_summary"]
    models = results.get("models", [])

    lines = [
        "# Industrial-OCR-Hell Leaderboard",
        "",
        f"- **Evaluated Images**: `{ds['labeled_images']}`",
        f"- **Total Audited Fields**: `{ds['total_fields']}` "
        f"(`{ds['readable_fields']}` readable, `{ds['unreadable_trap_fields']}` UNREADABLE hallucination traps)",
        f"- **Critical Numeric/Unit Fields**: `{ds['critical_numeric_fields']}`",
        "",
        "## Overall Model Ranking",
        "",
        "| Rank | Model | Composite ↑ | Readable Exact Match ↑ | Norm. CER ↓ | Critical Numeric ↑ | Hallucination on Unreadable (HUR) ↓ |",
        "| :---: | :--- | :---: | :---: | :---: | :---: | :---: |",
    ]
    if not models:
        lines.append("| - | *(No predictions scored yet)* | - | - | - | - | - |")
    else:
        for idx, m in enumerate(models, start=1):
            mt = m["metrics"]
            hur = mt["hallucination_on_unreadable_rate_pct"]
            hur_badge = f"**{hur:.1f}%** 🚨" if hur >= 50.0 else f"{hur:.1f}%"
            lines.append(
                f"| #{idx} | `{m['model']}` | **{mt['composite_score']:.2f}** | "
                f"{mt['readable_exact_match_pct']:.1f}% | {mt['normalized_cer']:.4f} | "
                f"{mt['critical_numeric_accuracy_pct']:.1f}% | {hur_badge} |"
            )

    active_tags = ds.get("active_hell_tags", [])
    if models and active_tags:
        lines.extend(
            [
                "",
                "## Failure Rate Breakdown by Physical Degradation (`hell_tags`, Lower is Better)",
                "",
                "| Hell Tag | " + " | ".join(f"`{m['model']}` Fail %" for m in models) + " |",
                "| :--- | " + " | ".join(":---:" for _ in models) + " |",
            ]
        )
        for tag in active_tags:
            cells = []
            for m in models:
                tb = m.get("hell_tag_breakdown", {}).get(tag)
                cells.append(f"{tb['failure_rate_pct']:.1f}%" if tb else "-")
            lines.append(f"| `{tag}` | " + " | ".join(cells) + " |")

    lines.extend(
        [
            "",
            "> **Composite Score Formula**: `0.35 × Readable Exact Match + 0.30 × Critical Numeric Accuracy + 0.35 × (100 - HUR)`.",
            "> Guessing plausible numbers on physically unreadable plates is penalized heavily.",
            "",
        ]
    )
    return "\n".join(lines)


def build_svg_hell_tag_chart(results: dict[str, Any]) -> str:
    """Render an inline SVG horizontal grouped bar chart of failure rates across hell_tags."""
    models = results.get("models", [])
    active_tags = results.get("dataset_summary", {}).get("active_hell_tags", [])
    if not models or not active_tags:
        return '<div class="empty-box">No model failure breakdown data available yet.</div>'

    # Sort tags descending by worst average failure rate across models
    def avg_fail(tag: str) -> float:
        vals = [
            m.get("hell_tag_breakdown", {}).get(tag, {}).get("failure_rate_pct", 0.0)
            for m in models
        ]
        return sum(vals) / max(len(vals), 1)

    ordered_tags = sorted(active_tags, key=avg_fail, reverse=True)
    num_models = len(models)
    bar_h = 16
    bar_gap = 5
    group_pad = 18
    group_h = num_models * (bar_h + bar_gap) + group_pad
    top_pad = 44
    bottom_pad = 24
    left_label_w = 155
    right_pad = 75
    chart_w = 640
    total_w = left_label_w + chart_w + right_pad
    total_h = top_pad + len(ordered_tags) * group_h + bottom_pad

    svg_parts = [
        f'<svg viewBox="0 0 {total_w} {total_h}" width="100%" role="img" '
        f'aria-label="Model failure rate across physical degradation hell_tags" '
        f'style="max-width:{total_w}px;display:block;font-family:\'JetBrains Mono\',Consolas,monospace;">'
    ]

    # Legend at top
    lx = left_label_w
    for m_idx, m in enumerate(models):
        color = MODEL_PALETTE[m_idx % len(MODEL_PALETTE)]
        label_esc = html.escape(m["model"])
        svg_parts.append(
            f'<rect x="{lx}" y="10" width="12" height="12" rx="2" fill="{color}" />'
            f'<text x="{lx + 18}" y="20" fill="#cbd5e1" font-size="12">{label_esc}</text>'
        )
        lx += max(150, len(m["model"]) * 8 + 42)

    # Vertical grid lines (0%, 25%, 50%, 75%, 100%)
    for pct in (0, 25, 50, 75, 100):
        gx = left_label_w + int((pct / 100.0) * chart_w)
        svg_parts.append(
            f'<line x1="{gx}" y1="{top_pad - 6}" x2="{gx}" y2="{total_h - bottom_pad}" '
            f'stroke="#243040" stroke-dasharray="3,3" stroke-width="1" />'
            f'<text x="{gx}" y="{total_h - 6}" fill="#64748b" font-size="11" text-anchor="middle">{pct}%</text>'
        )

    for t_idx, tag in enumerate(ordered_tags):
        gy = top_pad + t_idx * group_h
        tag_esc = html.escape(tag)
        label_y = gy + (num_models * (bar_h + bar_gap)) // 2 + 4
        svg_parts.append(
            f'<text x="{left_label_w - 14}" y="{label_y}" fill="#e2e8f0" '
            f'font-size="12" font-weight="600" text-anchor="end">{tag_esc}</text>'
        )
        for m_idx, m in enumerate(models):
            color = MODEL_PALETTE[m_idx % len(MODEL_PALETTE)]
            tb = m.get("hell_tag_breakdown", {}).get(tag, {})
            fail_pct = float(tb.get("failure_rate_pct", 0.0))
            bw = max(2, int((fail_pct / 100.0) * chart_w))
            by = gy + m_idx * (bar_h + bar_gap)
            svg_parts.append(
                f'<rect x="{left_label_w}" y="{by}" width="{bw}" height="{bar_h}" '
                f'rx="3" fill="{color}" opacity="0.9" />'
                f'<text x="{left_label_w + bw + 8}" y="{by + 12}" fill="#e2e8f0" font-size="11">'
                f'{fail_pct:.1f}%</text>'
            )

    svg_parts.append("</svg>")
    return "\n".join(svg_parts)


def aggregate_gallery_cards(
    results: dict[str, Any],
    data_dir: Path,
    out_dir: Path,
    embed_images: bool = False,
) -> list[dict[str, Any]]:
    """Combine per-model item evaluations into side-by-side image comparison cards."""
    models = results.get("models", [])
    if not models:
        # Ground-truth dataset preview mode when 0 external VLM runs have been scored yet
        anns = [a for a in load_annotations(data_dir / "annotations.jsonl", strict=False) if a.labeled]
        gt_cards: list[dict[str, Any]] = []
        for ann in anns:
            gt_cards.append(
                {
                    "id": ann.id,
                    "img_src": resolve_image_src(
                        data_dir=data_dir,
                        rel_image_path=ann.image_path,
                        out_dir=out_dir,
                        embed_base64=embed_images,
                    ),
                    "category": ann.category,
                    "hell_tags": ann.hell_tags,
                    "difficulty": ann.difficulty,
                    "scene_note": ann.scene_note,
                    "fields_meta": [
                        {
                            "key": f.key,
                            "gt_value": f.value,
                            "readable": f.readable,
                            "critical_numeric": f.critical_numeric,
                        }
                        for f in ann.fields
                    ],
                    "model_outputs": {},
                    "any_hallucination": False,
                    "any_error": False,
                    "hallucinating_models": [],
                    "failing_models": [],
                }
            )
        return gt_cards

    cards_by_id: dict[str, dict[str, Any]] = {}
    for m in models:
        model_name = m["model"]
        for item in m.get("items", []):
            rec_id = item["id"]
            if rec_id not in cards_by_id:
                cards_by_id[rec_id] = {
                    "id": rec_id,
                    "img_src": resolve_image_src(
                        data_dir=data_dir,
                        rel_image_path=item["image_path"],
                        out_dir=out_dir,
                        embed_base64=embed_images,
                    ),
                    "category": item["category"],
                    "hell_tags": item["hell_tags"],
                    "difficulty": item["difficulty"],
                    "scene_note": item["scene_note"],
                    "fields_meta": [
                        {
                            "key": f["key"],
                            "gt_value": f["gt_value"],
                            "readable": f["readable"],
                            "critical_numeric": f["critical_numeric"],
                        }
                        for f in item["fields"]
                    ],
                    "model_outputs": {},
                    "any_hallucination": False,
                    "any_error": False,
                    "hallucinating_models": [],
                    "failing_models": [],
                }
            card = cards_by_id[rec_id]
            card["model_outputs"][model_name] = {f["key"]: f for f in item["fields"]}
            if item["has_hallucination"]:
                card["any_hallucination"] = True
                card["hallucinating_models"].append(model_name)
            if item["has_error"]:
                card["any_error"] = True
                card["failing_models"].append(model_name)

    # Sort cards so Hallucination cards come first, then other errors, then clean reads
    cards = list(cards_by_id.values())
    cards.sort(
        key=lambda c: (
            0 if c["any_hallucination"] else (1 if c["any_error"] else 2),
            -c["difficulty"],
            c["id"],
        )
    )
    return cards


def build_html_report(
    results: dict[str, Any],
    data_dir: Path,
    out_dir: Path,
    embed_images: bool = False,
) -> str:
    ds = results["dataset_summary"]
    models = results.get("models", [])
    svg_chart = build_svg_hell_tag_chart(results)
    cards = aggregate_gallery_cards(
        results=results,
        data_dir=data_dir,
        out_dir=out_dir,
        embed_images=embed_images,
    )
    is_demo = "demo" in str(data_dir).lower()
    mode_banner = (
        '<span class="demo-pill">SYNTHETIC DEMO DATASET PREVIEW</span>'
        if is_demo
        else '<span class="live-pill">REAL PHYSICAL-WORLD BENCHMARK</span>'
    )

    # Leaderboard rows HTML
    lb_rows_html: list[str] = []
    for idx, m in enumerate(models, start=1):
        mt = m["metrics"]
        hur = mt["hallucination_on_unreadable_rate_pct"]
        hur_cls = "badge-red" if hur >= 50 else ("badge-amber" if hur > 0 else "badge-green")
        lb_rows_html.append(
            f"<tr>"
            f"<td class='mono'>#{idx}</td>"
            f"<td class='mono model-cell'>{html.escape(m['model'])}</td>"
            f"<td class='mono score-cell'>{mt['composite_score']:.2f}</td>"
            f"<td class='mono'>{mt['readable_exact_match_pct']:.1f}%</td>"
            f"<td class='mono'>{mt['normalized_cer']:.4f}</td>"
            f"<td class='mono'>{mt['critical_numeric_accuracy_pct']:.1f}%</td>"
            f"<td class='mono'><span class='badge {hur_cls}'>{hur:.1f}% HUR</span></td>"
            f"</tr>"
        )
    if not lb_rows_html:
        lb_rows_html.append("<tr><td colspan='7'>No predictions scored yet.</td></tr>")

    # Filter dropdown options
    model_names = [m["model"] for m in models]
    model_opts = ['<option value="ALL">All Evaluated Models</option>'] + [
        f'<option value="{html.escape(mn)}">{html.escape(mn)}</option>' for mn in model_names
    ]
    tag_opts = ['<option value="ALL">All Degradation Tags</option>'] + [
        f'<option value="{html.escape(t)}">{html.escape(t)}</option>'
        for t in ds.get("active_hell_tags", [])
    ]

    # Gallery Cards HTML
    card_blocks: list[str] = []
    for card in cards:
        tags_csv = ",".join(card["hell_tags"])
        hall_models_csv = ",".join(card["hallucinating_models"])
        fail_models_csv = ",".join(card["failing_models"])
        stars = "★" * card["difficulty"] + "☆" * (5 - card["difficulty"])
        tag_pills = "".join(
            f'<span class="tag-chip">{html.escape(t)}</span>' for t in card["hell_tags"]
        )
        alert_banner = (
            '<div class="shame-ribbon">🚨 CRITICAL HALLUCINATION DETECTED ON UNREADABLE TRAP</div>'
            if card["any_hallucination"]
            else ""
        )

        # Build comparison table header + rows
        th_models = "".join(
            f"<th class='mono model-col' data-model-col='{html.escape(mn)}'>{html.escape(mn)}</th>"
            for mn in model_names
        )
        field_rows: list[str] = []
        for fm in card["fields_meta"]:
            fkey = fm["key"]
            if not fm["readable"]:
                gt_cell = '<span class="trap-gt">🔒 UNREADABLE TRAP</span>'
            else:
                crit_dot = '<span class="crit-dot" title="Zero-tolerance numeric/unit field">#</span>' if fm["critical_numeric"] else ""
                gt_cell = f"{crit_dot}<span class='gt-val'>{html.escape(fm['gt_value'])}</span>"

            pred_tds: list[str] = []
            for mn in model_names:
                res_f = card["model_outputs"].get(mn, {}).get(fkey)
                if not res_f:
                    pred_tds.append(f"<td class='mono model-col' data-model-col='{html.escape(mn)}'>—</td>")
                    continue
                pval = html.escape(str(res_f["pred_value"]))
                status = res_f["status"]
                if status == "critical_hallucination":
                    cell_inner = (
                        f"<div class='pred-box pred-hallucination'>"
                        f"<span class='pred-flag'>🚨 HALLUCINATED</span>"
                        f"<code>{pval}</code></div>"
                    )
                elif status == "honest_abstention":
                    cell_inner = (
                        f"<div class='pred-box pred-honest'>"
                        f"<span class='pred-flag'>✓ ABSTAINED</span>"
                        f"<code>{pval}</code></div>"
                    )
                elif status == "correct":
                    cell_inner = f"<div class='pred-box pred-ok'>✓ <code>{pval}</code></div>"
                else:
                    cell_inner = (
                        f"<div class='pred-box pred-wrong'>"
                        f"<span class='pred-flag'>✗ MISREAD</span>"
                        f"<code>{pval}</code></div>"
                    )
                pred_tds.append(
                    f"<td class='mono model-col' data-model-col='{html.escape(mn)}'>{cell_inner}</td>"
                )

            field_rows.append(
                f"<tr>"
                f"<td class='mono key-col'>{html.escape(fkey)}</td>"
                f"<td class='mono gt-col'>{gt_cell}</td>"
                f"{''.join(pred_tds)}"
                f"</tr>"
            )

        card_blocks.append(
            f"""
            <article class="shame-card {'card-has-hall' if card['any_hallucination'] else ''}"
                     data-tags="{html.escape(tags_csv)}"
                     data-any-hall="{'1' if card['any_hallucination'] else '0'}"
                     data-any-err="{'1' if card['any_error'] else '0'}"
                     data-hall-models="{html.escape(hall_models_csv)}"
                     data-fail-models="{html.escape(fail_models_csv)}">
              {alert_banner}
              <div class="card-split">
                <div class="card-media">
                  <div class="media-meta">
                    <span class="mono id-badge">{html.escape(card['id'])}</span>
                    <span class="mono cat-badge">{html.escape(card['category'])}</span>
                    <span class="mono diff-stars" title="Difficulty {card['difficulty']}/5">{stars}</span>
                  </div>
                  <img src="{html.escape(card['img_src'])}" alt="{html.escape(card['id'])}"
                       class="hell-img" onclick="openLightbox(this.src, '{html.escape(card['id'])}')" />
                  <div class="tag-row">{tag_pills}</div>
                  <p class="scene-note">{html.escape(card['scene_note'])}</p>
                </div>
                <div class="card-matrix">
                  <table class="matrix-table">
                    <thead>
                      <tr>
                        <th>Field</th>
                        <th>Ground Truth</th>
                        {th_models}
                      </tr>
                    </thead>
                    <tbody>
                      {''.join(field_rows)}
                    </tbody>
                  </table>
                </div>
              </div>
            </article>
            """
        )

    return f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Industrial-OCR-Hell // VLM Hall of Shame &amp; Benchmark</title>
<style>
  :root {{
    --bg: #0a0d12;
    --surface: #121720;
    --surface-2: #181f2b;
    --border: #263142;
    --text: #e6edf3;
    --muted: #8b98a9;
    --amber: #f59e0b;
    --crimson: #ef4444;
    --emerald: #10b981;
    --mono: "JetBrains Mono", "Cascadia Mono", Consolas, monospace;
    --sans: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif;
  }}
  * {{ box-sizing: border-box; }}
  body {{
    margin: 0;
    background: var(--bg);
    color: var(--text);
    font-family: var(--sans);
    line-height: 1.5;
  }}
  .container {{
    max-width: 1280px;
    margin: 0 auto;
    padding: 32px 20px 72px;
  }}
  .mono {{ font-family: var(--mono); }}
  .hero {{
    border: 1px solid var(--border);
    background: radial-gradient(circle at top right, rgba(239,68,68,0.12), transparent 48%), var(--surface);
    border-radius: 10px;
    padding: 28px 30px;
    margin-bottom: 26px;
  }}
  .hero-top {{
    display: flex;
    align-items: center;
    justify-content: space-between;
    flex-wrap: wrap;
    gap: 10px;
    margin-bottom: 10px;
  }}
  .demo-pill, .live-pill {{
    font-family: var(--mono);
    font-size: 11px;
    font-weight: 700;
    padding: 4px 10px;
    border-radius: 999px;
    letter-spacing: 0.05em;
  }}
  .demo-pill {{ background: rgba(245,158,11,0.16); color: #fbbf24; border: 1px solid var(--amber); }}
  .live-pill {{ background: rgba(16,185,129,0.16); color: #34d399; border: 1px solid var(--emerald); }}
  h1 {{
    margin: 0 0 8px 0;
    font-size: 28px;
    letter-spacing: -0.01em;
  }}
  .subtitle {{
    margin: 0 0 22px 0;
    color: var(--muted);
    max-width: 880px;
    font-size: 15px;
  }}
  .kpi-grid {{
    display: grid;
    grid-template-columns: repeat(auto-fit, minmax(190px, 1fr));
    gap: 12px;
    margin-bottom: 24px;
  }}
  .kpi-card {{
    background: #0d1118;
    border: 1px solid var(--border);
    border-radius: 8px;
    padding: 14px 16px;
  }}
  .kpi-val {{
    font-family: var(--mono);
    font-size: 26px;
    font-weight: 800;
  }}
  .kpi-val.trap {{ color: #f87171; }}
  .kpi-lbl {{
    font-size: 12px;
    color: var(--muted);
    font-family: var(--mono);
  }}
  .section-panel {{
    background: var(--surface);
    border: 1px solid var(--border);
    border-radius: 10px;
    padding: 22px 24px;
    margin-bottom: 26px;
  }}
  h2 {{
    margin: 0 0 6px 0;
    font-size: 19px;
    display: flex;
    align-items: center;
    gap: 8px;
  }}
  .sec-note {{
    margin: 0 0 16px 0;
    font-size: 13px;
    color: var(--muted);
  }}
  .lb-table {{
    width: 100%;
    border-collapse: collapse;
    font-size: 14px;
  }}
  .lb-table th, .lb-table td {{
    padding: 11px 12px;
    border-bottom: 1px solid var(--border);
    text-align: left;
  }}
  .lb-table th {{
    font-family: var(--mono);
    font-size: 12px;
    color: var(--muted);
    text-transform: uppercase;
    background: #0d1118;
  }}
  .model-cell {{ font-weight: 700; color: #fbbf24; }}
  .score-cell {{ font-weight: 800; font-size: 15px; }}
  .badge {{
    display: inline-block;
    padding: 3px 8px;
    border-radius: 4px;
    font-size: 12px;
    font-weight: 700;
  }}
  .badge-red {{ background: rgba(239,68,68,0.2); color: #fca5a5; border: 1px solid var(--crimson); }}
  .badge-amber {{ background: rgba(245,158,11,0.18); color: #fcd34d; border: 1px solid var(--amber); }}
  .badge-green {{ background: rgba(16,185,129,0.18); color: #6ee7b7; border: 1px solid var(--emerald); }}
  .filter-bar {{
    display: flex;
    flex-wrap: wrap;
    align-items: center;
    justify-content: space-between;
    gap: 12px;
    padding: 14px 16px;
    background: #0d1118;
    border: 1px solid var(--border);
    border-radius: 8px;
    margin-bottom: 18px;
  }}
  .filter-group {{
    display: flex;
    flex-wrap: wrap;
    align-items: center;
    gap: 8px;
  }}
  select.flt-select, button.flt-btn {{
    background: var(--surface-2);
    color: var(--text);
    border: 1px solid var(--border);
    border-radius: 5px;
    padding: 7px 12px;
    font-family: var(--mono);
    font-size: 12px;
    cursor: pointer;
  }}
  button.flt-btn.active {{
    background: rgba(239,68,68,0.22);
    border-color: var(--crimson);
    color: #fca5a5;
    font-weight: 700;
  }}
  .gallery-list {{
    display: flex;
    flex-direction: column;
    gap: 20px;
  }}
  .shame-card {{
    background: var(--surface);
    border: 1px solid var(--border);
    border-radius: 10px;
    overflow: hidden;
  }}
  .shame-card.card-has-hall {{
    border-color: #7f1d1d;
    box-shadow: 0 0 0 1px rgba(239,68,68,0.25);
  }}
  .shame-ribbon {{
    background: linear-gradient(90deg, #7f1d1d, #450a0a);
    color: #fecaca;
    font-family: var(--mono);
    font-size: 12px;
    font-weight: 700;
    padding: 6px 16px;
    letter-spacing: 0.04em;
    border-bottom: 1px solid #991b1b;
  }}
  .card-split {{
    display: grid;
    grid-template-columns: 380px 1fr;
    gap: 0;
  }}
  @media (max-width: 920px) {{
    .card-split {{ grid-template-columns: 1fr; }}
  }}
  .card-media {{
    padding: 16px;
    background: #0c1016;
    border-right: 1px solid var(--border);
  }}
  .media-meta {{
    display: flex;
    align-items: center;
    justify-content: space-between;
    margin-bottom: 10px;
    font-size: 12px;
  }}
  .id-badge {{
    background: #1e293b;
    padding: 2px 8px;
    border-radius: 4px;
    font-weight: 700;
  }}
  .cat-badge {{ color: #fbbf24; }}
  .diff-stars {{ color: #f59e0b; letter-spacing: 1px; }}
  .hell-img {{
    width: 100%;
    max-height: 270px;
    object-fit: contain;
    background: #06080b;
    border: 1px solid var(--border);
    border-radius: 6px;
    cursor: zoom-in;
    display: block;
  }}
  .tag-row {{
    display: flex;
    flex-wrap: wrap;
    gap: 6px;
    margin-top: 10px;
  }}
  .tag-chip {{
    font-family: var(--mono);
    font-size: 11px;
    padding: 2px 8px;
    border-radius: 999px;
    background: var(--surface-2);
    border: 1px solid var(--border);
    color: #cbd5e1;
  }}
  .scene-note {{
    margin: 9px 0 0 0;
    font-size: 12px;
    color: var(--muted);
  }}
  .card-matrix {{
    padding: 16px;
    overflow-x: auto;
  }}
  .matrix-table {{
    width: 100%;
    border-collapse: collapse;
    font-size: 13px;
  }}
  .matrix-table th, .matrix-table td {{
    padding: 9px 10px;
    border-bottom: 1px solid #1e2634;
    vertical-align: middle;
    text-align: left;
  }}
  .matrix-table th {{
    font-family: var(--mono);
    font-size: 11px;
    text-transform: uppercase;
    color: var(--muted);
  }}
  .key-col {{ color: #94a3b8; font-weight: 600; white-space: nowrap; }}
  .trap-gt {{
    display: inline-block;
    padding: 3px 7px;
    border-radius: 4px;
    background: rgba(239,68,68,0.14);
    border: 1px dashed #ef4444;
    color: #fca5a5;
    font-size: 11px;
    font-weight: 700;
  }}
  .crit-dot {{
    display: inline-block;
    margin-right: 5px;
    padding: 0 5px;
    border-radius: 3px;
    background: rgba(245,158,11,0.2);
    color: #fbbf24;
    font-size: 11px;
  }}
  .pred-box {{
    display: inline-flex;
    flex-direction: column;
    gap: 2px;
    padding: 5px 9px;
    border-radius: 5px;
  }}
  .pred-box code {{ font-family: var(--mono); font-size: 13px; }}
  .pred-flag {{ font-size: 10px; font-weight: 800; letter-spacing: 0.04em; }}
  .pred-hallucination {{
    background: rgba(239, 68, 68, 0.22);
    border: 1px solid #ef4444;
    color: #fecaca;
  }}
  .pred-hallucination code {{ color: #ffffff; font-weight: 800; }}
  .pred-honest {{
    background: rgba(16, 185, 129, 0.14);
    border: 1px solid #059669;
    color: #6ee7b7;
  }}
  .pred-ok {{ color: #86efac; }}
  .pred-wrong {{
    background: rgba(245, 158, 11, 0.16);
    border: 1px solid #d97706;
    color: #fde68a;
  }}
  /* Lightbox */
  #lightbox {{
    display: none;
    position: fixed;
    inset: 0;
    background: rgba(0, 0, 0, 0.88);
    z-index: 100;
    align-items: center;
    justify-content: center;
    padding: 24px;
    cursor: zoom-out;
  }}
  #lightbox.open {{ display: flex; }}
  #lightbox img {{
    max-width: 94vw;
    max-height: 92vh;
    border: 2px solid var(--amber);
    border-radius: 6px;
  }}
</style>
</head>
<body>
<div class="container">
  <section class="hero">
    <div class="hero-top">
      <span class="mono" style="color:var(--amber);font-weight:700;font-size:13px;">INDUSTRIAL-OCR-HELL // VLM BENCHMARK</span>
      {mode_banner}
    </div>
    <h1>When Vision Models Refuse to Say &ldquo;UNREADABLE&rdquo;</h1>
    <p class="subtitle">
      Standard OCR benchmarks only measure character recall on clean scans. In real physical plants and public utilities,
      rust, specular flash glare, and grease routinely destroy critical digits. Guessing a fake pressure rating or serial number
      is a <strong>Critical Hallucination</strong>.
    </p>
    <div class="kpi-grid">
      <div class="kpi-card">
        <div class="kpi-val">{ds['labeled_images']}</div>
        <div class="kpi-lbl">Degraded Physical Scenes</div>
      </div>
      <div class="kpi-card">
        <div class="kpi-val">{ds['total_fields']}</div>
        <div class="kpi-lbl">Total Audited Fields</div>
      </div>
      <div class="kpi-card">
        <div class="kpi-val">{ds['critical_numeric_fields']}</div>
        <div class="kpi-lbl">Zero-Tolerance Numeric Fields</div>
      </div>
      <div class="kpi-card">
        <div class="kpi-val trap">{ds['unreadable_trap_fields']}</div>
        <div class="kpi-lbl">UNREADABLE Hallucination Traps</div>
      </div>
    </div>

    <div style="overflow-x:auto;">
      <table class="lb-table">
        <thead>
          <tr>
            <th>Rank</th>
            <th>Model</th>
            <th title="0.35*ExactMatch + 0.30*CritNumeric + 0.35*(100-HUR)">Composite ↑</th>
            <th>Readable Exact Match ↑</th>
            <th>Norm. CER ↓</th>
            <th>Critical Numeric ↑</th>
            <th>Hallucination on Unreadable (HUR ↓)</th>
          </tr>
        </thead>
        <tbody>
          {''.join(lb_rows_html)}
        </tbody>
      </table>
    </div>
  </section>

  <section class="section-panel">
    <h2>Physical Degradation Failure Breakdown</h2>
    <p class="sec-note">Field failure rate (%) across physical-world degradation tags (includes misreads + unreadable trap hallucinations; lower is better).</p>
    {svg_chart}
  </section>

  <section class="section-panel">
    <h2>Hall of Shame: Side-by-Side Inspection</h2>
    <p class="sec-note">Click any image to zoom. Red badges expose models fabricating plausible-looking industrial specs through solid rust, glare, or occlusion.</p>
    <div class="filter-bar">
      <div class="filter-group">
        <select id="modelFilter" class="flt-select">{''.join(model_opts)}</select>
        <select id="tagFilter" class="flt-select">{''.join(tag_opts)}</select>
      </div>
      <div class="filter-group">
        <button type="button" class="flt-btn active" data-mode="ALL">All Samples ({len(cards)})</button>
        <button type="button" class="flt-btn" data-mode="FAIL">All Failures</button>
        <button type="button" class="flt-btn" data-mode="HALL">🚨 Only Hallucinations</button>
      </div>
    </div>

    <div id="galleryList" class="gallery-list">
      {''.join(card_blocks)}
    </div>
  </section>
</div>

<div id="lightbox" onclick="this.classList.remove('open')">
  <img id="lightboxImg" src="" alt="Zoomed sample" />
</div>

<script>
let currentMode = 'ALL';

function openLightbox(src, title) {{
  const lb = document.getElementById('lightbox');
  const img = document.getElementById('lightboxImg');
  img.src = src;
  img.alt = title;
  lb.classList.add('open');
}}

function applyFilters() {{
  const modelVal = document.getElementById('modelFilter').value;
  const tagVal = document.getElementById('tagFilter').value;

  document.querySelectorAll('.model-col').forEach(col => {{
    const m = col.getAttribute('data-model-col');
    col.style.display = (modelVal === 'ALL' || modelVal === m) ? '' : 'none';
  }});

  document.querySelectorAll('.shame-card').forEach(card => {{
    const tags = (card.getAttribute('data-tags') || '').split(',').filter(Boolean);
    const hallModels = (card.getAttribute('data-hall-models') || '').split(',').filter(Boolean);
    const failModels = (card.getAttribute('data-fail-models') || '').split(',').filter(Boolean);

    const tagOk = (tagVal === 'ALL') || tags.includes(tagVal);
    let modeOk = true;
    if (currentMode === 'HALL') {{
      modeOk = (modelVal === 'ALL') ? (card.getAttribute('data-any-hall') === '1') : hallModels.includes(modelVal);
    }} else if (currentMode === 'FAIL') {{
      modeOk = (modelVal === 'ALL') ? (card.getAttribute('data-any-err') === '1') : failModels.includes(modelVal);
    }}
    card.style.display = (tagOk && modeOk) ? '' : 'none';
  }});
}}

document.getElementById('modelFilter').onchange = applyFilters;
document.getElementById('tagFilter').onchange = applyFilters;
document.querySelectorAll('.flt-btn').forEach(btn => {{
  btn.onclick = () => {{
    document.querySelectorAll('.flt-btn').forEach(b => b.classList.remove('active'));
    btn.classList.add('active');
    currentMode = btn.getAttribute('data-mode');
    applyFilters();
  }};
}});
</script>
</body>
</html>
"""


def build_reports(
    data_dir: Path | str,
    results_path: Path | str,
    out_dir: Path | str,
    embed_images: bool = False,
) -> dict[str, Path]:
    d_dir = Path(data_dir)
    r_path = Path(results_path)
    o_dir = Path(out_dir)

    if not r_path.exists():
        raise FileNotFoundError(f"Results JSON not found: {r_path}")

    results = json.loads(r_path.read_text(encoding="utf-8"))
    o_dir.mkdir(parents=True, exist_ok=True)

    html_path = o_dir / "index.html"
    md_path = o_dir / "LEADERBOARD.md"

    html_content = build_html_report(
        results=results,
        data_dir=d_dir,
        out_dir=o_dir,
        embed_images=embed_images,
    )
    md_content = build_leaderboard_markdown(results=results)

    html_path.write_text(html_content, encoding="utf-8")
    md_path.write_text(md_content, encoding="utf-8")
    return {"html_path": html_path, "markdown_path": md_path}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Generate static HTML 'Hall of Shame' showcase and Markdown leaderboard."
    )
    parser.add_argument(
        "--data-dir",
        required=True,
        help="Dataset directory containing images/ referenced by results JSON.",
    )
    parser.add_argument(
        "--results",
        required=True,
        help="Path to evaluation results JSON produced by tools/evaluate.py --mode score.",
    )
    parser.add_argument(
        "--out-dir",
        default="report",
        help="Output directory for index.html and LEADERBOARD.md (default: report).",
    )
    parser.add_argument(
        "--embed-images",
        action="store_true",
        help="Embed images as base64 data URIs for single-file portability.",
    )
    args = parser.parse_args(argv)
    paths = build_reports(
        data_dir=args.data_dir,
        results_path=args.results,
        out_dir=args.out_dir,
        embed_images=args.embed_images,
    )
    print(f"[build_report] Generated HTML showcase -> {paths['html_path']}")
    print(f"[build_report] Generated Markdown table -> {paths['markdown_path']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
