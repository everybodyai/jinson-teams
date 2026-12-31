"""Which firms an export names in connection with advertising, and how each got
to the user. Only the files about advertising are opened: messages, searches,
photos and the rest stay shut, and are only counted."""
import re
from collections import Counter

from exports import Export, Wrong, flat, loaded, mended, moment, records

#: how a firm got to the user, the weightiest first
HOWS = {
    "list": "uploaded or used a list with you on it",
    "reported": "told the service what you did on its website or in its app",
    "site": "aims at you because of your visits to its website or app",
    "shop": "aims at you because of a visit to its shop",
    "clicked": "had an ad that you clicked",
    "seen": "had an ad that you were shown",
    "similar": "aims at people who resemble its customers",
    "named": "is on a list that you put in",
}
SERVICES = {"instagram": "Instagram", "facebook": "Facebook", "x": "X", "amazon": "Amazon", "spotify": "Spotify", "you": "your own list", "other": "another service"}


def service(names):
    """Whose export it is, by the names in it."""
    all = "\n".join(names)
    for who, sign in (("facebook", r"_facebook\b|(^|/)facebook[-_]|off_facebook"), ("instagram", r"instagram|(^|/)ads_information/"),
                      ("x", r"(^|/)data/(manifest|tweets?|account|personalization|ad-engagements)\.js$"),
                      ("amazon", r"(^|/)Advertising\."), ("spotify", r"Streaming_?History|Spotify |(^|/)Inferences\.json")):
        if re.search(sign, all, re.M | re.I):
            return who
    return "other"


class Found:
    """What one export has: firm -> how -> how often and when last; and what the service guesses."""

    def __init__(self):
        self.ways, self.guesses, self.last = Counter(), [], {}

    def way(self, firm, how, times=1, at=None):
        firm = " ".join(str(firm or "").split())
        if not firm or len(firm) > 160:
            return
        self.ways[firm, how] += times
        if at:
            self.last[firm, how] = max(self.last.get((firm, how), ""), at.date().isoformat())

    def guess(self, what):
        what = " ".join(str(what or "").replace("_", " ").split())
        if what and len(what) <= 120 and what not in self.guesses:
            self.guesses.append(what)


def advertisers(v, out):
    """Meta: who uses a list, visits or shop visits to choose the user."""
    for r in map(flat, records(v)):
        name = r.get("advertiser_name") or next((x for k, x in r.items() if "advertiser" in k.lower() and isinstance(x, str)), None)
        hits = [how for field, how in (("data_file", "list"), ("remarketing", "site"), ("in_person", "shop"))
                if any(field in k and x is True for k, x in r.items())]
        for how in hits or ["list"]:
            out.way(name, how)


def reported(v, out):
    """Meta: what apps and websites told it, each with its events."""
    for r in records(v):
        for e in r.get("events") or []:
            out.way(r.get("name"), "reported", 1, moment(e.get("timestamp")) if isinstance(e, dict) else None)


def clicked(v, out):
    for r in map(flat, records(v)):
        out.way(r.get("title") or r.get("advertiser_name"), "clicked", 1, moment(r.get("timestamp")))


def topics(v, out):
    for r in map(flat, records(v)):
        out.guess(r.get("Name") or r.get("name") or r.get("value"))


def x_person(v, out):
    """X: personalization.js."""
    for r in records(v):
        interests = (r.get("p13nData") or {}).get("interests") or {}
        for i in interests.get("interests") or []:
            if isinstance(i, dict) and not i.get("isDisabled"):
                out.guess(i.get("name"))
        who = interests.get("audienceAndAdvertisers") or {}
        for field, how in (("advertisers", "list"), ("lookalikeAdvertisers", "similar")):
            for a in who.get(field) or []:
                out.way(a, how)


def x_ads(how):
    def read(v, out):
        def down(x, at=None):
            if isinstance(x, dict):
                at = moment(x.get("impressionTime")) or at
                if name := (x.get("advertiserInfo") or {}).get("advertiserName"):
                    out.way(name, how, 1, at)
                for y in x.values():
                    down(y, at)
            elif isinstance(x, list):
                for y in x:
                    down(y, at)
        down(v)
    return read


def column(how):
    """Amazon: a table with a firm, or a guess, in its first column."""
    def read(v, out):
        for r in v if isinstance(v, list) else []:
            first = next(iter(r.values()), None) if isinstance(r, dict) else r
            out.way(first, how) if how else out.guess(first)
    return read


def inferences(v, out):
    for x in (v.get("inferences") if isinstance(v, dict) else v) or []:
        out.guess(x.get("value") if isinstance(x, dict) else x)


def any_list(v, out):
    """A list the user made, or a table with a column for the firm."""
    for r in records(v):
        out.way(r.get("value") if len(r) == 1 else next((x for k, x in r.items() if re.search(r"advertiser|company|firm|brand", str(k), re.I)), None), "named")


RULES = [
    ("instagram facebook", r"advertisers_using_your", advertisers),
    ("instagram facebook", r"your_activity_off_|off_facebook_activity|apps_and_websites_off", reported),
    ("instagram facebook", r"advertisers_you.*interacted", clicked),
    ("instagram facebook", r"your_topics|ads_interests|other_categories_used_to_reach", topics),
    ("x", r"personalization\.js$", x_person),
    ("x", r"ad-engagements(-part\d+)?\.js$", x_ads("clicked")),
    ("x", r"ad-impressions(-part\d+)?\.js$", x_ads("seen")),
    ("amazon", r"Advertising\.AdvertiserAudiences", column("list")),
    ("amazon", r"Advertising\.AdvertiserClicks", column("clicked")),
    ("amazon", r"Advertising\.(Amazon|3P)Audiences", column("")),
    ("spotify", r"Inferences", inferences),
]


def about_ads(e, who):
    """The files that are about advertising: name -> who reads it."""
    out = {}
    for n in e.sizes:
        low = n.lower()
        if n.startswith("__MACOSX") or not low.endswith((".json", ".js", ".csv", ".txt")):
            continue
        for of, sign, read in RULES:
            if who in of.split() and re.search(sign, n, re.I):
                out[n] = read
                break
    if who == "other" and e.at.is_file() and not e.zip and not e.tar:  # a file by itself is a list that the user put in
        out[e.name] = any_list
    return out


def overview(at):
    """What lies there, without opening a file in it."""
    e = Export(at)
    try:
        who = service(e.sizes)
        ads = about_ads(e, who)
        out = {"export": e.name, "of": "you" if who == "other" and ads else who, "files": len(e.sizes), "about_advertising": sorted(ads)}
        if not ads:
            pages = sum(n.lower().endswith((".html", ".htm")) for n in e.sizes)
            out["problem"] = "it is HTML, made for reading: the user asks the service again and chooses JSON" if pages > len(e.sizes) / 2 else \
                "nothing about advertising is in it, or not under a name that is known here"
        return out
    finally:
        e.close()


def read(at):
    """(service, what was found, the files opened, how many stayed shut, what couldn't be read)"""
    e = Export(at)
    try:
        who = service(e.sizes)
        ads = about_ads(e, who)
        if not ads:
            raise Wrong(overview(at)["problem"])
        out, opened, wrong = Found(), [], []
        for n, reader in sorted(ads.items()):
            try:
                v = loaded(e.read(n), n)
                reader(mended(v) if who in ("instagram", "facebook") else v, out)
                opened.append(n)
            except (Wrong, AttributeError, TypeError, KeyError) as w:
                wrong.append(f"{n}: {w if isinstance(w, Wrong) else 'written in another way than expected'}")
        return "you" if who == "other" else who, out, opened, len(e.sizes) - len(opened), wrong
    finally:
        e.close()


ENDINGS = {"inc", "llc", "ltd", "limited", "gmbh", "ag", "se", "sa", "sas", "bv", "nv", "plc", "corp", "corporation", "co", "kg", "oy", "ab", "as", "spa", "srl", "pty"}


def key(name):
    """The same firm under two spellings: “Nord Loans, Inc.” and “nord loans”."""
    words = re.findall(r"\w+", str(name).casefold().replace(".", "").replace("'", "").replace("’", ""))
    while len(words) > 1 and words[-1] in ENDINGS:
        words.pop()
    return " ".join(words) or str(name).casefold()
