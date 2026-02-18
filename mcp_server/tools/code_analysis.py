"""Code analysis tools exposed via MCP."""

import re


async def detect_language(code: str, filename: str = "") -> dict:
    """Detect the programming language of code."""
    from agents.planner.tools import detect_language as _detect
    lang = _detect(code, filename or None)
    return {"language": lang}


async def analyze_structure(code: str) -> dict:
    """Analyze code structure (classes, functions, imports)."""
    classes = re.findall(r'class\s+(\w+)', code)
    functions = re.findall(r'(?:def|function|func)\s+(\w+)', code)
    imports = re.findall(r'(?:import|from|require|use)\s+(\S+)', code)

    return {
        "classes": classes,
        "functions": functions,
        "imports": imports[:50],
        "total_lines": len(code.splitlines()),
    }


async def scan_secrets(code: str) -> dict:
    """Scan code for hardcoded secrets."""
    from agents.security_analyst.tools import run_static_checks
    findings = run_static_checks(code, "unknown")
    secret_findings = [f for f in findings if f.get("category") == "secrets"]
    return {"findings": secret_findings, "count": len(secret_findings)}
