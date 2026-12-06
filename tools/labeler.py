#!/usr/bin/env python3
"""Zero-build local web visual labeler for Industrial-OCR-Hell.

Usage:
    python tools/labeler.py --data-dir data --port 8765
"""

from __future__ import annotations

import argparse
import json
import mimetypes
import sys
import threading
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any
from urllib.parse import unquote, urlparse

REPO_ROOT = Path(__file__).resolve().parents[1]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from src.schema import (
    ALLOWED_CATEGORIES,
    ALLOWED_HELL_TAGS,
    UNREADABLE_TOKEN,
    AnnotationRecord,
    SchemaValidationError,
    load_annotations,
    save_annotations,
)

LABELER_HTML = r"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Industrial-OCR-Hell // Visual Labeler</title>
<style>
  :root {
    --bg: #0d1014;
    --panel: #151a21;
    --panel-alt: #1b222c;
    --border: #2b3544;
    --text: #e6edf3;
    --muted: #8b98a9;
    --amber: #f59e0b;
    --amber-dim: rgba(245, 158, 11, 0.16);
    --crimson: #ef4444;
    --crimson-dim: rgba(239, 68, 68, 0.18);
    --green: #10b981;
    --green-dim: rgba(16, 185, 129, 0.18);
    --mono: "JetBrains Mono", "Cascadia Mono", Consolas, monospace;
    --sans: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif;
  }
  * { box-sizing: border-box; }
  body {
    margin: 0;
    height: 100vh;
    display: flex;
    flex-direction: column;
    background: var(--bg);
    color: var(--text);
    font-family: var(--sans);
    overflow: hidden;
  }
  header {
    display: flex;
    align-items: center;
    justify-content: space-between;
    gap: 16px;
    padding: 10px 18px;
    background: var(--panel);
    border-bottom: 1px solid var(--border);
    flex-shrink: 0;
  }
  .brand {
    display: flex;
    align-items: center;
    gap: 10px;
    font-family: var(--mono);
    font-weight: 700;
    font-size: 14px;
    letter-spacing: 0.04em;
  }
  .brand-tag {
    background: var(--amber);
    color: #0b0d10;
    padding: 2px 7px;
    border-radius: 3px;
    font-size: 11px;
  }
  .progress-wrap {
    display: flex;
    align-items: center;
    gap: 12px;
    flex: 1;
    max-width: 420px;
  }
  .progress-bar {
    flex: 1;
    height: 10px;
    background: #0a0c10;
    border: 1px solid var(--border);
    border-radius: 5px;
    overflow: hidden;
  }
  .progress-fill {
    height: 100%;
    background: linear-gradient(90deg, var(--amber), var(--green));
    width: 0%;
    transition: width 0.2s ease;
  }
  .progress-label {
    font-family: var(--mono);
    font-size: 12px;
    color: var(--text);
    white-space: nowrap;
  }
  .header-controls {
    display: flex;
    align-items: center;
    gap: 8px;
  }
  button, select, input, textarea {
    font-family: inherit;
    color: var(--text);
  }
  .btn {
    background: var(--panel-alt);
    border: 1px solid var(--border);
    color: var(--text);
    padding: 6px 11px;
    border-radius: 4px;
    font-size: 12px;
    font-family: var(--mono);
    cursor: pointer;
    transition: border-color 0.15s, background 0.15s;
  }
  .btn:hover { border-color: var(--amber); }
  .btn.active {
    background: var(--amber-dim);
    border-color: var(--amber);
    color: #fbbf24;
  }
  .btn-primary {
    background: var(--amber);
    border-color: var(--amber);
    color: #0d1014;
    font-weight: 700;
  }
  .btn-primary:hover { background: #fbbf24; }
  .btn-danger {
    background: transparent;
    border-color: #4b252a;
    color: #f87171;
    padding: 5px 8px;
  }
  .btn-danger:hover { background: var(--crimson-dim); border-color: var(--crimson); }
  main {
    flex: 1;
    display: grid;
    grid-template-columns: 1.15fr 1fr;
    min-height: 0;
  }
  /* Left Pane: Image Canvas */
  .viewer-pane {
    display: flex;
    flex-direction: column;
    border-right: 1px solid var(--border);
    background: #090b0e;
    min-height: 0;
  }
  .viewer-toolbar {
    display: flex;
    align-items: center;
    justify-content: space-between;
    padding: 8px 12px;
    background: var(--panel);
    border-bottom: 1px solid var(--border);
    gap: 8px;
    flex-wrap: wrap;
  }
  .toolbar-group { display: flex; align-items: center; gap: 6px; }
  .item-select {
    background: var(--panel-alt);
    border: 1px solid var(--border);
    padding: 5px 8px;
    border-radius: 4px;
    font-family: var(--mono);
    font-size: 12px;
  }
  .canvas-stage {
    flex: 1;
    position: relative;
    overflow: hidden;
    cursor: grab;
    display: flex;
    align-items: center;
    justify-content: center;
    background-image:
      linear-gradient(rgba(255,255,255,0.025) 1px, transparent 1px),
      linear-gradient(90deg, rgba(255,255,255,0.025) 1px, transparent 1px);
    background-size: 24px 24px;
  }
  .canvas-stage.dragging { cursor: grabbing; }
  #targetImage {
    max-width: 92%;
    max-height: 92%;
    transform-origin: center center;
    user-select: none;
    -webkit-user-drag: none;
    box-shadow: 0 8px 32px rgba(0,0,0,0.65);
    border: 1px solid #2b3544;
  }
  .viewer-footer {
    padding: 7px 14px;
    font-family: var(--mono);
    font-size: 11px;
    color: var(--muted);
    border-top: 1px solid var(--border);
    background: var(--panel);
    display: flex;
    justify-content: space-between;
  }
  /* Right Pane: Form */
  .editor-pane {
    overflow-y: auto;
    padding: 16px 20px 28px;
    display: flex;
    flex-direction: column;
    gap: 16px;
  }
  .section-card {
    background: var(--panel);
    border: 1px solid var(--border);
    border-radius: 6px;
    padding: 13px 15px;
  }
  .section-title {
    font-family: var(--mono);
    font-size: 11px;
    text-transform: uppercase;
    letter-spacing: 0.08em;
    color: var(--muted);
    margin: 0 0 10px 0;
    display: flex;
    justify-content: space-between;
    align-items: center;
  }
  .grid-2 {
    display: grid;
    grid-template-columns: 1fr 1fr;
    gap: 12px;
  }
  label.field-lbl {
    display: block;
    font-size: 12px;
    color: var(--muted);
    margin-bottom: 5px;
    font-family: var(--mono);
  }
  input[type="text"], select, textarea {
    width: 100%;
    background: #0d1117;
    border: 1px solid var(--border);
    border-radius: 4px;
    padding: 7px 9px;
    font-size: 13px;
    font-family: var(--mono);
  }
  input[type="text"]:focus, select:focus, textarea:focus {
    outline: none;
    border-color: var(--amber);
  }
  .chips {
    display: flex;
    flex-wrap: wrap;
    gap: 7px;
  }
  .chip {
    font-family: var(--mono);
    font-size: 12px;
    padding: 5px 10px;
    border-radius: 999px;
    background: #0d1117;
    border: 1px solid var(--border);
    color: var(--muted);
    cursor: pointer;
    user-select: none;
  }
  .chip.selected {
    background: var(--amber-dim);
    border-color: var(--amber);
    color: #fbbf24;
    font-weight: 600;
  }
  .diff-group {
    display: flex;
    gap: 6px;
  }
  .diff-btn {
    flex: 1;
    padding: 6px 0;
    text-align: center;
    background: #0d1117;
    border: 1px solid var(--border);
    border-radius: 4px;
    font-family: var(--mono);
    font-weight: 700;
    cursor: pointer;
  }
  .diff-btn.selected {
    background: var(--amber);
    color: #0b0d10;
    border-color: var(--amber);
  }
  .kv-list {
    display: flex;
    flex-direction: column;
    gap: 8px;
  }
  .kv-row {
    display: grid;
    grid-template-columns: 1.05fr 1.35fr auto auto auto;
    gap: 7px;
    align-items: center;
    padding: 8px;
    background: #0e1319;
    border: 1px solid var(--border);
    border-radius: 5px;
  }
  .kv-row.trap-active {
    border-color: var(--crimson);
    background: rgba(239, 68, 68, 0.08);
  }
  .kv-row input.locked-unreadable {
    background: var(--crimson-dim);
    border-color: var(--crimson);
    color: #fca5a5;
    font-weight: 700;
  }
  .trap-toggle {
    display: inline-flex;
    align-items: center;
    gap: 5px;
    padding: 5px 8px;
    border-radius: 4px;
    border: 1px solid #5c2329;
    background: rgba(239, 68, 68, 0.1);
    color: #fca5a5;
    font-family: var(--mono);
    font-size: 11px;
    cursor: pointer;
    white-space: nowrap;
  }
  .trap-toggle input { accent-color: var(--crimson); margin: 0; }
  .crit-toggle {
    display: inline-flex;
    align-items: center;
    gap: 4px;
    padding: 5px 7px;
    border-radius: 4px;
    border: 1px solid var(--border);
    font-family: var(--mono);
    font-size: 11px;
    color: var(--muted);
    cursor: pointer;
    white-space: nowrap;
  }
  .status-pill {
    font-family: var(--mono);
    font-size: 11px;
    padding: 3px 8px;
    border-radius: 999px;
  }
  .status-pill.done { background: var(--green-dim); color: #34d399; border: 1px solid var(--green); }
  .status-pill.todo { background: #1f2937; color: var(--muted); border: 1px solid var(--border); }
  .save-bar {
    display: flex;
    align-items: center;
    justify-content: space-between;
    gap: 12px;
    padding-top: 4px;
  }
  .toast {
    position: fixed;
    bottom: 18px;
    right: 22px;
    padding: 10px 16px;
    border-radius: 5px;
    font-family: var(--mono);
    font-size: 12px;
    background: #111827;
    border: 1px solid var(--green);
    color: #34d399;
    opacity: 0;
    pointer-events: none;
    transition: opacity 0.2s;
    z-index: 50;
  }
  .toast.error { border-color: var(--crimson); color: #fca5a5; }
  .toast.visible { opacity: 1; }
  .empty-state {
    padding: 40px;
    text-align: center;
    font-family: var(--mono);
    color: var(--muted);
  }
</style>
</head>
<body>
<header>
  <div class="brand">
    <span class="brand-tag">OCR-HELL</span>
    <span>VISUAL GROUND-TRUTH LABELER</span>
  </div>
  <div class="progress-wrap">
    <div class="progress-bar"><div id="progressFill" class="progress-fill"></div></div>
    <span id="progressLabel" class="progress-label">Labeled 0 / 0</span>
  </div>
  <div class="header-controls">
    <button id="filterAllBtn" class="btn active" type="button">All</button>
    <button id="filterUnlabeledBtn" class="btn" type="button">Unlabeled Only</button>
  </div>
</header>

<main id="appMain">
  <section class="viewer-pane">
    <div class="viewer-toolbar">
      <div class="toolbar-group">
        <button id="prevBtn" class="btn" type="button" title="Alt+Left">← Prev</button>
        <select id="itemSelect" class="item-select"></select>
        <button id="nextBtn" class="btn" type="button" title="Alt+Right">Next →</button>
      </div>
      <div class="toolbar-group">
        <button id="zoomOutBtn" class="btn" type="button">−</button>
        <span id="zoomBadge" style="font-family:var(--mono);font-size:12px;min-width:48px;text-align:center;">100%</span>
        <button id="zoomInBtn" class="btn" type="button">+</button>
        <button id="rotateBtn" class="btn" type="button">↻ 90°</button>
        <button id="resetViewBtn" class="btn" type="button">Reset</button>
      </div>
    </div>
    <div id="canvasStage" class="canvas-stage">
      <img id="targetImage" alt="Industrial sample" src="" />
    </div>
    <div class="viewer-footer">
      <span id="imagePathLabel">images/...</span>
      <span>Wheel: Zoom · Drag: Pan · Ctrl+S: Save · Alt+←/→: Prev/Next</span>
    </div>
  </section>

  <section class="editor-pane">
    <div class="section-card">
      <div class="section-title">
        <span>1. Scene Metadata</span>
        <span id="statusPill" class="status-pill todo">UNLABELED</span>
      </div>
      <div class="grid-2" style="margin-bottom:12px;">
        <div>
          <label class="field-lbl" for="categorySelect">Category</label>
          <select id="categorySelect"></select>
        </div>
        <div>
          <label class="field-lbl">Difficulty (1 = Clean, 5 = Extreme Hell)</label>
          <div id="difficultyGroup" class="diff-group"></div>
        </div>
      </div>
      <div style="margin-bottom:12px;">
        <label class="field-lbl">Degradation Hell Tags (Multi-select)</label>
        <div id="hellTagsChips" class="chips"></div>
      </div>
      <div>
        <label class="field-lbl" for="sceneNoteInput">Public Scene Note (No confidential location/company info)</label>
        <input id="sceneNoteInput" type="text" placeholder="e.g., Roadside water meter under midday sun glare" />
      </div>
    </div>

    <div class="section-card">
      <div class="section-title">
        <span>2. Key-Value Fields &amp; Anti-Hallucination Traps</span>
        <div style="display:flex;gap:6px;">
          <button id="presetNameplateBtn" class="btn" type="button">+ Preset Keys</button>
          <button id="addFieldBtn" class="btn" type="button">+ Add Field</button>
        </div>
      </div>
      <div id="kvList" class="kv-list"></div>
    </div>

    <div class="section-card">
      <div class="section-title">
        <span>3. Full Raw Transcription</span>
        <button id="syncRawBtn" class="btn" type="button">Sync from Fields</button>
      </div>
      <textarea id="rawTextInput" rows="3" placeholder="Full visible text in reading order (use [UNREADABLE] for destroyed segments)"></textarea>
    </div>

    <div class="save-bar">
      <label style="display:flex;align-items:center;gap:8px;font-family:var(--mono);font-size:13px;cursor:pointer;">
        <input id="labeledCheckbox" type="checkbox" style="accent-color:var(--green);width:16px;height:16px;" />
        Mark record as Labeled (Ready for evaluation)
      </label>
      <button id="saveBtn" class="btn btn-primary" type="button">Save Record (Ctrl+S)</button>
    </div>
  </section>
</main>

<div id="toast" class="toast"></div>

<script>
const state = {
  allItems: [],
  filteredIndices: [],
  pos: 0,
  unlabeledOnly: false,
  categories: [],
  hellTags: [],
  zoom: 1,
  panX: 0,
  panY: 0,
  rotation: 0,
  dragging: false,
  dragStartX: 0,
  dragStartY: 0,
  currentDifficulty: 3,
  selectedTags: new Set(),
  fields: []
};

function showToast(msg, isError = false) {
  const el = document.getElementById('toast');
  el.textContent = msg;
  el.className = 'toast visible' + (isError ? ' error' : '');
  clearTimeout(window.__toastTimer);
  window.__toastTimer = setTimeout(() => { el.className = 'toast'; }, 2400);
}

function updateTransform() {
  const img = document.getElementById('targetImage');
  img.style.transform = `translate(${state.panX}px, ${state.panY}px) scale(${state.zoom}) rotate(${state.rotation}deg)`;
  document.getElementById('zoomBadge').textContent = `${Math.round(state.zoom * 100)}%`;
}

function resetView() {
  state.zoom = 1;
  state.panX = 0;
  state.panY = 0;
  state.rotation = 0;
  updateTransform();
}

function recomputeFilter(preserveId = null) {
  state.filteredIndices = [];
  state.allItems.forEach((it, idx) => {
    if (!state.unlabeledOnly || !it.labeled) state.filteredIndices.push(idx);
  });
  if (preserveId) {
    const found = state.filteredIndices.findIndex(i => state.allItems[i].id === preserveId);
    state.pos = found >= 0 ? found : Math.min(state.pos, Math.max(0, state.filteredIndices.length - 1));
  } else {
    state.pos = Math.min(state.pos, Math.max(0, state.filteredIndices.length - 1));
  }
  const labeledCount = state.allItems.filter(x => x.labeled).length;
  const total = state.allItems.length;
  document.getElementById('progressLabel').textContent = `Labeled ${labeledCount} / ${total}`;
  document.getElementById('progressFill').style.width = total ? `${(labeledCount / total) * 100}%` : '0%';

  const sel = document.getElementById('itemSelect');
  sel.innerHTML = '';
  state.filteredIndices.forEach((origIdx, p) => {
    const item = state.allItems[origIdx];
    const opt = document.createElement('option');
    opt.value = String(p);
    opt.textContent = `${item.labeled ? '✓' : '○'} ${item.id} (${item.category})`;
    sel.appendChild(opt);
  });
}

function currentItem() {
  if (!state.filteredIndices.length) return null;
  return state.allItems[state.filteredIndices[state.pos]];
}

function renderDifficulty() {
  const wrap = document.getElementById('difficultyGroup');
  wrap.innerHTML = '';
  for (let d = 1; d <= 5; d++) {
    const b = document.createElement('button');
    b.type = 'button';
    b.className = 'diff-btn' + (state.currentDifficulty === d ? ' selected' : '');
    b.textContent = String(d);
    b.onclick = () => { state.currentDifficulty = d; renderDifficulty(); };
    wrap.appendChild(b);
  }
}

function renderTags() {
  const wrap = document.getElementById('hellTagsChips');
  wrap.innerHTML = '';
  state.hellTags.forEach(tag => {
    const chip = document.createElement('span');
    chip.className = 'chip' + (state.selectedTags.has(tag) ? ' selected' : '');
    chip.textContent = tag;
    chip.onclick = () => {
      if (state.selectedTags.has(tag)) state.selectedTags.delete(tag);
      else state.selectedTags.add(tag);
      renderTags();
    };
    wrap.appendChild(chip);
  });
}

function renderFields() {
  const list = document.getElementById('kvList');
  list.innerHTML = '';
  state.fields.forEach((f, idx) => {
    const row = document.createElement('div');
    row.className = 'kv-row' + (!f.readable ? ' trap-active' : '');

    const keyInput = document.createElement('input');
    keyInput.type = 'text';
    keyInput.placeholder = 'field_key (e.g. serial_no)';
    keyInput.value = f.key;
    keyInput.oninput = e => { f.key = e.target.value; };

    const valInput = document.createElement('input');
    valInput.type = 'text';
    valInput.placeholder = 'Ground truth value';
    if (!f.readable) {
      f.value = 'UNREADABLE';
      valInput.value = 'UNREADABLE';
      valInput.readOnly = true;
      valInput.className = 'locked-unreadable';
    } else {
      valInput.value = f.value;
      valInput.oninput = e => { f.value = e.target.value; };
    }

    const critLbl = document.createElement('label');
    critLbl.className = 'crit-toggle';
    const critCb = document.createElement('input');
    critCb.type = 'checkbox';
    critCb.checked = !!f.critical_numeric;
    critCb.onchange = e => { f.critical_numeric = e.target.checked; };
    critLbl.appendChild(critCb);
    critLbl.appendChild(document.createTextNode('Numeric/Unit'));

    const trapLbl = document.createElement('label');
    trapLbl.className = 'trap-toggle';
    trapLbl.title = 'Mark physically destroyed/obscured text so any VLM guess counts as a Critical Hallucination';
    const trapCb = document.createElement('input');
    trapCb.type = 'checkbox';
    trapCb.checked = !f.readable;
    trapCb.onchange = e => {
      const isTrap = e.target.checked;
      f.readable = !isTrap;
      if (isTrap) {
        f._prevValue = f.value !== 'UNREADABLE' ? f.value : (f._prevValue || '');
        f.value = 'UNREADABLE';
      } else {
        f.value = f._prevValue || '';
      }
      renderFields();
    };
    trapLbl.appendChild(trapCb);
    trapLbl.appendChild(document.createTextNode('幻觉陷阱 UNREADABLE'));

    const delBtn = document.createElement('button');
    delBtn.type = 'button';
    delBtn.className = 'btn btn-danger';
    delBtn.textContent = '✕';
    delBtn.onclick = () => {
      state.fields.splice(idx, 1);
      renderFields();
    };

    row.appendChild(keyInput);
    row.appendChild(valInput);
    row.appendChild(critLbl);
    row.appendChild(trapLbl);
    row.appendChild(delBtn);
    list.appendChild(row);
  });
}

function loadCurrentIntoEditor() {
  const item = currentItem();
  const img = document.getElementById('targetImage');
  if (!item) {
    img.src = '';
    document.getElementById('imagePathLabel').textContent = 'No matching items in current filter.';
    return;
  }
  document.getElementById('itemSelect').value = String(state.pos);
  resetView();
  const fname = item.image_path.split('/').pop();
  img.src = `/images/${encodeURIComponent(fname)}`;
  document.getElementById('imagePathLabel').textContent = `${item.id} · ${item.image_path}`;

  document.getElementById('categorySelect').value = item.category || 'other';
  state.currentDifficulty = item.difficulty || 3;
  renderDifficulty();

  state.selectedTags = new Set(item.hell_tags || []);
  renderTags();

  document.getElementById('sceneNoteInput').value = item.scene_note || '';
  state.fields = (item.fields && item.fields.length)
    ? item.fields.map(f => ({ ...f }))
    : [{ key: 'model', value: '', readable: true, critical_numeric: true }];
  renderFields();

  document.getElementById('rawTextInput').value = item.raw_text || '';
  document.getElementById('labeledCheckbox').checked = item.labeled !== false ? true : (item.fields && item.fields.length > 0);

  const pill = document.getElementById('statusPill');
  pill.textContent = item.labeled ? 'LABELED' : 'UNLABELED';
  pill.className = 'status-pill ' + (item.labeled ? 'done' : 'todo');
}

async function saveCurrent() {
  const item = currentItem();
  if (!item) return;
  const cleanedFields = state.fields
    .filter(f => f.key && f.key.trim().length > 0)
    .map(f => ({
      key: f.key.trim(),
      value: f.readable ? String(f.value || '').trim() : 'UNREADABLE',
      readable: !!f.readable,
      critical_numeric: !!f.critical_numeric
    }));

  const payload = {
    id: item.id,
    image_path: item.image_path,
    category: document.getElementById('categorySelect').value,
    hell_tags: Array.from(state.selectedTags),
    difficulty: state.currentDifficulty,
    scene_note: document.getElementById('sceneNoteInput').value.trim(),
    fields: cleanedFields,
    raw_text: document.getElementById('rawTextInput').value.trim(),
    labeled: document.getElementById('labeledCheckbox').checked
  };

  const res = await fetch('/api/save', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(payload)
  });
  const data = await res.json();
  if (!res.ok || !data.ok) {
    showToast(data.error || 'Failed to save annotation', true);
    return;
  }
  const origIdx = state.allItems.findIndex(x => x.id === item.id);
  if (origIdx >= 0) state.allItems[origIdx] = data.item;
  recomputeFilter(item.id);
  loadCurrentIntoEditor();
  showToast(`Saved ${item.id} (${data.stats.labeled}/${data.stats.total} labeled)`);
}

async function bootstrap() {
  const res = await fetch('/api/items');
  const data = await res.json();
  state.allItems = data.items || [];
  state.categories = data.categories || [];
  state.hellTags = data.hell_tags || [];

  const catSel = document.getElementById('categorySelect');
  catSel.innerHTML = '';
  state.categories.forEach(c => {
    const opt = document.createElement('option');
    opt.value = c;
    opt.textContent = c;
    catSel.appendChild(opt);
  });

  recomputeFilter();
  loadCurrentIntoEditor();
}

// Event Wiring
document.getElementById('prevBtn').onclick = () => {
  if (state.pos > 0) { state.pos--; loadCurrentIntoEditor(); }
};
document.getElementById('nextBtn').onclick = () => {
  if (state.pos < state.filteredIndices.length - 1) { state.pos++; loadCurrentIntoEditor(); }
};
document.getElementById('itemSelect').onchange = e => {
  state.pos = Number(e.target.value);
  loadCurrentIntoEditor();
};
document.getElementById('filterAllBtn').onclick = () => {
  const cur = currentItem();
  state.unlabeledOnly = false;
  document.getElementById('filterAllBtn').classList.add('active');
  document.getElementById('filterUnlabeledBtn').classList.remove('active');
  recomputeFilter(cur ? cur.id : null);
  loadCurrentIntoEditor();
};
document.getElementById('filterUnlabeledBtn').onclick = () => {
  const cur = currentItem();
  state.unlabeledOnly = true;
  document.getElementById('filterUnlabeledBtn').classList.add('active');
  document.getElementById('filterAllBtn').classList.remove('active');
  recomputeFilter(cur ? cur.id : null);
  loadCurrentIntoEditor();
};

document.getElementById('zoomInBtn').onclick = () => { state.zoom = Math.min(6, state.zoom * 1.25); updateTransform(); };
document.getElementById('zoomOutBtn').onclick = () => { state.zoom = Math.max(0.25, state.zoom / 1.25); updateTransform(); };
document.getElementById('rotateBtn').onclick = () => { state.rotation = (state.rotation + 90) % 360; updateTransform(); };
document.getElementById('resetViewBtn').onclick = resetView;

const stage = document.getElementById('canvasStage');
stage.addEventListener('wheel', e => {
  e.preventDefault();
  const factor = e.deltaY < 0 ? 1.15 : (1 / 1.15);
  state.zoom = Math.min(6, Math.max(0.25, state.zoom * factor));
  updateTransform();
}, { passive: false });

stage.addEventListener('mousedown', e => {
  state.dragging = true;
  state.dragStartX = e.clientX - state.panX;
  state.dragStartY = e.clientY - state.panY;
  stage.classList.add('dragging');
});
window.addEventListener('mousemove', e => {
  if (!state.dragging) return;
  state.panX = e.clientX - state.dragStartX;
  state.panY = e.clientY - state.dragStartY;
  updateTransform();
});
window.addEventListener('mouseup', () => {
  state.dragging = false;
  stage.classList.remove('dragging');
});

document.getElementById('addFieldBtn').onclick = () => {
  state.fields.push({ key: '', value: '', readable: true, critical_numeric: false });
  renderFields();
};
document.getElementById('presetNameplateBtn').onclick = () => {
  const existing = new Set(state.fields.map(f => f.key));
  [
    { key: 'model', value: '', readable: true, critical_numeric: true },
    { key: 'serial_no', value: '', readable: true, critical_numeric: true },
    { key: 'rated_param', value: '', readable: true, critical_numeric: true },
    { key: 'manufacturer', value: '', readable: true, critical_numeric: false }
  ].forEach(preset => {
    if (!existing.has(preset.key)) state.fields.push(preset);
  });
  renderFields();
};
document.getElementById('syncRawBtn').onclick = () => {
  const parts = state.fields
    .filter(f => f.key.trim())
    .map(f => f.readable ? f.value : '[UNREADABLE]');
  document.getElementById('rawTextInput').value = parts.join(' / ');
};
document.getElementById('saveBtn').onclick = saveCurrent;

window.addEventListener('keydown', e => {
  if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === 's') {
    e.preventDefault();
    saveCurrent();
  } else if (e.altKey && e.key === 'ArrowRight') {
    e.preventDefault();
    if (state.pos < state.filteredIndices.length - 1) { state.pos++; loadCurrentIntoEditor(); }
  } else if (e.altKey && e.key === 'ArrowLeft') {
    e.preventDefault();
    if (state.pos > 0) { state.pos--; loadCurrentIntoEditor(); }
  }
});

bootstrap();
</script>
</body>
</html>
"""


class LabelerState:
    """Thread-safe wrapper around annotations.jsonl on disk."""

    def __init__(self, data_dir: Path | str) -> None:
        self.data_dir = Path(data_dir).resolve()
        self.images_dir = (self.data_dir / "images").resolve()
        self.annotations_path = self.data_dir / "annotations.jsonl"
        self._lock = threading.Lock()

    def get_payload(self) -> dict[str, Any]:
        with self._lock:
            records = load_annotations(self.annotations_path, strict=False)
            items = [r.to_dict() for r in records]
            labeled_count = sum(1 for r in records if r.labeled)
            return {
                "items": items,
                "categories": list(ALLOWED_CATEGORIES),
                "hell_tags": list(ALLOWED_HELL_TAGS),
                "stats": {
                    "total": len(records),
                    "labeled": labeled_count,
                },
            }

    def save_item(self, item_data: dict[str, Any]) -> dict[str, Any]:
        updated_rec = AnnotationRecord.from_dict(item_data, strict=True)
        with self._lock:
            records = load_annotations(self.annotations_path, strict=False)
            replaced = False
            for idx, existing in enumerate(records):
                if existing.id == updated_rec.id:
                    records[idx] = updated_rec
                    replaced = True
                    break
            if not replaced:
                records.append(updated_rec)
            save_annotations(self.annotations_path, records)
            labeled_count = sum(1 for r in records if r.labeled)
            return {
                "ok": True,
                "item": updated_rec.to_dict(),
                "stats": {
                    "total": len(records),
                    "labeled": labeled_count,
                },
            }


def make_handler(state: LabelerState) -> type[BaseHTTPRequestHandler]:
    class LabelerHTTPRequestHandler(BaseHTTPRequestHandler):
        def log_message(self, fmt: str, *args: Any) -> None:
            # Keep terminal output quiet and readable
            return

        def _send_json(self, payload: dict[str, Any], status: int = HTTPStatus.OK) -> None:
            raw = json.dumps(payload, ensure_ascii=False).encode("utf-8")
            self.send_response(status)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Content-Length", str(len(raw)))
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(raw)

        def do_GET(self) -> None:  # noqa: N802
            parsed = urlparse(self.path)
            route = parsed.path

            if route in ("/", "/index.html"):
                body = LABELER_HTML.encode("utf-8")
                self.send_response(HTTPStatus.OK)
                self.send_header("Content-Type", "text/html; charset=utf-8")
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)
                return

            if route == "/api/items":
                self._send_json(state.get_payload(), status=HTTPStatus.OK)
                return

            if route.startswith("/images/"):
                rel_name = unquote(route[len("/images/") :]).lstrip("/")
                candidate = (state.images_dir / rel_name).resolve()
                # Strict path traversal guard
                if (
                    state.images_dir not in candidate.parents
                    or not candidate.is_file()
                ):
                    self._send_json(
                        {"ok": False, "error": "Image not found"},
                        status=HTTPStatus.NOT_FOUND,
                    )
                    return
                content = candidate.read_bytes()
                mime, _ = mimetypes.guess_type(candidate.name)
                self.send_response(HTTPStatus.OK)
                self.send_header("Content-Type", mime or "image/jpeg")
                self.send_header("Content-Length", str(len(content)))
                self.send_header("Cache-Control", "no-cache")
                self.end_headers()
                self.wfile.write(content)
                return

            self._send_json({"ok": False, "error": "Not found"}, status=HTTPStatus.NOT_FOUND)

        def do_POST(self) -> None:  # noqa: N802
            parsed = urlparse(self.path)
            if parsed.path != "/api/save":
                self._send_json({"ok": False, "error": "Not found"}, status=HTTPStatus.NOT_FOUND)
                return

            try:
                length = int(self.headers.get("Content-Length", "0"))
                raw_body = self.rfile.read(length).decode("utf-8")
                payload = json.loads(raw_body)
                result = state.save_item(payload)
                self._send_json(result, status=HTTPStatus.OK)
            except ( json.JSONDecodeError, SchemaValidationError, ValueError ) as exc:
                self._send_json(
                    {"ok": False, "error": str(exc)},
                    status=HTTPStatus.BAD_REQUEST,
                )

    return LabelerHTTPRequestHandler


def create_server(data_dir: Path | str, host: str = "127.0.0.1", port: int = 8765) -> ThreadingHTTPServer:
    state = LabelerState(data_dir=data_dir)
    handler_cls = make_handler(state)
    return ThreadingHTTPServer((host, port), handler_cls)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Start local zero-build Industrial-OCR-Hell visual annotation server."
    )
    parser.add_argument(
        "--data-dir",
        default="data",
        help="Dataset directory containing images/ and annotations.jsonl (default: data).",
    )
    parser.add_argument("--host", default="127.0.0.1", help="Bind host (default: 127.0.0.1).")
    parser.add_argument("--port", type=int, default=8765, help="Bind port (default: 8765).")
    args = parser.parse_args(argv)

    server = create_server(data_dir=args.data_dir, host=args.host, port=args.port)
    actual_port = server.server_address[1]
    print(f"[labeler] Serving dataset '{args.data_dir}' at http://{args.host}:{actual_port}")
    print("[labeler] Shortcuts: Ctrl+S = Save | Alt+Left/Right = Prev/Next | Press Ctrl+C to stop.")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\n[labeler] Shutting down cleanly.")
    finally:
        server.server_close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
