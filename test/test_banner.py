"""The start banner: the eye beside the word mark, shown in live mode before sudo asks for the password.
  B1  the eye's frames (open, half, closed) are 6 rows of 22 columns, and every row mirrors itself
  B2  no banner row is wider than the window, whatever its width; wide = eye + word mark + tagline, narrower =
      the small eye + word mark, narrowest = nothing
  B3  without colours the banner holds no escape code
  B4  show_banner blinks once (half, closed, half, open), hides the cursor meanwhile and shows it again, also when
      Ctrl-C comes during the blink; without blink it writes the banner once and nothing else
  B5  in a pseudo-terminal (stubs for sw_vers, eslogger and sudo, which refuses): the banner and the blink come
      before sudo runs; 60 columns gives the small eye, 30 none, NO_COLOR no blink, and a pipe no banner
Run: python3 test_banner.py <execwatch> <python>   Exit 1 on any deviation."""
import importlib.machinery, importlib.util, io, os, pty, re, select, struct, fcntl, subprocess, sys, tempfile, termios, time
import unicodedata
from pathlib import Path

tool, py = sys.argv[1], sys.argv[2]
ANSI = re.compile(r"\x1b\[[0-9;?]*[A-Za-z]")
bad = 0


def check(name, ok, detail=""):
    global bad
    bad += not ok
    print(f"{'ok ' if ok else 'BAD'} {name} {detail}".rstrip())


def cols(s):
    s = ANSI.sub("", s)
    return sum(2 if unicodedata.east_asian_width(c) in "WF" else 1 for c in s)


loader = importlib.machinery.SourceFileLoader("execwatch_mod", tool)
spec = importlib.util.spec_from_loader("execwatch_mod", loader)
ew = importlib.util.module_from_spec(spec)
loader.exec_module(ew)

# B1
MIR = str.maketrans("▐▌", "▌▐")
shapes = {k: (len(v), {len(r) for r in v}) for k, v in ew.EYE.items()}
check("B1 frames are 6 × 22", all(s == (6, {22}) for s in shapes.values()), str(shapes))
asym = [(k, r) for k, v in ew.EYE.items() for r in v if r != r[::-1].translate(MIR)]
asym += [("mini", r) for r in ew.EYE_MINI if r != r[::-1].translate(MIR)]
check("B1 every eye row mirrors itself", not asym, str(asym[:2]))

# B2, B3
on, off = ew.Colors(True, True), ew.Colors(False, False)
too_wide, kinds = [], {}
for w in range(10, 200):
    rows = ew.banner(on, w)
    too_wide += [w for r in rows if cols(r) >= w]
    kinds[w] = len(rows)
check("B2 no row reaches the window's last column", not too_wide, str(sorted(set(too_wide))[:5]))
check("B2 wide = 6 rows, narrower = 3, narrowest = none",
      kinds[ew.BANNER_WIDE] == 6 and kinds[ew.BANNER_WIDE - 1] == 3 and kinds[ew.BANNER_NARROW] == 3
      and kinds[ew.BANNER_NARROW - 1] == 0, f"{ew.BANNER_WIDE}, {ew.BANNER_NARROW}")
check("B2 the wide banner has the tagline", any(ew.TAGLINE in ANSI.sub("", r) for r in ew.banner(on, 100)))
check("B3 no escape code without colours", not any("\x1b" in r for w in (40, 60, 100) for r in ew.banner(off, w)))

# B4
ew.time.sleep = lambda s: None
out = io.StringIO()
ew.show_banner(out, on, 100, True)
s = out.getvalue()
check("B4 blink: four redraws, each from the first row", s.count("\x1b[7A") == 4, f"{s.count(chr(27) + '[7A')}")
check("B4 the closed frame is drawn", "▀██▄▄▄▄" in ANSI.sub("", s))
check("B4 cursor hidden, then shown", s.find("\x1b[?25l") < s.rfind("\x1b[?25h") and s.endswith("\x1b[?25h"))
calls = []


def interrupt(sec):
    calls.append(sec)
    if len(calls) == 2:
        raise KeyboardInterrupt


ew.time.sleep = interrupt
out = io.StringIO()
try:
    ew.show_banner(out, on, 100, True)
    check("B4 Ctrl-C during the blink goes through", False)
except KeyboardInterrupt:
    check("B4 Ctrl-C during the blink shows the cursor again", out.getvalue().endswith("\x1b[?25h"))
out = io.StringIO()
ew.show_banner(out, on, 100, False)
check("B4 without blink: no cursor codes, no redraw", "\x1b[?25" not in out.getvalue() and "\x1b[7A" not in out.getvalue())


# B5
def stubs(root):
    b = root / "bin"
    b.mkdir()
    for name, text in {"sw_vers": '#!/bin/sh\n[ "$1" = "-productVersion" ] && echo 15.1\n',
                       "eslogger": "#!/bin/sh\nexit 0\n",
                       "sudo": f'#!/bin/sh\nprintf SUDO-RAN\necho "$@" >> "{root}/sudo-calls"\nexit 1\n'}.items():
        (b / name).write_text(text)
        (b / name).chmod(0o755)
    return b


def live(width, extra_env=None, tty=True):
    with tempfile.TemporaryDirectory() as t:
        root = Path(t)
        env = {"PATH": f"{stubs(root)}:/usr/bin:/bin", "HOME": str(root), "LANG": "en_US.UTF-8", "TERM": "xterm-256color",
               "EXECWATCH_CONFIG": str(root / "no-config"), **(extra_env or {})}
        if not tty:
            p = subprocess.run([py, tool], env=env, capture_output=True, text=True, stdin=subprocess.DEVNULL, timeout=30)
            return p.returncode, p.stdout
        pid, fd = pty.fork()
        if pid == 0:
            os.execve(py, [py, tool], env)
        fcntl.ioctl(fd, termios.TIOCSWINSZ, struct.pack("HHHH", 24, width, 0, 0))
        data, end = b"", time.time() + 20
        while time.time() < end:
            r, _, _ = select.select([fd], [], [], 0.2)
            if r:
                try:
                    chunk = os.read(fd, 65536)
                except OSError:
                    break
                if not chunk:
                    break
                data += chunk
        _, status = os.waitpid(pid, 0)
        return os.waitstatus_to_exitcode(status), data.decode("utf-8", "replace")


if sys.platform == "darwin":
    rc, s = live(100)
    plain = ANSI.sub("", s)
    check("B5 100 columns: eye, word mark and tagline", "▐████▌" in plain and "┌─┐─┐ ┬" in plain and ew.TAGLINE in plain)
    check("B5 the eye blinks before sudo runs", 0 <= s.find("\x1b[7A") < s.find("SUDO-RAN"), f"rc={rc}")
    check("B5 the cursor is shown again before sudo", s.rfind("\x1b[?25h", 0, s.find("SUDO-RAN")) > s.find("\x1b[?25l") >= 0)
    check("B5 sudo refusing still exits 1", rc == 1, f"rc={rc}")
    rc, s = live(60)
    check("B5 60 columns: the small eye", "▐██▌" in ANSI.sub("", s) and "▐████▌" not in s and "\x1b[7A" not in s)
    rc, s = live(30)
    check("B5 30 columns: no banner", "┌─┐" not in s and "SUDO-RAN" in s)
    rc, s = live(100, {"NO_COLOR": "1"})
    check("B5 NO_COLOR: the banner without colour and without blink",
          "▐████▌" in s and "\x1b[7A" not in s and "\x1b[38" not in s.split("SUDO-RAN")[0])
    rc, s = live(100, tty=False)
    check("B5 not a terminal: no banner", "▐" not in s and "┌─┐" not in s, f"rc={rc}")
else:
    print("skip B5 (needs macOS)")
print(f"deviations: {bad}")
sys.exit(1 if bad else 0)
