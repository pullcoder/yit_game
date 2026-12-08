"""게임 설정 (settings.json 에 저장)"""
import json

from .assets import ROOT

FILE = ROOT / 'settings.json'
DEFAULTS = dict(master=80, music=60, sfx=90, shake=True, numbers=True, fullscreen=False, fps=False)


class Settings:
    def __init__(self):
        self.data = dict(DEFAULTS)
        try:
            loaded = json.loads(FILE.read_text(encoding='utf-8'))
            for k, v in loaded.items():
                if k in DEFAULTS and type(v) is type(DEFAULTS[k]):
                    self.data[k] = v
        except Exception:
            pass

    def __getitem__(self, key):
        return self.data[key]

    def __setitem__(self, key, value):
        self.data[key] = value
        self.save()

    def step(self, key, delta, lo=0, hi=100, inc=10):
        self[key] = max(lo, min(hi, self.data[key] + delta * inc))

    def toggle(self, key):
        self[key] = not self.data[key]

    def save(self):
        try:
            FILE.write_text(json.dumps(self.data, ensure_ascii=False, indent=2), encoding='utf-8')
        except Exception:
            pass
