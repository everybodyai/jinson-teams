#!/usr/bin/env python3
"""List, read, write and take away the files of a project. See README.md."""
import json
import sys
from fnmatch import fnmatch
from pathlib import Path

MOST_READ = 60_000
#: where files go that are taken away
REMOVED = ".removed"
SKIPPED = {"__pycache__", ".git", "dist", REMOVED}


class Wrong(Exception):
    """What the caller did wrong, in words for it."""


def role():
    """Where the projects are and what may be written, from role.json."""
    r = json.loads((Path(__file__).parent / "role.json").read_text(encoding="utf-8"))
    if "--here" in sys.argv:  # its own tests: the working folder
        r["projects"] = "."
    return r


def within(base, name):
    """`name` below `base`, wherever links lead."""
    base = base.resolve()
    path = (base / str(name)).resolve()
    if path == base or base not in path.parents:
        raise Wrong(f"{name!r} is not within {base.name}")
    return path


def project(r, asked, must_be=True):
    name = str(asked.get("project", "")).strip()
    if not name or not all(c.isalnum() or c in "-_" for c in name):
        raise Wrong("give project: its folder's name, of letters, digits, - and _")
    folder = within(Path(r["projects"]), name)
    if must_be and not folder.is_dir():
        raise Wrong(f"there is no project {name!r}; there are: {', '.join(projects(r)) or 'none'}")
    return folder


def projects(r):
    base = Path(r["projects"])
    return sorted(p.name for p in base.iterdir() if p.is_dir()) if base.is_dir() else []


def files(folder):
    for p in sorted(folder.rglob("*")):
        if p.is_file() and not SKIPPED & set(p.relative_to(folder).parts[:-1]):
            yield p


def may_write(r, folder, path):
    rel = path.relative_to(folder.resolve()).as_posix()
    if not any(fnmatch(rel, w) for w in r["write"]):
        raise Wrong(f"{rel} is not yours to write; yours are: {', '.join(r['write']) or 'none'}")
    return rel


def do(r, asked):
    what = asked.get("do")
    if what == "projects":
        return "\n".join(projects(r)) or "No projects yet."
    if what == "new":
        if not r.get("new"):
            raise Wrong("you don't make projects")
        folder = project(r, asked, must_be=False)
        if folder.exists():
            raise Wrong(f"{folder.name} is there already")
        package = folder.name.replace("-", "_").lower()
        if not package.isidentifier():
            raise Wrong("a project's name begins with a letter")
        # another kind of project than a Python program: role.json says its folders
        if r.get("folders"):
            for d in r["folders"]:
                within(folder, d).mkdir(parents=True)
            return f"Made {folder.name}, with the folders {', '.join(r['folders'])}."
        for d in (f"src/{package}", "tests"):
            (folder / d).mkdir(parents=True)
        return f"Made {folder.name}: the code goes in src/{package}/, its tests in tests/."
    folder = project(r, asked)
    if what == "list":
        lines = [f"{p.relative_to(folder).as_posix()}  {p.stat().st_size} bytes" for p in files(folder)]
        return "\n".join(lines) or "It has no files yet."
    if what not in ("read", "write", "replace", "remove"):
        raise Wrong('do is one of "projects", "new", "list", "read", "write", "replace", "remove"')
    if not asked.get("path"):
        raise Wrong("give path: the file, from the project's folder")
    path = within(folder, asked["path"])
    if what == "write":
        rel = may_write(r, folder, path)
        text = asked.get("text")
        if not isinstance(text, str):
            raise Wrong("give text: the whole file")
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text if text.endswith("\n") else text + "\n", encoding="utf-8")
        return f"Wrote {rel}: {len(text.splitlines())} lines."
    if not path.is_file():
        raise Wrong(f"there is no file {asked['path']}")
    if what == "remove":
        rel = may_write(r, folder, path)
        to = folder / REMOVED / rel
        while to.exists():
            to = to.with_name(to.name + "~")
        to.parent.mkdir(parents=True, exist_ok=True)
        path.rename(to)
        return f"Took away {rel}; it is in {REMOVED}/ if it is needed after all."
    text = path.read_text(encoding="utf-8", errors="replace")
    if what == "read":
        if len(text) > MOST_READ:
            return text[:MOST_READ] + f"\n… cut: the file has {len(text)} characters"
        return text or "(empty)"
    rel = may_write(r, folder, path)
    old, new = asked.get("old"), asked.get("new")
    if not isinstance(old, str) or not old or not isinstance(new, str):
        raise Wrong("give old, the text there, and new, what it becomes")
    if (n := text.count(old)) != 1:
        raise Wrong(f"old is in {rel} {n} times; it must be there exactly once")
    path.write_text(text.replace(old, new), encoding="utf-8")
    return f"Changed {rel}."


def main():
    try:
        asked = json.loads(sys.stdin.read() or "{}")
        if not isinstance(asked, dict):
            raise Wrong("give a JSON object, such as {\"do\": \"projects\"}")
        print(do(role(), asked))
    except json.JSONDecodeError as e:
        sys.exit(f"the input is not JSON: {e}")
    except (Wrong, OSError) as e:
        sys.exit(str(e))


if __name__ == "__main__":
    main()
