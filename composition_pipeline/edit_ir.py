"""Edit IR: structured contract between Judge and the executor.

Judge-IR flow (additive; legacy free-text path unchanged):
    image -> Judge -> Edit IR -> parse_edit_ir() -> Lens grounding
          -> deterministic crop executor -> output

Judge explains in prose, but its decision downstream is one small
machine-checkable Edit IR document (``edit-ir/1``), e.g. in a fenced
block labelled ``edit-ir`` containing JSON:
    {"version": "edit-ir/1", "verdict": "fix",
     "subject": "the woman in red", "keep": ["woman in red"],
     "remove": ["traffic cone"],
     "ops": [{"op": "crop", "side": "top", "amount": 0.15},
             {"op": "crop", "side": "bottom", "amount": 0.10}],
     "reason": "clutter; subject must stay whole"}

verdict is fix|keep|trade. amount is a fraction of that side
(0.15 = 15%); "15%" and 15 normalise to 0.15. Shorthand
"crop": {"top": 0.15} is accepted instead of ops. Unknown verdicts,
ops, sides, duplicate sides and out-of-range amounts raise
EditIRError, so malformed Judge output fails loudly here instead of
silently cropping wrong; callers may fall back to legacy
core.parse_suggestion on that error. to_legacy() projects IR onto
exactly the dict shape core.parse_suggestion already returns, so
existing pipeline code consumes Judge-IR output unchanged.
Stdlib only, no I/O.
"""
from __future__ import annotations
import json
import re
from typing import Any, Mapping, Union

__all__ = ["EditIRError", "EDIT_IR_VERSION", "parse_edit_ir", "to_legacy", "dump_edit_ir"]
EDIT_IR_VERSION = "edit-ir/1"
_VERDICTS = ("fix", "keep", "trade")
_SIDES = ("top", "bottom", "left", "right")
_MAX_AMOUNT = 0.45
_FENCE = re.compile(r"```(?:edit-ir|json)?\s*(\{.*?\})\s*```", re.S)


class EditIRError(ValueError):
    """Judge output is not a valid Edit IR document."""


def _amount(value: Any, side: str) -> float:
    if isinstance(value, bool):
        raise EditIRError(f"crop amount for {side!r} must be a number")
    if isinstance(value, str):
        text = value.strip()
        try:
            number = float(text.rstrip("%"))
        except ValueError:
            raise EditIRError(f"crop amount for {side!r} not numeric: {value!r}") from None
        value = number / 100.0 if text.endswith("%") or number > 1 else number
    if not isinstance(value, (int, float)):
        raise EditIRError(f"crop amount for {side!r} must be a number")
    amount = float(value) / 100.0 if value > 1 else float(value)
    if not 0.0 < amount <= _MAX_AMOUNT:
        raise EditIRError(f"crop amount for {side!r} out of range (0, 0.45]: {value!r}")
    return round(amount, 4)


def _str_list(value: Any, field: str) -> list:
    if value is None:
        return []
    if isinstance(value, str):
        return [value.strip()] if value.strip() else []
    if isinstance(value, (list, tuple)) and all(isinstance(v, str) for v in value):
        return [v.strip() for v in value if v.strip()]
    raise EditIRError(f"{field!r} must be a string or list of strings")


def _ops(raw: Mapping) -> list:
    ops = []
    crop = raw.get("crop")
    if crop is not None:
        if not isinstance(crop, Mapping):
            raise EditIRError("'crop' must be an object like {\"top\": 0.15}")
        ops += [{"op": "crop", "side": s, "amount": a} for s, a in crop.items()]
    listed = raw.get("ops") or []
    if not isinstance(listed, (list, tuple)):
        raise EditIRError("'ops' must be a list")
    ops += list(listed)
    normalised, seen = [], set()
    for entry in ops:
        if not isinstance(entry, Mapping):
            raise EditIRError(f"each op must be an object, got {entry!r}")
        op = str(entry.get("op", "crop")).strip().lower()
        if op != "crop":
            raise EditIRError(f"unsupported op {op!r}; edit-ir/1 defines only 'crop'")
        side = str(entry.get("side", "")).strip().lower()
        if side not in _SIDES:
            raise EditIRError(f"unsupported crop side {side!r}; expected {_SIDES}")
        if side in seen:
            raise EditIRError(f"duplicate crop op for side {side!r}")
        seen.add(side)
        normalised.append({"op": "crop", "side": side, "amount": _amount(entry.get("amount"), side)})
    order = {s: i for i, s in enumerate(_SIDES)}
    return sorted(normalised, key=lambda o: order[o["side"]])


def _extract(source: Union[str, Mapping]) -> Mapping:
    if isinstance(source, Mapping):
        return source
    if not isinstance(source, str) or not source.strip():
        raise EditIRError("Edit IR source must be non-empty string or mapping")
    fenced = _FENCE.search(source)
    text = fenced.group(1) if fenced else source.strip()
    if not text.startswith("{"):
        start, end = text.find("{"), text.rfind("}")
        if start < 0 or end <= start:
            raise EditIRError("no Edit IR JSON object found in Judge output")
        text = text[start:end + 1]
    try:
        data = json.loads(text)
    except json.JSONDecodeError as exc:
        raise EditIRError(f"Edit IR is not valid JSON: {exc}") from None
    if not isinstance(data, dict):
        raise EditIRError("Edit IR must be a JSON object")
    return data


def parse_edit_ir(source: Union[str, Mapping]) -> dict:
    """Parse/validate Judge Edit IR (text, fenced block, or dict).

    Returns normalised version/verdict/subject/keep/remove/ops/reason.
    Raises EditIRError if malformed or inconsistent (e.g. crop ops
    under a 'keep' verdict, or fix/trade without any crop op).
    """
    raw = _extract(source)
    version = str(raw.get("version", EDIT_IR_VERSION)).strip()
    if version != EDIT_IR_VERSION:
        raise EditIRError(f"unsupported Edit IR version {version!r}")
    verdict = str(raw.get("verdict", "")).strip().lower()
    if verdict not in _VERDICTS:
        raise EditIRError(f"verdict must be one of {_VERDICTS}, got {verdict!r}")
    ops = _ops(raw)
    if verdict == "keep" and ops:
        raise EditIRError("verdict 'keep' must not carry crop ops")
    if verdict in ("fix", "trade") and not ops:
        raise EditIRError(f"verdict {verdict!r} requires at least one crop op")
    subject = raw.get("subject") or raw.get("subject_phrase") or ""
    reason = raw.get("reason") or ""
    if not isinstance(subject, str) or not isinstance(reason, str):
        raise EditIRError("'subject' and 'reason' must be strings")
    return {"version": EDIT_IR_VERSION, "verdict": verdict,
            "subject": subject.strip(), "keep": _str_list(raw.get("keep"), "keep"),
            "remove": _str_list(raw.get("remove"), "remove"), "ops": ops,
            "reason": reason.strip()}


def to_legacy(ir: Union[str, Mapping]) -> dict:
    """Project Edit IR onto core.parse_suggestion's existing dict shape."""
    parsed = parse_edit_ir(ir)
    return {"verdict": parsed["verdict"],
            "crop_sides": [op["side"] for op in parsed["ops"]],
            "crop_amounts": {op["side"]: op["amount"] for op in parsed["ops"]},
            "subject_phrase": parsed["subject"] or None}


def dump_edit_ir(ir: Union[str, Mapping]) -> str:
    """Serialise a re-validated Edit IR document as canonical JSON."""
    return json.dumps(parse_edit_ir(ir), ensure_ascii=False, indent=2)
