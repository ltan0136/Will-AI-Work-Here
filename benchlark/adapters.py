"""Read-only projections of Inspect logs and their EEE instance exports."""

import json
from decimal import Decimal, InvalidOperation
from pathlib import Path


def _unique(pairs):
    result = {}
    for name, value in pairs:
        if name in result:
            raise ValueError(f"Duplicate JSON field {name!r}")
        result[name] = value
    return result


def _invalid_number(token):
    raise ValueError(f"Invalid JSON number {token}")


def _object(value, label):
    if type(value) is not dict:
        raise ValueError(f"{label} must be an object")
    return value


def _parse(text):
    try:
        data = json.loads(
            text,
            object_pairs_hook=_unique,
            parse_constant=_invalid_number,
            parse_float=Decimal,
        )
    except InvalidOperation as exc:
        raise ValueError("Invalid JSON decimal") from exc
    return _object(data, "JSON record")


def _text(value, label):
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"{label} must be a nonempty string")
    return value


def _score(value):
    if value is None:
        return None
    if value in ("C", "I"):
        return int(value == "C")
    if isinstance(value, (int, Decimal)) and value in (0, 1):
        return int(value)
    raise ValueError("Expected a binary score (C/I, boolean, 0/1) or null")


def read_inspect(
    path: Path,
    *,
    expected_model: str | None = None,
    expected_run_id: str | None = None,
    expected_eval_id: str | None = None,
) -> dict[tuple[str | int, int], dict]:
    """Check manifest bindings and keep each sample, including unscored attempts."""
    log = _parse(path.read_text(encoding="utf-8-sig"))
    if log.get("status", "success") != "success" or log.get("error") is not None:
        raise ValueError("Inspect log must have success status and no top-level error")
    if log.get("invalidated"):
        raise ValueError("Inspect log was invalidated")
    header = _object(log.get("eval", {}), "eval")
    expected = {"model": expected_model, "run_id": expected_run_id, "eval_id": expected_eval_id}
    for field, value in expected.items():
        if value is not None and header.get(field) != _text(value, field):
            raise ValueError(f"Inspect eval.{field} does not match the manifest")

    samples = log.get("samples")
    if type(samples) is not list:
        raise ValueError("Expected an Inspect samples array")
    observations = {}
    for sample in samples:
        _object(sample, "sample")
        identifier = sample.get("id")
        if type(identifier) is not int:
            _text(identifier, "sample id")
        epoch = sample.get("epoch")
        if type(epoch) is not int or epoch < 1:
            raise ValueError("Inspect epoch must be a positive integer")
        key = (identifier, epoch)
        if key in observations:
            raise ValueError(f"Duplicate Inspect sample {key!r}")

        error = sample.get("error") is not None
        if error:
            _object(sample["error"], "Inspect sample error")
        scores = {}
        if sample.get("scores") is not None:
            for name, score in _object(sample["scores"], "scores").items():
                _text(name, "scorer")
                value = _score(_object(score, "score").get("value"))
                scores[name] = None if error else value
        observations[key] = {"scores": scores, "error": error}
    return observations


def check_eee(
    path: Path,
    observations: dict,
    scorer: str,
    *,
    expected_eval_id: str | None = None,
    expected_model_id: str | None = None,
    expected_evaluation_id: str | None = None,
) -> dict:
    """Match a binary scorer's sample-epoch rows in Inspect's EEE 0.3.0 JSONL."""
    _text(scorer, "scorer")
    source = {(str(i), str(epoch)): row for (i, epoch), row in observations.items()}
    if len(source) != len(observations):
        raise ValueError("Inspect sample ids collide after EEE string conversion")
    known = {
        (name, key)
        for key, row in source.items()
        for name, score in row["scores"].items()
        if not row["error"] and score is not None
    }
    selected = sum(name == scorer for name, _ in known)
    if not selected:
        raise ValueError(f"No usable Inspect scores for {scorer!r}")
    identity_fields = ("evaluation_id", "model_id", "evaluation_name")
    identity = None
    delimiter = None
    results = {}
    seen = set()
    matched = set()
    other_rows = error_rows = 0
    with path.open(encoding="utf-8-sig") as stream:
        for line in stream:
            row = _parse(line)
            if row.get("schema_version") != "0.3.0":
                raise ValueError("Expected EEE 0.3.0 instance JSONL")
            current = {key: _text(row.get(key), key) for key in identity_fields}
            if identity is None:
                identity = current
                for field, expected in (
                    ("model_id", expected_model_id),
                    ("evaluation_id", expected_evaluation_id),
                ):
                    if expected is not None and current[field] != _text(expected, field):
                        raise ValueError(f"EEE {field} does not match the manifest")
            elif identity != current:
                raise ValueError("Mixed evaluation or model identities in EEE")

            result = _text(row.get("evaluation_result_id"), "evaluation_result_id")
            sep = ":" if result.endswith((":accuracy", ":mean")) else "/"
            if delimiter is None:
                delimiter = sep
                if expected_eval_id is not None:
                    prefix = (
                        current["evaluation_name"] + "/" + current["model_id"].replace("/", "_")
                    )
                    if sep != "/" or current["evaluation_id"] != prefix + "/" + _text(
                        expected_eval_id, "eval_id"
                    ):
                        raise ValueError("EEE evaluation_id cannot verify Inspect eval_id")
            elif sep != delimiter:
                raise ValueError("Mixed EEE converter formats")
            name, _, metric = result.rpartition(sep)
            if metric not in ("accuracy", "mean") or not name:
                raise ValueError(f"Unsupported EEE result {result!r}")
            if results.setdefault(name, result) != result:
                raise ValueError(f"Ambiguous EEE results for {name!r}")
            metadata = _object(row.get("metadata"), "metadata")
            key = (_text(row.get("sample_id"), "sample_id"), _text(metadata.get("epoch"), "epoch"))
            if (name, key) in seen:
                raise ValueError(f"Duplicate EEE sample {key!r} for {name!r}")
            seen.add((name, key))
            if key not in source or name not in source[key]["scores"]:
                raise ValueError(f"Unexpected EEE sample {key!r} for {name!r}")

            evaluation = _object(row.get("evaluation"), "evaluation")
            score, correct = evaluation.get("score"), evaluation.get("is_correct")
            if type(score) not in (int, Decimal) or score not in (0, 1):
                raise ValueError("EEE score must be a binary number")
            if type(correct) is not bool or correct != bool(score):
                raise ValueError("EEE is_correct conflicts with the binary score")
            error = row.get("error")
            if error is not None and not isinstance(error, str):
                raise ValueError("Invalid EEE error")
            if (error is not None) != source[key]["error"]:
                raise ValueError(f"EEE error state conflicts with Inspect at {key!r}")
            if error is None and score != source[key]["scores"][name]:
                raise ValueError(f"EEE score conflicts with Inspect at {key!r} for {name!r}")
            if error is None:
                matched.add((name, key))
            if name != scorer:
                other_rows += 1
            elif error is not None:
                error_rows += 1
    if matched != known:
        raise ValueError(f"EEE denominator mismatch: matched {len(matched)} of {len(known)}")
    return {
        "status": "matched",
        "schema_version": "0.3.0",
        **identity,
        "evaluation_result_id": results[scorer],
        "matched_rows": selected,
        "matched_scores": len(matched),
        "inspect_rows": len(source),
        "unknown_rows": len(source) - selected,
        "other_rows": other_rows,
        "error_rows": error_rows,
    }
