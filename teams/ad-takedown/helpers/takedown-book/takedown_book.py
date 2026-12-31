#!/usr/bin/env python3
"""The book of the Ad takedown team: which firms your exports name, whom to write
to, the mails, what came back, and the page with all of it. See README.md."""
import calendar
import json
import os
import re
import sqlite3
import sys
from collections import Counter
from contextlib import closing
from datetime import date, timedelta
from math import log2
from pathlib import Path
from urllib.parse import urlsplit

# nothing is written beside it: it would no longer be what the user approved
sys.dont_write_bytecode = True
import digits  # noqa: E402
import exports  # noqa: E402
import firms  # noqa: E402

HERE = Path(__file__).resolve().parent
ROOT = Path("~/Documents/Jinson teams/ad-takedown").expanduser()
SEEKERS = ("Address finder", "Address checker")
REGIONS = {"eu": "a country of the EU, or Norway, Iceland, Liechtenstein", "uk": "the United Kingdom", "california": "California", "other": "anywhere else"}
WISHES = {"region": f"where the user lives, which decides the law: {'; '.join(f'{k}, {v}' for k, v in REGIONS.items())}", "country": "in words",
          "language": "of the page and the mails, such as en or de", "services": "those they use and want looked into"}
FIELDS = ("ad broker", "loans and money", "health", "insurance", "gambling", "shop", "food", "travel", "home and energy", "phone and internet", "cars", "apps and games", "work and learning", "other")
OUTCOMES = {"deleted": "they say it is deleted or stopped", "asks": "they want something more first", "refused": "they won't, or not all of it", "nothing": "they say they have nothing"}
MOST_FIRST = 40
Wrong = exports.Wrong
WEIGHT = {"list": 4, "reported": 3, "site": 2, "shop": 3, "clicked": 2, "seen": .5, "similar": 1, "named": 5}
TABLES = """
create table if not exists wishes(name text primary key, value text not null);
create table if not exists taken(export text primary key, service text, opened text, shut integer, wrong text, at text);
create table if not exists firms(key text primary key, name text, field text, first integer default 0, why text default '');
create table if not exists ways(key text, export text, service text, how text, times integer, last text, primary key(key, export, how));
create table if not exists guesses(export text, service text, what text, primary key(export, what));
create table if not exists same(key text primary key, into_key text);
create table if not exists contacts(key text, who text, email text, form text, opt_out text, source text, note text, missing text, at text, primary key(key, who));
create table if not exists letters(kind text, key text, language text, subject text, body text, hows text, primary key(kind, key));
create table if not exists cases(key text primary key, sent text, due text, reminded text, outcome text default '', note text default '', closed text);
create table if not exists steps(id integer primary key, title text, why text, what text, place text, source text, state text default 'open');
create table if not exists headline(id integer primary key check(id = 1), title text, text text);
"""


def text(asked, name, must=False, most=1000):
    v = str(asked.get(name) or "").strip()
    if must and not v:
        raise Wrong(f"give {name}")
    if len(v) > most:
        raise Wrong(f"{name} is too long: at most {most} characters")
    return v


def many(asked, name):
    v = asked.get(name) or []
    return [x for x in (v if isinstance(v, list) else [v]) if x]


def web(asked, name, must=False):
    v = text(asked, name, must, 500)
    if v and not re.fullmatch(r"https?://[^\s<>\"']+", v):
        raise Wrong(f"{name} is a web address that begins with https://")
    return v


def day(v):
    try:
        d = date.fromisoformat(str(v or date.today().isoformat())[:10])
    except ValueError:
        raise Wrong("a day is written like 2026-12-29") from None
    if d > date.today():
        raise Wrong("that day hasn't come yet")
    return d


def month_later(d):
    y, m = d.year + d.month // 12, d.month % 12 + 1
    return date(y, m, min(d.day, calendar.monthrange(y, m)[1]))


def site(address):
    """The site an email or web address belongs to, roughly: privacy.shop.co.uk is shop.co.uk."""
    host = (address.rsplit("@", 1)[-1] if "@" in address and "//" not in address else urlsplit(address).hostname or "").lower().split(".")
    return ".".join(host[-3:] if len(host) > 2 and len(host[-1]) == 2 and len(host[-2]) <= 3 else host[-2:])


class Book:
    def __init__(self, root, who):
        self.root, self.who = root, who
        self.html = root / "report" / "takedown.html"
        for p in (root / "exports", root / "report"):
            p.mkdir(parents=True, exist_ok=True)
        os.chmod(root / "report", 0o700)
        self.db = sqlite3.connect(root / "report" / "book.db", timeout=20)
        self.db.row_factory = sqlite3.Row
        self.db.executescript(TABLES)
        os.chmod(root / "report" / "book.db", 0o600)

    def one(self, q, *a):
        return self.db.execute(q, a).fetchone()

    def all(self, q, *a):
        return self.db.execute(q, a).fetchall()

    def wish(self, name):
        r = self.one("select value from wishes where name = ?", name)
        return r["value"] if r else ""

    # -------------------------------------------------------- the firms

    def key(self, name):
        k = firms.key(name)
        r = self.one("select into_key from same where key = ?", k)
        return r["into_key"] if r else k

    def firm(self, name):
        r = self.one("select * from firms where key = ?", self.key(str(name or "")))
        if not r:
            raise Wrong(f"no firm {name!r} is in the book. Look at firms with text: part of its name")
        return r

    def everyone(self):
        """All firms with what is known of each, the weightiest first."""
        ways = {}
        for w in self.all("select key, service, how, sum(times) as times, max(last) as last from ways group by key, service, how"):
            ways.setdefault(w["key"], []).append(w)
        out = []
        for f in self.all("select * from firms"):
            ws = sorted(ways.get(f["key"], []), key=lambda w: list(firms.HOWS).index(w["how"]))
            weight = sum(WEIGHT[w["how"]] + (min(4, log2(w["times"])) if w["how"] == "reported" else 0) for w in ws) + 2 * (len({w["service"] for w in ws}) - 1)
            out.append({"key": f["key"], "name": f["name"], "field": f["field"], "first": bool(f["first"]), "why": f["why"], "weight": round(weight, 1),
                        "ways": [{"service": w["service"], "how": w["how"], "times": w["times"], "last": w["last"]} for w in ws]})
        return sorted(out, key=lambda f: (-f["first"], -f["weight"], f["name"].casefold()))

    def short(self, f):
        """A firm in few words, for an AI: no more than it needs."""
        said = {w["how"]: 0 for w in f["ways"]}
        for w in f["ways"]:
            said[w["how"]] += w["times"]
        # who told whom is easily turned round
        words = lambda h, n: f"told the service {n}x what the user did there" if h == "reported" else h + (f" {n}x" if n > 1 and h in ("clicked", "seen") else "")
        return {"name": f["name"], "how": [words(h, n) for h, n in said.items()], "in": sorted({w["service"] for w in f["ways"]}),
                **({"field": f["field"]} if f["field"] else {}), **({"first": True, "why": f["why"]} if f["first"] else {})}

    def totals(self):
        every, shut = self.everyone(), self.one("select sum(shut) as n from taken")["n"] or 0
        how = Counter(h for f in every for h in {w["how"] for w in f["ways"]})
        events = sum(w["times"] for f in every for w in f["ways"] if w["how"] == "reported")
        cases = self.all("select * from cases")
        return {"firms": len(every), "how": dict(how), "activities_reported": events, "first": sum(f["first"] for f in every),
                "guesses": self.one("select count(distinct what) as n from guesses")["n"], "fields": dict(Counter(f["field"] or "not sorted" for f in every)),
                "exports": self.one("select count(*) as n from taken")["n"], "files_opened": sum(len(json.loads(t["opened"])) for t in self.all("select opened from taken")),
                "files_left_shut": shut, "in_several_services": sum(len({w["service"] for w in f["ways"]}) > 1 for f in every),
                "addresses": dict(Counter(self.address(f["key"])["state"] for f in every if f["first"])),
                "mails_sent": len(cases), "answered": sum(bool(c["outcome"]) for c in cases), "overdue": sum(self.late(c) for c in cases)}

    # -------------------------------------------------------- whom to write to

    def known(self, k):
        """An address that is in the list that came with this, or with the example."""
        for at in (HERE / "known.json", self.root / "example-addresses.json"):
            if at.is_file():
                held = json.loads(at.read_text(encoding="utf-8"))
                for f in held["firms"]:
                    if firms.key(f["name"]) == k:
                        return f | {"read": held["read"], "made_up": held.get("made_up", False)}
        return None

    def address(self, k):
        got = {c["who"]: c for c in self.all("select * from contacts where key = ?", k)}
        a, b = (got.get(w) for w in SEEKERS)
        out = {"state": "", "email": "", "form": "", "opt_out": "", "source": "", "note": ""}
        if a and b:
            same_mail = a["email"] and a["email"].casefold() == b["email"].casefold()
            bare = lambda u: u.split("#")[0].split("?")[0].rstrip("/").replace("http://", "https://").replace("//www.", "//").casefold()
            same_form = a["form"] and bare(a["form"]) == bare(b["form"])
            if same_mail or same_form:
                notes = [x["note"] for x in (a, b) if x["note"]]
                if same_mail and site(a["email"]) != site(a["source"]):
                    notes.insert(0, f"The address ends in {site(a['email'])}, the page it is from is at {site(a['source'])}: see that they belong together.")
                return out | {"state": "found twice", "email": a["email"] if same_mail else "", "form": a["form"] if same_form else "", "source": a["source"],
                              "opt_out": a["opt_out"] or b["opt_out"], "note": " ".join(dict.fromkeys(notes))}
        if f := self.known(k):
            return out | {x: f.get(x, "") for x in ("email", "form", "opt_out", "source", "note")} | {
                "state": "made up" if f["made_up"] else "on the list", "read": f["read"]}
        if a and b:
            if a["missing"] and b["missing"]:
                return out | {"state": "not found", "note": a["missing"]}
            return out | {"state": "not sure", "note": "Two looked for it and didn’t find the same.", "either": [
                {"email": x["email"], "form": x["form"], "source": x["source"]} for x in (a, b) if not x["missing"]]}
        return out | {"state": "being looked for" if a or b else "to look for"}

    def do_contact(self, asked):
        if self.who not in SEEKERS:
            raise Wrong("contact is for the Address finder and the Address checker")
        f = self.firm(asked.get("firm"))
        if self.one("select 1 from contacts where key = ? and who = ?", f["key"], self.who) and asked.get("anew") is not True:
            raise Wrong("you have written down one for this firm. If the user wants it looked up again, give anew: true")
        nothing = text(asked, "nothing", most=400)
        email, form = text(asked, "email", most=120), web(asked, "form")
        if not nothing:
            if not email and not form:
                raise Wrong("give email or form, or nothing: why there is none")
            if email and not re.fullmatch(r"[\w.+-]+@[\w-]+(\.[\w-]+)+", email):
                raise Wrong("that is no email address")
            web(asked, "source", must=True)
        self.db.execute("insert or replace into contacts values(?,?,?,?,?,?,?,?,?)", (f["key"], self.who, "" if nothing else email, "" if nothing else form,
                        web(asked, "opt_out"), web(asked, "source"), text(asked, "note", most=400), nothing, date.today().isoformat()))
        return f"Kept for {f['name']}. What the other one finds isn't shown before both are in: say only that you are done, not what you found."

    # -------------------------------------------------------- looking

    def look(self, asked):
        what = text(asked, "what") or "all"
        if what == "all":
            wishes = {r["name"]: r["value"] for r in self.all("select * from wishes")}
            there, taken = exports.around(self.root / "exports"), {r["export"] for r in self.all("select export from taken")}
            missing = [f"{k}: {v}" for k, v in WISHES.items() if k not in wishes and k != "country"]
            return {"report": str(self.html), "exports_folder": str(self.root / "exports"), "wishes": wishes, "to_ask_the_user": missing or "nothing",
                    "exports_ready": sorted(taken), "exports_new": [p.name for p in there if p.name not in taken] or "none", "totals": self.totals(),
                    "steps": self.one("select count(*) as n from steps")["n"], "headline": bool(self.one("select 1 from headline"))}
        if what == "exports":
            out = []
            for p in exports.around(self.root / "exports"):
                try:
                    out.append(firms.overview(p))
                except Wrong as w:
                    out.append({"export": p.name, "problem": str(w)})
            return {"exports": out or "None yet. The user puts the zip they got from a service there, as it is."}
        if what == "firms":
            fs, words = self.everyone(), text(asked, "text").casefold()
            for k in ("field", "service", "how"):
                if v := text(asked, k):
                    fs = [f for f in fs if (f["field"] or "not sorted") == v] if k == "field" else [f for f in fs if any(w[k] == v for w in f["ways"])]
            if asked.get("first") is True:
                fs = [f for f in fs if f["first"]]
            fs = [f for f in fs if words in f["name"].casefold()]
            start = max(0, int(asked.get("from") or 0))
            return {"how": firms.HOWS, "there_are": len(fs), "firms": [self.short(f) for f in fs[start:start + 100]], **({"more": f"from: {start + 100}"} if len(fs) > start + 100 else {})}
        if what == "firm":
            f = self.firm(asked.get("firm"))
            [one] = [x for x in self.everyone() if x["key"] == f["key"]]
            c = self.one("select * from cases where key = ?", f["key"])
            return self.short(one) | {"ways": one["ways"], "address": self.address(f["key"]), "case": dict(c) if c else None, "mail": self.mail(one)}
        if what == "addresses":
            mine = {c["key"] for c in self.all("select key from contacts where who = ?", self.who)}
            fs = [(f, self.address(f["key"])) for f in self.everyone() if f["first"]]
            if self.who in SEEKERS:
                return {"yours_to_find": [self.short(f) for f, a in fs if a["state"] in ("to look for", "being looked for") and f["key"] not in mine] or "none: you are done"}
            return {"addresses": [{"firm": f["name"], **{k: v for k, v in a.items() if v}} for f, a in fs] or "No firm is chosen yet: the Ad analyst does that."}
        if what == "guesses":
            return {"guesses": [f"{g['what']} ({g['service']})" for g in self.all("select distinct service, what from guesses limit 300")] or "none"}
        if what == "letters":
            return {"region": self.wish("region") or "not said", "standard": self.standard(), "own": [dict(r) for r in self.all("select * from letters")],
                    "in_them": "{firm}, {how}, {sent} are filled in by the book; [your name] and [your email] by the user, on the page"}
        if what == "steps":
            return {"steps": [dict(r) for r in self.all("select * from steps order by id")] or "None yet."}
        if what == "cases":
            return {"today": date.today().isoformat(), "cases": [{"firm": self.one("select name from firms where key = ?", c["key"])["name"], "sent": c["sent"], "answer_due": c["due"],
                    "late": self.late(c), "reminded": c["reminded"], "outcome": c["outcome"], "note": c["note"]} for c in self.all("select * from cases order by due")] or "No mail is sent yet."}
        raise Wrong("what is one of: all, exports, firms (field, service, how, text, first, from), firm (firm), addresses, guesses, letters, steps, cases")

    # -------------------------------------------------------- taking in, sorting

    def do_take(self, asked):
        name = text(asked, "export", must=True)
        at = self.root / "exports" / name
        if at not in exports.around(self.root / "exports"):
            raise Wrong(f"there is no export {name!r}. There is: {', '.join(p.name for p in exports.around(self.root / 'exports')) or 'none'}")
        who, found, opened, shut, wrong = firms.read(at)
        if not found.ways and not found.guesses:
            raise Wrong(f"it names no firm and no guess. {'; '.join(wrong)}")
        self.forget(name)
        before = self.one("select count(*) as n from firms")["n"]
        self.enter(name, who, found)
        self.db.execute("insert into taken values(?,?,?,?,?,?)", (name, who, json.dumps(opened), shut, json.dumps(wrong), date.today().isoformat()))
        return {"service": who, "firms_in_it": len({firms.key(f) for f, _ in found.ways}), "new_firms": self.one("select count(*) as n from firms")["n"] - before,
                "guesses": len(found.guesses), "files_opened": opened, "files_left_shut": shut, **({"could_not_be_read": wrong} if wrong else {})}

    def enter(self, export, who, found):
        for (name, how), times in found.ways.items():
            k = self.key(name)
            self.db.execute("insert or ignore into firms(key, name) values(?, ?)", (k, name))
            self.db.execute("insert into ways values(?,?,?,?,?,?) on conflict do update set times = times + excluded.times, last = max(last, excluded.last)",
                            (k, export, who, how, times, found.last.get((name, how), "")))
        self.db.executemany("insert or ignore into guesses values(?,?,?)", [(export, who, g) for g in found.guesses])

    def forget(self, export):
        for t in ("taken", "ways", "guesses"):
            self.db.execute(f"delete from {t} where export = ?", (export,))
        # a firm that nothing names any more goes, unless a mail went to it
        self.db.execute("delete from firms where key not in (select key from ways) and key not in (select key from cases)")

    def do_drop(self, asked):
        if asked.get("all") is True:
            for (t,) in self.all("select name from sqlite_master where type = 'table'"):
                self.db.execute(f"delete from {t}")
            self.db.commit()
            self.db.execute("vacuum")
            return "The book and the report are empty. The exports are still there: only the user deletes those."
        name = text(asked, "export", must=True)
        if not self.one("select 1 from taken where export = ?", name):
            raise Wrong(f"{name!r} isn't in the book")
        self.forget(name)
        return f"What came from {name} is gone from the book. The export itself is still there."

    def do_add(self, asked):
        found = firms.Found()
        for n in many(asked, "firms")[:200]:
            found.way(n, "named")
        if not found.ways:
            raise Wrong("give firms, a list of names")
        for name, _ in found.ways:  # said twice is still once
            self.db.execute("delete from ways where key = ? and export = 'said by you'", (self.key(name),))
        self.enter("said by you", "you", found)
        return f"In the book: {', '.join(n for n, _ in found.ways)}"

    def do_sort(self, asked):
        rows = many(asked, "firms")
        if not rows or not all(isinstance(r, dict) for r in rows):
            raise Wrong('give firms: [{"name": "…", "field": "…", "first": true, "why": "…"}]')
        every = {f["key"]: f for f in self.everyone()}
        for r in rows:
            f = self.firm(r.get("name"))
            field, why = text(r, "field") or f["field"], text(r, "why", most=300)
            if field and field not in FIELDS:
                raise Wrong(f"{f['name']}: field is one of: {', '.join(FIELDS)}")
            first = r.get("first") if isinstance(r.get("first"), bool) else bool(f["first"])
            if re.search(r"\b(was|were|been|got|is) told\b", why, re.I):
                raise Wrong(f"{f['name']}: turned round. The firm told the service what the user did, nobody told the firm: “It told Instagram 5 times what you did on its site”")
            if first and not (why or f["why"]):
                raise Wrong(f"{f['name']}: say why it is among the first, in a sentence for the user")
            self.only_known(why, [w["times"] for w in every[f["key"]]["ways"]] + [len(every[f["key"]]["ways"])], [f["name"]] + [w["last"] or "" for w in every[f["key"]]["ways"]], f["name"])
            self.db.execute("update firms set field = ?, first = ?, why = ? where key = ?", (field, first, why or f["why"], f["key"]))
        n = self.one("select sum(first) as n from firms")["n"]
        if n > MOST_FIRST:
            raise Wrong(f"{n} firms would be among the first: at most {MOST_FIRST}. Nobody writes more mails than that; set first: false for some")
        left = self.one("select count(*) as n from firms where field is null or field = ''")["n"]
        return {"kept": len(rows), "first": n, "not_sorted_yet": left}

    def do_merge(self, asked):
        a, b = self.firm(asked.get("name")), self.firm(asked.get("into"))
        if a["key"] == b["key"]:
            raise Wrong("they are one already")
        if self.one("select 1 from cases where key = ?", a["key"]):
            raise Wrong(f"a mail went to {a['name']}: it stays")
        for w in self.all("select * from ways where key = ?", a["key"]):
            self.db.execute("insert into ways values(?,?,?,?,?,?) on conflict do update set times = times + excluded.times, last = max(last, excluded.last)", (b["key"], *tuple(w)[1:]))
        for t in ("ways", "firms", "contacts"):
            self.db.execute(f"delete from {t} where key = ?", (a["key"],))
        self.db.execute("update same set into_key = ? where into_key = ?", (b["key"], a["key"]))
        self.db.execute("insert or replace into same values(?, ?)", (a["key"], b["key"]))
        return f"{a['name']} is now {b['name']}"

    def do_wish(self, asked):
        for k, v in (asked.get("set") or {}).items():
            if k not in WISHES:
                raise Wrong(f"there is no wish {k!r}. There is: {'; '.join(f'{k} ({v})' for k, v in WISHES.items())}")
            v = ", ".join(map(str, v)) if isinstance(v, list) else str(v or "").strip()
            if k == "region" and v and v not in REGIONS:
                raise Wrong(f"region is one of: {'; '.join(f'{k}, {v}' for k, v in REGIONS.items())}")
            if "@" in v:
                raise Wrong("no email address belongs in the book: the user writes it on the page, where no AI sees it")
            self.db.execute("insert or replace into wishes values(?, ?)", (k, v))
        return "Kept."

    # -------------------------------------------------------- mails

    def standard(self):
        held = json.loads((HERE / "letters.json").read_text(encoding="utf-8"))
        region = self.wish("region") or "other"
        return {"hows": held["hows"], **{k: held[k][region] for k in ("stop", "remind")}}

    def do_letter(self, asked):
        """A mail in another language, or for one firm only."""
        kind = text(asked, "kind") or "stop"
        if kind not in ("stop", "remind", "answer"):
            raise Wrong("kind is stop (the first mail), remind, or answer (to what a firm wrote; for one firm)")
        f = self.firm(asked["firm"]) if asked.get("firm") else None
        if kind == "answer" and not f:
            raise Wrong("an answer is for one firm: give firm")
        subject, body = text(asked, "subject", must=True, most=160), text(asked, "body", must=True, most=2500)
        for left in re.findall(r"\{\w*\}", subject + body):
            if left not in ("{firm}", "{how}", "{sent}"):
                raise Wrong(f"the book can't fill in {left}: only {{firm}}, {{how}} and {{sent}}")
        if "[your name]" not in body or "[your email]" not in body:
            raise Wrong("body needs [your name] and [your email], just so, whatever the language: the page puts the user's own in, and no AI sees them")
        if re.search(r"[\w.+-]+@[\w-]+\.\w", subject + body):
            raise Wrong("no email address belongs in the text: the page fills in the user's")
        std = self.standard()
        allowed = set(re.findall(r"\d+", json.dumps(std) + self.reasons(f)))
        if odd := [n for n in re.findall(r"\d+", subject + body) if n not in allowed]:
            raise Wrong(f"the text has the numbers {', '.join(odd)}, which the standard mails don't have: a law or a deadline that isn't sure doesn't go into a mail")
        hows = asked.get("hows") or {}
        if hows and (set(hows) - set(firms.HOWS) or not all("{service}" in v or k == "named" for k, v in hows.items())):
            raise Wrong(f"hows has a sentence for each of {', '.join(firms.HOWS)}, with {{service}} in it")
        language = text(asked, "language") or self.wish("language") or "en"
        if not language.startswith("en") and not f and "{how}" in body and set(hows) != set(firms.HOWS):
            raise Wrong(f"in another language give hows too, a sentence for each of: {json.dumps(std['hows'], ensure_ascii=False)}")
        self.db.execute("insert or replace into letters values(?,?,?,?,?,?)", (kind, f["key"] if f else "", language, subject, body, json.dumps(hows, ensure_ascii=False)))
        return "Kept: " + (f"for {f['name']} only" if f else "for every firm that has none of its own")

    def reasons(self, f):
        c = f and self.one("select * from cases where key = ?", f["key"])
        return f"{f['name']} {c['sent']} {c['due']} {c['reminded']} {c['note']}" if c else f["name"] if f else ""

    def late(self, c):
        return not c["outcome"] and date.today().isoformat() > c["due"]

    def mail(self, f, std=None, own=None, case=None):
        """The mail that is next for this firm: the first, the reminder, or the answer to what they wrote."""
        std = std or self.standard()
        own = own if own is not None else {(r["kind"], r["key"]): r for r in self.all("select * from letters")}
        case = case or self.one("select * from cases where key = ?", f["key"])
        kind = "stop" if not case else "answer" if case["outcome"] in ("asks", "refused") else "remind"
        if case and (case["outcome"] in ("deleted", "nothing") or kind == "remind" and not self.late(case)):
            return None
        r = own.get((kind, f["key"])) or own.get((kind, ""))
        if kind == "answer" and not r:
            return None
        hows, general = std["hows"], own.get((kind, "")) or own.get(("stop", ""))
        for x in (general, r):
            if x and json.loads(x["hows"]):
                hows = hows | json.loads(x["hows"])
        # why them: the two weightiest ways are enough, each said once
        by = {}
        for w in f["ways"]:
            by.setdefault(w["how"], hows[w["how"]].replace("{service}", firms.SERVICES.get(w["service"], w["service"])))
        said = list(by.values())[:2]
        fill = lambda t: t.replace("{firm}", f["name"]).replace("{how}", " ".join(said)).replace("{sent}", case["sent"] if case else "")
        r = r or std[kind]
        return {"kind": kind, "subject": fill(r["subject"]), "body": fill(r["body"])}

    def do_sent(self, asked):
        on, out = day(asked.get("on")), []
        fs = [self.firm(n) for n in many(asked, "firms")]
        if not fs:
            raise Wrong("give firms, the names of those the user has written to")
        due = on + timedelta(days=45) if self.wish("region") == "california" else month_later(on)
        for f in fs:
            if self.one("select 1 from cases where key = ?", f["key"]):
                self.db.execute("update cases set reminded = ?, due = ?, outcome = '' where key = ?", (on.isoformat(), due.isoformat(), f["key"]))
            else:
                self.db.execute("insert into cases(key, sent, due) values(?,?,?)", (f["key"], on.isoformat(), due.isoformat()))
            out.append(f["name"])
        return {"sent": out, "answer_due": due.isoformat()}

    def do_answered(self, asked):
        f = self.firm(asked.get("firm"))
        c = self.one("select * from cases where key = ?", f["key"])
        if not c:
            raise Wrong(f"no mail to {f['name']} is in the book: enter it with sent first")
        outcome = text(asked, "outcome", must=True)
        if outcome not in OUTCOMES:
            raise Wrong(f"outcome is one of: {'; '.join(f'{k}, {v}' for k, v in OUTCOMES.items())}")
        note = re.sub(r"[\w.+-]+@[\w-]+(\.[\w-]+)+", "[email]", text(asked, "note", most=500))
        self.db.execute("update cases set outcome = ?, note = ?, closed = ? where key = ?", (outcome, note, date.today().isoformat(), f["key"]))
        return "Kept." + (" Now the answer to them: letter, kind answer, for this firm." if outcome in ("asks", "refused") else "")

    # -------------------------------------------------------- next steps, and what it comes to

    def only_known(self, t, nums, words, where):
        if odd := digits.foreign(t, nums, words):
            raise Wrong(f"{where} has {', '.join(odd)}, which isn't in the book. Leave it out")
        return t

    def do_step(self, asked):
        if asked.get("id"):
            state = text(asked, "state")
            if state not in ("open", "done", "no"):
                raise Wrong("state is open, done or no")
            if not self.db.execute("update steps set state = ? where id = ?", (state, asked["id"])).rowcount:
                raise Wrong(f"there is no step {asked['id']!r}")
            return "Kept."
        title, why, what = (text(asked, n, must=True, most=700) for n in ("title", "why", "what"))
        source = web(asked, "source")
        if re.search(r"\d", title + why + what) and not source:
            raise Wrong("there is a number in it: say in source where it is written")
        if self.one("select 1 from steps where title = ?", title):
            raise Wrong("that step is there already")
        c = self.db.execute("insert into steps(title, why, what, place, source) values(?,?,?,?,?)", (title, why, what, text(asked, "place", most=300), source))
        return {"kept": True, "id": c.lastrowid}

    def do_headline(self, asked):
        t = self.totals()
        nums = [v for v in t.values() if isinstance(v, int)] + [n for v in t.values() if isinstance(v, dict) for n in v.values()]
        for k in ("title", "text"):
            self.only_known(text(asked, k, must=True, most=600), nums, [], k)
        self.db.execute("insert or replace into headline values(1,?,?)", (text(asked, "title"), text(asked, "text")))
        return f"On the page: {self.html}"

    # -------------------------------------------------------- the page

    def page(self):
        std, cases = self.standard(), {c["key"]: dict(c) for c in self.all("select * from cases")}
        own = {(r["kind"], r["key"]): r for r in self.all("select * from letters")}
        out = []
        for f in self.everyone():
            c = cases.get(f["key"])
            out.append({k: f[k] for k in ("name", "field", "first", "why", "ways")} | {"address": self.address(f["key"]), "mail": self.mail(f, std, own, c),
                       "case": c and {k: c[k] for k in ("sent", "due", "reminded", "outcome", "note")} | {"late": self.late(c)}})
        h = self.one("select * from headline")
        held = {"made": date.today().isoformat(), "language": self.wish("language"), "region": self.wish("region"), "headline": dict(h) if h else None, "totals": self.totals(),
                "hows": firms.HOWS, "services": firms.SERVICES, "outcomes": OUTCOMES, "firms": out, "steps": [dict(s) for s in self.all("select * from steps where state != 'no' order by id")],
                "guesses": [dict(g) for g in self.all("select distinct service, what from guesses")],
                "taken": [dict(t) | {"opened": json.loads(t["opened"]), "wrong": json.loads(t["wrong"])} for t in self.all("select * from taken")]}
        js = json.dumps(held, ensure_ascii=False).replace("<", "\\u003c").replace("\u2028", "\\u2028").replace("\u2029", "\\u2029")
        new = self.html.with_suffix(".new")
        new.write_text((HERE / "page.html").read_text(encoding="utf-8").replace("/*BOOK*/null", js, 1), encoding="utf-8")
        os.chmod(new, 0o600)
        new.replace(self.html)


CHANGES = {"wish": "Takedown lead", "add": "Takedown lead", "headline": "Takedown lead", "sent": "Takedown lead and the Case handler", "take": "Data collector", "drop": "Data collector",
           "sort": "Ad analyst", "merge": "Ad analyst", "contact": "Address finder and the Address checker", "step": "Opt-out guide", "letter": "Letter writer and the Case handler",
           "answered": "Case handler"}


def carry_out(asked, role, root):
    do = asked.get("do")
    if do == "help":
        return (HERE / "README.md").read_text(encoding="utf-8")
    if do not in ("look", *CHANGES):
        raise Wrong(f"do is one of: help, look, {', '.join(CHANGES)}")
    if do != "look" and do not in role["may"]:
        raise Wrong(f"{do} is for the {CHANGES[do]}; you are the {role['who']}")
    book = Book(root, role["who"])
    with closing(book.db):
        if do == "look":
            return book.look(asked)
        with book.db:
            said = getattr(book, f"do_{do}")(asked)
        book.page()
        return said


def main():
    here = "--here" in sys.argv[1:]
    role = json.loads((HERE / "role.json").read_text(encoding="utf-8")) if (HERE / "role.json").is_file() else {"who": "Takedown lead", "may": list(CHANGES)}
    try:
        given = sys.stdin.read()
        asked = json.loads(given) if given.strip() else {}
        if not isinstance(asked, dict):
            raise Wrong('give a JSON object, such as {"do": "look"}')
        said = carry_out(asked, role, Path.cwd() / "ad-takedown" if here else ROOT)
    except json.JSONDecodeError as e:
        said = f"refused: that isn't JSON: {e}"
    except Wrong as w:
        said = f"refused: {w}"
    print(said if isinstance(said, str) else json.dumps(said, ensure_ascii=False))


if __name__ == "__main__":
    main()
