import ast
import os
import subprocess
import sys
from pathlib import Path
from mcp.server.fastmcp import FastMCP

PROJECT_ROOT = Path(__file__).resolve().parents[2]
REPO_ROOT = (PROJECT_ROOT / "demo-repo").resolve()
LOG_FILE = PROJECT_ROOT / "logs" / "mcp_debug.log"
mcp = FastMCP("code-sandbox-lsp-mcp")


def _log(msg: str) -> None:
    LOG_FILE.parent.mkdir(parents=True, exist_ok=True)
    with LOG_FILE.open("a", encoding="utf-8") as f:
        f.write(msg + "\n")


def _safe_path(rel_path: str) -> Path:
    target = (REPO_ROOT / rel_path).resolve()
    if target != REPO_ROOT and REPO_ROOT not in target.parents:
        raise ValueError(f"Path outside demo-repo is forbidden: {rel_path}")
    return target


@mcp.tool()
def list_files(subdir: str = ".") -> list[str]:
    base = _safe_path(subdir)
    if not base.exists():
        return []
    return sorted(
        str(p.relative_to(REPO_ROOT)).replace("\\", "/")
        for p in base.rglob("*")
        if p.is_file() and "__pycache__" not in p.parts and ".pytest_cache" not in p.parts
    )


@mcp.tool()
def read_file(rel_path: str) -> str:
    target = _safe_path(rel_path)
    if not target.exists() or not target.is_file():
        raise FileNotFoundError(f"File not found in demo-repo: {rel_path}")
    return target.read_text(encoding="utf-8")


@mcp.tool()
def write_file(rel_path: str, content: str) -> str:
    target = _safe_path(rel_path)
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(content, encoding="utf-8")
    return f"Wrote {rel_path} ({len(content)} chars)"


@mcp.tool()
def check_python_syntax(rel_path: str) -> dict:
    target = _safe_path(rel_path)
    source = target.read_text(encoding="utf-8")
    try:
        tree = ast.parse(source, filename=str(target))
        symbols = [
            node.name
            for node in ast.walk(tree)
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef))
        ]
        return {"ok": True, "path": rel_path, "symbols": symbols}
    except SyntaxError as exc:
        return {
            "ok": False,
            "path": rel_path,
            "line": exc.lineno,
            "offset": exc.offset,
            "error": exc.msg,
        }


@mcp.tool()
def run_pytest(args: str = "-q") -> dict:
    _log(f"run_pytest start args={args!r} exe={sys.executable} cwd={REPO_ROOT}")
    extra_args = args.split() if args.strip() else ["-q"]
    cmd = [sys.executable, "-B", "-m", "pytest", "-p", "no:cacheprovider", *extra_args]
    child_env = os.environ.copy()
    child_env["PYTHONIOENCODING"] = "utf-8"
    child_env["PYTHONDONTWRITEBYTECODE"] = "1"
    child_env["PYTHONPATH"] = str(REPO_ROOT)
    kwargs = {
        "cwd": str(REPO_ROOT),
        "env": child_env,
        "stdin": subprocess.DEVNULL,
        "stdout": subprocess.PIPE,
        "stderr": subprocess.PIPE,
        "text": True,
    }
    if os.name == "nt":
        kwargs["creationflags"] = subprocess.CREATE_NO_WINDOW
    try:
        proc = subprocess.Popen(cmd, **kwargs)
        stdout, stderr = proc.communicate(timeout=15)
        _log(f"run_pytest done rc={proc.returncode} out={stdout.strip()!r} err={stderr.strip()!r}")
        return {
            "exit_code": proc.returncode,
            "passed": proc.returncode == 0,
            "stdout": stdout,
            "stderr": stderr,
        }
    except subprocess.TimeoutExpired:
        proc.kill()
        stdout, stderr = proc.communicate()
        _log("run_pytest timeout after 15s (killed)")
        return {
            "exit_code": 124,
            "passed": False,
            "stdout": stdout or "",
            "stderr": f"pytest timed out after 15s: {stderr or ''}",
        }
    except Exception as exc:
        _log(f"run_pytest err={exc!r}")
        return {
            "exit_code": 1,
            "passed": False,
            "stdout": "",
            "stderr": repr(exc),
        }


if __name__ == "__main__":
    mcp.run(transport="stdio")