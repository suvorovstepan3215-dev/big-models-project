#!/usr/bin/env python3
"""Check completeness and referential consistency of the submission package."""
from __future__ import annotations

import argparse
import sys
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from src.paper_loader import block_index, load_paper, resolve_project_path  # noqa: E402
from src.validation import read_jsonl, validate_instance, validate_unique_ids  # noqa: E402

FILES = {
    "paper_sources": ("paper_sources.jsonl", None),
    "inputs": ("inputs.jsonl", "input"),
    "manual": ("manual.jsonl", "annotation"),
    "llm_raw": ("llm_raw.jsonl", "prediction"),
    "llm_corrected": ("llm_corrected.jsonl", "annotation"),
    "agent_raw": ("agent_raw.jsonl", "prediction"),
    "agent_corrected": ("agent_corrected.jsonl", "annotation"),
    "reviews": ("reviews.jsonl", "review"),
    "final_annotations": ("final_annotations.jsonl", "annotation"),
}


def _check_robustness(input_ids: set[str], inputs_by_id: dict[str, dict]) -> list[str]:
    errors: list[str] = []
    root = ROOT / "data" / "robustness"
    paths = {
        "inputs": root / "inputs.jsonl",
        "manifest": root / "manifest.jsonl",
        "predictions": root / "predictions.jsonl",
    }
    data: dict[str, list[dict]] = {}
    for name, path in paths.items():
        if not path.exists():
            errors.append(f"Missing robustness file: {path.relative_to(ROOT)}")
            data[name] = []
            continue
        try:
            data[name] = read_jsonl(path)
        except ValueError as exc:
            errors.append(str(exc))
            data[name] = []
        if not data[name]:
            errors.append(f"Required robustness file is empty: {path.relative_to(ROOT)}")

    variant_inputs = data["inputs"]
    manifest = data["manifest"]
    predictions = data["predictions"]
    variant_by_id = {record.get("instance_id"): record for record in variant_inputs}
    prediction_by_id = {record.get("instance_id"): record for record in predictions}
    if len(variant_by_id) != len(variant_inputs):
        errors.append("robustness inputs contain duplicate instance_id values")
    if len(prediction_by_id) != len(predictions):
        errors.append("robustness predictions contain duplicate instance_id values")

    transformations: dict[str, set[str]] = {}
    manifest_variants: set[str] = set()
    for line_number, entry in enumerate(manifest, start=1):
        source_id = entry.get("source_instance_id")
        variant_id = entry.get("variant_instance_id")
        transformation = entry.get("transformation")
        if source_id not in input_ids:
            errors.append(f"robustness manifest:{line_number}: unknown source_instance_id {source_id!r}")
        if transformation not in {"claim_paraphrase", "article_format"}:
            errors.append(f"robustness manifest:{line_number}: unsupported transformation {transformation!r}")
        if entry.get("semantic_equivalence_checked") is not True or not entry.get("checked_by"):
            errors.append(f"robustness manifest:{line_number}: semantic equivalence needs an independent check")
        if variant_id in manifest_variants:
            errors.append(f"robustness manifest:{line_number}: duplicate variant_instance_id {variant_id!r}")
        manifest_variants.add(variant_id)
        transformations.setdefault(source_id, set()).add(transformation)
        variant = variant_by_id.get(variant_id)
        source = inputs_by_id.get(source_id)
        if variant is None:
            errors.append(f"robustness manifest:{line_number}: variant input {variant_id!r} is missing")
        elif source is not None:
            if variant.get("paper_id") != source.get("paper_id"):
                errors.append(f"robustness manifest:{line_number}: variant uses a different paper_id")
            if transformation == "claim_paraphrase" and variant.get("article_path") != source.get("article_path"):
                errors.append(f"robustness manifest:{line_number}: claim paraphrase should use the original article_path")
            if transformation == "article_format" and variant.get("article_path") == source.get("article_path"):
                errors.append(f"robustness manifest:{line_number}: article_format needs a separate article_path")

    for source_id, variants in transformations.items():
        required = {"claim_paraphrase", "article_format"}
        if not required.issubset(variants):
            errors.append(f"robustness/{source_id}: expected both transformations, found {sorted(variants, key=str)}")
    if len(transformations) < 8:
        errors.append(f"robustness: {len(transformations)} source claims found; at least 8 are required")
    if manifest_variants != set(variant_by_id):
        errors.append("robustness manifest and variant inputs do not have matching variant_instance_id sets")
    if set(prediction_by_id) != set(variant_by_id):
        errors.append("robustness predictions must cover every variant input exactly once")

    for line_number, record in enumerate(variant_inputs, start=1):
        errors.extend(
            f"robustness inputs:{line_number}: {message}"
            for message in validate_instance("input", record)
        )
        try:
            load_paper(record["article_path"], record.get("paper_id"))
        except (KeyError, ValueError) as exc:
            errors.append(f"robustness inputs:{line_number}: {exc}")
    for line_number, record in enumerate(predictions, start=1):
        errors.extend(
            f"robustness predictions:{line_number}: {message}"
            for message in validate_instance("prediction", record)
        )
        variant = variant_by_id.get(record.get("instance_id"))
        if not variant:
            continue
        try:
            paper = load_paper(variant["article_path"], variant.get("paper_id"))
            bids = set(block_index(paper))
        except (KeyError, ValueError) as exc:
            errors.append(f"robustness predictions:{line_number}: {exc}")
            continue
        for bid in record.get("predicted_eids", []):
            if bid not in bids:
                errors.append(f"robustness predictions:{line_number}: unknown paper bid {bid!r}")
    return errors


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data-dir", default="data/submission")
    args = parser.parse_args()
    data_dir = resolve_project_path(args.data_dir)
    errors: list[str] = []
    contents: dict[str, list[dict]] = {}

    for name, (filename, kind) in FILES.items():
        path = data_dir / filename
        if not path.exists():
            errors.append(f"Missing required file: {path.relative_to(ROOT)}")
            continue
        if kind is None:
            try:
                records = read_jsonl(path)
            except ValueError as exc:
                errors.append(str(exc))
                continue
            if not records:
                errors.append(f"Required file is empty: {path.relative_to(ROOT)}")
            contents[name] = records
            continue
        try:
            records = read_jsonl(path)
        except ValueError as exc:
            errors.append(str(exc))
            continue
        if not records:
            errors.append(f"Required file is empty: {path.relative_to(ROOT)}")
            contents[name] = []
            continue
        errors.extend(f"{path.name}: {message}" for message in validate_unique_ids(records, path))
        for line_number, record in enumerate(records, start=1):
            errors.extend(
                f"{path.name}:{line_number}: {message}"
                for message in validate_instance(kind, record)
            )
        contents[name] = records

    inputs = contents.get("inputs", [])
    input_ids = [record.get("instance_id") for record in inputs]
    input_id_set = set(input_ids)
    inputs_by_id = {record.get("instance_id"): record for record in inputs}
    source_records = contents.get("paper_sources", [])
    source_id_list = [record.get("paper_id") for record in source_records]
    source_ids = set(source_id_list)
    if len(source_id_list) != len(source_ids):
        errors.append("paper_sources.jsonl contains duplicate paper_id values")

    if inputs:
        paper_counts = Counter(record.get("paper_id") for record in inputs)
        for paper_id, count in sorted(paper_counts.items(), key=lambda item: str(item[0])):
            if count < 6:
                errors.append(f"{paper_id}: {count} claims found; at least 6 are required per selected paper")
        missing_sources = set(paper_counts) - source_ids
        if missing_sources:
            errors.append(f"No paper_sources.jsonl entry for: {sorted(missing_sources, key=str)}")
        for record in inputs:
            try:
                load_paper(record["article_path"], record.get("paper_id"))
            except (KeyError, ValueError) as exc:
                errors.append(f"{record.get('instance_id')}: {exc}")
                continue
            # Claim source locations are audit metadata, not evidence IDs.
            if not record["claim"].get("source_location"):
                errors.append(f"{record['instance_id']}: claim.source_location is missing")

    prediction_names = {"llm_raw", "agent_raw"}
    annotation_names = {"manual", "llm_corrected", "agent_corrected", "final_annotations"}
    expected_methods = {
        "manual": "manual",
        "llm_corrected": "llm_corrected",
        "agent_corrected": "agent_corrected",
        "final_annotations": "final",
    }
    for name in prediction_names | annotation_names:
        records = contents.get(name)
        if records is None:
            continue
        ids = {record.get("instance_id") for record in records}
        if ids != input_id_set:
            missing = sorted(input_id_set - ids, key=str)
            extra = sorted(ids - input_id_set, key=str)
            errors.append(f"{name}: instance_id coverage mismatch; missing={missing}, extra={extra}")
        for record in records:
            if name in expected_methods and record.get("method") != expected_methods[name]:
                errors.append(f"{name}/{record.get('instance_id')}: method must be {expected_methods[name]!r}")
            source = inputs_by_id.get(record.get("instance_id"))
            if not source:
                continue
            try:
                paper = load_paper(source["article_path"], source.get("paper_id"))
                bids = set(block_index(paper))
            except (KeyError, ValueError) as exc:
                errors.append(f"{record.get('instance_id')}: {exc}")
                continue
            ref_field = "predicted_eids" if name in prediction_names else "supporting_eids"
            for bid in record.get(ref_field, []):
                if bid not in bids:
                    errors.append(f"{name}/{record.get('instance_id')}: unknown paper bid {bid!r}")

    for name in ("reviews",):
        records = contents.get(name, [])
        if records and {record.get("instance_id") for record in records} != input_id_set:
            errors.append("reviews: must contain one record for every input instance_id")
        for record in records:
            if record.get("author_id") == record.get("reviewer_id"):
                errors.append(f"reviews/{record.get('instance_id')}: reviewer must differ from author")
            if record.get("source_checked") is not True:
                errors.append(f"reviews/{record.get('instance_id')}: source_checked must be true")

    final_records = contents.get("final_annotations", [])
    for record in final_records:
        if record.get("method") != "final":
            errors.append(f"final_annotations/{record.get('instance_id')}: method must be 'final'")
        if record.get("review_status") not in {"agreed", "resolved"}:
            errors.append(f"final_annotations/{record.get('instance_id')}: review_status must be agreed/resolved")
        if not record.get("reviewer_id") or record.get("reviewer_id") == record.get("annotator_id"):
            errors.append(f"final_annotations/{record.get('instance_id')}: final reviewer must be another participant")

    errors.extend(_check_robustness(input_id_set, inputs_by_id))

    if errors:
        print("Submission is incomplete or invalid:")
        for error in errors:
            print(f"- {error}")
        return 1
    print(f"Submission OK: {len(inputs)} claims, {len(Counter(r['paper_id'] for r in inputs))} papers, all required files complete.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
