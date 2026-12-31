# takedown-book

Reads which firms your exports name in connection with advertising, and keeps what the team finds out: which come first, whom to write to, the mails, the steps, what came back. After each change it writes `ad-takedown/report/takedown.html`. It opens only the files about advertising in an export; it sends nothing. Input: {"do": "help" | "look" | …}. Everyone may look; what may be changed depends on whose helper it is.

Look:

- `{"do": "look"}`: all in short; what still has to be asked of the user; which exports are new; `totals`, the numbers a text may use.
- `{"do": "look", "what": "exports"}`: what lies there, and which files are about advertising.
- `{"do": "look", "what": "firms"}`: 100 at a time, the weightiest first; `"field"`, `"service"`, `"how"`, `"text"`, `"first": true`, `"from": 100` narrow it down. `{"do": "look", "what": "firm", "firm": "Nord Loans"}`: all about one, with its address, its case and the mail that is next.
- `"what": "addresses"`: the state of each; for the Address finder and the Address checker, whose are still to find. `"guesses"`, `"letters"`, `"steps"`, `"cases"`.

Takedown lead:

- `{"do": "wish", "set": {"region": "eu", "country": "Germany", "language": "en", "services": ["Instagram", "X"]}}`. `region`: eu, uk, california, other. Never a name or an address of the user.
- `{"do": "add", "firms": ["Criteo", "Acxiom"]}`: firms the user names, without an export.
- `{"do": "sent", "firms": ["Nord Loans"], "on": "2026-12-29"}`: the user wrote to them; the day the answer is due comes from it. A second time for one: the reminder.
- `{"do": "headline", "title": "…", "text": "…"}`: the top of the page, with no number that isn't in `totals`.

Data collector: `{"do": "take", "export": "instagram.zip"}`, again after a newer one came; `{"do": "drop", "export": "…"}`, or `"all": true` for the whole book.

Ad analyst: `{"do": "sort", "firms": [{"name": "Nord Loans", "field": "loans and money", "first": true, "why": "…"}]}`, up to all in one call. `field`: ad broker, loans and money, health, insurance, gambling, shop, food, travel, home and energy, phone and internet, cars, apps and games, work and learning, other. `first`: the user writes to these first, 40 at most; `why` is read by the user. `{"do": "merge", "name": "Nord Loans Germany", "into": "Nord Loans"}`.

Address finder and Address checker, each for themselves: `{"do": "contact", "firm": "…", "email": "privacy@…", "form": "https://…", "opt_out": "https://…", "source": "https://the page it was read on", "note": "…"}`, or `{"do": "contact", "firm": "…", "nothing": "why there is none"}`. What the other found is shown when both are in; only what both have goes onto the mail.

Opt-out guide: `{"do": "step", "title": "…", "why": "…", "what": "…", "place": "Settings > …", "source": "https://…"}`; `{"do": "step", "id": 2, "state": "done"}` (or `no`, `open`).

Letter writer and Case handler: `{"do": "letter", "kind": "stop", "language": "de", "subject": "…", "body": "…", "hows": {…}}` for all firms, or with `"firm"` for one. `{firm}`, `{how}`, `{sent}` are filled in by the book, `[your name]` and `[your email]` by the user on the page: they stay in the text just so. No laws or deadlines but those in the standard mails (`look` at `letters`).

Case handler: `{"do": "answered", "firm": "…", "outcome": "deleted" | "asks" | "refused" | "nothing", "note": "what they said, in a sentence"}`, then for `asks` and `refused` a `letter` of kind `answer` for that firm.
