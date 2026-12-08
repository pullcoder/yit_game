"""
DUNGEON ADVENTURE - 3D 던전 액션 RPG
실행:  python main.py
"""
import sys
from pathlib import Path

from panda3d.core import AntialiasAttrib, loadPrcFileData

sys.path.insert(0, str(Path(__file__).resolve().parent))

loadPrcFileData('', '\n'.join([
    'framebuffer-multisample 1',
    'multisamples 4',
    'audio-library-name p3openal_audio',
    # 모델 캐시를 끈다: 예전에 다른 로더로 변환된 캐시가 남아 있으면 PC마다 모델 방향이 달라진다
    'model-cache-dir ',
    'model-cache-models 0',
]))

from ursina import Ursina, application, color, window  # noqa: E402

from scripts.config import TITLE, WINDOW_SIZE  # noqa: E402


def create_app():
    app = Ursina(title=TITLE, size=WINDOW_SIZE, borderless=False, development_mode=False, vsync=True)
    from scripts import assets
    from scripts.graphics import Lighting
    assets.setup_font()
    window.color = Lighting.FOG_COLOR
    window.exit_button.enabled = False
    window.fps_counter.enabled = False
    window.entity_counter.enabled = False
    window.collider_counter.enabled = False
    application.base.render.set_antialias(AntialiasAttrib.M_multisample)

    from scripts.game_manager import Game
    game = Game()
    return app, game


if __name__ == '__main__':
    app, game = create_app()
    app.run()
