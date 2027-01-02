#!/usr/bin/env python3
"""Check, test, look at and build a program with windows made with Qt (PySide6),
shut away from the rest. See README.md."""
import ast
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

MOST_OUTPUT = 14_000
SECONDS = 170
#: files of tests run at the same time
AT_ONCE = max(2, min(6, (os.cpu_count() or 2) // 2))
NETWORK = {"socket", "ssl", "http", "urllib", "ftplib", "smtplib", "imaplib", "asyncio", "requests", "QtNetwork"}
WITH = "PySide6-Essentials==6.12.1 QtAwesome==1.4.2 pyinstaller==6.22.3"
HERE = Path(__file__).resolve().parent


class Wrong(Exception):
    """What the caller did wrong, in words for it."""


class Late(Wrong):
    """It took too long."""


def role():
    r = json.loads((Path(__file__).parent / "role.json").read_text(encoding="utf-8"))
    if "--here" in sys.argv:  # its own tests: the working folder, and all it can do
        r.update(projects=".", may=["check", "tests", "look", "build", "kit"])
    return r


def project(r, asked):
    name = str(asked.get("project", "")).strip()
    base = Path(r["projects"]).resolve()
    if not name or not all(c.isalnum() or c in "-_" for c in name):
        raise Wrong("give project: its folder's name, of letters, digits, - and _")
    folder = (base / name).resolve()
    if folder.parent != base or not folder.is_dir():
        raise Wrong(f"there is no project {name!r}")
    return folder


def inside_of(folder, name, what):
    """The file or folder `name` in the project."""
    p = (folder / str(name)).resolve()
    if folder not in p.parents or not p.exists():
        raise Wrong(f"{what}: there is no {name} in the project")
    return p.relative_to(folder).as_posix()


def own_python(r):
    """The Python with Qt in it: its folder."""
    at = Path(r.get("python") or Path(r["projects"]).resolve().parent / "python").resolve()
    if not next(at.glob("lib/python3*/site-packages/PySide6/QtWidgets.abi3.so"), None):
        raise Wrong(f"there is no Python with Qt in {at}. One command makes it, once. As an expert, give it to ask_user as its "
                    "`run`, word for word: the user only says yes, and it is run for them.\n"
                    f'"{sys.executable}" -m venv "{at}" && "{at}/bin/pip" install {WITH}')
    return at


def shut_away(r, folder, out, command, home=None, bare=False, until=SECONDS):
    """`command` with no network and nothing of the user's but the project, which it may only read, and `out`.
    `bare`: as the user will have it, without Python. Windows are drawn, but on no screen."""
    if not shutil.which("bwrap"):
        raise Wrong("bwrap is not installed: a program with windows only runs shut away with it (package bubblewrap)")
    python = own_python(r)
    box = ["bwrap", "--unshare-all", "--die-with-parent", "--new-session", "--clearenv",
           "--setenv", "PATH", "/usr/bin:/bin", "--setenv", "HOME", "/tmp/home", "--setenv", "LANG", "C.UTF-8",
           "--setenv", "PYTHONDONTWRITEBYTECODE", "1", "--setenv", "QT_QPA_PLATFORM", "offscreen", "--setenv", "PROJECT", "/project",
           "--ro-bind", "/usr", "/usr", "--proc", "/proc", "--dev", "/dev", "--tmpfs", "/tmp", "--dir", "/tmp/home"]
    for d in ("/bin", "/lib", "/lib64", "/sbin", "/etc/alternatives", "/etc/ld.so.cache", "/etc/fonts"):
        p = Path(d)
        if p.is_symlink():
            box += ["--symlink", str(p.readlink()), d]
        elif p.exists():
            box += ["--ro-bind", d, d]
    box += ["--ro-bind", str(folder), "/project", "--bind", str(out), "/out", "--chdir", "/tmp/home"]
    if home:
        box += ["--bind", str(home), "/tmp/home"]
    if not bare:
        base = (python / "bin/python3").resolve().parent.parent
        if Path("/usr") not in (base, *base.parents):
            box += ["--ro-bind", str(base), str(base)]
        box += ["--ro-bind", str(python), str(python), "--ro-bind", str(HERE), "/helper",
                "--setenv", "PYTHONPATH", "/helper:/project/src"]
        command = [str(python / "bin/python3"), *command]
    try:
        done = subprocess.run([*box, *command], stdin=subprocess.DEVNULL, capture_output=True, text=True, errors="replace", timeout=until)
    except subprocess.TimeoutExpired:
        raise Late(f"it was still running after {until} seconds, and was ended") from None
    said = (done.stdout + done.stderr).replace("This plugin does not support propagateSizeHints()\n", "")
    return done.returncode, said.strip()


def cut(text):
    return text if len(text) <= MOST_OUTPUT else text[:MOST_OUTPUT * 2 // 3] + "\n… cut …\n" + text[-MOST_OUTPUT // 3:]


def faults_in(rel, text, tree):
    """What is wrong in one file of code."""
    found = []
    drawn = rel.startswith("src/ui/") or rel == "src/main.py"
    for n, line in enumerate(text.splitlines(), 1):
        if len(line) > 140:
            found.append(f"{rel}:{n}: longer than 140 characters")
        if drawn and rel != "src/ui/look.py" and re.search(r"""["']#[0-9a-fA-F]{3,8}["']|setStyleSheet""", line):
            found.append(f"{rel}:{n}: colours and styles come from the theme and src/ui/look.py, not from here")
        if "TODO" in line or "FIXME" in line:
            found.append(f"{rel}:{n}: left to do")
    for node in ast.walk(tree):
        if isinstance(node, ast.ExceptHandler) and node.type is None:
            found.append(f"{rel}:{node.lineno}: a bare except hides every fault")
        if isinstance(node, (ast.Import, ast.ImportFrom)) and rel.startswith("src/"):
            names = [a.name for a in node.names] if isinstance(node, ast.Import) else [node.module or ""]
            tops = {n.split(".")[0] for n in names}
            if tops & NETWORK:
                found.append(f"{rel}:{node.lineno}: goes to the network; the program has to work without it")
            if tops & {"PySide6", "kit"} and rel.startswith(("src/core/", "src/data/")):
                found.append(f"{rel}:{node.lineno}: what is reckoned or kept must know nothing of the window")
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            length = node.end_lineno - node.lineno + 1
            if length > 70:
                found.append(f"{rel}:{node.lineno}: {node.name} has {length} lines")
            if any(isinstance(d, (ast.List, ast.Dict, ast.Set)) for d in node.args.defaults):
                found.append(f"{rel}:{node.lineno}: {node.name} shares a changing default")
        if isinstance(node, ast.Call):
            called = getattr(node.func, "id", "")
            method = getattr(node.func, "attr", "")
            if drawn and (method == "exec" and rel != "src/main.py" or getattr(getattr(node.func, "value", None), "id", "") == "QMessageBox"):
                found.append(f"{rel}:{node.lineno}: stops the program until it is answered; use the kit's Dialog, confirm and toast")
            if called in ("eval", "exec"):
                found.append(f"{rel}:{node.lineno}: {called} runs any text as code")
            if any(k.arg == "shell" and getattr(k.value, "value", False) for k in node.keywords):
                found.append(f"{rel}:{node.lineno}: shell=True runs any text as a command")
    return found


def check(folder):
    """What a look at the code finds, without running it."""
    found, count = [], 0
    for p in sorted(p for d in ("src", "tests", "mockups") for p in (folder / d).rglob("*.py")):
        rel = p.relative_to(folder).as_posix()
        if rel.startswith("src/kit/"):
            continue
        text = p.read_text(encoding="utf-8", errors="replace")
        count += len(text.splitlines())
        try:
            found += faults_in(rel, text, ast.parse(text))
        except SyntaxError as e:
            found.append(f"{rel}:{e.lineno}: it isn't Python: {e.msg}")
    if not (folder / "src/main.py").is_file():
        found.append("src/main.py is missing: it can't be opened or built")
    ours = {p.name: p.read_bytes() for p in (HERE / "kit").glob("*.py")}
    theirs = {p.name: p.read_bytes() for p in (folder / "src/kit").glob("*.py")}
    if ours != theirs:
        found.append("src/kit is " + ("missing" if not theirs else "not as the kit is") + ': {"do": "kit"} puts it there')
    head = f"{count} lines checked: " + (f"{len(found)} found." if found else "nothing found.")
    return "\n".join([head, *found[:80]])


def tests(r, folder, asked):
    """Runs tests/test_*.py, the files side by side, each shut away on its own: (all pass, what it says)."""
    files = sorted((folder / "tests").glob("test_*.py"), key=lambda p: -p.stat().st_size)  # the long ones first
    if not files:
        raise Wrong("there are no tests yet: they go in tests/test_*.py")
    only = ["-k", str(asked["only"])] if asked.get("only") else []

    def one(p):
        began = time.monotonic()
        with tempfile.TemporaryDirectory() as t:
            try:
                code, out = shut_away(r, folder, t, ["-W", "ignore", "-m", "unittest", "discover", "-s", "/project/tests", "-t", "/project/tests",
                                                     "-p", p.name, *only])
            except Late as e:
                code, out = 1, str(e)
        ran = re.search(r"^Ran (\d+) tests?", out, re.M)
        n = int(ran[1]) if ran else 0
        return p.name, code == 0 or n == 0 and ran is not None, n, time.monotonic() - began, out
    with ThreadPoolExecutor(AT_ONCE) as pool:
        done = sorted(pool.map(one, files))
    ran = sum(n for _, _, n, _, _ in done)
    if not ran and all(good for _, good, *_ in done):
        raise Wrong("no test ran" + (f": none has {asked['only']!r} in its name" if only else ""))
    bad = [d for d in done if not d[1]]
    lines = [f"Ran {ran} test{'s' * (ran != 1)}."]
    lines += [f"{name}: {n} test{'s' * (n != 1)}, {'all pass' if good else 'NOT all pass'} ({took:.0f} s)" for name, good, n, took, _ in done if n or not good]
    return not bad, "\n".join(["TESTS FAIL." if bad else "All tests pass.", *lines, *(f"\n== {d[0]}\n{d[4]}" for d in bad)])


def kit(folder):
    """Puts the kit into the project, as it is now."""
    to = folder / "src/kit"
    there = to.is_dir()
    if there:
        shutil.rmtree(to)
    shutil.copytree(HERE / "kit", to, ignore=shutil.ignore_patterns("__pycache__"))
    return f"The kit is in src/kit{', as it is now' if there else ''}: {', '.join(sorted(p.name for p in to.glob('*.py')))}. How it is used, help says."


def keep(folder, name, picture):
    if not name or not all(c.isalnum() or c in "-_" for c in name):
        raise Wrong("picture is a name of letters, digits, - and _")
    (folder / "looks").mkdir(exist_ok=True)
    kept = folder / "looks" / f"{name}.png"
    kept.write_bytes(picture)
    return kept


STEPS = {"click": 1, "twice": 1, "menu": 1, "keys": 1, "type": 2, "choose": 2, "set": 2, "move": 2}


def steps_of(asked):
    steps = asked.get("steps") or []
    good = isinstance(steps, list) and all(
        isinstance(s, list) and s and s[0] in STEPS and len(s) > STEPS[s[0]] for s in steps)
    if not good:
        raise Wrong('steps is a list of steps, such as ["click", "Add"], ["type", "Title", "Ada"], ["choose", "Stage", "Done"], ["set", "Size", 3], ["move", "Login page", "Done"], ["keys", "Ctrl+K"]')
    return steps


def look(r, folder, asked):
    of = inside_of(folder, asked.get("file") or "src/main.py", "file")
    size = lambda k, d, lo, hi: max(lo, min(hi, int(asked.get(k) or d)))
    try:
        width, height = size("width", 1280, 600, 2400), size("height", 800, 400, 1800)
    except (TypeError, ValueError):
        raise Wrong("width and height are numbers") from None
    steps, which = steps_of(asked), asked.get("look")
    if which not in (None, "", "light", "dark"):
        raise Wrong("look is light or dark")
    with tempfile.TemporaryDirectory() as t:
        out, home = Path(t).resolve() / "out", Path(t).resolve() / "home"
        out.mkdir()
        if asked.get("home"):
            shutil.copytree(folder / inside_of(folder, asked["home"], "home"), home)
        home.mkdir(exist_ok=True)
        work = {"file": of, "steps": steps, "width": width, "height": height, "look": which, "tour": bool(asked.get("tour")), "today": str(asked.get("today") or "")}
        (out / "work.json").write_text(json.dumps(work), encoding="utf-8")
        _, said = shut_away(r, folder, out, ["/helper/look.py"], home=home)
        if not (out / "seen.json").is_file():
            raise Wrong(f"{of} opened no window, and said:\n{said[-3000:] or 'nothing'}")
        seen = json.loads((out / "seen.json").read_text(encoding="utf-8"))
        if seen["problem"]:
            raise Wrong(f"{of} failed:\n{seen['problem'][-3000:]}")
        shots = [(out / f"{n}.png").read_bytes() for n in range(len(seen["views"]))]
    name = str(asked.get("picture") or "")
    lines = [f"{of}: the window \u201c{seen['title']}\u201d" + (f", after {len(steps)} steps" if steps else "") + ":"]
    if seen["stopped"]:
        lines.append(f"STOPPED at step {seen['stopped']}")
    many = len(shots) > 1
    for n, v in enumerate(seen["views"]):
        lines.append(f"\n{v['name'] or 'At ' + ' by '.join(map(str, v['size']))}{', a dialog or menu over it' if v['over'] else ''}:")
        lines += [f"- {f}" for f in v["faults"]] or ["- nothing found that can be measured"]
        if name:
            part = re.sub("[^a-z0-9]+", "-", v["name"].lower()).strip("-")
            lines.append(f"  picture: {keep(folder, f'{name}-{part}' if many else name, shots[n])}")
    if name:
        lines.append("\nWhat is measured is the least of it: see the pictures with your tool see_picture, if you have it, and judge them as they are.")
    if not many:
        lines += ["\nWhat is on it, from top to bottom:", *seen["views"][0]["seen"]]
    return "\n".join(lines)


#: parts of Qt that a program with windows of this kind has no use for
LEFT_OUT = ["PySide6.QtQml", "PySide6.QtQuick", "PySide6.QtNetwork", "PySide6.QtOpenGL", "PySide6.QtSql", "PySide6.QtTest", "tkinter", "unittest"]


def build(r, folder):
    good, said = tests(r, folder, {})
    if not good:
        raise Wrong(f"not built: its tests fail\n{said}")
    name = folder.name
    with tempfile.TemporaryDirectory() as t:
        out = Path(t).resolve()
        (out / "start.py").write_text("import runpy, sys\nsys.path.insert(0, '/project/src')\nimport main\nmain.main()\n", encoding="utf-8")
        modules = [".".join(p.relative_to(folder / "src").with_suffix("").parts).removesuffix(".__init__")
                   for p in sorted((folder / "src").rglob("*.py"))]
        hidden = [a for m in modules for a in ("--hidden-import", m)]
        # what isn't code goes with it, and is found beside the code as it is here
        beside = {p.parent.relative_to(folder / "src").as_posix() for p in (folder / "src").rglob("*")
                  if p.is_file() and p.suffix not in (".py", ".pyc")}
        hidden += [a for d in sorted(beside) for a in ("--add-data", f"/project/src/{d}:{d}")]
        code, text = shut_away(r, folder, out, [
            "-I", "-m", "PyInstaller", "--onefile", "--noconfirm", "--log-level", "ERROR", "--name", name, "--paths", "/project/src",
            "--collect-data", "qtawesome", *[a for m in LEFT_OUT for a in ("--exclude-module", m)], *hidden, "--distpath", "/out/dist", "--workpath", "/out/work", "--specpath", "/out", "/out/start.py"])
        made = out / "dist" / name
        if code or not made.is_file():
            raise Wrong(f"not built: PyInstaller failed\n{text[-3000:]}")
        # as the user will have it: no Python, an empty home; it has to stay open
        try:
            _, said_then = shut_away(r, folder, out, [f"/out/dist/{name}"], bare=True, until=8)
        except Wrong:
            said_then = None
        if said_then is not None:
            raise Wrong(f"not kept: built, it opens no window that stays\n{said_then[-3000:]}")
        kept = folder / "dist" / name
        kept.parent.mkdir(exist_ok=True)
        kept.unlink(missing_ok=True)
        shutil.copy2(made, kept)
    digest = hashlib.sha256(kept.read_bytes()).hexdigest()
    return (f"Built dist/{name}: {kept.stat().st_size // 1_000_000} MB, sha256 {digest}\nOne file, which runs without Python on a computer like "
            f"this one. It was opened with an empty home and stayed open.\n{said.splitlines()[0]}")


def do(r, asked):
    what = asked.get("do")
    if what == "help":  # for everyone: Jinson tells an AI only a helper's first paragraph
        return (Path(__file__).parent / "README.md").read_text(encoding="utf-8")
    if what not in ("check", "tests", "look", "build", "kit"):
        raise Wrong('do is one of "help", "kit", "check", "tests", "look", "build"')
    if what not in r["may"]:
        raise Wrong(f"{what} is not yours to do; yours are: {', '.join(['help', *r['may']])}")
    folder = project(r, asked)
    if what == "check":
        return check(folder)
    if what == "kit":
        return kit(folder)
    if what == "tests":
        return tests(r, folder, asked)[1]
    return look(r, folder, asked) if what == "look" else build(r, folder)


def main():
    try:
        asked = json.loads(sys.stdin.read() or "{}")
        if not isinstance(asked, dict):
            raise Wrong("give a JSON object, such as {\"do\": \"tests\", \"project\": \"my-desk\"}")
        print(cut(do(role(), asked)))
    except json.JSONDecodeError as e:
        sys.exit(f"the input is not JSON: {e}")
    except (Wrong, OSError) as e:
        sys.exit(cut(str(e)))


if __name__ == "__main__":
    main()
