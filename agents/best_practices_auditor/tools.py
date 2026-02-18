import re


def calculate_cyclomatic_complexity(code: str) -> int:
    """Estimate cyclomatic complexity from code."""
    decision_keywords = [
        r'\bif\b', r'\belif\b', r'\belse\b', r'\bfor\b', r'\bwhile\b',
        r'\bexcept\b', r'\bcatch\b', r'\bcase\b', r'\b&&\b', r'\b\|\|\b',
        r'\band\b', r'\bor\b',
    ]
    complexity = 1
    for keyword in decision_keywords:
        complexity += len(re.findall(keyword, code))
    return complexity


def count_lines_of_code(code: str) -> dict:
    """Count lines of code, comments, and blanks."""
    lines = code.split("\n")
    total = len(lines)
    blank = sum(1 for line in lines if not line.strip())
    comment = sum(1 for line in lines if line.strip().startswith(("#", "//", "/*", "*", "---")))
    code_lines = total - blank - comment
    return {"total": total, "code": code_lines, "comment": comment, "blank": blank}


def check_naming_conventions(code: str, language: str) -> list[dict]:
    """Check naming convention adherence."""
    issues = []

    if language == "python":
        # Classes should be CamelCase
        classes = re.findall(r'class\s+(\w+)', code)
        for cls in classes:
            if not cls[0].isupper() or "_" in cls:
                issues.append({"type": "naming", "message": f"Class '{cls}' should use CamelCase"})

        # Functions should be snake_case
        funcs = re.findall(r'def\s+(\w+)', code)
        for func in funcs:
            if func != func.lower() and not func.startswith("_"):
                issues.append({"type": "naming", "message": f"Function '{func}' should use snake_case"})

    return issues
