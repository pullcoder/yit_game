"""최종 보스: 리치 킹 (해골 마법사) + 마법 구체 투사체"""
import math
import random

from ursina import Entity, Vec3, color, destroy
from ursina.shaders import unlit_shader

from .character import Character, flat, yaw_of
from .graphics import SHADOW_MASK


class Orb(Entity):
    def __init__(self, game, position, direction, damage, speed, col=(.75, .35, 1.0)):
        super().__init__(model='sphere', position=position, scale=.55, color=color.rgb(*col), shader=unlit_shader)
        self.set_light_off(1)
        self.hide(SHADOW_MASK)
        self.game = game
        self.dir = flat(direction).normalized()
        self.damage = damage
        self.speed = speed
        self.life = 4.5
        self.col = col
        self.light = game.lighting.add(position, col, radius=6, intensity=2.6)
        self.glow = game.fx.glow((0, 0, 0), col, 2.6 / .55, flicker=.15, parent=self)
        self.trail_t = 0

    def tick(self, dt):
        g = self.game
        self.life -= dt
        p = g.player
        if self.life > 3.4 and p.alive:
            want = flat(p.position - self.position)
            if want.length() > .1:
                want = want.normalized()
                a = math.atan2(self.dir.x, self.dir.z)
                b = math.atan2(want.x, want.z)
                d = (b - a + math.pi) % math.tau - math.pi
                a += max(-1.1 * dt, min(1.1 * dt, d))
                self.dir = Vec3(math.sin(a), 0, math.cos(a))
        self.position += self.dir * self.speed * dt
        self.light.pos = self.world_position
        self.trail_t -= dt
        if self.trail_t <= 0:
            self.trail_t = .03
            g.fx.spawn(self.world_position, (random.uniform(-.4, .4), .4, random.uniform(-.4, .4)), self.col,
                       .5, .4)
        if self.life <= 0 or g.level.solid(*g.level.cell_of(self.x, self.z)):
            self.explode()
            return
        if p.alive and flat(p.position - self.position).length() < .55 + p.radius:
            if p.take_damage(self.damage, self.position):
                self.explode()
            elif p.state == 'dodge':
                pass

    def explode(self):
        g = self.game
        g.fx.burst(self.world_position, 22, self.col, 6, .35, .5, -4)
        g.sound.play('explode', .6)
        self.remove()

    def remove(self):
        g = self.game
        g.lighting.remove(self.light)
        g.fx.remove_glow(self.glow)
        if self in g.orbs:
            g.orbs.remove(self)
        destroy(self)


class Boss(Character):
    """층별 보스. cfg = config.BOSSES[층]"""
    is_boss = True

    def __init__(self, game, position, cfg):
        super().__init__(cfg['model'], position=position, scale=cfg['scale'])
        self.game = game
        self.cfg = cfg
        self.name = cfg['name']
        self.zone = 1
        self.max_hp = cfg['hp']
        self.hp = self.max_hp
        self.radius = cfg['radius']
        self.speed = cfg['speed']
        self.state = 'dormant'
        self.state_t = 0
        self.melee_cd = 1.5
        self.orb_cd = 2.0
        self.charge_cd = 2.5
        self.summons_done = 0
        self.phase = 1
        self.acted = False
        self.charge_dir = Vec3(0, 0, 1)
        self.charge_hit = False
        self.marker = None
        self.attach(f'models/weapons/{cfg["weapon"]}.gltf', 'handslot.r')
        if cfg.get('shield'):
            self.attach(f'models/weapons/{cfg["shield"]}.gltf', 'handslot.l')
        self.hand = self.actor.expose_joint(None, 'modelRoot', 'handslot.r')
        self.rotation_y = 180
        self.play('Skeleton_Inactive_Standing_Pose', blend=0)
        self.aura_t = 0
        self.col = (.6, .3, 1.0) if cfg['orbs'] else (1.0, .45, .2)
        self.light = game.lighting.add(self.position + Vec3(0, 3, 0), self.col, radius=9, intensity=1.2)

    # ------------------------------------------------------------ cutscene
    def activate(self):
        self.state = 'intro'
        self.state_t = 0
        self.play('Skeletons_Awaken_Standing', loop=False, blend=.1)

    # ------------------------------------------------------------ combat
    def take_damage(self, amount, direction, crit=False):
        if not self.alive or self.state in ('dormant', 'intro'):
            return
        self.hp = max(0, self.hp - amount)
        self.flash((1, 1, 1), 1.0, .12)
        g = self.game
        g.fx.burst(self.chest_pos(), 12, (.9, .7, 1), 5, .25, .4, -8)
        g.fx.number(self.chest_pos() + Vec3(0, 1.6, 0), str(amount) + ('!' if crit else ''),
                    color.rgb(1, .85, .3) if crit else color.white, 26 if crit else 20)
        if self.hp <= 0:
            self.die()
            return
        if self.phase == 1 and self.hp / self.max_hp <= self.cfg['phase2_at']:
            self.phase = 2
            self.speed *= 1.3
            g.on_boss_phase2(self)

    def die(self):
        self.clear_marker()
        self.alive = False
        self.state = 'dead'
        self.state_t = 0
        self.play('Death_A', loop=False, rate=.7, blend=.1)
        g = self.game
        g.sound.play('roar', 1.0, (.7, .75))
        g.fx.burst(self.chest_pos(), 70, self.col, 9, .5, 1.4, -3)
        g.fx.ring(self.position, self.col, 9, .9)
        self.light.intensity = 6
        g.shake(.6)
        g.on_boss_killed(self)

    def summon(self):
        g = self.game
        for i in range(2):
            a = math.radians(self.rotation_y + (70 if i == 0 else -70))
            pos = self.position + Vec3(math.sin(a), 0, math.cos(a)) * 3.2
            pos = g.level.move(self.position, pos - self.position, .6)
            g.spawn_monster('minion', pos, summoned=True)
            g.fx.ring(pos, (.6, .3, 1), 2.4, .6)

    def cast_orbs(self):
        g = self.game
        origin = self.hand.get_pos(g.render) if not self.hand.is_empty() else self.chest_pos()
        origin = Vec3(origin.x, 1.6, origin.z)
        base = flat(g.player.position - self.position)
        if base.length() < .01:
            base = self.facing()
        base = base.normalized()
        spread = (-22, 0, 22) if self.phase == 2 else (0,)
        for s in spread:
            a = math.atan2(base.x, base.z) + math.radians(s)
            d = Vec3(math.sin(a), 0, math.cos(a))
            col = (1.0, .3, .55) if self.phase == 2 else (.7, .35, 1.0)
            g.orbs.append(Orb(g, origin + d * .6, d, self.cfg['orb_damage'], self.cfg['orb_speed'], col))
        g.sound.play('cast', .9)

    def slam_center(self):
        return self.position + self.facing() * 2.0

    def clear_marker(self, fire=False):
        if self.marker:
            if fire:
                self.marker.fire(.35, 1.04)
            else:
                self.marker.cancel()
            self.marker = None

    def slam(self):
        g = self.game
        self.clear_marker(fire=True)
        if self.current:
            self.play(self.current, loop=False, rate=1.3)   # 내려찍은 뒤 회복 동작은 빠르게
        center = self.slam_center()
        g.fx.ring(center, (1, .45, .25), self.cfg['melee_range'], .5)
        g.fx.dust(center, 24)
        g.shake(.35)
        g.sound.play('explode', .8, (.6, .7))
        p = g.player
        if flat(p.position - center).length() < self.cfg['melee_range']:
            p.take_damage(self.cfg['melee_damage'], center)

    # ------------------------------------------------------------ update
    def tick(self, dt):
        self.state_t += dt
        self.update_flash(dt)
        g = self.game
        p = g.player
        cfg = self.cfg
        self.light.pos = self.position + Vec3(0, 3, 0)

        if self.state == 'dead':
            self.light.intensity = max(0, self.light.intensity - dt * 2)
            if self.state_t > 3.5:
                self.y -= dt * .6
            self.update_anim(dt)
            return

        if self.phase == 2:
            self.set_glow((1, .2, .45), .12 + .08 * math.sin(self.state_t * 6))
            self.aura_t -= dt
            if self.aura_t <= 0:
                self.aura_t = .06
                a = random.uniform(0, math.tau)
                g.fx.spawn(self.position + Vec3(math.cos(a) * 1.2, .3, math.sin(a) * 1.2),
                           (0, random.uniform(1.5, 3), 0), (1, .3, .55), .45, .8)

        to_player = flat(p.position - self.position)
        dist = to_player.length()
        self.melee_cd = max(0, self.melee_cd - dt)
        self.orb_cd = max(0, self.orb_cd - dt)
        self.charge_cd = max(0, self.charge_cd - dt)

        if self.state == 'dormant':
            pass

        elif self.state == 'intro':
            if self.state_t > 1.2 and not self.acted:
                self.acted = True
                self.play('Taunt' if self.has_anim('Taunt') else 'Cheer', loop=False, blend=.2)
                g.sound.play('roar', 1.0, (.95, 1.0))
                g.shake(.4)
            if self.acted and self.anim_frac() >= .97:
                self.state = 'idle'
                self.acted = False

        elif self.state == 'idle':
            if not p.alive:
                self.play('Idle')
            else:
                hp_ratio = self.hp / self.max_hp
                thresholds = cfg['summon_at']
                if self.summons_done < len(thresholds) and hp_ratio <= thresholds[self.summons_done]:
                    self.summons_done += 1
                    self.begin('summon', 'Spellcast_Summon' if cfg['orbs'] else 'Taunt', 1.0)
                elif dist < cfg['melee_range'] and self.melee_cd <= 0:
                    self.begin('melee', cfg['melee_anim'], .95 if self.phase == 1 else 1.15)
                elif cfg['orbs'] and self.orb_cd <= 0 and dist < 22 and g.level.line_of_sight(self.position, p.position):
                    self.begin('cast', 'Spellcast_Shoot', 1.0 if self.phase == 1 else 1.3)
                elif cfg['charge'] and self.charge_cd <= 0 and 5 < dist < 16 and \
                        g.level.line_of_sight(self.position, p.position):
                    self.state = 'charge_windup'
                    self.state_t = 0
                    self.clear_marker()
                    self.marker = g.fx.area_marker(self.position, self.rotation_y,
                                                   (self.radius * 2 + 1.2, 17 * .65), (1, .35, .1), 'rect')
                    self.play('Taunt' if self.has_anim('Taunt') else 'Idle', loop=False, rate=1.6, blend=.1,
                              restart=True)
                    g.sound.play('roar', .7, (1.2, 1.3))
                elif dist > (6.5 if cfg['orbs'] else 2.6):
                    d = g.level.steer(self.position, p.position)
                    self.position = g.level.move(self.position, d * self.speed * dt, self.radius)
                    self.face(d, dt, 5)
                    self.play(cfg['walk_anim'], rate=.9 if cfg['orbs'] else 1.1)
                else:
                    self.face(to_player, dt, 5)
                    self.play(cfg['idle_anim'] if dist > 4 else '2H_Melee_Idle', blend=.3)

        elif self.state == 'charge_windup':
            # 돌진 준비: 붉게 빛나며 플레이어를 조준. 바닥에 돌진 경로가 표시되고,
            # 마지막 0.4초는 방향이 고정되어 옆으로 피할 수 있다.
            windup = 1.0 if self.phase == 1 else .8
            if self.state_t < windup - .4:
                self.face(to_player, dt, 8)
            self.set_glow((1, .35, .1), .2 + .6 * min(1, self.state_t / windup))
            if self.marker:
                self.marker.place(self.position, self.rotation_y)
                self.marker.set_progress(self.state_t / windup)
            if self.state_t > windup:
                self.clear_marker(fire=True)
                self.state = 'charge'
                self.state_t = 0
                self.charge_dir = self.facing()
                self.charge_hit = False
                self.play('Running_A', rate=1.8, blend=.05)
                g.sound.play('dodge', 1, (.6, .7))

        elif self.state == 'charge':
            before = Vec3(self.position)
            self.position = g.level.move(self.position, self.charge_dir * 17 * dt, self.radius)
            if int(self.state_t * 30) % 2 == 0:
                g.fx.dust(self.position, 2)
            if not self.charge_hit and dist < self.radius + p.radius + .6:
                self.charge_hit = True
                p.take_damage(cfg['charge_damage'], self.position)
            blocked = (self.position - before).length() < 17 * dt * .3
            if self.state_t > .65 or blocked:
                if blocked:
                    g.shake(.3)
                    g.fx.dust(self.position + self.charge_dir, 14)
                self.set_glow((0, 0, 0), 0)
                self.state = 'idle'
                self.charge_cd = cfg['charge_cooldown'] * (.7 if self.phase == 2 else 1)
                self.melee_cd = min(self.melee_cd, .4)

        elif self.state in ('melee', 'cast', 'summon'):
            f = self.anim_frac()
            if f < .3:
                self.face(to_player, dt, 4)
            if self.state == 'melee':
                if f < .5:
                    if self.phase == 1:
                        self.set_glow((1, .4, .1), .15 + .55 * f / .5)
                    if self.marker:
                        self.marker.place(self.slam_center(), self.rotation_y)
                        self.marker.set_progress(f / .5)
                if not self.acted and f >= .5:
                    self.acted = True
                    self.slam()
            elif self.state == 'cast' and not self.acted and f >= .45:
                self.acted = True
                self.cast_orbs()
            elif self.state == 'summon' and not self.acted and f >= .55:
                self.acted = True
                self.summon()
            if f >= .97:
                if self.state == 'melee':
                    self.melee_cd = cfg['melee_cooldown'] * (.7 if self.phase == 2 else 1)
                    if self.phase == 1:
                        self.set_glow((0, 0, 0), 0)
                if self.state == 'cast':
                    self.orb_cd = cfg['orb_cooldown'] * (.65 if self.phase == 2 else 1) * random.uniform(.85, 1.15)
                self.state = 'idle'
                self.acted = False

        self.update_anim(dt)

    def begin(self, state, anim, rate):
        self.state = state
        self.state_t = 0
        self.acted = False
        if state == 'melee':
            # 내려찍기 예고: 착지 지점에 원이 차오른다. 맞는 순간(애니메이션 50%)까지의 시간을 고정한다.
            windup = .9 if self.phase == 1 else .7
            rate = .5 * self.anim_length(anim) / windup
            self.clear_marker()
            self.marker = self.game.fx.area_marker(self.slam_center(), self.rotation_y, self.cfg['melee_range'],
                                                   (1, .3, .08))
        self.play(anim, loop=False, rate=rate, blend=.12, restart=True)
        if state == 'summon':
            self.game.sound.play('cast', 1.0, (.6, .7))
            self.game.fx.ring(self.position, (.6, .3, 1), 5, .8)

    def remove(self):
        if self.marker:
            self.marker.destroy()
            self.marker = None
        self.game.lighting.remove(self.light)
        self.cleanup()
        destroy(self)
