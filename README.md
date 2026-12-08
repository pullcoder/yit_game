# DUNGEON ADVENTURE

10층 탑을 올라 꼭대기의 리치 킹을 쓰러뜨리는 3D 던전 액션 RPG (Ursina / Panda3D)

## 바로 플레이 (Windows)

1. [Releases](https://github.com/pullcoder/yit_game/releases/latest) 에서 `DungeonAdventure-v1.0-windows.zip` 을 받는다.
2. 압축을 푼다.
3. `DungeonAdventure\DungeonAdventure.exe` 를 실행한다. (파이썬 설치 필요 없음)

> 처음 실행할 때 Windows SmartScreen 경고가 뜨면 **추가 정보 → 실행** 을 누른다.

## 조작법

| 키 | 동작 |
|---|---|
| WASD / 방향키 | 이동 |
| SPACE / 좌클릭 | 공격 (연타 시 3연속, 좌클릭은 마우스 방향) |
| SHIFT / 우클릭 | 회피 (회피 중 무적) |
| ESC | 메뉴 |

- 바닥에 **빨간 범위**가 차오르면 곧 몬스터 공격이 온다. 범위 밖으로 피하거나 회피하자.
- 발밑의 **빨간 화살표**는 남은 몬스터, **파란 화살표**는 열린 계단 방향이다.

## 소스로 실행

```
python -m venv .venv
.venv\Scripts\pip install -r requirements.txt
.venv\Scripts\python main.py
```

## 실행 파일 빌드

```
.venv\Scripts\pip install pyinstaller
.venv\Scripts\pyinstaller build.spec --noconfirm
```

결과: `dist\DungeonAdventure\DungeonAdventure.exe`

## 크레딧

- 3D 모델: KayKit by Kay Lousberg (CC0) — `licenses/` 참고
- 엔진: Ursina / Panda3D
