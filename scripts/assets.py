"""
모델/텍스처/사운드/폰트 로더.

Panda3D 는 상대 경로나 한글이 섞인 경로를 제대로 찾지 못하는 경우가 있어서
모든 파일을 절대 경로 + Filename.fromOsSpecific 으로 불러온다.
"""
import random
from pathlib import Path

from panda3d.core import Filename
from direct.actor.Actor import Actor
from ursina import Texture, Text, application

ROOT = Path(__file__).resolve().parent.parent

ENV = {
    'floor': 'floor_tile_large.gltf.glb',
    'floor_rocks': 'floor_tile_large_rocks.gltf.glb',
    'floor_grate': 'floor_tile_big_grate.gltf.glb',
    'wall': 'wall.gltf.glb',
    'wall_cracked': 'wall_cracked.gltf.glb',
    'wall_shelves': 'wall_shelves.gltf.glb',
    'wall_gated': 'wall_gated.gltf.glb',
    'pillar': 'pillar.gltf.glb',
    'pillar_decorated': 'pillar_decorated.gltf.glb',
    'torch': 'torch_mounted.gltf.glb',
    'banner': 'banner_patternA_red.gltf.glb',
    'banner_plain': 'banner_red.gltf.glb',
    'barrel': 'barrel_large.gltf.glb',
    'barrel_small': 'barrel_small.gltf.glb',
    'crates': 'crates_stacked.gltf.glb',
    'boxes': 'box_stacked.gltf.glb',
    'table': 'table_medium_broken.gltf.glb',
    'candles': 'candle_triple.gltf.glb',
    'coins': 'coin_stack_large.gltf.glb',
    'chest': 'chest.glb',
    'chest_gold': 'chest_gold.glb',
    'rubble': 'rubble_half.gltf.glb',
    'potion': 'bottle_A_green.gltf.glb',
    'keg': 'keg.gltf.glb',
    'sword_shield': 'sword_shield.gltf.glb',
    'stairs': 'stairs.gltf.glb',
    'coin': 'coin.gltf.glb',
}


def fname(path):
    return Filename.fromOsSpecific(str(path))


def model(rel):
    """정적 모델을 NodePath 로 불러온다. (Panda3D 가 내부에서 캐시하므로 반복 호출해도 빠르다)"""
    node = application.base.loader.loadModel(fname(ROOT / rel))
    return node


def env(key):
    return model(f'models/environment/{ENV[key]}')


def actor(rel):
    return Actor(fname(ROOT / rel))


_textures = {}


def texture(name):
    if name not in _textures:
        tex = application.base.loader.loadTexture(fname(ROOT / 'assets' / 'textures' / f'{name}.png'))
        _textures[name] = Texture(tex)
    return _textures[name]


def setup_font():
    """맑은 고딕을 기본 폰트로 지정해 한글이 깨지지 않게 한다."""
    fonts = Path('C:/Windows/Fonts')
    if (fonts / 'malgunbd.ttf').exists():
        application.fonts_folder = fonts
        Text.default_font = 'malgunbd.ttf'
    Text.default_resolution = 1080 * Text.size * 2


class Sound:
    """효과음 관리. 오디오 장치가 없어도 오류 없이 동작한다."""

    def __init__(self):
        self.sounds = {}
        self.music = None
        self.music_name = None
        folder = ROOT / 'assets' / 'sounds'
        for f in folder.glob('*.wav'):
            try:
                self.sounds[f.stem] = [application.base.loader.loadSfx(fname(f)) for _ in range(3)]
            except Exception:
                pass
        self._rr = {}
        self.sfx_volume = 0.8
        self.music_volume = 0.6
        self.music_base = 0.5

    def set_volumes(self, master, music, sfx):
        self.sfx_volume = master * sfx
        self.music_volume = master * music
        if self.music:
            self.music.setVolume(self.music_base * self.music_volume)

    def play(self, name, volume=1.0, pitch=(0.92, 1.08)):
        pool = self.sounds.get(name)
        if not pool:
            return
        i = self._rr.get(name, 0)
        self._rr[name] = (i + 1) % len(pool)
        s = pool[i]
        s.setVolume(volume * self.sfx_volume)
        s.setPlayRate(random.uniform(*pitch) if pitch else 1)
        s.play()

    def play_music(self, name, volume=0.5):
        if self.music_name == name:
            return
        self.stop_music()
        pool = self.sounds.get(name)
        if not pool:
            return
        self.music = pool[0]
        self.music_name = name
        self.music.setLoop(True)
        self.music_base = volume
        self.music.setVolume(volume * self.music_volume)
        self.music.play()

    def stop_music(self):
        if self.music:
            self.music.stop()
        self.music = None
        self.music_name = None
