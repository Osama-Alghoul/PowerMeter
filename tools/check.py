"""Quick check: what can this computer measure? (called by install.sh; works on Windows, macOS and Linux)"""
import glob
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "app"))
os.environ.setdefault("METER_DATA", os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "data"))

import contextlib  # noqa: E402
import io  # noqa: E402

with contextlib.redirect_stdout(io.StringIO()):          # init messages from parts that are missing
    import sampler
    s = sampler.Sampler()
    d = s.describe()

print("  What this computer can measure:")
if d["cpu_meter"]:
    print("   [OK] CPU power counter found  -> accurate CPU readings")
elif sys.platform.startswith("linux") and glob.glob("/sys/class/powercap/intel-rapl:*/energy_uj"):
    print("   [!]  CPU power counter exists but only root can read it  -> CPU power will be ESTIMATED from usage.")
    print("        To allow it (optional, see README):  sudo chmod o+r /sys/class/powercap/intel-rapl:*/energy_uj")
elif sys.platform == "darwin":
    print("   [i]  macOS does not share CPU power without sudo  -> CPU power will be ESTIMATED from usage.")
else:
    print("   [!]  No CPU power counter  -> CPU power will be ESTIMATED from usage.")
if d["battery"]:
    print("   [OK] Battery found  -> exact readings while on battery, health report")
else:
    print("   [i]  No battery (desktop)  -> treated as always plugged in; battery tab will be empty.")
if d["nvidia"]:
    print("   [OK] NVIDIA graphics card found  -> GPU power measured")
else:
    print("   [i]  No NVIDIA card  -> GPU power not counted (integrated graphics are inside the CPU figure).")
print("   For best accuracy later: plug the computer into a smart plug / watt meter and use the Calibrate box in the Device tab.")
