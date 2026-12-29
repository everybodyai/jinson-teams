#!/usr/bin/env python3
"""Show what is in a team's file, without running or unpacking any of it:

    python3 look.py <file>.jinson.zip            who is in it, what each asks for, which helpers it has
    python3 look.py <file>.jinson.zip --all      and every text and program in it, whole

Control characters are shown as marks, so that nothing in a file can write over what you read.
"""
import io
import sys
import zipfile

MOST = 4 << 20


def shown(data):
    """The bytes as text that can't play tricks on a terminal, or None if they are no text."""
    try:
        text = data.decode("utf-8")
    except UnicodeDecodeError:
        return None
    return "".join(c if c in "\n\t" or c.isprintable() else f"<{ord(c):04X}>" for c in text)


def files(data, at=""):
    """Every file in it, and in the experts' own files in it."""
    with zipfile.ZipFile(io.BytesIO(data)) as z:
        for f in z.infolist():
            if f.is_dir():
                continue
            if f.file_size > MOST:
                yield f"{at}{f.filename}", None
                continue
            held = z.read(f)
            if f.filename.endswith(".expert.zip") and not at:
                yield from files(held, f"{f.filename}: ")
            else:
                yield f"{at}{f.filename}", held


def main():
    args = [a for a in sys.argv[1:] if a != "--all"]
    if len(args) != 1 or args[0].startswith("-"):
        sys.exit(__doc__)
    whole = "--all" in sys.argv[1:]
    with open(args[0], "rb") as f:
        try:
            held = list(files(f.read()))
        except zipfile.BadZipFile:
            sys.exit("This is not a zip file, or it is broken.")
    if not any(name == "jinson.toml" for name, _ in held):
        sys.exit("This is not a file that Jinson exported.")
    for name, data in held:
        text = None if data is None else shown(data)
        clean = shown(name.encode("utf-8", "replace"))
        if text is None:
            print(f"!! {clean}: {'larger than 4 MB' if data is None else 'not a text'}, so it isn't shown. Look at it before you trust it.")
        elif whole or name.endswith(("export.toml", "helper.toml")):
            print(f"\n=== {clean}\n{text.rstrip()}")
        else:
            print(f"    {clean} ({len(data)} bytes)")
    if "history = true" in (shown(dict(held)["jinson.toml"] or b"") or "").split("[")[0]:
        print("\n!! It has the experts' history in it. That may be private: export it again without the history.")


if __name__ == "__main__":
    main()
