<p align="center"><img src="docs/banner.svg" alt="execwatch: every program that starts on your Mac, live" width="720"></p>

A live, coloured, filterable feed of every program that starts on your Mac.

```
22:10:01  alice                 zsh › git status --short
22:10:02  root                 sudo › eslogger exec
22:10:05  alice                 zsh › curl -sSL https://example.com/install.sh -o /tmp/install.sh
22:10:15  root                  zsh › sudo rm -rf ./build
```

Each line is the time, the user, the program that started it › the program and its arguments. It reads
`sudo eslogger exec`, Apple's Endpoint Security logger, so it sees everything that runs, also what
starts in the background.

One Python file, no dependencies. Python 3.9 or later is enough, so the `python3` from Apple's Command Line
Tools works (`xcode-select --install` if `python3` asks you to install them).

## Requirements

- macOS 13 (Ventura) or later, which ships `eslogger`
- an administrator account (eslogger runs with sudo)
- Full Disk Access for your terminal app: System Settings → Privacy & Security → Full Disk Access

## Install

```bash
curl -fsSLO https://raw.githubusercontent.com/tewa1884/execwatch/main/execwatch
chmod +x execwatch
./execwatch --check
```

`--check` shows, without asking for a password, whether macOS, eslogger and Full Disk Access are in
place, and what to do about anything marked ✗. Then run `./execwatch`. To run it as plain `execwatch`, move it to a
folder in your `PATH`, for example `sudo mkdir -p /usr/local/bin && sudo mv execwatch /usr/local/bin/`.

## Use

```bash
execwatch                          # live; asks for your sudo password first
execwatch -f "git -status"         # start with a filter
execwatch -m "sudo curl" --terminal
execwatch --all                    # show the background noise too
execwatch | grep curl              # plain lines when the output is not a terminal
```

In the live view an eye, `<( ◉ )>`, sits in the top line; it closes while paused.

Keys in the live view:

| key | |
|---|---|
| `/` | filter: words that must appear, `-word` must not |
| `m` | mark: lines that light up, nothing is hidden |
| `r` `u` `t` | only root · only your programs · only programs started from a terminal |
| `a` | show or hide the noise |
| `v` | switch style: A calm neon, B compact, C table |
| `s` | save filter, mark and style to the config file |
| `space` `c` `?` `q` | pause · clear · help · quit |

Fields limit a word to one column: `user:root`, `from:zsh` (the program that started it), `prog:git`,
`arg:--force`, `path:/usr/local/` (the program's path starts with this). `execwatch --help` has the rest.

## Save and replay

```bash
execwatch --save today.jsonl       # watch as usual, and save every event
execwatch --file today.jsonl       # later: replay it, with any filter you like
```

`--save` writes every line from eslogger to the file, whatever the filter or noise rules, while you watch.
A new file is readable only by you, since it holds the arguments of every program that starts, root's
too, and passwords or tokens given on a command line end up there. An existing file is appended to, never
overwritten, and the status line shows `● saving`. Each event is a
few kB of JSON, so a busy Mac fills tens of MB an hour.

## Feed for other tools

```bash
execwatch --feed ~/.local/share/execwatch/feed.jsonl
```

`--feed` writes one short line per program start that is not noise, for another program to follow:

```
{"name":"git"}
```

Only the name: no arguments, path or user. The noise rules apply; filters and `--all` do not. The file
stays under 1 MB: when a line would take it past that, the file is emptied and writing goes on from the
start, so a reader that finds it shorter than before should continue from its new end. A new file is
readable only by you. An existing file that is not empty and is not a feed (a `--save` file, say) is left
alone, and execwatch stops with a message.

## Noise

Apple's own background programs start all the time. By default these count as noise and are hidden until
you press `a`:

- everything under `/System/`, `/usr/libexec/`, `/usr/sbin/` and `/Library/Apple/`
- the Simulator's processes under `/Library/Developer/CoreSimulator/`

```bash
execwatch --init-config
```

writes `~/.config/execwatch/config` with those rules turned on and a list of candidates turned off, such as
other vendors' updaters, Xcode's tools and browser renderer processes. Remove the `#` in front of a rule to
turn it on, and add one to turn it off. One rule per line:

```
noise = path:/System/
noise = path:/Library/Application Support/
# noise = from:xpcproxy
```

Two kinds of program are never noise, whatever the rules: anything started from a terminal, and
interpreters and shells (`ruby`, `python`, `perl`, `osascript`, `sh`, `zsh`, …). Otherwise a script could
hide behind Apple's own interpreter.

## What it is not

execwatch is a way to watch what your Mac is doing. It is not a security monitor. Noise is hidden on purpose,
and rules on a name (`prog:`, `from:`) match any program with that name. `path:` rules under folders that
only root can write to cannot be faked that way. If you want to see everything, use `--all` or press `a`.

## Tests

```bash
test/run
```

The tests use synthetic eslogger output (`test/fixtures`), golden files for `--file` runs, and the live
view driven in a pseudo-terminal. They need Python 3.12 or later and do not run the real eslogger.

## License

MIT, see [LICENSE](LICENSE).
