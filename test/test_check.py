"""execwatch --check and starting on a Mac without eslogger: stubs for sw_vers, eslogger and sudo in a PATH of their
own and a fake HOME (TCC.db readable, unreadable, missing). --check must never run sudo; starting without eslogger must
give an error naming macOS 13 and this Mac's version before sudo asks for a password.
Run: python3 test_check.py <execwatch> <python>   Exit 1 on any deviation."""
import subprocess, sys, tempfile
from pathlib import Path

tool, py = sys.argv[1], sys.argv[2]
bad = 0


def stubs(root, version, eslogger):
    b = root / "bin"
    b.mkdir(parents=True)
    files = {"sw_vers": f'#!/bin/sh\n[ "$1" = "-productVersion" ] && echo {version}\n',
             "sudo": f'#!/bin/sh\necho "$@" >> "{root}/sudo-calls"\nexit 1\n'}
    if eslogger:
        files["eslogger"] = "#!/bin/sh\nexit 0\n"
    for name, text in files.items():
        (b / name).write_text(text)
        (b / name).chmod(0o755)
    return b


def home(root, tcc):
    h = root / "home"
    d = h / "Library/Application Support/com.apple.TCC"
    d.mkdir(parents=True)
    if tcc != "missing":
        (d / "TCC.db").write_bytes(b"SQLite format 3\x00")
        if tcc == "deny":
            (d / "TCC.db").chmod(0)
    return h


def run(name, version, eslogger, tcc, args, want_rc, must_have=(), must_not_have=(), sudo=False):
    global bad
    with tempfile.TemporaryDirectory() as t:
        root = Path(t)
        b, h = stubs(root, version, eslogger), home(root, tcc)
        env = {"PATH": str(b), "HOME": str(h), "TERM_PROGRAM": "Apple_Terminal", "LANG": "en_US.UTF-8",
               "EXECWATCH_CONFIG": str(root / "no-config")}
        r = subprocess.run([py, tool, *args], env=env, capture_output=True, text=True, stdin=subprocess.DEVNULL, timeout=30)
        out = r.stdout + r.stderr
        called = (root / "sudo-calls").exists()
        errs = []
        if r.returncode != want_rc:
            errs.append(f"rc={r.returncode} (expected {want_rc})")
        errs += [f"missing {s!r}" for s in must_have if s not in out]
        errs += [f"has {s!r}" for s in must_not_have if s in out]
        if called != sudo:
            errs.append("sudo ran" if called else "sudo did not run")
        bad += bool(errs)
        print(f"{'BAD' if errs else 'ok '} {name:34} {'; '.join(errs)}")
        if errs:
            print("    " + out.strip().replace("\n", "\n    "))


# --check: rc 0 only when nothing is ✗; sudo never runs
run("check all ok", "15.1", True, "read", ["--check"], 0, ["✓ macOS 15.1", "✓ eslogger", "✓ Full Disk Access"], ["✗"])
run("check old macOS", "12.7.4", False, "read", ["--check"], 1, ["macOS 12.7.4", "✗ eslogger", "macOS 13"])
run("check no full disk access", "15.1", True, "deny", ["--check"], 1,
    ["✗ Full Disk Access", "Terminal", "Privacy & Security"], ["✗ eslogger"])
run("check tcc unknown", "15.1", True, "missing", ["--check"], 0, ["? Full Disk Access"], ["✗"])
# start without eslogger: a clear error before sudo
run("start old macOS", "12.7.4", False, "read", [], 1, ["macOS 13", "12.7.4"], sudo=False)
run("start new macOS without eslogger", "15.1", False, "read", [], 1, ["eslogger", "15.1"], sudo=False)
# start with eslogger: goes on to sudo as before (the stub refuses)
run("start with eslogger", "15.1", True, "read", [], 1, [], ["macOS 13"], sudo=True)
print(f"deviations: {bad}")
sys.exit(1 if bad else 0)
