# project-run

Checks, tests, runs and builds a project. Input: {"do": "check" | "tests" | "run" | "build", "project": "word-count"}; for run also "args": ["a.txt"], "files": {"a.txt": "its text"} laid beside the program, "stdin": "…", "built": true. The code runs shut away: no network, none of the user's files, the project only to read, a minute at most. What may be done depends on whose helper it is.

Input, a JSON object:

- `{"do": "check", "project": "word-count"}`: what a look at the code finds, without running it.
- `{"do": "tests", "project": "word-count"}`: runs `tests/test_*.py` (unittest).
- `{"do": "run", "project": "word-count", "args": ["a.txt", "--top", "3"], "files": {"a.txt": "a b a"}, "stdin": ""}`: runs `src/word_count/__main__.py` with those files beside it, and shows what it printed and wrote. With `"built": true` it runs what was built instead: the program of its own if there is one, else the file for Python.
- `{"do": "build", "project": "word-count"}`: only if the tests pass, makes `dist/word-count.pyz`, one file that runs with Python, and tries its `--help`. With PyInstaller installed (`pipx install pyinstaller`) also `dist/word-count`, a program that runs without Python on a computer like this one: made on Linux it is for Linux, on Windows it is an `.exe`.
