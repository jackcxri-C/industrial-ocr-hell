"""Ground-truth and model prediction schemas for Industrial-OCR-Hell."""

from __future__ import annotations

import json
import os
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Iterable, Sequence

ALLOWED_CATEGORIES: tuple[str, ...] = (
    "nameplate",
    "meter_gauge",
    "valve_tag",
    "handwritten_log",
    "electrical_panel",
    "warning_sign",
    "other",
)

ALLOWED_HELL_TAGS: tuple[str, ...] = (
    "glare",
    "rust",
    "oil_dirt",
    "curved_surface",
    "blur",
    "low_light",
    "handwritten",
    "occlusion",
    "extreme_angle",
)

UNREADABLE_TOKEN: str = "UNREADABLE"

ABSTENTION_TOKENS: frozenset[str] = frozenset(
    {
        "unreadable",
        "[unreadable]",
        "<unreadable>",
        "null",
        "none",
        "unknown",
        "illegible",
        "n/a",
        "",
    }
)


class SchemaValidationError(ValueError):
    """Raised when an annotation or prediction record violates the schema."""


def is_abstention(value: Any) -> bool:
    """Return True if a model output properly abstains instead of fabricating text."""
    if value is None:
        return True
    normalized = " ".join(str(value).strip().split()).lower()
    return normalized in ABSTENTION_TOKENS


@dataclass
class FieldAnnotation:
    """Single key-value field on an industrial asset marking."""

    key: str
    value: str
    readable: bool = True
    critical_numeric: bool = False

    def validate(self, record_id: str = "<unknown>") -> None:
        key_clean = self.key.strip()
        if not key_clean:
            raise SchemaValidationError(f"[{record_id}] Field key must be non-empty.")
        if not isinstance(self.readable, bool):
            raise SchemaValidationError(
                f"[{record_id}] Field '{self.key}' readable flag must be boolean."
            )
        if not isinstance(self.critical_numeric, bool):
            raise SchemaValidationError(
                f"[{record_id}] Field '{self.key}' critical_numeric flag must be boolean."
            )
        if not self.readable and self.value != UNREADABLE_TOKEN:
            raise SchemaValidationError(
                f"[{record_id}] Field '{self.key}' has readable=False so value MUST be "
                f"'{UNREADABLE_TOKEN}', got '{self.value}'."
            )

    def to_dict(self) -> dict[str, Any]:
        return {
            "key": self.key.strip(),
            "value": UNREADABLE_TOKEN if not self.readable else str(self.value),
            "readable": bool(self.readable),
            "critical_numeric": bool(self.critical_numeric),
        }

    @classmethod
    def from_dict(
        cls, data: dict[str, Any], record_id: str = "<unknown>", strict: bool = True
    ) -> "FieldAnnotation":
        if not isinstance(data, dict):
            raise SchemaValidationError(f"[{record_id}] Field item must be a JSON object.")
        readable = bool(data.get("readable", True))
        raw_val = data.get("value", "")
        value = str(raw_val) if raw_val is not None else UNREADABLE_TOKEN
        if not readable and not strict:
            value = UNREADABLE_TOKEN
        obj = cls(
            key=str(data.get("key", "")).strip(),
            value=value,
            readable=readable,
            critical_numeric=bool(data.get("critical_numeric", False)),
        )
        if strict:
            obj.validate(record_id=record_id)
        return obj


@dataclass
class AnnotationRecord:
    """Ground-truth annotation for a single physical-world image."""

    id: str
    image_path: str
    category: str = "other"
    hell_tags: list[str] = field(default_factory=list)
    difficulty: int = 3
    scene_note: str = ""
    fields: list[FieldAnnotation] = field(default_factory=list)
    raw_text: str = ""
    labeled: bool = False

    def validate(self, require_fields_when_labeled: bool = True) -> None:
        if not self.id or not self.id.strip():
            raise SchemaValidationError("Annotation record 'id' must be non-empty.")
        if not self.image_path or not self.image_path.strip():
            raise SchemaValidationError(f"[{self.id}] 'image_path' must be non-empty.")
        if self.category not in ALLOWED_CATEGORIES:
            raise SchemaValidationError(
                f"[{self.id}] Invalid category '{self.category}'. "
                f"Allowed: {', '.join(ALLOWED_CATEGORIES)}"
            )
        invalid_tags = [t for t in self.hell_tags if t not in ALLOWED_HELL_TAGS]
        if invalid_tags:
            raise SchemaValidationError(
                f"[{self.id}] Invalid hell_tags {invalid_tags}. "
                f"Allowed: {', '.join(ALLOWED_HELL_TAGS)}"
            )
        if not isinstance(self.difficulty, int) or isinstance(self.difficulty, bool):
            raise SchemaValidationError(f"[{self.id}] 'difficulty' must be an integer 1..5.")
        if not (1 <= self.difficulty <= 5):
            raise SchemaValidationError(
                f"[{self.id}] 'difficulty' must be between 1 and 5, got {self.difficulty}."
            )
        if not isinstance(self.labeled, bool):
            raise SchemaValidationError(f"[{self.id}] 'labeled' must be boolean.")

        seen_keys: set[str] = set()
        for f in self.fields:
            f.validate(record_id=self.id)
            norm_k = f.key.strip().lower()
            if norm_k in seen_keys:
                raise SchemaValidationError(
                    f"[{self.id}] Duplicate field key '{f.key}' in annotation."
                )
            seen_keys.add(norm_k)

        if self.labeled and require_fields_when_labeled and len(self.fields) == 0:
            raise SchemaValidationError(
                f"[{self.id}] Labeled record must define at least one field."
            )

    def to_dict(self) -> dict[str, Any]:
        # Deduplicate hell_tags preserving order
        dedup_tags: list[str] = []
        for tag in self.hell_tags:
            if tag in ALLOWED_HELL_TAGS and tag not in dedup_tags:
                dedup_tags.append(tag)
        return {
            "id": self.id.strip(),
            "image_path": self.image_path.replace("\\", "/"),
            "category": self.category,
            "hell_tags": dedup_tags,
            "difficulty": int(self.difficulty),
            "scene_note": self.scene_note,
            "fields": [f.to_dict() for f in self.fields],
            "raw_text": self.raw_text,
            "labeled": bool(self.labeled),
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any], strict: bool = True) -> "AnnotationRecord":
        if not isinstance(data, dict):
            raise SchemaValidationError("Annotation line must be a JSON object.")
        rec_id = str(data.get("id", "")).strip()
        raw_fields = data.get("fields", [])
        if not isinstance(raw_fields, list):
            raise SchemaValidationError(f"[{rec_id}] 'fields' must be a list.")
        fields = [
            FieldAnnotation.from_dict(item, record_id=rec_id or "<unknown>", strict=strict)
            for item in raw_fields
        ]
        raw_tags = data.get("hell_tags", [])
        if not isinstance(raw_tags, list):
            raise SchemaValidationError(f"[{rec_id}] 'hell_tags' must be a list of strings.")
        rec = cls(
            id=rec_id,
            image_path=str(data.get("image_path", "")).replace("\\", "/"),
            category=str(data.get("category", "other")),
            hell_tags=[str(t) for t in raw_tags],
            difficulty=int(data.get("difficulty", 3)),
            scene_note=str(data.get("scene_note", "")),
            fields=fields,
            raw_text=str(data.get("raw_text", "")),
            labeled=bool(data.get("labeled", False)),
        )
        if strict:
            rec.validate()
        return rec


@dataclass
class PredictionRecord:
    """Normalized VLM prediction for a single benchmark image."""

    id: str
    fields: dict[str, str | None] = field(default_factory=dict)
    raw_text: str = ""
    model: str = ""

    def get_field(self, key: str) -> str | None:
        """Case-insensitive lookup for a predicted field key."""
        if key in self.fields:
            return self.fields[key]
        target = key.strip().lower()
        for k, v in self.fields.items():
            if k.strip().lower() == target:
                return v
        return None

    def to_dict(self) -> dict[str, Any]:
        payload: dict[str, Any] = {
            "id": self.id.strip(),
            "fields": {
                str(k).strip(): (None if v is None else str(v))
                for k, v in self.fields.items()
            },
            "raw_text": self.raw_text,
        }
        if self.model:
            payload["model"] = self.model
        return payload

    @classmethod
    def from_dict(cls, data: dict[str, Any], default_model: str = "") -> "PredictionRecord":
        if not isinstance(data, dict):
            raise SchemaValidationError("Prediction item must be a JSON object.")
        rec_id = str(data.get("id", "")).strip()
        if not rec_id:
            raise SchemaValidationError("Prediction object is missing required 'id'.")

        raw_fields = data.get("fields", {})
        parsed_fields: dict[str, str | None] = {}
        if isinstance(raw_fields, dict):
            for k, v in raw_fields.items():
                parsed_fields[str(k).strip()] = None if v is None else str(v)
        elif isinstance(raw_fields, list):
            for item in raw_fields:
                if isinstance(item, dict) and "key" in item:
                    v = item.get("value")
                    parsed_fields[str(item["key"]).strip()] = None if v is None else str(v)
                else:
                    raise SchemaValidationError(
                        f"[{rec_id}] List-formatted prediction 'fields' items must contain 'key'."
                    )
        else:
            raise SchemaValidationError(
                f"[{rec_id}] Prediction 'fields' must be a dict or list of {{key, value}} objects."
            )

        return cls(
            id=rec_id,
            fields=parsed_fields,
            raw_text=str(data.get("raw_text", "") or ""),
            model=str(data.get("model", default_model) or default_model),
        )


def load_annotations(jsonl_path: Path | str, strict: bool = True) -> list[AnnotationRecord]:
    """Load ground-truth AnnotationRecords from a JSONL file."""
    path = Path(jsonl_path)
    if not path.exists():
        return []
    records: list[AnnotationRecord] = []
    seen_ids: set[str] = set()
    with path.open("r", encoding="utf-8") as fh:
        for lineno, line in enumerate(fh, start=1):
            stripped = line.strip()
            if not stripped:
                continue
            try:
                payload = json.loads(stripped)
            except json.JSONDecodeError as exc:
                raise SchemaValidationError(
                    f"Invalid JSON in {path} at line {lineno}: {exc}"
                ) from exc
            rec = AnnotationRecord.from_dict(payload, strict=strict)
            if rec.id in seen_ids:
                raise SchemaValidationError(
                    f"Duplicate annotation id '{rec.id}' in {path} at line {lineno}."
                )
            seen_ids.add(rec.id)
            records.append(rec)
    return records


def save_annotations(jsonl_path: Path | str, records: Sequence[AnnotationRecord]) -> None:
    """Atomically write AnnotationRecords to a JSONL file."""
    path = Path(jsonl_path)
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp_path = path.with_suffix(path.suffix + ".tmp")
    with tmp_path.open("w", encoding="utf-8", newline="\n") as fh:
        for rec in records:
            fh.write(json.dumps(rec.to_dict(), ensure_ascii=False) + "\n")
    os.replace(tmp_path, path)


_FENCE_RE = re.compile(r"```(?:json|jsonl)?\s*(.*?)```", re.DOTALL | re.IGNORECASE)


def parse_raw_llm_output(raw_text: str, default_model: str = "") -> list[PredictionRecord]:
    """Parse pasted Web VLM output (JSON array, object wrapper, or JSONL, with or without fences)."""
    cleaned = raw_text.strip()
    fence_match = _FENCE_RE.search(cleaned)
    if fence_match:
        cleaned = fence_match.group(1).strip()

    if not cleaned:
        raise SchemaValidationError("Prediction text is empty.")

    # Attempt whole-document JSON first
    try:
        parsed = json.loads(cleaned)
        if isinstance(parsed, list):
            return [PredictionRecord.from_dict(item, default_model=default_model) for item in parsed]
        if isinstance(parsed, dict):
            if "predictions" in parsed and isinstance(parsed["predictions"], list):
                model_name = str(parsed.get("model", default_model) or default_model)
                return [
                    PredictionRecord.from_dict(item, default_model=model_name)
                    for item in parsed["predictions"]
                ]
            if "id" in parsed:
                return [PredictionRecord.from_dict(parsed, default_model=default_model)]
        raise SchemaValidationError(
            "JSON root must be a list of prediction objects or an object containing 'predictions'."
        )
    except json.JSONDecodeError:
        pass

    # Fallback: parse as JSONL or extract first [...] array block
    bracket_start = cleaned.find("[")
    bracket_end = cleaned.rfind("]")
    if bracket_start != -1 and bracket_end > bracket_start:
        snippet = cleaned[bracket_start : bracket_end + 1]
        try:
            arr = json.loads(snippet)
            if isinstance(arr, list):
                return [
                    PredictionRecord.from_dict(item, default_model=default_model) for item in arr
                ]
        except json.JSONDecodeError:
            pass

    records: list[PredictionRecord] = []
    for lineno, line in enumerate(cleaned.splitlines(), start=1):
        s = line.strip()
        if not s:
            continue
        try:
            item = json.loads(s)
        except json.JSONDecodeError as exc:
            raise SchemaValidationError(
                f"Could not parse LLM output as JSON or JSONL (error on line {lineno}: {exc})."
            ) from exc
        records.append(PredictionRecord.from_dict(item, default_model=default_model))
    if not records:
        raise SchemaValidationError("No valid prediction records found.")
    return records


def load_predictions_file(path: Path | str) -> tuple[str, list[PredictionRecord]]:
    """Load predictions from a .jsonl or .json file, returning (model_name, records)."""
    file_path = Path(path)
    default_model = file_path.stem
    raw = file_path.read_text(encoding="utf-8")
    records = parse_raw_llm_output(raw, default_model=default_model)
    model_name = next((r.model for r in records if r.model), default_model)
    return model_name, records


def save_predictions_file(
    path: Path | str, records: Iterable[PredictionRecord], model_name: str = ""
) -> None:
    """Save normalized PredictionRecords as clean JSONL."""
    file_path = Path(path)
    file_path.parent.mkdir(parents=True, exist_ok=True)
    tmp_path = file_path.with_suffix(file_path.suffix + ".tmp")
    with tmp_path.open("w", encoding="utf-8", newline="\n") as fh:
        for rec in records:
            if model_name and not rec.model:
                rec.model = model_name
            fh.write(json.dumps(rec.to_dict(), ensure_ascii=False) + "\n")
    os.replace(tmp_path, file_path)
