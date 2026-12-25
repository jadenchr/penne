"""
Writes the caption for a day, in the style of Days 1 to 5. Every number comes from the real follower count.

  python3 autopost/captions.py --day 6 --from 13 --to 15 --names "mia"     # just prints it

To change the wording, edit the lists below. {day} {new} {before} {total} {next} {left} are filled in, and so are
{where} ("plate" or "bowl") and {on} ("on the plate" or "in the bowl").
Keep "Day {day}." at the start: that's how the autopilot recognises which days are already on Instagram.
"""

from __future__ import annotations

import argparse

GOAL = 1_000_000_000

OPENERS = [
    "Day {day}. Follow, comment your name, and it goes on your penne 🍝",
    "Day {day}. Follow me and you're penne number {next} 🍝",
    "Day {day}. Send this to the friend who should be penne number {next} 🍝",
    "Day {day}. Comment the name you want on your penne, then follow 🍝",
    "Day {day}. Penne number {next} isn't taken yet. Follow and it's yours 🍝",
]
ONE_NEW = [
    "One new follower, so one more penne pasta {on}. That's {total}.",
    "Just 1 of you followed since the last one, so just 1 penne pasta fell. {total} {on}.",
    "1 new follower, 1 new penne pasta, 1 small clink. We're at {total}.",
    "Somebody followed, so I dropped another penne pasta. {total} now.",
]
MORE_NEW = [
    "{new} more of you followed, so {new} more penne pasta hit the {where}. That's {total}.",
    "{new} new followers since the last one, so {new} penne pasta, one after another. {total} {on} now.",
    "I counted {new} new followers and dropped {new} new penne pasta. We're at {total}.",
    "{new} of you showed up, so the {where} got {new} more penne pasta. {total} now.",
]
STILL_OPENERS = [
    "Day {day}. Nobody new this time. Follow and you're penne number {next} 🍝",
    "Day {day}. Follow me and you're penne number {next}. The spot's still free 🍝",
]
STILL = [
    "No new followers since the last one, so no new penne pasta. Still {total}. I don't add any unless someone follows. Those are the rules.",
    "The {where} hasn't changed. Still {total} penne pasta, because it's still {total} followers.",
    "Still {total} followers, so still {total} penne pasta. Fair's fair.",
]
# The one day the plate is tipped into the bowl
MOVED = "The plate ran out of room, so I tipped all {before} penne pasta into a bigger bowl. Then {new} more fell in, one for every new follower. That's {total}."
MOVED_STILL = "The plate ran out of room, so I tipped all {total} penne pasta into a bigger bowl. Nobody new, so it's still {total}."
GOALS = [
    "Still going for one billion. {left} to go.",
    "{left} to go until one billion. I'm not in a hurry.",
    "The goal's one billion, so that leaves {left}.",
]
HONEST = [
    "It's a 3D animation, but the count's exact. Pause it and check.",
    "The penne are 3D animated. The number's real: one for every follower, no extras.",
    "It's all 3D animation, so nobody has to eat these. The count's still exact.",
    "Yes, it's a 3D animation. Yes, I still count every one.",
    "It's a 3D animation, so I won't run out. The count's exact either way.",
]
# In a deep pile some penne are covered by others, so this one is only true for the plate.
PLATE_ONLY, BOWL_INSTEAD = HONEST[0], "It's a 3D animation, but the count's exact: one penne for every follower."
TAGS = "#penne #pasta #3danimation #satisfying"


def join(names: list[str]) -> str:
    return names[0] if len(names) == 1 else f"{', '.join(names[:-1])} and {names[-1]}"


def write(day: int, before: int, total: int, names: list[str] = (), container: str = "plate", move: bool = False) -> str:
    new = total - before
    facts = {"day": day, "new": f"{new:,}", "before": f"{before:,}", "total": f"{total:,}", "next": f"{total + 1:,}",
             "left": f"{GOAL - total:,}", "where": container, "on": "in the bowl" if container == "bowl" else "on the plate"}
    pick = lambda options: options[day % len(options)].format(**facts)   # the lists differ in length, so days rarely match
    names = [n for n in names if n]
    if move:
        parts = [pick(OPENERS), pick([MOVED if new else MOVED_STILL])]
    elif new == 0:
        parts = [pick(STILL_OPENERS), pick(STILL)]
    else:
        parts = [pick(OPENERS), pick(ONE_NEW if new == 1 else MORE_NEW)]
    if names:
        parts.append(f"The one with the name tag is {names[0]}'s." if len(names) == 1 else f"The name tags are for {join(names)}.")
    honest = pick([BOWL_INSTEAD if line == PLATE_ONLY and container == "bowl" else line for line in HONEST])
    return "\n\n".join([*parts, pick(GOALS), honest, "See you tomorrow.", TAGS]) + "\n"


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Print the caption for a day.")
    parser.add_argument("--day", type=int, required=True)
    parser.add_argument("--from", dest="before", type=int, required=True)
    parser.add_argument("--to", dest="total", type=int, required=True)
    parser.add_argument("--names", default="")
    parser.add_argument("--container", choices=["plate", "bowl"], default="plate")
    parser.add_argument("--move", action="store_true", help="the day the plate is tipped into the bowl")
    a = parser.parse_args()
    print(write(a.day, a.before, a.total, [n.strip() for n in a.names.split(",")],
                "bowl" if a.move else a.container, a.move), end="")
