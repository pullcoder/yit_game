"""플레이어 (기사)"""
import math
import random

from ursina import Vec3, Vec4, held_keys

from .character import Character, flat, yaw_of
from .config import PLAYER

ATTACKS = ['1H_Melee_Attack_Slice_Diagonal', '1H_Melee_Attack_Slice_Horizontal', '1H_Melee_Attack_Chop']
HIDE = ('1H_Sword_Offhand', 'Badge_Shield', 'Rectangle_Shield', 'Spike_Shield', '2H_Sword')


class Player(Character):
    def __init__(self, game, position):
        super().__init__('models/player/Knight.glb', hide_parts=HIDE, upright_fix=True, position=position)
        self.game = game
        self.radius = PLAYER['radius']
        self.upgraded = False
        self.apply_run(game.run)
        self.state = 'idle'
        self.state_t = 0
        self.combo = 0
        self.queued = False
        self.hit_done = False
        self.invuln = 0
        self.dodge_cd = 0
        self.dodge_dir = Vec3(0, 0, 1)
        self.hand = self.actor.expose_joint(None, 'modelRoot', 'handslot.r')
        self.step_t = 0
        self.play('Idle', blend=0)

    def apply_run(self, run):
        """런 상태(상점 강화)를 능력치에 반영"""
        self.max_hp = run.max_hp
        self.hp = run.max_hp if run.hp is None else min(run.hp, run.max_hp)
        self.attack_power = run.attack
        self.attack_range = run.attack_range
        self.speed = run.speed
        self.dodge_cooldown = run.dodge_cooldown
        self.crit = run.crit
        if run.levels['weapon'] and not self.upgraded:
            self.show_great_sword()

    # ------------------------------------------------------------ input
    def move_input(self):
        x = (held_keys['d'] or held_keys['right arrow']) - (held_keys['a'] or held_keys['left arrow'])
        z = (held_keys['w'] or held_keys['up arrow']) - (held_keys['s'] or held_keys['down arrow'])
        v = Vec3(x, 0, z)
        return v.normalized() if v.length() > 0 else v

    def request_attack(self, aim_point=None):
        if self.state in ('idle', 'run'):
            self.start_attack(0, aim_point)
        elif self.state == 'attack' and self.anim_frac() > .35:
            self.queued = True
            self.queued_aim = aim_point

    def request_dodge(self):
        if self.dodge_cd > 0 or self.state in ('dead', 'dodge', 'victory'):
            return
        if self.state == 'attack' and not self.hit_done:
            return
        d = self.move_input()
        self.dodge_dir = d if d.length() > 0 else self.facing()
        self.face_now(self.dodge_dir)
        self.state = 'dodge'
        self.state_t = 0
        self.dodge_cd = self.dodge_cooldown
        self.play('Dodge_Forward', loop=False, rate=1.7, blend=.06, restart=True)
        self.game.sound.play('dodge', .7)
        self.game.fx.dust(self.position, 8)

    # ------------------------------------------------------------ combat
    def auto_target(self):
        best, best_score = None, 1e9
        fwd = self.facing()
        for e in self.game.enemies():
            d = flat(e.position - self.position)
            dist = d.length()
            if dist > 4.5:
                continue
            ang = math.degrees(math.acos(max(-1, min(1, d.normalized().dot(fwd))))) if dist > .01 else 0
            score = dist + ang / 45
            if score < best_score:
                best, best_score = e, score
        return best

    def start_attack(self, index, aim_point=None):
        self.state = 'attack'
        self.state_t = 0
        self.combo = index % 3
        self.queued = False
        self.hit_done = False
        if aim_point is not None:
            self.face_now(flat(aim_point - self.position))
        else:
            mv = self.move_input()
            target = self.auto_target()
            if target:
                self.face_now(flat(target.position - self.position))
            elif mv.length() > 0:
                self.face_now(mv)
        self.play(ATTACKS[self.combo], loop=False, rate=PLAYER['attack_rate'] * (0.9 if self.combo == 2 else 1),
                  blend=.06, restart=True)
        self.game.sound.play('swing1' if self.combo % 2 == 0 else 'swing2', .8)

    def do_hit(self):
        self.hit_done = True
        fwd = self.facing()
        dmg = self.attack_power * (1.5 if self.combo == 2 else 1.0)
        rng = self.attack_range + (.5 if self.combo == 2 else 0)
        arc = PLAYER['attack_arc'] + (30 if self.combo == 2 else 0)
        col = (1, .75, .3) if self.upgraded else (.75, .85, 1)
        self.game.fx.slash(self.position, self.rotation_y, rng, arc, col)
        hit_any = False
        for e in list(self.game.enemies()):
            d = flat(e.position - self.position)
            dist = d.length()
            if dist > rng + e.radius:
                continue
            if dist > .3:
                ang = math.degrees(math.acos(max(-1, min(1, d.normalized().dot(fwd)))))
                if ang > arc / 2 + (25 if dist < 1.4 else 0):
                    continue
            crit = random.random() < self.crit
            amount = int(dmg * random.uniform(.9, 1.1) * (1.6 if crit else 1))
            e.take_damage(amount, d.normalized() if dist > .01 else fwd, crit)
            hit_any = True
        if hit_any:
            self.game.shake(.18 if self.combo == 2 else .1)
            self.game.sound.play('hit', .9)

    def take_damage(self, amount, source_pos=None):
        if self.state in ('dead', 'victory') or self.invuln > 0 or self.state == 'dodge':
            return False
        self.hp = max(0, self.hp - amount)
        self.game.run.damage_taken += amount
        self.invuln = PLAYER['hurt_invuln']
        self.flash((1, .15, .1), 1.0, .25)
        self.game.on_player_hurt(amount)
        if source_pos is not None:
            push = flat(self.position - source_pos)
            if push.length() > .01:
                self.position = self.game.level.move(self.position, push.normalized() * .45, self.radius)
        if self.hp <= 0:
            self.die()
        elif self.state != 'attack' or amount >= 15:
            self.state = 'hurt'
            self.state_t = 0
            self.play('Hit_A', loop=False, rate=1.6, blend=.05, restart=True)
        return True

    def heal(self, amount):
        self.hp = min(self.max_hp, self.hp + amount)

    def show_great_sword(self):
        self.upgraded = True
        for np in self.actor.find_all_matches('**/1H_Sword'):
            np.hide()
        for np in self.actor.find_all_matches('**/2H_Sword'):
            np.show()
            np.set_shader_input('emission', Vec4(1, .7, .25, .45))

    def die(self):
        self.state = 'dead'
        self.play('Death_A', loop=False, blend=.1)
        self.game.on_player_dead()

    def celebrate(self):
        self.state = 'victory'
        self.play('Cheer', loop=True, blend=.3)

    # ------------------------------------------------------------ update
    def tick(self, dt):
        self.state_t += dt
        self.invuln = max(0, self.invuln - dt)
        self.dodge_cd = max(0, self.dodge_cd - dt)
        self.update_flash(dt)
        level = self.game.level

        if self.state in ('idle', 'run'):
            mv = self.move_input()
            if mv.length() > 0:
                self.position = level.move(self.position, mv * self.speed * dt, self.radius)
                self.face(mv, dt, 14)
                if self.state != 'run':
                    self.state = 'run'
                self.play('Running_A', rate=1.15)
                self.step_t -= dt
                if self.step_t <= 0:
                    self.step_t = .3
                    self.game.fx.dust(self.position, 2, (.4, .37, .33))
            else:
                self.state = 'idle'
                self.play('Idle')

        elif self.state == 'attack':
            f = self.anim_frac()
            if f < .32:
                self.position = level.move(self.position, self.facing() * 2.6 * dt, self.radius)
            if .18 < f < .55:
                tip = self.hand.get_pos(self.game.render) if not self.hand.is_empty() else self.position
                col = (1, .75, .3) if self.upgraded else (.85, .9, 1)
                self.game.fx.spawn(tip + self.facing() * .5, (0, .5, 0), col, .35, .22)
            if not self.hit_done and f >= .38:
                self.do_hit()
            if self.queued and f >= .55:
                self.start_attack(self.combo + 1, getattr(self, 'queued_aim', None))
            elif f >= .86:
                self.state = 'idle'
                self.play('Idle', blend=.2)

        elif self.state == 'dodge':
            k = 1 - self.state_t / PLAYER['dodge_time']
            if k > 0:
                self.position = level.move(self.position, self.dodge_dir * PLAYER['dodge_speed'] * (0.35 + k) * dt,
                                           self.radius)
            if self.state_t >= PLAYER['dodge_time'] + .08:
                self.state = 'idle'

        elif self.state == 'hurt':
            if self.state_t > .38:
                self.state = 'idle'

        self.y = level.ground_y(self.x, self.z)   # 계단 위에서는 높이를 따라간다
        self.update_anim(dt)

    def climb_tick(self, dt, target_x, speed=2.1):
        """계단 오르기 연출: 조작 없이 계단 가운데로 붙으며 한 칸씩 올라간다"""
        level = self.game.level
        self.x += (target_x - self.x) * min(1, dt * 4)
        self.z += speed * dt
        self.y = level.ground_y(self.x, self.z)
        self.face(Vec3(0, 0, 1), dt, 10)
        self.play('Walking_A' if self.has_anim('Walking_A') else 'Running_A', rate=1.15, blend=.2)
        self.step_t -= dt
        if self.step_t <= 0:
            self.step_t = .32
            self.game.fx.dust(self.position, 3, (.4, .37, .33))
        self.update_flash(dt)
        self.update_anim(dt)
