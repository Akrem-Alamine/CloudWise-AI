"""Service for handling ZIP file extraction and GitHub repo cloning."""

import os
import shutil
import tempfile
import uuid
import zipfile
from pathlib import Path

CODE_EXTENSIONS = {
    ".py", ".js", ".ts", ".tsx", ".jsx", ".java", ".go", ".rs", ".rb",
    ".c", ".cpp", ".h", ".hpp", ".cs", ".php", ".swift", ".kt", ".scala",
    ".sh", ".bash", ".yml", ".yaml", ".json", ".toml", ".cfg", ".ini",
    ".sql", ".html", ".css", ".scss", ".vue", ".svelte", ".tf", ".hcl",
    ".dockerfile", ".proto", ".graphql", ".xml", ".gradle", ".cmake",
}

SKIP_DIRS = {
    "node_modules", ".git", "__pycache__", ".venv", "venv", "dist", "build",
    ".next", ".nuxt", "target", "bin", "obj", ".idea", ".vscode", ".cache",
    "vendor", ".tox", "egg-info",
}

MAX_FILE_SIZE = 500_000  # 500KB per file
MAX_TOTAL_SIZE = 5_000_000  # 5MB total code content


def _should_include(path: Path) -> bool:
    """Check if a file should be included in analysis."""
    if any(skip in path.parts for skip in SKIP_DIRS):
        return False
    # Include Dockerfile even without extension
    if path.name.lower() in ("dockerfile", "makefile", "rakefile", "gemfile"):
        return True
    return path.suffix.lower() in CODE_EXTENSIONS


def _read_files_from_dir(directory: Path) -> str:
    """Read all code files from a directory into a single string."""
    code_parts: list[str] = []
    total_size = 0

    for file_path in sorted(directory.rglob("*")):
        if not file_path.is_file():
            continue
        if not _should_include(file_path):
            continue
        if file_path.stat().st_size > MAX_FILE_SIZE:
            continue

        try:
            content = file_path.read_text(encoding="utf-8", errors="ignore")
        except Exception:
            continue

        relative = file_path.relative_to(directory)
        entry = f"### FILE: {relative}\n```\n{content}\n```\n\n"

        if total_size + len(entry) > MAX_TOTAL_SIZE:
            break

        code_parts.append(entry)
        total_size += len(entry)

    return "".join(code_parts)


def extract_zip(zip_bytes: bytes) -> str:
    """Extract a ZIP file and return concatenated code content."""
    tmp_dir = tempfile.mkdtemp(prefix="cloudwise_zip_")
    try:
        zip_path = os.path.join(tmp_dir, "upload.zip")
        with open(zip_path, "wb") as f:
            f.write(zip_bytes)

        extract_dir = os.path.join(tmp_dir, "extracted")
        os.makedirs(extract_dir)

        with zipfile.ZipFile(zip_path, "r") as zf:
            # Security: check for path traversal
            for info in zf.infolist():
                if info.filename.startswith("/") or ".." in info.filename:
                    raise ValueError("ZIP contains unsafe paths")
            zf.extractall(extract_dir)

        return _read_files_from_dir(Path(extract_dir))
    finally:
        shutil.rmtree(tmp_dir, ignore_errors=True)


async def clone_and_read_repo(repo_url: str) -> str:
    """Clone a GitHub repo and return concatenated code content."""
    import asyncio

    tmp_dir = tempfile.mkdtemp(prefix="cloudwise_repo_")
    try:
        clone_dir = os.path.join(tmp_dir, "repo")

        process = await asyncio.create_subprocess_exec(
            "git", "clone", "--depth", "1", repo_url, clone_dir,
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.PIPE,
        )
        _, stderr = await process.communicate()

        if process.returncode != 0:
            raise ValueError(f"Failed to clone repository: {stderr.decode().strip()}")

        return _read_files_from_dir(Path(clone_dir))
    finally:
        shutil.rmtree(tmp_dir, ignore_errors=True)


def detect_language(code_content: str) -> str | None:
    """Detect the primary language from file extensions in the code content."""
    ext_counts: dict[str, int] = {}
    for line in code_content.split("\n"):
        if line.startswith("### FILE: "):
            filename = line.removeprefix("### FILE: ").strip()
            ext = Path(filename).suffix.lower()
            ext_counts[ext] = ext_counts.get(ext, 0) + 1

    ext_to_lang = {
        ".py": "python", ".js": "javascript", ".ts": "typescript",
        ".tsx": "typescript", ".jsx": "javascript", ".java": "java",
        ".go": "go", ".rs": "rust", ".rb": "ruby", ".php": "php",
        ".cs": "csharp", ".cpp": "cpp", ".c": "c", ".swift": "swift",
        ".kt": "kotlin", ".scala": "scala",
    }

    if not ext_counts:
        return None

    top_ext = max(ext_counts, key=ext_counts.get)  # type: ignore[arg-type]
    return ext_to_lang.get(top_ext)
