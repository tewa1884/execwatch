"""execwatch --save FILE: every line from eslogger goes to FILE exactly as read (broken and empty lines too),
whatever the filter, and FILE replays with --file to the same output. A new FILE is readable only by you (it holds
every program's arguments, root's too); an existing FILE is appended to, never overwritten. A FILE that cannot be opened stops execwatch before it starts (and before sudo).
Run: python3 test_save.py <execwatch> <python> <fixtures folder>   Exit 1 on any deviation."""
import os, subprocess, sys, tempfile

tool, py, fixdir = sys.argv[1], sys.argv[2], sys.argv[3]
events = os.path.join(fixdir, "events.jsonl")
original = open(events, "rb").read()
bad = 0


def check(name, ok, detail=""):
    global bad
    bad += not ok
    print(f"{'ok ' if ok else 'BAD'} {name} {detail}".rstrip())


def run(*args, tmp):
    env = {**os.environ, "EXECWATCH_CONFIG": os.path.join(tmp, "no-config"), "TZ": "Europe/Stockholm"}
    return subprocess.run([py, tool, *args], env=env, capture_output=True, text=True, stdin=subprocess.DEVNULL, timeout=30)


with tempfile.TemporaryDirectory() as t:
    out = os.path.join(t, "saved.jsonl")
    r = run("--file", events, "-f", "git", "--save", out, tmp=t)
    saved = open(out, "rb").read() if os.path.exists(out) else b""
    check("everything is saved, unfiltered", r.returncode == 0 and saved == original,
          f"rc={r.returncode}, {len(saved)} of {len(original)} bytes, err={r.stderr.strip()!r}")
    check("the summary says where", out in r.stderr, f"err={r.stderr.strip()!r}")
    mode = os.stat(out).st_mode & 0o777 if os.path.exists(out) else None
    check("a new file is readable only by you", mode == 0o600, f"mode={oct(mode) if mode is not None else None}")
    a = run("--file", events, tmp=t)
    b = run("--file", out, tmp=t)
    check("the saved file replays the same", a.stdout == b.stdout and a.stderr == b.stderr and a.stdout)
    run("--file", events, "--save", out, tmp=t)
    check("an existing file is appended to", open(out, "rb").read() == original * 2)
    bad_path = os.path.join(t, "no-such-folder", "x.jsonl")
    r = run("--file", events, "--save", bad_path, tmp=t)
    check("an unwritable file stops it", r.returncode == 1 and "x.jsonl" in r.stderr and r.stdout == "",
          f"rc={r.returncode}, out={r.stdout[:60]!r}, err={r.stderr.strip()!r}")
print(f"deviations: {bad}")
sys.exit(1 if bad else 0)
