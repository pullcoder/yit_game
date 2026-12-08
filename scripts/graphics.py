"""
그래픽 시스템
 - DUNGEON_SHADER : 달빛(그림자) + 여러 개의 횃불 점광원 + 안개 + 피격 발광 + 디더링 페이드
 - Lighting       : 점광원 등록/깜빡임/가까운 광원 선택
 - Effects        : 파티클, 빛 번짐 스프라이트, 충격파, 데미지 숫자
"""
import math
import random

from panda3d.core import (BitMask32, CardMaker, ColorBlendAttrib, LVecBase3f, LVecBase4f, NodePath,
                          PTA_LVecBase3f, PTA_LVecBase4f, TransparencyAttrib)
from ursina import (DirectionalLight, Entity, Mesh, Shader, Text, Vec2, Vec3, Vec4, application, camera, color,
                    destroy, scene)

from ursina.shaders import unlit_shader

from . import assets
from .config import MAX_LIGHTS

SHADOW_MASK = BitMask32.bit(3)   # 그림자 카메라 전용 비트 (이 비트를 숨기면 그림자를 만들지 않음)

_LIGHT_STRUCT = '''
uniform struct {
    vec4 position;
    vec3 color;
    vec3 attenuation;
    vec3 spotDirection;
    float spotCosCutoff;
    float spotExponent;
    sampler2DShadow shadowMap;
    mat4 shadowViewMatrix;
} p3d_LightSource[1];
'''

DUNGEON_SHADER = Shader(language=Shader.GLSL, name='dungeon_shader', vertex='''#version 150
''' + _LIGHT_STRUCT + '''
uniform mat4 p3d_ModelViewProjectionMatrix;
uniform mat4 p3d_ModelViewMatrix;
uniform mat4 p3d_ModelMatrix;
uniform mat3 p3d_NormalMatrix;

in vec4 vertex;
in vec3 normal;
in vec4 p3d_Color;
in vec2 p3d_MultiTexCoord0;

out vec2 texcoords;
out vec4 vertex_color;
out vec3 view_normal;
out vec3 world_pos;
out vec3 world_normal;
out vec4 shadow_coord;

void main() {
    gl_Position = p3d_ModelViewProjectionMatrix * vertex;
    vec4 view_pos = p3d_ModelViewMatrix * vertex;
    world_pos = (p3d_ModelMatrix * vertex).xyz;
    world_normal = normalize(mat3(p3d_ModelMatrix) * normal);
    view_normal = normalize(p3d_NormalMatrix * normal);
    shadow_coord = p3d_LightSource[0].shadowViewMatrix * view_pos;
    texcoords = p3d_MultiTexCoord0;
    vertex_color = p3d_Color;
}
''', fragment='''#version 150
''' + _LIGHT_STRUCT + '''
#define MAX_LIGHTS ''' + str(MAX_LIGHTS) + '''
uniform sampler2D p3d_Texture0;
uniform vec4 p3d_ColorScale;

uniform vec3 ambient_color;
uniform vec3 light_pos[MAX_LIGHTS];
uniform vec4 light_color[MAX_LIGHTS];     // rgb = 색 * 세기, a = 반경
uniform vec3 fog_color;
uniform vec2 fog_range;
uniform vec3 cam_pos;
uniform float shadow_strength;

uniform vec4 emission;                    // 피격 발광 등 (rgb * a)
uniform float dither_fade;                // 0 = 보임, 1 = 완전히 투명 (카메라를 가리는 벽)

in vec2 texcoords;
in vec4 vertex_color;
in vec3 view_normal;
in vec3 world_pos;
in vec3 world_normal;
in vec4 shadow_coord;
out vec4 frag;

const float bayer[16] = float[16](0., 8., 2., 10., 12., 4., 14., 6., 3., 11., 1., 9., 15., 7., 13., 5.);

float sample_shadow() {
    float s = 0.0;
    float texel = 1.0 / 2048.0;
    for (int x = -1; x <= 1; x++) {
        for (int y = -1; y <= 1; y++) {
            vec4 c = shadow_coord;
            c.xy += vec2(x, y) * texel * 1.25 * c.w;
            c.z -= 0.0015 * c.w;
            s += textureProj(p3d_LightSource[0].shadowMap, c);
        }
    }
    return s / 9.0;
}

void main() {
    if (dither_fade > 0.0) {
        int bx = int(mod(gl_FragCoord.x, 4.0));
        int by = int(mod(gl_FragCoord.y, 4.0));
        if (dither_fade > (bayer[by * 4 + bx] + 0.5) / 16.0) discard;
    }
    vec4 albedo = texture(p3d_Texture0, texcoords) * p3d_ColorScale * vertex_color;
    if (albedo.a < 0.35) discard;

    vec3 N = normalize(world_normal);

    // 달빛 (그림자 있는 방향광)
    vec3 L = normalize(p3d_LightSource[0].position.xyz);
    float ndl = max(dot(normalize(view_normal), L), 0.0);
    float sh = mix(1.0, sample_shadow(), shadow_strength);
    vec3 light = ambient_color * (0.75 + 0.35 * clamp(N.y, 0.0, 1.0));
    light += p3d_LightSource[0].color * ndl * sh;

    // 횃불 등 점광원
    for (int i = 0; i < MAX_LIGHTS; i++) {
        vec3 d = light_pos[i] - world_pos;
        float dist = length(d);
        float att = clamp(1.0 - dist / max(light_color[i].a, 0.001), 0.0, 1.0);
        att *= att;
        float nl = clamp(dot(N, d / max(dist, 0.0001)) * 0.7 + 0.3, 0.0, 1.0);
        light += light_color[i].rgb * att * nl;
    }

    vec3 col = albedo.rgb * light + emission.rgb * emission.a;

    float f = clamp((length(world_pos - cam_pos) - fog_range.x) / (fog_range.y - fog_range.x), 0.0, 1.0);
    col = mix(col, fog_color, f);
    frag = vec4(col, albedo.a);
}
''', default_input={
    'emission': Vec4(0, 0, 0, 0),
    'dither_fade': 0.0,
})


class PointLightData:
    __slots__ = ('pos', 'color', 'radius', 'intensity', 'flicker', 'seed', 'alive')

    def __init__(self, pos, col, radius, intensity, flicker):
        self.pos = Vec3(pos)
        self.color = Vec3(*col)
        self.radius = radius
        self.intensity = intensity
        self.flicker = flicker
        self.seed = random.uniform(0, 100)
        self.alive = True


class Lighting:
    FOG_COLOR = color.rgb32(9, 7, 14)

    def __init__(self):
        self.lights = []
        self.sun = DirectionalLight(shadow_map_resolution=(2048, 2048))
        self.sun._light.set_camera_mask(SHADOW_MASK)
        self.sun.rotation = (62, -32, 0)
        self.sun.color = color.rgb(.36, .40, .58)
        lens = self.sun._light.get_lens()
        lens.set_film_size(46, 46)
        lens.set_film_offset(0, 0)
        lens.set_near_far(-45, 45)
        application.base.cam.node().set_camera_mask(BitMask32.bit(0))

        self.pos_arr = PTA_LVecBase3f.empty_array(MAX_LIGHTS)
        self.col_arr = PTA_LVecBase4f.empty_array(MAX_LIGHTS)
        r = application.base.render
        r.set_shader_input('light_pos', self.pos_arr)
        r.set_shader_input('light_color', self.col_arr)
        r.set_shader_input('ambient_color', Vec3(.17, .16, .24))
        r.set_shader_input('fog_color', Vec3(self.FOG_COLOR[0], self.FOG_COLOR[1], self.FOG_COLOR[2]))
        r.set_shader_input('fog_range', Vec2(24, 52))
        r.set_shader_input('cam_pos', Vec3(0, 0, 0))
        r.set_shader_input('shadow_strength', 0.85)
        self.time = 0

    def add(self, pos, col=(1.0, .55, .22), radius=10, intensity=2.2, flicker=0.0):
        light = PointLightData(pos, col, radius, intensity, flicker)
        self.lights.append(light)
        return light

    def remove(self, light):
        if light in self.lights:
            light.alive = False
            self.lights.remove(light)

    def clear(self):
        self.lights.clear()

    def set_ambient(self, rgb):
        application.base.render.set_shader_input('ambient_color', Vec3(*rgb))

    def update(self, dt, focus):
        self.time += dt
        self.sun.position = Vec3(focus.x, 0, focus.z)
        application.base.render.set_shader_input('cam_pos', camera.world_position)

        ranked = sorted(self.lights, key=lambda l: (l.pos - focus).length_squared() - l.radius * l.radius * 0.6)
        t = self.time
        for i in range(MAX_LIGHTS):
            if i < len(ranked):
                l = ranked[i]
                k = l.intensity
                if l.flicker:
                    n = (math.sin(t * 9.1 + l.seed) * .5 + math.sin(t * 23.7 + l.seed * 2) * .3 +
                         math.sin(t * 4.3 + l.seed * 3) * .2)
                    k *= 1 + n * l.flicker
                self.pos_arr[i] = LVecBase3f(l.pos.x, l.pos.y, l.pos.z)
                self.col_arr[i] = LVecBase4f(l.color.x * k, l.color.y * k, l.color.z * k, l.radius)
            else:
                self.pos_arr[i] = LVecBase3f(0, -1000, 0)
                self.col_arr[i] = LVecBase4f(0, 0, 0, 0.001)


def make_card(tex_name, additive=True):
    cm = CardMaker('card')
    cm.set_frame(-.5, .5, -.5, .5)
    np = NodePath(cm.generate())
    np.set_texture(assets.texture(tex_name)._texture)
    np.set_light_off(1)
    np.set_depth_write(False)
    np.set_bin('fixed', 40)
    np.set_two_sided(True)
    if additive:
        np.set_attrib(ColorBlendAttrib.make(ColorBlendAttrib.M_add, ColorBlendAttrib.O_incoming_alpha,
                                            ColorBlendAttrib.O_one))
    else:
        np.set_transparency(TransparencyAttrib.M_alpha)
    np.hide(SHADOW_MASK)
    return np


_SHAPE_CACHE = {}


def _shape_data(kind, arc=360.0, inner=0.0):
    """바닥 표시용 도형 (반지름 1 부채꼴/띠, 또는 폭 1 x 길이 1 직사각형). y=0 평면, +z 가 앞."""
    key = (kind, round(arc), round(inner, 3))
    if key in _SHAPE_CACHE:
        return _SHAPE_CACHE[key]
    if kind == 'rect':
        verts = [Vec3(-.5, 0, 0), Vec3(.5, 0, 0), Vec3(.5, 0, 1), Vec3(-.5, 0, 1)]
        tris = [(0, 2, 1), (0, 3, 2)]
    elif kind == 'arrow':
        # 끝이 +z 를 향하는 화살촉 모양
        verts = [Vec3(0, 0, .5), Vec3(-.45, 0, -.35), Vec3(0, 0, -.1), Vec3(.45, 0, -.35)]
        tris = [(0, 1, 2), (0, 2, 3)]
    else:
        seg = max(8, int(arc / 6))
        half = math.radians(arc) / 2
        verts, tris = [], []
        for i in range(seg + 1):
            a = -half + 2 * half * i / seg
            sn, cs = math.sin(a), math.cos(a)
            verts.append(Vec3(sn, 0, cs))
            verts.append(Vec3(sn * inner, 0, cs * inner))
        for i in range(seg):
            o0, i0, o1, i1 = 2 * i, 2 * i + 1, 2 * i + 2, 2 * i + 3
            tris += [(i0, o0, o1), (i0, o1, i1)]
    _SHAPE_CACHE[key] = (verts, tris)
    return verts, tris


def _flat_part(parent, kind, col, alpha, arc=360.0, inner=0.0):
    verts, tris = _shape_data(kind, arc, inner)
    # 주의: unlit=True 는 카메라 마스크 bit0 을 숨겨서 이 게임의 메인 카메라에 안 보이게 된다. 쓰지 말 것.
    e = Entity(parent=parent if parent is not None else scene, model=Mesh(vertices=list(verts), triangles=list(tris)), shader=unlit_shader,
               color=color.rgba(col[0], col[1], col[2], alpha), double_sided=True)
    e.set_light_off(1)
    e.set_depth_write(False)
    e.set_bin('fixed', 30)
    e.set_attrib(ColorBlendAttrib.make(ColorBlendAttrib.M_add, ColorBlendAttrib.O_incoming_alpha,
                                       ColorBlendAttrib.O_one))
    e.hide(SHADOW_MASK)
    return e


class AreaMarker:
    """공격 범위 바닥 표시 (예고 → 채워짐 → 번쩍).
    shape='sector': size=반지름, arc=각도(360이면 원)
    shape='rect'  : size=(폭, 길이), 공격자 위치에서 앞(+z)으로 뻗는다"""

    def __init__(self, fx, pos, yaw, size, col=(1, .2, .1), shape='sector', arc=360.0, height=.1):
        self.fx = fx
        self.shape = shape
        self.size = size
        self.col = col
        self.root = Entity(position=Vec3(pos[0], height, pos[2]), rotation_y=yaw)
        self.root.hide(SHADOW_MASK)
        if shape == 'rect':
            w, l = size
            self.base = _flat_part(self.root, 'rect', col, .22)
            self.base.scale = Vec3(w, 1, l)
            self.fill = _flat_part(self.root, 'rect', col, .45)
            self.fill.scale = Vec3(w, 1, .001)
            self.edge = None
        else:
            self.base = _flat_part(self.root, 'sector', col, .2, arc)
            self.base.scale = size
            self.edge = _flat_part(self.root, 'sector', col, .85, arc, inner=.93)
            self.edge.scale = size
            self.fill = _flat_part(self.root, 'sector', col, .45, arc)
            self.fill.scale = .001
        self.fade_t = 0
        self.fade_max = 0
        self.grow = 1.0
        self.done = False

    def place(self, pos, yaw):
        if not self.done:
            self.root.position = Vec3(pos[0], self.root.y, pos[2])
            self.root.rotation_y = yaw

    def set_progress(self, k):
        """0~1 : 안쪽이 차오른다. 거의 다 찼을 때 깜빡여서 '곧 맞는다'를 알린다."""
        if self.done:
            return
        k = max(.001, min(1.0, k))
        if self.shape == 'rect':
            self.fill.scale = Vec3(self.size[0], 1, self.size[1] * k)
        else:
            self.fill.scale = self.size * k
        blink = 1.0 if k < .7 else .75 + .25 * math.sin(self.fx.time * 40)
        self.root.set_color_scale(1, 1, 1, blink)

    def fire(self, life=.28, grow=1.06):
        """공격이 실제로 맞는 순간: 전체를 밝게 번쩍이고 사라진다"""
        self.set_progress(1)
        self.fill.color = color.rgba(min(1, self.col[0] + .3), min(1, self.col[1] + .3), min(1, self.col[2] + .3), .9)
        self._start_fade(life, grow)

    def cancel(self):
        self._start_fade(.12, 1.0)

    def _start_fade(self, life, grow):
        if self.done:
            return
        self.done = True
        self.fade_t = self.fade_max = life
        self.grow = grow
        self.fx.markers.append(self)

    def update(self, dt):
        self.fade_t -= dt
        if self.fade_t <= 0:
            self.destroy()
            return False
        k = 1 - self.fade_t / self.fade_max
        self.root.set_color_scale(1, 1, 1, 1 - k)
        s = 1 + (self.grow - 1) * k
        self.root.scale = Vec3(s, 1, s)
        return True

    def destroy(self):
        self.done = True
        if self.root:
            destroy(self.root)
            self.root = None


class _Particle:
    __slots__ = ('np', 'vel', 'life', 'max_life', 'size', 'end_size', 'gravity', 'drag', 'col', 'tex')


class Effects:
    """가벼운 파티클 시스템 (Entity 대신 NodePath 풀을 재사용해 빠르다)"""

    def __init__(self):
        self.root = application.base.render.attach_new_node('effects')
        self.root.hide(SHADOW_MASK)
        self.active = []
        self.pool = {}
        self.sprites = []   # 지속형 빛 번짐 (횃불 등)
        self.numbers = []
        self.rings = []
        self.markers = []   # 사라지는 중인 AreaMarker
        self.pointer_ents = []
        self.time = 0
        self.show_numbers = True

    # ---------------------------------------------------------- particles
    def _get(self, tex):
        pool = self.pool.setdefault(tex, [])
        if pool:
            np = pool.pop()
            np.show()
            return np
        np = make_card(tex)
        np.reparent_to(self.root)
        np.set_billboard_point_eye()
        return np

    def spawn(self, pos, vel, col, size=.3, life=.6, gravity=0.0, drag=0.0, end_size=None, tex='glow'):
        if len(self.active) > 600:
            return
        p = _Particle()
        p.np = self._get(tex)
        p.tex = tex
        p.np.set_pos(pos[0], pos[1], pos[2])
        p.vel = Vec3(*vel)
        p.life = p.max_life = life
        p.size = size
        p.end_size = size * .3 if end_size is None else end_size
        p.gravity = gravity
        p.drag = drag
        p.col = col
        p.np.set_scale(size)
        p.np.set_color_scale(col[0], col[1], col[2], 1)
        self.active.append(p)

    def burst(self, pos, count=20, col=(1, .8, .4), speed=4.0, size=.25, life=.6, gravity=-6.0,
              up=0.5, drag=2.0, spread=1.0, tex='glow'):
        for _ in range(count):
            d = Vec3(random.uniform(-1, 1), random.uniform(-.2, 1) * spread + up, random.uniform(-1, 1))
            d = d.normalized() * speed * random.uniform(.4, 1.0)
            self.spawn(pos, d, col, size * random.uniform(.6, 1.3), life * random.uniform(.6, 1.2), gravity, drag)

    def dust(self, pos, count=14, col=(.55, .5, .45)):
        for _ in range(count):
            a = random.uniform(0, math.tau)
            v = Vec3(math.cos(a), random.uniform(.2, .8), math.sin(a)) * random.uniform(1, 2.6)
            self.spawn(pos + Vec3(0, .2, 0), v, col, random.uniform(.5, .9), random.uniform(.6, 1.1), .6, 2.5,
                       end_size=1.4)

    # ---------------------------------------------------------- persistent sprites
    def glow(self, pos, col, size, flicker=0.0, tex='glow', parent=None):
        np = make_card(tex)
        np.reparent_to(parent if parent is not None else self.root)
        np.set_pos(*pos)
        np.set_billboard_point_eye()
        np.set_scale(size)
        np.set_color_scale(col[0], col[1], col[2], 1)
        self.sprites.append([np, size, flicker, random.uniform(0, 100), col])
        return np

    def remove_glow(self, np):
        for s in self.sprites:
            if s[0] == np:
                self.sprites.remove(s)
                break
        np.remove_node()

    # ---------------------------------------------------------- shockwave ring
    def ring(self, pos, col=(1, .5, .2), radius=4, life=.45):
        e = Entity(model='quad', texture=assets.texture('ring'), position=Vec3(pos[0], .12, pos[2]),
                   rotation_x=90, scale=.5, color=color.rgba(col[0], col[1], col[2], 1), shader=unlit_shader)
        e.set_light_off(1)
        e.set_depth_write(False)
        e.set_attrib(ColorBlendAttrib.make(ColorBlendAttrib.M_add, ColorBlendAttrib.O_incoming_alpha,
                                           ColorBlendAttrib.O_one))
        e.hide(SHADOW_MASK)
        self.rings.append([e, radius, life, life])

    # ---------------------------------------------------------- attack areas
    def area_marker(self, pos, yaw, size, col=(1, .2, .1), shape='sector', arc=360.0):
        return AreaMarker(self, pos, yaw, size, col, shape, arc)

    def slash(self, pos, yaw, radius, arc, col=(.85, .9, 1)):
        """플레이어 공격 판정 범위를 그대로 보여주는 베기 효과"""
        m = AreaMarker(self, pos, yaw, radius, col, 'sector', arc, height=.12)
        m.fire(.22, 1.08)
        m.fill.color = color.rgba(col[0], col[1], col[2], .3)    # 적이 가려지지 않게 안쪽은 은은하게
        # 허리 높이의 칼날 궤적 (띠 모양)
        trail = AreaMarker(self, pos, yaw, radius * .92, col, 'sector', arc, height=1.0)
        trail.base.color = color.rgba(col[0], col[1], col[2], 0)
        trail.fill.color = color.rgba(col[0], col[1], col[2], 0)
        trail.edge.color = color.rgba(col[0], col[1], col[2], .9)
        trail._start_fade(.16, 1.12)

    # ---------------------------------------------------------- direction pointers
    def pointers(self, origin, targets, hide_within=7.0):
        """플레이어 발밑 둘레에 목표 방향 화살표를 그린다. targets = [(위치, 색), ...]
        가까이 있어 화면에 이미 보이는 목표는 화살표를 숨긴다."""
        shown = 0
        for pos, col in targets:
            d = Vec3(pos.x - origin.x, 0, pos.z - origin.z)
            dist = d.length()
            if dist < hide_within:
                continue
            if shown >= len(self.pointer_ents):
                e = _flat_part(None, 'arrow', (1, 1, 1), 1)
                e.set_bin('fixed', 60)
                e.set_depth_test(False)      # 캐릭터/소품에 가려지지 않게 항상 위에 그린다
                self.pointer_ents.append(e)
            e = self.pointer_ents[shown]
            shown += 1
            d = d.normalized()
            e.enabled = True
            e.position = Vec3(origin.x, origin.y + .15, origin.z) + d * 3.3
            e.rotation_y = math.degrees(math.atan2(d.x, d.z))
            pulse = .8 + .2 * math.sin(self.time * 5 + shown)
            near = max(.6, min(1.0, 1.3 - dist / 45))        # 가까운 적일수록 크고 진하게
            e.scale = 1.25 * near
            e.color = color.rgba(col[0], col[1], col[2], pulse * near)
        for e in self.pointer_ents[shown:]:
            e.enabled = False

    # ---------------------------------------------------------- floating numbers
    def number(self, pos, text, col=color.white, size=18, rise=1.6, life=.9):
        if not self.show_numbers:
            return
        t = Text(text, parent=scene, position=pos, origin=(0, 0), scale=size, color=col, billboard=True)
        t.always_on_top = True
        t.hide(SHADOW_MASK)
        self.numbers.append([t, Vec3(random.uniform(-.4, .4), rise, 0), life, life, size])

    # ---------------------------------------------------------- update
    def update(self, dt):
        self.time += dt
        alive = []
        for p in self.active:
            p.life -= dt
            if p.life <= 0:
                p.np.hide()
                self.pool[p.tex].append(p.np)
                continue
            p.vel.y += p.gravity * dt
            if p.drag:
                p.vel *= max(0, 1 - p.drag * dt)
            pos = p.np.get_pos() + p.vel * dt
            p.np.set_pos(pos)
            k = p.life / p.max_life
            p.np.set_scale(p.end_size + (p.size - p.end_size) * k)
            p.np.set_color_scale(p.col[0], p.col[1], p.col[2], min(1, k * 1.6))
            alive.append(p)
        self.active = alive

        for s in self.sprites:
            np, size, flicker, seed, col = s
            if flicker and not np.is_empty():
                n = math.sin(self.time * 11 + seed) * .5 + math.sin(self.time * 27 + seed * 3) * .5
                np.set_scale(size * (1 + n * flicker))

        for r in self.rings[:]:
            e, radius, life, max_life = r
            r[2] -= dt
            k = 1 - r[2] / max_life
            if r[2] <= 0:
                destroy(e)
                self.rings.remove(r)
                continue
            e.scale = .5 + radius * 2 * (1 - (1 - k) ** 3)
            e.alpha = 1 - k

        self.markers = [m for m in self.markers if m.update(dt)]

        for n in self.numbers[:]:
            t, vel, life, max_life, size = n
            n[2] -= dt
            if n[2] <= 0:
                destroy(t)
                self.numbers.remove(n)
                continue
            k = n[2] / max_life
            t.position += vel * dt
            vel.y *= 0.92
            pop = 1 + max(0, (k - .8)) * 2.5
            t.scale = size * pop
            t.alpha = min(1, k * 2.5)

    def clear(self):
        for p in self.active:
            p.np.hide()
            self.pool[p.tex].append(p.np)
        self.active.clear()
        for s in self.sprites:
            s[0].remove_node()
        self.sprites.clear()
        for r in self.rings:
            destroy(r[0])
        self.rings.clear()
        for n in self.numbers:
            destroy(n[0])
        self.numbers.clear()
        for m in self.markers:
            m.destroy()
        self.markers.clear()
        for e in self.pointer_ents:
            destroy(e)
        self.pointer_ents.clear()
