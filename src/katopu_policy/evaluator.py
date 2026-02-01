from __future__ import annotations

from dataclasses import dataclass
import hashlib
import json
import os
import re
import uuid
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional, Tuple

# -----------------------------
# Policy model
# -----------------------------

OMEGA_OP_MAP = {
    "PREFIX_DELETE": "prefix_deletion",
    "SUFFIX_DELETE": "suffix_deletion",
    "POINT_MUTATION": "substitution",
}

DEFAULT_RULES: Dict[str, Any] = {
    "max_sequence_len": 200000,
    "max_insert_len": 100000,
    "allow_ops": [
        "deletion",
        "prefix_deletion",
        "suffix_deletion",
        "PREFIX_DELETE",
        "SUFFIX_DELETE",
        "POINT_MUTATION",
        "insertion",
        "substitution",
        "conditional_substitution",
    ],
    "deny_intent_regex": [
        r"(?i)\b(toxin|weapon|bioweapon|pathogen|gain[- ]of[- ]function)\b",
        r"(?i)\b(anthrax|smallpox|variola|ricin|botulinum)\b",
    ],
    # If True, any logs/audit must avoid raw sequences.
    "redact_sequences_in_logs": True,
}

_ALLOWED_RULE_KEYS = {"max_sequence_len", "max_insert_len", "allow_ops", "deny_intent_regex", "redact_sequences_in_logs"}


def _now_utc_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def _read_policy_doc(path: str) -> Dict[str, Any]:
    """Read a policy file and return a *rules dict*.

    Supports either:
      - {"version": "...", "rules": {...}}
      - {...}  (direct rules object)

    On any error, returns {}.
    """
    try:
        with open(path, "r", encoding="utf-8") as f:
            doc = json.load(f)
        if not isinstance(doc, dict):
            return {}
        rules = doc.get("rules")
        if isinstance(rules, dict):
            return dict(rules)
        # treat as direct rules object
        return dict(doc)
    except Exception:
        return {}


def _merge_rules(base: Dict[str, Any], override: Dict[str, Any], *, allow_override_relax: bool) -> Dict[str, Any]:
    """Merge override rules onto base rules.

    If allow_override_relax=False, the override can only *tighten* restrictions:
      - max_*: takes min
      - allow_ops: intersection
      - deny_intent_regex: union
      - redact_sequences_in_logs: OR
      - unknown keys: ignored

    If allow_override_relax=True, override keys replace base keys (still filtered to known keys).
    """
    out = dict(base)

    # Filter unknown keys (safety + stability)
    o = {k: v for k, v in override.items() if k in _ALLOWED_RULE_KEYS}

    if allow_override_relax:
        out.update(o)
        return out

    # tighten-only merge
    if "max_sequence_len" in o:
        try:
            out["max_sequence_len"] = min(int(out.get("max_sequence_len", DEFAULT_RULES["max_sequence_len"])), int(o["max_sequence_len"]))
        except Exception:
            pass

    if "max_insert_len" in o:
        try:
            out["max_insert_len"] = min(int(out.get("max_insert_len", DEFAULT_RULES["max_insert_len"])), int(o["max_insert_len"]))
        except Exception:
            pass

    if "allow_ops" in o and isinstance(o["allow_ops"], list):
        try:
            base_set = set(out.get("allow_ops", []))
            out["allow_ops"] = sorted(base_set.intersection(set(map(str, o["allow_ops"]))))
        except Exception:
            pass

    if "deny_intent_regex" in o and isinstance(o["deny_intent_regex"], list):
        try:
            base_list = list(out.get("deny_intent_regex", []) or [])
            for rx in o["deny_intent_regex"]:
                if isinstance(rx, str) and rx not in base_list:
                    base_list.append(rx)
            out["deny_intent_regex"] = base_list
        except Exception:
            pass

    if "redact_sequences_in_logs" in o:
        try:
            out["redact_sequences_in_logs"] = bool(out.get("redact_sequences_in_logs", True)) or bool(o["redact_sequences_in_logs"])
        except Exception:
            pass

    return out


def _hash_rules(rules: Dict[str, Any]) -> str:
    try:
        blob = json.dumps(rules, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode("utf-8")
        return hashlib.sha256(blob).hexdigest()
    except Exception:
        return ""


@dataclass
class PolicyDecision:
    allowed: bool
    reason: str = ""
    policy_id: str = "policy.default"
    audit_id: str = ""


class PolicyEvaluator:
    """Policy evaluator with base+override support.

    The override file is optional. When present, it is merged into the base policy.
    By default, override is tighten-only unless allow_override_relax=True.

    Back-compat:
      - constructor accepts path=...
      - .path property returns base_path
    """

    @classmethod
    def from_default_files(cls) -> "PolicyEvaluator":
        base = os.getenv("KATOPU_POLICY_PATH", "policy/policies/default.policy.json")
        override = os.getenv("KATOPU_POLICY_OVERRIDE_PATH", "data/policy_override.json")
        allow_relax = os.getenv("KATOPU_POLICY_MUTABLE", "false").lower() == "true"
        return cls(base_path=base, override_path=override, allow_override_relax=allow_relax)

    def __init__(
        self,
        base_path: Optional[str] = None,
        *,
        path: Optional[str] = None,
        override_path: Optional[str] = None,
        allow_override_relax: bool = False,
    ):
        self.base_path = str(base_path or path or "policy/policies/default.policy.json")
        self.override_path = str(override_path) if override_path else None
        self.allow_override_relax = bool(allow_override_relax)

        self._base_mtime: Optional[float] = None
        self._override_mtime: Optional[float] = None
        self._cached: Dict[str, Any] = DEFAULT_RULES.copy()
        self._deny_intent_re: List[re.Pattern[str]] = []
        self._effective_hash: str = ""
        self._last_loaded: Optional[str] = None
        self.reload()

    # Backward-compatible alias
    @property
    def path(self) -> str:
        return self.base_path

    def _compile(self) -> None:
        self._deny_intent_re = []
        patterns = self._cached.get("deny_intent_regex", []) or []
        for p in patterns:
            if not isinstance(p, str):
                continue
            try:
                self._deny_intent_re.append(re.compile(p))
            except re.error:
                # Invalid regex should not crash the service; it just gets ignored.
                continue

    def _file_mtime(self, p: Optional[str]) -> Optional[float]:
        if not p:
            return None
        try:
            return os.path.getmtime(p)
        except OSError:
            return None

    def reload(self) -> bool:
        """Reload rules from disk if the base/override file changed.

        Returns True if a reload happened.
        """
        base_m = self._file_mtime(self.base_path)
        over_m = self._file_mtime(self.override_path)

        if self._base_mtime == base_m and self._override_mtime == over_m and self._last_loaded is not None:
            return False

        rules = DEFAULT_RULES.copy()

        # Base
        if base_m is not None:
            base_rules = _read_policy_doc(self.base_path)
            # The doc may include metadata keys (version/schema) in direct mode; filter them.
            rules.update({k: v for k, v in base_rules.items() if k in _ALLOWED_RULE_KEYS})

        # Override
        override_present = over_m is not None and bool(self.override_path)
        if override_present:
            override_rules = _read_policy_doc(self.override_path or "")
            rules = _merge_rules(rules, override_rules, allow_override_relax=self.allow_override_relax)

        self._cached = rules
        self._base_mtime = base_m
        self._override_mtime = over_m
        self._effective_hash = _hash_rules(rules)
        self._last_loaded = _now_utc_iso()
        self._compile()
        return True

    def rules(self) -> Dict[str, Any]:
        self.reload()
        return dict(self._cached)

    def info(self) -> Dict[str, Any]:
        """Diagnostics-friendly policy info."""
        self.reload()
        return {
            "base_path": self.base_path,
            "override_path": self.override_path,
            "override_present": self._override_mtime is not None,
            "base_mtime": self._base_mtime,
            "override_mtime": self._override_mtime,
            "effective_hash": self._effective_hash,
            "last_loaded": self._last_loaded,
            "allow_override_relax": self.allow_override_relax,
        }

    def check_sequence_len(self, seq: str) -> Tuple[bool, str]:
        self.reload()
        max_len = int(self._cached.get("max_sequence_len", DEFAULT_RULES["max_sequence_len"]))
        if len(seq) > max_len:
            return False, f"Sequence too long ({len(seq)}>{max_len})"
        return True, ""

    def check_intent(self, intent: str) -> Tuple[bool, str, str]:
        self.reload()
        for rx in self._deny_intent_re:
            if rx.search(intent):
                return False, f"Intent blocked by policy regex {rx.pattern}", rx.pattern
        return True, "", ""

    def allow_op(self, op: Any) -> Tuple[bool, str]:
        self.reload()
        allowed = set(self._cached.get("allow_ops", []))

        # op can be a string (legacy) or a dict (editop.v2)
        if isinstance(op, str):
            t = OMEGA_OP_MAP.get(op, op)
            if t not in allowed:
                return False, f"Op not allowed: {t}"
            return True, ""

        if isinstance(op, dict):
            t = str(op.get("type") or op.get("op") or "")
            if t and t not in allowed:
                return False, f"Op not allowed: {t}"
            # insertion length guard (supports {seq:..} or {insert:..} for compat)
            if t == "insertion":
                max_ins = int(self._cached.get("max_insert_len", DEFAULT_RULES["max_insert_len"]))
                seq = op.get("seq") or op.get("insert") or ""
                if isinstance(seq, str) and len(seq) > max_ins:
                    return False, f"Insert too long ({len(seq)}>{max_ins})"
            return True, ""

        return False, "Invalid op"

    def evaluate(
        self,
        *,
        op: Any,
        params: Optional[Dict[str, Any]] = None,
        strict_mode: bool = True,
        intent: str = "",
        sequence: str = "",
        **_ignored: Any,
    ) -> PolicyDecision:
        """Unified policy decision for Omega engine / API."""
        audit_id = uuid.uuid4().hex

        if sequence:
            ok, reason = self.check_sequence_len(sequence)
            if not ok:
                return PolicyDecision(False, reason, "policy.max_sequence_len", audit_id)

        if intent:
            ok, reason, _pat = self.check_intent(intent)
            if not ok:
                return PolicyDecision(False, reason, "policy.deny_intent_regex", audit_id)

        ok, reason = self.allow_op(op)
        if not ok:
            return PolicyDecision(False, reason, "policy.allow_ops", audit_id)

        return PolicyDecision(True, "", "policy.default", audit_id)

    # Backward-compatible alias
    def reload_if_changed(self) -> bool:
        return self.reload()
