"""HUD 와 메뉴 화면"""
import math

from ursina import Entity, Text, Vec2, Vec3, camera, color, destroy, window

from . import assets
from .config import TOWER_FLOORS

GOLD = color.rgb32(232, 193, 112)
PALE = color.rgb32(236, 226, 208)
DIM = color.rgb32(150, 140, 125)
RED = color.rgb32(200, 46, 56)
PURPLE = color.rgb32(150, 70, 220)


class ShadowText:
    """그림자가 있는 텍스트 (가독성용)"""

    def __init__(self, text='', parent=None, position=(0, 0), scale=1, col=PALE, origin=(0, 0), offset=.0025,
                 z=0):
        self.shadow = Text(text, parent=parent, position=(position[0] + offset, position[1] - offset, z + .01),
                           scale=scale, color=color.rgba(0, 0, 0, .85), origin=origin)
        self.main = Text(text, parent=parent, position=(position[0], position[1], z), scale=scale, color=col,
                         origin=origin)
        self._alpha = 1
        self.base_color = col

    @property
    def text(self):
        return self.main.text

    @text.setter
    def text(self, value):
        if self.main.text != value:
            self.main.text = value
            self.shadow.text = value

    def set_color(self, col):
        self.base_color = col
        self.main.color = col
        self.alpha = self._alpha

    @property
    def alpha(self):
        return self._alpha

    @alpha.setter
    def alpha(self, a):
        self._alpha = a
        c = self.base_color
        self.main.color = color.rgba(c[0], c[1], c[2], a)
        self.shadow.color = color.rgba(0, 0, 0, .85 * a)

    @property
    def enabled(self):
        return self.main.enabled

    @enabled.setter
    def enabled(self, v):
        self.main.enabled = v
        self.shadow.enabled = v

    def destroy(self):
        destroy(self.main)
        destroy(self.shadow)


class Bar:
    def __init__(self, parent, position, size, fill_color, lag_color=color.rgb32(255, 236, 200)):
        w, h = size
        self.w = w
        self.frame = Entity(parent=parent, model='quad', origin=(-.5, 0), position=(position[0] - .004, position[1], .03),
                            scale=(w + .008, h + .008), color=color.rgb32(110, 88, 52))
        self.bg = Entity(parent=parent, model='quad', origin=(-.5, 0), position=(position[0], position[1], .02),
                         scale=(w, h), color=color.rgb32(22, 16, 20))
        self.lag = Entity(parent=parent, model='quad', origin=(-.5, 0), position=(position[0], position[1], .015),
                          scale=(w, h), color=lag_color)
        self.fill = Entity(parent=parent, model='quad', origin=(-.5, 0), position=(position[0], position[1], .01),
                           scale=(w, h), color=fill_color, texture=assets.texture('bar'))
        self.value = 1.0
        self.lag_value = 1.0
        self.hold = 0

    def set(self, ratio, dt):
        ratio = max(0.0, min(1.0, ratio))
        if ratio < self.value:
            self.hold = .45
        self.value = ratio
        if self.lag_value < ratio:
            self.lag_value = ratio
        elif self.hold > 0:
            self.hold -= dt
        else:
            self.lag_value = max(ratio, self.lag_value - dt * .6)
        self.fill.scale_x = self.w * self.value
        self.lag.scale_x = self.w * self.lag_value

    def snap(self, ratio):
        self.value = self.lag_value = ratio
        self.fill.scale_x = self.lag.scale_x = self.w * ratio

    @property
    def entities(self):
        return (self.frame, self.bg, self.lag, self.fill)


class UI:
    def __init__(self, game):
        self.game = game
        ar = window.aspect_ratio
        self.left = -ar / 2
        self.right = ar / 2
        ui = camera.ui

        # 화면 가장자리 비네트 + 피격 효과
        self.vignette = Entity(parent=ui, model='quad', texture=assets.texture('vignette'), scale=(ar, 1), z=1,
                               color=color.rgba(0, 0, 0, .92))
        self.hurt = Entity(parent=ui, model='quad', texture=assets.texture('vignette'), scale=(ar, 1), z=.9,
                           color=color.rgba(.85, 0, 0, 0))
        self.hurt_t = 0

        # ---------------- HUD
        self.hud = Entity(parent=ui)
        x0 = self.left + .045
        self.panel = Entity(parent=self.hud, model='quad', origin=(-.5, .5), position=(x0 - .02, .485, .05),
                            scale=(.5, .128), color=color.rgba(0, 0, 0, .45))
        self.name = ShadowText('기사', self.hud, (x0, .455), 1.05, GOLD, origin=(-.5, 0))
        self.hp_bar = Bar(self.hud, (x0, .418), (.42, .03), RED)
        self.hp_text = ShadowText('100 / 100', self.hud, (x0 + .21, .419), .78, PALE)
        self.atk_text = ShadowText('공격력 20', self.hud, (x0, .38), .8, PALE, origin=(-.5, 0))
        self.dodge_text = ShadowText('SHIFT 회피', self.hud, (x0 + .25, .38), .8, PALE, origin=(-.5, 0))

        xr = self.right - .045
        self.gold_text = ShadowText('0 G', self.hud, (xr, .455), 1.3, GOLD, origin=(.5, 0))
        self.gold_t = 0
        self.kill_text = ShadowText('처치  0', self.hud, (xr, .413), .85, PALE, origin=(.5, 0))
        self.goal_text = ShadowText('', self.hud, (xr, .378), .82, PALE, origin=(.5, 0))
        self.zone_text = ShadowText('', self.hud, (0, .458), 1.15, GOLD)

        # 보스 체력바
        self.boss_group = Entity(parent=self.hud, enabled=False)
        self.boss_name = ShadowText('', self.boss_group, (0, .452), 1.1, color.rgb32(220, 170, 255))
        self.boss_bar = Bar(self.boss_group, (-.4, .418), (.8, .024), PURPLE, color.rgb32(255, 220, 255))

        self.hint = ShadowText('WASD 이동   SPACE / 좌클릭 공격   SHIFT 회피   ESC 일시정지', self.hud, (0, -.465),
                               .78, DIM)

        # 알림 메시지
        self.toasts = []

        # 화면 중앙 배너
        self.banner = ShadowText('', ui, (0, .14), 2.6, GOLD)
        self.banner_sub = ShadowText('', ui, (0, .075), 1.1, PALE)
        self.banner_t = 0
        self.banner_len = 0
        self.banner.alpha = 0
        self.banner_sub.alpha = 0

        self.fader = Entity(parent=ui, model='quad', scale=(ar * 1.2, 1.2), color=color.rgba(0, 0, 0, 0), z=-5)
        self.fade_target = 0
        self.fade_speed = 2

        self.hud.enabled = False
        self.t = 0

    # ---------------------------------------------------------------- public
    def show_hud(self, visible):
        self.hud.enabled = visible

    def show_banner(self, title, sub='', duration=2.6, col=GOLD):
        self.banner.set_color(col)
        self.banner.text = title
        self.banner_sub.text = sub
        self.banner_t = duration
        self.banner_len = duration

    def toast(self, text, col=PALE, big=False):
        t = ShadowText(text, camera.ui, (0, -.32), 1.25 if big else 1.0, col)
        self.toasts.insert(0, [t, 2.8 if big else 2.2])
        for i, (tt, _) in enumerate(self.toasts):
            y = -.32 + i * .05
            tt.main.y = y
            tt.shadow.y = y - .0025
        while len(self.toasts) > 4:
            old, _ = self.toasts.pop()
            old.destroy()

    def gold_pulse(self):
        self.gold_t = .25

    def flash_hurt(self, strength=1.0):
        self.hurt_t = max(self.hurt_t, .55 * strength)

    def fade_to(self, alpha, speed=2.0):
        self.fade_target = alpha
        self.fade_speed = speed

    # ---------------------------------------------------------------- update
    def update(self, dt):
        self.t += dt
        g = self.game
        p = g.player

        # 페이드
        a = self.fader.color[3]
        if abs(a - self.fade_target) > .001:
            a += max(-dt * self.fade_speed, min(dt * self.fade_speed, self.fade_target - a))
            self.fader.color = color.rgba(0, 0, 0, a)

        # 피격 비네트 + 체력이 낮을 때 맥박
        self.hurt_t = max(0, self.hurt_t - dt)
        low = 0
        if p and p.alive and p.hp / p.max_hp < .3 and g.state == 'play':
            low = .22 + .12 * math.sin(self.t * 5)
        self.hurt.color = color.rgba(.85, 0, 0, min(.9, self.hurt_t * 1.4 + low))

        # 배너
        if self.banner_t > 0:
            self.banner_t -= dt
            el = self.banner_len - self.banner_t
            alpha = min(1, el / .4, max(0, self.banner_t) / .6)
            self.banner.alpha = alpha
            self.banner_sub.alpha = alpha
        elif self.banner.alpha > 0:
            self.banner.alpha = 0
            self.banner_sub.alpha = 0

        # 알림
        for item in self.toasts[:]:
            item[1] -= dt
            item[0].alpha = max(0, min(1, item[1] / .5))
            if item[1] <= 0:
                item[0].destroy()
                self.toasts.remove(item)

        if not self.hud.enabled or not p:
            return
        self.hp_bar.set(p.hp / p.max_hp, dt)
        self.hp_text.text = f'{int(math.ceil(p.hp))} / {p.max_hp}'
        self.atk_text.text = f'공격력 {p.attack_power}' + ('  ★' if p.upgraded else '')
        self.atk_text.set_color(GOLD if p.upgraded else PALE)
        self.dodge_text.alpha = .35 if p.dodge_cd > 0 else 1
        self.kill_text.text = f'처치  {g.run.kills}'
        self.gold_text.text = f'{g.run.gold} G'
        if self.gold_t > 0:
            self.gold_t -= dt
            k = 1 + self.gold_t * 1.2
            for e in (self.gold_text.main, self.gold_text.shadow):
                e.scale = 1.3 * k
        elif self.gold_text.main.scale_x != 1.3:
            for e in (self.gold_text.main, self.gold_text.shadow):
                e.scale = 1.3
        self.goal_text.text = g.objective_text()
        boss = g.boss
        show_boss = bool(boss) and boss.state not in ('dormant',) and g.boss_started
        self.boss_group.enabled = show_boss
        self.zone_text.enabled = not show_boss
        self.zone_text.text = f'탑 {g.run.floor}층  /  {TOWER_FLOORS}'
        if show_boss:
            self.boss_name.text = f'{boss.cfg["name"]}  ·  {boss.cfg["title"]}'
            self.boss_bar.set(boss.hp / boss.max_hp, dt)

    def reset(self):
        for t, _ in self.toasts:
            t.destroy()
        self.toasts.clear()
        self.hp_bar.snap(1)
        self.boss_bar.snap(1)
        self.banner_t = 0
        self.hurt_t = 0
