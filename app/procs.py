"""
توزيع الاستهلاك على البرامج (تقدير) وتتبّع البرنامج الأمامي.

الفكرة: طاقة المعالج فوق "القاع" (أقل سحب معتاد وهو خامل) تُوزّع على البرامج حسب حصة كل برنامج من وقت المعالج.
طاقة الكرت فوق قاعها تُنسب للبرنامج الأمامي (قراءة الكرت لكل برنامج مكلفة جداً).
الباقي (الخامل والشاشة والشحن وفقد الشاحن) يظل تحت "النظام".
"""
import sys
from collections import deque
from datetime import datetime

import accounting as acc

if sys.platform == "win32":
    from procs_win import foreground, snapshot, snapshot_toolhelp  # noqa: F401
else:
    from procs_posix import foreground, snapshot  # noqa: F401

MIN_BASE_SAMPLES = 30


class Attributor:
    def __init__(self, store, snapshot_fn=snapshot, foreground_fn=foreground):
        self.store = store
        self.snapshot = snapshot_fn          # قابلة للاستبدال بالاختبارات
        self.foreground = foreground_fn
        self.prev = None
        self.cpu_hist = deque(maxlen=300)
        self.gpu_hist = deque(maxlen=300)

    @staticmethod
    def _base(hist):
        """قاع السحب: الشريحة العاشرة الأدنى من القراءات الأخيرة."""
        if len(hist) < MIN_BASE_SAMPLES:
            return min(hist) if hist else 0.0
        return sorted(hist)[len(hist) // 10]

    def step(self, info):
        """يُستدعى بعد كل فترة قياس. يرجع {'apps': {برنامج: واط ساعة}, 'fg': اسم البرنامج الأمامي}."""
        snap = self.snapshot()
        fg = self.foreground(snap)
        dt = info["dt"]
        self.cpu_hist.append(info["cpu_w"])
        self.gpu_hist.append(info["gpu_w"])
        apps = {}

        prev, self.prev = self.prev, snap
        if prev:
            deltas = {}
            for pid, (name, t) in snap.items():
                p = prev.get(pid)
                if p and p[0] == name and t > p[1]:
                    deltas[name] = deltas.get(name, 0.0) + (t - p[1]) / 1e7
            total = sum(deltas.values())
            dyn_wh = max(0.0, info["cpu_w"] - self._base(self.cpu_hist)) * dt / 3600.0
            if total > 0 and dyn_wh > 0:
                for name, d in deltas.items():
                    apps[name] = dyn_wh * d / total

        if fg and (info["gpu_util"] or 0) >= 5:
            gpu_dyn = max(0.0, info["gpu_w"] - self._base(self.gpu_hist)) * dt / 3600.0
            if gpu_dyn > 0:
                apps[fg] = apps.get(fg, 0.0) + gpu_dyn

        hour = acc.hour_key(datetime.fromtimestamp(info["t1"]))
        for app, wh in apps.items():
            self.store.add_app(hour, app, wh)
        if fg:
            self.store.add_app(hour, fg, 0.0, fg_sec=dt, fg_wh=info["total_wh"])
        top = max(apps, key=apps.get) if apps else None
        with acc.lock:
            acc.live["top_app"] = top
            acc.live["fg_app"] = fg
        return {"apps": apps, "fg": fg}
