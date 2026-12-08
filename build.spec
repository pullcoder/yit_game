# -*- mode: python ; coding: utf-8 -*-
"""
Windows 실행 파일 빌드 (PyInstaller)

    .venv\Scripts\pip install pyinstaller
    .venv\Scripts\pyinstaller build.spec --noconfirm

결과: dist\DungeonAdventure\DungeonAdventure.exe  (폴더째 zip 으로 묶어서 배포)
"""
from PyInstaller.utils.hooks import collect_all, copy_metadata

datas = [('models', 'models'), ('assets', 'assets'), ('licenses', 'licenses')]
binaries = []
hiddenimports = []

for pkg in ('ursina', 'panda3d', 'direct', 'gltf', 'simplepbr', 'screeninfo', 'PIL'):
    d, b, h = collect_all(pkg)
    datas += d
    binaries += b
    hiddenimports += h

# panda3d-gltf 는 entry point 메타데이터로 .glb 로더를 등록한다
for dist in ('panda3d-gltf', 'panda3d-simplepbr', 'panda3d', 'ursina'):
    datas += copy_metadata(dist)

a = Analysis(
    ['main.py'],
    pathex=['.'],
    binaries=binaries,
    datas=datas,
    hiddenimports=hiddenimports + ['scripts'],
    excludes=['tkinter', 'unittest', 'pydoc', 'test'],
    noarchive=False,
)
pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name='DungeonAdventure',
    console=False,
    upx=False,
)

coll = COLLECT(exe, a.binaries, a.datas, strip=False, upx=False, name='DungeonAdventure')
