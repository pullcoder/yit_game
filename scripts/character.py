"""애니메이션 캐릭터 공통 기능 (KayKit 리깅 모델 + Panda3D Actor)"""
import math

from ursina import Entity, Vec3, Vec4

from . import assets
from .graphics import DUNGEON_SHADER


def angle_lerp(a, b, t):
    d = (b - a + 180) % 360 - 180
    return a + d * t


def yaw_of(v):
    return math.degrees(math.atan2(v.x, v.z))


def flat(v):
    return Vec3(v.x, 0, v.z)


class Character(Entity):
    radius = .6

    def __init__(self, model_rel, hide_parts=(), **kwargs):
        super().__init__(shader=DUNGEON_SHADER, **kwargs)
        self.actor = assets.actor(model_rel)
        self.actor.reparent_to(self)
        self.stand_upright()
        for part in hide_parts:
            for np in self.actor.find_all_matches(f'**/{part}'):
                np.hide()
        self.actor.enable_blend()
        self.anims = set(self.actor.get_anim_names())
        self.weights = {}
        self.rates = {}
        self.current = None
        self.current_loop = True
        self.blend_time = .15
        self.flash_t = 0
        self.flash_color = Vec4(1, 1, 1, 0)
        self.frozen = False
        self.alive = True

    def stand_upright(self):
        """모델을 똑바로 세우고 정면이 +Z(rotation_y=0 일 때의 앞)를 보게 맞춘다.
        모델을 불러오는 방식(로더/캐시)에 따라 축이 달라질 수 있어서, 각도를 고정하지 않고 관절 위치로 판단한다.
          1) 머리 관절이 위(+Y)에 오도록 세운다.
          2) 오른손이 +X(오른쪽)에 오도록 돌린다. → 정면이 +Z
        """
        a = self.actor
        head = a.expose_joint(None, 'modelRoot', 'head')
        if not head.is_empty():
            p = head.get_pos(self)
            if abs(p.z) > abs(p.y) * 1.5:
                a.set_p(90 if p.z > 0 else -90)
            elif p.y < 0:
                a.set_r(180)
        right = a.expose_joint(None, 'modelRoot', 'handslot.r')
        left = a.expose_joint(None, 'modelRoot', 'handslot.l')
        if not right.is_empty() and not left.is_empty():
            if right.get_pos(self).x < left.get_pos(self).x:
                a.set_h(a.get_h() + 180)

    # ------------------------------------------------------------ animation
    def has_anim(self, name):
        return name in self.anims

    def play(self, name, loop=True, rate=1.0, blend=.15, restart=False):
        if name not in self.anims:
            return
        a = self.actor
        self.rates[name] = rate
        a.set_play_rate(0 if self.frozen else rate, name)
        if name == self.current and not restart:
            return
        if loop:
            a.loop(name, restart=1)
        else:
            a.play(name)
        self.weights.setdefault(name, 0.0)
        self.current = name
        self.current_loop = loop
        self.blend_time = max(blend, .001)
        if blend <= 0:
            for n in list(self.weights):
                if n != name:
                    a.set_control_effect(n, 0)
                    a.stop(n)
                    del self.weights[n]
            self.weights[name] = 1.0
            a.set_control_effect(name, 1.0)

    def anim_frac(self):
        """현재 애니메이션 진행률 0~1"""
        if not self.current:
            return 1.0
        ctrl = self.actor.get_anim_control(self.current)
        if ctrl is None:
            return 1.0
        if not self.current_loop and not ctrl.is_playing():
            return 1.0
        n = max(1, ctrl.get_num_frames() - 1)
        return min(1.0, ctrl.get_full_fframe() / n) if not self.current_loop else (ctrl.get_frame() / n)

    def anim_length(self, name):
        ctrl = self.actor.get_anim_control(name)
        return ctrl.get_num_frames() / max(ctrl.get_frame_rate(), 1) if ctrl else 1

    def update_anim(self, dt):
        if self.frozen:
            return
        for name, w in list(self.weights.items()):
            step = dt / self.blend_time
            if name == self.current:
                w = min(1.0, w + step)
            else:
                w = max(0.0, w - step)
            self.weights[name] = w
            self.actor.set_control_effect(name, w)
            if w <= 0 and name != self.current:
                self.actor.stop(name)
                del self.weights[name]

    def set_frozen(self, frozen):
        """일시정지 시 애니메이션 정지"""
        self.frozen = frozen
        for name in self.weights:
            self.actor.set_play_rate(0 if frozen else self.rates.get(name, 1), name)

    # ------------------------------------------------------------ helpers
    def attach(self, model_rel, joint, scale=1.0):
        node = self.actor.expose_joint(None, 'modelRoot', joint)
        m = assets.model(model_rel)
        m.reparent_to(node)
        if scale != 1:
            m.set_scale(scale)
        return m

    def face(self, direction, dt, speed=12.0):
        if direction.length() < .001:
            return
        self.rotation_y = angle_lerp(self.rotation_y, yaw_of(direction), min(1, dt * speed))

    def face_now(self, direction):
        if direction.length() > .001:
            self.rotation_y = yaw_of(direction)

    def facing(self):
        a = math.radians(self.rotation_y)
        return Vec3(math.sin(a), 0, math.cos(a))

    def flash(self, col=(1, 1, 1), strength=.9, duration=.12):
        self.flash_color = Vec4(col[0], col[1], col[2], strength)
        self.flash_t = duration
        self.flash_max = duration
        self.set_shader_input('emission', self.flash_color)

    def update_flash(self, dt):
        if self.flash_t > 0:
            self.flash_t -= dt
            k = max(0, self.flash_t / self.flash_max)
            c = self.flash_color
            self.set_shader_input('emission', Vec4(c.x, c.y, c.z, c.w * k))

    def set_glow(self, col, strength):
        """지속 발광 (보스 분노 등)"""
        if self.flash_t <= 0:
            self.set_shader_input('emission', Vec4(col[0], col[1], col[2], strength))

    def chest_pos(self):
        return self.world_position + Vec3(0, 1.2 * self.scale_y, 0)

    def cleanup(self):
        try:
            self.actor.cleanup()
        except Exception:
            pass
