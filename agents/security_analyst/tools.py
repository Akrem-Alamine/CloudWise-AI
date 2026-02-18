import re


# Static security rules
SECRETS_PATTERNS = [
    (r'(?:password|passwd|pwd)\s*=\s*["\'][^"\']+["\']', "Hardcoded password detected"),
    (r'(?:api[_-]?key|apikey)\s*=\s*["\'][^"\']+["\']', "Hardcoded API key detected"),
    (r'(?:secret|token)\s*=\s*["\'][A-Za-z0-9+/=]{20,}["\']', "Hardcoded secret/token detected"),
    (r'(?:aws_access_key_id|aws_secret_access_key)\s*=\s*["\'][^"\']+["\']', "AWS credential detected"),
    (r'-----BEGIN (?:RSA |EC )?PRIVATE KEY-----', "Private key detected in code"),
]

INJECTION_PATTERNS = [
    (r'f["\'].*\{.*\}.*(?:SELECT|INSERT|UPDATE|DELETE|DROP)', "Potential SQL injection via f-string"),
    (r'\.format\(.*\).*(?:SELECT|INSERT|UPDATE|DELETE|DROP)', "Potential SQL injection via format"),
    (r'exec\s*\(', "Use of exec() - potential code injection"),
    (r'eval\s*\(', "Use of eval() - potential code injection"),
    (r'subprocess\.(?:call|run|Popen)\s*\(.*shell\s*=\s*True', "Shell injection risk with subprocess"),
    (r'os\.system\s*\(', "Use of os.system() - prefer subprocess"),
]

XSS_PATTERNS = [
    (r'innerHTML\s*=', "Direct innerHTML assignment - XSS risk"),
    (r'document\.write\s*\(', "document.write usage - XSS risk"),
    (r'dangerouslySetInnerHTML', "React dangerouslySetInnerHTML - potential XSS"),
]

CRYPTO_PATTERNS = [
    (r'(?:MD5|md5)\s*\(', "Weak hash function (MD5) detected"),
    (r'(?:SHA1|sha1)\s*\(', "Weak hash function (SHA1) detected"),
    (r'DES\b', "Weak encryption algorithm (DES) detected"),
]


def run_static_checks(code: str, language: str) -> list[dict]:
    """Run rule-based static security checks."""
    findings = []

    all_patterns = [
        ("secrets", SECRETS_PATTERNS),
        ("sast", INJECTION_PATTERNS),
        ("sast", XSS_PATTERNS),
        ("sast", CRYPTO_PATTERNS),
    ]

    for category, patterns in all_patterns:
        for pattern, description in patterns:
            matches = list(re.finditer(pattern, code, re.IGNORECASE))
            for match in matches:
                # Find approximate line number
                line_num = code[:match.start()].count("\n") + 1
                findings.append({
                    "category": category,
                    "severity": _get_severity(category, description),
                    "title": description,
                    "description": description,
                    "affected_code": match.group()[:100],
                    "line_reference": f"Line {line_num}",
                    "remediation": _get_remediation(description),
                })

    return findings


def _get_severity(category: str, description: str) -> str:
    if "private key" in description.lower():
        return "critical"
    if "password" in description.lower() or "credential" in description.lower():
        return "high"
    if "injection" in description.lower():
        return "high"
    if "xss" in description.lower():
        return "medium"
    if "weak" in description.lower():
        return "medium"
    return "low"


def _get_remediation(description: str) -> str:
    remediations = {
        "password": "Use environment variables or a secrets manager instead of hardcoding credentials.",
        "API key": "Store API keys in environment variables or a vault service.",
        "secret": "Use a secrets manager (AWS Secrets Manager, HashiCorp Vault) for sensitive values.",
        "injection": "Use parameterized queries or prepared statements instead of string interpolation.",
        "eval": "Avoid eval/exec. Use safer alternatives like ast.literal_eval for data parsing.",
        "XSS": "Sanitize user input and use framework-provided escaping mechanisms.",
        "MD5": "Use SHA-256 or bcrypt for hashing. MD5 is cryptographically broken.",
        "SHA1": "Use SHA-256 or SHA-3. SHA1 is deprecated for security use.",
        "DES": "Use AES-256-GCM or ChaCha20-Poly1305 instead of DES.",
        "subprocess": "Avoid shell=True. Pass command as a list and validate inputs.",
    }
    for key, remediation in remediations.items():
        if key.lower() in description.lower():
            return remediation
    return "Review and remediate this finding according to security best practices."
