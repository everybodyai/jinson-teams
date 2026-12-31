#!/usr/bin/env python3
"""Turn a team's folder into the file that Jinson imports, and back.

    python3 team.py pack teams/kitchen                 makes kitchen.jinson.zip, to import in Jinson
    python3 team.py unpack garden.jinson.zip <folder>  makes a new folder of plain text from what Jinson exported

Nothing in a team is run. In a team's folder are:

    README.md            for people; it doesn't go into the file
    jinson.toml          who is in the team, what the team is for, and how it makes its things
    experts/<expert>/    what it does (expert.md), its settings, and what it asks for (export.toml)
    helpers/<helper>/    a program that several experts use. What only one of them has of it,
                         such as its role.json, is under experts/<expert>/helpers/<helper>/
"""
import hashlib
import io
import re
import sys
import tomllib
import zipfile
from pathlib import Path

LIST, OWN = "jinson.toml", "export.toml"
KINDS = ("experts", "skills", "topics", "categories")
ENDING, EXPERT = ".jinson.zip", ".expert.zip"
MOST, MOST_ALL = 4 << 20, 64 << 20


def stop(why):
    sys.exit(f"error: {why}")


def plain(path):
    """The path, if it is one of plain names on every system."""
    for part in path.split("/"):
        if not part or part[0] == "." or part[-1] in ". " or re.search(r'[\\:*?"<>|]', part) or not part.isprintable():
            stop(f"a path that isn't allowed: {path!r}")
    return path


def text(name, data):
    """The bytes as they are, if they are text that hides nothing."""
    try:
        held = data.decode("utf-8")
    except UnicodeDecodeError:
        stop(f"{name} is not a text. A team is made of texts and programs' sources only.")
    for n, line in enumerate(held.split("\n"), 1):
        for c in line.removesuffix("\r"):
            # emoji are joined with the first two
            if not (c == "\t" or c.isprintable() or c in "\u200d\u200c\u00a0\u202f"):
                stop(f"{name}, line {n}, has a character that can't be seen: U+{ord(c):04X}")
    return data


def digest(path, data):
    """As Jinson makes it: experts-core, manifest::digest."""
    p = path.encode()
    return "sha256:" + hashlib.sha256(len(p).to_bytes(8, "little") + p + len(data).to_bytes(8, "little") + data).hexdigest()


def without_files(name, data):
    """The list without its table [files]: the digests, which are made anew."""
    held = data.decode()
    kept = re.sub(r"(?ms)^\[files\]\n(?:\"[^\n]*\n|\n)*", "", held).rstrip("\n") + "\n"
    want = tomllib.loads(held)
    want.pop("files", None)
    if tomllib.loads(kept) != want:
        stop(f"{name} isn't written as Jinson writes it")
    return kept.encode()


def with_files(name, data, files):
    if "files" in tomllib.loads(data.decode()):
        stop(f"{name} has a table [files]: take it out, it is made here")
    rows = "".join(f'"{p}" = "{digest(p, files[p])}"\n' for p in sorted(files))
    return data.rstrip(b"\n") + b"\n\n[files]\n" + rows.encode()


def zipped(files):
    out = io.BytesIO()
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as z:
        for name, data in files.items():
            z.writestr(zipfile.ZipInfo(name), data, zipfile.ZIP_DEFLATED)
    return out.getvalue()


def unzipped(data, room):
    """Every file in it. `room` is how much may still come, in a list of one."""
    out = {}
    with zipfile.ZipFile(io.BytesIO(data)) as z:
        for f in z.infolist():
            if f.is_dir():
                continue
            with z.open(f) as held:
                most = min(MOST, room[0])
                got = held.read(most + 1)
            if len(got) > most:
                stop(f"{f.filename!r} is too large")
            room[0] -= len(got)
            if plain(f.filename) in out:
                stop(f"{f.filename} is in it twice")
            out[f.filename] = got
    return out


def below(folder):
    """Every file below the folder, as text."""
    out = {}
    for p in sorted(folder.rglob("*")):
        if p.is_symlink():
            stop(f"{p} is a link")
        if p.is_file() and "__pycache__" not in p.parts:
            out[plain(p.relative_to(folder).as_posix())] = text(p, p.read_bytes())
    return out


def pack(folder):
    if not (folder / LIST).is_file():
        stop(f"{folder} has no {LIST}: it isn't a team's folder")
    there = {k: below(folder / k) for k in (*KINDS, "helpers")}
    head = text(LIST, (folder / LIST).read_bytes())
    ids = {i["id"] for i in tomllib.loads(head.decode())["item"] if i["kind"] == "expert"}
    if ids != (found := {p.split("/")[0] for p in there["experts"]}):
        stop(f"{LIST} and the folder experts differ: {', '.join(sorted(ids ^ found))}")
    files = {f"{k}/{p}": d for k in KINDS if k != "experts" for p, d in there[k].items()}
    used = set()
    for one in sorted(ids):
        own = {p.split("/", 1)[1]: d for p, d in there["experts"].items() if p.startswith(f"{one}/")}
        if not {OWN, "expert.md", "expert.toml"} <= own.keys():
            stop(f"experts/{one} needs {OWN}, expert.md and expert.toml")
        manifest = own.pop(OWN)
        for helper in {p.split("/")[1] for p in own if p.startswith("helpers/")}:
            used.add(helper)
            shared = {f"helpers/{p}": d for p, d in there["helpers"].items() if p.startswith(f"{helper}/")}
            own = shared | own
        own = dict(sorted(own.items()))
        files[f"experts/{one}{EXPERT}"] = zipped({OWN: with_files(f"{one}/{OWN}", manifest, own)} | own)
    if idle := {p.split("/")[0] for p in there["helpers"]} - used:
        stop(f"no expert uses {', '.join(sorted(idle))}: who does has a file of its own in experts/<expert>/helpers/<helper>")
    out = Path(folder.resolve().name + ENDING)
    out.write_bytes(zipped({LIST: with_files(LIST, head, files)} | files))
    print(f"{out}: {len(ids)} experts. In Jinson: Experts, Export or import.")


def share_helpers(experts):
    """What all copies of a helper have alike, once. Changes `experts`."""
    shared = {}
    for helper in sorted({p.split("/")[1] for own in experts.values() for p in own if p.startswith("helpers/")}):
        at = f"helpers/{helper}/"
        copies = [{p: d for p, d in own.items() if p.startswith(at)} for own in experts.values()]
        copies = [c for c in copies if c]
        alike = {p: d for p, d in copies[0].items() if all(c.get(p) == d for c in copies)}
        # each needs a file of its own left: it says who uses the helper
        if len(copies) > 1 and all(len(c) > len(alike) for c in copies):
            shared |= alike
            for own in experts.values():
                if any(p.startswith(at) for p in own):
                    for p in alike:
                        del own[p]
    return shared


def readme(held):
    group = (held.get("group") or [{}])[0]
    out = [f"# {group.get('name', 'A team of experts')}", "", group.get("about", "What the team does."), "",
           "| Expert | What it does |", "| --- | --- |"]
    out += [f"| {i['name']} | {i.get('about', '')} |" for i in held["item"] if i["kind"] == "expert"]
    return ("\n".join(out) + "\n\n**What it needs:** \n").encode()


def unpack(file, folder):
    if folder.exists() and any(folder.iterdir()):
        stop(f"{folder} is there already: give a new folder")
    try:
        files = unzipped(file.read_bytes(), room := [MOST_ALL])
        if LIST not in files:
            stop("this isn't a file that Jinson exported")
        held = tomllib.loads(files[LIST].decode())
        if held["format"] != 1:
            stop("it was made by a newer Jinson: get this script anew")
        if held["history"]:
            stop("it has the experts' history in it, which may be private: export it again without the history")
        head = without_files(LIST, files.pop(LIST)).decode()
        experts, out = {}, {}
        for name, data in files.items():
            if not (name.startswith("experts/") and name.endswith(EXPERT)):
                out[name] = data
                continue
            one = name.removeprefix("experts/").removesuffix(EXPERT)
            # the day it was made is no part of its name here
            short = re.sub(r"-\d{8}$", "", one)
            if short in experts or f"{short}{EXPERT}" in files:
                short = one
            head, n = re.subn(rf'(?m)^id = "{re.escape(one)}"$', f'id = "{short}"', head)
            if n != 1:
                stop(f"{LIST} doesn't name {one}")
            experts[short] = unzipped(data, room)
            experts[short][OWN] = without_files(f"{one}/{OWN}", experts[short][OWN])
    except (zipfile.BadZipFile, UnicodeDecodeError, tomllib.TOMLDecodeError, KeyError) as e:
        stop(f"this isn't a file that Jinson exported, or it is broken: {e!r}")
    out |= share_helpers(experts)
    out |= {f"experts/{one}/{p}": d for one, own in experts.items() for p, d in own.items()}
    out |= {LIST: head.encode(), "README.md": readme(held)}
    # all of it is looked at before anything is written
    for name, data in out.items():
        text(name, data)
    for name, data in out.items():
        to = folder / plain(name)
        to.parent.mkdir(parents=True, exist_ok=True)
        to.write_bytes(data)
    print(f"{folder}: {len(experts)} experts, {len(out)} files. Read them through, and say in README.md what the team needs.")


if __name__ == "__main__":
    match sys.argv[1:]:
        case ["pack", folder]:
            pack(Path(folder))
        case ["unpack", file, folder]:
            unpack(Path(file), Path(folder))
        case _:
            sys.exit(__doc__)
