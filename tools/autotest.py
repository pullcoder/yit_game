"""
자동 플레이 테스트: 봇이 게임을 처음부터 끝까지 플레이하며 스크린샷과 로그를 남긴다.

    python tools/autotest.py <출력폴더>
"""
import random
import sys
import time as systime
import traceback
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
OUT = Path(sys.argv[1] if len(sys.argv) > 1 else ROOT / 'autotest_out')
OUT.mkdir(parents=True, exist_ok=True)

import main  # noqa: E402
from panda3d.core import Filename, PNMImage  # noqa: E402
from ursina import Entity, Vec3, application, held_keys, time  # noqa: E402

app, game = main.create_app()
log_lines = []


def log(*a):
    line = f'[{systime.perf_counter() - T0:6.1f}s] ' + ' '.join(str(x) for x in a)
    print(line, flush=True)
    log_lines.append(line)


def shot(name):
    img = PNMImage()
    application.base.win.get_screenshot(img)
    img.write(Filename.fromOsSpecific(str(OUT / f'{name}.png')))
    log('screenshot', name)


def release():
    for k in 'wasd':
        held_keys[k] = 0


def steer_keys(d):
    release()
    if d.z > .38: held_keys['w'] = 1
    if d.z < -.38: held_keys['s'] = 1
    if d.x > .38: held_keys['d'] = 1
    if d.x < -.38: held_keys['a'] = 1


class Driver(Entity):
    def __init__(self):
        super().__init__()
        self.t = 0
        self.phase = 'title'
        self.phase_t = 0
        self.shots = set()
        self.last_log = 0
        self.god = True
        self.attack_t = 0
        self.frames = 0
        self.fps_samples = []

    def once(self, name, cond=True):
        if cond and name not in self.shots:
            self.shots.add(name)
            shot(name)

    def goto(self, phase):
        log('phase ->', phase)
        self.phase = phase
        self.phase_t = 0
        release()

    def bot_target(self):
        g = game
        p = g.player
        enemies = [e for e in g.enemies() if e.alive]
        if enemies:
            return min(enemies, key=lambda e: (e.position - p.position).length()), 'enemy'
        dormant = [m for m in g.monsters if m.alive and m.state == 'dormant']
        if dormant:
            return min(dormant, key=lambda e: (e.position - p.position).length()), 'enemy'
        if g.boss and g.boss.alive and not g.boss_started:
            return g.boss.position, 'move'
        for c in g.chests:
            if not c.opened:
                return c, 'chest'
        if g.floor_cleared and g.level.stairs_pos is not None and not g.level.gates['S'].closed:
            return g.level.stairs_pos + Vec3(0, 0, .5), 'move'
        return None, None

    def update(self):
        self.t += time.dt
        self.phase_t += time.dt
        self.frames += 1
        if time.dt > 0:
            self.fps_samples.append(1 / time.dt)
        g = game
        p = g.player
        try:
            if self.t - self.last_log > 4:
                self.last_log = self.t
                fps = sum(self.fps_samples[-60:]) / max(1, len(self.fps_samples[-60:]))
                log(f'state={g.state} floor={g.run.floor} hp={p.hp:.0f}/{p.max_hp} gold={g.run.gold} '
                    f'kills={g.run.kills} alive={g.alive_count()} cleared={g.floor_cleared} '
                    f'pos=({p.x:.1f},{p.z:.1f}) boss={(g.boss.state, g.boss.hp) if g.boss else None} '
                    f'fps~{fps:.0f} fx={len(g.fx.active)} items={len(g.items)} lights={len(g.lighting.lights)}')

            if self.phase == 'title':
                if self.phase_t > 2.5:
                    self.once('01_title')
                    g.run.levels['atk'] = 5          # 테스트 시간 단축용
                    g.player.apply_run(g.run)
                    g.input('enter')
                    self.goto('fight')
                    self.floor_seen = 0
                    self.stuck_t = 0
                    self.last_pos = Vec3(p.position)
                return

            if self.phase == 'fight':
                if self.god and p.hp < 45:
                    p.hp = p.max_hp
                f = g.run.floor
                if g.state == 'shop':
                    release()
                    self.once(f'shop_f{f}')
                    for key in ('weapon', 'atk', 'hp', 'crit', 'speed', 'dodge', 'atk', 'hp'):
                        g.shop.buy(key)
                    if self.phase_t > .5:
                        self.once(f'shop_after_f{f}')
                        g.input('enter')
                        self.phase_t = 0
                    return
                if g.state == 'intro' and f != self.floor_seen and g.state_t > 1.5:
                    self.floor_seen = f
                    self.once(f'floor{f:02d}_start')
                if g.state == 'boss_intro':
                    release()
                    if g.state_t > 1.6:
                        self.once(f'floor{f:02d}_boss_intro')
                    return
                if g.state in ('victory_wait', 'victory'):
                    release()
                    if g.state == 'victory':
                        self.once('99_victory')
                        self.goto('restart')
                    elif g.state_t > 1.9:
                        self.once('98_victory_pose')
                    return
                if g.state != 'play':
                    release()
                    return
                target, kind = self.bot_target()
                if target is None:
                    release()
                    return
                tpos = target.position if hasattr(target, 'position') else target
                d = Vec3(tpos.x - p.x, 0, tpos.z - p.z)
                dist = d.length()
                reach = (target.radius + 1.6) if kind == 'enemy' else 0.6
                if kind == 'enemy' and target.state == 'dormant' and dist < 6:
                    reach = 99
                if dist > reach:
                    steer_keys(g.level.steer(p.position, tpos))
                    # 막혔을 때 탈출
                    if (p.position - self.last_pos).length() < .05:
                        self.stuck_t += time.dt
                    else:
                        self.stuck_t = 0
                    if self.stuck_t > 1.5:
                        log('stuck -> nudge', kind, f'({p.x:.1f},{p.z:.1f})')
                        p.position = g.level.move(p.position, Vec3(random.uniform(-1, 1), 0, random.uniform(-1, 1)), p.radius)
                        self.stuck_t = 0
                else:
                    release()
                    if kind == 'enemy' and target.state != 'dormant':
                        self.attack_t -= time.dt
                        if self.attack_t <= 0:
                            self.attack_t = .12
                            g.input('space')
                self.last_pos = Vec3(p.position)
                if f == 1:
                    self.once('02_awaken', any(m.state == 'awaken' for m in g.monsters))
                    self.once('03_combat', any(m.state == 'attack' for m in g.monsters) and p.state == 'attack')
                self.once(f'coins_f{f}', sum(1 for it in g.items if type(it).__name__ == 'Coin') >= 4)
                self.once(f'floor{f:02d}_cleared', g.floor_cleared and g.boss is None and g.state_t > 0)
                if g.boss and g.boss_started:
                    self.once(f'floor{f:02d}_boss_fight', g.boss.state in ('cast', 'charge', 'charge_windup', 'melee'))
                    self.once(f'floor{f:02d}_boss_phase2', g.boss.phase == 2)
                if self.phase_t > 1500:
                    log('TIMEOUT in fight')
                    self.finish(False)

            elif self.phase == 'restart':
                if self.phase_t > 1.0 and g.state == 'victory':
                    g.restart()
                if g.state == 'play' and self.phase_t > 3:
                    self.once('r1_restart')
                    log(f'after restart floor={g.run.floor} gold={g.run.gold} atk={g.run.attack}')
                    g.input('escape')
                    self.goto('pause')

            elif self.phase == 'pause':
                if self.phase_t > .6:
                    self.once('r2_pause')
                    g.input('escape')
                    self.goto('defeat')

            elif self.phase == 'defeat':
                if self.phase_t > .5 and p.alive and p.state != 'dead':
                    p.invuln = 0
                    p.take_damage(9999)
                if g.state == 'defeat':
                    self.once('r3_defeat')
                    self.finish(True)

        except Exception:
            log('EXCEPTION in driver', traceback.format_exc())
            self.finish(False)

    def finish(self, ok):
        fps = sorted(self.fps_samples[60:]) if len(self.fps_samples) > 120 else sorted(self.fps_samples)
        if fps:
            log(f'fps median={fps[len(fps) // 2]:.0f} p5={fps[len(fps) // 20]:.0f}')
        log('RESULT', 'PASS' if ok else 'FAIL')
        (OUT / 'log.txt').write_text('\n'.join(log_lines), encoding='utf-8')
        application.quit()


T0 = systime.perf_counter()
driver = Driver()
app.run()
