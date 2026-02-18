import re


def detect_language(code: str, filename: str | None = None) -> str:
    """Detect programming language from code content and filename."""
    if filename:
        ext_map = {
            ".py": "python", ".js": "javascript", ".ts": "typescript",
            ".java": "java", ".go": "go", ".rs": "rust", ".rb": "ruby",
            ".php": "php", ".cs": "csharp", ".cpp": "cpp", ".c": "c",
            ".swift": "swift", ".kt": "kotlin", ".scala": "scala",
        }
        for ext, lang in ext_map.items():
            if filename.endswith(ext):
                return lang

    # Heuristic detection
    patterns = {
        "python": [r"def \w+\(", r"import \w+", r"class \w+:", r"if __name__"],
        "javascript": [r"const \w+", r"function \w+", r"=>\s*\{", r"require\("],
        "typescript": [r"interface \w+", r": string", r": number", r"<T>"],
        "java": [r"public class", r"public static void", r"System\.out"],
        "go": [r"func \w+\(", r"package \w+", r"import \("],
        "rust": [r"fn \w+\(", r"let mut", r"impl \w+", r"use \w+::"],
    }

    scores = {}
    for lang, pats in patterns.items():
        scores[lang] = sum(1 for p in pats if re.search(p, code))

    if scores:
        best = max(scores, key=scores.get)
        if scores[best] > 0:
            return best

    return "unknown"


def detect_frameworks(code: str, language: str) -> list[str]:
    """Detect frameworks and libraries from code."""
    frameworks = []
    framework_patterns = {
        "python": {
            "fastapi": [r"from fastapi", r"FastAPI\(\)"],
            "django": [r"from django", r"django\."],
            "flask": [r"from flask", r"Flask\(\)"],
            "sqlalchemy": [r"from sqlalchemy", r"declarative_base"],
            "pydantic": [r"from pydantic", r"BaseModel"],
        },
        "javascript": {
            "react": [r"from ['\"]react['\"]", r"React\.", r"useState"],
            "express": [r"from ['\"]express['\"]", r"require\(['\"]express['\"]"],
            "next": [r"from ['\"]next", r"getServerSideProps"],
        },
        "typescript": {
            "react": [r"from ['\"]react['\"]", r"React\.", r"useState"],
            "nestjs": [r"@Injectable", r"@Controller", r"from ['\"]@nestjs"],
            "angular": [r"@Component", r"@NgModule", r"from ['\"]@angular"],
        },
    }

    lang_patterns = framework_patterns.get(language, {})
    for framework, patterns in lang_patterns.items():
        if any(re.search(p, code) for p in patterns):
            frameworks.append(framework)

    return frameworks
