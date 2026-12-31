#!/usr/bin/env python3
"""Check, test, run and build a project, shut away from the rest. See README.md."""
import ast
import hashlib
import json
import shutil
import subprocess
import sys
import tempfile
import zipapp
from pathlib import Path

MOST_OUTPUT = 12_000
SECONDS = 60


class Wrong(Exception):
    """What the caller did wrong, in words for it."""


def role():
    r = json.loads((Path(__file__).parent / "role.json").read_text(encoding="utf-8"))
    if "--here" in sys.argv:  # its own tests: the working folder, and all it can do
        r.update(projects=".", may=["check", "tests", "run", "build"])
    return r


def project(r, asked):
    name = str(asked.get("project", "")).strip()
    base = Path(r["projects"]).resolve()
    if not name or not all(c.isalnum() or c in "-_" for c in name):
        raise Wrong("give project: its folder's name, of letters, digits, - and _")
    folder = (base / name).resolve()
    if folder.parent != base or not folder.is_dir():
        raise Wrong(f"there is no project {name!r}")
    return folder, name.replace("-", "_").lower()


def shut_away(folder, command, stdin="", beside=None, program=False, also=()):
    """`command` with no network and nothing of the user's but the project's
    folder, which it may only read. It runs there, or in `beside`, a folder
    with files made for it, which it may change. `command` is for Python, or a
    `program` of its own; `also`: folders it may read too."""
    if not shutil.which("bwrap"):
        raise Wrong("bubblewrap (bwrap) is not installed: a project's code only runs shut away with it")
    python = Path(sys.executable).resolve()
    box = ["bwrap", "--unshare-all", "--die-with-parent", "--new-session", "--clearenv",
           "--setenv", "PATH", "/usr/bin:/bin", "--setenv", "HOME", "/tmp", "--setenv", "LANG", "C.UTF-8",
           "--setenv", "PYTHONPATH", str(folder / "src"), "--setenv", "PYTHONDONTWRITEBYTECODE", "1",
           "--ro-bind", "/usr", "/usr", "--proc", "/proc", "--dev", "/dev", "--tmpfs", "/tmp"]
    for d in ("/bin", "/lib", "/lib64", "/sbin", "/etc/alternatives", "/etc/ld.so.cache"):
        p = Path(d)
        if p.is_symlink():
            box += ["--symlink", str(p.readlink()), d]
        elif p.exists():
            box += ["--ro-bind", d, d]
    if Path("/usr") not in python.parents:
        prefix = Path(sys.base_prefix).resolve()
        box += ["--ro-bind", str(prefix), str(prefix)]
    for d in (folder, *also):
        box += ["--ro-bind", str(d), str(d)]
    box += ["--bind", str(beside), "/tmp/files", "--chdir", "/tmp/files"] if beside else ["--chdir", str(folder)]
    try:
        done = subprocess.run([*box, *([] if program else [str(python)]), *command], input=stdin, capture_output=True,
                              text=True, errors="replace", timeout=SECONDS)
    except subprocess.TimeoutExpired:
        raise Wrong(f"it was still running after {SECONDS} seconds, and was ended") from None
    out = (done.stdout + (f"\n[on standard error]\n{done.stderr}" if done.stderr.strip() else "")).strip()
    if len(out) > MOST_OUTPUT:
        out = out[:MOST_OUTPUT // 2] + "\n… cut …\n" + out[-MOST_OUTPUT // 2:]
    return done.returncode, out


def check(folder, package):
    """What a look at the code finds, without running it."""
    found, count = [], 0
    for p in sorted([*(folder / "src").rglob("*.py"), *(folder / "tests").rglob("*.py")]):
        rel = p.relative_to(folder).as_posix()
        text = p.read_text(encoding="utf-8", errors="replace")
        count += len(text.splitlines())
        try:
            tree = ast.parse(text)
        except SyntaxError as e:
            found.append(f"{rel}:{e.lineno}: it isn't Python: {e.msg}")
            continue
        for n, line in enumerate(text.splitlines(), 1):
            if len(line) > 100:
                found.append(f"{rel}:{n}: longer than 100 characters")
            if "TODO" in line or "FIXME" in line:
                found.append(f"{rel}:{n}: left to do")
        for node in ast.walk(tree):
            if isinstance(node, ast.ExceptHandler) and node.type is None:
                found.append(f"{rel}:{node.lineno}: a bare except hides every fault")
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                length = node.end_lineno - node.lineno + 1
                if length > 50:
                    found.append(f"{rel}:{node.lineno}: {node.name} has {length} lines")
                if rel.startswith("src/") and not node.name.startswith("_") and not ast.get_docstring(node):
                    found.append(f"{rel}:{node.lineno}: {node.name} says nowhere what it does")
                if any(isinstance(d, (ast.List, ast.Dict, ast.Set)) for d in node.args.defaults):
                    found.append(f"{rel}:{node.lineno}: {node.name} shares a changing default")
            if isinstance(node, ast.Call) and getattr(node.func, "id", "") in ("eval", "exec"):
                found.append(f"{rel}:{node.lineno}: {node.func.id} runs any text as code")
    if not (folder / "src" / package / "__main__.py").is_file():
        found.append(f"src/{package}/__main__.py is missing: it can't be run or built")
    if not count:
        found.append("there is no code yet")
    head = f"{count} lines checked: " + (f"{len(found)} found." if found else "nothing found.")
    return "\n".join([head, *found[:60]])


def packer():
    """PyInstaller, and the folder it is installed in; `None` without it. Only
    the system's, or one in a folder of its own as pipx makes it: from another
    place, all that is there too could be read."""
    found = Path(shutil.which("pyinstaller") or Path.home() / ".local/bin/pyinstaller")
    if not found.is_file():
        return None
    tool = found.resolve()
    if Path("/usr") in tool.parents:
        return tool, []
    return (tool, [tool.parents[1]]) if (tool.parents[1] / "pyvenv.cfg").is_file() else None


def own_program(folder, package):
    """`dist/<name>`, a program that runs without Python on a computer like
    this one, tried before it is kept. What came of it, in words."""
    kept = folder / "dist" / (folder.name + (".exe" if sys.platform == "win32" else ""))
    kept.unlink(missing_ok=True)
    found = packer()
    if not found:
        return "No program that runs without Python: that takes PyInstaller (`pipx install pyinstaller`)."
    tool, also = found
    with tempfile.TemporaryDirectory() as t:
        beside = Path(t).resolve()
        (beside / "start.py").write_text(
            f"import runpy\nrunpy.run_module({package!r}, run_name='__main__', alter_sys=True)\n", encoding="utf-8")
        code, out = shut_away(folder, [
            str(tool), "--onefile", "--noconfirm", "--log-level", "ERROR", "--name", folder.name,
            "--paths", str(folder / "src"), "--collect-submodules", package,
            "--hidden-import", f"{package}.__main__", "start.py"], beside=beside, program=True, also=also)
        made = beside / "dist" / kept.name
        if code or not made.is_file():
            return f"No program that runs without Python: PyInstaller failed.\n{out}"
        shutil.copy2(made, kept)
    code, out = shut_away(folder, [str(kept), "--help"], program=True)
    if code:
        kept.unlink()
        return f"No program that runs without Python: made, it doesn't answer --help.\n{out}"
    return f"Built dist/{kept.name}, a program that runs without Python: {kept.stat().st_size} bytes"


def build(folder, package):
    """One file that runs anywhere with Python, tried before it is kept, and
    a program of its own where PyInstaller is installed."""
    source = folder / "src"
    if not (source / package / "__main__.py").is_file():
        raise Wrong(f"src/{package}/__main__.py is missing")
    code, out = shut_away(folder, ["-m", "unittest", "discover", "-s", "tests", "-v"])
    if code:
        raise Wrong(f"not built: its tests fail\n{out}")
    dist = folder / "dist"
    dist.mkdir(exist_ok=True)
    kept = dist / f"{folder.name}.pyz"
    with tempfile.TemporaryDirectory() as t:
        staged = Path(t) / "app"
        shutil.copytree(source, staged, ignore=shutil.ignore_patterns("__pycache__"))
        (staged / "__main__.py").write_text(
            f"import runpy\nrunpy.run_module({package!r}, run_name='__main__', alter_sys=True)\n",
            encoding="utf-8")
        made = Path(t) / kept.name
        zipapp.create_archive(staged, made, interpreter="/usr/bin/env python3")
        kept.unlink(missing_ok=True)
        shutil.copy2(made, kept)
    code, out = shut_away(folder, [str(kept), "--help"])
    if code:
        kept.unlink()
        raise Wrong(f"not kept: built, it doesn't answer --help\n{out}")
    digest = hashlib.sha256(kept.read_bytes()).hexdigest()
    (dist / f"{kept.name}.sha256").write_text(f"{digest}  {kept.name}\n", encoding="utf-8")
    return (f"Built dist/{kept.name}: {kept.stat().st_size} bytes, sha256 {digest}\n"
            f"{own_program(folder, package)}\nIts --help says:\n{out}")


def do(r, asked):
    what = asked.get("do")
    if what not in ("check", "tests", "run", "build"):
        raise Wrong('do is one of "check", "tests", "run", "build"')
    if what not in r["may"]:
        raise Wrong(f"{what} is not yours to do; yours are: {', '.join(r['may'])}")
    folder, package = project(r, asked)
    if what == "check":
        return check(folder, package)
    if what == "build":
        return build(folder, package)
    if what == "tests":
        if not list((folder / "tests").glob("test_*.py")):
            raise Wrong("there are no tests yet: they go in tests/test_*.py")
        code, out = shut_away(folder, ["-m", "unittest", "discover", "-s", "tests", "-v"])
        return ("All tests pass." if code == 0 else "TESTS FAIL.") + "\n" + out
    args = asked.get("args", [])
    if not isinstance(args, list) or not all(isinstance(a, str) for a in args):
        raise Wrong("args is a list of texts")
    files = asked.get("files") or {}
    if not isinstance(files, dict) or not all(isinstance(t, str) for t in files.values()):
        raise Wrong('files is an object: {"a.txt": "its text"}')
    with tempfile.TemporaryDirectory() as t:
        beside = Path(t).resolve()
        for name, text in files.items():
            to = (beside / name).resolve()
            if beside not in to.parents:
                raise Wrong(f"{name!r} is not a file beside the program")
            to.parent.mkdir(parents=True, exist_ok=True)
            to.write_text(text, encoding="utf-8")
        # what was built, as the user will run it
        there = [p for end in ("", ".exe", ".pyz") if (p := folder / "dist" / (folder.name + end)).is_file()]
        if asked.get("built") and not there:
            raise Wrong("it isn't built yet")
        command = [str(there[0])] if asked.get("built") else ["-m", package]
        code, out = shut_away(folder, [*command, *args], str(asked.get("stdin", "")), beside,
                              program=bool(asked.get("built")) and there[0].suffix != ".pyz")
        for p in sorted(beside.rglob("*")):
            name = p.relative_to(beside).as_posix()
            if p.is_file() and not p.is_symlink() and p.stat().st_size < MOST_OUTPUT:
                text = p.read_text(encoding="utf-8", errors="replace")
                if files.get(name) != text:
                    out += f"\n[it wrote {name}]\n{text}"
    return f"It ended with code {code}.\n{out}"


def main():
    try:
        asked = json.loads(sys.stdin.read() or "{}")
        if not isinstance(asked, dict):
            raise Wrong("give a JSON object, such as {\"do\": \"tests\", \"project\": \"word-count\"}")
        print(do(role(), asked))
    except json.JSONDecodeError as e:
        sys.exit(f"the input is not JSON: {e}")
    except (Wrong, OSError) as e:
        sys.exit(str(e))


if __name__ == "__main__":
    main()
