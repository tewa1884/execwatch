"""Writes events.jsonl: synthetic `eslogger exec` output for execwatch.

The shape follows es_message_t (eslogger(1): field names as in the SDK's EndpointSecurity headers): time, process
(the program before exec, i.e. the one that started it), event.exec.target (the new program), event.exec.args.
uid 0 = root; the other uids (4242, 4343) are not in the password database and show as numbers, so the output
does not depend on the machine's users. Programs started in a terminal have target.tty; the background programs
(xpcproxy, mdworker_shared, cron) have none, as in reality.
Also writes edge-cases.jsonl and interpreters.jsonl (see below). Run: python3 make_fixtures.py (writes next to itself)."""
import json, os

LINES = []


def proc(path, euid=4242, tty=None):
    p = {"audit_token": {"pid": 100, "euid": euid, "ruid": euid}, "ppid": 1, "is_platform_binary": False,
         "executable": {"path": path, "path_truncated": False}}
    if tty:
        p["tty"] = {"path": tty}
    return p


def exec_(time, parent, target, args, euid=4242, tty="/dev/ttys003", ascii=False, **extra):
    d = {"schema_version": 1, "version": 7, "time": time, "event_type": 9,
         "process": proc(parent, euid),
         "event": {"exec": {"target": proc(target, euid, tty), "args": args, "cwd": {"path": "/tmp"}}}}
    d.update(extra)
    LINES.append(json.dumps(d, ensure_ascii=ascii))


T = "2026-12-07T21:10:%02d.123456789Z"
exec_(T % 1, "/bin/zsh", "/usr/bin/git", ["git", "status", "--short"])
exec_(T % 2, "/usr/bin/sudo", "/usr/bin/eslogger", ["eslogger", "exec"], euid=0)
exec_(T % 3, "/sbin/launchd", "/usr/libexec/xpcproxy", ["xpcproxy", "com.apple.mdworker.shared"], euid=0, tty=None)
exec_(T % 4, "/usr/libexec/xpcproxy",
      "/System/Library/Frameworks/CoreServices.framework/Frameworks/Metadata.framework/Versions/A/Support/mdworker_shared",
      ["/System/Library/Frameworks/CoreServices.framework/Frameworks/Metadata.framework/Versions/A/Support/mdworker_shared",
       "-s", "mdworker", "-c", "MDSImporterWorker"], euid=4343, tty=None)
exec_(T % 5, "/bin/zsh", "/usr/bin/curl", ["curl", "-sSL", "https://example.com/install.sh", "-o", "/tmp/install.sh"])
exec_(T % 6, "/bin/zsh", "/usr/bin/open", ["open", "/Users/example/My Documents/report åäö.pdf"])
exec_(T % 7, "/bin/zsh", "/bin/echo", ["echo", "\x1b[31mred\ntext\t", ""])
exec_(T % 8, "/bin/zsh", "/bin/ls", [])
exec_(T % 9, "/bin/zsh", "", ["/opt/homebrew/bin/node", "server.js", 8080])
LINES.append(json.dumps({"time": T % 10, "event": {"exec": {"target": {"executable": {"path": "/usr/bin/true"}}, "args": ["true"]}}}))
LINES.append(json.dumps({"time": T % 11, "process": proc("/usr/bin/true"), "event": {"exit": {"stat": 0}}}))
LINES.append(json.dumps({"time": T % 12, "process": proc("/bin/zsh"), "event": {"fork": {"child": proc("/bin/zsh")}}}))
LINES.append('{"time": "2026-12-07T21:10:13Z", "event": {"exec": ')
LINES.append("[1, 2]")
LINES.append("")
exec_("2026-12-07T22:10:14+01:00", "/bin/zsh", "/usr/bin/git", ["git", "push", "origin", "main"])
exec_(None, "/usr/bin/sudo", "/usr/sbin/cron", ["cron"], euid=0, tty=None)
exec_(T % 15, "/bin/zsh", "/usr/bin/sudo", ["sudo", "rm", "-rf", "./build"], euid=0)
exec_(T % 16, "/bin/zsh", "/usr/bin/python3",
      ["python3", "-c", "print('" + "x" * 150 + "')"])

HERE = os.path.dirname(os.path.abspath(__file__))
with open(os.path.join(HERE, "events.jsonl"), "w", encoding="utf-8") as f:
    f.write("\n".join(LINES) + "\n")

# edge-cases.jsonl: the Simulator's processes (noise), identical lines in a row (×N), long parent programs
# (cut at the end), traps (see below), enough different lines to fill a short screen and last
# three identical lines with wide characters.
LINES = []
SIM = ("/Library/Developer/CoreSimulator/Volumes/iOS_23F77/Library/Developer/CoreSimulator/Profiles/Runtimes/"
       "iOS 26.5.simruntime/Contents/Resources/RuntimeRoot")
T = "2026-12-07T22:55:%02d.000000000Z"
for i in range(2):
    exec_(T % (1 + i), SIM + "/sbin/launchd_sim", SIM + "/usr/libexec/xpcproxy_sim",
          ["xpcproxy_sim", "com.apple.mlhostd"], tty=None)
    exec_(T % (1 + i), SIM + "/usr/libexec/xpcproxy_sim", SIM + "/usr/libexec/mlhostd", ["mlhostd"], tty=None)
for i in range(5):
    exec_(T % (4 + i), "/opt/homebrew/bin/macmon", "/bin/ps",
          ["ps", "-U", "_accessoryupdater,_analyticsd,_appinstalld,_appleevents,_applepay"], euid=0, tty=None)
exec_(T % 10, "/usr/bin/swift-package-manager-helper", "/usr/bin/swift-frontend",
      ["swift-frontend", "-frontend", "-c", "/Users/example/Code/demo/Packages/Core/Sources/Core.swift"])
exec_(T % 11, "/Applications/Microsoft Edge.app/Contents/MacOS/Microsoft Edge",
      "/Applications/Microsoft Edge.app/Contents/Frameworks/Microsoft Edge Helper (Renderer)",
      ["Microsoft Edge Helper (Renderer)", "--type=renderer", "--extension-process"], tty=None)
# Traps: a program in a user-writable .simruntime folder is not noise; control characters (BEL, C1 CSI), bidi override,
# zero width and line separators in arguments, in the program's name and in the parent program's path must become
# visible escapes; a lone surrogate (JSON can carry one) must not crash the view.
exec_(T % 12, "/sbin/launchd", "/tmp/x.simruntime/curl", ["curl", "https://example.test/x"], tty=None)
exec_(T % 13, "/tmp/bad\x07name", "/bin/echo", ["echo", "a\x07b", "c\x9bd", "e\u202ef"])
exec_(T % 14, "/bin/zsh", "/bin/echo", ["echo", "g\u200dh", "i\u2028j"])
exec_(T % 15, "/bin/zsh", "/bin/echo", ["echo", "\ud800"], ascii=True)
exec_(T % 16, "/bin/zsh", "/tmp/x/na\x07me", ["na\x07me"])   # control character in the program's own name
# Apple's interpreter started from a terminal: not noise (otherwise arbitrary code could hide that way)
exec_(T % 17, "/bin/zsh", "/System/Library/Frameworks/Ruby.framework/Versions/Current/usr/bin/ruby",
      ["ruby", "-e", "puts 1"])
for i, (prog, arg) in enumerate([("ls", "-la"), ("cat", "README.md"), ("git", "log"), ("head", "-5"), ("tail", "-f"),
                                 ("wc", "-l"), ("grep", "TODO"), ("sed", "-n"), ("awk", "NF"), ("sort", "-u"),
                                 ("uniq", "-c"), ("find", "."), ("du", "-sh"), ("df", "-h"), ("date", "+%F")]):
    exec_(T % (20 + i), "/bin/zsh", "/usr/bin/" + prog, [prog, arg])
# Wide characters (two columns each) in three identical lines in a row: one line with ×3, cut by columns, not characters.
exec_(T % 40, "/bin/zsh", "/bin/ls", ["ls"])
for i in range(3):
    exec_(T % (41 + i), "/bin/zsh", "/usr/bin/git", ["git", "commit", "-m", "日本語のコミットメッセージです。テスト用"])
exec_(T % 44, "/bin/zsh", "/bin/cat", ["cat", "README.md"])
with open(os.path.join(HERE, "edge-cases.jsonl"), "w", encoding="utf-8") as f:
    f.write("\n".join(LINES) + "\n")

# interpreters.jsonl: background programs under /System and /usr/libexec without a terminal. An interpreter or shell
# there is never noise, whatever the rules (otherwise a script run by a background job could hide as noise);
# the other two are noise as usual.
LINES = []
T = "2026-12-07T23:30:%02d.000000000Z"
exec_(T % 1, "/sbin/launchd", "/System/Library/Frameworks/Ruby.framework/Versions/Current/usr/bin/ruby",
      ["ruby", "-e", "system('curl example.test')"], euid=4242, tty=None)
exec_(T % 2, "/sbin/launchd", "/usr/libexec/xpcproxy", ["xpcproxy", "com.apple.example"], euid=0, tty=None)
exec_(T % 3, "/usr/libexec/xpcproxy", "/System/Library/PrivateFrameworks/Example.framework/Support/zsh",
      ["zsh", "-c", "echo hidden?"], euid=0, tty=None)
exec_(T % 4, "/usr/libexec/xpcproxy", "/usr/libexec/exampled", ["exampled"], euid=0, tty=None)
# case does not matter on macOS: Python.framework's own binary is called Python
exec_(T % 5, "/sbin/launchd", "/System/Library/Frameworks/Python.framework/Versions/3.9/Resources/Python.app/Contents/MacOS/Python",
      ["Python", "-c", "import os"], euid=4242, tty=None)
exec_(T % 6, "/sbin/launchd", "/usr/libexec/RUBY", ["RUBY", "-e", "1"], euid=4242, tty=None)
with open(os.path.join(HERE, "interpreters.jsonl"), "w", encoding="utf-8") as f:
    f.write("\n".join(LINES) + "\n")
