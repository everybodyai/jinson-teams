# team-board

Where the team's experts talk to each other about a project. Input: {"do": "read", "project": "…"} or {"do": "say", "project": "…", "to": "Developer", "text": "…"}; `to` is one of the team, several, or everyone. Kept in the project as `TEAM.md`, so that the user can read it along.

Input, a JSON object:

- `{"do": "read", "project": "word-count"}`: all that was said; with `"to": "Developer"` only what is for that one or for everyone.
- `{"do": "say", "project": "word-count", "to": "Tester", "text": "What should an empty file give?"}`: `to` is one of the team, or `everyone`. Who says it is added by itself.
