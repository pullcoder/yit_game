"""게임 진행 관리: 탑 층 진행, 상점, 카메라, 승패, 재시작"""
import math
import random

from panda3d.core import Point3
from ursina import Entity, Vec3, application, camera, color, destroy, invoke, lerp, time

from . import floorgen
from .assets import Sound
from .boss import Boss
from .config import BOSSES, CAMERA_FOV, CAMERA_OFFSET, TOWER_FLOORS
from .graphics import Effects, Lighting
from .level import Level
from .monster import Monster
from .player import Player
from .run import RunState
from .screens import Screens
from .settings import Settings
from .shop import ShopScreen
from .ui import UI
from .weapon import GoldChest, Potion, spill_gold

FLOOR_FLAVOR = {
    1: '해골들이 탑의 입구를 지키고 있다',
    2: '발소리를 죽인 도적들이 숨어 있다',
    3: '중무장한 해골 전사가 나타났다',
    4: '탑 깊은 곳에서 한기가 느껴진다',
    5: '거대한 그림자가 기다리고 있다',
    6: '탑의 절반을 넘었다',
    7: '해골들의 수가 점점 늘어난다',
    8: '정상이 가까워지고 있다',
    9: '마지막 관문',
    10: '탑의 지배자, 리치 킹',
}


class Game(Entity):
    def __init__(self):
        super().__init__(name='game')
        self.render = application.base.render
        self.settings = Settings()
        self.sound = Sound()
        self.lighting = Lighting()
        self.fx = Effects()
        self.state = 'loading'
        self.player = None
        self.boss = None
        self.level = None
        self.run = RunState()
        self.ui = UI(self)
        self.shop = ShopScreen(self)
        self.screens = Screens(self)
        self.apply_settings()

        camera.fov = CAMERA_FOV
        self.cam_offset = Vec3(*CAMERA_OFFSET)
        self.trauma = 0
        self.cam_focus = Vec3(0, 0, 0)
        self.state_t = 0
        self.paused_from = None

        self.build_floor()
        self.enter_title()

    # ================================================================ world
    def build_floor(self):
        run = self.run
        layout = floorgen.generate(run.floor, run.seed + run.floor * 7919)
        self.level = Level(self, layout, seed=run.seed + run.floor)
        s = self.level.spawns
        self.monsters = []
        self.items = []
        self.orbs = []
        self.chests = []
        self.player = Player(self, s['player'])
        self.player.rotation_y = 0
        for kind, pos in s['monsters']:
            self.monsters.append(Monster(self, kind, pos, 0))
        self.boss = Boss(self, s['boss'], BOSSES[run.floor]) if s['boss'] is not None else None
        self.items = [Potion(self, p) for p in s['potions']]
        self.chests = [GoldChest(self, p) for p in s['chests']]
        self.boss_started = False
        self.floor_cleared = False
        self.drops = 0
        self.lighting.set_ambient((.17, .16, .24))
        self.ui.reset()

    def clear_floor(self):
        for o in list(self.orbs):
            o.remove()
        for m in list(self.monsters):
            m.remove()
        for it in list(self.items):
            it.remove()
        for c in self.chests:
            c.remove()
        if self.boss:
            self.boss.remove()
            self.boss = None
        self.player.cleanup()
        destroy(self.player)
        self.level.destroy()
        self.lighting.clear()
        self.fx.clear()

    def spawn_monster(self, kind, pos, summoned=False):
        m = Monster(self, kind, pos, self.level.zone_at(pos), summoned=summoned)
        self.monsters.append(m)
        return m

    def enemies(self):
        out = [m for m in self.monsters if m.alive and m.state != 'dead']
        if self.boss and self.boss.alive and self.boss.state not in ('dormant', 'intro'):
            out.append(self.boss)
        return out

    # ================================================================ states
    def enter_title(self):
        self.state = 'title'
        self.state_t = 0
        best = RunState.best_floor()
        if best > TOWER_FLOORS:
            text = '최고 기록   ·   탑 정복!'
        elif best:
            text = f'최고 기록   ·   {best}층'
        else:
            text = ''
        self.screens.show_title(text)
        self.ui.show_hud(False)
        self.sound.play_music('ambient', .5)

    def start_game(self):
        self.screens.hide_title()
        self.begin_intro(Vec3(camera.position))

    def begin_intro(self, cam_from):
        self.state = 'intro'
        self.state_t = 0
        self.ui.show_hud(True)
        self.intro_from = cam_from
        self.cam_focus = self.player.position + Vec3(0, 1, 0)

    def pause(self):
        if self.state in ('play', 'boss_intro', 'intro'):
            self.paused_from = self.state
            self.state = 'paused'
            self._freeze(True)
            self.screens.show_pause()
            self.sound.play('ui', 1, None)

    def resume(self):
        if self.state == 'paused':
            self.screens.clear()
            self.state = self.paused_from
            self._freeze(False)

    def quit_game(self):
        application.quit()

    def apply_settings(self):
        s = self.settings
        self.sound.set_volumes(s['master'] / 100, s['music'] / 100, s['sfx'] / 100)
        self.fx.show_numbers = s['numbers']
        from ursina import window
        if window.fullscreen != s['fullscreen']:
            window.fullscreen = s['fullscreen']
        window.fps_counter.enabled = s['fps']

    def go_title(self):
        if self.state == 'paused':
            self._freeze(False)
        self.transition(self._do_go_title, 4)

    def _do_go_title(self):
        self.screens.clear()
        self.screens.hide_end()
        self.shop.close()
        self.clear_floor()
        self.run = RunState()
        self.build_floor()
        self.ui.fade_to(0, 2)
        self.enter_title()

    def _freeze(self, frozen):
        for c in [self.player, self.boss] + self.monsters:
            if c:
                c.set_frozen(frozen)

    # ---------------------------------------------------------------- floor transitions
    def transition(self, then, fade_speed=4):
        """화면을 어둡게 한 뒤 then() 실행"""
        self.state = 'transition'
        self.state_t = 0
        self.ui.fade_to(1, fade_speed)
        invoke(then, delay=1.0 / fade_speed + .05)

    def restart(self):
        """1층부터 완전히 초기화"""
        if self.state in ('transition',):
            return
        if self.state == 'paused':
            self._freeze(False)
        self.sound.play('ui', 1, None)
        self.transition(self._do_restart, 5)

    def _do_restart(self):
        self.screens.clear()
        self.screens.hide_end()
        self.shop.close()
        self.clear_floor()
        self.run = RunState()
        self.build_floor()
        self.sound.play_music('ambient', .5)
        self.begin_intro(self.player.position + self.cam_offset + Vec3(0, 6, -4))
        camera.position = self.intro_from
        self.ui.fade_to(0, 1.5)

    def ascend(self):
        """계단을 올라 휴식처로: 플레이어가 계단을 직접 걸어 올라가고, 꼭대기 근처에서 화면이 어두워진다"""
        p = self.player
        self.run.hp = p.hp
        self.state = 'climb'
        self.state_t = 0
        self.climb_faded = False
        p.state = 'climb'
        p.step_t = 0
        self.sound.play('gate', .6, (1.3, 1.4))

    def update_climb(self, dt):
        p = self.player
        sx, z0, z1, rise, hw = self.level.stairs_ramp
        p.climb_tick(dt, sx)
        # 꼭대기 직전부터 어두워지기 시작해, 꼭대기를 넘어 어둠 속으로 걸어 들어가며 전환된다
        if not self.climb_faded and (p.z > z1 - .35 or self.state_t > 3.0):
            self.climb_faded = True
            self.ui.fade_to(1, 1.25)
            invoke(self._open_shop, delay=1 / 1.25 + .05)

    def _open_shop(self):
        self.run.floor += 1
        self.state = 'shop'
        self.ui.show_hud(False)
        self.ui.fade_to(.0, 3)
        self.shop.open()
        self.sound.play_music('ambient', .35)

    def leave_shop(self):
        if self.state != 'shop':
            return
        self.sound.play('ui', 1, None)
        self.shop.close()
        self.transition(self._next_floor, 4)

    def _next_floor(self):
        self.clear_floor()
        self.build_floor()
        if self.run.floor in BOSSES:
            self.sound.play_music('ambient', .5)
        self.begin_intro(self.player.position + self.cam_offset + Vec3(0, 5, -3))
        camera.position = self.intro_from
        self.ui.fade_to(0, 1.5)

    # ================================================================ events
    def on_player_hurt(self, amount):
        self.ui.flash_hurt(min(1.5, .5 + amount / 20))
        self.shake(.28)
        self.sound.play('hurt', .9)

    def on_player_dead(self):
        self.state = 'dead_wait'
        self.state_t = 0
        self.sound.stop_music()
        self.sound.play('defeat', 1, None)
        self.shake(.5)
        self.new_record = self.run.record()

    def on_monster_killed(self, m):
        self.run.kills += 1
        if not m.summoned:
            spill_gold(self, m.position, m.gold)
            if random.random() < m.cfg['drop'] and self.drops < 2:
                self.drops += 1
                self.items.append(Potion(self, m.position, dropped=True))

    def on_boss_phase2(self, boss):
        self.ui.show_banner(f'{boss.name}이(가) 분노했다!', '공격이 더 빠르고 강해진다', 2.4,
                            color.rgb32(255, 90, 120))
        self.sound.play('roar', 1, (.85, .9))
        self.shake(.45)
        self.lighting.set_ambient((.24, .12, .2))

    def on_boss_killed(self, boss):
        self.sound.stop_music()
        for m in self.monsters:
            if m.alive:
                m.take_damage(9999, Vec3(0, 0, 1))
        for o in list(self.orbs):
            o.explode()
        if boss.cfg['gold']:
            spill_gold(self, boss.position, boss.cfg['gold'])
        self.lighting.set_ambient((.17, .16, .24))
        if self.run.floor >= TOWER_FLOORS:
            self.state = 'victory_wait'
            self.state_t = 0
            self.run.record(cleared=True)
        else:
            self.ui.show_banner(f'{boss.name} 처치!', '위층으로 가는 계단이 열렸다', 3.0)
            self.sound.play('victory', .8, None)
            self.floor_cleared = True
            invoke(self._open_stairs_after_boss, delay=2.0)

    def _open_stairs_after_boss(self):
        if self.level and self.level.open_stairs():
            self.sound.play('gate', 1, None)
            self.shake(.3)

    def shake(self, amount):
        if not self.settings['shake']:
            return
        self.trauma = min(1.0, self.trauma + amount)

    # ================================================================ progression
    def alive_count(self):
        return sum(1 for m in self.monsters if m.alive and not m.summoned)

    def objective_text(self):
        if self.boss and self.boss.alive:
            if self.boss_started:
                return f'목표: {self.boss.name}을(를) 처치하라'
            return '목표: 북쪽 보스의 방으로 향하라'
        if self.floor_cleared:
            return '목표: 계단을 올라 위층으로'
        return f'목표: 몬스터를 모두 처치하라  (남은 적 {self.alive_count()})'

    def check_progress(self):
        p = self.player
        if self.boss is None and not self.floor_cleared and self.alive_count() == 0:
            self.floor_cleared = True
            self.level.open_stairs()
            self.sound.play('gate', 1, None)
            self.shake(.3)
            self.ui.show_banner('층 클리어!', '북쪽 계단의 철문이 열렸다', 2.6)
        if self.boss and not self.boss_started and 'G' in self.level.gates:
            if self.alive_count() == 0 and self.level.gates['G'].closed:
                self.level.gates['G'].open()
                self.level.mark_flow_dirty()
                self.sound.play('gate', 1, None)
            if self.level.in_boss_room(p.position):
                self.start_boss()
        if self.floor_cleared and not self.level.gates['S'].closed and                 (self.level.at_stairs_foot(p.position) or self.level.on_stairs(p.position)):
            self.ascend()

    def start_boss(self):
        self.boss_started = True
        self.level.gates['G'].close()
        self.level.mark_flow_dirty()
        self.state = 'boss_intro'
        self.state_t = 0
        self.boss.activate()
        self.sound.play('gate', .8, (1.2, 1.3))
        self.sound.play_music('boss_music', .55)
        b = self.boss.cfg
        self.ui.show_banner(b['name'], b['title'], 3.2, color.rgb32(220, 170, 255))

    # ================================================================ input
    def mouse_ground(self):
        mw = application.base.mouseWatcherNode
        if not mw.has_mouse():
            return None
        near, far = Point3(), Point3()
        application.base.camLens.extrude(mw.get_mouse(), near, far)
        near = self.render.get_relative_point(application.base.cam, near)
        far = self.render.get_relative_point(application.base.cam, far)
        if abs(far.y - near.y) < 1e-5:
            return None
        t = (1.0 - near.y) / (far.y - near.y)
        return Vec3(near + (far - near) * t)

    def input(self, key):
        s = self.state
        if key == 'f3':
            self.settings.toggle('fps')
            self.apply_settings()
        if s in ('title', 'paused', 'victory', 'defeat') and self.screens.input(key):
            return
        if s == 'play':
            if key in ('space', 'j'):
                self.player.request_attack()
            elif key == 'left mouse down':
                self.player.request_attack(self.mouse_ground())
            elif key in ('shift', 'left shift', 'right shift', 'k', 'right mouse down'):
                self.player.request_dodge()
            elif key == 'escape':
                self.pause()
        elif s in ('intro', 'boss_intro'):
            if key == 'escape':
                self.pause()
        elif s == 'shop':
            if key in ('enter', 'space'):
                self.leave_shop()
            elif key in '1234567' and len(key) == 1:
                self.shop.buy_index(int(key) - 1)

    # ================================================================ update
    def update(self):
        dt = min(time.dt, 1 / 20)
        s = self.state
        self.state_t += dt
        self.ui.update(dt)
        self.screens.update(dt)
        if s in ('paused', 'loading', 'transition', 'shop'):
            if s == 'shop':
                self.fx.update(dt)
            return

        p = self.player
        if s == 'title':
            a = self.state_t * .12
            center = p.position + Vec3(0, 0, 8)
            focus = center + Vec3(math.sin(a) * 4, 0, math.cos(a) * 6)
            camera.position = focus + Vec3(math.sin(a + 2.4) * 18, 11, math.cos(a + 2.4) * 18)
            self.aim_camera(focus)
            self.cam_focus = focus
            self.lighting.update(dt, focus)
            self.fx.update(dt)
            self.level.update(dt, Vec3(0, 0, -999))
            for it in self.items:
                if isinstance(it, Potion):
                    it.tick(dt)
            return

        if s == 'play':
            self.run.time += dt
            p.tick(dt)
            self.check_progress()
        elif s == 'climb':
            self.update_climb(dt)
        else:
            # 연출 중에는 조작 없이 애니메이션만 갱신
            if p.state in ('run', 'attack', 'dodge', 'hurt'):
                p.state = 'idle'
                p.play('Idle', blend=.25)
            p.update_anim(dt)
            p.update_flash(dt)

        if self.state == 'transition':
            return
        self.level.update_flow(p.position)
        for m in list(self.monsters):
            if s == 'boss_intro' and m.state != 'dead':
                m.update_anim(dt)
                continue
            m.tick(dt)
        if self.boss:
            self.boss.tick(dt)
        for o in list(self.orbs):
            o.tick(dt)
        for it in list(self.items):
            it.tick(dt)
        for c in self.chests:
            c.tick(dt)

        # 상태 전환 타이머
        if s == 'intro':
            if self.state_t > 1.6:
                self.state = 'play'
                f = self.run.floor
                title = f'탑 {f}층' + ('  ·  보스' if f in BOSSES else '')
                self.ui.show_banner(title, FLOOR_FLAVOR.get(f, ''), 2.8)
        elif s == 'boss_intro':
            if self.state_t > 3.6:
                self.state = 'play'
        elif s == 'victory_wait':
            if self.state_t > 1.2 and p.state != 'victory':
                p.celebrate()
                self.sound.play('victory', 1, None)
                self.ui.show_banner('승리!', '', 2.0)
            if self.state_t > 3.4:
                self.state = 'victory'
                self.ui.show_hud(False)
                self.screens.show_end(True, self.stats_text())
        elif s == 'dead_wait':
            if self.state_t > 2.4:
                self.state = 'defeat'
                sub = f'탑 {self.run.floor}층에서 쓰러졌다…' + ('   (최고 기록 갱신!)' if self.new_record else '')
                self.ui.show_hud(False)
                self.screens.show_end(False, self.stats_text(), sub)

        self.update_camera(dt, s)
        self.lighting.update(dt, p.position if s != 'boss_intro' else self.cam_focus)
        self.level.update(dt, p.position)
        self.fx.update(dt)
        self.fx.pointers(p.position, self.pointer_targets() if s == 'play' else [])

    def pointer_targets(self):
        """남은 몬스터(빨강), 보스(보라), 열린 계단(파랑) 방향"""
        out = []
        for m in self.monsters:
            if m.alive and not m.summoned:
                out.append((m.position, (1, .32, .2)))
        if self.boss and self.boss.alive and not self.boss_started and not out:
            out.append((self.boss.position, (.75, .4, 1)))
        lv = self.level
        if self.floor_cleared and lv.stairs_ramp and 'S' in lv.gates and not lv.gates['S'].closed:
            sx, z0, z1, rise, hw = lv.stairs_ramp
            out.append((Vec3(sx, 0, z0), (.45, .75, 1)))
        return out

    def stats_text(self):
        r = self.run
        m, sec = divmod(int(r.time), 60)
        return (f'도달 층  {r.floor}층     플레이 시간  {m:02d}:{sec:02d}     처치  {r.kills}     '
                f'받은 피해  {int(r.damage_taken)}')

    @staticmethod
    def aim_camera(target, roll=0.0):
        """롤(기울기) 없이 카메라가 target 을 바라보게 한다."""
        d = target - camera.position
        horiz = math.hypot(d.x, d.z)
        camera.rotation = Vec3(math.degrees(math.atan2(-d.y, horiz)), math.degrees(math.atan2(d.x, d.z)), roll)

    def update_camera(self, dt, s):
        p = self.player
        focus = p.position + Vec3(0, 1, 0)
        offset = self.cam_offset
        if s == 'boss_intro' and self.state_t < 3.0 and self.boss:
            focus = self.boss.position + Vec3(0, 2, 0)
            offset = self.cam_offset * .78
        elif s in ('victory', 'victory_wait'):
            offset = self.cam_offset * .62
        elif s in ('defeat', 'dead_wait'):
            offset = self.cam_offset * .7
        else:
            # 이동 방향을 살짝 앞서 보여준다
            mv = p.move_input() if s == 'play' else Vec3(0, 0, 0)
            focus += mv * 1.2
        self.cam_focus = lerp(self.cam_focus, focus, min(1, dt * (2.2 if s == 'boss_intro' else 6)))
        target = self.cam_focus + offset

        if s == 'intro':
            k = min(1, self.state_t / 1.5)
            k = 1 - (1 - k) ** 3
            camera.position = lerp(self.intro_from, target, k)
            self.aim_camera(self.cam_focus)
            return
        camera.position = lerp(camera.position, target, min(1, dt * 7))
        roll = 0
        if self.trauma > 0:
            self.trauma = max(0, self.trauma - dt * 1.6)
            k = self.trauma ** 2
            camera.position += Vec3(random.uniform(-1, 1), random.uniform(-1, 1), random.uniform(-1, 1)) * .55 * k
            roll = random.uniform(-1, 1) * 1.5 * k
        self.aim_camera(self.cam_focus, roll)
