import json
from pathlib import Path

from katopu_core.omega_engine import apply_editspec
from katopu_policy.evaluator import PolicyEvaluator
from katopu_shared.contract_utils import make_editspec


def test_legacy_prefix_delete_normalizes_to_editop():
    spec = make_editspec(
        op="PREFIX_DELETE",
        params={"n": 2},
        intent_norm="ilk 2 baz sil",
        strict_mode=True,
    )
    res = apply_editspec(sequence="ATGC", spec=spec, strict_mode=True)
    assert res["after"] == "GC"


def test_canonical_editop_dict_applies_insertion():
    spec = {
        "schema": "katopu.editspec.v1",
        "spec_version": "1.1",
        "op": {"type": "insertion", "i": 2, "seq": "TT"},
        "params": {},
        "normalization": {"intent_norm": "insert"},
        "strict_mode": True,
        "errors": [],
    }
    res = apply_editspec(sequence="ACGT", spec=spec, strict_mode=True)
    assert res["after"] == "ACTTGT"


def test_policy_insert_len_checks_seq_and_insert(tmp_path: Path):
    policy_path = tmp_path / "policy.json"
    policy_obj = {
        "rules": {
            "max_sequence_len": 200000,
            "max_insert_len": 2,
            "allow_ops": ["insertion"],
            "deny_intent_regex": [],
            "redact_sequences_in_logs": True,
        }
    }
    policy_path.write_text(json.dumps(policy_obj, ensure_ascii=False), encoding="utf-8")
    pe = PolicyEvaluator(base_path=str(policy_path))

    ok, _ = pe.allow_op({"type": "insertion", "i": 1, "seq": "AAA"})
    assert ok is False

    ok, _ = pe.allow_op({"type": "insertion", "i": 1, "insert": "AAA"})
    assert ok is False
