"""한 번의 도전(런) 동안 유지되는 진행 상태: 층, 골드, 강화 단계, 체력. 최고 기록은 파일에 저장."""
import json
import random

from .assets import ROOT
from .config import BASE_CRIT, PLAYER, POTION_HEAL, SHOP_ITEMS, WEAPON_UPGRADE

SAVE_FILE = ROOT / 'save.json'
ITEMS = {it['key']: it for it in SHOP_ITEMS}


class RunState:
    def __init__(self):
        self.floor = 1
        self.gold = 0
        self.kills = 0
        self.time = 0.0
        self.damage_taken = 0
        self.levels = {it['key']: 0 for it in SHOP_ITEMS}
        self.hp = None              # None = 최대 체력
        self.seed = random.randrange(1 << 30)

    # ------------------------------------------------------------ 능력치
    @property
    def attack(self):
        return PLAYER['attack'] + 5 * self.levels['atk'] + (WEAPON_UPGRADE['attack'] if self.levels['weapon'] else 0)

    @property
    def attack_range(self):
        return PLAYER['attack_range'] + (WEAPON_UPGRADE['range'] if self.levels['weapon'] else 0)

    @property
    def max_hp(self):
        return PLAYER['max_hp'] + 20 * self.levels['hp']

    @property
    def speed(self):
        return PLAYER['speed'] * (1 + .07 * self.levels['speed'])

    @property
    def dodge_cooldown(self):
        return PLAYER['dodge_cooldown'] * (1 - .12 * self.levels['dodge'])

    @property
    def crit(self):
        return BASE_CRIT + .06 * self.levels['crit']

    # ------------------------------------------------------------ 상점
    def cost(self, key):
        it = ITEMS[key]
        return int(round(it['cost'] * it['growth'] ** self.levels[key] / 5) * 5)

    def can_buy(self, key):
        it = ITEMS[key]
        if self.levels[key] >= it['max']:
            return False
        if key == 'potion' and (self.hp is None or self.hp >= self.max_hp):
            return False
        return self.gold >= self.cost(key)

    def buy(self, key):
        if not self.can_buy(key):
            return False
        self.gold -= self.cost(key)
        self.levels[key] += 1
        hp = self.max_hp if self.hp is None else self.hp
        if key == 'hp':
            hp += 20
        elif key == 'potion':
            hp += 50
        self.hp = min(self.max_hp, hp)
        return True

    # ------------------------------------------------------------ 기록
    @staticmethod
    def best_floor():
        try:
            return int(json.loads(SAVE_FILE.read_text(encoding='utf-8')).get('best_floor', 0))
        except Exception:
            return 0

    def record(self, cleared=False):
        best = self.best_floor()
        reached = 11 if cleared else self.floor
        if reached > best:
            try:
                SAVE_FILE.write_text(json.dumps({'best_floor': reached}), encoding='utf-8')
            except Exception:
                pass
            return True
        return False


__all__ = ['RunState', 'POTION_HEAL']
