"""
게임 메뉴 컴포넌트 (키보드 + 마우스)
  W/S, ↑/↓ : 이동     A/D, ←/→ : 값 변경     ENTER/SPACE : 선택     ESC : 뒤로
"""
import math

from ursina import Button, Entity, camera, color, lerp, window

from .ui import DIM, GOLD, PALE, ShadowText

UP = ('w', 'up arrow')
DOWN = ('s', 'down arrow')
LEFT = ('a', 'left arrow')
RIGHT = ('d', 'right arrow')
OK = ('enter', 'space')


class MenuItem:
    def __init__(self, label, action=None, value=None, change=None, danger=False):
        self.label = label          # str
        self.action = action        # 선택 시 실행
        self.value = value          # 값 표시 함수 (설정 항목)
        self.change = change        # change(delta) : 좌/우 조절
        self.danger = danger


class Menu:
    """세로 메뉴. panel=True 면 뒤에 장식 패널을 그린다."""

    def __init__(self, ui, items, title='', subtitle='', y=0.0, width=.56, row_h=.072, text_scale=1.35,
                 panel=True, on_back=None, dim_alpha=.62, title_scale=3.0, title_color=GOLD):
        self.ui = ui
        self.items = items
        self.on_back = on_back
        self.index = 0
        self.width = width
        self.row_h = row_h
        ar = window.aspect_ratio
        self.root = Entity(parent=camera.ui, enabled=False, z=-3)
        if dim_alpha:
            Entity(parent=self.root, model='quad', scale=(ar * 1.1, 1.1), color=color.rgba(0, 0, 0, dim_alpha), z=.6)

        n = len(items)
        head = (.12 if title else 0) + (.05 if subtitle else 0)
        h = n * row_h + head + .1
        top = y + h / 2
        self.list_top = top - head - .05 - row_h / 2
        if panel:
            Entity(parent=self.root, model='quad', scale=(width + .012, h + .012), y=y,
                   color=color.rgb32(120, 94, 54), z=.5)
            Entity(parent=self.root, model='quad', scale=(width, h), y=y, color=color.rgba32(22, 16, 16, 242), z=.45)
            for sy in (1, -1):
                Entity(parent=self.root, model='quad', scale=(width * .8, .0025), y=y + sy * (h / 2 - .018),
                       color=color.rgba32(232, 193, 112, 90), z=.4)
        if title:
            ShadowText(title, self.root, (0, top - .065), title_scale, title_color, z=-.1, offset=.004)
        if subtitle:
            self.subtitle = ShadowText(subtitle, self.root, (0, top - .065 - .062), 1.0, DIM, z=-.1)
        else:
            self.subtitle = None

        # 선택 강조 막대
        self.bar = Entity(parent=self.root, model='quad', scale=(width * .86, row_h * .8), z=.2,
                          color=color.rgba32(232, 193, 112, 46), y=self.list_top)
        self.mark_l = ShadowText('◆', self.root, (-width * .4, self.list_top), .8, GOLD, z=-.1)
        self.mark_r = ShadowText('◆', self.root, (width * .4, self.list_top), .8, GOLD, z=-.1)

        self.rows = []
        for i, it in enumerate(items):
            yy = self.list_top - i * row_h
            b = Button(parent=self.root, model='quad', scale=(width * .86, row_h * .9), y=yy, z=.1,
                       color=color.clear, highlight_color=color.clear, pressed_color=color.clear, text='')
            b.on_mouse_enter = lambda i=i: self.select(i, sound=True)
            b.on_click = lambda i=i: self.click(i)
            if it.value:
                lab = ShadowText(it.label, self.root, (-width * .34, yy), text_scale * .9, PALE, origin=(-.5, 0), z=-.1)
                val = ShadowText('', self.root, (width * .34, yy), text_scale * .9, GOLD, origin=(.5, 0), z=-.1)
            else:
                lab = ShadowText(it.label, self.root, (0, yy), text_scale, PALE, z=-.1)
                val = None
            self.rows.append((it, b, lab, val))
        self.bar_y = self.list_top
        self.t = 0

    # ------------------------------------------------------------------
    @property
    def enabled(self):
        return self.root.enabled

    def open(self, index=0):
        self.root.enabled = True
        self.index = index
        self.bar_y = self.list_top - index * self.row_h
        self.refresh()

    def close(self):
        self.root.enabled = False

    def refresh(self):
        for i, (it, b, lab, val) in enumerate(self.rows):
            sel = i == self.index
            base = color.rgb32(235, 110, 100) if it.danger else PALE
            lab.set_color(GOLD if sel and not it.danger else base if sel else (DIM if not it.danger else base))
            if val:
                v = it.value()
                val.text = f'◀  {v}  ▶' if sel else v
                val.set_color(GOLD if sel else PALE)

    def select(self, i, sound=False):
        if i != self.index:
            self.index = i
            self.refresh()
            if sound:
                self.ui.game.sound.play('ui', .35, (1.2, 1.25))

    def click(self, i):
        self.select(i)
        it = self.items[i]
        if it.change and not it.action:
            it.change(1)
            self.ui.game.sound.play('ui', .6, (1.05, 1.1))
            self.refresh()
        else:
            self.activate()

    def activate(self):
        it = self.items[self.index]
        self.ui.game.sound.play('ui', .9, None)
        if it.action:
            it.action()
        elif it.change:
            it.change(1)
            self.refresh()

    def input(self, key):
        if key in UP:
            self.select((self.index - 1) % len(self.items), True)
        elif key in DOWN:
            self.select((self.index + 1) % len(self.items), True)
        elif key in LEFT or key in RIGHT:
            it = self.items[self.index]
            if it.change:
                it.change(-1 if key in LEFT else 1)
                self.ui.game.sound.play('ui', .6, (1.05, 1.1))
                self.refresh()
        elif key in OK:
            self.activate()
        elif key == 'escape' and self.on_back:
            self.ui.game.sound.play('ui', .7, (.85, .9))
            self.on_back()

    def update(self, dt):
        self.t += dt
        target = self.list_top - self.index * self.row_h
        self.bar_y = lerp(self.bar_y, target, min(1, dt * 18))
        self.bar.y = self.bar_y
        wob = math.sin(self.t * 5) * .006
        self.mark_l.main.y = self.bar_y
        self.mark_r.main.y = self.bar_y
        self.mark_l.shadow.y = self.bar_y - .0025
        self.mark_r.shadow.y = self.bar_y - .0025
        self.mark_l.main.x = -self.width * .4 - wob
        self.mark_r.main.x = self.width * .4 + wob
        self.mark_l.shadow.x = self.mark_l.main.x + .0025
        self.mark_r.shadow.x = self.mark_r.main.x + .0025
        self.bar.alpha = .16 + .06 * math.sin(self.t * 4)
