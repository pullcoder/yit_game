"""
메뉴 화면 모음: 타이틀 / 일시정지 / 설정 / 확인창 / 결과
메뉴는 스택으로 관리한다 (설정, 확인창을 열고 ESC 로 돌아오기).
"""
import math
import random

from ursina import Entity, camera, color, destroy, window

from .config import TITLE, TOWER_FLOORS
from .menu import Menu, MenuItem
from .ui import DIM, GOLD, PALE, ShadowText

EMBER = color.rgb32(255, 150, 60)


class Screens:
    def __init__(self, game):
        self.game = game
        self.ui = game.ui
        self.stack = []
        self.embers = []
        self.t = 0
        self._build_title()
        self._build_pause()
        self._build_settings()
        self._build_end()
        self.confirm_menu = None

    # ================================================================ builders
    def _build_title(self):
        g = self.game
        ar = window.aspect_ratio
        root = Entity(parent=camera.ui, enabled=False, z=-1)
        Entity(parent=root, model='quad', scale=(ar * 1.1, 1.1), color=color.rgba(0, 0, 0, .3), z=.6)
        # 로고 뒤 어두운 띠
        Entity(parent=root, model='quad', scale=(ar * 1.1, .36), y=.19, color=color.rgba(0, 0, 0, .5), z=.55)
        for sy in (.372, .008):
            Entity(parent=root, model='quad', scale=(ar * 1.1, .003), y=sy, color=color.rgba32(232, 193, 112, 70),
                   z=.5)

        ShadowText('—  탑 등반 액션 RPG  —', root, (0, .325), 1.05, color.rgb32(200, 170, 120))
        self.logo = ShadowText(TITLE, root, (0, .215), 5.8, GOLD, offset=.006)
        # 장식선  ───── ◆ ─────
        for side in (-1, 1):
            Entity(parent=root, model='quad', scale=(.36, .004), position=(side * .23, .118),
                   color=color.rgb32(170, 136, 80), z=.4)
            Entity(parent=root, model='quad', scale=(.012, .012), rotation_z=45, position=(side * .415, .118),
                   color=GOLD, z=.4)
        ShadowText('◆', root, (0, .118), 1.1, GOLD)
        ShadowText(f'{TOWER_FLOORS}층 탑을 올라 꼭대기의 리치 킹을 쓰러뜨려라', root, (0, .065), 1.3, PALE)

        self.best_text = ShadowText('', root, (0, -.335), .95, color.rgb32(200, 170, 120))
        ShadowText('WASD 이동    SPACE / 좌클릭 공격    SHIFT 회피    ESC 메뉴', root, (0, -.4), .82, DIM)
        ShadowText('3D Models: KayKit by Kay Lousberg (CC0)   ·   Engine: Ursina / Panda3D', root, (0, -.445), .68,
                   color.rgb32(110, 100, 90))
        self.title_root = root

        self.title_menu = Menu(self.ui, [
            MenuItem('새 게임', g.start_game),
            MenuItem('설정', lambda: self.push(self.settings_menu)),
            MenuItem('게임 종료', lambda: self.confirm('게임을 종료할까요?', '', g.quit_game), danger=True),
        ], y=-.16, width=.42, row_h=.07, text_scale=1.45, panel=False, dim_alpha=0)

    def _build_pause(self):
        g = self.game
        self.pause_menu = Menu(self.ui, [
            MenuItem('계속하기', g.resume),
            MenuItem('설정', lambda: self.push(self.settings_menu)),
            MenuItem('처음부터 다시', lambda: self.confirm('1층부터 다시 시작할까요?', '현재 진행 상황이 사라집니다',
                                                    g.restart)),
            MenuItem('타이틀로', lambda: self.confirm('타이틀 화면으로 갈까요?', '현재 진행 상황이 사라집니다',
                                                g.go_title)),
            MenuItem('게임 종료', lambda: self.confirm('게임을 종료할까요?', '현재 진행 상황이 사라집니다',
                                                 g.quit_game), danger=True),
        ], title='일시정지', subtitle=' ', y=0, width=.56, on_back=g.resume)

    def _build_settings(self):
        g = self.game
        s = g.settings

        def vol(key):
            return MenuItem({'master': '마스터 볼륨', 'music': '배경 음악', 'sfx': '효과음'}[key],
                            value=lambda: f'{s[key]}%',
                            change=lambda d: (s.step(key, d), g.apply_settings()))

        def tog(key, label):
            return MenuItem(label, value=lambda: '켜짐' if s[key] else '꺼짐',
                            change=lambda d: (s.toggle(key), g.apply_settings()))

        self.settings_menu = Menu(self.ui, [
            vol('master'), vol('music'), vol('sfx'),
            tog('shake', '화면 흔들림'),
            tog('numbers', '데미지 숫자'),
            tog('fullscreen', '전체 화면'),
            tog('fps', 'FPS 표시'),
            MenuItem('돌아가기', self.back),
        ], title='설정', subtitle='←/→ 로 값 변경 · 클릭으로 전환', y=0, width=.66, row_h=.064,
            text_scale=1.3, on_back=self.back, dim_alpha=.5)

    def _build_end(self):
        g = self.game
        ar = window.aspect_ratio
        root = Entity(parent=camera.ui, enabled=False, z=-1)
        Entity(parent=root, model='quad', scale=(ar * 1.1, 1.1), color=color.rgba(0, 0, 0, .55), z=.6)
        Entity(parent=root, model='quad', scale=(ar * 1.1, .34), y=.11, color=color.rgba(0, 0, 0, .5), z=.55)
        self.end_title = ShadowText('', root, (0, .19), 4.6, GOLD, offset=.005)
        self.end_sub = ShadowText('', root, (0, .1), 1.3, PALE)
        self.end_stats = ShadowText('', root, (0, .04), 1.0, PALE)
        self.end_root = root
        self.end_menu = Menu(self.ui, [
            MenuItem('다시 도전', g.restart),
            MenuItem('타이틀로', g.go_title),
            MenuItem('게임 종료', g.quit_game, danger=True),
        ], y=-.17, width=.42, row_h=.07, text_scale=1.4, panel=False, dim_alpha=0)

    # ================================================================ stack
    @property
    def active(self):
        return self.stack[-1] if self.stack else None

    def push(self, menu):
        if self.stack:
            self.stack[-1].close()
        self.stack.append(menu)
        menu.open()

    def back(self):
        if not self.stack:
            return
        top = self.stack.pop()
        top.close()
        if top is self.confirm_menu:
            destroy(top.root)
            self.confirm_menu = None
        if self.stack:
            self.stack[-1].open(self.stack[-1].index)

    def clear(self):
        while self.stack:
            top = self.stack.pop()
            top.close()
            if top is self.confirm_menu:
                destroy(top.root)
                self.confirm_menu = None

    def confirm(self, question, detail, on_yes):
        def yes():
            self.clear()
            on_yes()
        self.confirm_menu = Menu(self.ui, [MenuItem('예', yes, danger=True), MenuItem('아니오', self.back)],
                                 title=question, subtitle=detail or ' ', y=0, width=.62, title_scale=1.9,
                                 on_back=self.back, dim_alpha=.45)
        self.push(self.confirm_menu)
        self.confirm_menu.select(1)

    # ================================================================ screens
    def show_title(self, best_text):
        self.clear()
        self.end_root.enabled = False
        self.title_root.enabled = True
        self.best_text.text = best_text
        self.push(self.title_menu)

    def hide_title(self):
        self.title_root.enabled = False
        self.clear()
        for e in self.embers:
            destroy(e[0])
        self.embers.clear()

    def show_pause(self):
        r = self.game.run
        self.pause_menu.subtitle.text = f'탑 {r.floor}층    ·    {r.gold} G    ·    처치 {r.kills}'
        self.push(self.pause_menu)

    def show_end(self, victory, stats, sub=''):
        self.clear()
        if victory:
            self.end_title.set_color(GOLD)
            self.end_title.text = '탑 정복!'
            self.end_sub.text = sub or '리치 킹이 쓰러지고 탑에 빛이 돌아왔다'
            self.end_menu.rows[0][2].text = '새로운 도전'
        else:
            self.end_title.set_color(color.rgb32(210, 60, 60))
            self.end_title.text = 'GAME OVER'
            self.end_sub.text = sub or '당신은 어둠 속에 쓰러졌다…'
            self.end_menu.rows[0][2].text = '다시 도전'
        self.end_stats.text = stats
        self.end_root.enabled = True
        self.push(self.end_menu)

    def hide_end(self):
        self.end_root.enabled = False

    # ================================================================ loop
    def input(self, key):
        if self.active:
            self.active.input(key)
            return True
        return False

    def update(self, dt):
        self.t += dt
        if self.active:
            self.active.update(dt)
        if self.title_root.enabled:
            self.logo.main.y = .215 + math.sin(self.t * 1.2) * .004
            self._embers(dt)

    def _embers(self, dt):
        """타이틀 화면에 떠오르는 불씨"""
        ar = window.aspect_ratio
        if random.random() < dt * 14:
            s = random.uniform(.004, .011)
            e = Entity(parent=self.title_root, model='circle', scale=s, color=EMBER, z=.3,
                       position=(random.uniform(-ar / 2, ar / 2), -.55))
            self.embers.append([e, random.uniform(.05, .13), random.uniform(0, 6), random.uniform(3.5, 7)])
        for item in self.embers[:]:
            e, sp, ph, life = item
            item[3] -= dt
            e.y += sp * dt
            e.x += math.sin(self.t * 1.5 + ph) * dt * .02
            e.alpha = max(0, min(1, item[3] / 2)) * (.55 + .45 * math.sin(self.t * 6 + ph))
            if item[3] <= 0 or e.y > .55:
                destroy(e)
                self.embers.remove(item)
