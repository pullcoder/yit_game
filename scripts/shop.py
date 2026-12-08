"""층 사이 휴식처 상점 화면"""
from ursina import Button, Entity, camera, color, window

from .config import SHOP_ITEMS, TOWER_FLOORS
from .ui import DIM, GOLD, PALE, ShadowText

ROW_H = .068


class ShopScreen:
    def __init__(self, game):
        self.game = game
        ar = window.aspect_ratio
        self.root = Entity(parent=camera.ui, enabled=False, z=-2)
        Entity(parent=self.root, model='quad', scale=(ar * 1.1, 1.1), color=color.rgba(0, 0, 0, .72), z=.5)
        Entity(parent=self.root, model='quad', scale=(1.12, .86), y=-.02, color=color.rgba32(28, 20, 18, 235), z=.4)
        Entity(parent=self.root, model='quad', scale=(1.13, .87), y=-.02, color=color.rgb32(110, 88, 52), z=.45)

        self.title = ShadowText('휴식처', self.root, (0, .355), 2.6, GOLD)
        self.sub = ShadowText('', self.root, (0, .292), 1.05, PALE)
        self.gold = ShadowText('', self.root, (0, .238), 1.35, GOLD)
        self.stats = ShadowText('', self.root, (0, -.305), .85, DIM)

        self.buttons = []
        y0 = .17
        for i, item in enumerate(SHOP_ITEMS):
            b = Button(parent=self.root, model='quad', scale=(1.0, ROW_H * .86), position=(0, y0 - i * ROW_H, 0),
                       color=color.rgba32(60, 44, 34, 255), highlight_color=color.rgba32(96, 70, 46, 255),
                       pressed_color=color.rgba32(140, 100, 60, 255), text='')
            b.on_click = lambda k=item['key']: self.buy(k)
            y = y0 - i * ROW_H
            ShadowText(f'{i + 1}', self.root, (-.47, y), 1.05, GOLD, origin=(-.5, 0), z=-.1)
            name = ShadowText('', self.root, (-.42, y), 1.0, PALE, origin=(-.5, 0), z=-.1)
            cost = ShadowText('', self.root, (.47, y), 1.05, GOLD, origin=(.5, 0), z=-.1)
            self.buttons.append((item, b, name, cost))

        self.go = Button(parent=self.root, model='quad', scale=(.5, .062), position=(0, -.385, 0),
                         color=color.rgba32(120, 86, 40, 255), highlight_color=color.rgba32(170, 125, 60, 255),
                         text='')
        self.go_text = ShadowText('', self.root, (0, -.385), 1.1, PALE, z=-.1)
        self.go.on_click = self.leave

    # ------------------------------------------------------------------
    @property
    def enabled(self):
        return self.root.enabled

    def open(self):
        run = self.game.run
        self.root.enabled = True
        self.title.text = '휴식처'
        self.sub.text = f'{run.floor - 1}층 돌파!   다음은 {run.floor}층' + \
                        ('  —  보스가 기다린다' if run.floor in (5, 10) else '')
        self.go_text.text = f'{run.floor}층으로 올라가기  (ENTER)'
        self.refresh()

    def close(self):
        self.root.enabled = False

    def refresh(self):
        run = self.game.run
        self.gold.text = f'보유 골드  {run.gold} G'
        hp = run.max_hp if run.hp is None else run.hp
        self.stats.text = (f'체력 {int(hp)}/{run.max_hp}    공격력 {run.attack}    이동 속도 {run.speed:.1f}    '
                           f'회피 대기 {run.dodge_cooldown:.2f}초    치명타 {run.crit * 100:.0f}%    '
                           f'({run.floor}/{TOWER_FLOORS}층)')
        for item, b, name, cost in self.buttons:
            key = item['key']
            lv = run.levels[key]
            maxed = lv >= item['max']
            lv_txt = '' if item['max'] >= 99 else ('  (최대)' if maxed else f'  Lv {lv}')
            if key == 'weapon':
                lv_txt = '  (보유)' if maxed else ''
            name.text = f'{item["name"]}   ·   {item["desc"]}{lv_txt}'
            if maxed:
                cost.text = '—'
            elif key == 'potion' and (run.hp is None or run.hp >= run.max_hp):
                cost.text = '체력 가득'
            else:
                cost.text = f'{run.cost(key)} G'
            ok = run.can_buy(key)
            name.set_color(PALE if ok else DIM)
            cost.set_color(GOLD if ok else DIM)
            b.color = color.rgba32(60, 44, 34, 255) if ok else color.rgba32(38, 30, 26, 255)

    def buy(self, key):
        g = self.game
        if g.run.buy(key):
            g.sound.play('buy', .9, None)
            self.refresh()
        else:
            g.sound.play('ui', .6, (.6, .65))

    def buy_index(self, i):
        if 0 <= i < len(self.buttons):
            self.buy(self.buttons[i][0]['key'])

    def leave(self):
        self.game.leave_shop()
