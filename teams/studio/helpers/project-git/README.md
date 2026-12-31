# project-git

Keeps the history of a project with git, on this computer only: it never sends anything anywhere. Each expert saves only the files that are its own to write, under its own name. Input: {"do": "start" | "save" | "history" | "changes" | "branches" | "branch" | "merge" | "undo" | "mark" | "versions", "project": "word-count", …}. What may be done depends on whose helper it is.

Input, a JSON object:

- `{"do": "start", "project": "word-count"}`: begin its history, with what is there and, if it has none, a `.gitignore` for what is built, secrets and what belongs to the computer. Once is enough.
- `{"do": "save", "project": "word-count", "what": "Counts words in several files"}`: keep your files as they are now, with what you did in a line.
- `{"do": "history", "project": "word-count"}`: what was saved, by whom, the last first; with `"path"` only of that file.
- `{"do": "changes", "project": "word-count"}`: what is not saved yet; with `"since": "a1b2c3d"` (or a branch) what changed since then.
- `{"do": "branch", "project": "word-count", "branch": "print-view"}`: a copy to work in apart, which is a project of its own called `word-count--print-view`. All helpers take that name. The project itself stays as it is and works meanwhile.
- `{"do": "branches", "project": "word-count"}`: the copies there are.
- `{"do": "merge", "project": "word-count", "branch": "print-view"}`: take what was done in the copy into the project, with the notes on its board and its pictures in `looks/`, and take the copy away. Refused, with nothing changed, if something isn't saved or both changed the same lines.
- `{"do": "undo", "project": "word-count", "commit": "a1b2c3d"}`: take back what one save changed. The history keeps both.

- `{"do": "mark", "project": "word-count", "version": "v0.1", "what": "Counts the words of one file"}`: what is there now is that version. Refused if something isn't saved. A version stays as it was marked; `changes` takes it for `since`.
- `{"do": "versions", "project": "word-count"}`: the versions there are.

The team's board (`TEAM.md`), what was built (`dist/`) and pictures of it (`looks/`) are not part of the history. It needs `git`, version 2.28 or newer.
