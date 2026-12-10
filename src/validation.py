"""JSON Schema and cross-reference validation shared by the CLI tools."""
from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from jsonschema import Draft202012Validator

from src.paper_loader import PROJECT_ROOT, block_index, load_paper, resolve_project_path

SCHEMA_FILES = {
    "paper": "paper.schema.json",
    "input": "claim_input.schema.json",
    "prediction": "prediction.schema.json",
    "annotation": "student_annotation.schema.json",
    "review": "review.schema.json",
}


class DataValidationError(ValueError):
    pass


def load_schema(kind: str) -> dict[str, Any]:
    if kind not in SCHEMA_FILES:
        raise DataValidationError(f"Unknown schema kind {kind!r}; choose from {', '.join(SCHEMA_FILES)}")
    path = PROJECT_ROOT / "schemas" / SCHEMA_FILES[kind]
    return json.loads(path.read_text(encoding="utf-8"))


def validate_instance(kind: str, instance: Any) -> list[str]:
    schema = load_schema(kind)
    validator = Draft202012Validator(schema)
    errors = sorted(validator.iter_errors(instance), key=lambda error: list(error.absolute_path))
    return [
        f"{'.'.join(str(part) for part in error.absolute_path) or '<root>'}: {error.message}"
        for error in errors
    ]


def validate_prediction(instance_id: str):
    """Return a validator enforcing the prediction contract for one instance."""

    def validate(prediction: dict[str, Any]) -> list[str]:
        errors: list[str] = []
        if prediction.get("instance_id") != instance_id:
            errors.append(f"instance_id must be {instance_id!r}")
        errors.extend(validate_instance("prediction", prediction))
        return errors

    return validate


def read_jsonl(path: str | Path) -> list[dict[str, Any]]:
    resolved = resolve_project_path(path)
    try:
        content = resolved.read_text(encoding="utf-8")
    except FileNotFoundError as exc:
        raise DataValidationError(f"File not found: {path}") from exc
    records: list[dict[str, Any]] = []
    for line_number, raw_line in enumerate(content.splitlines(), start=1):
        if not raw_line.strip():
            continue
        try:
            record = json.loads(raw_line)
        except json.JSONDecodeError as exc:
            raise DataValidationError(f"{path}:{line_number}: invalid JSON: {exc.msg}") from exc
        if not isinstance(record, dict):
            raise DataValidationError(f"{path}:{line_number}: each JSONL record must be an object")
        records.append(record)
    return records


def validate_unique_ids(records: list[dict[str, Any]], path: str | Path, field: str = "instance_id") -> list[str]:
    seen: set[str] = set()
    errors: list[str] = []
    for line_number, record in enumerate(records, start=1):
        value = record.get(field)
        if not isinstance(value, str) or not value:
            errors.append(f"{path}:{line_number}: missing non-empty {field}")
        elif value in seen:
            errors.append(f"{path}:{line_number}: duplicate {field} {value!r}")
        else:
            seen.add(value)
    return errors


def validate_record_references(kind: str, record: dict[str, Any], inputs_by_id: dict[str, dict[str, Any]] | None = None) -> list[str]:
    errors: list[str] = []
    if kind == "input":
        try:
            paper = load_paper(record["article_path"], record.get("paper_id"))
        except (KeyError, ValueError) as exc:
            return [str(exc)]
        if not paper.get("title"):
            errors.append(f"{record.get('instance_id')}: referenced paper has no title")
    elif kind == "prediction":
        instance_id = record.get("instance_id")
        source = (inputs_by_id or {}).get(instance_id)
        if source is None:
            return [f"{instance_id}: no corresponding input record"]
        try:
            paper = load_paper(source["article_path"], source.get("paper_id"))
        except (KeyError, ValueError) as exc:
            return [str(exc)]
        bids = set(block_index(paper))
        for bid in record.get("predicted_eids", []):
            if bid not in bids:
                errors.append(f"{instance_id}: predicted_eids references unknown paper bid {bid!r}")
    elif kind == "annotation":
        # Annotation IDs also refer to article block IDs. The corresponding
        # input is needed to resolve the paper without duplicating its path.
        if inputs_by_id is not None:
            instance_id = record.get("instance_id")
            source = inputs_by_id.get(instance_id)
            if source is None:
                return [f"{instance_id}: no corresponding input record"]
            try:
                paper = load_paper(source["article_path"], source.get("paper_id"))
            except (KeyError, ValueError) as exc:
                return [str(exc)]
            bids = set(block_index(paper))
            for bid in record.get("supporting_eids", []):
                if bid not in bids:
                    errors.append(f"{instance_id}: supporting_eids references unknown paper bid {bid!r}")
    return errors
