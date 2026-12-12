"""execwatch --init-config: writes the config template where --config points, refuses to overwrite an existing
file, and the template's active noise rules are exactly the built-in ones (the same output as no config at all).
Candidates in the template are commented out, and turning one on changes what is noise.
Run: python3 test_config.py <execwatch> <python> <fixtures folder>   Exit 1 on any deviation."""
import os, subprocess, sys, tempfile

tool, py, fixdir = sys.argv[1], sys.argv[2], sys.argv[3]
events = os.path.join(fixdir, "events.jsonl")
bad = 0


def check(name, ok, detail=""):
    global bad
    bad += not ok
    print(f"{'ok ' if ok else 'BAD'} {name} {detail}".rstrip())


def run(*args, config):
    env = {**os.environ, "EXECWATCH_CONFIG": config, "TZ": "Europe/Stockholm"}
    return subprocess.run([py, tool, *args], env=env, capture_output=True, text=True, stdin=subprocess.DEVNULL, timeout=30)


with tempfile.TemporaryDirectory() as t:
    cfg = os.path.join(t, "sub", "config")
    r = run("--init-config", config=cfg)
    text = open(cfg, encoding="utf-8").read() if os.path.exists(cfg) else ""
    active = [l for l in text.splitlines() if l.startswith("noise")]
    candidates = [l for l in text.splitlines() if l.startswith("# noise =")]
    check("init writes the template", r.returncode == 0 and "path:/System/" in text and cfg in r.stdout,
          f"rc={r.returncode}, out={r.stdout!r} {r.stderr!r}")
    check("template: known noise active, candidates off", len(active) >= 5 and len(candidates) >= 3,
          f"active: {active}, candidates: {candidates}")
    before = text
    r2 = run("--init-config", config=cfg)
    check("init refuses to overwrite", r2.returncode == 1 and "exists" in r2.stderr
          and open(cfg, encoding="utf-8").read() == before, f"rc={r2.returncode}, err={r2.stderr!r}")
    none = run("--file", events, config=os.path.join(t, "no-config"))
    tmpl = run("--file", events, config=cfg)
    check("template = built-in noise", none.returncode == 0 and none.stdout == tmpl.stdout and none.stderr == tmpl.stderr,
          f"without config: {none.stderr.strip()!r}, with template: {tmpl.stderr.strip()!r}")
    polish = os.path.join(fixdir, "polish.jsonl")
    plain = run("--file", polish, config=cfg)
    with open(cfg, "w", encoding="utf-8") as f:
        f.write(before.replace("# noise = prog:Helper (Renderer)", "noise = prog:Helper (Renderer)"))
    turned_on = run("--file", polish, config=cfg)
    check("a candidate turned on is noise", "# noise = prog:Helper (Renderer)" in before
          and "Helper (Renderer)" in plain.stdout and "Helper (Renderer)" not in turned_on.stdout,
          f"before: {plain.stderr.strip()!r}, after: {turned_on.stderr.strip()!r}")
print(f"deviations: {bad}")
sys.exit(1 if bad else 0)
