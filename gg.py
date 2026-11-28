"""Count "gg" and other chat stats per person in a DiscordChatExporter JSON export
and write an interactive chart page, index.html.

Usage: python gg.py export.json 2026
"""
import json
import re
import sys
from datetime import date, timedelta
from collections import Counter, defaultdict
from pathlib import Path

import stats

# A run of 2+ g's counts one per pair, rounded up (gggg = 2, ggggg = 3), capped at MAX_PER_RUN
GG = re.compile(r"\bg{2,}\b", re.IGNORECASE)
MAX_PER_RUN = 20
MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"]


def count(messages):
    totals = Counter()
    monthly = defaultdict(lambda: [0] * 12)
    daily = defaultdict(Counter)
    names = {}
    lone_g_by = None  # author of the previous message if it was an unpaired lone "g"
    for m in messages:
        author = m["author"]
        lone_g = m["content"].strip().lower() == "g"
        # "g" then "g" as back-to-back messages from the same person counts as one gg
        split_gg = lone_g and lone_g_by == author["id"]
        lone_g_by = author["id"] if lone_g and not split_gg else None
        if author["isBot"]:
            continue
        names[author["id"]] = author.get("nickname") or author["name"]
        n = sum(min((len(run) + 1) // 2, MAX_PER_RUN) for run in GG.findall(m["content"])) + split_gg
        totals[author["id"]] += n  # += 0 still registers people who never say gg
        monthly[author["id"]][int(m["timestamp"][5:7]) - 1] += n
        daily[author["id"]][m["timestamp"][:10]] += n
    last_day = date.fromisoformat(messages[-1]["timestamp"][:10])
    return totals, monthly, daily, names, last_day


def build_data(totals, monthly, daily, names, last_day, year):
    ranked = [uid for uid, _ in totals.most_common()]
    if not any(totals.values()):
        raise SystemExit("No 'gg' found in this export.")
    first_day = date(int(year), 1, 1)
    days = [(first_day + timedelta(i)).isoformat() for i in range((last_day - first_day).days + 1)]
    series = [{"name": names[uid], "months": monthly[uid], "days": [daily[uid][d] for d in days]} for uid in ranked]
    return {
        "year": year,
        "people": [{"name": names[uid], "total": totals[uid]} for uid in ranked],
        "series": series,
        "months": MONTHS,
        "days": days,
    }


def main():
    export_path, year = Path(sys.argv[1]), sys.argv[2]
    export = json.loads(export_path.read_text(encoding="utf-8"))
    messages = export["messages"]
    totals, monthly, daily, names, last_day = count(messages)
    data = build_data(totals, monthly, daily, names, last_day, year)
    data |= {
        "yap": stats.yap(messages, names),
        "words": stats.top_words(messages, names),
        "stopwords": sorted(stats.STOPWORDS),
        "emoji": stats.emojis(messages, names),
        "gifs": stats.gifs(messages, names),
        "wordle": stats.wordle(messages, names),
        "sheSoBad": stats.phrase(messages, names, stats.SHE_SO_BAD, only=stats.ENVY_ID),
        "hop": stats.phrase(messages, names, stats.HOP),
    }

    template = (Path(__file__).parent / "template.html").read_text(encoding="utf-8")
    out = Path(__file__).parent / "index.html"
    out.write_text(template.replace("/*DATA*/null", json.dumps(data)), encoding="utf-8")

    for p in data["people"]:
        print(f"{p['total']:>6}  {p['name']}")
    print(f"Wrote {out}")


if __name__ == "__main__":
    main()
