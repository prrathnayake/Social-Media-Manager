from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Dict, List, Optional

from app.logger import get_logger

logger = get_logger()

FINAL_RESPONSE_TEMPLATE: Dict[str, Any] = {
    "type": "answer",
    "text": "",
    "follow_ups": [],
    "actions": [],
    "sources": [],
    "confidence": 0.0,
}

FINAL_RESPONSE_KEYS = set(FINAL_RESPONSE_TEMPLATE.keys())

USER_FACING_CALL_IDS = {
    "conversation.respond",
    "conversation.clarify",
    "hooks.generate",
    "social.generate_post",
    "media.generate_image",
    "brand.create_kit",
}

_FINAL_RESPONSE_INSTRUCTIONS: Optional[str] = None


def is_user_facing_call(call_id: str) -> bool:
    return call_id in USER_FACING_CALL_IDS


def _strip_markdown(text: str) -> str:
    clean = text.strip()
    if clean.startswith("```json"):
        clean = clean.split("```json", 1)[1]
    elif clean.startswith("```"):
        clean = clean.split("```", 1)[1]
    if clean.endswith("```"):
        clean = clean.rsplit("```", 1)[0]
    return clean.strip()


def parse_json_safe(text: str) -> Optional[Dict[str, Any]]:
    if not text:
        return None
    clean = _strip_markdown(text)
    try:
        return json.loads(clean)
    except Exception:
        # Try to extract first JSON object
        start = clean.find("{")
        if start == -1:
            return None
        brace_count = 0
        for i in range(start, len(clean)):
            if clean[i] == "{":
                brace_count += 1
            elif clean[i] == "}":
                brace_count -= 1
                if brace_count == 0:
                    candidate = clean[start : i + 1]
                    try:
                        return json.loads(candidate)
                    except Exception:
                        return None
        return None


def normalize_final_response(payload: Optional[Dict[str, Any]], text_fallback: str) -> Dict[str, Any]:
    data = dict(FINAL_RESPONSE_TEMPLATE)
    if isinstance(payload, dict):
        for key in FINAL_RESPONSE_KEYS:
            if key in payload:
                data[key] = payload[key]
    if not data.get("text") and text_fallback:
        data["text"] = text_fallback
    return data


def build_final_response(
    text: str,
    *,
    follow_ups: Optional[List[str]] = None,
    actions: Optional[List[Dict[str, Any]]] = None,
    sources: Optional[List[Dict[str, Any]]] = None,
    confidence: float = 0.0,
    response_type: str = "answer",
) -> str:
    payload = dict(FINAL_RESPONSE_TEMPLATE)
    payload["text"] = text
    payload["confidence"] = float(confidence)
    payload["type"] = response_type
    if follow_ups is not None:
        payload["follow_ups"] = follow_ups
    if actions is not None:
        payload["actions"] = actions
    if sources is not None:
        payload["sources"] = sources
    return json.dumps(payload)


def ensure_final_response_json(content: str, *, default_text: str = "") -> str:
    parsed = parse_json_safe(content)
    normalized = normalize_final_response(parsed, default_text or (content or ""))
    return json.dumps(normalized)


def get_final_response_instructions() -> str:
    global _FINAL_RESPONSE_INSTRUCTIONS
    if _FINAL_RESPONSE_INSTRUCTIONS is not None:
        return _FINAL_RESPONSE_INSTRUCTIONS
    try:
        base_dir = Path(__file__).resolve().parent.parent
        path = base_dir / "prompts" / "shared" / "final_response_json.md"
        _FINAL_RESPONSE_INSTRUCTIONS = path.read_text(encoding="utf-8").strip()
    except Exception as exc:
        logger.warning(f"Failed to load final response instructions: {exc}")
        _FINAL_RESPONSE_INSTRUCTIONS = ""
    return _FINAL_RESPONSE_INSTRUCTIONS
