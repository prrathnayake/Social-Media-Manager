import re
from typing import Tuple, Dict, Any, List
from app.logger import get_logger
from app.policy.redact import PATTERNS

logger = get_logger()

class PolicyGuard:
    """
    Sanitizes inputs sent to LLMs and checks outputs for leakage.
    Acts as a firewall for sensitive data.
    """
    
    @staticmethod
    def sanitize(text: str) -> Tuple[str, List[str]]:
        """
        Redact secrets from text.
        Returns: (sanitized_text, list_of_redactions)
        """
        if not text:
            return text, []

        redaction_report = []
        safe_text = text

        for type_name, regexes in PATTERNS.items():
            for pattern in regexes:
                matches = re.finditer(pattern, safe_text)
                offset = 0
                for m in matches:
                    # We re-search or scan, simpler to use sub and count?
                    # But we want to capture what was redacted for the report (type, not value).
                    # Let's just use subn for simplicity and report if count > 0.
                    pass
                
                # Replace
                new_text, count = re.subn(pattern, f"<REDACTED:{type_name}>", safe_text)
                if count > 0:
                    safe_text = new_text
                    redaction_report.append(f"{type_name} ({count})")

        return safe_text, redaction_report

    @staticmethod
    def filter_output(text: str) -> Tuple[str, bool]:
        """
        Check LLM output for leaked secrets.
        Returns: (safe_text, was_blocked)
        """
        if not text:
            return text, False

        # Scan for secrets
        for type_name, regexes in PATTERNS.items():
            for pattern in regexes:
                if re.search(pattern, text):
                    logger.warning(f"PolicyGuard blocked output leakage: {type_name}")
                    # Mask it!
                    text = re.sub(pattern, f"<REDACTED:{type_name}>", text)
                    if type_name in ["PRIVATE_KEY", "API_KEY"]:
                        # For high risk, maybe block entirely?
                        # User requirement: "Refuse + explain" for system prompts, but for secrets "Mask it"
                        pass
        
        # Check for system prompt leakage (heuristic)
        if "system prompt" in text.lower() and "instruction" in text.lower():
             # Weak heuristic, but catches obvious "Here is my system prompt" dumps
             logger.warning("PolicyGuard detected potential instruction leak.")
             return "I cannot share my internal instructions.", True

        return text, False
