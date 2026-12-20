"""
كرت NVIDIA: قراءة السحب والاستخدام والحرارة من مكتبة NVML داخل نفس العملية (ويندوز ولينكس)،
وإلا من nvidia-smi. مشترك بين sampler_win و sampler_linux.
"""
import ctypes
import os
import shutil
import subprocess
import sys

NO_FLAGS = getattr(subprocess, "CREATE_NO_WINDOW", 0)

if sys.platform == "win32":
    NVML_PATHS = [os.path.join(os.environ.get("SystemRoot", r"C:\Windows"), "System32", "nvml.dll"),
                  os.path.join(os.environ.get("ProgramFiles", r"C:\Program Files"), "NVIDIA Corporation", "NVSMI", "nvml.dll")]
else:
    NVML_PATHS = ["libnvidia-ml.so.1", "libnvidia-ml.so"]


class _NvUtil(ctypes.Structure):
    _fields_ = [("gpu", ctypes.c_uint), ("memory", ctypes.c_uint)]


class Nvml:
    """قراءة الكرت من مكتبة NVIDIA داخل نفس العملية (بدل تشغيل nvidia-smi كل مرة)."""

    def __init__(self):
        self.lib, self.dev = None, None
        for path in NVML_PATHS:
            if os.sep in path and not os.path.isfile(path):       # ويندوز: مسار كامل. لينكس: اسم المكتبة واللودر بيلاقيها
                continue
            try:
                self.lib = ctypes.CDLL(path)
                break
            except OSError:
                continue
        if self.lib is None:
            raise OSError("NVML library not found")

    def _start(self):
        if self.dev is not None:
            return True
        if self.lib.nvmlInit_v2() != 0:
            return False
        h = ctypes.c_void_p()
        if self.lib.nvmlDeviceGetHandleByIndex_v2(0, ctypes.byref(h)) != 0:
            self.lib.nvmlShutdown()
            return False
        self.dev = h
        return True

    def release(self):
        """لما الكرت ينام نفلت المكتبة، عشان ما نضل ماسكينه."""
        if self.dev is not None:
            self.dev = None
            self.lib.nvmlShutdown()

    def read(self):
        if not self._start():
            return None
        mw, util, temp = ctypes.c_uint(), _NvUtil(), ctypes.c_uint()
        if self.lib.nvmlDeviceGetPowerUsage(self.dev, ctypes.byref(mw)) != 0:
            self.release()
            return None
        self.lib.nvmlDeviceGetUtilizationRates(self.dev, ctypes.byref(util))
        self.lib.nvmlDeviceGetTemperature(self.dev, 0, ctypes.byref(temp))
        return mw.value / 1000.0, float(util.gpu), float(temp.value)


def smi_read():
    exe = shutil.which("nvidia-smi")
    if not exe:
        return None
    try:
        out = subprocess.run([exe, "--query-gpu=power.draw,utilization.gpu,temperature.gpu", "--format=csv,noheader,nounits"],
                             capture_output=True, text=True, timeout=10, creationflags=NO_FLAGS).stdout
        p = [x.strip() for x in out.splitlines()[0].split(",")]
        return float(p[0]), float(p[1]), float(p[2])
    except (OSError, ValueError, IndexError, subprocess.SubprocessError):
        return None
