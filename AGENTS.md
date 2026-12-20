# AGENTS.md

Guide for coding agents (and humans) working on **Power Meter**: a local app that estimates how much electricity a laptop/PC draws from the wall, every 2 seconds, and what it costs. It runs on Windows, macOS and Linux, needs no internet, and serves a dashboard on `http://127.0.0.1:8765`.

## Ground rules

- **Python standard library only.** No pip packages, no `requirements.txt`. OS APIs go through `ctypes`, `/proc`/`/sys` files or built-in commands (`ioreg`, `ps`, `powercfg`). Windows ships with an embedded Python, so a new dependency would break every install.
- **Python 3.10+** must keep working (macOS/Linux use whatever `python3` the user has). The bundled Windows runtime is 3.12.
- **Nothing leaves the machine** unless the user configured it (Telegram summary, smart plug on the LAN). The HTTP server binds to `127.0.0.1` and `Handler._allowed` rejects foreign `Host`/`Origin` headers: keep both checks.
- **User-facing text is Arabic (Levantine dialect)**: dashboard, alerts, README. Code comments are Arabic too; match the surrounding style. The install/stop/uninstall scripts print English (consoles often can't render Arabic).
- Keep files small and readable; the project is meant to be read by its users ("open source text you can read in full").

## Layout

```
app/
  meter.py          entry point: HTTP server + API, sampling loop, saver loop, tray startup
  accounting.py     turns raw samples into watts/Wh per hour; plugged vs battery logic, calibration
  store.py          SQLite (data/meter.db): per-second series, per-app energy, sessions
  analytics.py      daily/heatmap/compare/forecast/tips; battery health (powercfg fallback on Windows)
  alerts.py         budgets, high draw, daily Telegram summary; OS notifications
  procs.py          per-app attribution (Attributor) + dispatch to procs_win / procs_posix
  sessions.py, report.py, plug.py (Shelly/Tasmota smart plug), config.py (paths + config.json)
  sampler.py        dispatch: sampler_win | sampler_mac | sampler_linux
  sampler_win.py    PDH (RAPL energy counter), battery IOCTL, brightness, NVIDIA sleep state
  sampler_linux.py  /sys/class/powercap (RAPL), /proc/stat, /sys/class/power_supply, backlight, NVIDIA via PCI runtime_status
  sampler_mac.py    host_statistics (CPU %), ioreg AppleSmartBattery (battery/charger)
  nvidia.py         NVML via ctypes (nvml.dll / libnvidia-ml.so.1), nvidia-smi fallback
  procs_win.py      NtQuerySystemInformation process times, foreground window
  procs_posix.py    /proc/<pid>/stat (Linux), `ps` (macOS); foreground via lsappinfo (mac) / xdotool|xprop (X11)
  tray.py           Windows-only tray icon + mini window (pure Win32 ctypes)
  sampler.ps1       legacy Windows fallback sampler (used only if the native one fails)
  web/              dashboard (vanilla JS, no build step)
tests/test_all.py   the whole test suite (plain script, no pytest)
tools/              installer helpers, release build, autostart scripts
INSTALL.bat / UNINSTALL.bat / STOP.bat / run.bat / run-hidden.vbs    Windows
install.sh / uninstall.sh / stop.sh / run.sh, tools/*.sh             macOS + Linux (POSIX sh)
```

## The sample contract (most important invariant)

Every sampler's `Sampler.read()` returns a dict using **only** the keys in `sampler.KEYS`:

| key | meaning |
|---|---|
| `ts` | ms timestamp (int), always present |
| `cpu_pwh` | cumulative CPU package energy in **picowatt-hours**, monotonic (handle counter wrap inside the sampler) |
| `cpu_mw` | instantaneous CPU power, mW |
| `cpu_util` | 0–100 |
| `online` | on AC power. Omit if unknown: accounting treats "no info" as plugged in (desktops) |
| `charging`, `discharging` | bools |
| `discharge_mw`, `charge_mw` | positive mW, or `NO_VALUE` (-2147483648) if the battery reports no rate |
| `battery_pct` | 0–100 |
| `gpu_w`, `gpu_util`, `gpu_temp`, `gpu_sleep` | NVIDIA dGPU |
| `brightness` | 0–100 |

Rules:
- **Missing hardware = missing keys**, never fake zeros. `accounting._cpu_energy` falls back to a usage-based model when there is no `cpu_pwh`/`cpu_mw`.
- Each part (`Cpu`, `Battery`, `Gpu`, `Brightness`) is built with `_safe()` and read in its own `try`. One broken part must not stop the others.
- **Never wake a sleeping dGPU** to measure it: check the power state first (Windows: devnode power data; Linux: `power/runtime_status == "suspended"`), then report `gpu_w=0, gpu_sleep=True`.
- `Sampler.describe()` → `{"cpu_meter", "battery", "nvidia", "brightness"}`; `Sampler.battery_health()` → `{"design_mwh", "full_mwh", "health_pct", "cycles"}` or `None`.
- Process snapshots (`procs.snapshot()`) return `{pid: (name, cpu_time_in_100ns_units)}` on every OS, without pid 0.

Energy is only **counted while plugged in**. On battery the meter shows the draw and learns the "rest of the system" from the real discharge rate, so nothing is counted twice. Don't change that without updating the README's accuracy section.

## Platform notes

- **Windows**: the tray (`tray.py`) gives the number next to the clock, the mini window and notifications. `run-hidden.vbs` restarts the meter unless `data/stopped.flag` exists or the exit code is 3 (already running).
- **Linux/macOS**: no tray; the dashboard is the UI and alerts use `notify-send` / `osascript`, with the text passed as **arguments**, never spliced into a script. `tools/run-background.sh` does the restart job. Autostart is an XDG `.desktop` file (Linux) or a LaunchAgent plist (macOS) via `tools/autostart.sh on|off`.
- Linux RAPL `energy_uj` has been root-only since kernel 5.10 (PLATYPUS). Never chmod it automatically; the README documents the opt-in.
- macOS offers no unprivileged CPU power reading (`powermetrics` needs sudo), so the CPU is always modeled there.
- The server sets `SO_EXCLUSIVEADDRUSE` on Windows (stops two meters double counting) and `SO_REUSEADDR` elsewhere (POSIX already forbids two listeners). Exit code `3` = port busy = already running.
- `SIGTERM` (logout/shutdown) exits through `sys.exit` so the `atexit` save runs.

## Run and test

```sh
python tests/test_all.py        # Windows: python; macOS/Linux: python3. Must end with "N/N نجح" and exit 0
python app/sampler.py           # print what this machine measures, 4 raw samples
python tools/check.py           # the capability summary the installers show
python app/meter.py             # run in the foreground (Ctrl+C to stop); --no-tray to skip the Windows tray
```

- Tests use a temp `METER_DATA` folder and never touch real data. They run on every OS: the Linux and macOS parsers are tested against fake `/sys`/`/proc` trees and canned `ioreg`/`ps` output, so you can (and must) keep them green from Windows too. Test names are Arabic, like the rest.
- Add a test with every behavior change. The suite is one plain script built on `check(name, cond, detail)`.
- **Don't run `install.sh`/`INSTALL.bat` in the working copy**: it rewrites `config.json`, adds startup entries and starts a meter on port 8765. Test it in a throwaway copy with its own `config.json` port and `HOME`.

## Files and line endings

- `.bat`, `.vbs`, `.ps1` must stay **CRLF**; `.sh` must stay **LF** (enforced in `.gitattributes`). Keep `.sh` files executable in git (`git update-index --chmod=+x`), and still call them with `sh script.sh` in docs and launchers, since zip downloads lose the bit.
- Shell scripts are **POSIX sh** (dash, macOS bash 3.2): no arrays, no `[[ ]]`, no `local`. Check them with `sh -n`. Pass paths to Python as argv, never inside the `-c` code string.
- Runtime data lives in `data/` and `config.json`; both are git-ignored.

## Releases

`python tools/build_release.py` builds `dist/PowerMeter.zip` (Windows, with the embedded Python, SHA-256 checked) and `dist/PowerMeter-mac-linux.tar.gz` (no runtime, LF scripts, mode 755). Bump the version in `INSTALL.bat` (`DisplayVersion`) and add a line to the changelog in `README.md`.

## Commits

Conventional-ish prefixes as in the history: `feat:`, `fix:`, `docs:`, `test:`, `refactor:`. Work on a branch; `main` is the release branch.
