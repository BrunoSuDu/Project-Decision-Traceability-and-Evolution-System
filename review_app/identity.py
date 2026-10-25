"""Proposed, opt-in canonical identity. A/C must review it before adopting it."""

import hashlib
import json

ALGORITHM = "b-canonical-json-v1"


def canonical_digest(value):
    # UTF-8; sorted object keys; array order preserved; no Unicode normalization.
    encoded = json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"), allow_nan=False)
    return hashlib.sha256(encoded.encode("utf-8")).hexdigest()


def analysis_identity(change_set, evidence, configuration):
    change = {k: v for k, v in change_set.items() if k != "input_digest"}
    selected = sorted(evidence, key=lambda item: item["id"])
    if len({item["id"] for item in selected}) != len(selected) or set(change_set["evidence_ids"]) != {item["id"] for item in selected}:
        raise ValueError("Every selected evidence identity must occur exactly once")
    input_digest = canonical_digest({"algorithm": ALGORITHM, "change_set": change, "evidence": selected})
    config_digest = canonical_digest({"algorithm": ALGORITHM, "configuration":
                                     {k: v for k, v in configuration.items() if k != "actual_model"}})
    analysis_key = canonical_digest({"algorithm": ALGORITHM, "input_digest": input_digest, "config_digest": config_digest})
    return {"key_algorithm": ALGORITHM, "input_digest": input_digest, "config_digest": config_digest,
            "analysis_key": analysis_key}
