"""Chat stats beyond gg. Each public function takes the export's messages and the
id -> display name map, and returns plain data for the page."""
import re
from collections import Counter, defaultdict
from datetime import date, timedelta
from urllib.parse import urlparse

import bigemoji

CHAT_TYPES = {"Default", "Reply"}  # skips calls, pins, renames and other system messages
ENVY_ID = "691001513455124490"

# "she so bad", "shes so baddd", "she's sooo bad", "she is so bad", "she bad", "shesobad"...
SHE_SO_BAD = re.compile(r"s+h+e*['’]?s*\s*(?:i+s+\s*)?(?:s+o+\s*)?b+a+d+", re.IGNORECASE)
# hop, hopp, hopping, hopped, "Hop?", "lets hop"; not hope/hoping/shop/chop/whopper
HOP = re.compile(r"(?<![scw])h+o+p+(?!e|in)", re.IGNORECASE)

WORD = re.compile(r"[a-z][a-z']*")
NOT_WORDS = re.compile(r"https?://\S+|<[^>]*>|:\w+:")
STOPWORDS = set("""
a about above after again all also am an and any are as at be because been before being below
between both but by can could did do does doing don't down during each few for from further had
has have having he her here hers herself him himself his how i i'm i've i'll i'd if in into is
it it's its itself just let's me more most my myself no nor not now of off on once only or other
our ours ourselves out over own same she she's should so some such than that that's the their
theirs them themselves then there there's these they they're this those through to too under
until up very was we we're were what what's when where which while who whom why will with would
you you're you've your yours yourself yourselves im ive ill id dont its thats theres whats youre
didnt doesnt isnt wasnt cant wont gonna wanna u ur r s t m re ve ll d
""".split())

GIF_HOSTS = ("tenor.com", "giphy.com", "klipy.com")


def chat_messages(messages):
    return [m for m in messages if not m["author"]["isBot"] and m["type"] in CHAT_TYPES]


def ranked(counter, names):
    """Everyone in names, highest count first."""
    return sorted(({"name": names[uid], "value": counter[uid]} for uid in names), key=lambda r: -r["value"])


def monthly_by_person(hits, names):
    """hits: iterable of (author id, timestamp, count) -> {name: [12 monthly counts]}."""
    months = defaultdict(lambda: [0] * 12)
    for uid, timestamp, n in hits:
        months[uid][int(timestamp[5:7]) - 1] += n
    return {names[uid]: months[uid] for uid in names}


def yap(messages, names):
    msgs, chars, words = Counter(), Counter(), Counter()
    for m in chat_messages(messages):
        uid = m["author"]["id"]
        msgs[uid] += 1
        chars[uid] += len(m["content"])
        words[uid] += len(m["content"].split())
    return {
        "messages": ranked(msgs, names),
        "characters": ranked(chars, names),
        "words": ranked(words, names),
        "avgChars": sorted(({"name": names[u], "value": round(chars[u] / msgs[u], 1) if msgs[u] else 0}
                            for u in names), key=lambda r: -r["value"]),
        "monthly": monthly_by_person(((m["author"]["id"], m["timestamp"], 1)
                                      for m in chat_messages(messages)), names),
    }


def top_words(messages, names, limit=30):
    overall, per_person = Counter(), defaultdict(Counter)
    for m in chat_messages(messages):
        text = NOT_WORDS.sub(" ", m["content"].lower().replace("’", "'"))
        for w in WORD.findall(text):
            w = w.strip("'")
            if len(w) > 1 and w not in STOPWORDS:
                overall[w] += 1
                per_person[m["author"]["id"]][w] += 1
    pack = lambda c: [{"word": w, "count": n} for w, n in c.most_common(limit)]
    # a list, not a dict: JS would put number-like names such as "173" first
    return [{"name": "Everyone", "words": pack(overall)}] + [{"name": names[u], "words": pack(per_person[u])} for u in names]


def emoji_occurrences(message):
    """(key, label, image url) for every emoji use in the message text, repeats included."""
    for e in message["inlineEmojis"]:
        if e["id"]:  # custom server emoji, written as <:name:id> in the raw text
            n = message["content"].count(f":{e['id']}>")
            yield from [(e["id"], f":{e['name']}:", e["imageUrl"])] * n
        else:
            yield from [(e["name"], e["name"], None)] * message["content"].count(e["name"])


def emojis(messages, names):
    big = bigemoji.detect(messages)
    small_by, big_by, top_small, top_big = Counter(), Counter(), Counter(), Counter()
    labels = {}
    for m in chat_messages(messages):
        uid = m["author"]["id"]
        for key, label, image in emoji_occurrences(m):
            small_by[uid] += 1
            top_small[key] += 1
            labels[key] = (label, image)
        for a in m["attachments"]:
            digest = big.get(a["id"])
            if digest:
                big_by[uid] += 1
                top_big[digest] += 1
    return {
        "people": sorted(({"name": names[u], "small": small_by[u], "big": big_by[u]} for u in names),
                         key=lambda r: -(r["small"] + r["big"])),
        "top": [{"label": labels[k][0], "image": labels[k][1], "count": n} for k, n in top_small.most_common(24)],
        "topBig": [{"image": f"assets/emoji/{h}.png", "count": n} for h, n in top_big.most_common(12)],
    }


def gif_urls(message):
    for e in message["embeds"]:
        url = e.get("url") or ""
        host = urlparse(url).netloc
        if host.endswith(GIF_HOSTS) or urlparse(url).path.lower().endswith(".gif"):
            thumb = (e.get("thumbnail") or {}).get("canonicalUrl") or (e.get("thumbnail") or {}).get("url")
            yield url, thumb
    for a in message["attachments"]:
        if a["fileName"].lower().endswith(".gif"):
            yield a["fileName"], None


def gifs(messages, names):
    by, top, thumbs = Counter(), Counter(), {}
    hits = []
    for m in chat_messages(messages):
        found = list(gif_urls(m))
        by[m["author"]["id"]] += len(found)
        hits.append((m["author"]["id"], m["timestamp"], len(found)))
        for url, thumb in found:
            if thumb:
                top[url] += 1
                thumbs[url] = thumb
    return {
        "people": ranked(by, names),
        "monthly": monthly_by_person(hits, names),
        "top": [{"url": u, "thumb": thumbs[u], "count": n} for u, n in top.most_common(8)],
    }


def phrase(messages, names, pattern, only=None):
    """Count every match of pattern, inside words too. only: restrict to one author id."""
    by, variants, hits = Counter(), Counter(), []
    for m in chat_messages(messages):
        uid = m["author"]["id"]
        if only and uid != only:
            continue
        found = [x.lower() for x in pattern.findall(m["content"])]
        by[uid] += len(found)
        variants.update(re.sub(r"\s+", " ", f) for f in found)
        hits.append((uid, m["timestamp"], len(found)))
    people = {only: names[only]} if only else names
    return {
        "people": ranked(by, people),
        "monthly": monthly_by_person(hits, people),
        "variants": [{"text": v, "count": n} for v, n in variants.most_common(15)],
    }


WORDLE_REPORT = re.compile(r"Your group is on a (\d+) day streak")
WORDLE_LINE = re.compile(r"^(👑\s*)?([1-6X])/6:(.*)$", re.MULTILINE)
WORDLE_PLAYER = re.compile(r"<@(\d+)>|@(.+?)(?=\s*(?:<@|\s@|$))")


def wordle(messages, names):
    by_name = {name.lower(): uid for uid, name in names.items()}
    reports = {}  # streak number -> message; the bot sometimes posts the same day twice
    for m in messages:
        found = WORDLE_REPORT.search(m["content"]) if m["author"]["isBot"] else None
        if found:
            reports[int(found.group(1))] = m
    dist = defaultdict(lambda: Counter())
    crowns = Counter()
    for m in reports.values():
        for crown, score, players in WORDLE_LINE.findall(m["content"]):
            for mention_id, plain_name in WORDLE_PLAYER.findall(players):
                uid = mention_id or by_name[plain_name.strip().lower()]
                if uid not in names:
                    continue
                dist[uid][score] += 1
                crowns[uid] += bool(crown)
    rows = []
    for uid in names:
        d = dist[uid]
        played = sum(d.values())
        solved = played - d["X"]
        guesses = sum(int(k) * v for k, v in d.items() if k != "X")
        rows.append({
            "name": names[uid], "played": played, "solved": solved, "fails": d["X"], "crowns": crowns[uid],
            "avg": round(guesses / solved, 2) if solved else None,
            "dist": [d[k] for k in ["1", "2", "3", "4", "5", "6", "X"]],
        })
    streak = max(reports) if reports else 0
    return {"days": len(reports), "streak": streak, "people": sorted(rows, key=lambda r: -r["played"])}
