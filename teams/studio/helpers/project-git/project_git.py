#!/usr/bin/env python3
"""Keep the history of a project with git, on this computer only. See README.md."""
import json
import os
import shutil
import subprocess
import sys
import time
from contextlib import contextmanager
from fnmatch import fnmatch
from pathlib import Path

try:
    import fcntl
except ImportError:  # Windows
    fcntl = None

MOST = 60_000
MAIN = "main"
#: between a project's name and that of a branch, in the name of its copy
APART = "--"
#: not part of the history: the board, on which all write, what is built, and pictures of it
LEFT_OUT = ["TEAM.md", "dist/", "looks/", ".removed/", "__pycache__/"]
#: the project's own .gitignore, if it has none: for whoever takes it to a place of theirs
IGNORED = """\
# made anew by running or building
__pycache__/
*.py[cod]
.venv/
venv/
node_modules/
/build/
/dist/
/target/
*.spec

# what is no one else's business
.env
.env.*
!.env.example
*.pem
*.key
*.log

# of the computer or the editor
.DS_Store
Thumbs.db
desktop.ini
.idea/
.vscode/
*.swp
*~
"""
#: what git says when another expert is saving at this moment
BUSY = ("index.lock", "cannot lock ref", "Unable to create")


class Wrong(Exception):
    """What the caller did wrong, in words for it."""


def role():
    """Where the projects are, who this is and what it may do, from role.json."""
    r = json.loads((Path(__file__).parent / "role.json").read_text(encoding="utf-8"))
    if "--here" in sys.argv:  # its own tests: the working folder, and all may be done
        r.update(projects=".", may=["start", "branch", "merge", "undo", "mark"])
    return r


def git(folder, *args, who="Jinson", fails=False):
    """Nothing of the user's own settings of git, and no program a project might name."""
    env = {"PATH": os.environ.get("PATH", "/usr/bin:/bin"), "HOME": "/nonexistent", "LC_ALL": "C.UTF-8",
           "GIT_CONFIG_GLOBAL": os.devnull, "GIT_CONFIG_NOSYSTEM": "1", "GIT_TERMINAL_PROMPT": "0", "GIT_EDITOR": "true"}
    for kind in ("AUTHOR", "COMMITTER"):
        env[f"GIT_{kind}_NAME"], env[f"GIT_{kind}_EMAIL"] = who, "expert@jinson.invalid"
    command = ["git", "-c", "core.hooksPath=/dev/null", "-c", "core.fsmonitor=false", "-c", "core.quotePath=false", *args]
    until = time.monotonic() + 20
    while True:
        try:
            r = subprocess.run(command, cwd=folder, env=env, capture_output=True, text=True, errors="replace")
        except FileNotFoundError:
            raise Wrong("git isn't installed on this computer: tell the user") from None
        if r.returncode and any(b in r.stderr for b in BUSY) and time.monotonic() < until:
            time.sleep(0.1)
            continue
        if r.returncode and not fails:
            raise Wrong((r.stderr or r.stdout).strip() or f"git {args[0]} failed")
        return r


def named(asked, key):
    name = str(asked.get(key, "")).strip()
    if not name or name[0] == "-" or not all(c.isalnum() or c in "-_" for c in name):
        raise Wrong(f"give {key}: a name of letters, digits, - and _")
    return name


def project(r, asked):
    base = Path(r["projects"]).resolve()
    name = named(asked, "project")
    folder = base / name
    if not folder.is_dir() or folder.resolve() != folder:
        raise Wrong(f"there is no project {name!r}")
    return folder


def begun(folder):
    if not (folder / ".git").exists():
        raise Wrong(f"{folder.name} has no history yet: the one who leads the project begins it with \"start\"")
    return folder


def not_saved(folder):
    """The files that are not as they were saved last."""
    out = git(folder, "status", "--porcelain", "-z", "--no-renames", "--untracked-files=all").stdout
    return [e[3:] for e in out.split("\0") if e]


def changed(files):
    shown = ", ".join(files[:12])
    return shown + (f" and {len(files) - 12} more" if len(files) > 12 else "")


def count(n):
    return f"{n} file" + ("" if n == 1 else "s")


@contextmanager
def alone(folder):
    """One at a time: git reads its list of files before it locks it, and so may lose what another adds meanwhile."""
    at = Path(folder, git(folder, "rev-parse", "--git-dir").stdout.strip()) / "experts.lock"
    with at.open("w") as f:
        if fcntl:
            fcntl.flock(f, fcntl.LOCK_EX)
        yield


def save(r, folder, what):
    with alone(folder):
        return saved(r, folder, what)


def saved(r, folder, what):
    own = [f for f in not_saved(folder) if any(fnmatch(f, w) for w in r["write"])]
    if not own:
        return "Nothing of yours has changed since it was saved."
    git(folder, "add", "-A", "--", *(f":(literal){f}" for f in own))
    # only these, whatever another has ready at this moment
    git(folder, "commit", "-q", "-m", what, "--only", "--", *(f":(literal){f}" for f in own), who=r["who"])
    at = git(folder, "log", "-1", "--format=%h", "--author", r["who"]).stdout.strip()
    return f"Saved as {at}: {changed(own)}."


def commit_of(folder, name):
    name = str(name).strip()
    if not name or name[0] == "-":
        raise Wrong("give the save's number, as \"history\" has it")
    r = git(folder, "rev-parse", "--verify", "--quiet", f"{name}^{{commit}}", fails=True)
    if r.returncode:
        raise Wrong(f"there is no save {name!r} in the history of {folder.name}")
    return r.stdout.strip()


def cut(text):
    return text if len(text) <= MOST else text[:MOST] + f"\n… cut: it has {len(text)} characters"


def whole(folder):
    """The project itself, not a copy of it."""
    if APART in folder.name:
        raise Wrong(f"{folder.name} is a copy: give the project itself, {folder.name.split(APART)[0]}")
    return folder


def keep(copy, folder):
    """What was said on the board of `copy`, and its pictures, go to the project."""
    board, theirs = folder / "TEAM.md", copy / "TEAM.md"
    if theirs.is_file() and not theirs.is_symlink() and not board.is_symlink():
        said = theirs.read_text(encoding="utf-8").split("\n### ")[1:]
        with board.open("a", encoding="utf-8") as f:
            if fcntl:
                fcntl.flock(f, fcntl.LOCK_EX)
            if not f.tell():
                f.write(f"# What the team says about {folder.name}\n")
            n = len(board.read_text(encoding="utf-8").split("\n### ")[1:])
            for i, note in enumerate(said, n + 1):
                f.write(f"\n### {i}. {note.split('. ', 1)[-1].strip()}\n")
    pictures = folder / "looks"
    if (copy / "looks").is_dir() and not pictures.is_symlink():
        pictures.mkdir(exist_ok=True)
        for p in (copy / "looks").iterdir():
            if p.is_file() and not p.is_symlink() and not (pictures / p.name).is_symlink():
                shutil.copy2(p, pictures / p.name)


def do(r, asked):
    what = asked.get("do")
    all_may = ["save", "history", "changes", "branches", "versions"]
    if what not in all_may + ["start", "branch", "merge", "undo", "mark"]:
        raise Wrong('do is one of "start", "save", "history", "changes", "versions", "branches", "branch", "merge", "undo", "mark"')
    if what not in all_may + r["may"]:
        raise Wrong(f"{what!r} is not yours to do: ask the one who leads the project")
    folder = project(r, asked)
    if what == "start":
        whole(folder)
        if (folder / ".git").exists():
            return f"{folder.name} has a history already."
        git(folder, "init", "-q", "-b", MAIN)
        (folder / ".git/info").mkdir(exist_ok=True)
        (folder / ".git/info/exclude").write_text("\n".join(LEFT_OUT) + "\n", encoding="utf-8")
        ignore = folder / ".gitignore"
        n = len(not_saved(folder))
        if not ignore.exists() and not ignore.is_symlink():
            ignore.write_text(IGNORED, encoding="utf-8")
        git(folder, "add", "-A")
        git(folder, "commit", "-q", "--allow-empty", "-m", "Begun", who=r["who"])
        return f"The history of {folder.name} begins, with {count(n)}."
    begun(folder)
    if what == "save":
        line = " ".join(str(asked.get("what", "")).split())
        if not line:
            raise Wrong("give what: what you did, in a line")
        return save(r, folder, line[:200])
    if what == "history":
        of = ["--", f":(literal){asked['path']}"] if asked.get("path") else []
        out = git(folder, "log", "-40", "--date=format:%Y-%m-%d %H:%M", "--format=%h %ad %an: %s%d", "--decorate-refs=refs/tags/", *of).stdout
        return out.strip() or "Nothing was saved of that."
    if what == "changes":
        if asked.get("since"):
            return cut(git(folder, "diff", "--no-ext-diff", "--no-textconv", commit_of(folder, asked["since"])).stdout) or "Nothing changed."
        files = not_saved(folder)
        diff = git(folder, "diff", "--no-ext-diff", "--no-textconv", "HEAD").stdout
        return cut(f"Not saved: {changed(files)}.\n{diff}") if files else "All is saved."
    if what == "versions":
        out = git(folder, "for-each-ref", "refs/tags", "--sort=creatordate", "--format=%(refname:short) %(creatordate:format:%Y-%m-%d %H:%M) %(contents:subject)").stdout
        return out.strip() or "No version was marked yet."
    if what == "mark":
        whole(folder)
        version = str(asked.get("version", "")).strip()
        if not version or version[0] in "-." or ".." in version or version[-1] == "." or not all(c.isalnum() or c in "-_." for c in version):
            raise Wrong('give version: a short name such as "v0.1", of letters, digits, points, - and _')
        line = " ".join(str(asked.get("what", "")).split())
        if not line:
            raise Wrong("give what: what one can do with this version, in a line")
        if left := not_saved(folder):
            raise Wrong(f"not saved yet: {changed(left)}. Have them saved first")
        if git(folder, "tag", "-a", version, "-m", line[:300], who=r["who"], fails=True).returncode:
            raise Wrong(f"{version} is marked already; what is marked stays as it is: take the next one")
        return f"Marked as {version}: {line[:300]}"
    if what == "undo":
        at = commit_of(folder, asked.get("commit", ""))
        if not_saved(folder):
            raise Wrong(f"not saved yet: {changed(not_saved(folder))}. Have them saved first")
        if git(folder, "revert", "--no-edit", at, who=r["who"], fails=True).returncode:
            git(folder, "revert", "--abort", fails=True)
            raise Wrong("it can't be taken back by itself: what it changed was changed again since, or it is a merge")
        return f"Taken back: {git(folder, 'log', '-1', '--format=%s', at).stdout.strip()}"
    whole(folder)
    copies = {p.name.split(APART, 1)[1]: p for p in sorted(folder.parent.glob(f"{folder.name}{APART}*")) if p.is_dir()}
    if what == "branches":
        return "\n".join(f"{b}: work in the project {p.name}" for b, p in copies.items()) or "No branches."
    branch = named(asked, "branch")
    if APART in branch or branch == MAIN:
        raise Wrong(f"{branch!r} can't be a branch's name")
    if what == "branch":
        if branch in copies:
            raise Wrong(f"{branch} is there already: work in the project {copies[branch].name}")
        copy = folder.parent / f"{folder.name}{APART}{branch}"
        git(folder, "worktree", "prune")
        git(folder, "worktree", "add", "-q", "-b", branch, str(copy), MAIN)
        left = not_saved(folder)
        return (f"Made {copy.name}: give that as the project to those who work on it."
                + (f" Not in it, as they weren't saved: {changed(left)}." if left else ""))
    if branch not in copies:
        raise Wrong(f"there is no branch {branch!r}; there are: {', '.join(copies) or 'none'}")
    for place in (copies[branch], folder):
        if left := not_saved(place):
            raise Wrong(f"not saved yet in {place.name}: {changed(left)}. Have whoever they belong to save them first")
    if git(folder, "merge", "-q", "--no-ff", "-m", f"Took in {branch}", branch, who=r["who"], fails=True).returncode:
        both = git(folder, "diff", "--name-only", "--diff-filter=U").stdout.split("\n")
        git(folder, "merge", "--abort", fails=True)
        raise Wrong(f"both changed the same lines of {changed([b for b in both if b])}. Nothing was changed: have them made alike in {copies[branch].name}, then merge again")
    # what was built there is made anew; the board and the pictures are in no history
    keep(copies[branch], folder)
    git(folder, "worktree", "remove", "--force", str(copies[branch]))
    git(folder, "branch", "-q", "-d", branch)
    return f"{folder.name} has what was done in {branch} now, with its board and pictures; the copy is gone."


def main():
    try:
        asked = json.loads(sys.stdin.read() or "{}")
        if not isinstance(asked, dict):
            raise Wrong("give a JSON object, such as {\"do\": \"history\", \"project\": \"word-count\"}")
        print(do(role(), asked))
    except json.JSONDecodeError as e:
        sys.exit(f"the input is not JSON: {e}")
    except (Wrong, OSError) as e:
        sys.exit(str(e))


if __name__ == "__main__":
    main()
