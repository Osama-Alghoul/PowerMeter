"""
القياس على ماك (بدون sudo وبدون مكتبات إضافية):
  cpu_util           ← host_statistics من النظام (ماك ما بيعطي طاقة المعالج بدون sudo، فبنحسبها من الاستخدام)
  online, charging, discharging, discharge_mw, charge_mw, battery_pct
                     ← ioreg (AppleSmartBattery): الشاحن، والتيار والفولت من البطارية
السطوع والكرت مش متاحين بدون صلاحيات، فمفاتيحهم بتنحذف والحساب بيتصرّف.
"""
import ctypes
import ctypes.util
import plistlib
import subprocess
import time

NO_VALUE = -2147483648
HOST_CPU_LOAD_INFO = 3


def _signed(v):
    """ioreg بيكتب الأرقام السالبة كـ unsigned 64-bit."""
    v = int(v or 0)
    return v - 2 ** 64 if v >= 2 ** 63 else v


def ioreg_battery(text=None):
    """قاموس AppleSmartBattery، أو None (ماك مكتبي). text للاختبارات."""
    if text is None:
        try:
            text = subprocess.run(["ioreg", "-r", "-c", "AppleSmartBattery", "-a"], capture_output=True, timeout=10).stdout
        except (OSError, subprocess.SubprocessError):
            return None
    if not text or not text.strip():
        return None
    try:
        items = plistlib.loads(text if isinstance(text, bytes) else text.encode())
    except Exception:
        return None
    return items[0] if isinstance(items, list) and items else None


# ───────────────────────── المعالج ─────────────────────────
class Cpu:
    metered = False

    def __init__(self):
        lib = ctypes.CDLL(ctypes.util.find_library("System") or "/usr/lib/libSystem.B.dylib")
        lib.mach_host_self.restype = ctypes.c_uint
        lib.host_statistics.argtypes = [ctypes.c_uint, ctypes.c_int, ctypes.POINTER(ctypes.c_uint * 4), ctypes.POINTER(ctypes.c_uint)]
        self.lib, self.host = lib, lib.mach_host_self()
        self.prev = self._ticks()
        if self.prev is None:
            raise OSError("host_statistics failed")

    def _ticks(self):
        buf, n = (ctypes.c_uint * 4)(), ctypes.c_uint(4)      # user, system, idle, nice
        if self.lib.host_statistics(self.host, HOST_CPU_LOAD_INFO, ctypes.byref(buf), ctypes.byref(n)) != 0:
            return None
        return sum(buf), buf[2]

    def read(self, o):
        o["ts"] = int(time.time() * 1000)
        cur = self._ticks()
        if cur and self.prev:
            dt, di = (cur[0] - self.prev[0]) % 2 ** 32, (cur[1] - self.prev[1]) % 2 ** 32
            if dt > 0:
                o["cpu_util"] = min(100.0, max(0.0, 100.0 * (dt - di) / dt))
        self.prev = cur or self.prev


# ───────────────────────── البطارية والشاحن ─────────────────────────
class Battery:
    def __init__(self, source=ioreg_battery):
        self.source = source
        self.present = source() is not None

    def read(self, o):
        b = self.source()
        if not b:
            return
        online = bool(b.get("ExternalConnected"))
        amps = _signed(b.get("InstantAmperage", b.get("Amperage")))         # ملي أمبير، سالب = تفريغ
        volts = int(b.get("Voltage") or 0)                                    # ملي فولت
        charging = bool(b.get("IsCharging")) and amps > 0
        discharging = not online and amps < 0
        o.update(online=online, charging=charging, discharging=discharging)
        if volts:
            mw = abs(amps) * volts / 1000.0
            o["discharge_mw"] = mw if discharging else 0.0
            o["charge_mw"] = mw if charging else 0.0
        else:
            o["discharge_mw"] = o["charge_mw"] = NO_VALUE
        cur, mx = b.get("CurrentCapacity"), b.get("MaxCapacity")
        if cur is not None and mx:
            o["battery_pct"] = min(100.0, 100.0 * cur / mx)                  # Apple Silicon: نسبة جاهزة؛ Intel: mAh

    def health(self):
        b = self.source()
        if not b:
            return None
        design = int(b.get("DesignCapacity") or 0)                            # mAh
        full = int(b.get("AppleRawMaxCapacity") or 0) or int(b.get("MaxCapacity") or 0)
        if not design or full <= 100 < design:                                # MaxCapacity كنسبة بس: ما بتنفع
            return None
        v = (int(b.get("Voltage") or 0) or 11400) / 1000.0                    # mAh × V = mWh
        return {"design_mwh": int(design * v), "full_mwh": int(full * v), "health_pct": full / design * 100.0,
                "cycles": int(b.get("CycleCount") or 0) or None}


# ───────────────────────── المجموع ─────────────────────────
class Sampler:
    def __init__(self, battery_source=ioreg_battery):
        self.cpu = _safe(Cpu)
        self.battery = _safe(Battery, battery_source)
        self.gpu = self.bright = None

    def describe(self):
        return {"cpu_meter": False, "battery": bool(self.battery and self.battery.present), "nvidia": False, "brightness": False}

    def read(self):
        o = {}
        for part in (self.cpu, self.battery):
            if part:
                try:
                    part.read(o)
                except Exception as e:
                    print("sampler part error:", type(part).__name__, type(e).__name__, e)
        o.setdefault("ts", int(time.time() * 1000))
        return o

    def battery_health(self):
        return self.battery.health() if self.battery else None


def _safe(cls, *args):
    try:
        return cls(*args)
    except Exception as e:
        print("sampler init:", cls.__name__, type(e).__name__, e)
        return None
