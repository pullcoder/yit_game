"""
층 생성기
 - 일반 층: 남쪽 시작 방에서 북쪽 계단 방까지 방 여러 개를 복도로 이어 붙인다.
 - 보스 층: config.BOSS_MAP 고정 아레나.
결과는 Level 이 읽는 문자 지도(list[str]) 이다.
"""
import random

from .config import BOSS_FLOORS, BOSS_MAP

COLS = 15


def monster_pool(floor):
    pool = ['m'] * 6
    if floor >= 2:
        pool += ['r'] * min(4, floor)
    if floor >= 3:
        pool += ['w'] * min(4, floor - 1)
    return pool


def generate(floor, seed=None):
    if floor in BOSS_FLOORS:
        return list(BOSS_MAP)
    rng = random.Random(seed)
    n_rooms = 3 if floor <= 2 else 4 if floor <= 6 else 5

    # 방 크기 / 위치 (남쪽 -> 북쪽 순서)
    rooms = []
    prev = None
    for i in range(n_rooms):
        w = rng.randint(5, 9) if i else 5
        h = rng.randint(4, 5) if i else 4
        if prev is None:
            x0 = (COLS - w) // 2
        else:
            # 이전 방과 연결 복도가 지나갈 열이 겹치도록 배치
            px0, pw = prev[0], prev[2]
            lo = max(1, px0 - w + 2)
            hi = min(COLS - 1 - w, px0 + pw - 2)
            x0 = rng.randint(lo, max(lo, hi))
        rooms.append([x0, 0, w, h])
        prev = rooms[-1]

    corridor = 2
    total = 2 + sum(r[3] for r in rooms) + corridor * (n_rooms - 1) + 1   # +1 = 계단 칸
    grid = [['#'] * COLS for _ in range(total)]

    # 아래(남쪽, 큰 행 번호)부터 쌓는다
    row = total - 2
    corridors = []
    for i, room in enumerate(rooms):
        x0, _, w, h = room
        top = row - h + 1
        room[1] = top
        for r in range(top, row + 1):
            for c in range(x0, x0 + w):
                grid[r][c] = '.'
        if i < n_rooms - 1:
            nxt = rooms[i + 1]
            lo = max(x0 + 1, nxt[0] + 1)
            hi = min(x0 + w - 2, nxt[0] + nxt[2] - 2)
            cc = rng.randint(lo, max(lo, hi))
            for k in range(1, corridor + 1):
                grid[top - k][cc] = '.'
            corridors.append((top - 1, cc))
            corridors.append((top - corridor, cc))
            row = top - corridor - 1
        else:
            row = top - 1

    # 계단 (마지막 방 북쪽 벽에 붙은 칸)
    last = rooms[-1]
    sc = last[0] + last[2] // 2
    grid[last[1] - 1][sc] = 'S'

    first = rooms[0]
    grid[first[1] + first[3] - 2][first[0] + first[2] // 2] = 'P'

    def free_cells(room, margin):
        x0, top, w, h = room
        out = []
        for r in range(top + margin, top + h - margin):
            for c in range(x0 + margin, x0 + w - margin):
                if grid[r][c] != '.':
                    continue
                # 복도 입구 / 계단 앞은 비워둔다
                near_door = any(abs(r - cr) + abs(c - cc) <= 1 for cr, cc in corridors)
                near_door |= (r == last[1] and abs(c - sc) <= 1 and room is last)
                if not near_door:
                    out.append((r, c))
        rng.shuffle(out)
        return out

    pool = monster_pool(floor)
    monsters_left = 3 + floor + floor // 2
    fight_rooms = rooms[1:]
    for i, room in enumerate(fight_rooms):
        cells = free_cells(room, 0)
        # 장식 / 장애물
        for _ in range(rng.randint(1, 2)):
            edge = [c for c in cells if c[0] in (room[1], room[1] + room[3] - 1) or
                    c[1] in (room[0], room[0] + room[2] - 1)]
            edge = [(r, c) for r, c in edge if not any(
                grid[r + dr][c + dc] in 'bxo' for dr in (-1, 0, 1) for dc in (-1, 0, 1))]
            if edge:
                r, c = edge[0]
                cells.remove((r, c))
                grid[r][c] = rng.choice('bxkku')
        if room[2] >= 7 and room[3] >= 5 and rng.random() < .7:
            r, c = room[1] + room[3] // 2, room[0] + room[2] // 2
            clear = not any(grid[r + dr][c + dc] in 'bx' for dr in (-1, 0, 1) for dc in (-1, 0, 1))
            if (r, c) in cells and grid[r][c] == '.' and clear:
                cells.remove((r, c))
                grid[r][c] = 'o'
        # 몬스터
        share = monsters_left // (len(fight_rooms) - i)
        for _ in range(share):
            if not cells:
                break
            r, c = cells.pop()
            grid[r][c] = rng.choice(pool)
            monsters_left -= 1
    # 금고 상자 / 포션
    mid = fight_rooms[rng.randrange(len(fight_rooms))]
    cells = free_cells(mid, 0)
    if cells and rng.random() < .75:
        r, c = cells.pop()
        grid[r][c] = 'C'
    if cells and rng.random() < .45:
        r, c = cells.pop()
        grid[r][c] = 'h'
    # 시작 방 장식
    for r, c in free_cells(first, 0)[:2]:
        if grid[r][c] == '.' and r != first[1] + first[3] - 2:
            grid[r][c] = rng.choice('ku')

    return [''.join(r) for r in grid]


if __name__ == '__main__':
    for f in (1, 4, 9):
        print(f'--- floor {f}')
        print('\n'.join(generate(f, f * 77)))
