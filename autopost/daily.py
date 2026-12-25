#!/usr/bin/env python3
"""
Every Penne Counts autopilot: makes the day's Reel from the real follower count and posts it.

  python3 autopost/daily.py status              where things stand (changes nothing)
  python3 autopost/daily.py run                 the daily job: make today's Reel, and post it once switched on
  python3 autopost/daily.py approve             post the Reel that's waiting for your OK, and switch the autopilot on
  python3 autopost/daily.py pause               switch it off again: Reels are still made, but wait for your OK
  python3 autopost/daily.py names               names people asked for in comments, waiting for your OK
  python3 autopost/daily.py names --ok n3,n5    put these on the next new penne
  python3 autopost/daily.py names --no n4       skip these
  python3 autopost/daily.py names --add "Mia"   add one yourself

It starts in test mode: nothing is posted until you run approve. Safe to run twice: Instagram itself is asked which
days are already up, and the hosting refuses the same day twice or two posts within 8 hours.

The GitHub backup (.github/workflows/backup.yml) uses the plan, make and finish commands. What's been posted, where
the penne lie and which names are next is kept in the private hosting storage, so both always continue from the same penne.
"""

from __future__ import annotations

import argparse
import contextlib
import datetime as dt
import json
import os
import re
import subprocess
import sys
import time
import unicodedata
import urllib.error
import urllib.request
from pathlib import Path

import captions

if sys.version_info < (3, 10):
    sys.exit("STOPPED: this needs Python 3.10 or newer, and macOS's own python3 is older. "
             "Run it with: /usr/local/bin/python3 autopost/daily.py ...")

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
POSTS, SCENES, PROPS = ROOT / "posts", ROOT / "brand" / "3d", ROOT / "reels" / "props"
MAKE = os.environ.get("PENNE_MAKE", str(ROOT / "tools" / "make_day_video.py"))
BACKUP_REPO, BACKUP_FILE = "jadenchr/penne", "backup.yml"

PLATE_HOLDS = 30          # tested: above about 30 they keep sliding off. The first day with more, the plate is tipped into the bowl
MAX_PENNE = 400           # tested: how many stay in the bowl. More needs a bigger container in blender_penne.py
MAX_NAMES = 8             # how many name tags stay readable in one video
NAMES_FROM_DAY = 5        # the first Reel that asked for names
HOURS_BETWEEN = 8         # the hosting enforces this too
BACKUP_AFTER_HOURS = 25   # GitHub steps in only when the Mac has clearly missed a day
CLAIM_HOURS = 4           # how long "I'm making it" counts, in case a machine dies half way


class Problem(Exception):
    """Something the owner should hear about, in plain words."""


# ------------------------------------------------------------------ talking to our hosting

def site() -> str:
    file = HERE / ".site-url"
    found = os.environ.get("PENNE_SITE") or (file.read_text().strip() if file.exists() else "")
    if not found:
        raise Problem("The hosting isn't set up yet. Run: bash autopost/setup.sh")
    return found.rstrip("/")


def password() -> str:
    file = Path.home() / ".penne-admin-token"
    found = os.environ.get("PENNE_ADMIN_TOKEN") or (file.read_text() if file.exists() else "")
    if not found.strip():
        raise Problem("The hosting isn't set up yet. Run: bash autopost/setup.sh")
    return found.strip()


def call(method: str, path: str, body: bytes | dict | None = None) -> dict:
    data = json.dumps(body, separators=(",", ":")).encode() if isinstance(body, dict) else body
    request = urllib.request.Request(site() + path, data=data, method=method, headers={
        "authorization": f"Bearer {password()}", "user-agent": "penne-autopilot",
        "content-type": "application/json" if isinstance(body, dict) else "application/octet-stream"})
    try:
        with urllib.request.urlopen(request, timeout=120) as answer:
            return json.loads(answer.read() or b"{}")
    except urllib.error.HTTPError as err:
        try:
            why = json.loads(err.read()).get("error")
        except ValueError:
            why = None
        raise Problem(why or f"the hosting answered HTTP {err.code}") from None
    except OSError as err:
        raise Problem(f"couldn't reach the hosting ({err}). Is this machine online?") from None


def instagram(**body) -> dict:
    return call("POST", "/admin/ig", body)


def load_state() -> dict:
    return call("GET", "/admin/state")


def save_state(state: dict) -> None:
    call("PUT", "/admin/state", state)


# ------------------------------------------------------------------ small helpers

def now() -> dt.datetime:
    return dt.datetime.now(dt.timezone.utc)


def stamp() -> str:
    return now().isoformat(timespec="seconds")


def hours_since(when: str) -> float:
    when = re.sub(r"([+-]\d\d)(\d\d)$", r"\1:\2", when.replace("Z", "+00:00"))    # Instagram writes +0000
    return (now() - dt.datetime.fromisoformat(when)).total_seconds() / 3600


def tag(day: int) -> str:
    return f"day-{day:03d}"


def read_json(path: Path):
    return json.loads(path.read_text()) if path.exists() else None


def container_of(poses) -> str:
    """Resting positions are a plain list for the plate, and {"container": "bowl", "penne": [...]} after that."""
    return poses["container"] if isinstance(poses, dict) else "plate"


def penne_in(poses) -> list:
    return poses["penne"] if isinstance(poses, dict) else poses


@contextlib.contextmanager
def only_one():
    """Stops two runs on this computer from working on the same Reel."""
    import fcntl
    with open(HERE / ".lock", "w") as fh:
        try:
            fcntl.flock(fh, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError:
            raise Problem("Another run is still working on today's Reel on this Mac.") from None
        yield


# ------------------------------------------------------------------ what's next?

def catch_up(state: dict, posts: list[dict]) -> bool:
    """Make the memory match Instagram, which also covers Reels posted by hand. Returns True if it changed."""
    shown = [p for p in posts if p["day"]]
    if not shown:
        raise Problem("I can't see any post on Instagram whose caption starts with \"Day\" and a number.")
    newest = max(shown, key=lambda p: p["day"])
    if state.get("last") and state["last"]["day"] >= newest["day"]:
        return False
    day, sent = newest["day"], state.get("sending") or {}
    if sent.get("day") == day:                      # our own post; the run stopped before noting it
        followers, poses, still, ledger = sent["followers"], sent["poses"], sent["still"], sent["ledger"]
        state["names"] = [n for n in state.get("names", []) if n["name"] not in ledger.values()]
    else:                                           # posted by hand
        props, poses = read_json(PROPS / f"{tag(day)}.json"), read_json(SCENES / f"{tag(day)}-poses.json")
        if not props or not poses:
            raise Problem(f"Day {day} is on Instagram, but its files aren't here, so I don't know where its penne lie.")
        followers, still, ledger = props["followers"], props["followers"] == props["previousFollowers"], {}
    if len(penne_in(poses)) != followers:
        raise Problem(f"Day {day} showed {followers} penne, but I have positions for {len(penne_in(poses))}.")
    state.update(last={"day": day, "followers": followers, "still": still, "at": newest["at"], "link": newest["permalink"]},
                 poses=poses, sending=None, waiting=None)
    state["ledger"] = {**state.get("ledger", {}), **ledger}
    return True


def decide(state: dict, me: dict, posts: list[dict], by: str) -> dict | str:
    """The plan for the next Reel, or a sentence saying why there's nothing to do."""
    last, count = state["last"], me["followers"]
    since = hours_since(posts[0]["at"])
    claim = state.get("making") or {}
    if claim.get("by") not in (None, by) and hours_since(claim["at"]) < CLAIM_HOURS:
        return f"{claim['by']} is already making Day {claim['day']}."
    if since < HOURS_BETWEEN:
        return f"The last post went up {since:.0f} hours ago, so nothing more for now."
    if by == "GitHub" and not state.get("live"):
        return "The autopilot is in test mode, so the backup stays out of it."
    if by == "GitHub" and since < BACKUP_AFTER_HOURS:
        return f"The last post went up {since:.0f} hours ago, so the Mac is on schedule."
    container = container_of(state["poses"])
    if count < last["followers"]:
        return (f"You have {count} followers, but the {container} already shows {last['followers']} penne, and a Reel with the "
                f"wrong count wouldn't be true. The next one comes when you're back at {last['followers']} or more.")
    new = count - last["followers"]
    if not new and last["still"]:
        return f"Still {count} followers, and the last Reel already said so. The next one comes with your next follower."
    if count > MAX_PENNE:
        raise Problem(f"You have {count} followers, and the bowl holds about {MAX_PENNE} penne. It's time for a bigger container.")
    names = [n["name"] for n in state.get("names", [])][:min(new, MAX_NAMES)]
    plan = {"day": last["day"] + 1, "before": last["followers"], "total": count, "names": names, "posts": me["posts"]}
    if container == "bowl":
        plan["container"] = "bowl"
    elif count > PLATE_HOLDS:
        plan.update(container="bowl", move=True)       # today the plate is tipped into the bowl first
    return plan


def look(by: str) -> tuple[dict, dict, list[dict], dict | str]:
    me, posts = instagram(whoami=True), instagram(recent=True)["posts"]
    state = load_state()
    if catch_up(state, posts):
        save_state(state)
    return state, me, posts, decide(state, me, posts, by)


def describe(plan: dict) -> str:
    new = plan["total"] - plan["before"]
    named = f", named {captions.join(plan['names'])}" if plan["names"] else ""
    moving = ", and the plate gets tipped into the bowl" if plan.get("move") else ""
    return f"Day {plan['day']}: {plan['before']} → {plan['total']} followers, {new or 'no'} new penne{named}{moving}"


# ------------------------------------------------------------------ making it

def put_poses(state: dict, folder: Path = SCENES) -> None:
    """Where the penne lay in the last posted Reel, so the new ones land among them."""
    folder.mkdir(parents=True, exist_ok=True)
    file = folder / f"{tag(state['last']['day'])}-poses.json"
    if read_json(file) != state["poses"]:
        file.write_text(json.dumps(state["poses"]))


def make(plan: dict, extra: list[str] = ()) -> None:
    command = [sys.executable, MAKE, "--day", plan["day"], "--from", plan["before"], "--to", plan["total"],
               "--posts", plan["posts"], *extra]
    if plan["names"]:
        command += ["--names", ",".join(plan["names"])]
    if plan.get("move"):
        command.append("--move")
    if sys.platform == "darwin":
        command = ["caffeinate", "-i", *command]    # keep the Mac awake while it renders
    if subprocess.run([str(c) for c in command], cwd=ROOT).returncode:
        raise Problem(f"Day {plan['day']}'s video couldn't be made; the reason is above. Nothing was posted. "
                      "Running it again carries on from the frames that are done.")
    file = POSTS / f"{tag(plan['day'])}-caption.txt"
    written = file.read_text() if file.exists() else ""
    # A caption written or edited by hand is kept while its numbers are still right.
    fits = (written.startswith(f"Day {plan['day']}.") and re.search(rf"\b{plan['total']:,}\b", written)
            and all(n in written for n in plan["names"]))
    if not fits:
        if written:
            file.with_name(f"{tag(plan['day'])}-caption-old.txt").write_text(written)
        file.write_text(captions.write(plan["day"], plan["before"], plan["total"], plan["names"],
                                       plan.get("container", "plate"), plan.get("move", False)))


# ------------------------------------------------------------------ posting it

def finish(plan: dict, poses: list | dict, by: str) -> str:
    """Upload and post a finished Reel, then remember it. Returns its link."""
    from PIL import Image
    day, name = plan["day"], tag(plan["day"])
    video, cover, caption = POSTS / f"{name}.mp4", POSTS / f"{name}-cover.png", (POSTS / f"{name}-caption.txt").read_text().strip()
    if len(penne_in(poses)) != plan["total"]:
        raise Problem(f"The {container_of(poses)} has {len(penne_in(poses))} penne, but the count is {plan['total']}. Nothing was posted.")
    if container_of(poses) != plan.get("container", "plate"):
        raise Problem(f"The penne are in the {container_of(poses)}, but the plan was the {plan.get('container', 'plate')}. Nothing was posted.")
    if len(caption) > 2200:
        raise Problem("The caption is longer than Instagram allows. Nothing was posted.")
    jpg = POSTS / f"{name}-cover.jpg"
    Image.open(cover).convert("RGB").save(jpg, quality=92)        # Instagram only takes JPEG covers

    state = load_state()
    if catch_up(state, instagram(recent=True)["posts"]):
        save_state(state)
    if state["last"]["day"] >= day:
        raise Problem(f"Day {day} is already on Instagram, so it wasn't posted again.")
    # Everything needed to finish the bookkeeping, noted before posting in case this stops half way.
    # Names go on the last penne to fall, the same way make_day_video.py puts the tags on.
    ledger = {str(plan["total"] - len(plan["names"]) + i): n for i, n in enumerate(plan["names"], start=1)}
    state["sending"] = {"day": day, "followers": plan["total"], "still": plan["total"] == plan["before"],
                        "poses": poses, "ledger": ledger, "by": by, "at": stamp()}
    save_state(state)

    urls = [site() + call("PUT", f"/admin/media/{name}.{file.suffix[1:]}", file.read_bytes())["path"] for file in (video, jpg)]
    container = create({"media_type": "REELS", "video_url": urls[0], "cover_url": urls[1], "caption": caption, "share_to_feed": "true"})
    wait = float(os.environ.get("PENNE_POLL", "10"))
    for _ in range(90):
        status = instagram(method="GET", path=container, params={"fields": "status_code,status"})
        if status.get("status_code") == "FINISHED":
            break
        if status.get("status_code") in ("ERROR", "EXPIRED"):
            raise Problem(f"Instagram couldn't use the video: {status.get('status')}. Nothing was posted.")
        time.sleep(wait)
    else:
        raise Problem("Instagram was still processing the video after 15 minutes. Nothing was posted.")
    try:
        post = instagram(method="POST", path="me/media_publish", params={"creation_id": container})["id"]
        link = instagram(method="GET", path=post, params={"fields": "permalink"}).get("permalink", "")
    except Problem as err:
        raise Problem(f"{err}. Day {day} may or may not be up: check your profile. The next run checks Instagram "
                      "first, so it won't be posted twice.") from None

    state = load_state()
    state.update(last={"day": day, "followers": plan["total"], "still": plan["total"] == plan["before"], "at": stamp(), "link": link},
                 poses=poses, sending=None, waiting=None, making=None,
                 names=[n for n in state.get("names", []) if n["name"] not in plan["names"]],
                 ledger={**state.get("ledger", {}), **ledger})
    save_state(state)
    return link


def create(params: dict) -> str:
    """Hand the video to Instagram. Just after switching on, the hosting can take a minute to notice."""
    for attempt in range(5):
        try:
            return instagram(method="POST", path="me/media", params=params)["id"]
        except Problem as err:
            if "not switched on" not in str(err) or attempt == 4 or not load_state().get("live"):
                raise
            time.sleep(float(os.environ.get("PENNE_POLL", "20")))
    raise AssertionError


# ------------------------------------------------------------------ names from comments

NOT_NAMES = {"nice", "lol", "lmao", "wow", "cool", "love it", "love this", "first", "yes", "no", "ok", "okay", "done",
             "followed", "following", "follow me", "me", "penne", "pasta", "great", "amazing", "hi", "hello", "good", "haha"}


def suggest(text: str) -> str | None:
    """The name in a comment, or None. Strict, because anyone can write anything in a comment."""
    text = unicodedata.normalize("NFC", text).strip()
    if re.search(r"[@#/<>{}\\]|https?|www", text, re.I):
        return None
    said = re.search(r"(?:\bmy name(?:'s|’s| is)|\bname it|\bcall it|\bcall me|\bname\s*[:=])\s*(.+)$", text, re.I)
    text = said.group(1) if said else text
    text = re.sub(r"^[^\w]+|[^\w]+$", "", text)
    if not re.fullmatch(r"[^\W\d_][^\W_ ]*(?:[ .'’-][^\W_ ]+)?", text) or not 2 <= len(text) <= 14:
        return None
    return None if text.lower() in NOT_NAMES else text


def collect_names(state: dict, posts: list[dict]) -> int:
    """Read new comments on the newest Reels that asked for names. Returns how many had no clear name."""
    seen, unclear = set(state.get("seen", [])), 0
    pending, taken = state.setdefault("pending", {}), set(state.setdefault("named_users", []))
    taken |= {p["user"] for p in pending.values()} | {n.get("user") for n in state.get("names", [])}
    for post in [p for p in posts if (p["day"] or 0) >= NAMES_FROM_DAY][:3]:
        for c in instagram(comments=post["id"])["comments"]:
            if c["id"] in seen or c["username"] == "everypennecounts":
                continue
            seen.add(c["id"])
            name = suggest(c["text"])
            if not name:
                unclear += 1
            elif c["username"] not in taken:                      # one penne per follower
                state["counter"] = state.get("counter", 0) + 1
                pending[f"n{state['counter']}"] = {"name": name, "user": re.sub(r"[^\w.]", "", c["username"])[:30]}
                taken.add(c["username"])
    state["seen"] = sorted(seen)[-2000:]
    return unclear


def print_names(state: dict, unclear: int = 0) -> None:
    if state.get("names"):
        print("Going on the next new penne: " + ", ".join(n["name"] for n in state["names"]))
    if state.get("pending"):
        print("Names waiting for your OK:")
        for key, p in state["pending"].items():
            print(f"  {key}  {p['name']}  (comment by @{p['user']})")
    if unclear:
        print(f"{unclear} new comment(s) without a clear name: have a look on Instagram.")


# ------------------------------------------------------------------ the commands

def cmd_run(args) -> None:
    with only_one():
        keep_backup_on()
        state, me, posts, plan = look("Mac")
        try:
            unclear = collect_names(state, posts)
            save_state(state)
        except Problem as err:
            unclear = 0
            print(f"Couldn't read the comments ({err}); carrying on.")
        if isinstance(plan, str):
            print(plan)
            print_names(state, unclear)
            return
        print(describe(plan), flush=True)
        ready = state.get("waiting") or {}
        if not state.get("live") and {**ready, **plan} == ready and (POSTS / f"{tag(plan['day'])}.mp4").exists():
            print("It's already made and still WAITING FOR YOUR OK. To post it and switch the autopilot on: "
                  "python3 autopost/daily.py approve")
            print_names(state, unclear)
            return
        state["making"] = {"by": "Mac", "day": plan["day"], "at": stamp()}
        save_state(state)
        try:
            put_poses(state)
            make(plan)
            poses = read_json(SCENES / f"{tag(plan['day'])}-poses.json")
            state = load_state()
            if state.get("live"):
                print(f"POSTED Day {plan['day']}: {finish(plan, poses, 'Mac')}")
            else:
                state["waiting"] = {**plan, "at": stamp()}
                save_state(state)
                print(f"WAITING FOR YOUR OK: posts/{tag(plan['day'])}.mp4, with its cover and caption beside it. Nothing was "
                      "posted. To post it and switch the autopilot on: python3 autopost/daily.py approve")
        finally:
            with contextlib.suppress(Problem):
                state = load_state()
                state["making"] = None
                save_state(state)
        print_names(state, unclear)


def cmd_approve(args) -> None:
    with only_one():
        state, me, _, plan = look("Mac")
        waiting = state.get("waiting")
        if not waiting:
            raise Problem("No Reel is waiting. Make one first: python3 autopost/daily.py run")
        if isinstance(plan, str):
            raise Problem(plan)
        if me["followers"] != waiting["total"] and not args.anyway:
            raise Problem(f"This Reel shows {waiting['total']} penne, but you have {me['followers']} followers now. Nothing was posted. "
                          "Make it again with run, or add --anyway to post it as it is.")
        state["live"] = True
        save_state(state)
        print(f"POSTED Day {waiting['day']}: {finish(waiting, read_json(SCENES / (tag(waiting['day']) + '-poses.json')), 'Mac')}")
        print("The autopilot is on: from now on the daily run posts by itself. To stop it: python3 autopost/daily.py pause")


def cmd_pause(args) -> None:
    state = load_state()
    state["live"] = False
    save_state(state)
    print("Switched off. Nothing will be posted until you approve a Reel again.")


def cmd_status(args) -> None:
    me, posts, state = instagram(whoami=True), instagram(recent=True)["posts"], load_state()
    catch_up(state, posts)
    print(f"@{me['username']}: {me['followers']} followers. The autopilot is {'ON' if state.get('live') else 'in test mode'}.")
    print(f"Last Reel: Day {state['last']['day']}, {state['last']['followers']} penne, {state['last']['link']}")
    plan = decide(state, me, posts, "Mac")
    print("Next: " + (plan if isinstance(plan, str) else describe(plan)))
    if state.get("waiting"):
        print(f"Day {state['waiting']['day']} is made and waiting for your OK.")
    print_names(state)


def cmd_names(args) -> None:
    state = load_state()
    pick = lambda text: [k.strip() for k in text.split(",") if k.strip()]
    for key in pick(args.ok) + pick(args.no):
        if key not in state.get("pending", {}):
            raise Problem(f"There's no {key} waiting. Nothing was changed.")
    for key in pick(args.ok):
        chosen = state["pending"].pop(key)
        state.setdefault("names", []).append(chosen)
        state.setdefault("named_users", []).append(chosen["user"])
    for key in pick(args.no):
        del state["pending"][key]
    if args.add:
        if suggest(args.add) != args.add.strip():
            raise Problem("A name can be 2 to 14 letters, at most two words. Nothing was changed.")
        state.setdefault("names", []).append({"name": args.add.strip()})
    unclear = 0 if (args.ok or args.no or args.add) else collect_names(state, instagram(recent=True)["posts"])
    save_state(state)
    print_names(state, unclear)
    if not state.get("names") and not state.get("pending"):
        print("No names waiting.")


def keep_backup_on() -> None:
    """GitHub switches a repository's timers off after 60 quiet days. If that happened, switch it back on."""
    with contextlib.suppress(OSError, subprocess.TimeoutExpired):
        state = subprocess.run(["gh", "api", f"repos/{BACKUP_REPO}/actions/workflows/{BACKUP_FILE}", "--jq", ".state"],
                               capture_output=True, text=True, timeout=30)
        if state.stdout.strip() == "disabled_inactivity":
            subprocess.run(["gh", "workflow", "enable", BACKUP_FILE, "-R", BACKUP_REPO], capture_output=True, timeout=30)
            print("GitHub had switched the backup off after 60 quiet days; it's on again.")


# --- the three steps of the GitHub backup

def cmd_plan(args) -> None:
    state, _, _, plan = look("GitHub")
    if isinstance(plan, str):
        print(plan)
        return
    print(f"The Mac missed a day. {describe(plan)}")
    args.out.mkdir(parents=True, exist_ok=True)
    (args.out / "plan.json").write_text(json.dumps(plan))
    put_poses(state, args.out)
    state["making"] = {"by": "GitHub", "day": plan["day"], "at": stamp()}
    save_state(state)
    if os.environ.get("GITHUB_OUTPUT"):
        with open(os.environ["GITHUB_OUTPUT"], "a") as fh:
            fh.write(f"needed=true\nday={plan['day']}\nfrom={plan['before']}\nto={plan['total']}\n")


def cmd_make(args) -> None:
    extra = ["--footage", args.footage] + (["--tracks", args.tracks] if args.tracks else [])
    make(read_json(args.plan), extra)


def cmd_finish(args) -> None:
    plan = read_json(args.plan)
    print(f"POSTED Day {plan['day']}: {finish(plan, read_json(args.poses), 'GitHub')}")


def main() -> None:
    parser = argparse.ArgumentParser(description="Every Penne Counts autopilot.", epilog="See the top of this file for examples.")
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("status").set_defaults(go=cmd_status)
    commands.add_parser("run").set_defaults(go=cmd_run)
    approve = commands.add_parser("approve")
    approve.add_argument("--anyway", action="store_true", help="post it even though the follower count has changed since")
    approve.set_defaults(go=cmd_approve)
    commands.add_parser("pause").set_defaults(go=cmd_pause)
    names = commands.add_parser("names")
    for option in ("--ok", "--no", "--add"):
        names.add_argument(option, default="")
    names.set_defaults(go=cmd_names)
    plan = commands.add_parser("plan")
    plan.add_argument("--out", type=Path, default=Path("plan"))
    plan.set_defaults(go=cmd_plan)
    build = commands.add_parser("make")
    build.add_argument("--plan", type=Path, required=True)
    build.add_argument("--footage", type=Path, required=True)
    build.add_argument("--tracks", type=Path)
    build.set_defaults(go=cmd_make)
    end = commands.add_parser("finish")
    end.add_argument("--plan", type=Path, required=True)
    end.add_argument("--poses", type=Path, required=True)
    end.set_defaults(go=cmd_finish)
    args = parser.parse_args()
    try:
        args.go(args)
    except Problem as err:
        print(f"STOPPED: {err}", file=sys.stderr)
        raise SystemExit(1)


if __name__ == "__main__":
    main()
