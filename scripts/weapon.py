"""아이템: 회복 포션, 골드 동전, 금고 상자"""
import math
import random

from ursina import Entity, Vec3, Vec4, color, destroy

from . import assets
from .config import POTION_HEAL
from .graphics import DUNGEON_SHADER


class Potion(Entity):
    def __init__(self, game, position, dropped=False):
        super().__init__(shader=DUNGEON_SHADER, position=Vec3(position.x, 0, position.z))
        self.game = game
        self.model_np = assets.env('potion')
        self.model_np.reparent_to(self)
        self.model_np.set_scale(1.15)
        self.set_shader_input('emission', Vec4(0.2, 1.0, 0.4, 0.18))
        self.t = random.uniform(0, 6)
        self.light = game.lighting.add(self.position + Vec3(0, 1, 0), (.25, 1, .4), radius=4.5, intensity=1.3,
                                       flicker=.05)
        self.glow = game.fx.glow(self.position + Vec3(0, .9, 0), (.3, 1, .45), 1.6, flicker=.1)
        self.pop = .6 if dropped else 0
        if dropped:
            game.fx.burst(self.position + Vec3(0, .6, 0), 14, (.4, 1, .5), 3, .2, .5, -4)

    def tick(self, dt):
        self.t += dt
        if self.pop > 0:
            self.pop = max(0, self.pop - dt)
        lift = .35 + math.sin(self.t * 2.4) * .12 + math.sin(min(1, 1 - self.pop / .6) * math.pi) * .8 * (self.pop > 0)
        self.model_np.set_y(lift)
        self.model_np.set_h(self.t * 70)
        p = self.game.player
        if p.alive and (p.position - self.position).length() < 1.4 and self.pop <= 0:
            self.collect()

    def collect(self):
        g = self.game
        p = g.player
        healed = min(POTION_HEAL, p.max_hp - p.hp)
        p.heal(POTION_HEAL)
        g.sound.play('potion', .9)
        g.fx.burst(self.position + Vec3(0, .8, 0), 26, (.35, 1, .5), 4, .3, .8, 2, up=1.2)
        g.fx.number(p.position + Vec3(0, 2.8, 0), f'+{healed} HP', color.rgb(.4, 1, .55), 18)
        g.ui.toast(f'회복 포션 획득  ·  체력 +{healed}', color.rgb(.5, 1, .6))
        p.flash((.3, 1, .4), .5, .3)
        self.remove()

    def remove(self):
        g = self.game
        g.lighting.remove(self.light)
        g.fx.remove_glow(self.glow)
        if self in g.items:
            g.items.remove(self)
        destroy(self)


class Coin(Entity):
    """몬스터/상자에서 튀어나오는 골드. 잠시 뒤 플레이어에게 끌려와 자동 획득."""

    def __init__(self, game, position, value):
        super().__init__(shader=DUNGEON_SHADER, position=Vec3(position.x, .8, position.z))
        self.game = game
        self.value = value
        self.model_np = assets.env('coin')
        self.model_np.reparent_to(self)
        self.model_np.set_scale(2.4)
        self.model_np.set_r(90)
        self.set_shader_input('emission', Vec4(1, .8, .3, .25))
        a = random.uniform(0, math.tau)
        sp = random.uniform(1.5, 3.5)
        self.vel = Vec3(math.cos(a) * sp, random.uniform(5, 8), math.sin(a) * sp)
        self.t = 0
        self.spin = random.uniform(400, 700)

    def tick(self, dt):
        self.t += dt
        g = self.game
        p = g.player
        self.model_np.set_h(self.t * self.spin)
        to_p = p.position + Vec3(0, 1, 0) - self.position
        if self.t > .55 and p.alive and to_p.length() < 7:
            # 플레이어에게 빨려 들어간다
            speed = 6 + self.t * 14
            self.position += to_p.normalized() * min(speed * dt, to_p.length())
            if to_p.length() < .7:
                self.collect()
            return
        self.vel.y -= 22 * dt
        nxt = self.position + self.vel * dt
        if g.level.blocked(nxt.x, nxt.z, .15):
            self.vel.x *= -.4
            self.vel.z *= -.4
            nxt = self.position + Vec3(0, self.vel.y * dt, 0)
        if nxt.y < .25:
            nxt.y = .25
            self.vel.y = abs(self.vel.y) * .35 if abs(self.vel.y) > 2 else 0
            self.vel.x *= .6
            self.vel.z *= .6
        self.position = nxt

    def collect(self):
        g = self.game
        g.run.gold += self.value
        g.sound.play('coin', .45, (.95, 1.15))
        g.fx.burst(self.position, 5, (1, .85, .35), 2, .18, .3, 0)
        g.ui.gold_pulse()
        self.remove()

    def remove(self):
        if self in self.game.items:
            self.game.items.remove(self)
        destroy(self)


def spill_gold(game, position, total):
    """골드를 동전 여러 개로 나눠 뿌린다"""
    n = max(1, min(8, total // 4))
    base = total // n
    for i in range(n):
        v = base + (total - base * n if i == 0 else 0)
        game.items.append(Coin(game, position, v))


class GoldChest(Entity):
    """가까이 가면 열리며 골드를 쏟아내는 상자"""

    def __init__(self, game, position):
        super().__init__(shader=DUNGEON_SHADER, position=position, rotation_y=180)
        self.game = game
        self.model_np = assets.env('chest_gold')
        self.model_np.reparent_to(self)
        self.model_np.set_scale(1.15)
        self.lid = self.model_np.find('**/chest_gold_lid')
        if self.lid.is_empty():
            self.lid = self.model_np.find('**/*lid*')
        self.opened = False
        self.open_t = 0
        self.t = 0
        self.light = game.lighting.add(self.position + Vec3(0, 1.5, 0), (1, .8, .35), radius=5, intensity=1.0,
                                       flicker=.08)
        self.glow = game.fx.glow(self.position + Vec3(0, 1.2, 0), (1, .8, .4), 2.2, flicker=.1)
        game.level.obstacles.append((position.x, position.z, 1.0))

    def tick(self, dt):
        self.t += dt
        g = self.game
        if not self.opened:
            self.set_shader_input('emission', Vec4(1, .8, .35, .08 + .06 * math.sin(self.t * 3)))
            if g.player.alive and (g.player.position - self.position).length() < 2.6:
                self.open()
        else:
            self.open_t += dt
            k = min(1, self.open_t / .55)
            if not self.lid.is_empty():
                self.lid.set_p(-75 * (1 - (1 - k) ** 3))

    def open(self):
        self.opened = True
        g = self.game
        self.set_shader_input('emission', Vec4(0, 0, 0, 0))
        g.sound.play('chest', 1.0, None)
        g.fx.burst(self.position + Vec3(0, 1.2, 0), 40, (1, .8, .3), 7, .3, 1.0, -6, up=1.5)
        g.fx.ring(self.position, (1, .75, .3), 4, .7)
        self.light.intensity = 3
        amount = 25 + 8 * g.run.floor
        spill_gold(g, self.position + Vec3(0, 0, -1.2), amount)
        g.ui.toast(f'금고 상자  ·  골드 +{amount}', color.rgb(1, .82, .35), big=True)

    def remove(self):
        g = self.game
        g.lighting.remove(self.light)
        g.fx.remove_glow(self.glow)
        destroy(self)
