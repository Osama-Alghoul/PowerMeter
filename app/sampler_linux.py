"""
القياس على لينكس من /proc و /sys (بدون أي مكتبة إضافية وبدون صلاحيات root):
  cpu_pwh, cpu_mw    ← عدّاد RAPL بـ /sys/class/powercap (Intel، و AMD من كيرنل 5.8). من كيرنل 5.10 بيحتاج إذن
                       قراءة (شوف AGENTS.md / README)؛ إذا مش متاح بنحسب المعالج من نسبة الاستخدام مثل ويندوز
  cpu_util           ← /proc/stat
  online, charging, discharging, discharge_mw, charge_mw, battery_pct
                     ← /sys/class/power_supply (البطارية والشاحن)
  gpu_*              ← NVIDIA عبر libnvidia-ml (وإلا nvidia-smi)، وما نصحّي الكرت إذا نايم (runtime_status)
  brightness         ← /sys/class/backlight
"""
import glob
import os
import shutil
import time

from nvidia import Nvml, smi_read

NO_VALUE = -2147483648
PWH_PER_UJ = 1e12 / 3.6e9          # 1 ميكروجول = 277.78 بيكوواط ساعة
RAPL_SEP = ":"                     # intel-rapl:0 (الاختبارات على ويندوز بتغيّره لأن «:» ممنوعة بأسماء الملفات)


def _read(path, cast=str):
    try:
        with open(path, "r", encoding="ascii", errors="replace") as f:
            return cast(f.read().strip())
    except (OSError, ValueError):
        return None


# ───────────────────────── المعالج ─────────────────────────
class Cpu:
    def __init__(self, sys_root="/sys", proc_root="/proc"):
        self.stat = os.path.join(proc_root, "stat")
        self.zones = []                               # [(مسار energy_uj، أقصى قيمة قبل ما يلفّ)]
        for z in sorted(glob.glob(os.path.join(sys_root, "class/powercap/intel-rapl" + RAPL_SEP + "*"))):
            name = _read(os.path.join(z, "name")) or ""
            if os.path.basename(z).count(RAPL_SEP) == 1 and name.startswith("package"):   # الحزمة كاملة، مش الأجزاء
                e = os.path.join(z, "energy_uj")
                if _read(e, int) is not None:         # من كيرنل 5.10: للـ root بس افتراضياً
                    self.zones.append((e, _read(os.path.join(z, "max_energy_range_uj"), int) or 2 ** 32))
        self.last_uj = [None] * len(self.zones)
        self.total_uj, self.last_t = 1.0, None        # تراكمي ما بيلفّ (يبدأ فوق الصفر زي ويندوز)
        self.prev_stat = self._jiffies()
        if self.prev_stat is None and not self.zones:
            raise OSError("no /proc/stat")

    @property
    def metered(self):
        return bool(self.zones)

    def _jiffies(self):
        line = (_read(self.stat) or "").split("\n", 1)[0]
        if not line.startswith("cpu "):
            return None
        v = [int(x) for x in line.split()[1:]]
        idle = v[3] + (v[4] if len(v) > 4 else 0)     # idle + iowait
        return sum(v[:8]), idle                        # بدون guest (محسوبة جوّا user)

    def read(self, o):
        now = time.time()
        o["ts"] = int(now * 1000)
        if self.zones:
            got = 0.0
            for i, (path, rng) in enumerate(self.zones):
                v = _read(path, int)
                if v is None:
                    continue
                if self.last_uj[i] is not None:
                    got += v - self.last_uj[i] if v >= self.last_uj[i] else v + rng - self.last_uj[i]   # العدّاد لفّ
                self.last_uj[i] = v
            self.total_uj += got
            o["cpu_pwh"] = self.total_uj * PWH_PER_UJ
            if self.last_t is not None and now > self.last_t:
                o["cpu_mw"] = got / (now - self.last_t) / 1000.0           # ميكروواط → ملي واط
            self.last_t = now
        cur = self._jiffies()
        if cur and self.prev_stat:
            dt, di = cur[0] - self.prev_stat[0], cur[1] - self.prev_stat[1]
            if dt > 0:
                o["cpu_util"] = min(100.0, max(0.0, 100.0 * (dt - di) / dt))
        self.prev_stat = cur or self.prev_stat


# ───────────────────────── البطارية والشاحن ─────────────────────────
ADAPTER_TYPES = {"Mains", "USB", "USB_C", "USB_PD", "USB_PD_DRP", "BrickID", "Wireless"}


class Battery:
    def __init__(self, sys_root="/sys"):
        self.root = os.path.join(sys_root, "class/power_supply")
        self.batteries, self.adapters = [], []
        for d in sorted(glob.glob(os.path.join(self.root, "*"))):
            kind = _read(os.path.join(d, "type"))
            if kind == "Battery" and (_read(os.path.join(d, "scope")) or "System") != "Device":   # مش بطارية الماوس
                self.batteries.append(d)
            elif kind in ADAPTER_TYPES and os.path.exists(os.path.join(d, "online")):
                self.adapters.append(d)

    def _rate_mw(self, d):
        """سرعة الشحن/التفريغ بالملي واط (موجبة دايماً)، أو None."""
        p = _read(os.path.join(d, "power_now"), int)                # ميكروواط
        if p is not None:
            return abs(p) / 1000.0
        i, v = _read(os.path.join(d, "current_now"), int), _read(os.path.join(d, "voltage_now"), int)
        if i is not None and v is not None:
            return abs(i) * v / 1e9                                  # µA × µV = pW → mW
        return None

    def read(self, o):
        if self.adapters:
            o["online"] = any(_read(os.path.join(d, "online"), int) == 1 for d in self.adapters)
        if not self.batteries:
            return
        status = [(_read(os.path.join(d, "status")) or "Unknown") for d in self.batteries]
        charging, discharging = "Charging" in status, "Discharging" in status
        o["charging"], o["discharging"] = charging, discharging
        if "online" not in o:
            o["online"] = not discharging
        rates = [self._rate_mw(d) for d in self.batteries]
        if all(r is None for r in rates):
            o["discharge_mw"] = o["charge_mw"] = NO_VALUE
        else:
            rate = sum(r for r in rates if r is not None)
            o["discharge_mw"] = rate if discharging else 0.0
            o["charge_mw"] = rate if charging else 0.0
        now = [_read(os.path.join(d, "energy_now"), int) for d in self.batteries]
        full = [_read(os.path.join(d, "energy_full"), int) for d in self.batteries]
        if all(now) and all(full) and sum(full) > 0:
            o["battery_pct"] = min(100.0, 100.0 * sum(now) / sum(full))
        else:
            caps = [c for c in (_read(os.path.join(d, "capacity"), int) for d in self.batteries) if c is not None]
            if caps:
                o["battery_pct"] = float(sum(caps)) / len(caps)

    def health(self):
        design = full = 0.0
        cycles = None
        for d in self.batteries:
            ed, ef = _read(os.path.join(d, "energy_full_design"), int), _read(os.path.join(d, "energy_full"), int)
            if ed and ef:                                            # ميكروواط ساعة
                design, full = design + ed / 1000.0, full + ef / 1000.0
            else:
                cd, cf = _read(os.path.join(d, "charge_full_design"), int), _read(os.path.join(d, "charge_full"), int)
                v = _read(os.path.join(d, "voltage_min_design"), int) or _read(os.path.join(d, "voltage_now"), int)
                if cd and cf and v:                                  # ميكروأمبير ساعة × ميكروفولت
                    design, full = design + cd * v / 1e9, full + cf * v / 1e9
            c = _read(os.path.join(d, "cycle_count"), int)
            if c:
                cycles = (cycles or 0) + c
        if not design:
            return None
        return {"design_mwh": int(design), "full_mwh": int(full), "health_pct": full / design * 100.0, "cycles": cycles}


# ───────────────────────── سطوع الشاشة ─────────────────────────
class Brightness:
    PREFER = {"firmware": 0, "platform": 1, "raw": 2}

    def __init__(self, sys_root="/sys"):
        found = []
        for d in glob.glob(os.path.join(sys_root, "class/backlight/*")):
            if (_read(os.path.join(d, "max_brightness"), int) or 0) > 0:
                found.append((self.PREFER.get(_read(os.path.join(d, "type")), 3), d))
        if not found:
            raise OSError("no backlight")
        self.dir = sorted(found)[0][1]

    def read(self, online=None):
        b, m = _read(os.path.join(self.dir, "actual_brightness"), int), _read(os.path.join(self.dir, "max_brightness"), int)
        if b is None:
            b = _read(os.path.join(self.dir, "brightness"), int)
        return round(100.0 * b / m, 1) if b is not None and m else None


# ───────────────────────── كرت NVIDIA ─────────────────────────
def nvidia_pci(sys_root="/sys"):
    """مجلد كرت NVIDIA على الـ PCI (للنوم/الصحيان)، أو None."""
    for d in sorted(glob.glob(os.path.join(sys_root, "bus/pci/devices/*"))):
        if _read(os.path.join(d, "vendor")) == "0x10de" and (_read(os.path.join(d, "class")) or "").startswith("0x03"):
            return d
    return None


class Gpu:
    IDLE_EVERY = 10.0           # الكرت صاحي بس فاضي: نسأله كل 10 ثواني بس عشان نخلّيه ينام

    def __init__(self, sys_root="/sys"):
        self.pci = nvidia_pci(sys_root)
        try:
            self.nvml = Nvml()
        except OSError:
            self.nvml = None
        self.has_smi = bool(shutil.which("nvidia-smi"))
        if not (self.pci or self.nvml or self.has_smi):
            raise OSError("no NVIDIA GPU")
        self.last, self.at = None, -1e9

    def sleeping(self):
        return bool(self.pci) and _read(os.path.join(self.pci, "power/runtime_status")) == "suspended"

    def read(self, o):
        if self.sleeping():                                # نايم: سحبه ≈ صفر، وما نسأله لأن السؤال بيصحّيه
            o.update(gpu_w=0.0, gpu_util=0.0, gpu_sleep=True)
            if self.nvml:
                self.nvml.release()
            return
        if not (self.nvml or self.has_smi):
            return
        now = time.monotonic()
        if self.last is None or self.last[1] > 0 or now - self.at >= self.IDLE_EVERY:
            g = self.nvml.read() if self.nvml else None
            if g is None and self.has_smi:
                g = smi_read()
            if g is not None:
                self.last, self.at = g, now
        if self.last:
            o["gpu_w"], o["gpu_util"], o["gpu_temp"] = self.last


# ───────────────────────── المجموع ─────────────────────────
class Sampler:
    BRIGHT_EVERY = 5

    def __init__(self, sys_root="/sys", proc_root="/proc"):
        self.cpu = _safe(Cpu, sys_root, proc_root)
        self.battery = _safe(Battery, sys_root)
        self.bright = _safe(Brightness, sys_root)
        self.gpu = _safe(Gpu, sys_root)
        self.n, self.b = 0, None

    def describe(self):
        return {"cpu_meter": bool(self.cpu and self.cpu.metered), "battery": bool(self.battery and self.battery.batteries),
                "nvidia": bool(self.gpu), "brightness": bool(self.bright)}

    def read(self):
        o = {}
        for part in (self.cpu, self.battery, self.gpu):
            if part:
                try:
                    part.read(o)
                except Exception as e:                    # قطعة وحدة خربت: الباقي بيكمل
                    print("sampler part error:", type(part).__name__, type(e).__name__, e)
        o.setdefault("ts", int(time.time() * 1000))
        if self.bright and self.n % self.BRIGHT_EVERY == 0:
            try:
                self.b = self.bright.read(o.get("online"))
            except Exception:
                self.b = None
        if self.b is not None:
            o["brightness"] = self.b
        self.n += 1
        return o

    def battery_health(self):
        return self.battery.health() if self.battery else None


def _safe(cls, *args):
    try:
        return cls(*args)
    except Exception as e:
        print("sampler init:", cls.__name__, type(e).__name__, e)
        return None
