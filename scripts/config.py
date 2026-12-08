"""게임 밸런스와 설정값. 숫자만 바꿔서 난이도를 조절할 수 있다."""

TITLE = 'DUNGEON ADVENTURE'
WINDOW_SIZE = (1600, 900)
TILE = 4.0                       # 던전 타일 한 칸의 크기 (KayKit 타일 = 4m)

CAMERA_OFFSET = (0, 10.5, -13.5)  # 플레이어 기준 카메라 위치 (비스듬한 3인칭 탑뷰, 약 38도)
CAMERA_FOV = 40

PLAYER = dict(
    max_hp=100,
    attack=20,
    speed=6.5,
    radius=0.55,
    attack_range=3.0,
    attack_arc=130,              # 공격 판정 부채꼴 (도)
    attack_rate=1.65,            # 공격 애니메이션 배속
    dodge_speed=14,
    dodge_time=0.38,
    dodge_cooldown=0.9,
    hurt_invuln=0.55,
)

POTION_HEAL = 35
WEAPON_UPGRADE = dict(attack=15, range=0.5, name='전설의 대검')
BASE_CRIT = 0.08

# 몬스터 공격 판정 부채꼴 (도). 공격 전에 바닥에 같은 모양의 붉은 범위가 표시된다.
# windup = 공격 예고 시간(초). 길수록 보고 피하기 쉽다.
MONSTER_ATTACK_ARC = 110

MONSTERS = {
    'minion': dict(name='해골 졸병', model='Skeleton_Minion', hp=45, damage=8, speed=3.3, sight=11,
                   attack_range=1.8, cooldown=1.6, windup=0.65, weapon='Skeleton_Blade', shield=None,
                   scale=1.0, lying=True, run_anim='Walking_D_Skeletons', drop=0.12, gold=6),
    'warrior': dict(name='해골 전사', model='Skeleton_Warrior', hp=95, damage=13, speed=2.7, sight=12,
                    attack_range=2.0, cooldown=1.9, windup=0.8, weapon='Skeleton_Axe', shield='Skeleton_Shield_Small_A',
                    scale=1.12, lying=False, run_anim='Walking_A', drop=0.15, gold=11),
    'rogue': dict(name='해골 도적', model='Skeleton_Rogue', hp=55, damage=10, speed=4.4, sight=13,
                  attack_range=1.8, cooldown=1.15, windup=0.5, weapon='Skeleton_Blade', shield=None,
                  scale=1.0, lying=False, run_anim='Running_C', drop=0.12, gold=8),
}

# ------------------------------------------------------------------ 탑
TOWER_FLOORS = 10
BOSS_FLOORS = (5, 10)


def floor_scale(floor):
    """층이 올라갈수록 몬스터가 강해지는 배율 (체력, 공격력, 골드)"""
    f = floor - 1
    return dict(hp=1 + .22 * f, damage=1 + .13 * f, speed=1 + .02 * f, gold=1 + .12 * f)


BOSSES = {
    5: dict(name='해골 대장군', title='5층의 수문장', model='models/monsters/Skeleton_Warrior.glb',
            weapon='Skeleton_Axe', shield='Skeleton_Shield_Small_A',
            hp=620, scale=2.0, speed=3.0, radius=1.2,
            melee_damage=20, melee_range=3.4, melee_cooldown=1.9,
            orbs=False, charge=True, charge_damage=18, charge_cooldown=4.5,
            orb_damage=0, orb_speed=0, orb_cooldown=99,
            summon_at=(0.5,), phase2_at=0.4, gold=120,
            idle_anim='Idle_Combat', walk_anim='Walking_A', melee_anim='1H_Melee_Attack_Chop'),
    10: dict(name='리치 킹', title='탑의 지배자', model='models/boss/Skeleton_Mage.glb',
             weapon='Skeleton_Staff', shield=None,
             hp=1300, scale=2.1, speed=2.4, radius=1.3,
             melee_damage=30, melee_range=3.6, melee_cooldown=2.4,
             orbs=True, charge=False, charge_damage=0, charge_cooldown=99,
             orb_damage=20, orb_speed=10, orb_cooldown=2.6,
             summon_at=(0.66, 0.33), phase2_at=0.5, gold=0,
             idle_anim='Spellcasting', walk_anim='Walking_A', melee_anim='2H_Melee_Attack_Chop'),
}

# ------------------------------------------------------------------ 휴식처 상점
#  cost = 기본가격 * 증가율 ^ 구매횟수
SHOP_ITEMS = [
    dict(key='atk', name='날카로운 숫돌', desc='공격력 +5', cost=30, growth=1.45, max=10),
    dict(key='hp', name='강철 갑옷', desc='최대 체력 +20', cost=30, growth=1.45, max=10),
    dict(key='speed', name='가벼운 장화', desc='이동 속도 +7%', cost=35, growth=1.6, max=5),
    dict(key='dodge', name='민첩의 반지', desc='회피 대기시간 -12%', cost=35, growth=1.6, max=4),
    dict(key='crit', name='행운의 부적', desc='치명타 확률 +6%', cost=40, growth=1.5, max=6),
    dict(key='potion', name='회복 포션', desc='체력 50 회복', cost=20, growth=1.25, max=99),
    dict(key='weapon', name=WEAPON_UPGRADE['name'], desc='공격력 +15, 공격 범위 증가', cost=160, growth=1, max=1),
]

# 셰이더에 한 번에 넘기는 점광원 최대 개수
MAX_LIGHTS = 16

# 보스 층 지도 (위쪽이 북쪽)
#  # 벽   . 바닥   P 플레이어 시작   B 보스   S 계단(철문)   G 보스 방 문
#  m 해골 졸병   w 해골 전사   r 해골 도적   h 회복 포션   C 금고 상자
#  o 장식 기둥   b 통   x 상자 더미   k 촛대   $ 금화 장식   u 잔해
BOSS_MAP = [
    '###############',
    '#######S#######',
    '####$k...k$####',
    '###o.......o###',
    '###.........###',
    '###....B....###',
    '###.........###',
    '###o.......o###',
    '#####k...k#####',
    '#######G#######',
    '#######.#######',
    '#####b...x#####',
    '#####..P..#####',
    '#####u...k#####',
    '###############',
]
