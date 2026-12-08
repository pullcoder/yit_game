"""
던전 층 조립
 - floorgen 이 만든 문자 지도를 읽어 KayKit 타일/벽/소품으로 3D 던전을 조립한다.
 - 격자 기반 충돌, 시야(LOS), 길찾기(BFS flow field), 보스 문 / 계단 철문을 제공한다.
"""
import math
import random
from collections import deque

from panda3d.core import NodePath
from ursina import Entity, Vec3, Vec4, curve, destroy, lerp

from . import assets
from .config import TILE
from .graphics import DUNGEON_SHADER

HALF = TILE / 2
STAIRS_SCALE = .78                         # 계단 모델 크기 (모델 원본: 길이 4, 디딤판 높이 약 z+4.5)
STAIRS_RISE = 4.5 * STAIRS_SCALE           # 계단 꼭대기 높이
H_SIGN = Entity.rotation_directions[0]    # Ursina rotation_y -> Panda heading 부호


def place(key, parent, x, y, z, rot=0.0, scale=1.0):
    np = assets.env(key)
    np.reparent_to(parent)
    np.set_pos(x, y, z)
    np.set_h(rot * H_SIGN)
    if scale != 1:
        np.set_scale(scale)
    return np


class Gate:
    def __init__(self, level, r, c, parent, dz=0.0):
        self.level = level
        self.r, self.c = r, c
        x, z = level.cell_center(r, c)
        self.pos = Vec3(x, 0, z + dz)
        self.node = place('wall_gated', parent, x, 0, z + dz, 0)
        self.closed = True
        self.anim = None   # (t, duration, from_y, to_y)

    def open(self):
        if not self.closed:
            return
        self.closed = False
        self.anim = [0, 1.6, self.node.get_y(), -4.1]

    def close(self):
        if self.closed:
            return
        self.closed = True
        self.anim = [0, .45, self.node.get_y(), 0]

    def update(self, dt):
        if not self.anim:
            return
        self.anim[0] += dt
        t, d, a, b = self.anim
        k = min(1, t / d)
        k = curve.in_out_cubic(k) if b < a else curve.in_expo(k)
        self.node.set_y(lerp(a, b, k))
        if t >= d:
            self.anim = None


class Level:
    def __init__(self, game, layout, seed=0):
        self.game = game
        self.map = [list(row) for row in layout]
        self.rows = len(self.map)
        self.cols = len(self.map[0])
        self.rng = random.Random(seed)

        self.root = Entity(shader=DUNGEON_SHADER, name='level')
        self.static = NodePath('static')
        self.static.reparent_to(self.root)

        self.obstacles = []        # (x, z, radius)
        self.fadeables = []        # [nodepath, x, z, current_fade, kind]
        self.gates = {}
        self.spawns = dict(player=None, boss=None, monsters=[], potions=[], chests=[])
        self.flow = None
        self.flow_cell = None
        self._flow_dirty = True
        self.torches = []
        self.gate_rows = {}
        self.stairs_pos = None
        self.stairs_cell = None
        self.stairs_ramp = None    # (x, 시작 z, 꼭대기 z, 높이, 반폭)

        self._build()
        self.static.flatten_strong()

    # ------------------------------------------------------------ grid helpers
    def cell_center(self, r, c):
        return c * TILE, (self.rows - 1 - r) * TILE

    def cell_of(self, x, z):
        c = int(math.floor((x + HALF) / TILE))
        r = self.rows - 1 - int(math.floor((z + HALF) / TILE))
        return r, c

    def ch(self, r, c):
        if 0 <= r < self.rows and 0 <= c < self.cols:
            return self.map[r][c]
        return '#'

    def is_wall(self, r, c):
        return self.ch(r, c) == '#'

    def solid(self, r, c):
        ch = self.ch(r, c)
        if ch == '#':
            return True
        if ch in 'GS':
            return self.gates[ch].closed
        return False

    def zone_at(self, pos):
        """보스 층에서 보스 방 안이면 1, 그 밖은 0"""
        if 'G' not in self.gate_rows:
            return 0
        return 1 if self.cell_of(pos.x, pos.z)[0] < self.gate_rows['G'] else 0

    def in_boss_room(self, pos):
        return 'G' in self.gate_rows and self.cell_of(pos.x, pos.z)[0] < self.gate_rows['G'] - 1

    def on_stairs(self, pos):
        return self.stairs_cell is not None and self.cell_of(pos.x, pos.z) == self.stairs_cell

    def ground_y(self, x, z):
        """바닥 높이. 계단 위에서는 디딤판 높이를 따라 올라간다."""
        if not self.stairs_ramp:
            return 0.0
        sx, z0, z1, rise, hw = self.stairs_ramp
        if abs(x - sx) > hw + .4 or z <= z0:
            return 0.0
        return rise * min(1.0, (z - z0) / (z1 - z0))

    def at_stairs_foot(self, pos):
        """계단 첫 디딤판에 발을 올렸는지"""
        if not self.stairs_ramp:
            return False
        sx, z0, z1, rise, hw = self.stairs_ramp
        return abs(pos.x - sx) < hw and pos.z >= z0 + .45

    def center(self):
        return Vec3((self.cols - 1) * TILE / 2, 0, (self.rows - 1) * TILE / 2)

    def open_stairs(self):
        g = self.gates.get('S')
        if g and g.closed:
            g.open()
            self.mark_flow_dirty()
            x, z = self.stairs_pos.x, self.stairs_pos.z
            self.game.lighting.add(Vec3(x, 2.5, z - 1), (.45, .7, 1.0), radius=9, intensity=2.2, flicker=.06)
            self.game.fx.glow(Vec3(x, 1.6, z - .5), (.5, .75, 1), 4.5, flicker=.08)
            return True
        return False

    # ------------------------------------------------------------ building
    def _build(self):
        for r in range(self.rows):
            for c in range(self.cols):
                ch = self.map[r][c]
                if ch == '#':
                    continue
                x, z = self.cell_center(r, c)
                self._floor(r, c, x, z)
                self._walls(r, c, x, z)
                self._content(ch, r, c, x, z)
        self._corners()

    def _floor(self, r, c, x, z):
        roll = self.rng.random()
        key = 'floor'
        if roll < .09:
            key = 'floor_rocks'
        elif roll < .15 and self.ch(r, c) == '.':
            key = 'floor_grate'
        place(key, self.static, x, 0, z, self.rng.choice((0, 90, 180, 270)))

    def _walls(self, r, c, x, z):
        rng = self.rng
        # 북쪽 벽 (카메라를 마주보는 면) - 횃불 / 깃발 / 선반 장식
        if self.is_wall(r - 1, c):
            roll = rng.random()
            key = 'wall_cracked' if roll < .18 else 'wall'
            wz = z + HALF + .5
            if c % 2 == 1:
                place(key, self.static, x, 0, wz, 0)
                self._torch(x, z + HALF, rot=180, out=Vec3(0, 0, -1))
            else:
                if rng.random() < .2 and self.ch(r, c) != 'S':
                    place('wall_shelves', self.static, x, 0, wz, 180)
                else:
                    place(key, self.static, x, 0, wz, 0)
                    if rng.random() < .55:
                        place('banner' if rng.random() < .6 else 'banner_plain', self.static, x, 0, wz, 180)
        # 남쪽 벽 (카메라 앞을 가리므로 페이드 처리 대상)
        if self.is_wall(r + 1, c):
            np = place('wall', self.root, x, 0, z - HALF - .5, 180)
            self.fadeables.append([np, x, z - HALF - .5, 0.0, 'wall'])
        # 동쪽 / 서쪽 벽
        for dc, side in ((1, 1), (-1, -1)):
            if self.is_wall(r, c + dc):
                wx = x + side * (HALF + .5)
                key = 'wall_cracked' if rng.random() < .15 else 'wall'
                place(key, self.static, wx, 0, z, 90)
                if r % 2 == 0:
                    self._torch(x + side * HALF, z, rot=-90 * side, out=Vec3(-side, 0, 0))

    def _torch(self, x, z, rot, out):
        place('torch', self.static, x, 2.3, z, rot)
        flame = Vec3(x, 2.3 + .62, z) + out * .48
        self.game.lighting.add(flame + out * .5, (1.0, .52, .2), radius=10.5, intensity=2.3, flicker=.12)
        fx = self.game.fx
        fx.glow(flame + Vec3(0, .12, 0), (1, .55, .2), 1.6, flicker=.12)
        fx.glow(flame + Vec3(0, .18, 0), (1, .75, .35), .55, flicker=.25, tex='flame')
        self.torches.append(flame)

    def _corners(self):
        """벽과 벽이 만나는 모서리의 틈을 기둥으로 메운다."""
        for vr in range(1, self.rows):
            for vc in range(1, self.cols):
                cells = [(vr - 1, vc - 1), (vr - 1, vc), (vr, vc - 1), (vr, vc)]
                floors = [cell for cell in cells if not self.is_wall(*cell)]
                if len(floors) not in (1, 3):
                    continue
                vx = (vc - .5) * TILE
                vz = (self.rows - 1 - (vr - .5)) * TILE
                if len(floors) == 1:
                    fr, fc = floors[0]
                    tr, tc = 2 * vr - 1 - fr, 2 * vc - 1 - fc     # 대각선 반대편 칸
                else:
                    tr, tc = [cell for cell in cells if self.is_wall(*cell)][0]
                tx, tz = self.cell_center(tr, tc)
                px = vx + (.5 if tx > vx else -.5)
                pz = vz + (.5 if tz > vz else -.5)
                south = any(not self.is_wall(r, c) and r == vr - 1 and self.is_wall(r + 1, c) for r, c in cells)
                if south:
                    np = place('pillar', self.root, px, 0, pz)
                    self.fadeables.append([np, px, pz, 0.0, 'pillar'])
                else:
                    place('pillar', self.static, px, 0, pz)
                self.obstacles.append((px, pz, .8))

    def _content(self, ch, r, c, x, z):
        rng = self.rng
        jitter = lambda a=.6: rng.uniform(-a, a)
        if ch == 'P':
            self.spawns['player'] = Vec3(x, 0, z)
        elif ch == 'B':
            self.spawns['boss'] = Vec3(x, 0, z)
        elif ch in 'mwr':
            kind = {'m': 'minion', 'w': 'warrior', 'r': 'rogue'}[ch]
            self.spawns['monsters'].append((kind, Vec3(x + jitter(), 0, z + jitter())))
        elif ch == 'h':
            self.spawns['potions'].append(Vec3(x, 0, z))
        elif ch == 'C':
            self.spawns['chests'].append(Vec3(x, 0, z))
        elif ch == 'G':
            self.gate_rows[ch] = r
            parent = NodePath('gate')
            parent.reparent_to(self.root)
            self.gates[ch] = Gate(self, r, c, parent)
        elif ch == 'S':
            # 위층으로 가는 계단 + 계단을 막는 철문
            self.gate_rows[ch] = r
            self.stairs_pos = Vec3(x, 0, z)
            self.stairs_cell = (r, c)
            place('stairs', self.static, x, 0, z - 1.0, 0, STAIRS_SCALE)
            top = z - 1.0
            self.stairs_ramp = (x, top - STAIRS_RISE, top, STAIRS_RISE, 1.4)
            parent = NodePath('gate')
            parent.reparent_to(self.root)
            self.gates[ch] = Gate(self, r, c, parent, dz=-1.55)
        elif ch == 'o':
            np = place('pillar_decorated', self.root, x, 0, z, rng.choice((0, 90, 180, 270)))
            self.obstacles.append((x, z, 1.15))
            self.fadeables.append([np, x, z, 0.0, 'prop'])
            self.game.lighting.add(Vec3(x, 3.2, z - 1.4), (.55, .45, 1.0), radius=6, intensity=.9, flicker=.05)
        elif ch == 'b':
            ox, oz = x + jitter(.5), z + jitter(.5)
            place('barrel', self.static, ox, 0, oz, rng.uniform(0, 360))
            place('barrel_small', self.static, ox + 1.3, 0, oz - .6, rng.uniform(0, 360))
            self.obstacles.append((ox, oz, 1.0))
            self.obstacles.append((ox + 1.3, oz - .6, .55))
        elif ch == 'x':
            ox, oz = x + jitter(.4), z + jitter(.4)
            place('crates', self.static, ox, 0, oz, rng.uniform(0, 360))
            self.obstacles.append((ox, oz, 1.2))
        elif ch == 'k':
            for i in range(2):
                ox, oz = x + jitter(1.4), z + jitter(1.4)
                place('candles', self.static, ox, 0, oz, rng.uniform(0, 360), 1.4)
                self.game.lighting.add(Vec3(ox, 1.6, oz), (1.0, .62, .3), radius=5, intensity=1.3, flicker=.18)
                self.game.fx.glow(Vec3(ox, 1.25, oz), (1, .6, .3), .7, flicker=.2)
        elif ch == '$':
            place('coins', self.static, x + jitter(), 0, z + jitter(), rng.uniform(0, 360))
            place('coins', self.static, x + jitter(), 0, z + jitter(), rng.uniform(0, 360), .8)
            place('keg', self.static, x + jitter(), 0, z + 1.2, rng.uniform(0, 360))
        elif ch == '*':
            place('chest_gold', self.static, x, 0, z + .8, 180, 1.3)
            self.obstacles.append((x, z + .8, 1.2))
            self.game.lighting.add(Vec3(x, 1.5, z - .5), (1.0, .8, .35), radius=5, intensity=1.2, flicker=.05)
        elif ch == 'u':
            place('rubble', self.static, x, 0, z, rng.uniform(0, 360))

    # ------------------------------------------------------------ collision
    def blocked(self, x, z, radius):
        r0, c0 = self.cell_of(x, z)
        for r in range(r0 - 1, r0 + 2):
            for c in range(c0 - 1, c0 + 2):
                if not self.solid(r, c):
                    continue
                cx, cz = self.cell_center(r, c)
                nx = min(max(x, cx - HALF), cx + HALF)
                nz = min(max(z, cz - HALF), cz + HALF)
                if (x - nx) ** 2 + (z - nz) ** 2 < radius * radius:
                    return True
        for ox, oz, orad in self.obstacles:
            if (x - ox) ** 2 + (z - oz) ** 2 < (radius + orad) ** 2:
                return True
        return False

    def move(self, pos, delta, radius):
        """축을 나눠서 이동해 벽을 따라 미끄러지듯 움직이게 한다."""
        x, z = pos.x, pos.z
        steps = max(1, int(delta.length() / (radius * .8)) + 1)
        sx, sz = delta.x / steps, delta.z / steps
        # 이미 벽/문과 겹쳐 있다면 (예: 닫힌 문) 빠져나갈 수 있게 허용한다
        stuck = self.blocked(x, z, radius)
        for _ in range(steps):
            if stuck or not self.blocked(x + sx, z, radius):
                x += sx
            if stuck or not self.blocked(x, z + sz, radius):
                z += sz
            if stuck:
                stuck = self.blocked(x, z, radius)
        return Vec3(x, pos.y, z)

    def line_of_sight(self, a, b):
        d = Vec3(b.x - a.x, 0, b.z - a.z)
        dist = d.length()
        if dist < .01:
            return True
        steps = int(dist / .5) + 1
        for i in range(1, steps):
            t = i / steps
            if self.solid(*self.cell_of(a.x + d.x * t, a.z + d.z * t)):
                return False
        return True

    # ------------------------------------------------------------ pathfinding
    def update_flow(self, target):
        cell = self.cell_of(target.x, target.z)
        if cell == self.flow_cell and not self._flow_dirty:
            return
        self.flow_cell = cell
        self._flow_dirty = False
        dist = {cell: 0}
        q = deque([cell])
        while q:
            r, c = q.popleft()
            for dr, dc in ((1, 0), (-1, 0), (0, 1), (0, -1)):
                n = (r + dr, c + dc)
                if n not in dist and not self.solid(*n):
                    dist[n] = dist[(r, c)] + 1
                    q.append(n)
        self.flow = dist

    def mark_flow_dirty(self):
        self._flow_dirty = True

    def steer(self, pos, target):
        """target 으로 가기 위한 방향 (시야가 트였으면 직선, 아니면 BFS 경로)"""
        if self.line_of_sight(pos, target):
            d = Vec3(target.x - pos.x, 0, target.z - pos.z)
            return d.normalized() if d.length() > .001 else Vec3(0, 0, 0)
        if not self.flow:
            return Vec3(0, 0, 0)
        r, c = self.cell_of(pos.x, pos.z)
        best, best_d = None, self.flow.get((r, c), 999)
        for dr, dc in ((1, 0), (-1, 0), (0, 1), (0, -1)):
            n = (r + dr, c + dc)
            if self.flow.get(n, 999) < best_d:
                best, best_d = n, self.flow[n]
        if best is None:
            d = Vec3(target.x - pos.x, 0, target.z - pos.z)
        else:
            cx, cz = self.cell_center(*best)
            d = Vec3(cx - pos.x, 0, cz - pos.z)
        return d.normalized() if d.length() > .001 else Vec3(0, 0, 0)

    # ------------------------------------------------------------ per frame
    def update(self, dt, focus):
        for g in self.gates.values():
            g.update(dt)
        # 플레이어를 가리는 남쪽 벽/기둥은 디더링으로 투명하게
        for item in self.fadeables:
            np, x, z, cur, kind = item
            dz = focus.z - z
            dx = abs(focus.x - x)
            if kind == 'wall':
                want = .8 if 0 < dz < 9.5 and dx < 6.5 else 0
            else:
                want = .72 if 0 < dz < 7 and dx < 3.5 else 0
            if abs(want - cur) > .001:
                cur += (want - cur) * min(1, dt * 8)
                item[3] = cur
                np.set_shader_input('dither_fade', cur)

    def destroy(self):
        destroy(self.root)
