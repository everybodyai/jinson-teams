# project-files

Lists, reads, writes and takes away the files of a project, and nothing outside the teams' folder. Input: {"do": "projects" | "new" | "list" | "read" | "write" | "replace" | "remove", "project": "word-count", "path": "SPEC.md", "text": "the whole file", "old": "…", "new": "…"}, each only where it is needed. What may be written depends on whose helper it is.

Input, a JSON object:

- `{"do": "projects"}`: the projects there are.
- `{"do": "new", "project": "word-count"}`: a new, empty one (if you make projects).
- `{"do": "list", "project": "word-count"}`: its files.
- `{"do": "read", "project": "word-count", "path": "SPEC.md"}`
- `{"do": "write", "project": "word-count", "path": "src/word_count/core.py", "text": "the whole file"}`
- `{"do": "replace", "project": "word-count", "path": "SPEC.md", "old": "text there once", "new": "what it becomes"}`
- `{"do": "remove", "project": "word-count", "path": "src/word_count/old.py"}`: takes away a file of your own that is no longer needed. It goes to `.removed/` in the project.

A project's code is a Python package in `src/` (called like the project, with `_` for `-`), its tests are `tests/test_*.py`.
