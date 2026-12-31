"""Which numbers a text may have in it: those that the book knows."""
import re


def near(a, b, places):
    """The same, to so many decimals; without any said, to the last bit that counts."""
    return abs(a - b) <= (max(1e-9 * max(abs(a), abs(b)), 1e-9) if places is None else .5000001 * 10 ** -places)


NUMBER = re.compile(r"\d+(?:[.,:'’ \u202f\u00a0-]\d+)*")


def meant(s):
    """What a number in a text can mean: 1,234 is 1234, or 1.234 in another language."""
    s = re.sub(r"['’ \u202f\u00a0]", "", s)
    out = set()
    for a, b in ((",", "."), (".", ",")):
        t = s.replace(a, "").replace(b, ".")
        if re.fullmatch(r"\d+(\.\d+)?", t):
            out.add(float(t))
    return out


def foreign(text, known, words):
    """The numbers in `text` that come from nowhere: not in `known` (numbers, also
    rounded to fewer places) and not written in one of `words`."""
    held = " \n ".join(words)
    out = []
    for m in NUMBER.finditer(text):
        s = m[0]
        if re.search(rf"(?<!\d){re.escape(s)}(?!\d)", held):
            continue
        if any(near(k, n, 0 if n.is_integer() else len(repr(n).split(".")[1])) for n in meant(s) for k in known):
            continue
        # a day or a span: each part of it for itself
        bits = re.findall(r"\d+", s)
        if len(bits) > 1 and not meant(s) and all(re.search(rf"(?<!\d)0*{int(b)}(?!\d)", held) or any(near(k, int(b), 0) for k in known) for b in bits):
            continue
        out.append(s)
    return out
