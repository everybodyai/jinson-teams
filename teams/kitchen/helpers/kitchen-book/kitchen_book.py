#!/usr/bin/env python3
"""What a kitchen needs to remember, in one SQLite file, and the page that
shows it. See README.md."""
import json
import os
import random
import re
import sqlite3
import sys
from contextlib import closing
from datetime import date, datetime, timedelta
from pathlib import Path
from urllib.parse import parse_qs, urlencode, urlsplit, urlunsplit

HERE = Path(__file__).resolve().parent
MOST = 400
LONGEST = 4_000
MEALS = ("breakfast", "lunch", "snack", "dinner")
#: when they are on the table, unless the user says otherwise
TIMES = {"breakfast": "08:00", "lunch": "13:00", "snack": "16:00", "dinner": "19:00"}
#: what the user wants, and how each is said
WISHES = {
    "people": "how many eat, and who", "cuisines": "what is cooked mostly, and what now and then",
    "likes": "liked", "dislikes": "not liked", "never": "never: allergies, religion, health",
    "days": "when is cooked, and how long there is",
    "times": "when the meals are on the table, as breakfast 8:00, lunch 13:00, snack 16:00, dinner 19:00", "special": "days that are special, and how",
    "holidays": "where, for the holidays", "stock": "yes or no: is a list kept of what is there",
    "diet": "yes or no: does the Dietitian look at the menu", "kcal": "a day, for one person",
    "diet_notes": "what else the diet is about", "shopping": "when and where is shopped", "language": "of the recipes",
}
#: into grams, millilitres, pieces
UNITS = {"g": ("g", 1), "gram": ("g", 1), "kg": ("g", 1000), "mg": ("g", .001), "oz": ("g", 28.35), "lb": ("g", 453.6),
         "ml": ("ml", 1), "cl": ("ml", 10), "dl": ("ml", 100), "l": ("ml", 1000), "litre": ("ml", 1000),
         "liter": ("ml", 1000), "tsp": ("ml", 5), "teaspoon": ("ml", 5), "tbsp": ("ml", 15), "tablespoon": ("ml", 15),
         "cup": ("ml", 240), "": ("", 1), "piece": ("", 1), "pc": ("", 1)}

TABLES = """
create table if not exists wishes(name text primary key, value text not null);
create table if not exists recipes(id integer primary key, key text unique, name text, cuisine text, serves real,
  minutes integer, source text, video text, kcal real, protein real, utensils text, steps text, notes text, changed text);
create table if not exists ingredients(recipe integer, n integer, item text, amount real, unit text, note text, instead text);
create table if not exists stock(key text primary key, item text, amount real, unit text, expires text, place text, changed text);
create table if not exists utensils(key text primary key, name text, have integer);
create table if not exists plan(id integer primary key, day text, meal text, dish text, why text, people real);
create table if not exists shopping(key text primary key, item text, amount real, unit text, why text);
create table if not exists cooked(id integer primary key, day text, meal text, dish text, recipe integer, people real,
  kcal real, protein real, state text, step integer, log text, began text, ended text, rating integer, changes text,
  leftovers text, story text, photo text, made text);
create table if not exists ideas(key text primary key, dish text, cuisine text, why text, source text, day text, said text, note text);
create table if not exists eaten(id integer primary key, day text, what text, kcal real, protein real);
create table if not exists notes(who text, day text, text text, written text, at text, primary key(who, day));
"""
#: what came to a table after books were in use, and how
LATER = (("plan", "state", "alter table plan add column state text"), ("plan", "at", "alter table plan add column at text"))


class Wrong(Exception):
    """What the caller did wrong, in words for it."""


# ------------------------------------------------------------ what was given

def text(asked, name, must=False, most=LONGEST):
    v = asked.get(name)
    v = "" if v is None else str(v).strip()
    if must and not v:
        raise Wrong(f"give {name}")
    if len(v) > most:
        raise Wrong(f"{name} is too long: at most {most} characters")
    return v


def number(asked, name, least=0, most=1_000_000, must=False):
    v = asked.get(name)
    if v in (None, ""):
        if must:
            raise Wrong(f"give {name}, a number")
        return None
    try:
        v = float(v)
    except (TypeError, ValueError):
        raise Wrong(f"{name} is a number, not {v!r}") from None
    if not least <= v <= most:
        raise Wrong(f"{name} is from {least} to {most}")
    return v


def day(asked, name="day", default="today"):
    v = str(asked.get(name) or default or "").strip().lower()
    if not v:
        return ""
    near = {"yesterday": -1, "today": 0, "tomorrow": 1}
    if v in near:
        return (date.today() + timedelta(near[v])).isoformat()
    try:
        return date.fromisoformat(v).isoformat()
    except ValueError:
        raise Wrong(f"{name} is a day like {date.today().isoformat()}, today or tomorrow") from None


def meal(asked, default="dinner"):
    v = str(asked.get("meal") or default).strip().lower()
    if v not in MEALS:
        raise Wrong(f"meal is one of: {', '.join(MEALS)}")
    return v


def clock(asked, name="at"):
    v = text(asked, name, most=20)
    if not v:
        return ""
    m = re.fullmatch(r"(\d{1,2})[:.](\d\d)", v)
    if not m or int(m[1]) > 23 or int(m[2]) > 59:
        raise Wrong(f"{name} is a time like 19:00")
    return f"{int(m[1]):02d}:{m[2]}"


def address(asked, name):
    v = text(asked, name, most=1000)
    if v and urlsplit(v).scheme not in ("http", "https"):
        raise Wrong(f"{name} is a web address that begins with https://")
    return v


def many(asked, name):
    """A list, of names or of objects with an item."""
    v = asked.get(name) or []
    v = v if isinstance(v, list) else [v]
    if len(v) > MOST:
        raise Wrong(f"at most {MOST} at once")
    return [x if isinstance(x, dict) else {"item": x} for x in v]


def key(name):
    """Onions, onion and Onion are one."""
    words = re.findall(r"\w+", str(name).lower())
    one = lambda w: (w[:-3] + "y" if w.endswith("ies") and len(w) > 4 else
                     w[:-2] if w.endswith(("oes", "shes", "ches")) else
                     w[:-1] if w.endswith("s") and not w.endswith("ss") and len(w) > 3 else w)
    return " ".join(map(one, words))


def item(x):
    """An item as given: its key, name, amount and unit."""
    name = text(x, "item", must=True, most=120)
    if not key(name):
        raise Wrong(f"{name!r} is no name")
    unit = text(x, "unit", most=20).lower().rstrip(".")
    unit = unit[:-1] if unit.endswith("s") and unit[:-1] in UNITS else unit
    return key(name), name, number(x, "amount"), unit


def plain(amount, unit):
    """As grams, millilitres or pieces: (what, how much); another unit is
    only ever like itself."""
    what, times = UNITS.get(unit or "", (unit, 1))
    return what, None if amount is None else amount * times


def said(amount, unit):
    if amount is None:
        return ""
    if unit in ("kg", "l") and amount < 1:
        amount, unit = amount * 1000, {"kg": "g", "l": "ml"}[unit]
    if unit in ("g", "ml") and amount >= 1000:
        amount, unit = amount / 1000, {"g": "kg", "ml": "l"}[unit]
    n = f"{amount:.2f}".rstrip("0").rstrip(".") if amount < 10 else f"{amount:.0f}"
    return f"{n} {unit}".strip()


def with_name(amount, unit, name):
    return f"{said(amount, unit)} {name}".strip()


def steps_of(given):
    out = []
    for s in given or []:
        s = s if isinstance(s, dict) else {"text": s}
        out.append({k: v for k, v in {
            "text": text(s, "text", must=True, most=1000), "minutes": number(s, "minutes", most=2880),
            "remind": text(s, "remind", most=300), "at": number(s, "at", most=86_400),
            "taste": bool(s.get("taste"))}.items() if v not in (None, "", False)})
    return out


def tweak(made, x):
    """One thing done differently, in the recipe as it is being made."""
    k, name, amount, unit = item(x)
    there, note = made["ingredients"], text(x, "note", most=200)
    instead = key(text(x, "instead_of", most=120))
    gone = [i for i in there if key(i["item"]) in ([k] if x.get("gone") else [instead] if instead else [])]
    if (instead or x.get("gone")) and not gone:
        raise Wrong(f"{x.get('instead_of') or name} isn't in it: there is {', '.join(i['item'] for i in there)}")
    made["ingredients"] = there = [i for i in there if i not in gone]
    old = next((i for i in there if key(i["item"]) == k), None)
    if x.get("gone"):
        what = f"without {name}"
    elif old:
        before = said(old["amount"], old["unit"])
        if amount is not None:
            old["amount"], old["unit"] = amount, unit
        old["note"] = note or old["note"]
        after = with_name(old["amount"], old["unit"], old["item"])
        what = f"{after} instead of {before}" if before and amount is not None else after
    else:
        there.append({"item": name, "amount": amount, "unit": unit, "note": note, "instead": ""})
        what = with_name(amount, unit, name) + (f" instead of {gone[0]['item']}" if gone else " as well")
    made["tweaks"].append(what + (f" ({note})" if note else ""))


def at(video, seconds):
    """The address of the video from that moment on, and the moment."""
    if seconds is None:
        return ""
    s = int(seconds)
    moment = f"{s // 60}:{s % 60:02d}"
    u = urlsplit(video or "")
    if not u.hostname or not re.search(r"(^|\.)(youtube\.com|youtu\.be)$", u.hostname):
        return f"video at {moment}"
    q = {k: v[0] for k, v in parse_qs(u.query).items()} | {"t": f"{s}s"}
    return f"video at {moment}: {urlunsplit(u._replace(query=urlencode(q), fragment=''))}"


# ------------------------------------------------------------------ the book

class Book:
    def __init__(self, folder, role):
        self.folder, self.role = folder, role
        folder.mkdir(parents=True, exist_ok=True)
        # several experts may write at the same time: one waits for the other
        self.db = sqlite3.connect(folder / "kitchen.db", timeout=20, isolation_level=None)
        self.db.row_factory = sqlite3.Row
        for statement in TABLES.split(";"):
            self.db.execute(statement)
        for table, column, change in LATER:
            if column not in [c["name"] for c in self.all(f"pragma table_info({table})")]:
                try:
                    self.db.execute(change)
                except sqlite3.OperationalError as e:
                    if "duplicate" not in str(e):  # another was as quick
                        raise

    def all(self, sql, *with_):
        return [dict(r) for r in self.db.execute(sql, with_)]

    def one(self, sql, *with_):
        r = self.db.execute(sql, with_).fetchone()
        return dict(r) if r else None

    def wish(self, name):
        r = self.one("select value from wishes where name=?", name)
        return r["value"] if r else ""

    def wants(self, name):
        return self.wish(name).lower().startswith(("yes", "on", "true"))

    def recipe(self, name):
        r = self.one("select * from recipes where key=?", key(name))
        if not r:
            names = [x["name"] for x in self.all("select name from recipes order by name")]
            raise Wrong(f"there is no recipe {name!r}; there are: {', '.join(names) or 'none yet'}")
        r["steps"], r["utensils"] = json.loads(r["steps"]), json.loads(r["utensils"])
        r["ingredients"] = self.all("select * from ingredients where recipe=? order by n", r["id"])
        return r

    # ------------------------------------------------------------ looking

    def do_look(self, asked):
        what = text(asked, "what") or "today"
        shows = {"today": self.today, "wishes": self.wishes, "week": self.week, "dishes": self.dishes, "history": self.history,
                 "ideas": self.ideas, "spark": self.spark, "stock": self.stocked, "expiring": self.expiring, "shopping": self.shopping, "utensils": self.tools,
                 "diet": self.diet, "recipe": self.whole_recipe, "cooked": self.as_cooked, "cooking": self.cooking}
        if what not in shows:
            raise Wrong(f"what is one of: {', '.join(shows)}")
        return shows[what](asked)

    def today(self, asked):
        now = date.today()
        out = [f"Today is {now:%A}, {now.isoformat()}, {datetime.now():%H:%M}."]
        planned = self.all("select * from plan where day=? order by id", now.isoformat())
        out += [f"Planned for {p['meal']}: {p['dish']}" for p in planned] or ["Nothing is planned for today."]
        if self.under_way():
            out.append(self.cooking(asked))
        if self.wants("stock"):
            out.append(self.expiring(asked))
        n = self.one("select count(*) n from shopping")["n"]
        out.append(f"On the shopping list: {n}.")
        if not self.all("select 1 from wishes"):
            out.append(f"The kitchen is new: its page is made and still empty, {self.folder / 'kitchen.html'}.")
            out.append("Nothing is known yet of what the user wants: see wishes.")
        return "\n".join(out)

    def wishes(self, _):
        there = {r["name"]: r["value"] for r in self.all("select * from wishes")}
        return "\n".join(f"{n} ({about}): {there.get(n) or 'not asked yet'}" for n, about in WISHES.items())

    def week(self, asked):
        first = day(asked, "from")
        last = day(asked, "to", (date.fromisoformat(first) + timedelta(6)).isoformat())
        known = {r["key"] for r in self.all("select key from recipes")}
        out = [f"{date.fromisoformat(p['day']):%A} {p['day']}, {p['meal']}" + (f" at {p['at']}" if p["at"] else "") + f": {p['dish']}"
               + (f" for {p['people']:g}" if p["people"] else "") + (f" ({p['why']})" if p["why"] else "")
               + ("" if key(p["dish"]) in known else " – no recipe yet") + (" [suggested]" if p["state"] else "")
               for p in self.all("select * from plan where day between ? and ? order by day, id", first, last)]
        out += [f"{n['who']}, on {n['day'] or 'the whole plan'}{n['at'] and ' at ' + n['at']}: {n['text']}" for n in self.notes() if not n["day"] or first <= n["day"] <= last]
        return "\n".join(out) or f"Nothing is planned from {first} to {last}."

    def notes(self):
        """What each had to say of what is planned, as long as it matters."""
        return self.all("select * from notes where day>=? or (day='' and written>=?) order by day, who",
                        date.today().isoformat(), (date.today() - timedelta(7)).isoformat())

    def dishes(self, _):
        rows = self.all("select r.name, r.cuisine, r.minutes, r.kcal, count(c.id) n, max(c.day) last, round(avg(c.rating), 1) good"
                        " from recipes r left join cooked c on c.recipe=r.id and c.state='done' group by r.id order by r.name")
        return "\n".join(
            ", ".join(filter(None, [r["name"], r["cuisine"], r["minutes"] and f"{r['minutes']} min",
                                    r["kcal"] and f"{r['kcal']:.0f} kcal", f"cooked {r['n']} time{'s' * (r['n'] > 1)}, last on {r['last']}"
                                    if r["n"] else "never cooked", r["good"] and f"rated {r['good']} of 5"]))
            for r in rows) or "No recipes yet."

    def history(self, asked):
        since = day(asked, "from", (date.today() - timedelta(28)).isoformat())
        dish, words = key(asked.get("dish") or ""), key(asked.get("words") or "").split()
        rows = [r for r in self.all("select * from cooked where state='done' and day>=? order by day, id", since)
                if (not dish or dish in key(r["dish"])) and all(
                    w in key(" ".join(str(v) for v in r.values() if v)).split() for w in words)]
        for r in rows:
            r["tweaks"] = "; ".join(json.loads(r["made"])["tweaks"])
        return "\n".join(
            f"{r['id']}. {r['day']}, {r['meal']}: {r['dish']} for {r['people']:g}"
            + "".join(f"; {n}: {r[c]}" for n, c in (("rated", "rating"), ("tweaked", "tweaks"), ("changed", "changes"), ("left over", "leftovers"),
                                                    ("on the way", "log"), ("story", "story")) if r[c])
            for r in rows) or f"Nothing was cooked since {since}" + (" that fits." if dish or words else ".")

    def made(self, n):
        """What was cooked, with its recipe as it was made that day."""
        c = self.one("select * from cooked where id=? and state='done'", n)
        if not c:
            raise Wrong(f"nothing that was cooked has the number {n:g}: see history")
        return c, json.loads(c["made"])

    def as_cooked(self, asked):
        c, made = self.made(number(asked, "number", must=True))
        out = [f"As it was made on {c['day']}:", self.script(made, number(asked, "people", least=.5, most=200) or made["serves"])]
        out += [f"{n}: {t}" for n, t in (("Tweaked", "; ".join(made["tweaks"])), ("Done differently", c["changes"]),
                                         ("On the way", c["log"]), ("Rated", c["rating"])) if t]
        return "\n".join(out)

    def spark(self, _):
        """Something to begin a thought with, drawn by lot: an AI asked for
        something random says much the same each time."""
        out = [f"Drawn by lot: {random.choice(SPARKS)}.", f"A kitchen: {random.choice(KITCHENS)}."]
        if self.wants("stock") and (there := self.all("select item from stock")):
            out.append(f"Something that is there: {random.choice(there)['item']}.")
        if old := self.all("select dish, max(day) day from cooked where state='done' group by recipe having max(day)<?",
                           (date.today() - timedelta(28)).isoformat()):
            o = random.choice(old)
            out.append(f"Not cooked for a while: {o['dish']}, last on {o['day']}.")
        return "\n".join(out)

    def ideas(self, _):
        rows = self.all("select * from ideas order by day desc, dish")
        return "\n".join(f"{r['day']}: {r['dish']}" + (f", {r['cuisine']}" if r["cuisine"] else "") + f" ({r['why']}): "
                         + ANSWERS[r["said"]] + (f", {r['note']}" if r["note"] else "") for r in rows) or "Nothing new was suggested yet."

    def stocked(self, _):
        if not self.wants("stock"):
            return NO_STOCK
        rows = self.all("select * from stock order by expires is null or expires='', expires, item")
        return "\n".join(", ".join(filter(None, [with_name(r["amount"], r["unit"], r["item"]), r["place"],
                                                 r["expires"] and f"good until {r['expires']}"])) for r in rows) or "Nothing is there."

    def expiring(self, asked):
        if not self.wants("stock"):
            return NO_STOCK
        by = (date.today() + timedelta(int(number(asked, "days", most=60) or 3))).isoformat()
        rows = self.all("select * from stock where expires<>'' and expires<=? order by expires", by)
        today_ = date.today().isoformat()
        return "To be used up: " + ("; ".join(
            f"{with_name(r['amount'], r['unit'], r['item'])} ({'was' if r['expires'] < today_ else 'is'} good until {r['expires']})"
            for r in rows) or "nothing") + "."

    def shopping(self, _):
        rows = self.all("select * from shopping order by item")
        return "\n".join(with_name(r["amount"], r["unit"], r["item"]) + (f" ({r['why']})" if r["why"] else "")
                         for r in rows) or "Nothing is on the shopping list."

    def tools(self, _):
        rows = self.all("select * from utensils order by name")
        have = lambda on: ", ".join(r["name"] for r in rows if bool(r["have"]) == on) or "not said"
        return f"There: {have(True)}.\nNot there: {have(False)}.\nAnything else: ask."

    def diet(self, asked):
        if not self.wants("diet"):
            return "The user hasn't switched the diet on: say nothing about it."
        since = day(asked, "from", (date.today() - timedelta(6)).isoformat())
        limit = self.wish("kcal")
        out = [f"Wanted: {limit or 'not said'} kcal a day for one person. {self.wish('diet_notes')}".strip()]
        for d, (kcal, protein, what, unknown) in sorted(self.days(since).items()):
            out.append(f"{d}: {kcal:.0f} kcal, {protein:.0f} g protein: {', '.join(what)}"
                       + (f" (not counted: {', '.join(unknown)})" if unknown else ""))
        return "\n".join(out)

    def days(self, since):
        """For each day: kcal, protein, what, and what has no figures."""
        out = {}
        for r in self.all("select day, dish what, kcal, protein from cooked where state='done' and day>=?"
                          " union all select day, what, kcal, protein from eaten where day>=?", since, since):
            d = out.setdefault(r["day"], [0, 0, [], []])
            d[0] += r["kcal"] or 0
            d[1] += r["protein"] or 0
            d[2 if r["kcal"] is not None else 3].append(r["what"])
        return out

    def whole_recipe(self, asked):
        r = self.recipe(text(asked, "dish", must=True))
        people = number(asked, "people", least=.5, most=200) or r["serves"]
        return self.script(r, people)

    def script(self, r, people):
        times = people / r["serves"]
        out = [f"{r['name']} for {people:g}" + (f", {r['cuisine']}" if r["cuisine"] else "")
               + (f", {r['minutes']} minutes" if r["minutes"] else "")
               + (f", {r['kcal']:.0f} kcal each" if r["kcal"] is not None else "")]
        out += [f"{n}: {r[c]}" for n, c in (("From", "source"), ("Video", "video"), ("Notes", "notes")) if r[c]]
        out.append("Ingredients:")
        for i in r["ingredients"]:
            amount = None if i["amount"] is None else i["amount"] * times
            out.append("- " + with_name(amount, i["unit"], i["item"]) + (f", {i['note']}" if i["note"] else "")
                       + (f" (instead: {i['instead']})" if i["instead"] else ""))
        if r["utensils"]:
            out.append("Utensils: " + ", ".join(r["utensils"]))
        out.append("Steps:")
        for n, s in enumerate(r["steps"], 1):
            more = [s.get("minutes") and f"timer {s['minutes']:g} min, then say: {s.get('remind') or 'time is up'}",
                    s.get("taste") and "taste", at(r["video"], s.get("at"))]
            more = "; ".join(filter(None, more))
            out.append(f"{n}. {s['text']}" + (f" [{more}]" if more else ""))
        return "\n".join(out)

    # ----------------------------------------------------------- changing

    def do_wish(self, asked):
        given = asked.get("set")
        if not isinstance(given, dict) or not given:
            raise Wrong(f"give set, with any of: {', '.join(WISHES)}")
        for name, value in given.items():
            if name not in WISHES:
                raise Wrong(f"{name} is none of: {', '.join(WISHES)}")
            value = "yes" if value is True else "no" if value is False else text(given, name)
            self.db.execute("replace into wishes values(?, ?)", (name, value))
        return "Kept.\n" + self.wishes(asked)

    def do_plan(self, asked):
        out = []
        for x in many(asked, "remove"):
            n = self.db.execute("delete from plan where day=? and (?='' or meal=?)",
                                (day(x), text(x, "meal"), text(x, "meal").lower())).rowcount
            out.append(f"Taken out: {n}.")
        state = "suggested" if asked.get("suggested") else ""
        for x in many(asked, "add"):
            dish, d, m = text(x, "dish", must=True, most=120), day(x), meal(x)
            new = {"why": text(x, "why", most=300), "people": number(x, "people", least=.5, most=200), "at": clock(x)}
            if old := self.one("select * from plan where day=? and meal=? and lower(dish)=lower(?)", d, m, dish):
                self.db.execute("update plan set why=?, people=?, at=? where id=?", (*(new[k] or old[k] for k in new), old["id"]))
                continue
            self.db.execute("insert into plan(day, meal, dish, why, people, at, state) values(?, ?, ?, ?, ?, ?, ?)", (d, m, dish, *new.values(), state))
        if asked.get("agreed"):
            n = self.db.execute("update plan set state='' where state<>''").rowcount
            out.append(f"Agreed: {n}.")
        if not out and not asked.get("add"):
            raise Wrong("give add: [{day, meal, at, dish, why, people}], with suggested: true until the user agreed, "
                        "remove: [{day, meal}] or agreed: true")
        days = [day(x) for x in many(asked, "add")] or [date.today().isoformat()]
        return "\n".join(out + [self.week({"from": min(days), "to": max(max(days), min(days))})])

    def do_note(self, asked):
        """What one of them has to say of a day that is planned, or of all."""
        said_, d, at_ = text(asked, "text", most=300), day(asked, default=""), clock(asked)
        if at_ and not d:
            raise Wrong("a time needs its day")
        self.db.execute("delete from notes where who=? and day=?", (self.role["who"], d))
        if said_:
            self.db.execute("insert into notes values(?, ?, ?, ?, ?)", (self.role["who"], d, said_, now(), at_))
        return "It stands beside the plan." if said_ else "Taken away."

    def do_idea(self, asked):
        """Something new that was suggested, and what the user said to it."""
        add, dish = many(asked, "add"), text(asked, "dish", most=120)
        if not add and not dish:
            raise Wrong("give add: [{dish, cuisine, why, source}], or dish with said: yes, later or no")
        for x in add:
            name = text(x, "dish", must=True, most=120)
            old = self.one("select * from ideas where key=?", key(name))
            if old and old["said"] == "no":
                raise Wrong(f"{name} was suggested on {old['day']}, and the user said no: think of something else")
            self.db.execute("replace into ideas values(?, ?, ?, ?, ?, ?, ?, ?)",
                            (key(name), name, text(x, "cuisine", most=60), text(x, "why", must=True, most=300),
                             address(x, "source"), day({}), "", ""))
        if dish:
            said_ = text(asked, "said").lower()
            if said_ not in ("yes", "later", "no"):
                raise Wrong("said is yes, later or no")
            if not self.db.execute("update ideas set said=?, note=? where key=?",
                                   (said_, text(asked, "note", most=300), key(dish))).rowcount:
                raise Wrong(f"{dish} wasn't suggested: add it first")
        return self.ideas(asked)

    def do_recipe(self, asked):
        if asked.get("as_cooked"):
            c, made = self.made(number(asked, "as_cooked"))
            did = "; ".join(filter(None, [*made["tweaks"], c["changes"]]))
            asked = {**made, "dish": text(asked, "dish") or made["name"],
                     "notes": "\n".join(filter(None, [made["notes"], f"As it was made on {c['day']}" + (f": {did}" if did else "")]))}
        name = text(asked, "dish", must=True, most=120)
        if not key(name):
            raise Wrong("the dish needs a name")
        steps = steps_of(asked.get("steps"))
        ingredients = [(item(x), text(x, "note", most=200), text(x, "instead", most=200)) for x in many(asked, "ingredients")]
        if not steps or not ingredients:
            raise Wrong("a recipe needs ingredients and steps")
        utensils = [text({"u": u}, "u", most=80) for u in asked.get("utensils") or []]
        before = self.one("select id, notes from recipes where key=?", key(name))
        row = (key(name), name, text(asked, "cuisine", most=60), number(asked, "serves", least=.5, most=200) or 2,
               number(asked, "minutes", most=2880), address(asked, "source"), address(asked, "video"),
               number(asked, "kcal", most=10_000), number(asked, "protein", most=1000), json.dumps(utensils),
               json.dumps(steps), text(asked, "notes") or (before or {}).get("notes") or "", now())
        columns = "key, name, cuisine, serves, minutes, source, video, kcal, protein, utensils, steps, notes, changed"
        if before:
            to = ", ".join(f"{c}=?" for c in columns.split(", "))
            self.db.execute(f"update recipes set {to} where id=?", (*row, before["id"]))
            self.db.execute("delete from ingredients where recipe=?", (before["id"],))
        else:
            self.db.execute(f"insert into recipes({columns}) values({', '.join('?' * len(row))})", row)
        rid = self.recipe(name)["id"]
        for n, ((_, what, amount, unit), note, instead) in enumerate(ingredients):
            self.db.execute("insert into ingredients values(?, ?, ?, ?, ?, ?, ?)", (rid, n, what, amount, unit, note, instead))
        return f"{'Changed' if before else 'Kept'}.\n" + self.whole_recipe({"dish": name}) + "\n" + self.do_need({"dish": name}) + self.careful(self.recipe(name))

    def careful(self, r):
        """What of it has a word of what must never be eaten. Only a help:
        whey is milk, and no list of words knows it."""
        never = {w for w in key(self.wish("never")).split() if len(w) > 2} - COMMON
        found = [i["item"] for i in r["ingredients"]
                 if never & set(key(f"{i['item']} {i['note']} {i['instead']}").split())]
        return (f"\nCAREFUL: never is {self.wish('never')!r}, and this has {', '.join(found)}." if found else "")

    def put(self, x, add):
        """Into the stock, or as much as is there now. What is left of it."""
        k, name, amount, unit = item(x)
        old = self.one("select * from stock where key=?", k)
        if add and old and old["amount"] is not None and amount is not None:
            (a, was), (b, more) = plain(old["amount"], old["unit"]), plain(amount, unit)
            if a != b:
                raise Wrong(f"{name} is there in {old['unit'] or 'pieces'}, not in {unit or 'pieces'}: say how much there is now")
            amount, unit = was + more, a
        if amount is not None and amount <= 0:
            self.db.execute("delete from stock where key=?", (k,))
            return f"no {name}"
        # what is bought new keeps no longer than what was there: that goes first
        expires = day(x, "expires", "")
        if add and old and old["expires"]:
            # unless that is over already
            if not expires or date.today().isoformat() <= old["expires"] < expires:
                expires = old["expires"]
        elif not expires and old and not add:
            expires = old["expires"]
        place = text(x, "place", most=60) or (old or {}).get("place") or ""
        self.db.execute("replace into stock values(?, ?, ?, ?, ?, ?, ?)", (k, name, amount, unit, expires, place, now()))
        return with_name(amount, unit, name)

    def do_stock(self, asked):
        if not self.wants("stock"):
            return NO_STOCK
        came, now_, gone = many(asked, "add"), many(asked, "now"), many(asked, "gone")
        if not (came or now_ or gone):
            raise Wrong("give add (more of it came), now (so much is there) or gone, each a list of "
                        "{item, amount, unit, expires, place}")
        out = [self.put(x, True) for x in came] + [self.put(x, False) for x in now_]
        for x in gone:
            n = self.db.execute("delete from stock where key=?", (item(x)[0],)).rowcount
            out.append(f"no {x['item']}" if n else f"{x['item']} wasn't there")
        return "Now there: " + "; ".join(out) + "."

    def do_utensils(self, asked):
        for have, name in ((1, "have"), (0, "lack")):
            for x in many(asked, name):
                k, what, _, _ = item(x)
                self.db.execute("replace into utensils values(?, ?, ?)", (k, what, have))
        return self.tools(asked)

    def do_shop(self, asked):
        out = []
        for x in many(asked, "remove"):
            self.db.execute("delete from shopping where key=?", (item(x)[0],))
        for x in many(asked, "add"):
            k, name, amount, unit = item(x)
            old = self.one("select * from shopping where key=?", k)
            why = text(x, "why", most=200)
            if old:
                (a, was), (b, more) = plain(old["amount"], old["unit"]), plain(amount, unit)
                if a == b and was is not None and more is not None:
                    amount, unit = max(was, more), a
                why = ", ".join(dict.fromkeys(filter(None, [old["why"], why])))
            self.db.execute("replace into shopping values(?, ?, ?, ?, ?)", (k, name, amount, unit, why))
        for x in many(asked, "bought"):
            k, name, amount, unit = item(x)
            wanted = self.one("select * from shopping where key=?", k)
            if amount is None and wanted:
                x = {**x, "amount": wanted["amount"], "unit": wanted["unit"]}
            self.db.execute("delete from shopping where key=?", (k,))
            out.append(self.put(x, True) if self.wants("stock") else name)
        if out:
            out = ["Bought" + (", now there: " if self.wants("stock") else ": ") + "; ".join(out) + "."]
        return "\n".join([*out, "On the list:", self.shopping(asked)])

    def planned(self, first, last):
        """The recipes of what is planned, each for how many, and the dishes
        that have none yet."""
        wanted, without = [], []
        for p in self.all("select * from plan where day between ? and ? order by day", first, last):
            try:
                r = self.recipe(p["dish"])
                wanted.append((r, p["people"] or r["serves"]))
            except Wrong:
                without.append(p["dish"])
        return wanted, without

    def needed(self, wanted):
        """All that goes into it, each thing against what is there, and the
        utensils."""
        need, utensils = {}, {}
        for r, people in wanted:
            for i in r["ingredients"]:
                what, much = plain(i["amount"], i["unit"])
                n = need.setdefault((key(i["item"]), what), {"item": i["item"], "much": None, "for": [], "instead": i["instead"]})
                if much is not None:
                    n["much"] = (n["much"] or 0) + much * people / r["serves"]
                if r["name"] not in n["for"]:
                    n["for"].append(r["name"])
            utensils |= {key(u): u for u in r["utensils"]}
        stock = {s["key"]: s for s in self.all("select * from stock")}
        today_ = date.today().isoformat()
        for (k, what), n in need.items():
            n |= {"key": k, "unit": what, "short": n["much"]}
            line = with_name(n["much"], what, n["item"]) + (f" for {', '.join(n['for'])}" if len(wanted) > 1 else "")
            s = stock.get(k)
            if not s:
                last = k.split()[-1]
                like = [o["item"] for o in stock.values() if o["key"].split()[-1] == last]
                n |= {"state": "missing", "line": line + (f" (instead: {n['instead']})" if n["instead"] else "")
                      + (f" (there is {', '.join(like)})" if like else "")}
                continue
            has, much = plain(s["amount"], s["unit"])
            old = s["expires"] and s["expires"] < today_
            if old:
                n |= {"state": "unsure", "line": f"{line}: what is there was good until {s['expires']}"}
            elif much is None or n["much"] is None:
                n |= {"state": "there", "line": line}
            elif has != what:
                n |= {"state": "unsure", "line": f"{line}: there is {with_name(s['amount'], s['unit'], s['item'])}"}
            elif much + 1e-9 < n["much"]:
                n |= {"state": "missing", "short": n["much"] - much,
                      "line": f"{with_name(n['much'] - much, what, n['item'])} more ({said(much, what)} there)"}
            else:
                n |= {"state": "there", "line": line}
        return list(need.values()), utensils

    def do_need(self, asked):
        """What is wanted for a dish, or for what is planned, against what
        is there. Changes nothing."""
        if asked.get("number") or asked.get("dish"):
            r = self.made(number(asked, "number"))[1] if asked.get("number") else self.recipe(text(asked, "dish"))
            wanted = [(r, number(asked, "people", least=.5, most=200) or r["serves"])]
            without = []
        else:
            first = day(asked, "from")
            last = day(asked, "to", (date.fromisoformat(first) + timedelta(6)).isoformat())
            wanted, without = self.planned(first, last)
        need, utensils = self.needed(wanted)
        there, missing, unsure = ([n["line"] for n in need if n["state"] == s] for s in ("there", "missing", "unsure"))
        out = []
        if self.wants("stock"):
            out += [f"There: {'; '.join(there) or 'nothing'}.", f"Missing: {'; '.join(missing) or 'nothing'}."]
            if unsure:
                out.append(f"To look at: {'; '.join(unsure)}.")
        else:
            out.append(f"Needed (no list is kept of what is there, so ask): {'; '.join(there + missing + unsure) or 'nothing'}.")
        have = {u["key"]: u["have"] for u in self.all("select * from utensils")}
        lack = [u for k, u in utensils.items() if have.get(k) == 0]
        ask = [u for k, u in utensils.items() if k not in have]
        if lack:
            out.append(f"Utensils that are not there: {', '.join(lack)}.")
        if ask:
            out.append(f"Utensils to ask about, if they aren't everyday ones: {', '.join(ask)}.")
        if without:
            out.append(f"No recipe yet for: {', '.join(dict.fromkeys(without))}.")
        return "\n".join(out)

    # ------------------------------------------------------------ cooking

    def under_way(self):
        return self.one("select * from cooked where state='cooking' order by id desc")

    def cooking(self, _):
        c = self.under_way()
        if not c:
            return "Nothing is being cooked."
        made = json.loads(c["made"])
        steps = made["steps"]
        out = [f"Being cooked since {c['began'][11:16]}: {c['dish']} for {c['people']:g}. {c['step']} of {len(steps)} steps are done."]
        if c["step"] < len(steps):
            out.append(f"Next, step {c['step'] + 1}: {steps[c['step']]['text']}")
        if made["tweaks"]:
            out.append(f"Tweaked: {'; '.join(made['tweaks'])}")
        if c["log"]:
            out.append(f"On the way:\n{c['log']}")
        return "\n".join(out)

    def do_cook(self, asked):
        what, c = text(asked, "what"), self.under_way()
        if what == "begin":
            if c:
                raise Wrong(f"{c['dish']} is being cooked: finish it or stop it first")
            before = number(asked, "again")
            r = self.made(before)[1] if before else self.recipe(text(asked, "dish", must=True))
            people = number(asked, "people", least=.5, most=200) or r["serves"]
            # kept as it is made today: the recipe may be another one tomorrow
            made = {k: r[k] for k in ("id", "name", "cuisine", "minutes", "source", "video", "kcal", "protein", "utensils", "steps", "notes")}
            made |= {"serves": people, "tweaks": r.get("tweaks", []), "ingredients": [
                {k: i[k] for k in ("item", "unit", "note", "instead")}
                | {"amount": i["amount"] and i["amount"] * people / r["serves"]} for i in r["ingredients"]]}
            self.db.execute("insert into cooked(day, meal, dish, recipe, people, kcal, protein, state, step, log, began, made)"
                            " values(?, ?, ?, ?, ?, ?, ?, 'cooking', 0, '', ?, ?)",
                            (day(asked), meal(asked), r["name"], r["id"], people, r["kcal"], r["protein"], now(), json.dumps(made)))
            return "Begun.\n" + self.script(r, people) + "\n" + self.do_need({"number": before, "dish": r["name"], "people": people}) + self.careful(r)
        if what not in ("step", "finish", "stop"):
            raise Wrong("what is begin, step, finish or stop")
        if not c:
            raise Wrong("nothing is being cooked")
        note = text(asked, "note", most=500)
        log = "\n".join(filter(None, [c["log"], note and f"{datetime.now():%H:%M} {note}"]))
        made, done = json.loads(c["made"]), number(asked, "done", most=500)
        for x in many(asked, "tweak"):
            tweak(made, x)
        if asked.get("steps"):
            made["steps"] = made["steps"][:int(c["step"] if done is None else done)] + steps_of(asked["steps"])
        self.db.execute("update cooked set made=? where id=?", (json.dumps(made), c["id"]))
        if what == "step":
            self.db.execute("update cooked set step=?, log=? where id=?", (c["step"] if done is None else int(done), log, c["id"]))
            return self.cooking(asked)
        if what == "stop":
            self.db.execute("update cooked set state='stopped', log=?, ended=? where id=?", (log, now(), c["id"]))
            return "Stopped. It isn't in the history, and nothing was taken from the stock."
        kcal = number(asked, "kcal", most=10_000)
        rating = number(asked, "rating", least=1, most=5)
        self.db.execute("update cooked set state='done', log=?, ended=?, rating=?, changes=?, leftovers=?, kcal=? where id=?",
                        (log, now(), rating, text(asked, "changes"), text(asked, "leftovers", most=500),
                         c["kcal"] if kcal is None else kcal, c["id"]))
        self.db.execute("delete from plan where day=? and meal=? and lower(dish)=lower(?)", (c["day"], c["meal"], c["dish"]))
        next_time = text(asked, "next_time", most=500)
        if next_time:
            self.db.execute("update recipes set notes=trim(notes || char(10) || ?) where id=?", (f"Next time: {next_time}", c["recipe"]))
        out = [f"Done: {c['dish']}, number {c['id']} in the history."]
        if self.wants("stock"):
            out.append(self.used(made))
        return "\n".join(out)

    def used(self, r):
        took, unsure = [], []
        for i in r["ingredients"]:
            s = self.one("select * from stock where key=?", key(i["item"]))
            if not s or i["amount"] is None or s["amount"] is None:
                continue
            (a, has), (b, much) = plain(s["amount"], s["unit"]), plain(i["amount"], i["unit"])
            if a != b:
                unsure.append(i["item"])
            elif has - much <= 1e-9:
                self.db.execute("delete from stock where key=?", (s["key"],))
                took.append(f"no {s['item']} left")
            else:
                self.db.execute("update stock set amount=?, unit=?, changed=? where key=?", (has - much, a, now(), s["key"]))
                took.append(f"{with_name(has - much, a, s['item'])} left")
        out = f"Taken from the stock: {'; '.join(took) or 'nothing'}."
        return out + (f" Not reckoned, as it is kept in another unit: {', '.join(unsure)}." if unsure else "")

    def do_story(self, asked):
        n = number(asked, "number", must=True)
        photo = text(asked, "photo", most=200)
        if photo:
            photos = (self.folder / "photos").resolve()
            file = (photos / Path(photo).name).resolve()
            if file.parent != photos or not file.is_file() or file.suffix.lower() not in (".jpg", ".jpeg", ".png", ".webp"):
                raise Wrong("photo is the name of a picture in the folder photos")
            photo = file.name
        done = self.db.execute("update cooked set story=?, photo=coalesce(nullif(?, ''), photo) where id=? and state='done'",
                               (text(asked, "text", must=True), photo, n)).rowcount
        if not done:
            raise Wrong(f"nothing that was cooked has the number {n:g}: see history")
        return "Written down."

    def do_eat(self, asked):
        if not self.wants("diet"):
            return "The user hasn't switched the diet on: nothing is written down."
        self.db.execute("insert into eaten(day, what, kcal, protein) values(?, ?, ?, ?)",
                        (day(asked), text(asked, "item", must=True, most=120), number(asked, "kcal", most=10_000, must=True),
                         number(asked, "protein", most=1000)))
        return self.diet(asked)

    # ----------------------------------------------------------- the page

    def do_page(self, asked):
        own = self.folder / "page.html"
        what = text(asked, "what") or "read"
        if what == "read":
            return (own if own.is_file() else HERE / "page.html").read_text(encoding="utf-8")
        if what == "original":
            if own.is_file():
                own.replace(self.folder / "page.before.html")
            return "The page is as it was in the beginning. The other is page.before.html."
        if what != "write":
            raise Wrong("what is read, write or original")
        page = str(asked.get("text") or "")
        if "old" in asked:
            page, old = self.do_page({"what": "read"}), str(asked["old"])
            if page.count(old) != 1:
                raise Wrong(f"old is in the page {page.count(old)} times, not once")
            page = page.replace(old, str(asked.get("new") or ""))
        if page.count(DATA) != 1 or "</html>" not in page:
            raise Wrong(f"the page is a whole HTML page with {DATA} once, where its data goes")
        out = re.findall(r"""(?:src|href)\s*=\s*["']?\s*(?:https?:)?//|\bfetch\s*\(|XMLHttpRequest|WebSocket|sendBeacon|@import|url\(\s*["']?(?:https?:)?//""", page)
        if out or POLICY not in page.split("<script")[0]:
            raise Wrong("the page shows only what is in it: nothing is fetched from elsewhere or sent there"
                        + (f" ({out[0]})" if out else f", and it keeps its line {POLICY}"))
        if own.is_file():
            whole(self.folder / "page.before.html", own.read_text(encoding="utf-8"))
        whole(own, page)
        return "Written. The one before is page.before.html, if there was one."

    def times(self):
        """When each meal is on the table."""
        out = dict(TIMES)
        for m, hour, minute in re.findall(r"(breakfast|lunch|snack|dinner)\D{0,12}(\d{1,2})(?:[:.](\d\d))?", self.wish("times").lower()):
            if int(hour) < 24 and int(minute or 0) < 60:
                out[m] = f"{int(hour):02d}:{minute or '00'}"
        return out

    def show(self):
        """The page with all there is, written anew."""
        for r in (recipes := self.all("select * from recipes order by name")):
            r["steps"], r["utensils"] = json.loads(r["steps"]), json.loads(r["utensils"])
            r["ingredients"] = self.all("select item, amount, unit, note, instead from ingredients where recipe=? order by n", r["id"])
        for c in (cooked := self.all("select * from cooked where state='done' order by day desc, id desc")):
            c["made"] = json.loads(c["made"])
        data = {
            "written": now(), "wishes": {r["name"]: r["value"] for r in self.all("select * from wishes")},
            "keeps_stock": self.wants("stock"), "diet": self.wants("diet"), "recipes": recipes, "times": self.times(),
            "plan": self.all("select * from plan where day>=? order by day, id", (date.today() - timedelta(1)).isoformat()),
            "need": self.needed(self.planned(date.today().isoformat(), (date.today() + timedelta(13)).isoformat())[0])[0],
            "notes": self.notes(), "cooked": cooked,
            "ideas": self.all("select * from ideas where said<>'no' order by day desc, dish"),
            "cooking": self.under_way(), "shopping": self.all("select * from shopping order by item"),
            "stock": self.all("select * from stock order by item") if self.wants("stock") else [],
            "days": [{"day": d, "kcal": v[0], "protein": v[1], "unknown": v[3]}
                     for d, v in sorted(self.days("").items())[-30:]] if self.wants("diet") else [],
        }
        # nothing written in the kitchen may end the script it stands in
        data = json.dumps(data, ensure_ascii=False).replace("<", "\\u003c").replace("\u2028", "\\u2028").replace("\u2029", "\\u2029")
        whole(self.folder / "kitchen.html", self.do_page({"what": "read"}).replace(DATA, data))


SPARKS = ("a dinner all of one colour", "breakfast, but in the evening", "a picnic on the living-room floor", "street food at home",
          "a dish out of a film or a book", "each one at the table names one ingredient, and all go in", "food that is eaten with the hands",
          "a dish from the childhood of someone at the table", "two dishes they love, made into one", "a dish with a funny name",
          "a dish with a story of how it came about", "five ingredients, no more", "something wrapped or filled", "something on a stick",
          "a dish that is made together at the table", "a sweet dish as the main one", "a contest: two versions, and the table decides",
          "a soup nobody expects", "a spice that has hardly been used", "the poshest version of something plain",
          "the plainest version of something posh", "a dish as it was made a hundred years ago", "something that makes a noise in the pan",
          "a menu for a holiday in a place they would like to be")
KITCHENS = ("Kerala", "Gujarat", "Bengal", "Sri Lanka", "Nepal", "Burma", "Vietnam", "Indonesia", "Korea", "Japan", "Georgia", "Lebanon",
            "Persia", "Turkey", "Ethiopia", "Morocco", "Sicily", "the Basque country", "Brittany", "Portugal", "Hungary", "Poland",
            "Sweden", "Franconia", "Austria", "Mexico", "Peru", "Brazil", "Jamaica", "Louisiana")
ANSWERS = {"": "no answer yet", "yes": "the user said yes", "later": "later, perhaps", "no": "the user said no"}
DATA = "/*KITCHEN*/null"
POLICY = ("<meta http-equiv=\"Content-Security-Policy\" content=\"default-src 'none'; style-src 'unsafe-inline'; "
          "script-src 'unsafe-inline'; img-src file: data:\">")
COMMON = {"and", "the", "for", "not", "none", "nothing", "all", "any", "with", "without", "child", "children", "one", "has",
          "allergic", "allergy", "never", "fresh", "free"}
NO_STOCK = "The user keeps no list of what is there: ask them what they have, when it matters."


def now():
    return datetime.now().isoformat(timespec="seconds")


def whole(path, content):
    """Whole or not at all: another may be reading it."""
    part = path.with_name(f".{path.name}.{os.getpid()}")
    part.write_text(content, encoding="utf-8")
    part.replace(path)


def do(book, asked):
    what = asked.get("do")
    if what == "help" or not what:
        return (HERE / "README.md").read_text(encoding="utf-8")
    if what in ("look", "need"):
        # whoever comes first makes the page, so that there is one to open
        if not (book.folder / "kitchen.html").exists():
            book.show()
        return getattr(book, f"do_{what}")(asked)
    if what not in ("wish", "plan", "note", "idea", "recipe", "stock", "utensils", "shop", "cook", "story", "eat", "page"):
        raise Wrong(f"there is no {what!r}: see help")
    if what == "page" and (asked.get("what") or "read") == "read":
        return book.do_page(asked)
    if what not in book.role["may"]:
        raise Wrong(f"{what} is not yours to do; yours are: {', '.join(book.role['may']) or 'only look and need'}")
    book.db.execute("begin immediate")
    try:
        out = getattr(book, f"do_{what}")(asked)
        book.show()
    except BaseException:
        book.db.execute("rollback")
        raise
    book.db.execute("commit")
    return out


def main():
    try:
        role = json.loads((HERE / "role.json").read_text(encoding="utf-8"))
        folder = Path("kitchen") if "--here" in sys.argv else Path(role["projects"]).parent / "kitchen"
        asked = json.loads(sys.stdin.read() or "{}")
        if not isinstance(asked, dict):
            raise Wrong("the input is a JSON object")
        book = Book(folder, role)
        with closing(book.db):
            print(do(book, asked))
    except json.JSONDecodeError as e:
        sys.exit(f"the input is not JSON: {e}")
    except (Wrong, OSError, sqlite3.Error) as e:
        sys.exit(str(e))


if __name__ == "__main__":
    main()
