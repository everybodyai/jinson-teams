"""Opens the exports of your data and reads single files of them. An export is
never changed."""
import csv
import io
import json
import re
import tarfile
import zipfile
from datetime import datetime, timezone
from pathlib import Path

#: the most of one file, and of all that is taken in at once
MOST_FILE, MOST_ALL = 2 << 30, 6 << 30
#: a small file that unpacks into something enormous isn't an export
MOST_RATIO = 400
UTC = timezone.utc


class Wrong(Exception):
    """What the caller did wrong, in words for it."""


# ------------------------------------------------------------ the exports

class Export:
    """A zip, a tar.gz, a folder or a single file: its files by name."""

    def __init__(self, at):
        self.at, self.name = Path(at), Path(at).name
        self.zip = self.tar = None
        n = self.name.lower()
        try:
            if n.endswith(".zip"):
                self.zip = zipfile.ZipFile(self.at)
                self.sizes = {i.filename: i.file_size for i in self.zip.infolist() if not i.is_dir()}
            elif n.endswith((".tgz", ".tar.gz", ".tar")):
                self.tar = tarfile.open(self.at)
                self.sizes = {m.name: m.size for m in self.tar.getmembers() if m.isfile()}
            elif self.at.is_dir():
                self.sizes = {p.relative_to(self.at).as_posix(): p.stat().st_size for p in sorted(self.at.rglob("*"))
                              if p.is_file() and not p.is_symlink()}
            else:
                self.sizes = {self.name: self.at.stat().st_size}
        except (zipfile.BadZipFile, tarfile.TarError, EOFError) as e:
            raise Wrong(f"{self.name} can't be opened: {e}. A download that broke off? Get it again.") from None

    def read(self, member):
        size = self.sizes[member]
        if size > MOST_FILE:
            raise Wrong(f"{member} is too big: {said_size(size)}")
        if self.zip:
            i = self.zip.getinfo(member)
            if i.flag_bits & 1:
                raise Wrong(f"{self.name} is locked with a password: the user unpacks it themselves")
            if size > 50 << 20 and size > MOST_RATIO * max(1, i.compress_size):
                raise Wrong(f"{member} unpacks into far more than an export would")
            return self.zip.read(i)
        if self.tar:
            return self.tar.extractfile(member).read()
        return (self.at / member if self.at.is_dir() else self.at).read_bytes()

    def close(self):
        for a in (self.zip, self.tar):
            if a:
                a.close()


def said_size(n):
    for unit in ("bytes", "KB", "MB"):
        if n < 1000:
            return f"{n:.0f} {unit}"
        n /= 1000
    return f"{n:.1f} GB"


READ = (".json", ".ndjson", ".jsonl", ".js", ".csv", ".txt")


# ------------------------------------------------------------ reading

def loaded(raw, name):
    """What a file holds: JSON, a line each, X's scripts, or a table."""
    text = raw.decode("utf-8-sig", errors="replace")
    low = name.lower()
    if low.endswith(".txt"):  # a list that somebody wrote: a name in each line
        return [l.strip() for l in text.splitlines() if l.strip()]
    if low.endswith(".csv"):
        head = text[:4000]
        cut = max(",;\t", key=head.count)
        return [dict(r) for r in csv.DictReader(io.StringIO(text), delimiter=cut)]
    if low.endswith(".js"):  # window.YTD.tweets.part0 = [ … ]
        text = re.sub(r"^\s*window\.[\w.]+\s*=\s*", "", text, count=1).rstrip().rstrip(";")
    try:
        return json.loads(text)
    except json.JSONDecodeError:
        lines = [l for l in text.splitlines() if l.strip()]
        try:
            return [json.loads(l) for l in lines]
        except json.JSONDecodeError as e:
            raise Wrong(f"isn't whole: {e}") from None


def mended(v):
    """Meta writes é as two wrong letters: put right, all the way down."""
    if isinstance(v, str):
        try:
            return v.encode("latin-1").decode("utf-8")
        except (UnicodeEncodeError, UnicodeDecodeError):
            return v
    if isinstance(v, list):
        return [mended(x) for x in v]
    if isinstance(v, dict):
        return {mended(k): mended(x) for k, x in v.items()}
    return v


def flat(r):
    """Meta's records, whose names are values: label_values, string_map_data."""
    if not isinstance(r, dict):
        return {"value": r}
    out = {k: v for k, v in r.items() if k not in ("label_values", "string_map_data", "string_list_data", "media_list_data")}
    for x in r.get("label_values") or []:
        if isinstance(x, dict) and x.get("label"):
            out[x["label"]] = x.get("value", x.get("timestamp_value", x.get("vec", x.get("dict"))))
    for k, x in (r.get("string_map_data") or {}).items():
        if isinstance(x, dict):
            out[k] = x.get("value") or x.get("timestamp") or x.get("href")
    for x in r.get("string_list_data") or []:
        if isinstance(x, dict):
            out |= {k: v for k, v in x.items() if v not in ("", None)}
    return out


def records(v):
    """The records of a file: its list, or the one list in it."""
    if isinstance(v, dict):
        lists = [x for x in v.values() if isinstance(x, list) and x]
        v = lists[0] if len(lists) == 1 and len(v) <= 3 else [v]
    return [x if isinstance(x, dict) else {"value": x} for x in v] if isinstance(v, list) else [{"value": v}]


# ------------------------------------------------------------ when

#: names a time has, the likeliest first
TIMES = ("ts", "time", "timestamp_ms", "timestamp", "timestampMs", "time_usec", "create_time", "created_at", "createdAt", "endTime",
         "searchTime", "date", "Date", "Time", "Start Time", "creation_timestamp", "lastModified", "Timestamp")


def moment(v):
    """A time as services write it, in UTC. One without a zone is taken as UTC."""
    if isinstance(v, bool) or v in (None, ""):
        return None
    if isinstance(v, (int, float)) or isinstance(v, str) and re.fullmatch(r"\d{9,17}(\.\d+)?", v):
        n = float(v)
        for size in (1, 1e3, 1e6):  # seconds, thousandths, millionths
            if 6.3e8 <= n / size <= 4.1e9:  # 1990 to 2099
                return datetime.fromtimestamp(n / size, UTC)
        return None
    if not isinstance(v, str):
        return None
    s = re.sub(r"\s*(UTC|Z)\b.*$", "+00:00", v.strip())
    for how in (None, "%a %b %d %H:%M:%S %z %Y", "%Y-%m-%d %H:%M", "%d/%m/%Y", "%b %d, %Y"):
        try:
            t = datetime.fromisoformat(s) if how is None else datetime.strptime(v.strip(), how)
            return (t if t.tzinfo else t.replace(tzinfo=UTC)).astimezone(UTC)
        except ValueError:
            pass
    return None


def local(t, zone):
    """As the clock on the wall had it, to the second."""
    return t.astimezone(zone).isoformat(timespec="seconds") if t else None


def around(folder):
    """What lies in the folder of exports."""
    kinds = (".zip", ".tgz", ".tar.gz", ".tar", *READ)
    return sorted(p for p in folder.glob("*") if not p.name.startswith((".", "Put your exports")) and (p.is_dir() or p.name.lower().endswith(kinds)))
