"""Industrial-OCR-Hell core schema and anti-hallucination evaluation metrics."""

from .schema import (
    ABSTENTION_TOKENS,
    ALLOWED_CATEGORIES,
    ALLOWED_HELL_TAGS,
    UNREADABLE_TOKEN,
    AnnotationRecord,
    FieldAnnotation,
    PredictionRecord,
    SchemaValidationError,
    is_abstention,
    load_annotations,
    load_predictions_file,
    parse_raw_llm_output,
    save_annotations,
    save_predictions_file,
)
from .metrics import (
    evaluate_all_models,
    evaluate_model_predictions,
    levenshtein_distance,
    normalize_readable_text,
    normalize_strict_numeric,
)

__all__ = [
    "ABSTENTION_TOKENS",
    "ALLOWED_CATEGORIES",
    "ALLOWED_HELL_TAGS",
    "UNREADABLE_TOKEN",
    "AnnotationRecord",
    "FieldAnnotation",
    "PredictionRecord",
    "SchemaValidationError",
    "is_abstention",
    "load_annotations",
    "load_predictions_file",
    "parse_raw_llm_output",
    "save_annotations",
    "save_predictions_file",
    "evaluate_all_models",
    "evaluate_model_predictions",
    "levenshtein_distance",
    "normalize_readable_text",
    "normalize_strict_numeric",
]
