"""일반 몬스터 (해골 졸병 / 전사 / 도적)"""
import math
import random

from ursina import Vec3, color, destroy

from .character import Character, flat
from .config import MONSTER_ATTACK_ARC, MONSTERS, floor_scale

ATTACK_ANIMS = ['1H_Melee_Attack_Chop', '1H_Melee_Attack_Slice_Diagonal', '1H_Melee_Attack_Stab']
ATTACK_COLOR = (1, .18, .08)


class Monster(Character):
    is_boss = False

    def __init__(self, game, kind, position, zone, summoned=False):
        cfg = MONSTERS[kind]
        super().__init__(f'models/monsters/{cfg["model"]}.glb', position=position, scale=cfg['scale'])
        self.game = game
        self.kind = kind
        self.cfg = cfg
        self.zone = zone
        mult = floor_scale(game.run.floor)
        self.max_hp = int(cfg['hp'] * mult['hp'])
        self.hp = self.max_hp
        self.damage = int(round(cfg['damage'] * mult['damage']))
        self.gold = int(round(cfg['gold'] * mult['gold']))
        self.radius = .6 * cfg['scale']
        self.speed = cfg['speed'] * mult['speed'] * random.uniform(.92, 1.08)
        self.summoned = summoned
        self.cooldown = random.uniform(.3, 1.0)
        self.state_t = 0
        self.hit_done = False
        self.death_t = 0
        self.alert_t = -1
        self.marker = None
        self.attack_anim = None
        self.windup = 0
        self.attach(f'models/weapons/{cfg["weapon"]}.gltf', 'handslot.r')
        if cfg['shield']:
            self.attach(f'models/weapons/{cfg["shield"]}.gltf', 'handslot.l')
        self.rotation_y = random.uniform(0, 360)

        if summoned:
            self.state = 'spawning'
            self.play('Spawn_Ground_Skeletons' if self.has_anim('Spawn_Ground_Skeletons') else 'Spawn_Ground',
                      loop=False, blend=0)
            game.fx.dust(self.position, 16, (.5, .3, .7))
        elif cfg['lying']:
            self.state = 'dormant'
            self.play('Skeletons_Inactive_Floor_Pose', loop=True, blend=0)
        else:
            self.state = 'dormant'
            self.play('Skeleton_Inactive_Standing_Pose', loop=True, blend=0)

    # ------------------------------------------------------------ states
    def awaken(self, delay=0.0):
        if self.state != 'dormant':
            return
        if delay > 0:
            self.alert_t = delay
            return
        self.state = 'awaken'
        self.state_t = 0
        anim = 'Skeletons_Awaken_Floor' if self.cfg['lying'] else 'Skeletons_Awaken_Standing'
        self.play(anim, loop=False, rate=1.25, blend=.05)
        self.game.sound.play('awaken', .7)
        self.game.fx.dust(self.position, 12)
        # 근처의 동료도 깨운다
        for m in self.game.monsters:
            if m is not self and m.state == 'dormant' and m.zone == self.zone:
                if (m.position - self.position).length() < 9:
                    m.awaken(random.uniform(.2, .7))

    def take_damage(self, amount, direction, crit=False):
        if not self.alive:
            return
        self.hp -= amount
        self.flash((1, 1, 1), 1.2, .14)
        g = self.game
        g.fx.burst(self.chest_pos(), 10, (1, .92, .7), 5, .18, .35, -10)
        g.fx.number(self.chest_pos() + Vec3(0, .9, 0), str(amount) + ('!' if crit else ''),
                    color.rgb(1, .85, .3) if crit else color.white, 22 if crit else 17)
        attacking = self.state == 'attack' and not self.hit_done
        if not attacking:
            self.position = g.level.move(self.position, flat(direction) * (.55 if self.kind != 'warrior' else .3),
                                         self.radius)
        if self.state in ('dormant', 'awaken', 'spawning'):
            self.state = 'chase'
        if self.hp <= 0:
            self.die()
            return
        # 공격 예고(붉은 부채꼴)가 시작되면 맞아도 끊기지 않고 끝까지 휘두른다 (슈퍼아머)
        if self.state != 'attack':
            self.clear_marker()
            self.set_glow((0, 0, 0), 0)
            self.state = 'hurt'
            self.state_t = 0
            self.play(random.choice(('Hit_A', 'Hit_B')), loop=False, rate=1.5, blend=.04, restart=True)

    def die(self):
        self.clear_marker()
        self.alive = False
        self.state = 'dead'
        self.state_t = 0
        self.flash((1, 1, 1), 1.2, .14)     # 공격 예고 발광을 덮어쓰고 자연스럽게 사라지게
        anim = 'Death_C_Skeletons' if self.has_anim('Death_C_Skeletons') else 'Death_A'
        self.play(anim, loop=False, rate=1.1, blend=.05)
        self.game.sound.play('bones', .8)
        self.game.fx.burst(self.chest_pos(), 18, (.85, .8, .7), 4, .22, .7, -9)
        self.game.on_monster_killed(self)

    # ------------------------------------------------------------ update
    def tick(self, dt):
        self.state_t += dt
        self.update_flash(dt)
        g = self.game
        p = g.player

        if self.state == 'dead':
            if self.state_t > 2.6:
                self.y -= dt * .9
                if self.state_t > 4.2:
                    self.remove()
                    return
            self.update_anim(dt)
            return

        to_player = flat(p.position - self.position)
        dist = to_player.length()
        self.cooldown = max(0, self.cooldown - dt)

        if self.state == 'dormant':
            if self.alert_t > 0:
                self.alert_t -= dt
                if self.alert_t <= 0:
                    self.awaken()
            elif dist < self.cfg['sight'] and p.alive and g.level.line_of_sight(self.position, p.position):
                self.awaken()

        elif self.state in ('awaken', 'spawning'):
            if self.anim_frac() >= .97:
                self.state = 'chase'

        elif self.state == 'chase':
            if not p.alive or p.state == 'dead':
                self.play('Idle_Combat' if self.has_anim('Idle_Combat') else 'Idle')
            elif dist <= self.cfg['attack_range']:
                self.face(to_player, dt, 10)
                if self.cooldown <= 0:
                    self.start_attack()
                else:
                    self.play('Idle_Combat' if self.has_anim('Idle_Combat') else 'Idle', blend=.2)
            else:
                direction = g.level.steer(self.position, p.position)
                direction += self.separation() * 1.2
                if direction.length() > .01:
                    direction = direction.normalized()
                    self.position = g.level.move(self.position, direction * self.speed * dt, self.radius)
                    self.face(direction, dt, 8)
                self.play(self.cfg['run_anim'], rate=1.1)

        elif self.state == 'attack':
            if not self.hit_done:
                # 예고 단계: 바닥의 붉은 부채꼴이 차오르는 동안 몸이 점점 붉게 빛난다.
                # 앞쪽 55% 동안만 플레이어를 조준하고 그 뒤로는 방향이 고정되어 옆으로 피할 수 있다.
                k = min(1.0, self.state_t / self.windup)
                if k < .55:
                    self.face(to_player, dt, 7)
                self.set_glow(ATTACK_COLOR, .15 + .75 * k * k)
                if self.marker:
                    self.marker.place(self.position, self.rotation_y)
                    self.marker.set_progress(k)
                if k >= 1.0:
                    self.hit_done = True
                    self.set_glow((0, 0, 0), 0)
                    self.play(self.attack_anim, loop=False, rate=1.7)   # 휘두르기는 빠르게
                    if self.marker:
                        self.marker.fire()
                        self.marker = None
                    if self.in_reach(p):
                        if p.take_damage(self.damage, self.position):
                            g.sound.play('hit', .7, (0.7, 0.8))
            elif self.anim_frac() >= .97:
                self.state = 'chase'
                self.cooldown = self.cfg['cooldown'] * random.uniform(.85, 1.2)

        elif self.state == 'hurt':
            if self.state_t > .42:
                self.state = 'chase'
                self.cooldown = max(self.cooldown, .35)

        self.update_anim(dt)

    def reach(self):
        return self.cfg['attack_range'] + .6

    def in_reach(self, p):
        """바닥 표시와 똑같은 범위로 판정한다"""
        d = flat(p.position - self.position)
        dist = d.length()
        if dist > self.reach() + p.radius:
            return False
        if dist < .8:
            return True
        ang = math.degrees(math.acos(max(-1, min(1, d.normalized().dot(self.facing())))))
        return ang <= MONSTER_ATTACK_ARC / 2 + math.degrees(math.atan2(p.radius, dist))

    def start_attack(self):
        self.state = 'attack'
        self.state_t = 0
        self.hit_done = False
        self.windup = self.cfg['windup']
        self.attack_anim = random.choice(ATTACK_ANIMS)
        # 예고 시간 동안 애니메이션이 칼을 치켜드는 지점(약 45%)까지 천천히 진행되도록 배속을 맞춘다
        rate = .45 * self.anim_length(self.attack_anim) / self.windup
        self.play(self.attack_anim, loop=False, rate=rate, blend=.08, restart=True)
        self.clear_marker()
        self.marker = self.game.fx.area_marker(self.position, self.rotation_y, self.reach(), ATTACK_COLOR,
                                               'sector', MONSTER_ATTACK_ARC)

    def clear_marker(self):
        if self.marker:
            self.marker.cancel()
            self.marker = None

    def separation(self):
        push = Vec3(0, 0, 0)
        for m in self.game.monsters:
            if m is self or not m.alive:
                continue
            d = flat(self.position - m.position)
            dist = d.length()
            if .001 < dist < 1.5:
                push += d.normalized() * (1.5 - dist)
        return push

    def remove(self):
        if self.marker:
            self.marker.destroy()
            self.marker = None
        self.cleanup()
        if self in self.game.monsters:
            self.game.monsters.remove(self)
        destroy(self)
