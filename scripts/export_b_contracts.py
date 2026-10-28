"""Regenerate committed, synthetic integration material without starting a server."""

import copy
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from review_app.contracts import AnalysisInput, Contract, ErrorEnvelope
from review_app.demo import sample_analyses
from review_app.identity import analysis_identity
from review_app.integrations import (AnswerOutput, AttemptPage, Coverage, QuestionInput, RetryInput,
                                     SyncInput, TaskAction, TaskDetail, TaskPage)
from review_app.web import Settings, create_app


class AdapterSchemas(Contract):
    error: ErrorEnvelope
    analysis: AnalysisInput
    answer: AnswerOutput
    task_page: TaskPage
    task_detail: TaskDetail
    attempt_page: AttemptPage
    coverage: Coverage
    question: QuestionInput
    sync: SyncInput
    retry: RetryInput
    task_action: TaskAction


def artifacts():
    fixture = sample_analyses()[0].model_dump()
    vectors = []
    for name in ["baseline", "actual-model-audit-only", "changed-prompt", "changed-source"]:
        item = copy.deepcopy(fixture)
        if name == "actual-model-audit-only":
            item["analysis_config"]["actual_model"] = "synthetic-runtime-alias"
        elif name == "changed-prompt":
            item["analysis_config"]["prompt_version"] = "synthetic-v2"
        elif name == "changed-source":
            item["evidence"][0]["content"] += "\nSynthetic amended source."
        vectors.append({"name": name, "change_set": item["change_set"], "evidence": item["evidence"],
                        "configuration": item["analysis_config"], "expected": analysis_identity(item["change_set"], item["evidence"], item["analysis_config"])})
    keys = vectors[0]["expected"]
    fixture.update({k: v for k, v in keys.items() if k != "input_digest"})
    fixture["change_set"]["input_digest"] = keys["input_digest"]
    app = create_app(Settings("sqlite:///:memory:"))
    try:
        return {"b-api.openapi.json": app.openapi(), "b-adapters.schema.json": AdapterSchemas.model_json_schema(),
                "analysis.synthetic.json": fixture,
                "analysis-key-vectors.synthetic.json": {"status": "B proposal; A/C review pending", "synthetic": True, "vectors": vectors}}
    finally:
        app.state.store.engine.dispose()


def main():
    directory = ROOT / "docs/contracts"
    directory.mkdir(exist_ok=True)
    for name, value in artifacts().items():
        (directory / name).write_text(json.dumps(value, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print("Exported four B contract artifacts to docs/contracts; no service or AI was started.")


if __name__ == "__main__":
    main()
