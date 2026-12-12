"""execwatch's live view in a pseudo-terminal (fixtures: test/fixtures/*.jsonl via --file, no sudo).
HOME points to a temporary folder, so the config file shows as ~/…; its path has a control character (BEL).
Session 1, events.jsonl, 120×30:
  L1  the view starts: header and status line, all events read (■ FILE)
  L2  the filter "git -status" (via /) leaves only git push on screen, and the counter says 1 shown
  L3  empty filter + a (show noise) draws all 14 events, and the counter says 14 shown
  L4  no control character from an argument reaches the terminal (the echo argument's ESC[31m)
  L6  r = only root (4 lines with noise), r+t = root from a terminal (2 lines); off again gives 14
  L7  m "curl" marks the curl line (background + lit hit) without hiding anything
  L8  s creates the config file ($EXECWATCH_CONFIG) with filter, mark and style, and the status line confirms
      it with ~/n\\x07y/config; another s replaces the lines instead of adding, and the template's
      comments and hide line stay
  L9  ? writes the help
  L10 v switches style A → B → C → A and the status line shows the style: B has a coloured edge and no column names, C
      a header with column lines; the same lines in all three
  L29 the first line is the same in A, B and C: the eye <( ◉ )> and EXECWATCH (whatever the eye's frame)
  L30 the eye moves on its own (looks left), and closes when paused (space), without a redraw
  L15 Esc cancels a filter edit in progress: the filter stays
  L22 a long mark is cut in the status line instead of dropped; [root] and the filter stay, and noise is put back
      when the counter has been dropped and there is room
  L18 no line is wider than the window (119 columns), in any redraw, and no BEL reaches the terminal
  L5  q exits with code 0, and the terminal is restored: scroll region, cursor and terminal mode (icanon, echo)
Session 2, polish.jsonl, 80×12:
  L11 the Simulator's processes are hidden as noise, but not a background program in a user-writable .simruntime
      folder or Apple's ruby started from a terminal; five identical macmon lines in a row become one line with ×5
  L12 the status line fits in 80 columns and keeps "? help  q quit"; s's confirmation shows
  L13 no empty line: every line of the scroll region is used (12 − status line − 2 header lines = 9), and the
      redraw merges three identical lines with wide characters into one line with ×3
  L14 a long parent program is cut at the end (swift-package…), not at the start (read from the first feed)
  L23 filter with wide characters: neither the edit line nor the status line gets wider than 79 columns
  L17 mark with regex characters ("c++(") does not crash the view
  L24 filter, mark and [root] come before the counter: all three show in 80 columns, the counter gives way
  L18 no line is wider than the window (79 columns, wide characters count as two)
  L19 the window shrinks to 24×8: the view is redrawn, and neither status line nor lines get wider than 23
  L16 control characters (BEL, C1 CSI), bidi override, zero width and line separators do not reach the terminal,
      from arguments, the program name, the parent program's path or the config file's path (confirmation, help),
      but show as escapes; a lone surrogate does not crash the view
  L5b q exits with code 0 and the terminal mode is restored
Session 3, zsh -f -i with job control, 100×12:
  L20 Ctrl-Z stops the view (T in ps) and hands the terminal back; fg redraws it in cbreak; Ctrl-Z + bg stops
      on SIGTTOU until fg, which takes the view up again; Ctrl-Z + kill %1 ends the job without drawing over the shell
Session 4–6, events.jsonl, 60×10:
  L28 s with a long config path: the confirmation is cut with … instead of dropped, and the line fits
  L21 SIGTERM exits with code 143 and restores the terminal (scroll region, cursor, terminal mode)
  L25 SIGHUP exits with code 129 and restores the terminal
  L27 filter and mark from the command line show control characters and bidi as escapes (100×10)
  L26 the terminal goes away (the pty master is closed): code 129, not a crash on exit (120)
The screen is read as the text after the latest redraw (ESC[2J), without colour codes and without the status line
(ESC7 … ESC8, also one not yet written in full); a line that was rewritten (\\r) counts as its last version.
Run: python3 test_live.py <execwatch> <python> <fixtures folder>   Exit 1 on any deviation."""
import os, pty, re, select, shutil, signal, struct, subprocess, sys, tempfile, termios, fcntl, time, unicodedata

tool, py, fixdir = sys.argv[1], sys.argv[2], sys.argv[3]
ANSI = re.compile(rb"\x1b\[[0-9;?]*[A-Za-z]")
STATUS = re.compile(rb"\x1b7(?!\x1b\[1;1H)(.*?)\x1b8", re.S)   # the status line; ESC7 ESC[1;1H … is the eye
EYE = re.compile(rb"\x1b7\x1b\[1;1H(.*?)\x1b8", re.S)   # the eye rewritten in the first line
TIME = r"(?:--:--:--|\d\d:\d\d:\d\d)"
LINE = {"a": re.compile(rf"^{TIME}  .*? › (.*)$"), "b": re.compile(rf"^▌ {TIME}  .*? › (.*)$"),
        "c": re.compile(rf"^ {TIME} │ .*? │ .*? │ (.*?) │(.*)$")}
tmp = tempfile.mkdtemp(prefix="execwatch-live-")
bad = 0


def check(name, ok, detail=""):
    global bad
    bad += not ok
    print(f"{'ok ' if ok else 'BAD'} {name} {detail}".rstrip())


def columns(s):
    return sum(0 if unicodedata.combining(c) else 2 if unicodedata.east_asian_width(c) in "WF" else 1 for c in s)


def lines_of(data):
    """Lines from a chunk of output: without the status line and colour codes, a rewritten line as its last version."""
    i = data.rfind(b"\x1b7")
    if i > data.rfind(b"\x1b8"):   # a status line not yet written in full
        data = data[:i]
    data = ANSI.sub(b"", STATUS.sub(b"", EYE.sub(b"", data))).decode("utf-8", "replace")
    out = []
    for l in data.split("\n"):
        parts = [d for d in l.split("\r") if d.strip()]
        out.append(parts[-1] if parts else "")
    return out


def canonical(fd):
    """True if the terminal is in normal mode (icanon and echo), None if it cannot be read."""
    try:
        l = termios.tcgetattr(fd)[3]
    except termios.error:
        return None
    return bool(l & termios.ICANON) and bool(l & termios.ECHO)


def env_for(config):
    return dict(TZ="Europe/Stockholm", COLORTERM="truecolor", TERM="xterm-256color", EXECWATCH_CONFIG=config, HOME=tmp)


class Session:
    def __init__(self, argv, cols, rows, env):
        self.pid, self.fd = pty.fork()
        if self.pid == 0:
            fcntl.ioctl(0, termios.TIOCSWINSZ, struct.pack("HHHH", rows, cols, 0, 0))
            os.environ.update(env)
            os.environ.pop("NO_COLOR", None)
            os.execvp(argv[0], argv)
        self.out = bytearray()
        self.closed = False

    def read(self, until=None, secs=5.0):
        end = time.time() + secs
        while time.time() < end:
            r, _, _ = select.select([self.fd], [], [], 0.05)
            if r:
                try:
                    b = os.read(self.fd, 65536)
                except OSError:
                    return False
                if not b:
                    return False
                self.out.extend(b)
            if until is not None and until(bytes(self.out)):
                return True
        return until is None

    def send(self, s, wait, secs=3):
        """Sends keys and waits (at most secs) until wait(what was written since) is true; False on timeout."""
        n = len(self.out)
        os.write(self.fd, s.encode())
        return self.read(lambda b: len(b) > n and wait(b[n:]), secs)

    def text(self):
        return lines_of(bytes(self.out[self.out.rfind(b"\x1b[2J"):]))

    def widest(self, start=0):
        """Widest line in any redraw after byte start (the chunk before the first redraw does not count)."""
        parts = bytes(self.out[start:]).split(b"\x1b[2J")[1:]
        return max((columns(l) for d in parts for l in lines_of(d)), default=0)

    def screen(self, style="a"):
        out = []
        for l in self.text():
            m = LINE[style].match(l)
            if m:
                out.append(" ".join(g.strip() for g in m.groups() if g.strip()))
        return out

    def status(self):
        m = list(STATUS.finditer(bytes(self.out)))
        return ANSI.sub(b"", m[-1].group(1)).decode("utf-8", "replace") if m else ""

    def wait_exit(self, secs=5.0):
        """Exit code within secs (reading output meanwhile); a view that does not exit is a failure, not a hang.
        A closed pty (EOF) means the process is on its way out, not that it is out: wait for it anyway."""
        end = time.time() + secs
        while time.time() < end:
            p, st = os.waitpid(self.pid, os.WNOHANG)
            if p:
                if not self.closed:
                    self.read(None, 0.2)
                return os.waitstatus_to_exitcode(st) if hasattr(os, "waitstatus_to_exitcode") else st >> 8
            if self.closed or not self.read(None, 0.1):
                time.sleep(0.02)
        os.kill(self.pid, 9)
        os.waitpid(self.pid, 0)
        return "did not exit"

    def quit(self, signal_=None):
        n = len(self.out)
        if signal_ is None:
            os.write(self.fd, b"q")
        else:
            os.kill(self.pid, signal_)
        rc = self.wait_exit()
        return rc, bytes(self.out[n:]), canonical(self.fd)


def drawn(chars):
    """A redraw where chars show and the status line was written in full after it."""
    t = chars.encode()
    return lambda b: b"\x1b[2J" in b and t in b and b.rfind(b"\x1b8") > b.rfind(t)


def eyes(b):
    """Every rewrite of the eye, without colour codes."""
    return b"|".join(ANSI.sub(b"", m.group(1)) for m in EYE.finditer(bytes(b)))


def in_status(chars):
    t = chars.encode()
    return lambda b: t in b and b.rfind(b"\x1b8") > b.rfind(t)


def start(file, cols, rows, config, extra=()):
    s = Session([py, tool, "--file", os.path.join(fixdir, file), *extra], cols, rows, env_for(config))
    s.read(lambda b: "■ FILE".encode() in b and b.rfind(b"\x1b8") > b.rfind("■ FILE".encode()))
    return s


# ---------- session 1 ----------
config = os.path.join(tmp, "n\x07y", "config")   # the folder does not exist yet: s must create it
S = Session([py, tool, "--file", os.path.join(fixdir, "events.jsonl")], 120, 30, env_for(config))
check("L1 start", S.read(lambda b: "■ FILE".encode() in b and b"EXECWATCH" in ANSI.sub(b"", b)), "(header and ■ FILE)")
S.send("/", in_status("filter ›"))
S.send("git -status\r", drawn("filter: git -status"))
s, st = S.screen(), S.status()
check("L2 filter", s == ["git push origin main"] and "14 events · 1 shown" in st, f"screen: {s}, status: {st!r}")
S.send("/\x15\r", drawn("filter: –"))
S.send("a", drawn("noise: shown"))
s, st = S.screen(), S.status()
check("L3 all", len(s) == 14 and "14 events · 14 shown" in st, f"{len(s)} lines (expected 14), status: {st!r}")
check("L4 control characters", b"\x1b[31m" not in S.out)

S.send("r", drawn("[root]"))
s1 = S.screen()
S.send("t", drawn("[tty]"))
s2 = S.screen()
S.send("r", drawn("■ FILE"))
S.send("t", drawn("■ FILE"))
s3 = S.screen()
check("L6 toggles", s1 == ["eslogger exec", "xpcproxy com.apple.mdworker.shared", "cron", "sudo rm -rf ./build"]
      and s2 == ["eslogger exec", "sudo rm -rf ./build"] and len(s3) == 14, f"root: {s1}, root+tty: {s2}, off: {len(s3)}")

S.send("m", in_status("mark ›"))
S.send("\x15curl\r", drawn("mark: curl"))
after = bytes(S.out[S.out.rfind(b"\x1b[2J"):])
bg, word = b"\x1b[48;2;75;0;60m", b"\x1b[48;2;255;42;109mcurl"
check("L7 mark", bg in after and word in after and len(S.screen()) == 14,
      f"background: {'yes' if bg in after else 'no'}, hit: {'yes' if word in after else 'no'}, lines: {len(S.screen())}")


def config_text():
    try:
        return open(config, encoding="utf-8").read()
    except OSError:
        return ""


confirmed = S.send("s", in_status("saved to ~/n\\x07y/config"))
t1 = config_text().splitlines()
S.send("/\x15git\r", drawn("filter: git"))
S.send("s", lambda b: config_text().count("filter = git") == 1)
lines_ = config_text().splitlines()
check("L8 save", confirmed and "filter =" in t1 and "mark = curl" in t1 and "style = a" in t1
      and [r for r in lines_ if r.startswith("filter")] == ["filter = git"]
      and [r for r in lines_ if r.startswith("mark")] == ["mark = curl"]
      and "hide =" in lines_ and "style = a" in lines_ and len(lines_) == len(t1) and lines_[0].startswith("# execwatch"),
      f"confirmed: {'yes' if confirmed else 'no'} ({S.status()!r}), first: {t1[-4:]}, second: {lines_[-4:]}")
S.send("?", lambda b: "only your programs".encode() in b)
check("L9 help", "only your programs".encode() in S.out)

ra = S.screen("a")
vb = S.send("v", drawn("style: B"))
tb, rb = S.text(), S.screen("b")
vc = S.send("v", drawn("style: C"))
tc, rc_ = S.text(), S.screen("c")
va = S.send("v", drawn("style: A"))
ra2 = S.screen("a")
b_ok = rb == ra and not any("from ›" in l for l in tb) and all(l.startswith("▌ ") for l in tb if " › " in l)
c_ok = rc_ == ra and any("PROGRAM" in l and " │ " in l for l in tc[:2])
check("L10 styles", vb and vc and va and ra == ["git status --short", "git push origin main"] and b_ok and c_ok and ra2 == ra,
      f"status line B/C/A: {vb}/{vc}/{va}, A: {ra}, B: {rb}, C: {rc_}, A again: {ra2}")
firsts = {re.sub(r"<\(.{3}\)>", "<(eye)>", t[0]) for t in (tb, tc, S.text()) if t}
check("L29 the same first line in every style", len(firsts) == 1 and next(iter(firsts)).startswith("▓▒░ <(eye)> EXECWATCH ░▒▓"),
      f"{firsts}")
n = len(S.out)
looked = S.read(lambda b: "<(◉  )>".encode() in eyes(b[n:]), 12)
n = len(S.out)
closed = S.send(" ", lambda b: "<(───)>".encode() in eyes(b))
no_redraw = b"\x1b[2J" not in bytes(S.out[n:])
S.send(" ", drawn("style: A"))
check("L30 the eye looks around and closes when paused", looked and closed and no_redraw,
      f"looked: {looked}, closed: {closed}, redraw: {not no_redraw}")

S.send("/", in_status("filter ›"))
S.send("zzz", in_status("zzz"))
cancelled = S.send("\x1b", in_status("filter: git"))
check("L15 Esc", cancelled and "zzz" not in S.status() and S.screen() == ra, f"status: {S.status()!r}")

S.send("m", in_status("mark ›"))
S.send("\x15" + "x" * 60 + "\r", drawn("■ FILE"))
S.send("r", drawn("[root]"))
st = S.status()
check("L22 status parts", "[root]" in st and "filter: git" in st and "mark: xxxx" in st and "x…" in st
      and "noise:" in st and columns(st.rstrip()) <= 119, f"status: {st!r}")
check("L18 width 120", 0 < S.widest() <= 119 and b"\x07" not in S.out,
      f"widest line {S.widest()} columns, BEL in output: {b'\x07' in S.out}")
rc, after, canon = S.quit()
restored = b"\x1b[r" in after and b"\x1b[?25h" in after
check("L5 quit", rc == 0 and restored and canon, f"rc={rc}, restored={'yes' if restored else 'no'}, terminal mode={canon}")

# ---------- session 2 ----------
P = start("polish.jsonl", 80, 12, os.path.join(tmp, "mis\x07sing"))
first = everything = "\n".join(P.text())   # the whole first feed, also lines that later scrolled out
ps = [l for l in P.text() if "ps -U" in l]
check("L11 noise and ×N", "xpcproxy_sim" not in everything and "mlhostd" not in everything
      and " › curl https://example.test/x" in everything
      and " › ruby -e 'puts 1'" in everything and len(ps) == 1 and ps[0].rstrip().endswith("×5"),
      f"simulator visible: {'yes' if 'mlhostd' in everything else 'no'}, traps visible: "
      f"{' › curl https' in everything}/{' › ruby -e' in everything}, ps lines: {ps}")
st = P.status()
saved = P.send("s", in_status("saved to ~/mis\\x07sing"))
st2 = P.status()
check("L12 status line", 0 < len(st.rstrip()) <= 79 and "? help  q quit" in st and "filter:" in st
      and saved and 0 < columns(st2.rstrip()) <= 79 and "? help  q quit" in st2,
      f"{len(st.rstrip())} characters: {st!r}; after s: {st2!r}")
P.send("a", drawn("■ FILE"))
s = P.screen()
wide = [r for r in s if "日本語" in r]
check("L13 no empty line", len(s) == 9 and len(wide) == 1 and wide[0].endswith("×3"),
      f"{len(s)} lines in the scroll region (expected 9), wide: {wide}")
P.send("a", drawn("■ FILE"))
check("L14 cutting", "swift-package…" in first and "Microsoft Edge ›" in first)
P.send("/", in_status("filter ›"))
P.send("日本語" * 30, in_status("…"))   # cut: all text read
st_ed = P.status()
P.send("\x15日本語\r", drawn("filter: 日本語"))
st = P.status()
check("L23 wide characters in the status line", 70 < columns(st_ed) <= 79 and 0 < columns(st) <= 79 and "filter: 日本語" in st,
      f"editing {columns(st_ed)} columns (with padding), after {columns(st)}: {st!r}")
P.send("m", in_status("mark ›"))
alive = P.send("\x15c++(\r", drawn("mark: c++(")) and os.waitpid(P.pid, os.WNOHANG)[0] == 0
check("L17 mark regex characters", alive, f"status: {P.status()!r}")
P.send("r", drawn("[root]"))
st = P.status()
check("L24 active before the counter", "filter: 日本語" in st and "mark: c++(" in st and "[root]" in st
      and columns(st.rstrip()) <= 79, f"status: {st!r}")
P.send("r", drawn("■ FILE"))
P.send("?", lambda b: "only your programs".encode() in b)
check("L18 width 80", 0 < P.widest() <= 79, f"widest line {P.widest()} columns")
before = len(P.out)
fcntl.ioctl(P.fd, termios.TIOCSWINSZ, struct.pack("HHHH", 8, 24, 0, 0))
redrawn = P.read(lambda b: drawn("■")(b[before:]), 3)
st3 = P.status()
check("L19 small window", redrawn and 0 < columns(st3.rstrip()) <= 23 and 0 < P.widest(before) <= 23,
      f"redrawn: {redrawn}, status: {st3!r}, widest line {P.widest(before)}")
raw_bytes = [b"\x07", "\x9b".encode(), "\u202e".encode(), "\u200d".encode(), "\u2028".encode()]
seen = [r for r in raw_bytes if r in P.out]
escapes = ["a\\x07b", "c\\x9bd", "e\\u202ef", "g\\u200dh", "i\\u2028j", "bad\\x07name ›", "echo \\ud800", "› na\\x07me"]
missing = [e for e in escapes if e not in first]
check("L16 control characters", not seen and not missing, f"raw in output: {seen}, escapes not shown: {missing}")
rc, _, canon = P.quit()
check("L5b quit polish", rc == 0 and canon, f"rc={rc}, terminal mode={canon}")

# ---------- session 3: job control ----------


def job(shell):
    """(pid, stat) for execwatch as a child of the shell, None if there is none."""
    o = subprocess.run(["ps", "-axo", "pid=,ppid=,stat=,command="], capture_output=True, text=True).stdout
    for l in o.splitlines():
        f = l.split(None, 3)
        if len(f) == 4 and f[1] == str(shell) and tool in f[3]:
            return f[0], f[2]
    return None


def wait_for(cond, secs=3.0):
    end = time.time() + secs
    while time.time() < end:
        if cond():
            return True
        J.read(None, 0.05)
    return False


J = Session(["zsh", "-f", "-i"], 100, 12, dict(env_for(os.path.join(tmp, "missing-j")), PS1="SHELL> ", PROMPT_EOL_MARK=""))
J.read(lambda b: b"SHELL> " in b)
step = {}
step["start"] = J.send(f"{py} {tool} --file {os.path.join(fixdir, 'events.jsonl')}\r", drawn("■ FILE"))
step["ctrl-z"] = (J.send("\x1a", lambda b: b"\x1b[?25h" in b and b"suspended" in b)
                  and wait_for(lambda: (job(J.pid) or ("", ""))[1].startswith("T")))
step["fg"] = J.send("fg\r", drawn("■ FILE")) and wait_for(lambda: (job(J.pid) or ("", "T"))[1][0] in "SR") \
    and canonical(J.fd) is False
J.send("\x1a", lambda b: b"suspended" in b)
step["bg"] = J.send("bg\r", lambda b: b"tty output" in b) and wait_for(lambda: (job(J.pid) or ("", ""))[1].startswith("T"))
step["bg+fg"] = J.send("fg\r", drawn("■ FILE")) and wait_for(lambda: (job(J.pid) or ("", "T"))[1][0] in "SR")
J.send("\x1a", lambda b: b"suspended" in b)
n = len(J.out)
os.write(J.fd, b"kill %1\r")
gone = wait_for(lambda: job(J.pid) is None)
J.read(None, 0.3)
step["kill"] = gone and b"\x1b[2J" not in J.out[n:] and b"\x1b[?25l" not in J.out[n:] and b"tty output" not in J.out[n:]
check("L20 job control", all(step.values()), f"{step}")
os.write(J.fd, b"exit\r")
J.wait_exit()

# ---------- session 4–6: signals ----------
Q = start("events.jsonl", 60, 10, os.path.join(tmp, "a-löng-folder" * 4, "config"))
saved = Q.send("s", in_status("saved to ~/a-löng"))
st = Q.status()
check("L28 long confirmation is cut", saved and "…" in st and 0 < columns(st) <= 59 and "? help  q quit" in st,
      f"status: {st!r}")
rc, after, canon = Q.quit(signal.SIGTERM)
restored = b"\x1b[r" in after and b"\x1b[?25h" in after
check("L21 SIGTERM", rc == 143 and restored and canon, f"rc={rc}, restored={'yes' if restored else 'no'}, terminal mode={canon}")
H = start("events.jsonl", 100, 10, os.path.join(tmp, "missing-h"), ["-f", "a\x07b", "-m", "c\u202ed"])
st = H.status()
check("L27 filter from the command line", "filter: a\\x07b" in st and "mark: c\\u202ed" in st
      and b"\x07" not in H.out and "\u202e".encode() not in H.out, f"status: {st!r}")
rc, after, canon = H.quit(signal.SIGHUP)
restored = b"\x1b[r" in after and b"\x1b[?25h" in after
check("L25 SIGHUP", rc == 129 and restored and canon, f"rc={rc}, restored={'yes' if restored else 'no'}, terminal mode={canon}")
B = start("events.jsonl", 60, 10, os.path.join(tmp, "missing-b"))
os.close(B.fd)
B.closed = True
rc = B.wait_exit()
check("L26 terminal gone", rc == 129, f"rc={rc}")

shutil.rmtree(tmp, ignore_errors=True)
print(f"deviations: {bad}")
sys.exit(1 if bad else 0)
