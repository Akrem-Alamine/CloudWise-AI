from agents.planner.tools import detect_frameworks, detect_language


def test_detect_python():
    code = "def hello():\n    import os\n    print('hello')"
    assert detect_language(code) == "python"


def test_detect_python_by_filename():
    assert detect_language("", "app.py") == "python"


def test_detect_javascript():
    code = "const x = 5;\nfunction hello() { return x; }"
    assert detect_language(code) == "javascript"


def test_detect_go():
    code = "package main\nfunc main() {\n}"
    assert detect_language(code) == "go"


def test_detect_frameworks_fastapi():
    code = "from fastapi import FastAPI\napp = FastAPI()"
    frameworks = detect_frameworks(code, "python")
    assert "fastapi" in frameworks


def test_detect_frameworks_react():
    code = "import React from 'react';\nconst [state, setState] = useState();"
    frameworks = detect_frameworks(code, "javascript")
    assert "react" in frameworks
