"""execwatch --feed FILE: one line {"name": …} per program start that is not noise, whatever the filter or --all,
never arguments, path or user. The noise rules from the config file apply. The file stays at or under 1 MB: when a
line would take it past, it is emptied first. A new FILE is readable only by you; an existing feed is appended to;
a non-empty FILE that is not a feed, or one that cannot be opened, stops execwatch before it starts (and before
sudo) and is left alone.
Run: python3 test_feed.py <execwatch> <python> <fixtures folder>   Exit 1 on any deviation."""
import json, os, subprocess, sys, tempfile

tool, py, fixdir = sys.argv[1], sys.argv[2], sys.argv[3]
events = os.path.join(fixdir, "events.jsonl")
FEED_MAX = 1024 * 1024
bad = 0


def check(name, ok, detail=""):
    global bad
    bad += not ok
    print(f"{'ok ' if ok else 'BAD'} {name} {detail}".rstrip())


def run(*args, tmp, config=None):
    env = {**os.environ, "EXECWATCH_CONFIG": config or os.path.join(tmp, "no-config"), "TZ": "Europe/Stockholm"}
    return subprocess.run([py, tool, *args], env=env, capture_output=True, text=True, stdin=subprocess.DEVNULL, timeout=30)


def names(path):
    return [json.loads(line)["name"] for line in open(path, encoding="ascii").read().splitlines()]


def expected(tmp, config=None, *extra):
    """The programs the plain output shows with no filter: the ones that are not noise, in order."""
    r = run("--file", events, "--plain", *extra, tmp=tmp, config=config)
    return [line.split(" › ")[1].split(" ")[0] if " › " in line else None for line in r.stdout.splitlines()]


with tempfile.TemporaryDirectory() as t:
    feed = os.path.join(t, "feed.jsonl")
    r = run("--file", events, "-f", "curl", "--feed", feed, tmp=t)
    want = expected(t)
    got = names(feed) if os.path.exists(feed) else []
    check("every program that is not noise, whatever the filter", r.returncode == 0 and got == want and len(got) > 3,
          f"rc={r.returncode}, got={got}, want={want}, err={r.stderr.strip()!r}")
    raw = open(feed, "rb").read() if os.path.exists(feed) else b""
    lines = raw.decode("ascii").splitlines()
    check("only the name, short ASCII lines", all(list(json.loads(x)) == ["name"] and len(x) < 60 for x in lines)
          and b"--" not in raw and b"/" not in raw and b" " not in raw, f"{raw[:200]!r}")
    check("the summary says where", feed in r.stderr, f"err={r.stderr.strip()!r}")
    mode = os.stat(feed).st_mode & 0o777 if os.path.exists(feed) else None
    check("a new file is readable only by you", mode == 0o600, f"mode={oct(mode) if mode is not None else None}")

    run("--file", events, "--all", "--feed", feed, tmp=t)
    check("--all does not add noise, an existing feed is appended to", names(feed) == want * 2, f"{names(feed)}")

    off = os.path.join(fixdir, "config-noise-off")
    feed2 = os.path.join(t, "feed2.jsonl")
    run("--file", events, "--feed", feed2, tmp=t, config=off)
    want_all = expected(t, off)
    check("the config file's noise rules apply", names(feed2) == want_all and len(want_all) > len(want),
          f"got={names(feed2)}, want={want_all}")

    # Just under the limit: the first new line would take it past, so the file starts over with the new lines.
    full = os.path.join(t, "full.jsonl")
    filler = b'{"name":"x"}\n'
    with open(full, "wb") as f:
        f.write(filler * ((FEED_MAX - 5) // len(filler)))
    run("--file", events, "--feed", full, tmp=t)
    check("past 1 MB the file is emptied and starts over", names(full) == want and os.path.getsize(full) < 1000,
          f"size={os.path.getsize(full)}")
    with open(full, "wb") as f:
        f.write(filler * (FEED_MAX // len(filler)))
    before = os.path.getsize(full)
    for _ in range(3):
        run("--file", events, "--feed", full, tmp=t)
    check("it never grows past 1 MB", os.path.getsize(full) <= FEED_MAX and before <= FEED_MAX,
          f"size={os.path.getsize(full)}")

    both_save, both_feed = os.path.join(t, "both-save.jsonl"), os.path.join(t, "both-feed.jsonl")
    r = run("--file", events, "--save", both_save, "--feed", both_feed, tmp=t)
    check("--save and --feed together", r.returncode == 0 and open(both_save, "rb").read() == open(events, "rb").read()
          and names(both_feed) == want, f"rc={r.returncode}, err={r.stderr.strip()!r}")

    other = os.path.join(t, "other.jsonl")
    with open(other, "wb") as f:
        f.write(open(events, "rb").read())
    r = run("--file", events, "--feed", other, tmp=t)
    check("a file that is not a feed stops it and is left alone",
          r.returncode == 1 and "not a feed" in r.stderr and r.stdout == ""
          and open(other, "rb").read() == open(events, "rb").read(), f"rc={r.returncode}, err={r.stderr.strip()!r}")
    bad_path = os.path.join(t, "no-such-folder", "x.jsonl")
    r = run("--file", events, "--feed", bad_path, tmp=t)
    check("an unwritable file stops it", r.returncode == 1 and "x.jsonl" in r.stderr and r.stdout == "",
          f"rc={r.returncode}, out={r.stdout[:60]!r}, err={r.stderr.strip()!r}")
print(f"deviations: {bad}")
sys.exit(1 if bad else 0)
