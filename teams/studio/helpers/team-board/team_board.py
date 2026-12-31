#!/usr/bin/env python3
"""What the team's experts say to each other about a project. See README.md."""
import json
import sys
from datetime import datetime
from pathlib import Path

try:
    import fcntl
except ImportError:  # Windows
    fcntl = None

LONGEST = 2_000
SHOWN = 30


class Wrong(Exception):
    """What the caller did wrong, in words for it."""


def main():
    try:
        r = json.loads((Path(__file__).parent / "role.json").read_text(encoding="utf-8"))
        base = Path("." if "--here" in sys.argv else r["projects"]).resolve()
        asked = json.loads(sys.stdin.read() or "{}")
        name = str(asked.get("project", "")).strip()
        if not name or not all(c.isalnum() or c in "-_" for c in name) or not (base / name).is_dir():
            raise Wrong(f"there is no project {name!r}")
        board = (base / name / "TEAM.md")
        if board.is_symlink():
            raise Wrong("the board is not a file of the project")
        said = board.read_text(encoding="utf-8").split("\n### ")[1:] if board.is_file() else []
        if asked.get("do") == "read":
            only = str(asked.get("to", "")).strip().lower()
            # the names in "2. Tester to Developer, Lead developer, 2026-12-25 10:00"
            told = lambda s: [n.strip().lower() for n in s.split("\n", 1)[0].split(" to ", 1)[-1].split(",")]
            shown = [s for s in said if not only or only in told(s) or "everyone" in told(s)]
            print("\n\n".join(s.strip() for s in shown[-SHOWN:]) or "Nothing yet.")
        elif asked.get("do") == "say":
            names = asked.get("to") or "everyone"
            names = names if isinstance(names, list) else str(names).split(",")
            known = {t.lower(): t for t in [*r["team"], "everyone"]}
            if any(str(n).strip().lower() not in known for n in names):
                raise Wrong(f"to is one or more of: {', '.join(r['team'])}, or everyone")
            to = ", ".join(known[str(n).strip().lower()] for n in names)
            text = str(asked.get("text", "")).strip()
            if not text or len(text) > LONGEST:
                raise Wrong(f"give text, of at most {LONGEST} characters")
            # a line of the text is never taken for the next one's head
            text = text.replace("\n#", "\n\\#")
            new = not board.is_file()
            with board.open("a", encoding="utf-8") as f:
                if fcntl:  # two at work at the same time may speak at once
                    fcntl.flock(f, fcntl.LOCK_EX)
                    said = board.read_text(encoding="utf-8").split("\n### ")[1:]
                    new = not f.tell()
                if new:
                    f.write(f"# What the team says about {name}\n")
                f.write(f"\n### {len(said) + 1}. {r['who']} to {to}, {datetime.now():%Y-%m-%d %H:%M}\n\n{text}\n")
            print(f"Said to {to}.")
        else:
            raise Wrong('do is "read" or "say"')
    except json.JSONDecodeError as e:
        sys.exit(f"the input is not JSON: {e}")
    except (Wrong, OSError) as e:
        sys.exit(str(e))


if __name__ == "__main__":
    main()
