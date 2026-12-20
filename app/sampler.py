"""
القياس من الجهاز: بيختار طريقة القراءة حسب نظام التشغيل.
  ويندوز : sampler_win.py   (PDH + درايفر البطارية + NVML)
  لينكس  : sampler_linux.py (/proc و /sys: RAPL، power_supply، backlight + NVML)
  ماك    : sampler_mac.py   (ioreg للبطارية والشاحن + نسبة استخدام المعالج)

كل واحد بيرجع قاموس بنفس المفاتيح (شوف sampler_win.py)، فباقي البرنامج ما بيفرق معه النظام.
"""
import sys

if sys.platform == "win32":
    from sampler_win import Sampler
elif sys.platform == "darwin":
    from sampler_mac import Sampler
else:
    from sampler_linux import Sampler

KEYS = {"ts", "cpu_pwh", "cpu_mw", "cpu_util", "online", "charging", "discharging", "discharge_mw", "charge_mw",
        "battery_pct", "gpu_w", "gpu_util", "gpu_temp", "gpu_sleep", "brightness"}

__all__ = ["Sampler", "KEYS"]

if __name__ == "__main__":                       # تجربة سريعة: python app/sampler.py
    import json
    import time
    s = Sampler()
    print("parts:", s.describe() if hasattr(s, "describe") else "")
    print("battery health:", s.battery_health())
    for _ in range(4):
        print(json.dumps(s.read()))
        time.sleep(2)
