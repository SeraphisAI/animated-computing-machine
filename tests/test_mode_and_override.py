import json
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from api.app.main import create_app
from katopu_policy.evaluator import PolicyEvaluator


def _mk_base_policy(path: Path) -> None:
    obj = {
        "version": "1.0",
        "rules": {
            "max_sequence_len": 200000,
            "max_insert_len": 100000,
            "allow_ops": [
                "deletion",
                "prefix_deletion",
                "suffix_deletion",
                "insertion",
                "substitution",
            ],
            "deny_intent_regex": [],
            "redact_sequences_in_logs": True,
        },
    }
    path.write_text(json.dumps(obj, ensure_ascii=False, indent=2), encoding="utf-8")


def _mk_override_policy(path: Path) -> None:
    # Tighten: allow only deletions (remove insertion).
    obj = {"rules": {"allow_ops": ["deletion", "prefix_deletion", "suffix_deletion"]}}
    path.write_text(json.dumps(obj, ensure_ascii=False, indent=2), encoding="utf-8")


def test_api_edit_apply_respects_lenient_mode(tmp_path: Path):
    # Use default policy (from repo) but a sequence that contains 'N'.
    # In strict mode, sanitize should fail; in lenient, it should pass.
    app = create_app()
    c = TestClient(app)

    spec = {
        "schema": "katopu.editspec.v1",
        "spec_version": "1.1",
        "op": {"type": "prefix_deletion", "n": 1},
        "params": {},
        "normalization": {"intent_norm": "prefix delete"},
        "strict_mode": True,
        "errors": [],
        "_meta": {},
    }

    strict = c.post("/edit/apply", json={"sequence": "ATGN", "spec": spec, "mode": "strict"}).json()
    assert strict.get("errors"), "strict should produce errors for invalid base"

    lenient = c.post("/edit/apply", json={"sequence": "ATGN", "spec": spec, "mode": "lenient"}).json()
    assert not (lenient.get("errors") or []), f"lenient should not error, got: {lenient.get('errors')}"
    assert lenient.get("after") == "TGN"


def test_policy_override_changes_effective_allow_ops(tmp_path: Path):
    base = tmp_path / "base.policy.json"
    override = tmp_path / "override.policy.json"
    _mk_base_policy(base)
    _mk_override_policy(override)

    pe = PolicyEvaluator(base_path=str(base), override_path=str(override), allow_override_relax=False)
    app = create_app(policy=pe)
    c = TestClient(app)

    info = c.get("/policy").json()
    assert info.get("override_present") is True

    # Insertion should now be blocked by override allow_ops tightening.
    spec_ins = {
        "schema": "katopu.editspec.v1",
        "spec_version": "1.1",
        "op": {"type": "insertion", "i": 1, "seq": "A"},
        "params": {},
        "normalization": {"intent_norm": "insert"},
        "strict_mode": True,
        "errors": [],
        "_meta": {},
    }

    res = c.post("/edit/apply", json={"sequence": "ATGC", "spec": spec_ins, "mode": "strict"}).json()
    assert (res.get("_policy") or {}).get("allowed") is False
    assert (res.get("errors") or [])[0].get("code") == "POLICY_BLOCK"


def test_ui_apply_payload_includes_mode():
    # Evidence-level guard: UI must forward the user's selected mode into /edit/apply.
    ui = Path(__file__).resolve().parents[1] / "ui" / "app.py"
    txt = ui.read_text(encoding="utf-8")
    assert 'apply_payload = {"sequence": sequence, "spec": spec, "mode": mode}' in txt
    assert 'payload = {"sequence": sequence, "spec": spec, "mode": mode}' in txt
