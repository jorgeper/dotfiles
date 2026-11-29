#!/usr/bin/env python3
# Claude Code status line:
#   📂 folder  🌱 branch●  │  🤖 model effort  │  🧠 context %  │  ⏳ usage limits
# One line when it fits the terminal; otherwise it breaks at a │ onto a second line.
import fcntl, json, os, re, struct, subprocess, sys, termios, time, unicodedata

try:
    d = json.load(sys.stdin)
except Exception:
    d = {}

R = "\033[0m"; DIM = "\033[2m"; BOLD = "\033[1m"
GREEN = "\033[32m"; YELLOW = "\033[33m"; RED = "\033[31m"
CYAN = "\033[36m"; MAGENTA = "\033[35m"; BLUE = "\033[34m"
SEP = f" {DIM}│{R} "


def level(p):
    return GREEN if p < 50 else YELLOW if p < 80 else RED


def git(d_, *args):
    try:
        return subprocess.run(["git", "-C", d_, "--no-optional-locks", *args],
                              capture_output=True, text=True, timeout=2)
    except Exception:
        return None


parts = []

# Folder and branch
ws = d.get("workspace") or {}
cwd = ws.get("current_dir") or d.get("cwd") or "."
name = cwd.rstrip("/").rsplit("/", 1)[-1] or "/"
loc = f"{BLUE}📂 {BOLD}{name}{R}"
r = git(cwd, "rev-parse", "--path-format=absolute", "--git-dir", "--git-common-dir", "--abbrev-ref", "HEAD")
if r and r.returncode == 0:
    lines = r.stdout.split("\n")
    gitdir, common, branch = (lines + ["", "", ""])[:3]
    if branch in ("HEAD", ""):
        s = git(cwd, "rev-parse", "--short", "HEAD")
        branch = s.stdout.strip() if s else "?"
    dq = git(cwd, "diff", "--quiet", "HEAD", "--")
    dirty = f"{YELLOW}●{R}" if dq and dq.returncode != 0 else ""
    loc += f"  {MAGENTA}🌱 {branch}{R}{dirty}"
    if gitdir != common:
        loc += f" {YELLOW}🌿 worktree{R}"
parts.append(loc)

# Model
model = (d.get("model") or {}).get("display_name") or "?"
effort = (d.get("effort") or {}).get("level")
m = f"🤖 {CYAN}{model}{R}"
if effort:
    m += f" {DIM}{effort}{R}"
parts.append(m)

# Context
cw = d.get("context_window") or {}
pct = cw.get("used_percentage")
if pct is not None:
    parts.append(f"🧠 {level(pct)}{pct:.0f}%{R}")


# Usage limits: whatever Claude Code reports (5-hour, week, per-model weeks).
def label(key):
    if key == "five_hour":
        return "5h"
    if key == "seven_day":
        return "week"
    if key.startswith("seven_day_"):
        return key[len("seven_day_"):].replace("_", " ").title() + " wk"
    return key.replace("_", " ")


def until(ts):
    if not ts:
        return ""
    left = ts - time.time()
    if left <= 0:
        return ""
    if left < 3600:
        return f"{int(left // 60)}m"
    if left < 86400:
        return f"{int(left // 3600)}h"
    return time.strftime("%a", time.localtime(ts))


limits = []
order = {"five_hour": 0, "seven_day": 1}
for key, v in sorted((d.get("rate_limits") or {}).items(), key=lambda kv: (order.get(kv[0], 2), kv[0])):
    if not isinstance(v, dict) or v.get("used_percentage") is None:
        continue
    p = v["used_percentage"]
    reset = until(v.get("resets_at"))
    s = f"{DIM}{label(key)}{R} {level(p)}{p:.0f}%{R}"
    if reset:
        s += f" {DIM}↻{reset}{R}"
    limits.append(s)
if limits:
    parts.append("⏳ " + "  ".join(limits))


def term_width():
    # stdout is a pipe, so ask the controlling terminal, then fall back to $COLUMNS.
    try:
        fd = os.open("/dev/tty", os.O_RDONLY | os.O_NOCTTY)
        try:
            cols = struct.unpack("HHHH", fcntl.ioctl(fd, termios.TIOCGWINSZ, b"\0" * 8))[1]
        finally:
            os.close(fd)
        if cols:
            return cols
    except Exception:
        pass
    try:
        return int(os.environ.get("COLUMNS", ""))
    except ValueError:
        return 80


def width(s):
    s = re.sub(r"\033\[[0-9;]*m", "", s)
    return sum(2 if unicodedata.east_asian_width(c) in "WF" else 1 for c in s)


# Claude Code indents the status line and truncates with "…" instead of wrapping.
avail = term_width() - 6
rows, cur = [], ""
for part in parts:
    joined = cur + SEP + part if cur else part
    if cur and width(joined) > avail:
        rows.append(cur)
        cur = part
    else:
        cur = joined
rows.append(cur)
print("\n".join(rows))
