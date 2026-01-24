import re

# Regex Patterns for Secret Detection
PATTERNS = {
    "API_KEY": [
        r"(?i)(sk-[a-zA-Z0-9]{20,})",                   # OpenAI / Stripe style
        r"(?i)(Bearer\s+[a-zA-Z0-9\-\._~\+\/]{20,})",    # Bearer tokens
        r"(?i)(api_key=['\"]?[a-zA-Z0-9]{20,}['\"]?)",   # Generic api_key assignment
        r"(?i)(ghp_[a-zA-Z0-9]{20,})",                   # GitHub Personal Access Token
        r"(?i)(xox[baprs]-[a-zA-Z0-9]{10,})",            # Slack Token
    ],
    "PRIVATE_KEY": [
        r"(?i)(-----BEGIN [A-Z ]+PRIVATE KEY-----)",
        r"(?i)(-----BEGIN OPENSSH PRIVATE KEY-----)",
    ],
    "ENV_VAR": [
        r"(?m)^([A-Z_]+_KEY=[^\n]+)",                   # Env vars like API_KEY=...
        r"(?m)^([A-Z_]+_SECRET=[^\n]+)",                # Env vars like CLIENT_SECRET=...
        r"(?m)^([A-Z_]+_PASSWORD=[^\n]+)",
    ],
    "PATH": [
        r"(?i)([A-Z]:\\[Users|Windows|Program Files][\w\\\s\.\-]+)", # Windows Paths (User/System)
        r"(?i)(/Users/[a-zA-Z0-9_\-]+/[\w/\.\-]+)",                  # Mac/Linux User Paths
    ]
}

def detect_secrets(text: str) -> list[str]:
    """Return a list of detected secret types."""
    detected = []
    for type_name, regexes in PATTERNS.items():
        for pattern in regexes:
            if re.search(pattern, text):
                detected.append(type_name)
                break
    return detected
