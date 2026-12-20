"""قائمة العمليات ووقت المعالج لكل وحدة، والبرنامج الأمامي — على لينكس (/proc) وماك (ps).

نفس شكل procs_win: {pid: (اسم البرنامج، وقت المعالج المتراكم بوحدة 100ns)}.
"""
import os
import re
import shutil
import subprocess
import sys

IS_MAC = sys.platform == "darwin"
PROC = "/proc"
try:
    CLK_TCK = os.sysconf("SC_CLK_TCK")
except (AttributeError, ValueError, OSError):
    CLK_TCK = 100


def parse_stat(text):
    """سطر /proc/<pid>/stat → (الاسم، utime+stime بالـ ticks). الاسم ممكن يكون فيه مسافات وأقواس."""
    a, b = text.index("("), text.rindex(")")
    f = text[b + 2:].split()
    return text[a + 1:b], int(f[11]) + int(f[12])          # الحقول 14 و 15


def snapshot_linux(proc_root=PROC):
    out = {}
    for d in os.listdir(proc_root):
        if not d.isdigit():
            continue
        try:
            with open(os.path.join(proc_root, d, "stat"), "r", encoding="utf-8", errors="replace") as f:
                name, ticks = parse_stat(f.read())
        except (OSError, ValueError, IndexError):           # العملية خلصت بالنص
            continue
        out[int(d)] = (name, ticks * 10_000_000 // CLK_TCK)
    return out


def parse_cputime(text):
    """وقت ps: [أيام-][ساعات:]دقائق:ثواني[.كسور] → ثواني."""
    days = 0
    if "-" in text:
        d, text = text.split("-", 1)
        days = int(d)
    secs = 0.0
    for part in text.split(":"):
        secs = secs * 60 + float(part)
    return days * 86400 + secs


def parse_ps(text):
    out = {}
    for line in text.splitlines():
        parts = line.split(None, 2)
        if len(parts) < 3 or not parts[0].isdigit():
            continue
        try:
            t = parse_cputime(parts[1])
        except ValueError:
            continue
        pid = int(parts[0])
        if pid:
            out[pid] = (os.path.basename(parts[2].strip()) or parts[2].strip(), int(t * 1e7))
    return out


def snapshot_ps():
    try:
        text = subprocess.run(["ps", "-A", "-o", "pid=,time=,comm="], capture_output=True, text=True, timeout=10).stdout
    except (OSError, subprocess.SubprocessError):
        return {}
    return parse_ps(text)


def snapshot():
    if not IS_MAC and os.path.isdir(PROC):
        return snapshot_linux()
    return snapshot_ps()


# ───────────────────────── البرنامج الأمامي ─────────────────────────
def _run(args):
    try:
        return subprocess.run(args, capture_output=True, text=True, timeout=3).stdout
    except (OSError, subprocess.SubprocessError):
        return ""


def _front_pid_mac():
    asn = _run(["lsappinfo", "front"]).strip()
    if not asn:
        return None
    m = re.search(r'"pid"\s*=\s*(\d+)', _run(["lsappinfo", "info", "-only", "pid", asn]))
    return int(m.group(1)) if m else None


def _front_pid_x11():
    """X11 بس (وايلاند ما بيسمح لبرنامج يعرف النافذة الأمامية)."""
    if not os.environ.get("DISPLAY"):
        return None
    if shutil.which("xdotool"):
        out = _run(["xdotool", "getactivewindow", "getwindowpid"]).strip()
        return int(out) if out.isdigit() else None
    if shutil.which("xprop"):
        m = re.search(r"window id # (0x[0-9a-fA-F]+)", _run(["xprop", "-root", "_NET_ACTIVE_WINDOW"]))
        if m:
            m = re.search(r"= (\d+)", _run(["xprop", "-id", m.group(1), "_NET_WM_PID"]))
            return int(m.group(1)) if m else None
    return None


def foreground(snap):
    """اسم البرنامج اللي عليه التركيز الآن (فقط الاسم)، أو None إذا النظام ما بيسمح نعرفه."""
    try:
        pid = _front_pid_mac() if IS_MAC else _front_pid_x11()
    except Exception:
        return None
    item = snap.get(pid) if pid else None
    return item[0] if item else None
