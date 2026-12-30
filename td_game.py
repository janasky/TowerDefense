# -*- coding: utf-8 -*-
"""塔防 Tower Defense —— 单文件 pygame 版本，可直接打包成 exe"""

import os
import sys
import math
import json
import time
import random

import pygame

# ---------------- 基础配置 ----------------
TILE = 40
COLS, ROWS = 22, 15
FIELD_W, FIELD_H = COLS * TILE, ROWS * TILE
PANEL_W = 260
WIN_W, WIN_H = FIELD_W + PANEL_W, FIELD_H
FPS = 60
SHOP_Y, SHOP_H = 166, 214      # 塔卡列表的可视区（7 张卡刚好排满，不用滚）
CARD_STEP, CARD_H = 29, 28     # 单张塔卡的步进与高度

# 显示缩放：游戏永远按 1140×600 的逻辑画布画，再整体缩放到窗口 / 全屏
RES_STEPS = [(1.0, '1x'), (1.5, '1.5x'), (2.0, '2x')]
VIEW = {'scale': 1.0, 'ox': 0, 'oy': 0, 'res': 0, 'full': False, 'disp': None}


def apply_display(res=None, full=None):
    """按设置重建显示；返回 1140×600 的逻辑画布。"""
    if res is not None:
        VIEW['res'] = max(0, min(len(RES_STEPS) - 1, int(res)))
    if full is not None:
        VIEW['full'] = bool(full)
    if VIEW['full']:
        di = pygame.display.Info()
        dw, dh = max(WIN_W, di.current_w), max(WIN_H, di.current_h)
        VIEW['disp'] = pygame.display.set_mode((dw, dh), pygame.FULLSCREEN)
        sc = min(dw / float(WIN_W), dh / float(WIN_H))
        ox, oy = (dw - int(WIN_W * sc)) // 2, (dh - int(WIN_H * sc)) // 2
    else:
        sc = RES_STEPS[VIEW['res']][0]
        w, h = int(WIN_W * sc), int(WIN_H * sc)
        VIEW['disp'] = pygame.display.set_mode((w, h))
        ox = oy = 0
    VIEW.update(scale=sc, ox=ox, oy=oy)
    return pygame.Surface((WIN_W, WIN_H))


def present(screen):
    """把逻辑画布贴到真实窗口上（1x 窗口时直接终稿拷贝，几乎零开销）。"""
    disp = VIEW['disp']
    if disp is None:
        return
    sc, ox, oy = VIEW['scale'], VIEW['ox'], VIEW['oy']
    if sc == 1.0 and not ox and not oy and disp.get_size() == (WIN_W, WIN_H):
        disp.blit(screen, (0, 0))
    else:
        disp.fill((0, 0, 0))
        big = pygame.transform.scale(screen, (int(WIN_W * sc), int(WIN_H * sc)))
        disp.blit(big, (ox, oy))
    pygame.display.flip()


def install_mouse_scaling():
    """让所有 pygame.mouse.get_pos() 自动返回逻辑坐标。"""
    if getattr(pygame.mouse, '_scaled', False):
        return
    raw = pygame.mouse.get_pos

    def pos():
        x, y = raw()
        sc = VIEW['scale']
        if sc == 1.0 and not VIEW['ox'] and not VIEW['oy']:
            return (x, y)
        return (int((x - VIEW['ox']) / sc), int((y - VIEW['oy']) / sc))

    pygame.mouse.get_pos = pos
    pygame.mouse._scaled = True


def scale_event(ev):
    """把真实窗口坐标换算回 1150×600 逻辑坐标。"""
    sc, ox, oy = VIEW['scale'], VIEW['ox'], VIEW['oy']
    if sc == 1.0 and not ox and not oy:
        return ev
    if 'pos' in getattr(ev, 'dict', {}):
        x, y = ev.dict['pos']
        ev.dict['pos'] = (int((x - ox) / sc), int((y - oy) / sc))
    return ev

BG = (18, 22, 20)
GRASS_A = (44, 84, 56)
GRASS_B = (40, 78, 52)
PATH_A = (124, 100, 68)
PATH_B = (112, 90, 60)
PATH_EDGE = (72, 55, 36)

PANEL_BG = (30, 36, 44)
PANEL_BG2 = (38, 46, 56)
PANEL_LINE = (58, 68, 82)
TEXT = (228, 234, 242)
TEXT_DIM = (146, 158, 174)
GOLD = (245, 200, 90)
DANGER = (232, 96, 96)
OK = (110, 210, 140)

# 路径（格子坐标），首尾在画面外
WAYPOINT_TILES = [(-2, 2), (4, 2), (4, 6), (1, 6), (1, 12), (10, 12),
                  (10, 3), (15, 3), (15, 9), (18, 9), (18, 5), (24, 5)]
WAYPOINTS = [(c * TILE + TILE // 2, r * TILE + TILE // 2) for c, r in WAYPOINT_TILES]

TOTAL_WAVES = 61     # 60 关（6 区域 × 10 关）+ 最后专门一波大 BOSS
MAX_TOWERS = 60      # 全图塔数硬上限（无限金币时防止铺到几百座把帧数拖死）


def path_tiles():
    ts = set()
    for i in range(len(WAYPOINT_TILES) - 1):
        c1, r1 = WAYPOINT_TILES[i]
        c2, r2 = WAYPOINT_TILES[i + 1]
        sc = (c2 > c1) - (c2 < c1)
        sr = (r2 > r1) - (r2 < r1)
        c, r = c1, r1
        ts.add((c, r))
        while (c, r) != (c2, r2):
            c += sc
            r += sr
            ts.add((c, r))
    return ts


PATH_TILES = path_tiles()

ENEMY_TYPES = {
    'grunt':  dict(name='小兵', hp=44,   speed=62,  reward=8,   r=11, color=(222, 112, 112), leak=1),
    'runner': dict(name='快兵', hp=30,   speed=112, reward=10,  r=9,  color=(242, 206, 92),  leak=1),
    'tank':   dict(name='重甲', hp=190,  speed=42,  reward=22,  r=14, color=(176, 158, 226), leak=2),
    'boss':   dict(name='小BOSS', hp=900,  speed=40,  reward=120, r=21, color=(246, 78, 96),  leak=5),
    'elite':  dict(name='中BOSS', hp=1800, speed=60,  reward=340, r=27, color=(255, 206, 90), leak=5),
    'greatboss': dict(name='大BOSS', hp=5200, speed=30, reward=2500, r=40,
                      color=(255, 64, 64), leak=99),
    # --- 后期新怪种 ---
    'healer': dict(name='治疗怪', hp=110, speed=52, reward=24, r=12, color=(120, 240, 190),
                   leak=1, heal=True),
    'shield': dict(name='护盾怪', hp=130, speed=48, reward=26, r=13, color=(160, 200, 255),
                   leak=1, shield=0.40),
    'splitter': dict(name='分裂怪', hp=150, speed=54, reward=26, r=15, color=(232, 150, 240),
                     leak=1, split=1),
    'flyer': dict(name='飞行怪', hp=70, speed=58, reward=20, r=11, color=(190, 255, 120),
                  leak=1, fly=True),
}

TOWER_TYPES = {
    'arrow': dict(name='箭塔', cost=50, dmg=13, rng=112, rate=0.55, kind='arrow',
                  color=(96, 172, 255), desc='单体速射'),
    'cannon': dict(name='炮塔', cost=90, dmg=28, rng=132, rate=1.25, kind='cannon',
                   color=(255, 154, 64), splash=52, desc='范围溅射'),
    'frost': dict(name='冰塔', cost=70, dmg=7, rng=108, rate=0.85, kind='frost',
                  color=(140, 232, 242), slow=0.45, slowtime=1.6, desc='减速'),
    'pierce': dict(name='穿透塔', cost=110, dmg=19, rng=152, rate=0.95, kind='pierce',
                   color=(178, 152, 255), pierce=3, desc='一箭穿 3 个'),
    'poison': dict(name='毒塔', cost=85, dmg=6, rng=120, rate=0.9, kind='poison',
                   color=(150, 222, 108), poison=9.0, poison_t=3.2, desc='中毒持续掉血'),
    'magic': dict(name='魔法塔', cost=80, dmg=11, rng=126, rate=0.95, kind='magic',
                  color=(184, 142, 255), chain=2, desc='链式闪电 跳 2 个'),
    'doom': dict(name='毁灭塔', cost=10000, dmg=150, rng=200, rate=1.15, kind='doom',
                 color=(250, 96, 140), splash=68, desc='重型爆破 大范围'),
}
TOWER_ORDER = ['arrow', 'cannon', 'frost', 'pierce', 'poison', 'magic', 'doom']
TMODE_NAMES = ['最前', '最肉', '最快', '最近']
TMODE_TIPS = ['打跑得最靠前的', '打血量最多的', '打速度最快的', '打离塔最近的']

# ---------------- 塔羁绊（两种塔挨着就激活） ----------------
# (塔A, 塔B, 名字, 说明, 加成, 光环色)
BONDS = [
    ('arrow', 'frost', '碎冰', '攻速 +12%，冰塔减速更深',
     dict(rate=0.12, slow=0.10), (150, 236, 246)),
    ('cannon', 'poison', '毒爆', '炮塔溅射 +30%，炮弹带毒',
     dict(splash=0.30, poison=6.0), (156, 226, 112)),
    ('magic', 'doom', '超载', '伤害 +18%',
     dict(dmg=0.18), (252, 110, 152)),
    ('pierce', 'arrow', '穿刺', '伤害 +10%，穿透 +1',
     dict(dmg=0.10, pierce=1), (184, 158, 255)),
]
BOND_TIP = dict((b[2], b[3]) for b in BONDS)
BOND_RANGE = 2        # 两座塔的行列差都不超过这个格数就算相邻

MAX_LEVEL = 5        # 塔的等级上限
LVL_MULT = 1.75      # 每升一级，伤害乘以这个倍率
LVL_RNG = 1.10       # 每升一级，射程乘以这个倍率
LVL_RATE = 0.90      # 每升一级，射击间隔乘以这个倍率（越小打得越快）
SPEED_STEPS = ([round(0.5 + i * 0.5, 1) for i in range(20)]      # 0.5x ~ 10x，每 0.5 一档
               + [float(i) for i in range(11, 41)]              # 11x ~ 40x，每 1 一档
               + [45.0, 50.0, 60.0, 70.0, 80.0, 90.0,
                  100.0, 150.0, 200.0, 999.0])                  # 最高档 999 = MAX（吃满 CPU）


def speed_text(v):
    """速度显示：999 档显示成 MAX。"""
    return 'MAX' if v >= 999 else '%.1fx' % v
EXPAND_BATCH = 8     # 自动补塔：满级后每轮最多再铺几座新塔（铺完先升满）

# ---------------- 技能树（跨局 meta） ----------------
# (键, 名字, 说明, 满级, 每级效果)
SKILL_TREE = [
    ('gold', '开局金库', '开局金币 +120/级', 5, 120),
    ('life', '生命储备', '初始生命 +1/级', 5, 1),
    ('dmg',  '火力增幅', '所有塔伤害 +5%/级', 5, 0.05),
    ('rate', '装填训练', '所有塔攻速 +4%/级', 5, 0.04),
    ('cool', '战术冷却', '技能冷却 -8%/级', 5, 0.08),
]
SKILL_NAME = dict((k, n) for k, n, _d, _m, _v in SKILL_TREE)
MAX_PTS_LV = 5

# ---------------- 主动技能 ----------------
# (键, 名字, 冷却秒, 快捷键码, 说明)
ACTIVE_SKILLS = [
    ('air', '空袭', 45.0, pygame.K_q, '全场敌人吃 140 伤害'),
    ('freeze', '冰冻', 60.0, pygame.K_w, '全场减速 65%，持续 6 秒'),
    ('over', '超频', 75.0, pygame.K_e, '全塔攻速 +60%，持续 10 秒'),
]
SKILL_BY_KEY = dict((s[0], s) for s in ACTIVE_SKILLS)

# ---------------- 挑战模式 ----------------
# (键, 名字, 说明, 修正)
CHALLENGES = [
    ('none', '标准战役', '无额外限制', {}),
    ('nolife', '铁血', '禁用买命，敌人血量 +10%', dict(no_life=True, hp=1.1)),
    ('cap', '精简', '塔位上限 12 座', dict(tower_cap=12)),
    ('timed', '限时', '每波只有 5.5 秒喘息', dict(breath=5.5)),
    ('trio', '三塔', '只能用箭塔 / 炮塔 / 冰塔', dict(allow=('arrow', 'cannon', 'frost'))),
]

# ---------------- 遗物（每 10 波三选一，本局内生效） ----------------
# (键, 名字, 说明)
RELICS = [
    ('dmg', '火力核心', '全塔伤害 +12%'),
    ('rate', '装填马达', '全塔攻速 +10%'),
    ('gold', '印钞机', '波次奖励 +20%'),
    ('life', '急救包', '立刻 +4 生命'),
    ('rng', '瞄准镜', '全塔射程 +12%'),
    ('slow', '沼泽弹', '敌人移动 -8%'),
    ('disc', '批发契约', '建塔造价 -12%'),
    ('cool', '冷却液', '主动技能冷却 -15%'),
]
RELIC_NAME = dict((k, n) for k, n, _d in RELICS)
RELIC_DESC = dict((k, d) for k, _n, d in RELICS)

# ---------------- 塔专精（满级后二选一） ----------------
TOWER_SPECS = {
    'arrow': (('连珠', '攻速 +35%', dict(rate=0.74)),
              ('重箭', '伤害 +50%', dict(dmg=1.5))),
    'cannon': (('扩爆', '溅射范围 +45%', dict(splash=1.45)),
               ('穿甲弹', '伤害 +45%', dict(dmg=1.45))),
    'frost': (('深寒', '减速更强更久', dict(slow=0.28, slowtime=2.4)),
              ('冰爆', '命中带 40 溅射', dict(splash=40))),
    'pierce': (('贯穿', '一箭穿 6 个', dict(pierce=6)),
               ('狙击', '伤害 +50%', dict(dmg=1.5))),
    'poison': (('剧毒', '毒伤 +70%', dict(poison=1.7)),
               ('瘟疫', '毒更久 + 范围 130', dict(poison_t=2.0, rng=1.0))),
    'magic': (('连锁', '链跳 +2 个', dict(chain=2)),
              ('雷霆', '伤害 +50%', dict(dmg=1.5))),
    'doom': (('焦土', '溅射 +35%', dict(splash=1.35)),
             ('天罚', '伤害 +45%', dict(dmg=1.45))),
}

# ---------------- 区域 ----------------
# 战役/自定义按每个区域的 waves 波依次推进（合计 = TOTAL_WAVES），换配色、换地表装饰，路面不变；
# 无尽模式按整圈循环。加区域就在 REGIONS 里加一项并调整 waves。
REGION_WAVES = 10    # 默认每区域几波（单项没写 waves 时用它）
REGIONS = [
    dict(name='绿野前哨', tag='青草与土路', waves=10,
         grass=((44, 84, 56), (40, 78, 52)),
         path=((124, 100, 68), (112, 90, 60)),
         edge=(72, 55, 36), deco='bush',
         deco_col=((33, 66, 44), (54, 104, 68)),
         accent=(120, 220, 150)),
    dict(name='幽暗沼泽', tag='泥沼与芦苇', waves=10,
         grass=((36, 60, 56), (31, 54, 51)),
         path=((88, 78, 56), (79, 70, 50)),
         edge=(44, 38, 26), deco='reed',
         deco_col=((22, 40, 40), (108, 168, 120)),
         accent=(140, 226, 176)),
    dict(name='赤岩峡谷', tag='红岩与碎石', waves=10,
         grass=((88, 57, 45), (79, 51, 40)),
         path=((152, 113, 79), (140, 104, 72)),
         edge=(76, 45, 30), deco='rock',
         deco_col=((124, 88, 66), (166, 122, 92)),
         accent=(255, 158, 96)),
    dict(name='荒沙废土', tag='黄沙与碎岩', waves=10,
         grass=((156, 132, 92), (147, 124, 86)),
         path=((112, 88, 60), (103, 81, 55)),
         edge=(84, 64, 42), deco='dune',
         deco_col=((126, 105, 74), (186, 168, 126)),
         accent=(255, 214, 130)),
    dict(name='霜封荒原', tag='积雪与冰晶', waves=10,
         grass=((74, 88, 108), (66, 80, 100)),
         path=((150, 162, 180), (138, 150, 168)),
         edge=(52, 62, 78), deco='ice',
         deco_col=((166, 186, 210), (212, 226, 240)),
         accent=(150, 214, 255)),
    dict(name='熔火深渊', tag='焦岩与熔岩', waves=10,
         grass=((46, 38, 42), (40, 33, 37)),
         path=((96, 72, 60), (86, 64, 54)),
         edge=(36, 27, 28), deco='lava',
         deco_col=((104, 40, 26), (255, 136, 66)),
         accent=(255, 120, 58)),
]


# 无尽模式的深层区域：走完 6 个基础区域后不再循环，而是继续往深处推，
# 每 6 个区域算一「重」，越往后配色越暗、越偏另一种色调。
DEEP_PREFIX = ['暗影', '血月', '黑曜', '虚空', '深渊', '幽冥', '寂灭', '终焉',
               '混沌', '归墟', '星蚀', '永夜', '蚀界', '天罚', '无光', '寂渊']
DEEP_TINT = [(24, 0, 34), (40, 0, 8), (10, 6, 40), (30, 22, 0),
             (0, 26, 26), (34, 0, 26), (18, 18, 34), (26, 12, 6),
             (44, 4, 44), (6, 30, 10), (46, 26, 0), (0, 10, 48),
             (38, 0, 20), (20, 30, 0), (28, 0, 40), (10, 20, 30)]


def region_for(idx):
    """取第 idx 个区域（0 起）。超出 6 个时无尽模式往深处生成，永不重复。"""
    n = len(REGIONS)
    if idx < n:
        return REGIONS[idx]
    tier = idx // n            # 1 起：第几重
    base = REGIONS[idx % n]
    f = max(0.40, 0.82 ** tier)
    tint = DEEP_TINT[(tier - 1) % len(DEEP_TINT)]
    pref = DEEP_PREFIX[(tier - 1) % len(DEEP_PREFIX)]
    # 前 16 重用「前缀·区域名」区分；前缀用尽后直接用「区域名 · 第 N 重」
    if tier <= len(DEEP_PREFIX):
        nm = '%s·%s' % (pref, base['name'])
    else:
        nm = '%s · 第 %d 重' % (base['name'], tier)

    def blend(c, mul=1.0):
        return tuple(max(0, min(255, int(v * f * mul + tint[k] * min(1.0, 0.35 + 0.1 * tier))))
                     for k, v in enumerate(c))

    # 16 重之后色调已经用了一圈，再按「第几个大轮回」轮换 RGB 通道，保证深层永不撞色
    rounds = (tier - 1) // len(DEEP_TINT)
    if rounds:
        def rot(c):
            s = rounds % 3
            return c if s == 0 else tuple(c[(k - s) % 3] for k in range(3))
    else:
        def rot(c):
            return c

    grass = tuple(rot(blend(c)) for c in base['grass'])
    path = tuple(rot(blend(c, 1.34)) for c in base['path'])
    deco = tuple(rot(blend(c, 1.30)) for c in base['deco_col'])
    accent = tuple(rot(tuple(max(0, min(255, int(v * 0.7 + tint[k] * 1.6 + 45)))
                             for k, v in enumerate(base['accent']))))
    return dict(name=nm,
                tag='第 %d 重 · 越走越深' % tier,
                waves=base.get('waves') or REGION_WAVES,
                grass=grass, path=path, edge=blend(base['edge'], 0.9),
                deco=base['deco'], deco_col=deco, accent=accent)


def wave_def(n, final=False):
    """第 n 波（从 1 开始）的配置。无尽模式会一直往后生成。

    final=True 表示战役的最后一波：只放一只大 BOSS。
    """
    key = (n, bool(final))
    if key in _WAVE_CACHE:
        return _WAVE_CACHE[key]
    rnd = random.Random(2026 + n)
    scale = 1.0 + (n - 1) * (0.35 if n <= 15 else 0.33)
    if final:
        # 大 BOSS 专列：全场只有它一只，孤军压境
        d = dict(scale=scale, queue=[(0.0, 'greatboss')], bonus=1500,
                 count=1, final=True)
        _WAVE_CACHE[key] = d
        return d
    kinds = ['grunt'] * (5 + min(n, 26))
    if n >= 3:
        kinds += ['runner'] * (2 + min(n // 3, 9))
    if n >= 5:
        kinds += ['tank'] * (1 + min(n // 5, 7))
    # 后期新怪种：护盾 / 治疗 / 分裂 / 飞行（从第 10 波起一点点加，别把中后期压死）
    if n >= 10:
        kinds += ['shield'] * (1 + min(n // 20, 2))
    if n >= 13:
        kinds += ['healer'] * (1 + min(n // 24, 1))
    if n >= 16:
        kinds += ['splitter'] * (1 + min(n // 18, 2))
    if n >= 20:
        kinds += ['flyer'] * (1 + min(n // 24, 1))
    if n % 10 == 0:
        kinds.append('elite')                       # 中 BOSS：每 10 关 1 只
    elif n % 5 == 0:
        kinds.append('boss')                        # 小 BOSS：每 5 关 1 只
    rnd.shuffle(kinds)
    gap = 0.86 if n <= 15 else max(0.48, 0.86 - (n - 15) * 0.012)
    queue = []
    t = 0.0
    for k in kinds:
        queue.append((t, k))
        t += 0.62 if k == 'runner' else gap
    d = dict(scale=scale, queue=queue, bonus=40 + n * 8, count=len(kinds),
             final=False)
    _WAVE_CACHE[key] = d
    return d


_WAVE_CACHE = {}


# ---------------- 存档 ----------------
SAVE_DIR = os.path.join(os.environ.get('APPDATA', os.path.expanduser('~')), 'TowerDefense')
SAVE_PATH = os.path.join(SAVE_DIR, 'save.json')
RUN_PATH = os.path.join(SAVE_DIR, 'run.json')
RUN_SLOTS = 3


def isolate_autotest_save():
    """TD_AUTOTEST=1 跑的是自动化冒烟测试，绝不能碰真实存档：改到临时目录去。"""
    global SAVE_DIR, SAVE_PATH, RUN_PATH
    if os.environ.get('TD_AUTOTEST') != '1' or os.environ.get('TD_AUTOTEST_SAVE') == '1':
        return False
    import tempfile
    SAVE_DIR = os.path.join(tempfile.gettempdir(), 'td_autotest')
    SAVE_PATH = os.path.join(SAVE_DIR, 'save.json')
    RUN_PATH = os.path.join(SAVE_DIR, 'run.json')
    return True


def run_path(slot=0):
    return os.path.join(SAVE_DIR, 'run%d.json' % (int(slot) + 1))


DEFAULT_PROFILE = {
    'endless_best': 0,
    'endless_top': [],
    'mute': 0,
    'stats': {'kills': 0, 'waves': 0, 'games': 0, 'boss': 0,
              'custom_win': 0, 'perfect': 0, 'best_towers': 0,
              'best_region': 0, 'seed_best': 0, 'doom_kills': 0},
    'achv': [],
}

ACHV = [
    ('first_win', '初战告捷', '通关战役模式'),
    ('perfect', '滴水不漏', '战役通关时最多漏 3 点生命'),
    ('kills_1000', '千军辟易', '累计击杀 1000 个敌人'),
    ('rich', '富甲一方', '单局赚到 5000 金币'),
    ('endless30', '守夜人', '无尽模式撑到 30 波'),
    ('endless100', '长夜未明', '无尽模式撑到 100 波'),
    ('endless200', '深渊行者', '无尽模式撑到 200 波'),
    ('endless500', '无尽之壁', '无尽模式撑到 500 波'),
    ('region30', '三十重', '无尽模式走进第 30 区域'),
    ('region100', '百区行者', '无尽模式走进第 100 区域'),
    ('author', '造物主', '通关一个自定义关卡'),
    ('builder', '塔林', '单局建满 30 座塔'),
    ('boss10', '屠龙者', '累计击杀 10 个首领'),
    ('bonds4', '四位一体', '同一局里 4 组羁绊全部激活'),
    ('seed50', '种子猎人', '种子模式撑到 50 波'),
    ('doom5000', '毁灭者', '毁灭塔累计击杀 5000 个敌人'),
]
ACHV_NAME = dict((k, n) for k, n, _ in ACHV)


def load_profile():
    p = {'endless_best': 0, 'endless_top': [], 'mute': 0, 'achv': [],
         'res': 0, 'full': 0, 'particles': 1,
         'stats': dict(DEFAULT_PROFILE['stats'])}
    try:
        with open(SAVE_PATH, 'r', encoding='utf-8') as f:
            d = json.load(f)
        if not isinstance(d, dict):
            return p
        for k, v in d.items():          # 保留 rec / pts 等所有扩展字段
            if k not in p:
                p[k] = v
        p['endless_best'] = int(d.get('endless_best', 0) or 0)
        p['mute'] = int(d.get('mute', 0) or 0)
        try:
            p['res'] = max(0, min(len(RES_STEPS) - 1, int(d.get('res', 0) or 0)))
        except Exception:
            p['res'] = 0
        p['full'] = 1 if d.get('full') else 0
        p['particles'] = 0 if d.get('particles') in (0, '0', False) else 1
        st = d.get('stats') or {}
        if isinstance(st, dict):
            for k in p['stats']:
                p['stats'][k] = int(st.get(k, 0) or 0)
        av = d.get('achv')
        if isinstance(av, list):
            p['achv'] = [str(a) for a in av if isinstance(a, str)]
        tp = d.get('endless_top')
        if isinstance(tp, list):
            p['endless_top'] = sorted([int(x) for x in tp if str(x).isdigit()], reverse=True)[:5]
    except Exception:
        pass
    return p


def save_profile(p):
    try:
        os.makedirs(SAVE_DIR, exist_ok=True)
        with open(SAVE_PATH, 'w', encoding='utf-8') as f:
            json.dump(p, f, ensure_ascii=False)
    except Exception:
        pass


def load_best():
    return load_profile()['endless_best']


def store_best(v):
    p = load_profile()
    p['endless_best'] = int(v)
    save_profile(p)


# ---------------- 音效（全部程序合成，不依赖素材文件） ----------------
def synth(seq, vol=0.5, wave='sine', sr=22050, ch=1):
    """seq = [(频率, 时长), ...]；wave 可选 sine / square / noise
    输出与 mixer 实际格式一致的 16bit PCM（ch=2 时双声道）"""
    out = bytearray()
    for freq, dur in seq:
        n = int(sr * dur)
        if n <= 0:
            continue
        fade = max(1, int(sr * 0.006))
        for i in range(n):
            t = i / sr
            if wave == 'noise':
                v = random.uniform(-1.0, 1.0)
            elif wave == 'square':
                v = 1.0 if math.sin(math.tau * freq * t) >= 0 else -1.0
            else:
                v = math.sin(math.tau * freq * t)
            env = min(1.0, i / fade) * min(1.0, (n - i) / fade)
            sample = int(max(-1.0, min(1.0, v * env * vol)) * 32767).to_bytes(2, 'little', signed=True)
            out += sample * ch
    return bytes(out)


class Sfx:
    """很轻的合成音效，mixer 不可用时自动静音"""

    def __init__(self):
        self.ready = False
        self.mute = False
        self.snd = {}
        self.vol = {}
        self.last = {}
        self.speed = 1.0          # 当前游戏倍速：越快越压音效，MAX 档基本只剩关键音
        self.total_last = -9.0
        self.master = 1.0         # 总音量（设置里滑条调）
        self.music_on = True
        self.music = None
        self.music_ch = None
        self.sr, self.ch = 22050, 1
        try:
            if not pygame.mixer.get_init():
                pygame.mixer.init(22050, -16, 1, 512)
            info = pygame.mixer.get_init()
            if info:
                self.sr = int(info[0])
                self.ch = 2 if info[2] >= 2 else 1
                self.ready = True
        except Exception:
            self.ready = False
        if self.ready:
            try:
                pygame.mixer.set_num_channels(14)   # 限制同时发声，避免叠成一团噪音
                self._build()
            except Exception:
                self.ready = False

    def _build(self):
        def mk(name, seq, vol, wave='sine'):
            self.vol[name] = vol
            self.snd[name] = pygame.mixer.Sound(
                buffer=synth(seq, vol=vol, wave=wave, sr=self.sr, ch=self.ch))

        mk('arrow', [(1080, 0.045)], 0.16)
        mk('cannon', [(150, 0.09)], 0.30, 'noise')
        mk('frost', [(1620, 0.045)], 0.14)
        mk('pierce', [(1450, 0.04)], 0.12)
        mk('poison', [(420, 0.055)], 0.13, 'square')
        mk('doom', [(120, 0.12), (72, 0.20)], 0.34, 'noise')
        mk('magic', [(1480, 0.05), (1120, 0.05), (880, 0.07)], 0.18, 'square')
        mk('build', [(520, 0.05), (800, 0.07)], 0.26)
        mk('upgrade', [(680, 0.05), (900, 0.05), (1200, 0.08)], 0.28)
        mk('sell', [(740, 0.05), (470, 0.07)], 0.24)
        mk('leak', [(220, 0.10), (150, 0.12)], 0.24, 'square')
        mk('wave', [(620, 0.06), (930, 0.09)], 0.26)
        mk('win', [(660, 0.10), (880, 0.10), (1120, 0.16)], 0.30)
        mk('lose', [(430, 0.12), (320, 0.14), (230, 0.22)], 0.30)
        mk('achv', [(880, 0.07), (1180, 0.11)], 0.26)
        mk('region', [(520, 0.08), (660, 0.09), (990, 0.16)], 0.28)
        try:
            self._build_music()
        except Exception:
            self.music = None

    def _build_music(self):
        """合一段 16 秒的循环 pad BGM（不依赖任何素材文件）。"""
        sr = self.sr
        chords = [(220.0, 261.6, 329.6), (174.6, 220.0, 261.6),
                  (196.0, 246.9, 329.6), (196.0, 246.9, 293.7)]
        beat = 2.0                     # 每个和弦 2 秒
        out = bytearray()
        for (a, b, c) in chords:
            n = int(sr * beat)
            fade = int(sr * 0.35)
            for i in range(n):
                t = i / float(sr)
                v = (math.sin(math.tau * a * t) * 0.34
                     + math.sin(math.tau * b * t) * 0.24
                     + math.sin(math.tau * c * t) * 0.20
                     + math.sin(math.tau * (a * 2) * t) * 0.05)
                env = min(1.0, i / float(fade), (n - i) / float(fade))
                s = int(max(-1.0, min(1.0, v * env * 0.22)) * 32767)
                out += s.to_bytes(2, 'little', signed=True) * self.ch
        self.music = pygame.mixer.Sound(buffer=bytes(out))
        self.music.set_volume(0.16 * self.master)

    def start_music(self):
        if not (self.ready and self.music):
            return
        try:
            if self.music_ch is None:
                self.music_ch = pygame.mixer.Channel(13)
            if not self.music_ch.get_busy():
                self.music_ch.play(self.music, loops=-1, fade_ms=1200)
        except Exception:
            pass

    def stop_music(self):
        try:
            if self.music_ch:
                self.music_ch.fadeout(600)
        except Exception:
            pass

    def apply_music(self):
        if not (self.ready and self.music):
            return
        try:
            self.music.set_volume(0.16 * self.master)
        except Exception:
            pass
        if self.music_on:
            self.start_music()
        else:
            self.stop_music()

    def play(self, name, gap=0.045):
        if not (self.ready and not self.mute):
            return
        now = pygame.time.get_ticks() / 1000.0
        k = max(1.0, min(self.speed, 40.0))
        # 倍速越高，同类音效间隔和全局发声间隔同步放宽，音量也降一点
        wall = 0.075 * (k ** 0.7)
        if now - self.total_last < wall:
            return
        if now - self.last.get(name, -9.0) < gap * (1.0 + k * 0.9):
            return
        s = self.snd.get(name)
        if s is None:
            return
        self.last[name] = now
        self.total_last = now
        try:
            s.set_volume(self.vol.get(name, 0.2) * max(0.35, 1.0 - k * 0.02) * self.master)
            s.play()
        except Exception:
            pass


# ---------------- 自定义关卡 ----------------
def _base_dir():
    if getattr(sys, 'frozen', False):
        return os.path.dirname(os.path.abspath(sys.executable))
    return os.path.dirname(os.path.abspath(__file__))


BASE_DIR = _base_dir()
LEVEL_DIR = os.path.join(BASE_DIR, 'levels')
LEVEL_DIR_FALLBACK = os.path.join(SAVE_DIR, 'levels')


def level_dir(write=False):
    """优先用 exe 同目录的 levels 文件夹，不可写则退回 APPDATA"""
    d = LEVEL_DIR
    try:
        if write:
            os.makedirs(d, exist_ok=True)
        if os.path.isdir(d):
            return d
    except Exception:
        pass
    d = LEVEL_DIR_FALLBACK
    try:
        os.makedirs(d, exist_ok=True)
    except Exception:
        pass
    return d


def default_tiles():
    return set((c, r) for (c, r) in PATH_TILES if 0 <= c < COLS and 0 <= r < ROWS)


# ---------------- 关卡分享码 ----------------
SHARE_PREFIX = 'TD1'
SHARE_PREFIX2 = 'TD2'
B32 = 'ABCDEFGHIJKLMNOPQRSTUVWXYZ234567'


def _bits_from(pairs):
    bits = 0
    for c, r in pairs or ():
        if 0 <= c < COLS and 0 <= r < ROWS:
            bits |= 1 << (r * COLS + c)
    return bits


def _pairs_from(bits):
    out = set()
    for r in range(ROWS):
        for c in range(COLS):
            if (bits >> (r * COLS + c)) & 1:
                out.add((c, r))
    return out


def _b32(raw):
    import base64
    return base64.b32encode(bytes(raw)).decode().rstrip('=')


def _unb32(s):
    import base64
    return base64.b32decode(s + '=' * ((-len(s)) % 8))


def encode_level(tiles, block=None, boost=None, starts=None, exits=None,
                 money=250, waves=TOTAL_WAVES, name=''):
    """TD2 分享码：路面 + 障碍 + 加成 + 起点 + 终点 + 初始金币 + 总波数（还能带关卡名）。"""
    body = bytearray()
    nbits = COLS * ROWS
    nbytes = (nbits + 7) // 8
    body += _bits_from(tiles).to_bytes(nbytes, 'big')
    body += _bits_from(block).to_bytes(nbytes, 'big')
    body += _bits_from(boost).to_bytes(nbytes, 'big')
    st = sorted((r, c) for c, r in (starts or ()) if 0 <= c < COLS and 0 <= r < ROWS)
    ex = sorted((r, c) for c, r in (exits or ()) if 0 <= c < COLS and 0 <= r < ROWS)
    body.append(len(st) & 0xFF)
    for r, c in st:
        body += bytes((c, r))
    body.append(len(ex) & 0xFF)
    for r, c in ex:
        body += bytes((c, r))
    mv = -1 if money is None else int(money)
    wv = -1 if waves is None else int(waves)
    body += (mv & 0xFFFFFFFF).to_bytes(4, 'big', signed=False)
    body += (wv & 0xFFFFFFFF).to_bytes(4, 'big', signed=False)
    nm = (name or '').encode('utf-8')[:24]
    body.append(len(nm))
    body += nm
    return SHARE_PREFIX2 + _b32(body)


def decode_level(code):
    """解析 TD2 / 老 TD1 分享码；返回 (tiles, 额外字段dict) 或 None。"""
    s = (code or '').strip().upper().replace(' ', '').replace('-', '') \
        .replace('\r', '').replace('\n', '')
    if s.startswith(SHARE_PREFIX2):
        s = s[len(SHARE_PREFIX2):]
        s = ''.join(ch for ch in s if ch in B32)
        if len(s) < 20:
            return None
        try:
            raw = _unb32(s)
        except Exception:
            return None
        nbytes = (COLS * ROWS + 7) // 8
        need = nbytes * 3
        if len(raw) < need:
            return None
        tiles = _pairs_from(int.from_bytes(raw[0:nbytes], 'big'))
        block = _pairs_from(int.from_bytes(raw[nbytes:nbytes * 2], 'big'))
        boost = _pairs_from(int.from_bytes(raw[nbytes * 2:need], 'big'))
        p = need
        if len(raw) < p + 1:
            return None
        ns = raw[p]
        p += 1
        starts = set()
        for i in range(ns):
            if p + 1 >= len(raw):
                return None
            starts.add((raw[p], raw[p + 1]))
            p += 2
        if p >= len(raw):
            return None
        ne = raw[p]
        p += 1
        exits = set()
        for i in range(ne):
            if p + 1 >= len(raw):
                return None
            exits.add((raw[p], raw[p + 1]))
            p += 2
        money, waves = 250, TOTAL_WAVES
        if p + 8 <= len(raw):
            mv = int.from_bytes(raw[p:p + 4], 'big')
            wv = int.from_bytes(raw[p + 4:p + 8], 'big')
            p += 8
            money = None if mv == 0xFFFFFFFF else mv
            waves = None if wv == 0xFFFFFFFF else wv
        name = ''
        if p < len(raw):
            nl = raw[p]
            p += 1
            if nl and p + nl <= len(raw):
                name = raw[p:p + nl].decode('utf-8', 'ignore')
        return (tiles, dict(block=block, boost=boost, starts=starts, exits=exits,
                            money=money, waves=waves, name=name))
    tiles = decode_tiles(code)
    if not tiles:
        return None
    return (tiles, dict())


def encode_tiles(tiles):
    """老 TD1：只带路面格子（保留兼容）"""
    import base64
    bits = _bits_from(tiles)
    raw = bits.to_bytes((COLS * ROWS + 7) // 8, 'big')
    return SHARE_PREFIX + base64.b32encode(raw).decode().rstrip('=')


def decode_tiles(code):
    """解析分享码；不合法返回 None"""
    import base64
    s = (code or '').strip().upper().replace(' ', '').replace('-', '').replace('\r', '').replace('\n', '')
    if s.startswith(SHARE_PREFIX):
        s = s[len(SHARE_PREFIX):]
    s = ''.join(ch for ch in s if ch in B32)
    if len(s) < 40:
        return None
    try:
        raw = base64.b32decode(s + '=' * ((-len(s)) % 8))
        bits = int.from_bytes(raw, 'big')
    except Exception:
        return None
    tiles = set()
    for r in range(ROWS):
        for c in range(COLS):
            if (bits >> (r * COLS + c)) & 1:
                tiles.add((c, r))
    return tiles or None


def clip_put(txt):
    try:
        pygame.scrap.init()
        pygame.scrap.put(pygame.SCRAP_TEXT, txt.encode('utf-8') + b'\x00')
        return True
    except Exception:
        return False


def clip_get():
    try:
        pygame.scrap.init()
        raw = pygame.scrap.get(pygame.SCRAP_TEXT)
        if raw:
            return raw.decode('utf-8', 'ignore').replace('\x00', '')
    except Exception:
        pass
    return ''


def solve_path(tiles):
    """把连通的路面格子解成一条从左边到右边的最短路线；失败返回 None"""
    from collections import deque
    tiles = set(tiles)
    starts = sorted([t for t in tiles if t[0] == 0], key=lambda t: t[1])
    goals = set(t for t in tiles if t[0] == COLS - 1)
    if not starts or not goals:
        return None
    start = starts[0]
    q = deque([start])
    prev = {start: None}
    hit = None
    while q:
        cur = q.popleft()
        if cur in goals:
            hit = cur
            break
        c, r = cur
        for dc, dr in ((1, 0), (0, 1), (0, -1), (-1, 0)):
            nb = (c + dc, r + dr)
            if 0 <= nb[0] < COLS and 0 <= nb[1] < ROWS and nb in tiles and nb not in prev:
                prev[nb] = cur
                q.append(nb)
    if hit is None:
        return None
    cells = []
    cur = hit
    while cur is not None:
        cells.append(cur)
        cur = prev[cur]
    cells.reverse()
    pts = [(c * TILE + TILE // 2, r * TILE + TILE // 2) for c, r in cells]
    out = [pts[0]]
    for i in range(1, len(pts) - 1):
        x0, y0 = out[-1]
        x1, y1 = pts[i]
        x2, y2 = pts[i + 1]
        if (x1 - x0) * (y2 - y1) - (y1 - y0) * (x2 - x1) == 0:
            continue
        out.append(pts[i])
    out.append(pts[-1])
    # 出生点贴左边框，出口多给一段让怪物走出画面
    out.insert(0, (0, pts[0][1]))
    out.append((FIELD_W + 40, pts[-1][1]))
    return out


def solve_paths(tiles, starts=None, exits=None):
    """多起点 / 多终点：每个（终点 × 起点）组合各解一条路线（先从每个终点做一次距离场）。"""
    from collections import deque
    tiles = set(tiles)
    all_goals = set(t for t in tiles if t[0] == COLS - 1)
    if not all_goals:
        return []
    goals = [tuple(g) for g in (exits or []) if tuple(g) in all_goals]
    if not goals:
        goals = sorted(all_goals, key=lambda t: t[1])
    out = []
    for g in goals:
        dist = {g: 0}
        q = deque([g])
        while q:
            cur = q.popleft()
            c, r = cur
            for dc, dr in ((1, 0), (-1, 0), (0, 1), (0, -1)):
                nb = (c + dc, r + dr)
                if nb in tiles and nb not in dist:
                    dist[nb] = dist[cur] + 1
                    q.append(nb)
        if starts:
            st = [tuple(s) for s in starts if tuple(s) in dist]
        else:
            st = sorted([t for t in tiles if t[0] == 0 and t in dist], key=lambda t: t[1])
        for s in st:
            cells = [s]
            cur = s
            guard = 0
            while dist[cur] > 0 and guard < 400:
                guard += 1
                c, r = cur
                nxt = None
                for dc, dr in ((1, 0), (0, 1), (0, -1), (-1, 0)):
                    nb = (c + dc, r + dr)
                    if nb in dist and dist[nb] == dist[cur] - 1:
                        nxt = nb
                        break
                if nxt is None:
                    break
                cells.append(nxt)
                cur = nxt
            if cells[-1] != g:
                continue
            pts = [(c * TILE + TILE // 2, r * TILE + TILE // 2) for c, r in cells]
            o = [pts[0]]
            for i in range(1, len(pts) - 1):
                x0, y0 = o[-1]
                x1, y1 = pts[i]
                x2, y2 = pts[i + 1]
                if (x1 - x0) * (y2 - y1) - (y1 - y0) * (x2 - x1) == 0:
                    continue
                o.append(pts[i])
            o.append(pts[-1])
            o = [(0, o[0][1])] + o + [(FIELD_W + 40, o[-1][1])]
            out.append(o)
    return out


# ---------------- 种子地图（同一个种子 → 同一张图） ----------------
def seed_hash(txt):
    """把玩家输入的种子（任意文字/数字）稳定地转成整数（FNV-1a）。"""
    s = (txt or '').strip()
    if not s:
        return 1
    h = 2166136261
    for b in s.encode('utf-8'):
        h = ((h ^ b) * 16777619) & 0xFFFFFFFF
    return (h % 999999) + 1


def today_str():
    import datetime
    return datetime.date.today().strftime('%Y-%m-%d')


def daily_seed():
    """每日挑战的种子：只跟日期有关，同一天所有人拿到同一张图。"""
    return seed_hash('daily-' + today_str())


CHAL_SEED = 424242   # 挑战模式固定地图：五个挑战同一张图，成绩才可比


_DIRS4 = ((1, 0), (-1, 0), (0, 1), (0, -1))
FAM_NAMES = {'maze': '迷宫', 'jag': '锯齿', 'snake': '蛇形',
             'split': '双路', 'steps': '折返'}


def _seg_h(tiles, r, c1, c2):
    for c in range(min(c1, c2), max(c1, c2) + 1):
        tiles.add((c, r))


def _seg_v(tiles, c, r1, r2):
    for r in range(min(r1, r2), max(r1, r2) + 1):
        tiles.add((c, r))


def _path_ok(tiles, starts, exits, single=True, lo=40, hi=150):
    """校验：长度合理、全连通、每个起点都能到出口；单线时还不能有平行捷径。"""
    from collections import deque
    if not starts or not exits or not (lo <= len(tiles) <= hi):
        return False
    tiles = set(tiles)
    for g in exits:
        if g not in tiles or g[0] != COLS - 1:
            return False
    g = exits[0]
    dist = {g: 0}
    q = deque([g])
    while q:
        c, r = q.popleft()
        d = dist[(c, r)] + 1
        for dc, dr in _DIRS4:
            nb = (c + dc, r + dr)
            if nb in tiles and nb not in dist:
                dist[nb] = d
                q.append(nb)
    if len(dist) != len(tiles):
        return False
    if any(s not in dist for s in starts):
        return False
    if single and dist[starts[0]] + 1 != len(tiles):
        return False
    return True


def _gen_snake(rnd, force=False):
    """家族 1：经典蛇形长走廊（水平来回 + 两端拐弯）。"""
    K = 3 if force else rnd.choice((3, 3, 5))   # 几条横向走廊（奇数，末段才朝右）
    step = 2 if force else rnd.choice((2, 2, 3))
    if K == 5 and step == 3:
        step = 2
    top = (ROWS - 2) - (K - 1) * step
    base = 1 + ((ROWS - 2) - (K - 1) * step) // 2
    jit = max(0, base - 2)
    r0 = base + (0 if force else rnd.randint(-jit, jit))
    r0 = max(1, min(max(1, top), r0))
    lanes = [r0 + i * step for i in range(K)]
    xl = 2 if force else rnd.randint(1, 3)
    xr = COLS - 3 if force else rnd.randint(COLS - 4, COLS - 1)
    tiles = set()

    def hline(r, c1, c2, bump=None):
        sc = 1 if c2 >= c1 else -1
        c = c1
        tiles.add((c, r))
        while c != c2:
            if bump is not None and c == bump[0] and abs(c2 - c) >= 3 and \
                    1 <= r + bump[1] <= ROWS - 2:
                d = bump[1]
                tiles.add((c, r + d))
                tiles.add((c + sc, r + d))
                tiles.add((c + 2 * sc, r + d))
                tiles.add((c + 2 * sc, r))
                c = c + 2 * sc
                if abs(c2 - c) <= 0:
                    break
                continue
            c += sc
            tiles.add((c, r))

    def vline(c, r1, r2):
        for r in range(min(r1, r2), max(r1, r2) + 1):
            tiles.add((c, r))

    b0 = None
    b1 = None
    if not force:
        b0 = (rnd.randint(4, max(4, xr - 4)), -1) if (r0 - 1 >= 1 and xr >= 9) else None
        b1 = (rnd.randint(xl + 4, max(xl + 4, xr - 4)), 1) \
            if (lanes[-1] + 1 <= ROWS - 2 and xr - xl >= 9) else None
    hline(lanes[0], 0, xr, b0)
    for i in range(1, K):
        if i % 2:
            vline(xr, lanes[i - 1], lanes[i])
            hline(lanes[i], xr, xl)
        else:
            vline(xl, lanes[i - 1], lanes[i])
            hline(lanes[i], xl, xr, b1 if i == K - 1 else None)
    hline(lanes[-1], xr, COLS - 1)
    return tiles, [(0, lanes[0])], [(COLS - 1, lanes[-1])]


def _gen_maze(rnd):
    """家族 2：迷宫蜿蜒——先生成一张完美迷宫，再取「左列 → 右列」最长的那条通路。"""
    from collections import deque
    CW, CH = (COLS + 1) // 2, (ROWS - 1) // 2
    adj = {(i, j): [] for i in range(CW) for j in range(CH)}
    st = [(0, rnd.randrange(CH))]
    seen = {st[0]}
    while st:
        cur = st[-1]
        cands = []
        for di, dj in ((1, 0), (-1, 0), (0, 1), (0, -1)):
            nb = (cur[0] + di, cur[1] + dj)
            if 0 <= nb[0] < CW and 0 <= nb[1] < CH and nb not in seen:
                cands.append(nb)
        if not cands:
            st.pop()
            continue
        nb = rnd.choice(cands)
        adj[cur].append(nb)
        adj[nb].append(cur)
        seen.add(nb)
        st.append(nb)
    if len(seen) != CW * CH:
        return None
    best = None
    for j0 in range(CH):
        s = (0, j0)
        dist = {s: 0}
        par = {s: None}
        q = deque([s])
        while q:
            cur = q.popleft()
            for nb in adj[cur]:
                if nb not in dist:
                    dist[nb] = dist[cur] + 1
                    par[nb] = cur
                    q.append(nb)
        for j1 in range(CH):
            gcell = (CW - 1, j1)
            if gcell in dist and (best is None or dist[gcell] > best[0]):
                best = (dist[gcell], s, gcell, par)
    if best is None or best[0] < 11:
        return None
    _d, s, gcell, par = best
    cells = [gcell]
    while cells[-1] != s:
        cells.append(par[cells[-1]])
    cells.reverse()
    tiles = set()
    prev = None
    for cc in cells:
        t = (cc[0] * 2, 1 + cc[1] * 2)
        tiles.add(t)
        if prev is not None:
            tiles.add(((t[0] + prev[0]) // 2, (t[1] + prev[1]) // 2))
        prev = t
    ec, er = prev
    if ec < COLS - 1:
        _seg_h(tiles, er, ec, COLS - 1)
    return tiles, [(0, 1 + cells[0][1] * 2)], [(COLS - 1, er)]


def _gen_steps(rnd):
    """家族 3：随机折返——整体向右推进，偶尔回头，路面忽上忽下。"""
    tiles = set()
    r = rnd.randint(2, ROWS - 3)
    r_start = r
    c = 0
    tiles.add((0, r))
    guard = 0
    while c < COLS - 1 and guard < 60:
        guard += 1
        L = rnd.randint(2, 6)
        if c > 8 and rnd.random() < 0.28:
            L = -L
        c2 = max(0, min(COLS - 1, c + L))
        if c2 == c:
            c2 = c + 1
        _seg_h(tiles, r, c, c2)
        c = c2
        if c >= COLS - 1:
            break
        d = -1 if rnd.random() < 0.5 else 1
        h = rnd.randint(1, 3)
        r2 = max(1, min(ROWS - 2, r + d * h))
        if r2 == r:
            r2 = r + 1 if r < ROWS - 2 else r - 1
        _seg_v(tiles, c, r, r2)
        r = r2
    if c < COLS - 1:
        _seg_h(tiles, r, c, COLS - 1)
    return tiles, [(0, r_start)], [(COLS - 1, r)]


def _gen_jag(rnd):
    """家族 3：锯齿搓板——每条走廊每隔几格向上/下错一格再回来，长直段被打碎。"""
    K = 3                              # 固定 3 条（偶数条时最后一段方向会与收尾段重叠）
    step = rnd.choice((3, 4))
    base = 1 + ((ROWS - 2) - (K - 1) * step) // 2
    r0 = max(1, min(ROWS - 2 - (K - 1) * step, base + rnd.randint(-1, 1)))
    lanes = [r0 + i * step for i in range(K)]
    if lanes[-1] > ROWS - 2:
        return None
    xl = rnd.randint(2, 4)
    xr = COLS - rnd.randint(2, 4)
    tiles = set()

    def jag_h(r, c1, c2, away):
        sc = 1 if c2 > c1 else -1
        c = c1
        tiles.add((c, r))
        while c != c2:
            gap = rnd.randint(3, 5)
            done = 0
            while c != c2 and done < gap:
                c += sc
                tiles.add((c, r))
                done += 1
            if c == c2:
                break
            rr = r + away
            if not (1 <= rr <= ROWS - 2) or abs(c2 - c) < 5:
                continue
            tiles.add((c, rr))
            tiles.add((c + sc, rr))
            tiles.add((c + 2 * sc, rr))
            tiles.add((c + 2 * sc, r))
            c = c + 2 * sc

    end_c = 0
    for i in range(K):
        away = 1                          # 锯齿统一朝下，走廊间距 3 就绝不撞邻段
        if i == 0:
            jag_h(lanes[0], 0, xr, away)
            end_c = xr
        elif i % 2:
            _seg_v(tiles, xr, lanes[i - 1], lanes[i])
            jag_h(lanes[i], xr, xl, away)
            end_c = xl
        else:
            _seg_v(tiles, xl, lanes[i - 1], lanes[i])
            jag_h(lanes[i], xl, xr, away)
            end_c = xr
    # 收尾：从当前所在列接到右边框（家）
    _seg_h(tiles, lanes[-1], end_c, COLS - 1)
    return tiles, [(0, lanes[0])], [(COLS - 1, lanes[-1])]


def _gen_split(rnd):
    """家族 4：双起点 Y 汇合——上下两路夹击，在中段并成一条冲家。"""
    tiles = set()
    ra = rnd.randint(1, 3)
    rb = rnd.randint(ROWS - 4, ROWS - 2)
    rm = (ra + rb) // 2
    cj = rnd.randint(11, 17)
    cj2 = rnd.randint(4, max(4, cj - 4))
    _seg_h(tiles, ra, 0, cj)
    _seg_v(tiles, cj, ra, rm)
    _seg_h(tiles, rb, 0, cj2)
    _seg_v(tiles, cj2, rb, rm)
    _seg_h(tiles, rm, cj2, COLS - 1)
    return tiles, [(0, ra), (0, rb)], [(COLS - 1, rm)]


def gen_seed_map(seed):
    """按种子生成一张图：随机挑一种路线家族 + 障碍 + 加成。

    家族有迷宫蜿蜒 / 随机折返 / 双起点汇合 / 经典蛇形四种，形状差别很大。
    生成后用 _path_ok 校验（长度、连通、无平行捷径），不合格就换参数重生成。
    只决定出生点、家、路径、障碍、加成；金币 / 波数 / 区域不受影响。
    """
    rnd = random.Random(int(seed) & 0x7FFFFFFF)
    fams = ('maze', 'maze', 'maze', 'jag', 'jag', 'jag', 'split', 'snake')
    tiles = starts = exits = None
    fam = 'snake'
    for _try in range(60):
        fam = rnd.choice(fams)
        got = {'maze': _gen_maze, 'steps': _gen_steps, 'jag': _gen_jag,
               'snake': _gen_snake, 'split': _gen_split}[fam](rnd)
        if not got:
            continue
        t, s, e = got
        if not _path_ok(t, s, e, single=(fam != 'split')):
            continue
        tiles, starts, exits = t, s, e
        break
    if tiles is None:
        fam = 'snake'
        tiles, starts, exits = _gen_snake(rnd, force=True)
    free = [(c, r) for c in range(COLS) for r in range(ROWS) if (c, r) not in tiles]
    rnd.shuffle(free)
    nb = min(max(0, len(free) - 40), rnd.randint(10, 26))
    block = set(free[:nb])
    rest = free[nb:]
    nboost = min(len(rest), rnd.randint(8, 14))
    boost = set(rest[:nboost])
    return dict(tiles=tiles, starts=starts, exits=exits,
                block=block, boost=boost, family=fam)


def read_level_file(p):
    """读一个关卡 json，返回关卡 dict（读不出来返回 None）。"""
    try:
        with open(p, 'r', encoding='utf-8') as f:
            data = json.load(f)
        if not isinstance(data, dict):
            return None
        tiles = set((int(c), int(r)) for c, r in data.get('tiles', []))
        if not tiles:
            return None
        block = set((int(c), int(r)) for c, r in data.get('block', []))
        boost = set((int(c), int(r)) for c, r in data.get('boost', []))
        starts = [tuple(int(x) for x in s) for s in (data.get('starts') or [])]
        exits = [tuple(int(x) for x in s) for s in (data.get('exits') or [])]
        lv = dict(path=p, file=os.path.basename(p), name=data.get('name') or
                  os.path.basename(p)[:-5], tiles=tiles, block=block, boost=boost,
                  starts=starts, exits=exits)
        if 'money' in data:
            mv = data.get('money')
            lv['money'] = None if mv in (None, '', 'inf', 'INF', '∞') else int(mv)
        else:
            lv['money'] = 250
        if 'waves' in data:
            wv = data.get('waves')
            lv['waves'] = None if wv in (None, '', 'inf', 'INF', '∞') else int(wv)
        else:
            lv['waves'] = TOTAL_WAVES
        return lv
    except Exception:
        return None


def list_levels():
    d = level_dir()
    out = []
    try:
        names = sorted(os.listdir(d))
    except Exception:
        return out
    for fn in names:
        if not fn.lower().endswith('.json'):
            continue
        lv = read_level_file(os.path.join(d, fn))
        if lv:
            out.append(lv)
    return out


def keyboard_on(game, on):
    """开关系统文本输入（打开后 Windows IME 中文输入才生效）"""
    try:
        if on:
            pygame.key.start_text_input()
        else:
            pygame.key.stop_text_input()
    except Exception:
        pass


def save_level(name, tiles, block=None, boost=None, starts=None, exits=None,
               money='d', waves='d', path=None):
    """保存关卡；path 给了就原地覆盖（编辑器打开已有关卡后的「保存」）。
    money / waves 传 None 表示无限（写进 JSON 是 null）。"""
    d = level_dir(write=True)
    if path:
        p = path
    else:
        base = ''.join(ch for ch in name if ch not in '\\/:*?"<>|').strip() or '关卡'
        p = os.path.join(d, base + '.json')
        n = 2
        while os.path.exists(p):
            p = os.path.join(d, '%s_%d.json' % (base, n))
            n += 1
    data = {'name': name, 'tiles': sorted([list(t) for t in tiles])}
    if block:
        data['block'] = sorted([list(t) for t in block])
    if boost:
        data['boost'] = sorted([list(t) for t in boost])
    if starts:
        data['starts'] = sorted([list(t) for t in starts])
    if exits:
        data['exits'] = sorted([list(t) for t in exits])
    if money != 'd':
        data['money'] = None if money is None else int(money)
    if waves != 'd':
        data['waves'] = None if waves in (None, 'inf', 'INF', '∞') else int(waves)
    with open(p, 'w', encoding='utf-8') as f:
        json.dump(data, f, ensure_ascii=False)
    return os.path.basename(p)


def load_font(size, bold=False):
    cands = []
    windir = os.environ.get('WINDIR', r'C:\Windows')
    fdir = os.path.join(windir, 'Fonts')
    if bold:
        cands += [os.path.join(fdir, 'msyhbd.ttc'), os.path.join(fdir, 'msyh.ttc')]
    cands += [os.path.join(fdir, 'msyh.ttc'), os.path.join(fdir, 'simhei.ttf'),
              os.path.join(fdir, 'simsun.ttc')]
    for p in cands:
        if os.path.exists(p):
            try:
                return pygame.font.Font(p, size)
            except Exception:
                pass
    return pygame.font.SysFont(None, size)


# ---------------- 实体 ----------------
class Particle:
    __slots__ = ('x', 'y', 'vx', 'vy', 'life', 'max_life', 'color', 'size')

    def __init__(self, x, y, vx, vy, life, color, size):
        self.x, self.y = x, y
        self.vx, self.vy = vx, vy
        self.life = self.max_life = life
        self.color = color
        self.size = size

    def update(self, dt):
        self.x += self.vx * dt
        self.y += self.vy * dt
        self.vx *= 0.96
        self.vy *= 0.96
        self.life -= dt

    def draw(self, surf):
        a = max(0.0, self.life / self.max_life)
        s = max(1, int(self.size * a))
        c = (min(255, int(self.color[0])), min(255, int(self.color[1])), min(255, int(self.color[2])))
        pygame.draw.circle(surf, c, (int(self.x), int(self.y)), s)


class Enemy:
    def __init__(self, kind, scale, path):
        d = ENEMY_TYPES[kind]
        self.kind = kind
        self.path = path
        self.max_hp = int(d['hp'] * scale)
        self.hp = float(self.max_hp)
        self.base_speed = d['speed']
        self.reward = d['reward']
        self.r = d['r']
        self.color = d['color']
        self.leak = d['leak']
        self.x, self.y = path[0]
        self.wp = 1
        self.dist = 0.0
        self.dead = False
        self.leaked = False
        self.slow_until = -1.0
        self.slow_factor = 1.0
        self.poison_until = -1.0
        self.poison_dps = 0.0
        self.hit_flash = 0.0
        self.last_kind = None      # 最后一击来自哪种塔（成就统计用）
        self.wobble = random.uniform(0, math.tau)
        # 新怪种状态
        self.shield_max = float(self.max_hp) * float(d.get('shield') or 0.0)
        self.shield_hp = self.shield_max
        self.heal_cd = 1.4
        self.split_n = int(d.get('split') or 0)
        # BOSS 技能
        self.stage = 1            # 血量阶段（1/2/3，只有 BOSS 用得到）
        self.abil_cd = random.uniform(5.0, 8.0) if self.kind in ('boss', 'elite', 'greatboss') else 0.0
        self.abil_flash = 0.0

    def update(self, dt, now):
        if self.hit_flash > 0:
            self.hit_flash -= dt
        if now < self.poison_until and not self.dead:
            self.hp -= self.poison_dps * dt
            if self.hp <= 0:
                self.dead = True
                return
        spd = self.base_speed * (self.slow_factor if now < self.slow_until else 1.0)
        remaining = spd * dt
        path = self.path
        wp = self.wp
        n = len(path)
        x, y, dist = self.x, self.y, self.dist
        while remaining > 0 and wp < n:
            tx, ty = path[wp]
            dx, dy = tx - x, ty - y
            if dx * dx + dy * dy <= remaining * remaining:
                d = math.sqrt(dx * dx + dy * dy)
                x, y = tx, ty
                remaining -= d
                dist += d
                wp += 1
            else:
                d = math.sqrt(dx * dx + dy * dy)
                if d < 1e-6:
                    wp += 1
                    continue
                x += dx / d * remaining
                y += dy / d * remaining
                dist += remaining
                remaining = 0
        if wp != self.wp:
            self.wp = wp
        self.x, self.y, self.dist = x, y, dist
        if wp >= n or x - self.r > FIELD_W:
            self.leaked = True

    def take_damage(self, amount):
        if self.shield_hp > 0:
            absorbed = min(self.shield_hp, amount)
            self.shield_hp -= absorbed
            amount -= absorbed
            if amount <= 0:
                self.hit_flash = 0.12
                return
        self.hp -= amount
        self.hit_flash = 0.12
        if self.hp <= 0:
            self.dead = True

    def draw(self, surf, now):
        slowed = now < self.slow_until
        poisoned = now < self.poison_until
        col = self.color
        if self.hit_flash > 0:
            col = (255, 255, 255)
        if slowed:
            col = (min(255, col[0] // 2 + 110), min(255, col[1] // 2 + 140), min(255, col[2] // 2 + 150))
        elif poisoned:
            col = (min(255, col[0] // 2 + 40), min(255, col[1] // 2 + 90), min(255, col[2] // 2 + 30))
        bob = math.sin((now + self.wobble) * 6) * 1.6
        cx, cy = int(self.x), int(self.y + bob)
        spr = enemy_sprite(self.kind, self.r, col)
        surf.blit(spr, (cx - self.r - 3, cy - self.r - 3))
        if self.kind == 'boss':
            pygame.draw.circle(surf, (255, 226, 150), (cx, cy), self.r // 2)
        elif self.kind == 'elite':
            # 精英：外圈尖刺 + 内圈王冠色
            for i in range(10):
                a = math.tau * i / 10 + now * 1.4
                x1 = cx + math.cos(a) * (self.r + 1)
                y1 = cy + math.sin(a) * (self.r + 1)
                x2 = cx + math.cos(a) * (self.r + 7)
                y2 = cy + math.sin(a) * (self.r + 7)
                pygame.draw.line(surf, (255, 214, 90), (x1, y1), (x2, y2), 3)
            pygame.draw.circle(surf, (250, 170, 60), (cx, cy), self.r - 3)
            pygame.draw.circle(surf, (255, 240, 190), (cx, cy), self.r // 2)
        elif self.kind == 'tank':
            pygame.draw.rect(surf, (40, 34, 60), (cx - self.r // 2, cy - self.r // 2,
                                                   self.r, self.r), 2)
        elif self.kind == 'healer':
            # 治疗怪：白十字
            pygame.draw.rect(surf, (255, 255, 255), (cx - 2, cy - self.r + 2, 4, self.r * 2 - 4))
            pygame.draw.rect(surf, (255, 255, 255), (cx - self.r + 2, cy - 2, self.r * 2 - 4, 4))
        elif self.kind == 'splitter':
            pygame.draw.circle(surf, (255, 200, 255), (cx - 3, cy - 2), max(2, self.r // 3))
            pygame.draw.circle(surf, (255, 200, 255), (cx + 4, cy + 3), max(2, self.r // 3))
        elif self.kind == 'flyer':
            # 飞行怪：两侧翅膀
            for sx in (-1, 1):
                pygame.draw.polygon(surf, (230, 255, 170),
                                    [(cx + sx * self.r, cy - 2), (cx + sx * (self.r + 9), cy - 7),
                                     (cx + sx * (self.r + 7), cy + 3)])
        elif self.kind == 'greatboss':
            # 大 BOSS：三重光环 + 旋转尖刺 + 核心
            for i, (rr, wd) in enumerate(((self.r + 4, 2), (self.r + 10, 1))):
                a0 = now * (0.8 + i * 0.6)
                pygame.draw.circle(surf, (255, 120, 90), (cx, cy), rr, wd)
            for i in range(14):
                a = math.tau * i / 14 - now * 1.1
                x1 = cx + math.cos(a) * (self.r + 2)
                y1 = cy + math.sin(a) * (self.r + 2)
                x2 = cx + math.cos(a) * (self.r + 14)
                y2 = cy + math.sin(a) * (self.r + 14)
                pygame.draw.line(surf, (255, 96, 72), (x1, y1), (x2, y2), 3)
            pygame.draw.circle(surf, (120, 20, 26), (cx, cy), self.r - 5)
            pygame.draw.circle(surf, (255, 220, 120), (cx, cy), self.r // 2)
            pygame.draw.circle(surf, (255, 255, 255), (cx, cy), self.r // 5)
        if poisoned:
            pygame.draw.circle(surf, (170, 240, 120), (cx, cy), self.r + 2, 1)
        if self.shield_hp > 0:
            pygame.draw.circle(surf, (150, 210, 255), (cx, cy), self.r + 4, 2)
        # BOSS 阶段：血越少外圈越红（第 2 阶段一圈、第 3 阶段两圈）
        if self.stage >= 2 and self.kind in ('boss', 'elite', 'greatboss'):
            pygame.draw.circle(surf, (255, 140, 96), (cx, cy), self.r + 6, 2)
            if self.stage >= 3:
                pygame.draw.circle(surf, (255, 62, 62), (cx, cy), self.r + 10, 2)
        if self.kind == 'healer':
            pygame.draw.circle(surf, (120, 240, 190), (cx, cy), self.r + 15, 1)
        # 血条
        if self.hp < self.max_hp:
            w = self.r * 2 + 4
            h = 4
            bx = cx - w // 2
            by = cy - self.r - 9
            frac = max(0.0, self.hp / self.max_hp)
            pygame.draw.rect(surf, (28, 22, 22), (bx, by, w, h), border_radius=2)
            c = (110, 220, 130) if frac > 0.5 else (240, 200, 90) if frac > 0.22 else (235, 90, 90)
            pygame.draw.rect(surf, c, (bx, by, int(w * frac), h), border_radius=2)
            if self.kind in ('boss', 'elite', 'greatboss'):
                for k in (1, 2):
                    xk = bx + int(w * k / 3)
                    pygame.draw.line(surf, (16, 16, 20), (xk, by), (xk, by + h - 1))


_SPR_ENEMY = {}
_SPR_TOWER = {}


def enemy_sprite(kind, r, col):
    """预渲染怪物底图（影子 + 身体 + 描边），每帧只 blit 一次，省掉 3 次 draw.circle。"""
    key = (kind, r, col)
    s = _SPR_ENEMY.get(key)
    if s is None:
        w = r * 2 + 6
        s = pygame.Surface((w, w), pygame.SRCALPHA)
        c = r + 3
        pygame.draw.circle(s, (12, 16, 14), (c, c + 2), r + 1)
        pygame.draw.circle(s, col, (c, c), r)
        pygame.draw.circle(s, (0, 0, 0), (c, c), r, 2)
        if len(_SPR_ENEMY) > 400:
            _SPR_ENEMY.clear()
        _SPR_ENEMY[key] = s
    return s


def tower_sprite(color, level):
    """预渲染塔底座 + 等级点，炮管和专精光效还是每帧画。"""
    key = (color, level)
    s = _SPR_TOWER.get(key)
    if s is None:
        s = pygame.Surface((40, 42), pygame.SRCALPHA)
        c = 20
        pygame.draw.circle(s, (16, 20, 18), (c, c + 2), 17)
        pygame.draw.circle(s, (58, 66, 78), (c, c), 16)
        pygame.draw.circle(s, color, (c, c), 12)
        pygame.draw.circle(s, (20, 26, 30), (c, c), 12, 2)
        n = level
        step = 7 if n > 3 else 8
        x0 = c - (n - 1) * step / 2.0
        for i in range(n):
            pygame.draw.circle(s, (250, 214, 110), (int(x0 + i * step), c + 12), 2)
        _SPR_TOWER[key] = s
    return s


class Tower:
    def __init__(self, kind, col, row):
        self.kind = kind
        self.col, self.row = col, row
        self.x = col * TILE + TILE // 2
        self.y = row * TILE + TILE // 2
        d = TOWER_TYPES[kind]
        self.level = 1
        self.invested = d['cost']
        self.cool = 0.0
        self.angle = -90.0
        self.recoil = 0.0
        self.spec = None          # 满级后的专精：'A' / 'B'
        self.tmode = 0            # 攻击优先级：0 最前 / 1 最肉 / 2 最快 / 3 最近
        self.bond = {}            # 羁绊加成（由 Game.rebuild_bonds 填）
        self.bond_names = []
        self.bond_col = None
        self.dmg_dealt = 0.0      # 本局输出统计
        self._apply_stats()

    def cycle_target(self):
        self.tmode = (self.tmode + 1) % len(TMODE_NAMES)
        return TMODE_NAMES[self.tmode]

    def _apply_stats(self):
        d = TOWER_TYPES[self.kind]
        n = self.level - 1
        self.dmg = d['dmg'] * (LVL_MULT ** n)
        self.rng = d['rng'] * (LVL_RNG ** n)
        self.rate = d['rate'] * (LVL_RATE ** n)
        self.splash = d.get('splash', 0)
        self.slow = d.get('slow', 1.0)
        self.slowtime = d.get('slowtime', 0.0)
        self.pierce = d.get('pierce', 0)
        self.poison = d.get('poison', 0.0)
        self.poison_t = d.get('poison_t', 0.0)
        self.chain = d.get('chain', 0)
        self.dtype = d['kind']
        self._rmul = -1.0       # 上次算射程平方时用的范围倍率，变了才重算
        self.rr = self.rng ** 2
        self._cell_list = None  # 索敌用的 80px 网格单元列表（位置固定，可缓存）
        self.color = d['color']
        if self.spec in ('A', 'B'):
            mod = TOWER_SPECS[self.kind][0 if self.spec == 'A' else 1][2]
            if 'dmg' in mod:
                self.dmg *= mod['dmg']
            if 'rate' in mod:
                self.rate *= mod['rate']
            if 'rng' in mod:
                self.rng *= mod['rng']
            if 'splash' in mod:
                self.splash = (self.splash or 0) * mod['splash']
            if 'slow' in mod:
                self.slow = mod['slow']
            if 'slowtime' in mod:
                self.slowtime = mod['slowtime']
            if 'pierce' in mod:
                self.pierce = mod['pierce']
            if 'poison' in mod:
                self.poison *= mod['poison']
            if 'poison_t' in mod:
                self.poison_t *= mod['poison_t']
            if 'chain' in mod:
                self.chain += mod['chain']

    def set_spec(self, tag):
        self.spec = tag
        self._apply_stats()

    def spec_text(self):
        if self.spec not in ('A', 'B'):
            return ''
        return TOWER_SPECS[self.kind][0 if self.spec == 'A' else 1][0]

    def upgrade_cost(self):
        d = TOWER_TYPES[self.kind]
        return int(d['cost'] * 0.85 * (self.level ** 1.9))

    def sell_value(self):
        return int(self.invested * 0.8)

    def can_upgrade(self):
        return self.level < MAX_LEVEL

    def upgrade(self):
        cost = self.upgrade_cost()
        self.level += 1
        self.invested += cost
        self._apply_stats()
        return cost

    def update(self, dt, game):
        if self.recoil > 0:
            self.recoil = max(0.0, self.recoil - dt * 6)
        if self.cool > 0:
            self.cool -= dt
            if self.cool > 0:
                return
        # 倍率每帧只算一次（缓存到 game.mul_*），塔自己缓存算好的射程平方
        rm = getattr(game, 'mul_rng', -1.0)
        if self._rmul != rm:
            self._rmul = rm
            self.rr = (self.rng * rm) ** 2
            self._cell_list = None
        rr = self.rr
        enemies = game.enemies
        target = None
        best = -1.0
        grid = game.enemy_grid
        n_en = len(enemies)
        if n_en == 0:
            self.cool = 0.05          # 场上没怪，别每步都空扫一遍
            return
        sx, sy = self.x, self.y
        tm = self.tmode
        if n_en > 48 and grid:
            cells = self._cell_list
            if cells is None:
                r = int(math.sqrt(rr) // 80) + 1
                gx, gy = int(sx // 80), int(sy // 80)
                cells = tuple((cx, cy) for cx in range(gx - r, gx + r + 1)
                              for cy in range(gy - r, gy + r + 1))
                self._cell_list = cells
            for cell in cells:
                b = grid.get(cell)
                if not b:
                    continue
                for e in b:
                    dx = e.x - sx
                    dy = e.y - sy
                    d2 = dx * dx + dy * dy
                    if d2 > rr:
                        continue
                    if tm == 1:
                        v = e.hp
                    elif tm == 2:
                        v = e.base_speed
                    elif tm == 3:
                        v = -d2
                    else:
                        v = e.dist
                    if v > best:
                        best = v
                        target = e
        else:
            for e in enemies:
                # 只有完全进入画面（中心在内）才会被锁定，避免朝屏幕外开火
                if e.x <= 0 or e.x >= FIELD_W:
                    continue
                dx = e.x - sx
                dy = e.y - sy
                d2 = dx * dx + dy * dy
                if d2 > rr:
                    continue
                if tm == 1:
                    v = e.hp
                elif tm == 2:
                    v = e.base_speed
                elif tm == 3:
                    v = -d2
                else:
                    v = e.dist
                if v > best:
                    best = v
                    target = e
        if target is None:
            self.cool = 0.05          # 空射一次就别每步重扫，省下大量寻敌开销
            return
        self.cool = self.rate / max(0.2, getattr(game, 'mul_rate', 1.0)
                                    * (1.0 + self.bond.get('rate', 0.0)))
        self.recoil = 1.0
        self.angle = math.degrees(math.atan2(target.y - self.y, target.x - self.x))
        p = Projectile(self, target)
        md = getattr(game, 'mul_dmg', None)
        if md is None:
            md = game.dmg_mul(self)
        if (self.col, self.row) in game.boost_tiles:
            md *= 1.2
        p.dmg *= md * (1.0 + self.bond.get('dmg', 0.0))
        game.projectiles.append(p)
        try:
            game.sfx.play(self.dtype)
        except Exception:
            pass

    def draw(self, surf, selected):
        cx, cy = self.x, self.y
        if selected:
            rs = pygame.Surface((int(self.rng * 2) + 2, int(self.rng * 2) + 2), pygame.SRCALPHA)
            pygame.draw.circle(rs, (120, 200, 255, 34), (rs.get_width() // 2, rs.get_height() // 2), int(self.rng))
            pygame.draw.circle(rs, (150, 220, 255, 150), (rs.get_width() // 2, rs.get_height() // 2), int(self.rng), 1)
            surf.blit(rs, (cx - rs.get_width() // 2, cy - rs.get_height() // 2))
        surf.blit(tower_sprite(self.color, self.level), (cx - 20, cy - 20))
        # 羁绊光环（激活了就一圈脉动的彩色细环）
        bc = getattr(self, 'bond_col', None)
        if bc:
            tnow0 = pygame.time.get_ticks() / 1000.0
            br = 19 + int(1.8 + 1.8 * math.sin(tnow0 * 3.0))
            pygame.draw.circle(surf, bc, (cx, cy), br, 1)
        # 炮管
        a = math.radians(self.angle)
        back = self.recoil * 3
        L = 16 - back
        ex = cx + math.cos(a) * L
        ey = cy + math.sin(a) * L
        if self.dtype == 'magic':
            # 魔法塔：环绕符文 + 脉动法球（不画炮管）
            tnow = pygame.time.get_ticks() / 1000.0
            for k in range(3):
                aa = tnow * 2.4 + k * math.tau / 3.0
                ox = cx + math.cos(aa) * 13
                oy = cy + math.sin(aa) * 13 * 0.6
                pygame.draw.circle(surf, (240, 232, 255), (int(ox), int(oy)), 2)
            core = 4 + int(1.2 + 1.2 * math.sin(tnow * 5.0))
            pygame.draw.circle(surf, (252, 248, 255), (cx, cy), core)
            pygame.draw.circle(surf, (120, 84, 220), (cx, cy), core, 1)
        else:
            w = 9 if self.dtype == 'doom' else 7 if self.dtype == 'cannon' else 5
            pygame.draw.line(surf, (28, 34, 40), (cx, cy), (ex, ey), w + 2)
            pygame.draw.line(surf, self.color, (cx, cy), (ex, ey), w)


class Projectile:
    def __init__(self, tower, target):
        self.x, self.y = tower.x, tower.y
        self.tower = tower
        self.target = target
        self.lx, self.ly = target.x, target.y
        self.dmg = tower.dmg
        self.dtype = tower.dtype
        bd = getattr(tower, 'bond', None) or {}
        self.splash = tower.splash * (1.0 + bd.get('splash', 0.0))
        self.slow = max(0.12, tower.slow - bd.get('slow', 0.0))
        self.slowtime = tower.slowtime
        self.pierce = tower.pierce + int(bd.get('pierce', 0))
        self.poison = max(tower.poison, bd.get('poison', 0.0))
        self.poison_t = tower.poison_t if tower.poison_t else (3.0 if self.poison else 0.0)
        self.chain = getattr(tower, 'chain', 0)
        self.speed = {'arrow': 620.0, 'cannon': 330.0, 'frost': 460.0,
                      'pierce': 900.0, 'poison': 520.0, 'doom': 420.0,
                      'magic': 780.0}[self.dtype]
        self.dead = False
        self.angle = 0.0

    def update(self, dt, game):
        if not (self.target.dead or self.target.leaked):
            self.lx, self.ly = self.target.x, self.target.y
        dx, dy = self.lx - self.x, self.ly - self.y
        d = math.hypot(dx, dy)
        if d < 1e-4:
            d = 1e-4
        self.angle = math.degrees(math.atan2(dy, dx))
        step = self.speed * dt
        if d <= step + 6:
            self.x, self.y = self.lx, self.ly
            self.hit(game)
            self.dead = True
            return
        self.x += dx / d * step
        self.y += dy / d * step

    def hit(self, game):
        now = game.time
        if self.dtype in ('cannon', 'doom'):
            r = self.splash
            for e in game.enemies:
                if e.dead or e.leaked:
                    continue
                d = math.hypot(e.x - self.x, e.y - self.y)
                if d <= r + e.r:
                    game.deal(e, self.dmg * (1.0 if d < r * 0.55 else 0.65), self.tower)
                    if self.poison > 0:      # 毒爆羁绊：炮弹带毒
                        e.poison_until = max(e.poison_until, now) + self.poison_t
                        e.poison_dps = max(e.poison_dps, self.poison)
            if self.dtype == 'doom':
                game.burst(self.x, self.y, 30, (255, 120, 150), 260, 0.6, 6)
                game.burst(self.x, self.y, 14, (255, 220, 160), 150, 0.45, 5)
                game.shake = min(11.0, game.shake + 6.0)
            else:
                game.burst(self.x, self.y, 16, (255, 170, 80), 190, 0.45, 4)
                game.shake = min(6.0, game.shake + 2.5)
        elif self.dtype == 'frost':
            if not (self.target.dead or self.target.leaked):
                game.deal(self.target, self.dmg, self.tower)
                self.target.slow_until = now + self.slowtime
                self.target.slow_factor = self.slow
            game.burst(self.x, self.y, 8, (160, 235, 245), 90, 0.3, 3)
        elif self.dtype == 'pierce':
            # 命中后继续沿飞行方向穿透，最多再打穿 pierce-1 个
            hit_list = []
            if not (self.target.dead or self.target.leaked):
                hit_list.append(self.target)
            a = math.radians(self.angle)
            ux, uy = math.cos(a), math.sin(a)
            others = []
            for e in game.enemies:
                if e.dead or e.leaked or e in hit_list:
                    continue
                rx, ry = e.x - self.x, e.y - self.y
                proj = rx * ux + ry * uy
                if proj <= 0 or proj > 190:
                    continue
                off = abs(rx * uy - ry * ux)
                if off <= e.r + 8:
                    others.append((proj, e))
            others.sort(key=lambda t: t[0])
            for _, e in others[:max(0, self.pierce - 1)]:
                hit_list.append(e)
            for i, e in enumerate(hit_list):
                game.deal(e, self.dmg * (1.0 if i == 0 else 0.7), self.tower)
            game.burst(self.x, self.y, 6, (200, 180, 255), 120, 0.25, 2)
        elif self.dtype == 'magic':
            # 链式闪电：打中目标后跳到附近最近的敌人，最多再跳 chain 个，每跳衰减
            dealt = []
            src = (self.x, self.y)
            if not (self.target.dead or self.target.leaked):
                game.deal(self.target, self.dmg, self.tower)
                dealt.append(self.target)
                game.add_zap(self.tower.x, self.tower.y, self.target.x, self.target.y)
                src = (self.target.x, self.target.y)
            mult = 0.75
            for _ in range(int(self.chain)):
                cand = None
                best = 132.0
                for e in game.enemies:
                    if e.dead or e.leaked or any(e is d for d in dealt):
                        continue
                    d = math.hypot(e.x - src[0], e.y - src[1])
                    if d < best:
                        best, cand = d, e
                if cand is None:
                    break
                game.deal(cand, self.dmg * mult, self.tower)
                game.add_zap(src[0], src[1], cand.x, cand.y)
                dealt.append(cand)
                src = (cand.x, cand.y)
                mult *= 0.75
            game.burst(self.x, self.y, 8, (206, 176, 255), 110, 0.3, 3)
        elif self.dtype == 'poison':
            if not (self.target.dead or self.target.leaked):
                game.deal(self.target, self.dmg, self.tower)
                self.target.poison_until = max(self.target.poison_until, now) + self.poison_t
                self.target.poison_dps = max(self.target.poison_dps, self.poison)
            game.burst(self.x, self.y, 7, (160, 230, 110), 80, 0.35, 3)
        else:
            if not (self.target.dead or self.target.leaked):
                game.deal(self.target, self.dmg, self.tower)
            game.burst(self.x, self.y, 3, (255, 236, 170), 80, 0.18, 2)

    def draw(self, surf):
        x, y = int(self.x), int(self.y)
        if self.dtype == 'doom':
            pygame.draw.circle(surf, (255, 140, 170), (x, y), 8)
            pygame.draw.circle(surf, (250, 240, 250), (x, y), 4)
            pygame.draw.circle(surf, (120, 24, 60), (x, y), 8, 1)
        elif self.dtype == 'cannon':
            pygame.draw.circle(surf, (255, 200, 110), (x, y), 5)
            pygame.draw.circle(surf, (120, 60, 20), (x, y), 5, 1)
        elif self.dtype == 'frost':
            a = math.radians(self.angle)
            pts = [(x + math.cos(a) * 6, y + math.sin(a) * 6),
                   (x + math.cos(a + 2.4) * 4, y + math.sin(a + 2.4) * 4),
                   (x + math.cos(a - 2.4) * 4, y + math.sin(a - 2.4) * 4)]
            pygame.draw.polygon(surf, (190, 245, 255), pts)
        elif self.dtype == 'pierce':
            a = math.radians(self.angle)
            dx, dy = math.cos(a), math.sin(a)
            pygame.draw.line(surf, (170, 140, 255), (x - dx * 10, y - dy * 10), (x + dx * 8, y + dy * 8), 3)
            pygame.draw.line(surf, (235, 225, 255), (x - dx * 4, y - dy * 4), (x + dx * 4, y + dy * 4), 1)
        elif self.dtype == 'poison':
            pygame.draw.circle(surf, (150, 225, 100), (x, y), 4)
            pygame.draw.circle(surf, (60, 110, 40), (x, y), 4, 1)
        elif self.dtype == 'magic':
            pygame.draw.circle(surf, (196, 168, 255), (x, y), 5)
            pygame.draw.circle(surf, (255, 250, 255), (x, y), 2)
            pygame.draw.circle(surf, (110, 70, 170), (x, y), 5, 1)
        else:
            a = math.radians(self.angle)
            pygame.draw.line(surf, (255, 240, 180),
                             (x - math.cos(a) * 6, y - math.sin(a) * 6),
                             (x + math.cos(a) * 6, y + math.sin(a) * 6), 3)


# ---------------- 游戏主体 ----------------
class Game:
    def __init__(self, screen):
        self.screen = screen
        self.f1 = load_font(15)
        self.f0 = load_font(13)
        self.f2 = load_font(19)
        self.f3 = load_font(26, bold=True)
        self.f4 = load_font(40, bold=True)
        self.f5 = load_font(68, bold=True)
        self.fs = load_font(12)      # 塔卡：名字 / 价格
        self.fx = load_font(10)      # 塔卡：描述 / 快捷键号
        self.best = load_best()
        self.profile = load_profile()
        self.profile['endless_best'] = self.best
        self.sfx = Sfx()
        self.sfx.mute = bool(self.profile.get('mute'))
        try:
            self.sfx.master = float(self.profile.get('vol', 1.0))
        except Exception:
            self.sfx.master = 1.0
        self.sfx.music_on = bool(self.profile.get('bgm', 1))
        self.mode = 'campaign'
        self.scene = 'menu'
        self.menu_sel = 0
        self.reached = 0
        self.level_name = '默认关卡'
        self.seed_text = ''
        self.seed_value = 1
        self.seed_label = ''
        self.seed_family = ''
        self.seed_used = 0
        self.level_tiles = set(PATH_TILES)
        self.level_wps = list(WAYPOINTS)
        self.level_block = set()
        self.level_boost = set()
        self.level_starts = []
        self.level_exits = []
        self.level_money = 250
        self.level_waves = TOTAL_WAVES
        self.level_routes = [list(WAYPOINTS)]
        self.edit_block = set()
        self.edit_boost = set()
        self.edit_starts = set()
        self.edit_exits = set()
        self.edit_money = 250
        self.edit_waves = TOTAL_WAVES
        self.num_edit = None
        self.num_text = ''
        self.edit_mode = 'path'
        self.vol_drag = False
        self.challenge = 'none'
        self.chal_sel = 0
        self.tree_sel = 0
        self.settle_pts = 0
        self.edit_tiles = default_tiles()
        self.edit_routes = []
        self.editor_recalc()
        self.name_text = ''
        self.name_edit = False
        self.share_code = ''
        self.levels = []
        self.level_scroll = 0
        self.levels_pick = 'play'
        self.edit_src = None
        self.reset()

    def ensure_seed(self, key):
        """读某个模式的种子；没有就抽一个并存档（重启后地图不变）。"""
        try:
            v = int(self.profile.get(key) or 0)
        except Exception:
            v = 0
        if v <= 0:
            v = random.randint(1, 999999)
            self.profile[key] = v
            save_profile(self.profile)
        return v

    def seed_level(self, mode):
        """按模式取种子并生成地图。"""
        if mode == 'seedmap':
            seed = int(getattr(self, 'seed_value', 1) or 1)
            label = getattr(self, 'seed_text', '') or str(seed)
        elif mode == 'daily':
            seed = daily_seed()
            label = '每日 ' + today_str()
        elif mode == 'endless':
            seed = self.ensure_seed('seed_endless')
            label = str(seed)
        elif mode == 'campaign' and getattr(self, 'challenge', 'none') != 'none':
            seed = CHAL_SEED
            label = '挑战'
        else:
            seed = self.ensure_seed('seed_campaign')
            label = str(seed)
        lv = gen_seed_map(seed)
        lv['name'] = '种子地图 %s' % label
        self.seed_used = int(seed)
        self.seed_label = str(label)
        self.seed_family = FAM_NAMES.get(lv.get('family'), '')
        return lv

    def refresh_seed_after_run(self):
        """一局打完换种子：战役/无尽各换各的；挑战固定图、种子模式、每日挑战都不换。"""
        if self.mode == 'campaign' and getattr(self, 'challenge', 'none') != 'none':
            return
        key = {'endless': 'seed_endless', 'campaign': 'seed_campaign'}.get(self.mode)
        if not key:
            return
        self.profile[key] = random.randint(1, 999999)
        save_profile(self.profile)

    def start(self, mode, level=None):
        self.mode = mode
        self.return_scene = 'menu'
        if getattr(self, 'name_edit', False):            self.stop_name_edit()
        if level is not None:
            self.level_name = level.get('name') or '自定义关卡'
            self.level_tiles = set(level['tiles'])
            try:
                mv = level.get('money', 250) if 'money' in level else 250
                self.level_money = None if mv in (None, '', 'inf', 'INF', '∞') \
                    else max(0, int(mv))
            except Exception:
                self.level_money = 250
            if 'waves' in level:
                wv = level.get('waves')
                try:
                    self.level_waves = None if wv in (None, '', 'inf', 'INF', '∞') else max(1, int(wv))
                except Exception:
                    self.level_waves = None
            else:
                self.level_waves = TOTAL_WAVES
            self.level_starts = list(level.get('starts') or [])
            self.level_exits = list(level.get('exits') or [])
            routes = solve_paths(self.level_tiles, self.level_starts, self.level_exits)
            if not routes:
                wps = solve_path(self.level_tiles)
                routes = [wps] if wps else [list(WAYPOINTS)]
            self.level_routes = routes
            self.level_wps = routes[0]
            self.level_block = set(level.get('block') or set())
            self.level_boost = set(level.get('boost') or set())
        elif mode != 'custom':
            lv = self.seed_level(mode)
            self.level_name = lv['name']
            self.level_tiles = set(lv['tiles'])
            self.level_starts = list(lv['starts'])
            self.level_exits = list(lv['exits'])
            self.level_block = set(lv['block'])
            self.level_boost = set(lv['boost'])
            self.level_money = 250
            self.level_waves = None if mode in ('seedmap', 'daily') else TOTAL_WAVES
            routes = solve_paths(self.level_tiles, self.level_starts, self.level_exits)
            if not routes:
                wps = solve_path(self.level_tiles)
                routes = [wps] if wps else [list(WAYPOINTS)]
            self.level_routes = routes
            self.level_wps = routes[0]
        self.scene = 'game'
        try:
            info = self.slot_info()
            self.slot = next((i for i in range(RUN_SLOTS) if not info[i]), 0)
        except Exception:
            self.slot = 0
        self.reset()
        self.between_timer = 8.0 if mode in ('endless', 'daily') else 12.0
        if mode not in ('endless', 'daily'):
            self.region_banner = 2.6

    def to_menu(self):
        if getattr(self, 'name_edit', False):
            self.stop_name_edit()
        rs = getattr(self, 'return_scene', 'menu')
        self.return_scene = 'menu'
        if rs == 'editor':
            self.scene = 'editor'
            return
        if rs == 'levels':
            self.scene = 'levels'
            self.refresh_levels()
            return
        self.scene = 'menu'
        self.reset()

    def rebuild_bonds(self):
        """重算塔羁绊：相邻（行列差 ≤ BOND_RANGE）的指定两种塔互相加成。

        只在塔增删 / 搬家 / 读档后重算一次，每座塔每种羁绊最多吃一份。
        """
        self._bond_dirty = False
        prev = int(getattr(self, 'bond_count', 0) or 0)
        towers = self.towers
        for t in towers:
            t.bond = {}
            t.bond_names = []
            t.bond_col = None
        self.bond_count = 0
        n = len(towers)
        if n < 2:
            return
        for i in range(n):
            a = towers[i]
            for j in range(i + 1, n):
                b = towers[j]
                if abs(a.col - b.col) > BOND_RANGE or abs(a.row - b.row) > BOND_RANGE:
                    continue
                for ak, bk, nm, _tip, mod, col in BONDS:
                    pair = (a.kind == ak and b.kind == bk) or \
                           (a.kind == bk and b.kind == ak)
                    if not pair:
                        continue
                    if nm in a.bond_names or nm in b.bond_names:
                        continue
                    self._add_bond(a, nm, mod, col)
                    self._add_bond(b, nm, mod, col)
                    self.bond_count += 1
        if self.bond_count > prev:
            self.toast('羁绊 %d 组激活（塔身发光）' % self.bond_count, (160, 232, 180))
            self.sfx.play('achv', 0.25)

    def _add_bond(self, t, nm, mod, col):
        b = t.bond
        for k in ('dmg', 'rate', 'splash', 'slow'):
            if mod.get(k):
                b[k] = b.get(k, 0.0) + float(mod[k])
        if mod.get('pierce'):
            b['pierce'] = b.get('pierce', 0) + int(mod['pierce'])
        if mod.get('poison'):
            b['poison'] = max(b.get('poison', 0.0), float(mod['poison']))
        t.bond_names.append(nm)
        if t.bond_col is None:
            t.bond_col = col

    def cycle_tmode(self, t):
        """切换这座塔的攻击优先级（最前/最肉/最快/最近）。"""
        nm = t.cycle_target()
        self.default_tmode = t.tmode
        self.toast('命中优先级：%s（%s）' % (nm, TMODE_TIPS[t.tmode]), TEXT_DIM)
        self.sfx.play('build', 0.04)

    def reset(self):
        self.path_tiles = set(self.level_tiles)
        wps = list(self.level_wps)
        if wps and wps[0][0] < 0:
            wps[0] = (0.0, wps[0][1])
        self.waypoints = wps
        self.routes = [list(r) for r in (getattr(self, 'level_routes', None) or [wps])]
        if not self.routes or not self.routes[0]:
            self.routes = [wps]
        self.relics = {}
        self.mul_rng = 1.0
        self.mul_rate = 1.0
        self.mul_dmg = 1.0
        self.hist = []
        self.choice_open = False
        self.choice_opts = []
        self.choice_kind = 'relic'
        self.choice_timer = 0.0
        self.choice_sel = 0
        self.slot = int(getattr(self, 'slot', 0) or 0)
        self.money = 250 + self.skill_lv('gold') * SKILL_TREE[0][4]
        if self.mode == 'custom':
            lm = getattr(self, 'level_money', 250)
            if lm is None:
                self.money = float('inf')          # 初始金币设成 inf
            else:
                self.money = int(lm) + self.skill_lv('gold') * SKILL_TREE[0][4]
        self.lives = 20 + self.skill_lv('life') * SKILL_TREE[1][4]
        self.boost_tiles = self.make_boost_tiles()
        self.overdrive = 0.0
        self.skill_cd = dict((s[0], 0.0) for s in ACTIVE_SKILLS)
        self.stat_dmg = {}
        self.run_dmg_total = 0.0
        self.move_tower = None
        self.challenge = getattr(self, 'challenge', 'none')
        self.run_leaks = []
        self.wave_index = 0
        self.reached = 1
        self.towers = []
        self._bond_dirty = True
        self.bond_count = 0
        self.enemies = []
        self.projectiles = []
        self.particles = []
        self.zaps = []
        self.spawn_queue = []
        self.spawn_scale = 1.0
        self.wave_time = 0.0
        self.wave_active = False
        self.between_timer = 12.0
        self.time = 0.0
        self.build_type = None
        self.selected = None
        self.state = 'play'
        self.shake = 0.0
        self.toasts = []
        self.paused = False
        self.save_pick = False
        self.save_pick_sel = 0
        self.save_btn_rect = None
        self.help_open = False
        self.speed = 1.0
        self.actual_speed = 1.0
        self.speed_open = False
        self.speed_scroll = 0
        self.speed_btn_rect = None
        self.speed_list_rect = None
        self.speed_popup_rect = None
        self.speed_slider_rect = None
        self.speed_sb_rect = None
        self.speed_up_rect = None
        self.speed_dn_rect = None
        self.speed_rows = 12
        self.speed_item_rects = []
        self.speed_drag = None
        self.flash_hp = 0.0
        self.win_wave = 0
        self._bg = None
        self._bg_key = None
        self._txt_cache = {}
        # 本局统计
        self.run_kills = 0
        self.run_gold = 0
        self.run_towers = 0
        self.run_boss = 0
        self.leaked = 0
        self.combo = 0
        self.best_combo = 0
        self.default_tmode = 0
        # 自动补塔 / 自动升级
        self.auto_build = False
        self.auto_upg = False
        self.auto_wave = False
        self.auto_life = False
        self.auto_skill = False
        self.skill_auto_cd = 0.0
        self.auto_cd = 0.0
        self.life_cd = 0.0
        self.wave_leaked = 0
        self.bought_lives = 0
        self.expand_left = 0
        self.shop_scroll = 0.0
        self.shop_max_scroll = 0.0
        self.shop_view_rect = None
        self._good_key = -1
        self._good_n = 0
        self.skill_rects = {}
        self.spec_a_rect = None
        self.spec_b_rect = None
        self.move_rect = None
        self.settle_rect = None
        self.settle_pts = 0
        self.region = self.region_index()
        self.region_banner = 0.0

    # --- 关卡加成格 ---
    def make_boost_tiles(self):
        """自定义关卡里画了加成格就用它，否则每张图挑 3 个（塔站上去 +20% 伤害）。"""
        custom = set(getattr(self, 'level_boost', set()) or set())
        if custom:
            return custom
        cands = []
        for col in range(COLS):
            for row in range(ROWS):
                if (col, row) in self.path_tiles:
                    continue
                cov = len(self.path_coverage(col, row, 150))
                if cov >= 5:
                    cands.append(((col * 31 + row * 17) % 97, col, row))
        cands.sort()
        out = set()
        for _, col, row in cands:
            if len(out) >= 3:
                break
            if any(abs(col - c) + abs(row - r) < 5 for c, r in out):
                continue
            out.add((col, row))
        return out

    # --- 区域 ---
    def endless_like(self):
        """无尽、种子模式、每日挑战、或无限波的自定义关卡：区域会一直往后生成，不封顶。"""
        return self.mode in ('endless', 'seedmap', 'daily') or (
            self.mode == 'custom' and self.target_waves() is None)

    def region_span(self, idx):
        """第 idx 个区域从第几波开始（1 起），返回 (起始波, 结束波)。"""
        if self.endless_like():
            span = max(1, REGION_WAVES)
            return idx * span + 1, (idx + 1) * span
        start = 1
        for i, r in enumerate(REGIONS):
            span = int(r.get('waves') or REGION_WAVES)
            if i == idx:
                return start, start + span - 1
            start += span
        return start, start

    def region_index(self, wave=None):
        """战役按已清波数依次推进区域；无尽每 REGION_WAVES 波换一个新区域，永不回头。"""
        w = self.wave_index if wave is None else wave
        if self.endless_like():
            return max(0, w // max(1, REGION_WAVES))
        spans = [int(r.get('waves') or REGION_WAVES) for r in REGIONS]
        acc = 0
        for i, span in enumerate(spans):
            acc += span
            if w < acc:
                return i
        return len(spans) - 1

    def region_data(self, idx=None):
        """当前区域配置；无尽深入到第 7 个区域以后会自动生成更暗的配色。"""
        i = self.region if idx is None else idx
        if self.endless_like():
            cache = self.__dict__.setdefault('_region_cache', {})
            r = cache.get(i)
            if r is None:
                r = region_for(i)
                cache[i] = r
            return r
        return REGIONS[min(i, len(REGIONS) - 1)]

    def check_region(self):
        """波次结算后调用：跨区域了就播报、发补给。"""
        idx = self.region_index()
        if idx == self.region:
            return False
        self.region = idx
        st = self.profile.get('stats')
        if isinstance(st, dict):
            st['best_region'] = max(int(st.get('best_region', 0) or 0), idx + 1)
        self.region_banner = 3.0
        r = self.region_data(idx)
        self.toast('进入第 %d 区域 · %s' % (idx + 1, r['name']), r['accent'])
        self.sfx.play('region', 0.6)
        if not self.endless_like():
            gain = 50
            self.money += gain
            self.run_gold += gain
            self.toast('区域补给 +%d 金币' % gain, GOLD)
        return True

    def speed_slider_apply(self, mx):
        """拖动速度滑动条：按横向位置取最近的档位。"""
        r = getattr(self, 'speed_slider_rect', None)
        if not r:
            return
        x0 = r.x + 6
        x1 = r.right - 6
        t = (mx - x0) / float(max(1, x1 - x0))
        t = max(0.0, min(1.0, t))
        i = int(round(t * (len(SPEED_STEPS) - 1)))
        self.speed = SPEED_STEPS[i]

    def speed_scrollbar_apply(self, my):
        """拖动右侧滚动条：换算成列表偏移。"""
        r = getattr(self, 'speed_sb_rect', None)
        if not r:
            return
        rows = getattr(self, 'speed_rows', 9)
        maxs = max(1, len(SPEED_STEPS) - rows)
        th = min(r.h, max(18, int(r.h * rows / float(len(SPEED_STEPS)))))
        t = (my - r.y - th / 2.0) / float(max(1, r.h - th))
        self.speed_scroll = int(round(max(0.0, min(1.0, t)) * maxs))

    def shop_scroll_max(self):
        total_h = len(TOWER_ORDER) * CARD_STEP - (CARD_STEP - CARD_H)
        return max(0, total_h - SHOP_H)

    def scroll_to_card(self, key):
        """让某张塔卡滚到可视区里（数字键选塔时用）。"""
        if key not in TOWER_ORDER:
            return
        i = TOWER_ORDER.index(key)
        top = i * CARD_STEP
        bottom = top + CARD_H
        if bottom > self.shop_scroll + SHOP_H:
            self.shop_scroll = bottom - SHOP_H
        elif top < self.shop_scroll:
            self.shop_scroll = top
        self.shop_scroll = max(0.0, min(self.shop_scroll, self.shop_scroll_max()))

    # --- 买命 ---
    def life_price(self):
        return 3000 + 2000 * self.bought_lives

    def buy_life(self, quiet=False):
        if 'no_life' in self.challenge_mods():
            if not quiet:
                self.toast('本挑战禁用买命', DANGER)
            return False
        p = self.life_price()
        if self.money < p:
            if not quiet:
                self.toast('买命要 %d 金币，不够' % p, DANGER)
            return False
        self.money -= p
        self.lives += 1
        self.bought_lives += 1
        self.toast('买命 +1（-%d）' % p, OK)
        self.sfx.play('upgrade', 0.05)
        return True

    # --- 通用 ---
    def toast(self, text, color=(255, 255, 255)):
        self.toasts.append([text, color, 1.4])
        if len(self.toasts) > 4:
            self.toasts.pop(0)

    def burst(self, x, y, n, color, speed, life, size):
        # 粒子是纯装饰：设置里关掉就一个都不生成；高倍速下也减半
        if not int(self.profile.get('particles', 1) or 0):
            return
        if len(self.particles) > 520:
            return
        if self.speed >= 20:
            n = max(1, n // 2)
        for _ in range(n):
            a = random.uniform(0, math.tau)
            s = random.uniform(speed * 0.3, speed)
            self.particles.append(Particle(x, y, math.cos(a) * s, math.sin(a) * s, life, color, size))

    def add_zap(self, x1, y1, x2, y2):
        """加一条闪电（锯齿线），存在 0.18 秒后消失。"""
        pts = [(x1, y1)]
        seg = 4
        for i in range(1, seg):
            t = i / seg
            mx = x1 + (x2 - x1) * t
            my = y1 + (y2 - y1) * t
            dx, dy = x2 - x1, y2 - y1
            ln = math.hypot(dx, dy) or 1.0
            nx, ny = -dy / ln, dx / ln
            off = random.uniform(-9, 9)
            pts.append((mx + nx * off, my + ny * off))
        pts.append((x2, y2))
        if len(self.zaps) > 40:
            self.zaps.pop(0)
        self.zaps.append([pts, 0.18])

    def tile_under(self, mx, my):
        if not (0 <= mx < FIELD_W and 0 <= my < FIELD_H):
            return None
        return int(mx // TILE), int(my // TILE)

    def tower_at(self, col, row):
        for t in self.towers:
            if t.col == col and t.row == row:
                return t
        return None

    def can_build(self, col, row):
        if not (0 <= col < COLS and 0 <= row < ROWS):
            return False
        if (col, row) in self.path_tiles:
            return False
        if (col, row) in getattr(self, 'level_block', set() or set()):
            return False
        if len(self.towers) >= MAX_TOWERS:
            return False
        return self.tower_at(col, row) is None

    def path_coverage(self, col, row, rng):
        """这个格子上的塔能打到几格路面。"""
        cx = col * TILE + TILE // 2
        cy = row * TILE + TILE // 2
        rr = rng * rng
        out = []
        for pc, pr in self.path_tiles:
            px_ = pc * TILE + TILE // 2
            py_ = pr * TILE + TILE // 2
            if (px_ - cx) ** 2 + (py_ - cy) ** 2 <= rr:
                out.append((pc, pr))
        return out

    def tower_target(self):
        """自动补塔的上限座数：先站住一批好点位，全部满级之前不再铺新的。"""
        return 24 if self.mode != 'endless' else 36

    def good_spot_count(self):
        """地图上覆盖 ≥6 格路面的好点位总数（不看有没有塔，整张图算一次就缓存）。"""
        key = len(self.path_tiles)
        if self._good_key == key:
            return self._good_n
        n = 0
        for col in range(COLS):
            for row in range(ROWS):
                if (col, row) in self.path_tiles:
                    continue
                if len(self.path_coverage(col, row, 152)) >= 6:
                    n += 1
        self._good_key, self._good_n = key, n
        return n

    def auto_cap(self):
        """实际用的塔位上限：目标座数和好点位总数取小（自定义小地图也不会卡住买命）。"""
        cap = min(self.tower_target(), max(6, self.good_spot_count()))
        hard = self.tower_cap_hard()
        return min(cap, hard) if hard else cap

    # 自动补塔的配比（七种塔都用到；毁灭塔只在钱多到没处花时才排进来）
    AUTO_MIX = {'arrow': 2.0, 'cannon': 1.2, 'frost': 1.2, 'pierce': 2.0,
                'poison': 1.2, 'magic': 1.6, 'doom': 0.6}

    def auto_pick_kind(self):
        """按配比挑现在还缺得最多的塔，且必须买得起。"""
        mix = dict(self.AUTO_MIX)
        for k in list(mix):
            if not self.allow_kind(k):
                mix.pop(k)                      # 挑战模式限制塔种
        if not mix:
            return None
        if self.money < 12000:
            mix.pop('doom', None)
        total = len(self.towers) + 1
        have = {}
        for t in self.towers:
            have[t.kind] = have.get(t.kind, 0) + 1
        want_sum = sum(mix.values()) or 1.0
        ranked = []
        for key, w in mix.items():
            if self.bprice(key) > self.money:
                continue
            deficit = w / want_sum * total - have.get(key, 0)
            ranked.append((deficit, -self.bprice(key), key))
        if not ranked:
            return None
        ranked.sort(reverse=True)
        if ranked[0][0] <= 0:
            return None          # 现有配比里这一类已经够多了：别再堆同类，等钱升级
        return ranked[0][2]

    def auto_place(self):
        """自动补塔（质量优先）：七种塔按配比铺，先占满 auto_cap() 座覆盖 ≥6 格路面的好点位，
        然后全升满级；满级之后一轮一轮往外铺（每轮 EXPAND_BATCH 座，铺完先升满）。
        开着自动买命时钱先留给买命。"""
        hard = self.tower_cap_hard()
        if hard and len(self.towers) >= hard:
            return False                          # 挑战模式塔位硬上限（扩张也不能破）
        pick = self.auto_pick_kind()
        if not pick:
            return False
        d = TOWER_TYPES[pick]
        # 血线告急时先给买命留钱，血线健康就放心花（否则活钱永远攒不够，毁灭塔永远出不来）
        if self.auto_life and self.lives <= 10 and \
                self.money - self.bprice(pick) < self.life_price():
            return False
        full = self.all_maxed()
        if full:
            if self.expand_left <= 0:
                self.expand_left = EXPAND_BATCH   # 满级了：开一轮新扩张
        elif self.towers:
            if len(self.towers) >= self.auto_cap() and self.expand_left <= 0:
                return False                      # 到量且扩张额度用完：先升满
        need = 3 if (full or not self.towers) else 6
        best = None
        for col in range(COLS):
            for row in range(ROWS):
                if not self.can_build(col, row):
                    continue
                cov = len(self.path_coverage(col, row, d['rng']))
                if cov < need:
                    continue
                # 挨着已有塔扣分，逼着塔铺开覆盖整条路，而不是挤成一团
                near = 0
                for t in self.towers:
                    if abs(t.col - col) <= 3 and abs(t.row - row) <= 3:
                        near += 1
                score = cov * 10 - near * 7
                if best is None or score > best[0]:
                    best = (score, col, row)
        if best is None:
            return False
        _, col, row = best
        self.money -= self.bprice(pick)
        nt = Tower(pick, col, row)
        nt.tmode = int(getattr(self, 'default_tmode', 0) or 0)
        self.towers.append(nt)
        self._bond_dirty = True
        self.expand_left = max(0, self.expand_left - 1)
        self.run_towers += 1
        self.burst(col * TILE + TILE // 2, row * TILE + TILE // 2, 6, d['color'], 80, 0.3, 3)
        self.sfx.play('build', 0.05)
        if self.run_towers >= 30:
            self.unlock('builder')
        return True

    def auto_upgrade(self):
        """自动升级（质量优先）：按「每金币涨多少输出 × 覆盖面」挑最划算的一座升，
        不再死盯等级最低的贪便宜货。"""
        dmg_bonus = LVL_MULT - 1.0
        best = None
        for t in self.towers:
            if not t.can_upgrade():
                continue
            cost = t.upgrade_cost()
            if self.money < cost + 40:
                continue
            base = TOWER_TYPES[t.kind]
            dps = base['dmg'] / max(0.05, base['rate']) * (LVL_MULT ** (t.level - 1)) \
                / (LVL_RATE ** (t.level - 1))
            gain = dps * dmg_bonus
            if t.kind == 'magic':
                gain *= 1.0 + 0.25 * base.get('chain', 0)
            elif t.kind == 'frost':
                gain *= 1.35          # 减速是团队收益，算得比纯面板输出高一点
            elif t.kind == 'poison':
                gain *= 1.25          # 毒是持续伤害，面板 dps 低估了
            cov = len(self.path_coverage(t.col, t.row, t.rng))
            val = gain / cost * (1.0 + 0.05 * cov)
            if best is None or val > best[0]:
                best = (val, t)
        if best is None:
            return False
        t = best[1]
        self.money -= t.upgrade_cost()
        t.upgrade()
        self.sfx.play('upgrade', 0.05)
        return True

    def auto_spec(self):
        """满级塔自动选专精（按格子奇偶交替 A/B，两种都玩得到）。"""
        for t in self.towers:
            if t.level >= MAX_LEVEL and not t.spec:
                t.set_spec('A' if (t.col + t.row) % 2 == 0 else 'B')
                return True
        return False

    def has_place(self):
        """还有没有值得放塔的空位（射程内能覆盖到路面）。"""
        for col in range(COLS):
            for row in range(ROWS):
                if self.can_build(col, row) and len(self.path_coverage(col, row, 120)) >= 3:
                    return True
        return False

    def all_maxed(self):
        return bool(self.towers) and all(t.level >= MAX_LEVEL for t in self.towers)

    # --- 流程 ---
    def spawn_enemy(self, kind, scale=None, pos=None):
        """生成敌人：飞行怪走直线，其它沿路径。pos 用于分裂怪就地生成。"""
        sc = self.spawn_scale if scale is None else scale
        sc *= float(self.challenge_mods().get('hp', 1.0) or 1.0)
        if kind == 'flyer':
            wy = self.waypoints[0][1] if self.waypoints else FIELD_H / 2
            y = max(28.0, min(FIELD_H - 28.0, wy + random.uniform(-110, 110)))
            e = Enemy(kind, sc, [(0.0, y), (FIELD_W + 40.0, y)])
        else:
            routes = [r for r in (getattr(self, 'routes', None) or []) if r]
            route = random.choice(routes) if routes else self.waypoints
            e = Enemy(kind, sc, route)
        e.base_speed *= (1.0 - 0.08) ** self.relic_n('slow')
        if pos is not None:
            e.x, e.y = pos
        self.enemies.append(e)
        return e

    def boss_stage(self, e):
        """BOSS 血量三阶段：每跨一档就加速、加护盾、技能更密，并且立刻放一次技能。"""
        if e.kind not in ('boss', 'elite', 'greatboss'):
            return
        frac = e.hp / max(1.0, float(e.max_hp))
        st = 3 if frac <= 0.3334 else 2 if frac <= 0.6667 else 1
        if st <= e.stage:
            return
        e.stage = st
        e.base_speed *= 1.14 if st == 2 else 1.28
        e.abil_cd = min(e.abil_cd, 0.3)
        if st >= 2 and e.shield_max <= 0:
            e.shield_max = e.max_hp * (0.15 if st == 2 else 0.22)
            e.shield_hp = e.shield_max
        nm = ENEMY_TYPES[e.kind]['name']
        self.toast('%s 进入第 %d 阶段！' % (nm, st), DANGER)
        self.burst(e.x, e.y, 16 + st * 6, (255, 150, 120), 190, 0.5, 4)
        self.shake = min(6.0, self.shake + 2.5)
        self.sfx.play('lose', 0.5)

    def boss_cast(self, e):
        """BOSS 技能：小 BOSS 从身上放小兵，精英自愈加盾，大 BOSS 召唤援军 + 回血。"""
        if e.dead or e.leaked:
            return
        if e.kind == 'greatboss':
            for _ in range(3):
                self.spawn_enemy('grunt', max(0.6, self.spawn_scale * 0.85))
            e.hp = min(e.max_hp, e.hp + e.max_hp * 0.04)
            self.toast('大 BOSS 召唤援军！', DANGER)
            self.burst(e.x, e.y, 20, (255, 120, 140), 190, 0.5, 4)
        elif e.kind == 'boss':
            for _ in range(2):
                c = Enemy('grunt', max(0.5, self.spawn_scale * 0.7),
                          getattr(e, 'path', self.waypoints))
                c.x, c.y = e.x, e.y
                c.wp = getattr(e, 'wp', 1)
                c.dist = getattr(e, 'dist', 0.0)
                c.base_speed *= 1.1
                self.enemies.append(c)
            self.burst(e.x, e.y, 14, e.color, 150, 0.4, 3)
        else:
            e.hp = min(e.max_hp, e.hp + e.max_hp * 0.10)
            if getattr(e, 'shield_max', 0):
                e.shield_hp = min(e.shield_max, e.shield_hp + e.max_hp * 0.06)
            self.burst(e.x, e.y, 10, (255, 226, 150), 110, 0.35, 3)

    def deal(self, e, amount, tower=None):
        """统一伤害入口：顺手记账，结算面板要用。"""
        if amount <= 0:
            return
        before = e.hp + getattr(e, 'shield_hp', 0.0)
        e.take_damage(amount)
        done = max(0.0, before - (e.hp + getattr(e, 'shield_hp', 0.0)))
        if tower is not None:
            tower.dmg_dealt += done
            key = tower.kind
            e.last_kind = tower.kind
        else:
            key = e.kind
        self.stat_dmg[key] = self.stat_dmg.get(key, 0.0) + done

    def skill_lv(self, key):
        return int((self.profile.get('skill') or {}).get(key, 0) or 0)

    def dmg_mul(self, t=None):
        m = 1.0 + self.skill_lv('dmg') * SKILL_TREE[2][4]
        m *= self.relic_mul('dmg', 0.12)
        if t is not None and (t.col, t.row) in self.boost_tiles:
            m *= 1.2
        return m

    def rate_mul(self, t=None):
        m = 1.0 + self.skill_lv('rate') * SKILL_TREE[3][4]
        m *= self.relic_mul('rate', 0.10)
        if self.overdrive > 0:
            m *= 1.6
        return m

    def rng_mul(self):
        return self.relic_mul('rng', 0.12)

    def skill_cd_max(self, key):
        base = SKILL_BY_KEY[key][2]
        return base * max(0.4, 1.0 - self.skill_lv('cool') * SKILL_TREE[4][4]) \
            / self.relic_mul('cool', 0.15)

    def use_skill(self, key):
        if key not in SKILL_BY_KEY or self.state != 'play':
            return False
        if self.skill_cd.get(key, 0.0) > 0:
            self.toast('%s 冷却中 %.0f 秒' % (SKILL_BY_KEY[key][1], self.skill_cd[key]), DANGER)
            return False
        if key == 'air':
            for e in list(self.enemies):
                if e.dead or e.leaked:
                    continue
                self.deal(e, 140.0, None)
                self.burst(e.x, e.y, 8, (255, 200, 120), 160, 0.4, 4)
            self.shake = min(12.0, self.shake + 8.0)
            self.toast('空袭！全场开火', GOLD)
        elif key == 'freeze':
            for e in self.enemies:
                if e.dead or e.leaked:
                    continue
                e.slow_until = max(e.slow_until, self.time + 6.0)
                e.slow_factor = min(e.slow_factor, 0.35)
            self.toast('冰冻！全场减速 6 秒', (160, 240, 255))
        else:
            self.overdrive = 10.0
            self.toast('超频！全塔攻速 +60%，10 秒', (255, 226, 150))
        self.skill_cd[key] = self.skill_cd_max(key)
        self.sfx.play('achv', 0.1)
        return True

    def auto_skill_cast(self):
        """自动放技能：按局面给三个技能打分，只放最值的那一个，避免一次性全交。"""
        if self.state != 'play':
            return False
        live = [e for e in self.enemies if not e.dead and not e.leaked]
        if not live:
            return False
        n = len(live)
        boss = any(e.kind in ('boss', 'elite', 'greatboss') for e in live)
        urgent = any(e.x > FIELD_W * 0.78 for e in live)
        heavy = sum(1 for e in live if e.hp > e.max_hp * 0.5)
        score = {}
        score['air'] = min(3.0, n / 6.0) + (2.0 if boss else 0.0) + (1.0 if urgent else 0.0)
        score['freeze'] = min(3.0, n / 8.0) + (3.0 if urgent else 0.0) + (2.0 if boss else 0.0)
        score['over'] = (2.0 if n >= 10 else (1.2 if n >= 4 else 0.3)) + \
                        (3.0 if boss else 0.0) + (0.5 if heavy >= 4 else 0.0)
        # 冷却好了才参评
        for k in list(score):
            if self.skill_cd.get(k, 0.0) > 0:
                del score[k]
        if not score:
            return False
        best = max(score, key=score.get)
        if score[best] < 1.2:
            return False
        return self.use_skill(best)

    def interest_rate(self, money):
        """存款利率阶梯：钱越多利率越高（2% / 3% / 4% / 5%），返回 (利率, 单波上限)。"""
        try:
            m = float(money)
        except Exception:
            return 0.02, 400
        if m != m or m < 0:          # nan 兜底
            return 0.02, 400
        if m >= 20000:
            return 0.05, 2000
        if m >= 8000:
            return 0.04, 1200
        if m >= 2000:
            return 0.03, 800
        return 0.02, 400

    def target_waves(self):
        """本局总波数；None = 无限（无尽/种子/每日，或自定义关卡把波数设成 inf）。"""
        if self.mode in ('endless', 'seedmap', 'daily'):
            return None
        if self.mode == 'custom':
            return getattr(self, 'level_waves', TOTAL_WAVES)
        return TOTAL_WAVES

    def wave_data(self, n):
        """取第 n 波的配置；战役/有限波自定义的最后一波是大 BOSS 专列。"""
        tw = self.target_waves()
        return wave_def(n, tw is not None and n >= tw)

    def start_wave(self, manual=False):
        if self.state != 'play' or self.wave_active:
            return
        tw = self.target_waves()
        if tw is not None and self.wave_index >= tw:
            return
        if manual and self.between_timer > 0:
            bonus = int(self.between_timer * 4)
            self.money += bonus
            if bonus > 0:
                self.toast('提前开战 +%d 金币' % bonus, GOLD)
        n = self.wave_index + 1
        d = self.wave_data(n)
        self.reached = n
        self.spawn_queue = list(d['queue'])
        self.spawn_scale = d['scale']
        self.wave_time = 0.0
        self.wave_active = True
        self.wave_leaked = 0
        self.between_timer = 0.0
        if d.get('final'):
            self.toast('大 BOSS 来了！', DANGER)
            self.sfx.play('lose', 1.0)

    def next_wave_or_end(self):
        self.wave_active = False
        n = self.wave_index + 1
        d = self.wave_data(n)
        bonus = int(d['bonus'] * self.relic_mul('gold', 0.20))
        self.money += bonus
        self.run_gold += bonus
        # 波次利息：存款越多利率越高（2% → 5%），上限也跟着抬
        rate, cap = self.interest_rate(self.money)
        interest = 0 if self.money == float('inf') else min(cap, int(self.money * rate))
        if interest > 0:
            self.money += interest
            self.run_gold += interest
        self.toast('第 %d 波清除 +%d 金币%s' % (
            n, bonus, ' · 利息 +%d（存%d%%）' % (interest, int(rate * 100))
            if interest else ''), OK)
        self.wave_index += 1
        self.profile['stats']['waves'] += 1
        self.sfx.play('wave', 0.3)
        self.check_region()
        tw = self.target_waves()
        if tw is not None and self.wave_index >= tw:
            self.state = 'win'
            self.win_wave = tw
            self.sfx.play('win', 1.0)
            self.on_win()
        else:
            bt = self.breath_time()
            if self.mode in ('endless', 'seedmap', 'daily'):
                bt = min(bt, 8.0)
            self.between_timer = bt
            # 每 10 波：遗物三选一；每 5 波：波间事件二选一
            if self.wave_index % 10 == 0:
                self.open_choice('relic')
            elif self.wave_index % 5 == 0:
                self.open_choice('event')
        # 本局曲线数据（金币是 inf 时按 1e9 记，只影响曲线的纵轴压缩）
        self.hist.append((int(self.wave_index), int(self.lives),
                          int(min(self.money, 1e9)), int(self.run_kills)))
        if self.mode == 'endless' and self.wave_index > self.best:
            self.set_best(self.wave_index)
            if self.best >= 30:
                self.unlock('endless30')
        self.check_achv()
        self.commit_stats()
        self.save_run()

    def set_best(self, v):
        self.best = int(v)
        self.profile['endless_best'] = int(v)
        save_profile(self.profile)

    def record_endless(self, wave):
        if wave <= 0:
            return
        top = self.profile.setdefault('endless_top', [])
        top.append(int(wave))
        top.sort(reverse=True)
        del top[5:]
        save_profile(self.profile)

    # --- 成就 / 统计 ---
    def unlock(self, key):
        if key in self.profile['achv']:
            return
        self.profile['achv'].append(key)
        save_profile(self.profile)
        self.toast('成就解锁：%s' % ACHV_NAME.get(key, key), GOLD)
        self.sfx.play('achv', 0.5)

    def check_achv(self):
        st = self.profile['stats']
        if st['kills'] >= 1000:
            self.unlock('kills_1000')
        if st['boss'] >= 10:
            self.unlock('boss10')
        if self.run_gold >= 5000:
            self.unlock('rich')
        if self.run_towers >= 30:
            self.unlock('builder')
        # 波次 / 区域 / 种子 / 羁绊 / 毁灭塔
        best = int(self.best)
        if best >= 100:
            self.unlock('endless100')
        if best >= 200:
            self.unlock('endless200')
        if best >= 500:
            self.unlock('endless500')
        reg = int(st.get('best_region', 0) or 0)
        if reg >= 30:
            self.unlock('region30')
        if reg >= 100:
            self.unlock('region100')
        if int(st.get('seed_best', 0) or 0) >= 50:
            self.unlock('seed50')
        if int(st.get('doom_kills', 0) or 0) >= 5000:
            self.unlock('doom5000')
        if int(getattr(self, 'bond_count', 0) or 0) >= 4:
            self.unlock('bonds4')

    def on_win(self):
        st = self.profile['stats']
        st['games'] += 1
        st['best_towers'] = max(st['best_towers'], self.run_towers)
        if self.mode == 'campaign':
            self.unlock('first_win')
            if self.leaked <= 3:
                st['perfect'] += 1
                self.unlock('perfect')
        elif self.mode == 'custom':
            st['custom_win'] += 1
            self.unlock('author')
        self.commit_stats()
        pts = 3 if self.mode == 'campaign' else 4
        if self.mode == 'custom':
            pts = 2
        self.settle_pts = pts
        self.add_skill_points(pts)
        self.record_result('win')
        self.clear_run()
        self.refresh_seed_after_run()

    # --- 挑战 / 存档 ---
    def choice_best(self):
        """自动模式选最优档：血量低优先急救，其次按局面挑增益。"""
        opts = getattr(self, 'choice_opts', [])
        if not opts:
            return 0
        keys = [o[0] for o in opts]
        if self.lives <= 6 and 'life' in keys:
            return keys.index('life')
        if getattr(self, 'choice_kind', 'relic') == 'event':
            return keys.index('life') if self.lives <= 10 and 'life' in keys else 0
        prefer = ['dmg', 'rate', 'cool', 'gold', 'rng', 'slow', 'disc', 'life']
        for k in prefer:
            if k in keys:
                return keys.index(k)
        return 0

    def record_result(self, result):
        """记录榜：战役/挑战/自定义各自的成绩（无尽另存）。"""
        if self.mode in ('endless', 'seedmap', 'daily'):
            return
        rec = self.profile.setdefault('rec', {})
        if self.mode == 'campaign':
            key = 'campaign' if self.challenge == 'none' else 'chal:' + self.challenge
        else:
            key = 'custom'
        d = rec.get(key) or {}
        d['runs'] = int(d.get('runs', 0)) + 1
        d['best_wave'] = max(int(d.get('best_wave', 0)), int(self.wave_index))
        if result == 'win':
            d['wins'] = int(d.get('wins', 0)) + 1
            if int(self.lives) > int(d.get('best_lives', 0)):
                d['best_lives'] = int(self.lives)
            bt = float(d.get('best_time', 0) or 0)
            if bt <= 0 or self.time < bt:
                d['best_time'] = round(float(self.time), 1)
        rec[key] = d
        save_profile(self.profile)

    def challenge_mods(self):
        for k, _n, _d, mods in CHALLENGES:
            if k == getattr(self, 'challenge', 'none'):
                return mods
        return {}

    # --- 遗物 / 波间事件 ---
    def relic_n(self, key):
        return int((getattr(self, 'relics', {}) or {}).get(key, 0))

    def relic_mul(self, key, per):
        return (1.0 + per) ** self.relic_n(key)

    def bprice(self, key):
        """含遗物「批发契约」折扣的实际造价。"""
        return max(10, int(TOWER_TYPES[key]['cost']
                            * (1.0 - 0.12) ** self.relic_n('disc')))

    def add_relic(self, key):
        self.relics = dict(getattr(self, 'relics', {}) or {})
        self.relics[key] = self.relic_n(key) + 1
        if key == 'life':
            self.lives += 4
            self.toast('遗物：急救包 +4 生命', OK)
        else:
            self.toast('遗物：%s' % RELIC_NAME.get(key, key), GOLD)
        self.sfx.play('achv', 0.3)

    def open_choice(self, kind):
        """开一个抉择面板：relic = 三选一遗物，event = 二选一补给。"""
        if kind == 'relic':
            pool = list(RELICS)
            random.shuffle(pool)
            self.choice_opts = [(k, n, d) for k, n, d in pool[:3]]
            self.choice_title = '遗物三选一 · 第 %d 波奖励' % self.wave_index
        else:
            gain = 60 + self.wave_index * 14
            self.choice_opts = [('gold', '金币雨', '立刻 +%d 金币' % gain),
                                ('life', '补给箱', '立刻 +2 生命')]
            self.choice_title = '波间事件 · 第 %d 波' % self.wave_index
            self.choice_gain = gain
        self.choice_kind = kind
        self.choice_open = True
        self.choice_timer = 0.0
        self.choice_sel = 0
        self.sfx.play('wave', 0.4)

    def pick_choice(self, i):
        if not getattr(self, 'choice_open', False):
            return
        opts = getattr(self, 'choice_opts', [])
        if i < 0 or i >= len(opts):
            return
        key = opts[i][0]
        if getattr(self, 'choice_kind', 'relic') == 'event':
            if key == 'gold':
                g = int(getattr(self, 'choice_gain', 0))
                self.money += g
                self.run_gold += g
                self.toast('+%d 金币' % g, GOLD)
            else:
                self.lives += 2
                self.toast('+2 生命', OK)
            self.sfx.play('build', 0.4)
        else:
            self.add_relic(key)
        self.choice_open = False
        self.between_timer = max(self.between_timer, 1.2)

    def breath_time(self):
        mods = self.challenge_mods()
        return float(mods.get('breath', 12.0)) if 'breath' in mods else 12.0

    def tower_cap_hard(self):
        return int(self.challenge_mods().get('tower_cap', 0) or 0)

    def allow_kind(self, key):
        allow = self.challenge_mods().get('allow')
        return True if not allow else key in allow

    def add_skill_points(self, n):
        if n <= 0:
            return
        self.profile['pts'] = int(self.profile.get('pts', 0) or 0) + n
        save_profile(self.profile)
        self.toast('技能点 +%d（回主菜单的「技能树」点）' % n, GOLD)

    def save_run(self, slot=None, quiet=True):
        """把当前进度存进槽位（默认当前槽），每波结束自动存一次，也能手动存档。"""
        if self.state != 'play':
            return False
        slot = int(self.slot if slot is None else slot)
        if not (0 <= slot < RUN_SLOTS):
            return False
        try:
            self.slot = slot
            os.makedirs(SAVE_DIR, exist_ok=True)
            inf_money = self.money == float('inf')
            data = dict(mode=self.mode, wave=self.wave_index,
                        money=None if inf_money else self.money,
                        lives=self.lives, bought=self.bought_lives,
                        challenge=self.challenge, time=self.time,
                        level_name=self.level_name,
                        seed=getattr(self, 'seed_label', ''),
                        level=[list(t) for t in sorted(self.level_tiles)],
                        starts=[list(t) for t in (getattr(self, 'level_starts', []) or [])],
                        exits=[list(t) for t in (getattr(self, 'level_exits', []) or [])],
                        lmoney=getattr(self, 'level_money', 250),
                        lwaves=getattr(self, 'level_waves', TOTAL_WAVES),
                        block=[list(t) for t in sorted(getattr(self, 'level_block', set()))],
                        boost=[list(t) for t in sorted(getattr(self, 'level_boost', set()))],
                        towers=[[t.kind, t.col, t.row, t.level, t.spec or '', t.tmode]
                                for t in self.towers],
                        relics=dict(getattr(self, 'relics', {}) or {}),
                        hist=[list(h) for h in (getattr(self, 'hist', []) or [])[-120:]],
                        auto=[bool(self.auto_build), bool(self.auto_upg),
                              bool(self.auto_life), bool(self.auto_wave),
                              bool(self.auto_skill)],
                        saved=time.strftime('%m-%d %H:%M'))
            with open(run_path(slot), 'w', encoding='utf-8') as f:
                json.dump(data, f, ensure_ascii=False)
            return True
        except Exception:
            return False

    def slot_info(self):
        """读三个槽位的信息，没存档的返回 None。"""
        out = []
        for i in range(RUN_SLOTS):
            d = None
            for p in (run_path(i), RUN_PATH if i == 0 else None):
                if not p or not os.path.exists(p):
                    continue
                try:
                    with open(p, 'r', encoding='utf-8') as f:
                        d = json.load(f)
                    break
                except Exception:
                    d = None
            if not isinstance(d, dict) or int(d.get('wave', 0) or 0) <= 0:
                out.append(None)
            else:
                out.append(d)
        return out

    def has_run(self):
        return any(s is not None for s in self.slot_info())

    def load_run(self, slot=None):
        if slot is not None:
            self.slot = int(slot)
        d = None
        for p in (run_path(getattr(self, 'slot', 0)),
                  RUN_PATH if getattr(self, 'slot', 0) == 0 else None):
            if not p or not os.path.exists(p):
                continue
            try:
                with open(p, 'r', encoding='utf-8') as f:
                    d = json.load(f)
                break
            except Exception:
                d = None
        if not isinstance(d, dict):
            return False
        self.mode = str(d.get('mode') or 'campaign')
        self.challenge = str(d.get('challenge') or 'none')
        # 每日挑战的存档只在当天有效，跨天作废
        if self.mode == 'daily' and str(d.get('seed') or '') != '每日 ' + today_str():
            try:
                os.remove(run_path(getattr(self, 'slot', 0)))
            except Exception:
                pass
            return False
        self.level_name = str(d.get('level_name') or '默认关卡')
        self.seed_label = str(d.get('seed') or '')
        lv = d.get('level')
        if isinstance(lv, list) and lv:
            self.level_tiles = set(tuple(t) for t in lv if isinstance(t, list) and len(t) == 2)
            try:
                mv = d.get('lmoney', 250)
                self.level_money = None if mv in (None, '', 'inf', 'INF', '∞') \
                    else max(0, int(mv))
            except Exception:
                self.level_money = 250
            wv = d.get('lwaves', TOTAL_WAVES)
            try:
                self.level_waves = None if wv in (None, '', 'inf', 'INF', '∞') else max(1, int(wv))
            except Exception:
                self.level_waves = TOTAL_WAVES
            self.level_starts = [tuple(int(x) for x in s) for s in (d.get('starts') or [])]
            self.level_exits = [tuple(int(x) for x in s) for s in (d.get('exits') or [])]
            routes = solve_paths(self.level_tiles, self.level_starts, self.level_exits)
            if not routes:
                wps = solve_path(self.level_tiles)
                routes = [wps] if wps else [list(WAYPOINTS)]
            self.level_routes = routes
            self.level_wps = routes[0]
        else:
            self.level_tiles = set(PATH_TILES)
            self.level_money = 250
            self.level_waves = TOTAL_WAVES
            self.level_starts = []
            self.level_exits = []
            self.level_routes = [list(WAYPOINTS)]
            self.level_wps = list(WAYPOINTS)
        self.level_block = set(tuple(t) for t in (d.get('block') or [])
                               if isinstance(t, list) and len(t) == 2)
        self.level_boost = set(tuple(t) for t in (d.get('boost') or [])
                               if isinstance(t, list) and len(t) == 2)
        self.scene = 'game'
        self.reset()
        self.wave_index = int(d.get('wave', 0) or 0)
        mv = d.get('money', 250)
        self.money = float('inf') if mv is None else int(mv or 0)
        self.lives = int(d.get('lives', 20) or 20)
        self.bought_lives = int(d.get('bought', 0) or 0)
        self.time = float(d.get('time', 0) or 0)
        for row in (d.get('towers') or []):
            try:
                kind, col, r, lvl, spec = row[:5]
                t = Tower(str(kind), int(col), int(r))
                for _ in range(int(lvl) - 1):
                    t.upgrade()
                if spec in ('A', 'B'):
                    t.set_spec(spec)
                if len(row) > 5:
                    t.tmode = int(row[5] or 0) % len(TMODE_NAMES)
                self.towers.append(t)
            except Exception:
                continue
        auto = d.get('auto') or [False, False, False, False, False]
        try:
            vals = [bool(x) for x in auto]
            while len(vals) < 5:
                vals.append(False)
            self.auto_build, self.auto_upg, self.auto_life, self.auto_wave, \
                self.auto_skill = vals[:5]
        except Exception:
            pass
        self.relics = dict((str(k), int(v)) for k, v in (d.get('relics') or {}).items())
        self.hist = [tuple(h) for h in (d.get('hist') or []) if isinstance(h, list)]
        self.state = 'play'
        self.between_timer = 6.0
        self.region = self.region_index()
        self.commit_stats()
        return True

    def resume_run(self, slot=None):
        if self.load_run(slot):
            self.toast('继续上一局 · 第 %d 波' % (self.wave_index + 1), OK)
        else:
            self.toast('没有可继续的存档', DANGER)

    def clear_run(self):
        for i in range(RUN_SLOTS):
            p = run_path(i)
            try:
                if os.path.exists(p):
                    os.remove(p)
                if i == 0 and os.path.exists(RUN_PATH):
                    os.remove(RUN_PATH)
            except Exception:
                pass

    def commit_stats(self):
        save_profile(self.profile)

    # --- 更新 ---
    def update(self, dt):
        if self.scene != 'game':
            return
        if self.state != 'play' or self.paused:
            return
        # 遗物 / 事件抉择：暂时冻住局面，自动模式下自动选
        if getattr(self, 'choice_open', False):
            self.choice_timer += dt
            if self.auto_build and self.auto_wave and self.choice_timer > 0.8:
                self.pick_choice(self.choice_best())
            return
        self.time += dt
        self.sfx.speed = max(1.0, self.speed)   # 倍速越高，音效自动限流降噪
        # 全塔倍率每步算一次，塔只管乘（原来每座塔每次开火都重算一遍，很吃 CPU）
        self.mul_rng = self.relic_mul('rng', 0.12)
        self.mul_rate = ((1.0 + self.skill_lv('rate') * SKILL_TREE[3][4])
                         * self.relic_mul('rate', 0.10)
                         * (1.6 if self.overdrive > 0 else 1.0))
        self.mul_dmg = ((1.0 + self.skill_lv('dmg') * SKILL_TREE[2][4])
                        * self.relic_mul('dmg', 0.12))
        if getattr(self, '_bond_dirty', True):
            self.rebuild_bonds()
        if self.region_banner > 0:
            self.region_banner = max(0.0, self.region_banner - dt)
        if self.shake > 0:
            self.shake = max(0.0, self.shake - dt * 14)

        # 波次生成
        if self.wave_active:
            self.wave_time += dt
            while self.spawn_queue and self.spawn_queue[0][0] <= self.wave_time:
                _, kind = self.spawn_queue.pop(0)
                self.spawn_enemy(kind)
            if not self.spawn_queue and not self.enemies:
                self.next_wave_or_end()
        else:
            tw = self.target_waves()
            if tw is None or self.wave_index < tw:
                self.between_timer -= dt
                if self.between_timer <= 0:
                    self.start_wave()

        # 敌我技能计时
        if self.overdrive > 0:
            self.overdrive = max(0.0, self.overdrive - dt)
        for k in self.skill_cd:
            if self.skill_cd[k] > 0:
                self.skill_cd[k] = max(0.0, self.skill_cd[k] - dt)

        # 敌人
        en = self.enemies
        for i in range(len(en)):
            e = en[i]
            e.update(dt, self.time)
            # BOSS 血量阶段
            if not e.dead and not e.leaked:
                self.boss_stage(e)
            # BOSS 技能
            if e.abil_cd > 0 and not e.dead and not e.leaked and \
                    e.kind in ('boss', 'elite', 'greatboss'):
                e.abil_cd -= dt
                if e.abil_cd <= 0:
                    e.abil_cd = random.uniform(6.5, 9.5) / (1.0 + 0.35 * (e.stage - 1))
                    self.boss_cast(e)
            # 治疗怪：周期性给周围回血
            if e.kind == 'healer' and not e.dead and not e.leaked:
                e.heal_cd -= dt
                if e.heal_cd <= 0:
                    e.heal_cd = 1.6
                    for o in self.enemies:
                        if o is e or o.dead or o.leaked:
                            continue
                        if abs(o.x - e.x) <= 100 and abs(o.y - e.y) <= 100:
                            o.hp = min(o.max_hp, o.hp + o.max_hp * 0.06)
                    self.burst(e.x, e.y, 4, (120, 240, 190), 60, 0.3, 2)
            if e.leaked and not e.dead:
                self.lives -= e.leak
                self.combo = 0            # 漏怪打断连杀，赏金清零
                self.leaked += e.leak
                self.wave_leaked += e.leak
                self.run_leaks.append([e.kind, self.wave_index + 1])
                self.flash_hp = 0.5
                self.burst(e.x, e.y, 10, (220, 80, 80), 120, 0.4, 3)
                self.sfx.play('leak', 0.15)
        alive = []
        new_children = []
        for e in self.enemies:
            if e.leaked:
                continue
            if e.dead:
                # 连杀赏金：不漏怪就一路涨，最高 +50% 收益；一漏怪清零
                self.combo += 1
                if self.combo > self.best_combo:
                    self.best_combo = self.combo
                bonus = int(e.reward * min(0.5, self.combo * 0.01))
                self.money += e.reward + bonus
                self.run_gold += e.reward + bonus
                self.run_kills += 1
                # 分裂怪：死亡时炸成两只小兵
                if e.split_n > 0:
                    for _ in range(e.split_n):
                        c = Enemy('grunt', max(0.5, self.spawn_scale * 0.55), self.waypoints)
                        c.x = e.x + random.uniform(-12, 12)
                        c.y = e.y
                        c.base_speed *= 1.15
                        new_children.append(c)
                st = self.profile['stats']
                st['kills'] += 1
                if e.last_kind == 'doom':
                    st['doom_kills'] = int(st.get('doom_kills', 0)) + 1
                if e.kind in ('boss', 'elite', 'greatboss'):
                    st['boss'] += 1
                    self.run_boss += 1
                self.burst(e.x, e.y, 10, e.color, 150, 0.35, 3)
                self.check_achv()
                continue
            alive.append(e)
        self.enemies = alive + new_children

        if self.lives <= 0:
            self.lives = 0
            self.state = 'lose'
            self.sfx.play('lose', 2.0)
            if self.mode == 'endless' and self.wave_index > self.best:
                self.set_best(self.wave_index)
            if self.mode == 'endless':
                self.record_endless(self.wave_index)
            if self.mode == 'seedmap':
                rec = self.profile.setdefault('rec', {})
                d = rec.get('seed') or {}
                old_best = int(d.get('best_wave', 0))
                d['runs'] = int(d.get('runs', 0)) + 1
                d['best_wave'] = max(old_best, int(self.wave_index))
                if int(self.wave_index) >= old_best:
                    d['seed'] = self.seed_label
                rec['seed'] = d
                st = self.profile['stats']
                st['seed_best'] = max(int(st.get('seed_best', 0) or 0), int(self.wave_index))
            if self.mode == 'daily':
                rec = self.profile.setdefault('rec', {})
                d = rec.get('daily') or {}
                if str(d.get('date') or '') != today_str():
                    d = {'date': today_str(), 'best': 0, 'runs': 0}
                d['runs'] = int(d.get('runs', 0)) + 1
                d['best'] = max(int(d.get('best', 0) or 0), int(self.wave_index))
                rec['daily'] = d
            self.commit_stats()
            pts = max(1, min(6, self.wave_index // 10))
            self.settle_pts = pts
            self.add_skill_points(pts)
            self.record_result('lose')
            self.clear_run()
            self.refresh_seed_after_run()

        # 自动下一波：上一波零漏怪、血线健康才抢开（漏了就吃满倒计时回血补塔）
        if self.auto_wave and not self.wave_active and self.state == 'play':
            if self.wave_leaked == 0 and self.lives >= 8:
                self.start_wave()

        # 自动放技能（独立节流，不跟建塔抢节奏）
        if self.auto_skill:
            self.skill_auto_cd -= dt
            if self.skill_auto_cd <= 0:
                self.skill_auto_cd = 0.35
                self.auto_skill_cast()
        else:
            self.skill_auto_cd = 0.0

        # 自动补塔 / 自动升级（节流，每轮最多连做 4 件事，快进时也跟得上）
        if self.auto_build or self.auto_upg or self.auto_life:
            self.auto_cd -= dt
            if self.auto_cd <= 0:
                self.auto_cd = 0.3
                for _ in range(4):
                    did = False
                    if self.auto_upg and self.auto_upgrade():
                        did = True
                    if self.auto_upg and self.auto_spec():
                        did = True
                    if self.auto_build and self.auto_place():
                        did = True
                    if not did:
                        break
        else:
            self.auto_cd = 0.0
        # 自动买命：血快要没了先救急；否则等塔全满级、没地方放再囤命
        if self.auto_life:
            self.life_cd -= dt
            if self.life_cd <= 0:
                urgent = self.lives <= 4 and self.money >= self.life_price()
                idle_full = self.all_maxed() and (len(self.towers) >= self.auto_cap()
                                                  or not self.has_place())
                if urgent or idle_full:
                    if self.buy_life(quiet=True):
                        self.life_cd = 1.0
                    else:
                        self.life_cd = 2.0
                else:
                    self.life_cd = 0.3

        # 索敌加速：每帧按 80px 网格把活着的敌人分桶，塔只查自己附近的桶
        grid = {}
        for e in self.enemies:
            if e.dead or e.leaked or e.x <= 0 or e.x >= FIELD_W:
                continue
            grid.setdefault((int(e.x // 80), int(e.y // 80)), []).append(e)
        self.enemy_grid = grid

        for t in self.towers:
            t.update(dt, self)
        for p in self.projectiles:
            p.update(dt, self)
        self.projectiles = [p for p in self.projectiles if not p.dead]
        for p in self.particles:
            p.update(dt)
        self.particles = [p for p in self.particles if p.life > 0]
        if self.zaps:
            for z in self.zaps:
                z[1] -= dt
            self.zaps = [z for z in self.zaps if z[1] > 0]
        if self.flash_hp > 0:
            self.flash_hp -= dt

    # --- 绘制 ---

    def tsurf(self, txt, font, color):
        """带缓存的文字渲染：每帧几百次 render 是主要开销之一。"""
        key = (id(font), txt, color)
        s = self._txt_cache.get(key)
        if s is None:
            s = font.render(txt, True, color)
            if len(self._txt_cache) > 800:
                self._txt_cache.clear()
            self._txt_cache[key] = s
        return s

    def field_bg(self):
        """草地 + 路面 + 描边 + 地表装饰的静态底图，换区域或换图才重建。"""
        key = (len(self.path_tiles), sum(c * 13 + r * 7 for c, r in self.path_tiles),
               self.region)
        if self._bg is not None and self._bg_key == key:
            return self._bg
        reg = self.region_data()
        grass_a, grass_b = reg['grass']
        path_a, path_b = reg['path']
        edge = reg['edge']
        bg = pygame.Surface((FIELD_W, FIELD_H))
        for col in range(COLS):
            for row in range(ROWS):
                c = grass_a if (col + row) % 2 == 0 else grass_b
                if (col, row) in self.path_tiles:
                    c = path_a if (col + row) % 2 == 0 else path_b
                pygame.draw.rect(bg, c, (col * TILE, row * TILE, TILE, TILE))
        # 地表装饰（只铺在草地上，按区域换样式）
        style = reg['deco']
        dk, lt = reg['deco_col']
        prob = dict(bush=0.18, rock=0.13, ice=0.10, reed=0.12, dune=0.11, lava=0.12).get(style, 0.12)
        rnd = random.Random(7001 + self.region * 131 + key[1] % 9973)
        for col in range(COLS):
            for row in range(ROWS):
                if (col, row) in self.path_tiles or rnd.random() > prob:
                    continue
                cx = col * TILE + TILE // 2 + rnd.randint(-7, 7)
                cy = row * TILE + TILE // 2 + rnd.randint(-7, 7)
                if style == 'bush':
                    for _ in range(3):
                        pygame.draw.circle(bg, dk, (cx + rnd.randint(-7, 7),
                                                    cy + rnd.randint(-5, 5)),
                                           rnd.randint(5, 8))
                    pygame.draw.circle(bg, lt, (cx - 1, cy - 2), 3)
                elif style == 'rock':
                    w = rnd.randint(8, 14)
                    h = rnd.randint(6, 10)
                    pts = [(cx - w, cy + h // 2), (cx - w // 2, cy - h // 2),
                           (cx + w // 3, cy - h), (cx + w, cy + h // 4),
                           (cx + w // 2, cy + h)]
                    pygame.draw.polygon(bg, dk, pts)
                    pygame.draw.polygon(bg, lt, pts, 1)
                elif style == 'ice':
                    w = rnd.randint(6, 10)
                    pts = [(cx, cy - w), (cx + w, cy), (cx, cy + w), (cx - w, cy)]
                    pygame.draw.polygon(bg, dk, pts)
                    pygame.draw.line(bg, lt, (cx - 2, cy - 1), (cx + 1, cy + 2), 1)
                elif style == 'reed':
                    # 水洼 + 一丛芦苇
                    pygame.draw.ellipse(bg, dk, (cx - 13, cy + 1, 26, 9))
                    base = cy + 5
                    for k in range(3):
                        sx = cx - 4 + k * 4 + rnd.randint(-1, 1)
                        hgt = rnd.randint(9, 15)
                        pygame.draw.line(bg, lt, (sx, base), (sx + (k - 1), base - hgt), 1)
                elif style == 'dune':
                    # 碎石 + 一丛干草
                    for _ in range(2):
                        px2 = cx + rnd.randint(-10, 10)
                        py2 = cy + rnd.randint(-5, 7)
                        pygame.draw.ellipse(bg, dk, (px2 - 4, py2 - 2, 9, 5))
                        pygame.draw.ellipse(bg, lt, (px2 - 2, py2 - 1, 4, 2))
                    base = cy + 6
                    for k in range(3):
                        sx = cx - 2 + k * 3
                        pygame.draw.line(bg, dk, (sx, base), (sx + (k - 1) * 2, base - rnd.randint(5, 9)), 1)
                else:  # lava
                    pts = [(cx - 9, cy + 4), (cx - 3, cy - 1), (cx + 2, cy + 3),
                           (cx + 8, cy - 4)]
                    pygame.draw.lines(bg, dk, False, pts, 3)
                    pygame.draw.lines(bg, lt, False, pts, 1)
                    pygame.draw.circle(bg, lt, (cx + 6, cy + 5), 2)
        for (col, row) in self.path_tiles:
            for dc, dr in ((1, 0), (-1, 0), (0, 1), (0, -1)):
                if (col + dc, row + dr) not in self.path_tiles:
                    x, y = col * TILE, row * TILE
                    if dc == 1:
                        pygame.draw.line(bg, edge, (x + TILE - 1, y), (x + TILE - 1, y + TILE), 2)
                    elif dc == -1:
                        pygame.draw.line(bg, edge, (x, y), (x, y + TILE), 2)
                    elif dr == 1:
                        pygame.draw.line(bg, edge, (x, y + TILE - 1), (x + TILE, y + TILE - 1), 2)
                    else:
                        pygame.draw.line(bg, edge, (x, y), (x + TILE, y), 2)
        # 起点/终点标记
        sy = self.waypoints[0][1]
        ey = self.waypoints[-1][1]
        pygame.draw.circle(bg, (90, 200, 120), (8, sy), 9, 2)
        pygame.draw.circle(bg, (230, 90, 90), (FIELD_W - 10, ey), 11, 2)
        self._bg, self._bg_key = bg, key
        return bg

    def draw_field(self):
        s = self.screen
        s.blit(self.field_bg(), (0, 0))

        # 加成格（站上去 +20% 伤害）
        for (bc, br) in self.boost_tiles:
            bx, by = bc * TILE, br * TILE
            ov = pygame.Surface((TILE, TILE), pygame.SRCALPHA)
            ov.fill((255, 210, 90, 26))
            s.blit(ov, (bx, by))
            pygame.draw.rect(s, (196, 160, 70), (bx + 1, by + 1, TILE - 2, TILE - 2), 1)
            cx2, cy2 = bx + TILE // 2, by + TILE // 2
            pygame.draw.circle(s, (250, 220, 120), (cx2, cy2), 4, 1)
            pygame.draw.line(s, (250, 220, 120), (cx2, cy2 - 7), (cx2, cy2 - 4), 1)
            pygame.draw.line(s, (250, 220, 120), (cx2, cy2 + 4), (cx2, cy2 + 7), 1)

        # 悬停预览
        mx, my = pygame.mouse.get_pos()
        tile = self.tile_under(mx, my)
        if tile and self.build_type:
            col, row = tile
            okc = self.can_build(col, row) and self.money >= self.bprice(self.build_type)
            rect = pygame.Rect(col * TILE, row * TILE, TILE, TILE)
            ov = pygame.Surface((TILE, TILE), pygame.SRCALPHA)
            ov.fill((90, 220, 130, 70) if okc else (230, 90, 90, 70))
            s.blit(ov, rect.topleft)
            pygame.draw.rect(s, (120, 240, 160) if okc else (240, 110, 110), rect, 2)
            d = TOWER_TYPES[self.build_type]
            rng = d['rng']
            rs = pygame.Surface((rng * 2, rng * 2), pygame.SRCALPHA)
            pygame.draw.circle(rs, (150, 220, 255, 160), (rng, rng), rng, 1)
            s.blit(rs, (rect.centerx - rng, rect.centery - rng))

        for t in self.towers:
            t.draw(s, t is self.selected)
        for p in self.projectiles:
            p.draw(s)
        for e in self.enemies:
            e.draw(s, self.time)
        for pts, life in self.zaps:
            pygame.draw.lines(s, (128, 96, 240), False, pts, 4)
            pygame.draw.lines(s, (236, 226, 255), False, pts, 2)
        for p in self.particles:
            p.draw(s)

    def draw_panel(self):
        s = self.screen
        px = FIELD_W
        pygame.draw.rect(s, PANEL_BG, (px, 0, PANEL_W, WIN_H))
        pygame.draw.line(s, PANEL_LINE, (px, 0), (px, WIN_H), 2)

        def text(txt, x, y, font=None, color=TEXT, center=False):
            f = font or self.f1
            surf = self.tsurf(txt, f, color)
            if center:
                s.blit(surf, (x - surf.get_width() // 2, y))
            else:
                s.blit(surf, (x, y))
            return surf.get_width()

        text('塔 防', px + 20, 14, self.f3)
        sub = 'TOWER DEFENSE'
        text(sub, px + 20, 48, self.f1, TEXT_DIM)
        # 模式徽标
        badge, bcol = {'campaign': ('战役', (110, 190, 255)),
                       'endless': ('无尽', (255, 170, 90)),
                       'seedmap': ('种子', (140, 236, 190)),
                       'daily': ('每日', (255, 214, 120)),
                       'custom': ('自定义', (186, 156, 255))}.get(self.mode, (self.mode, TEXT))
        bs = self.f1.render(badge, True, bcol)
        br = pygame.Rect(px + PANEL_W - 22 - bs.get_width() - 16, 18, bs.get_width() + 16, 24)
        pygame.draw.rect(s, (44, 52, 62), br, border_radius=12)
        pygame.draw.rect(s, bcol, br, 1, border_radius=12)
        s.blit(bs, (br.x + 8, br.y + 4))
        if self.mode == 'endless':
            btxt = '最佳 %d 波' % self.best if self.best > 0 else '最佳 —'
            bs2 = self.f1.render(btxt, True, TEXT_DIM)
            s.blit(bs2, (px + PANEL_W - 14 - bs2.get_width(), 50))
        elif self.mode == 'seedmap':
            btxt = '种子 %s · %s' % (getattr(self, 'seed_label', '') or '—',
                                    getattr(self, 'seed_family', '') or '随机')
            bs2 = self.f1.render(btxt, True, TEXT_DIM)
            s.blit(bs2, (px + PANEL_W - 14 - bs2.get_width(), 50))
        elif self.mode == 'daily':
            dd = (self.profile.get('rec') or {}).get('daily') or {}
            btxt = '今日最佳 %d 波' % int(dd.get('best', 0) or 0) \
                if str(dd.get('date') or '') == today_str() else today_str()
            bs2 = self.f1.render(btxt, True, TEXT_DIM)
            s.blit(bs2, (px + PANEL_W - 14 - bs2.get_width(), 50))

        # 数值
        y = 78
        pygame.draw.rect(s, PANEL_BG2, (px + 14, y, PANEL_W - 28, 56), border_radius=8)
        text('金币', px + 26, y + 6, self.f1, TEXT_DIM)
        text('∞' if self.money == float('inf') else str(int(self.money)),
             px + 26, y + 24, self.f2, GOLD)
        hpcol = DANGER if self.flash_hp > 0 else TEXT
        text('生命', px + 128, y + 6, self.f1, TEXT_DIM)
        text(str(self.lives), px + 128, y + 24, self.f2, hpcol)
        text('波次', px + 196, y + 6, self.f1, TEXT_DIM)
        cur = self.wave_index + 1
        tw = self.target_waves()
        if tw is None:
            wv = '%d/∞' % cur
        else:
            wv = '%d/%d' % (min(cur, tw), tw)
        text(wv, px + 196, y + 24, self.f2)

        # 全自动 + 自动补塔 / 自动升级 / 自动技能 / 自动买命开关
        bx = px + 14
        bw = 43
        self.all_auto_rect = pygame.Rect(bx, 138, bw, 22)
        self.auto_build_rect = pygame.Rect(bx + 47, 138, bw, 22)
        self.auto_upg_rect = pygame.Rect(bx + 94, 138, bw, 22)
        self.auto_skill_rect = pygame.Rect(bx + 141, 138, bw, 22)
        self.auto_life_rect = pygame.Rect(bx + 188, 138, bw, 22)
        all_on = (self.auto_build and self.auto_upg and self.auto_life
                  and self.auto_wave and self.auto_skill)
        pygame.draw.rect(s, (70, 96, 140) if all_on else (48, 54, 68),
                         self.all_auto_rect, border_radius=11)
        pygame.draw.rect(s, (150, 196, 255) if all_on else (86, 94, 108),
                         self.all_auto_rect, 1, border_radius=11)
        text('全自动', self.all_auto_rect.centerx, 141, self.f0,
             (226, 240, 255) if all_on else TEXT_DIM, center=True)
        for r, on, label in ((self.auto_build_rect, self.auto_build, '自动塔'),
                             (self.auto_upg_rect, self.auto_upg, '自动升'),
                             (self.auto_skill_rect, self.auto_skill, '自动技'),
                             (self.auto_life_rect, self.auto_life, '自动命')):
            pygame.draw.rect(s, (46, 92, 66) if on else (40, 46, 54), r, border_radius=11)
            pygame.draw.rect(s, (120, 210, 160) if on else (78, 86, 96), r, 1, border_radius=11)
            text(label, r.centerx, r.y + 2, self.f0, (218, 248, 228) if on else TEXT_DIM, center=True)
        self.shop_rects = {}
        self.shop_view_rect = pygame.Rect(px + 14, SHOP_Y, PANEL_W - 28, SHOP_H)
        total_h = len(TOWER_ORDER) * CARD_STEP - (CARD_STEP - CARD_H)
        self.shop_max_scroll = self.shop_scroll_max()
        self.shop_scroll = max(0.0, min(self.shop_scroll, self.shop_max_scroll))
        vw, vh = self.shop_view_rect.size
        view = pygame.Surface((vw, vh))
        view.fill(PANEL_BG)

        def vtext(txt, x, y, font, color, center=False):
            surf = self.tsurf(txt, font, color)
            view.blit(surf, (x - surf.get_width() // 2, y) if center else (x, y))

        for i, key in enumerate(TOWER_ORDER):
            d = TOWER_TYPES[key]
            top = i * CARD_STEP - int(self.shop_scroll)
            if top + CARD_H <= 0 or top >= vh:
                continue
            r = pygame.Rect(4, top, vw - 14, CARD_H)
            allowed = self.allow_kind(key)
            price = self.bprice(key)
            affordable = self.money >= price and allowed
            sel = self.build_type == key
            bg = (46, 58, 72) if not sel else (58, 76, 96)
            if not affordable:
                bg = (38, 40, 46)
            pygame.draw.rect(view, bg, r, border_radius=7)
            if sel:
                pygame.draw.rect(view, d['color'], r, 2, border_radius=7)
            pygame.draw.circle(view, d['color'] if affordable else (80, 84, 92),
                               (r.x + 20, r.centery), 9)
            pygame.draw.circle(view, (22, 26, 30), (r.x + 20, r.centery), 9, 2)
            vtext(d['name'], r.x + 34, r.y - 1, self.fs, TEXT if affordable else TEXT_DIM)
            maxw = r.right - 26 - (r.x + 34)
            dsc = d['desc']
            if self.fx.size(dsc)[0] > maxw:
                while dsc and self.fx.size(dsc + '…')[0] > maxw:
                    dsc = dsc[:-1]
                dsc += '…'
            vtext('本挑战禁用' if not allowed else dsc, r.x + 34, r.y + 13, self.fx,
                  DANGER if not allowed else TEXT_DIM)
            cs = '%d' % price
            vtext(cs, r.right - 10 - self.fs.size(cs)[0], r.y - 1, self.fs,
                  GOLD if affordable else TEXT_DIM)
            vtext('[%d]' % (i + 1), r.right - 10 - self.fx.size('[%d]' % (i + 1))[0],
                  r.y + 13, self.fx, TEXT_DIM)
            self.shop_rects[key] = pygame.Rect(self.shop_view_rect.x + r.x,
                                               self.shop_view_rect.y + top, r.w, r.h)
        # 滚动提示（可视区下方的小三角）
        if self.shop_max_scroll > 0:
            cy = SHOP_Y + SHOP_H + 6
            cx = self.shop_view_rect.centerx
            if self.shop_scroll < self.shop_max_scroll - 1:
                pts = [(cx - 6, cy), (cx + 6, cy), (cx, cy + 6)]
            else:
                pts = [(cx - 6, cy + 6), (cx + 6, cy + 6), (cx, cy)]
            pygame.draw.polygon(s, (150, 168, 188), pts)
        s.blit(view, self.shop_view_rect.topleft)
        if self.shop_max_scroll > 0:
            bx = self.shop_view_rect.right - 7
            pygame.draw.rect(s, (32, 38, 46), (bx, SHOP_Y, 4, SHOP_H), border_radius=2)
            th = max(26, int(SHOP_H * SHOP_H / float(total_h)))
            ty = SHOP_Y + int((SHOP_H - th) * (self.shop_scroll / float(self.shop_max_scroll)))
            pygame.draw.rect(s, (126, 146, 168), (bx, ty, 4, th), border_radius=2)

        # 选中塔信息
        y = 384
        pygame.draw.line(s, PANEL_LINE, (px + 14, y - 10), (px + PANEL_W - 14, y - 10), 1)
        if self.selected:
            t = self.selected
            d = TOWER_TYPES[t.kind]
            nm_s = '%s Lv.%d%s' % (d['name'], t.level,
                                    ' · ' + t.spec_text() if t.spec_text() else '')
            maxw = px + 148 - (px + 18)
            if self.f2.size(nm_s)[0] > maxw:
                while nm_s and self.f2.size(nm_s + '…')[0] > maxw:
                    nm_s = nm_s[:-1]
                nm_s += '…'
            text(nm_s, px + 18, y, self.f2, d['color'])
            info = '伤害 %.0f · 范围 %.0f · %.2fs' % (t.dmg * self.dmg_mul(t), t.rng, t.rate)
            if getattr(t, 'chain', 0):
                info += ' · 链%d' % t.chain
            if getattr(t, 'bond_names', None):
                info += ' · ' + '/'.join(t.bond_names)
                text(info, px + 18, y + 26, self.fx, (168, 226, 190))
            else:
                text(info, px + 18, y + 24, self.f1, TEXT_DIM)
            # 命中优先级（点这里或按 T 切换）
            self.tmode_rect = pygame.Rect(px + 152, y - 5, 88, 25)
            hv = self.tmode_rect.collidepoint(*pygame.mouse.get_pos())
            pygame.draw.rect(s, (50, 64, 80) if hv else (38, 46, 56),
                             self.tmode_rect, border_radius=6)
            pygame.draw.rect(s, (120, 162, 204), self.tmode_rect, 1, border_radius=6)
            text('目标 %s' % TMODE_NAMES[t.tmode], self.tmode_rect.centerx,
                 self.tmode_rect.y + 5, self.f0, (208, 228, 248), center=True)
            # 升级按钮
            uc = t.upgrade_cost()
            can = t.can_upgrade() and self.money >= uc
            self.up_rect = pygame.Rect(px + 14, y + 40, 112, 26)
            self.sell_rect = pygame.Rect(px + 134, y + 40, 112, 26)
            pygame.draw.rect(s, (50, 96, 66) if can else (40, 46, 52), self.up_rect, border_radius=6)
            pygame.draw.rect(s, (92, 54, 54), self.sell_rect, border_radius=6)
            if t.can_upgrade():
                text('升级 %d' % uc, self.up_rect.centerx, self.up_rect.y + 5, self.f1,
                     OK if can else TEXT_DIM, center=True)
            else:
                text('已满级', self.up_rect.centerx, self.up_rect.y + 5, self.f1, TEXT_DIM, center=True)
            text('出售 +%d' % t.sell_value(), self.sell_rect.centerx, self.sell_rect.y + 5,
                 self.f1, (250, 180, 180), center=True)
            # 专精（满级未选时）/ 搬移
            self.spec_a_rect = self.spec_b_rect = self.move_rect = None
            if t.level >= MAX_LEVEL and not t.spec:
                a, b = TOWER_SPECS[t.kind]
                self.spec_a_rect = pygame.Rect(px + 14, y + 66, 112, 29)
                self.spec_b_rect = pygame.Rect(px + 134, y + 66, 112, 29)
                for r, sp in ((self.spec_a_rect, a), (self.spec_b_rect, b)):
                    hovr = r.collidepoint(*pygame.mouse.get_pos())
                    pygame.draw.rect(s, (72, 64, 110) if hovr else (52, 48, 78), r, border_radius=6)
                    pygame.draw.rect(s, d['color'], r, 1, border_radius=6)
                    text(sp[0], r.centerx, r.y + 1, self.f1, (228, 220, 255), center=True)
                    text(sp[1], r.centerx, r.y + 15, self.f1, TEXT_DIM, center=True)
            else:
                self.move_rect = pygame.Rect(px + 14, y + 66, 140, 29)
                cost = max(10, int(t.invested * 0.2))
                can_mv = self.money >= cost
                pygame.draw.rect(s, (48, 60, 74) if can_mv else (38, 42, 48),
                                 self.move_rect, border_radius=6)
                pygame.draw.rect(s, (110, 150, 190) if can_mv else (70, 76, 84),
                                 self.move_rect, 1, border_radius=6)
                text('搬移（%d 金）' % cost, self.move_rect.centerx,
                     self.move_rect.y + 7, self.f1,
                     (200, 226, 250) if can_mv else TEXT_DIM, center=True)
            # 专精洗点（已选专精的塔才能洗）
            self.respec_rect = None
            if t.level >= MAX_LEVEL and t.spec in ('A', 'B'):
                rc = max(60, int(t.invested * 0.3))
                self.respec_rect = pygame.Rect(px + 158, y + 66, 88, 29)
                can_rs = self.money >= rc
                pygame.draw.rect(s, (66, 52, 44) if can_rs else (42, 38, 36),
                                 self.respec_rect, border_radius=6)
                pygame.draw.rect(s, (200, 160, 110) if can_rs else (84, 78, 70),
                                 self.respec_rect, 1, border_radius=6)
                text('洗点 %d' % rc, self.respec_rect.centerx, self.respec_rect.y + 7,
                     self.f0, (250, 220, 180) if can_rs else TEXT_DIM, center=True)
        else:
            self.up_rect = None
            self.sell_rect = None
            self.tmode_rect = None
            self.spec_a_rect = self.spec_b_rect = self.move_rect = None
            self.respec_rect = None
            text('点击已建塔查看 / 升级', px + 18, y + 4, self.f1, TEXT_DIM)
            text('右键取消建造选择', px + 18, y + 24, self.f1, TEXT_DIM)

        # 下一波按钮 + 自动下一波开关
        by = 484
        self.wave_rect = pygame.Rect(px + 14, by, 166, 42)
        self.wave_auto_rect = pygame.Rect(px + 186, by, PANEL_W - 28 - 172, 42)
        if self.state == 'play':
            if self.wave_active:
                pygame.draw.rect(s, (44, 50, 60), self.wave_rect, border_radius=8)
                txt = '第 %d 波 进行中' % (self.wave_index + 1)
                text(txt, self.wave_rect.centerx, by + 11, self.f1, TEXT_DIM, center=True)
            else:
                pygame.draw.rect(s, (46, 86, 64), self.wave_rect, border_radius=8)
                pygame.draw.rect(s, OK, self.wave_rect, 2, border_radius=8)
                text('开始第 %d 波' % (self.wave_index + 1),
                     self.wave_rect.centerx, by + 3, self.f1, (200, 250, 215), center=True)
                text('%ds · Enter' % max(1, int(self.between_timer + 0.99)),
                     self.wave_rect.centerx, by + 21, self.f1, (150, 210, 170), center=True)
            # 自动下一波
            on = self.auto_wave
            ar = self.wave_auto_rect
            pygame.draw.rect(s, (46, 92, 66) if on else (40, 46, 54), ar, border_radius=8)
            pygame.draw.rect(s, (120, 210, 160) if on else (78, 86, 96), ar, 1, border_radius=8)
            text('自动', ar.centerx, ar.y + 3, self.f1, (218, 248, 228) if on else TEXT_DIM, center=True)
            text('下一波', ar.centerx, ar.y + 20, self.f1, (218, 248, 228) if on else TEXT_DIM, center=True)

        # 退出按钮
        ey = 528
        self.home_rect = pygame.Rect(px + 14, ey, 70, 26)
        self.quit_rect = pygame.Rect(px + 88, ey, 70, 26)
        self.life_rect = pygame.Rect(px + 162, ey, 84, 26)
        mmx, mmy = pygame.mouse.get_pos()
        for r, label, base, lit in ((self.home_rect, '主菜单', (44, 52, 60), (206, 216, 210)),
                                    (self.quit_rect, '退出游戏', (58, 42, 44), (250, 190, 190))):
            hov = r.collidepoint(mmx, mmy)
            bcol = tuple(min(255, int(c * (1.45 if hov else 1.0))) for c in base)
            pygame.draw.rect(s, bcol, r, border_radius=6)
            pygame.draw.rect(s, (96, 106, 118) if not hov else (150, 200, 170), r, 1, border_radius=6)
            text(label, r.centerx, r.y + 4, self.f1, lit if hov else (176, 186, 180), center=True)
        # 金币买命
        lp = self.life_price()
        can_buy = self.money >= lp
        hov = self.life_rect.collidepoint(mmx, mmy)
        bcol = (58, 70, 52) if can_buy else (40, 42, 46)
        if can_buy and hov:
            bcol = (78, 96, 66)
        pygame.draw.rect(s, bcol, self.life_rect, border_radius=6)
        pygame.draw.rect(s, (130, 190, 120) if can_buy else (70, 76, 84), self.life_rect, 1, border_radius=6)
        tag = '%dk' % (lp // 1000) if lp >= 1000 else str(lp)
        if self.challenge_mods().get('no_life'):
            text('本模式禁买命', self.life_rect.centerx, self.life_rect.y + 6, self.f1,
                 (150, 150, 158), center=True)
        else:
            text('买命 %s' % tag, self.life_rect.centerx, self.life_rect.y + 4, self.f1,
                 (216, 240, 200) if can_buy else TEXT_DIM, center=True)

        # 底部提示（面板只有 224px 宽，两行放得下）
        tips = ['空格暂停 · Tab 速度 %s' % speed_text(self.speed),
                'F5 存档 · T 目标 · H 说明 · v3.2']
        for i, tp in enumerate(tips):
            text(tp, px + 18, 558 + i * 15, self.f0, (104, 116, 132))

    def draw_overlay(self):
        s = self.screen
        # 首领血条
        bosses = [e for e in self.enemies if e.kind in ('boss', 'elite', 'greatboss') and not e.leaked and not e.dead]
        if bosses and self.state == 'play':
            b = max(bosses, key=lambda e: e.hp)
            w = 360
            x = FIELD_W // 2 - w // 2
            y = FIELD_H - 36
            frac = max(0.0, min(1.0, b.hp / b.max_hp))
            bg = pygame.Surface((w + 12, 26), pygame.SRCALPHA)
            bg.fill((10, 8, 10, 170))
            s.blit(bg, (x - 6, y - 7))
            pygame.draw.rect(s, (60, 24, 26), (x, y, w, 12), border_radius=4)
            pygame.draw.rect(s, (236, 76, 76), (x, y, int(w * frac), 12), border_radius=4)
            pygame.draw.rect(s, (255, 180, 180), (x, y, w, 12), 1, border_radius=4)
            # 阶段刻度（1/3、2/3 两条竖线）+ 阶段点
            for k in (1, 2):
                xk = x + int(w * k / 3)
                pygame.draw.line(s, (255, 240, 220), (xk, y + 1), (xk, y + 10), 1)
            for k in range(int(getattr(b, 'stage', 1))):
                pygame.draw.circle(s, (255, 156, 120), (x + 6 + k * 11, y - 8), 3)
            lab = self.f1.render('%s  %d%%  第%d阶段' % (
                ENEMY_TYPES[b.kind]['name'], int(frac * 100 + 0.5),
                int(getattr(b, 'stage', 1))), True, (255, 228, 228))
            s.blit(lab, (FIELD_W // 2 - lab.get_width() // 2, y + 12))
        # 下一波预告
        if self.state == 'play' and not self.wave_active:
            n = self.wave_index + 1
            tw = self.target_waves()
            if tw is None or n <= tw:
                d = self.wave_data(n)
                cnt = {}
                for _, k in d['queue']:
                    cnt[k] = cnt.get(k, 0) + 1
                parts = ['%s×%d' % (ENEMY_TYPES[k]['name'], cnt[k])
                         for k in ('grunt', 'runner', 'tank', 'healer', 'shield',
                                   'splitter', 'flyer', 'boss', 'elite',
                                   'greatboss') if cnt.get(k)]
                txt = ('大 BOSS 波：' if d.get('final') else '下一波：') + ' '.join(parts)
                surf = self.f1.render(txt, True, (255, 210, 190) if d.get('final')
                                      else (196, 214, 200))
                bw = surf.get_width() + 20
                bg2 = pygame.Surface((bw, 24), pygame.SRCALPHA)
                bg2.fill((10, 16, 12, 165))
                s.blit(bg2, (8, 8))
                pygame.draw.rect(s, (70, 96, 78), (8, 8, bw, 24), 1, border_radius=5)
                s.blit(surf, (18, 11))
        # 主动技能条（左下角）
        self.skill_rects = {}
        if self.state == 'play':
            sy0 = FIELD_H - 44
            sx0 = FIELD_W - 12 - (len(ACTIVE_SKILLS) * 70 - 6)
            for i, sk in enumerate(ACTIVE_SKILLS):
                key, nm, cd0, kc = sk[0], sk[1], sk[2], sk[3]
                r = pygame.Rect(sx0 + i * 70, sy0, 64, 34)
                self.skill_rects[key] = r
                left = self.skill_cd.get(key, 0.0)
                ready = left <= 0.01
                hov = r.collidepoint(*pygame.mouse.get_pos())
                base = (48, 62, 84) if ready else (34, 38, 44)
                if ready and hov:
                    base = (66, 88, 120)
                pygame.draw.rect(s, base, r, border_radius=6)
                pygame.draw.rect(s, (140, 190, 250) if ready else (66, 72, 82), r, 1,
                                 border_radius=6)
                nmc = (218, 236, 255) if ready else (110, 118, 130)
                text2 = self.f1.render('%s %s' % (pygame.key.name(kc).upper(), nm), True, nmc)
                s.blit(text2, (r.centerx - text2.get_width() // 2, r.y + 2))
                if ready:
                    st = '就绪'
                    sc = (150, 210, 250)
                else:
                    st = '%.0fs' % max(0.0, left)
                    sc = (170, 150, 120)
                sts = self.f1.render(st, True, sc)
                s.blit(sts, (r.centerx - sts.get_width() // 2, r.y + 18))
                # 冷却遮罩
                if not ready:
                    frac = left / max(0.01, self.skill_cd_max(key))
                    ov = pygame.Surface((r.w, int(r.h * min(1.0, frac))), pygame.SRCALPHA)
                    ov.fill((10, 12, 16, 110))
                    s.blit(ov, (r.x, r.y + r.h - ov.get_height()))
        # 速度下拉框（右上角，点开选倍速）
        if self.state == 'play':
            lbl = '速度 %s' % speed_text(self.speed)
            if self.speed > 20 and self.actual_speed < self.speed * 0.8:
                lbl += ' ≈%.0fx' % self.actual_speed
            ls = self.tsurf(lbl, self.f1, (255, 226, 150))
            bw2 = ls.get_width() + 26
            bx2 = FIELD_W - 8 - bw2
            self.speed_btn_rect = pygame.Rect(bx2, 8, bw2, 24)
            bg3 = pygame.Surface((bw2, 24), pygame.SRCALPHA)
            bg3.fill((26, 22, 10, 200 if self.speed_open else 175))
            s.blit(bg3, (bx2, 8))
            pygame.draw.rect(s, (190, 156, 80) if self.speed_open else (150, 120, 60),
                             (bx2, 8, bw2, 24), 1, border_radius=5)
            s.blit(ls, (bx2 + 8, 11))
            # 小三角（下拉指示）
            tx = bx2 + bw2 - 13
            ty = 17
            tri = [(tx, ty), (tx + 8, ty), (tx + 4, ty + 5)]
            pygame.draw.polygon(s, (255, 226, 150), tri)
            if self.speed_open:
                rows = 12
                ih = 20
                lw = max(bw2, 150)
                lx = FIELD_W - 8 - lw
                head_h = 30                      # 顶部滑动条
                list_h = rows * ih + 4
                ph = head_h + list_h
                ly = 36
                self.speed_popup_rect = pygame.Rect(lx, ly, lw, ph)
                # 底板
                pb = pygame.Surface((lw, ph), pygame.SRCALPHA)
                pb.fill((14, 18, 22, 240))
                s.blit(pb, (lx, ly))
                pygame.draw.rect(s, (150, 120, 60), (lx, ly, lw, ph), 1, border_radius=5)
                # --- 滑动条 ---
                sx0 = lx + 12
                sx1 = lx + lw - 34
                sy = ly + 13
                self.speed_slider_rect = pygame.Rect(sx0 - 6, sy - 9, sx1 - sx0 + 12, 18)
                pygame.draw.line(s, (64, 72, 84), (sx0, sy), (sx1, sy), 4)
                try:
                    ci = SPEED_STEPS.index(self.speed)
                except ValueError:
                    ci = 0
                t = ci / float(len(SPEED_STEPS) - 1)
                kx = sx0 + int(t * (sx1 - sx0))
                pygame.draw.line(s, (196, 158, 84), (sx0, sy), (kx, sy), 4)
                pygame.draw.circle(s, (255, 232, 168), (kx, sy), 6)
                pygame.draw.circle(s, (90, 70, 34), (kx, sy), 6, 1)
                tk = self.tsurf(speed_text(self.speed), self.f1, (255, 226, 150))
                s.blit(tk, (lx + 12 + (sx1 - sx0) // 2 - tk.get_width() // 2, ly + 16))
                # 翻页按钮（▲ / ▼）
                self.speed_up_rect = pygame.Rect(lx + lw - 26, ly + 4, 20, 11)
                self.speed_dn_rect = pygame.Rect(lx + lw - 26, ly + 17, 20, 11)
                for r_, up in ((self.speed_up_rect, True), (self.speed_dn_rect, False)):
                    pygame.draw.rect(s, (44, 52, 60), r_, border_radius=3)
                    pygame.draw.rect(s, (120, 104, 64), r_, 1, border_radius=3)
                    cx_, cy_ = r_.centerx, r_.centery
                    if up:
                        pygame.draw.polygon(s, (240, 214, 150),
                                            [(cx_, cy_ - 3), (cx_ - 4, cy_ + 2), (cx_ + 4, cy_ + 2)])
                    else:
                        pygame.draw.polygon(s, (240, 214, 150),
                                            [(cx_, cy_ + 3), (cx_ - 4, cy_ - 2), (cx_ + 4, cy_ - 2)])
                # --- 列表 ---
                lyy = ly + head_h
                self.speed_list_rect = pygame.Rect(lx + 2, lyy, lw - 4, list_h)
                self.speed_rows = rows
                self.speed_item_rects = []
                mx2, my2 = pygame.mouse.get_pos()
                for k in range(rows):
                    i = self.speed_scroll + k
                    if i >= len(SPEED_STEPS):
                        break
                    v = SPEED_STEPS[i]
                    r = pygame.Rect(lx + 2, lyy + 2 + k * ih, lw - 12, ih)
                    cur = abs(v - self.speed) < 1e-6
                    if cur:
                        pygame.draw.rect(s, (58, 76, 96), r, border_radius=4)
                    elif r.collidepoint(mx2, my2):
                        pygame.draw.rect(s, (36, 46, 56), r, border_radius=4)
                    tt = self.tsurf(speed_text(v), self.f1, GOLD if cur else TEXT)
                    s.blit(tt, (r.x + 8, r.y + 3))
                    self.speed_item_rects.append((i, r))
                # 滚动条（可拖）
                if len(SPEED_STEPS) > rows:
                    maxs = max(1, len(SPEED_STEPS) - rows)
                    self.speed_sb_rect = pygame.Rect(lx + lw - 8, lyy + 2, 5, list_h - 4)
                    pygame.draw.rect(s, (32, 38, 46), self.speed_sb_rect, border_radius=2)
                    th = max(18, int(self.speed_sb_rect.h * rows / float(len(SPEED_STEPS))))
                    ty = lyy + 2 + int((self.speed_sb_rect.h - th) * (self.speed_scroll / float(maxs)))
                    pygame.draw.rect(s, (196, 166, 104), (self.speed_sb_rect.x, ty, 5, th),
                                     border_radius=2)
                    self.speed_sb_size = (th, maxs)

        # 区域徽标（左下角）
        if self.state == 'play':
            reg = self.region_data()
            lo, hi = self.region_span(self.region)
            span = max(1, hi - lo + 1)
            if self.endless_like():
                local = max(1, min(span, self.wave_index - lo + 2))
                lbl = '区域 %d · %s · 本区 %d/%d' % (
                    self.region + 1, reg['name'], local, span)
            else:
                total = sum(int(r.get('waves') or REGION_WAVES) for r in REGIONS)
                wcyc = (self.wave_index + 1) % max(1, total)
                wcyc = total if wcyc == 0 else wcyc
                local = max(1, min(span, wcyc - lo + 1))
                lbl = '区域 %d/%d · %s · 本区 %d/%d' % (
                    self.region + 1, len(REGIONS), reg['name'], local, span)
            rt = self.tsurf(lbl, self.f1, reg['accent'])
            rw = rt.get_width() + 18
            rx, ry = 8, FIELD_H - 32
            rbg = pygame.Surface((rw, 24), pygame.SRCALPHA)
            rbg.fill((8, 10, 12, 150))
            s.blit(rbg, (rx, ry))
            pygame.draw.rect(s, reg['accent'], (rx, ry, rw, 24), 1, border_radius=5)
            s.blit(rt, (rx + 9, ry + 3))
            # 存款利率档（左下，区域徽标上方）
            ir, icap = self.interest_rate(self.money)
            it1 = self.tsurf('存款利息 %d%% · 单波上限 %d' % (int(ir * 100), icap),
                             self.fx, (156, 182, 164))
            ibg = pygame.Surface((it1.get_width() + 14, 18), pygame.SRCALPHA)
            ibg.fill((8, 10, 12, 140))
            s.blit(ibg, (8, ry - 21))
            pygame.draw.rect(s, (84, 112, 94), (8, ry - 21, it1.get_width() + 14, 18),
                             1, border_radius=4)
            s.blit(it1, (15, ry - 19))
        # 连杀赏金（左上角，连到 3 个以上才显示）
        if self.state == 'play' and self.combo >= 3 and self.wave_active:
            mult = 1.0 + min(0.5, self.combo * 0.01)
            ct = self.tsurf('连杀 %d  ×%.2f' % (self.combo, mult), self.f1,
                            (255, 226, 138) if self.combo < 30 else (255, 158, 96))
            cw = ct.get_width() + 16
            cbg = pygame.Surface((cw, 22), pygame.SRCALPHA)
            cbg.fill((10, 12, 8, 160))
            s.blit(cbg, (12, 50))
            pygame.draw.rect(s, (168, 142, 74), (12, 50, cw, 22), 1, border_radius=5)
            s.blit(ct, (20, 53))
        # 进入新区域的横幅
        if self.region_banner > 0 and self.state == 'play':
            reg = self.region_data()
            a = max(0.0, min(1.0, self.region_banner / 0.7))
            bw3, bh3 = 560, 132
            bx3, by3 = FIELD_W // 2 - bw3 // 2, 210
            band = pygame.Surface((bw3, bh3), pygame.SRCALPHA)
            pygame.draw.rect(band, (6, 10, 9, int(168 * a)), band.get_rect(), border_radius=14)
            pygame.draw.rect(band, reg['accent'] + (int(220 * a),), band.get_rect(), 2,
                             border_radius=14)
            s.blit(band, (bx3, by3))
            t1 = self.f1.render(('第 %d 区域 · 越走越深' % (self.region + 1))
                                if self.endless_like() else
                                ('第 %d 区域 / 共 %d 区域' % (self.region + 1, len(REGIONS))),
                                True, reg['accent'])
            t1.set_alpha(int(255 * a))
            s.blit(t1, (FIELD_W // 2 - t1.get_width() // 2, 222))
            t2 = self.f4.render(reg['name'], True, TEXT)
            t2.set_alpha(int(255 * a))
            s.blit(t2, (FIELD_W // 2 - t2.get_width() // 2, 244))
            t3 = self.f1.render(reg['tag'], True, (196, 204, 212))
            t3.set_alpha(int(255 * a))
            s.blit(t3, (FIELD_W // 2 - t3.get_width() // 2, 308))
        if self.paused and self.state == 'play':
            ov = pygame.Surface((FIELD_W, FIELD_H), pygame.SRCALPHA)
            ov.fill((0, 0, 0, 150))
            s.blit(ov, (0, 0))
            card = pygame.Rect(FIELD_W // 2 - 150, FIELD_H // 2 - 84, 300, 162)
            pv = pygame.Surface(card.size, pygame.SRCALPHA)
            pygame.draw.rect(pv, (12, 18, 15, 238), pv.get_rect(), border_radius=14)
            pygame.draw.rect(pv, (74, 108, 88, 220), pv.get_rect(), 2, border_radius=14)
            s.blit(pv, card.topleft)
            surf = self.f4.render('已暂停', True, TEXT)
            s.blit(surf, (FIELD_W // 2 - surf.get_width() // 2, FIELD_H // 2 - 62))
            tip = self.f1.render('空格继续 · M 回主菜单', True, (150, 166, 158))
            s.blit(tip, (FIELD_W // 2 - tip.get_width() // 2, FIELD_H // 2 - 12))
            self.save_btn_rect = pygame.Rect(FIELD_W // 2 - 78, FIELD_H // 2 + 16, 156, 30)
            hov = self.save_btn_rect.collidepoint(*pygame.mouse.get_pos())
            pygame.draw.rect(s, (54, 92, 70) if hov else (36, 52, 44),
                             self.save_btn_rect, border_radius=8)
            pygame.draw.rect(s, (130, 220, 172) if hov else (70, 106, 86),
                             self.save_btn_rect, 1, border_radius=8)
            bt = self.f1.render('存档（F5）', True, (222, 248, 232))
            s.blit(bt, (self.save_btn_rect.centerx - bt.get_width() // 2,
                        self.save_btn_rect.y + 7))
        else:
            self.save_btn_rect = None
        if self.state in ('win', 'lose'):
            ov = pygame.Surface((WIN_W, WIN_H), pygame.SRCALPHA)
            ov.fill((0, 0, 0, 170))
            s.blit(ov, (0, 0))
            if self.state == 'win':
                title = '防守成功！'
                info = ('%d 关 + 大 BOSS 全部清除' % (TOTAL_WAVES - 1)) \
                    if self.mode != 'custom' else '自定义关卡「%s」%d 波守住' % (
                        self.level_name, self.win_wave or self.wave_index)
                col = OK
            else:
                title = '基地被攻破…'
                if self.mode == 'endless':
                    info = '坚守 %d 波 · 历史最佳 %d 波' % (self.wave_index, self.best)
                elif self.mode == 'seedmap':
                    info = '种子 %s · 坚守 %d 波' % (
                        getattr(self, 'seed_label', '?'), self.wave_index)
                elif self.mode == 'daily':
                    dd = (self.profile.get('rec') or {}).get('daily') or {}
                    info = '每日挑战 %s · 坚守 %d 波 · 今日最佳 %d' % (
                        today_str(), self.wave_index, int(dd.get('best', 0) or 0))
                else:
                    info = '倒在第 %d 波' % self.reached
                col = DANGER
            surf = self.f4.render(title, True, col)
            s.blit(surf, (WIN_W // 2 - surf.get_width() // 2, WIN_H // 2 - 92))
            inf = self.f2.render(info, True, TEXT)
            s.blit(inf, (WIN_W // 2 - inf.get_width() // 2, WIN_H // 2 - 30))
            line2 = '击杀 %d · 金币 %d · 建塔 %d 座 · 最高连杀 %d' % (
                self.run_kills, self.run_gold, self.run_towers, self.best_combo)
            l2 = self.f1.render(line2, True, (160, 172, 166))
            s.blit(l2, (WIN_W // 2 - l2.get_width() // 2, WIN_H // 2 + 4))
            back = {'levels': '返回关卡列表', 'editor': '返回编辑器'}.get(
                getattr(self, 'return_scene', 'menu'), '返回菜单')
            # 伤害统计（取的塔的
            tot = sum(self.stat_dmg.values())
            y2 = WIN_H // 2 + 30
            if tot > 0:
                rows = sorted(self.stat_dmg.items(), key=lambda kv: -kv[1])[:4]
                parts = []
                for k, v in rows:
                    nm = TOWER_TYPES[k]['name'] if k in TOWER_TYPES else \
                        ENEMY_TYPES.get(k, {}).get('name', k)
                    parts.append('%s %.0f%%' % (nm, v * 100.0 / tot))
                dmg_line = '伤害占比：' + ' · '.join(parts)
                dl = self.f1.render(dmg_line, True, (196, 210, 200))
                s.blit(dl, (WIN_W // 2 - dl.get_width() // 2, y2))
                y2 += 20
            if self.settle_pts:
                pl = self.f2.render('技能点 +%d（菜单 → 技能树 加点）' % self.settle_pts,
                                    True, GOLD)
                s.blit(pl, (WIN_W // 2 - pl.get_width() // 2, y2))
                y2 += 22
            sub = self.f2.render('R 再来一局    M %s' % back, True, TEXT_DIM)
            s.blit(sub, (WIN_W // 2 - sub.get_width() // 2, y2 + 4))
            # 本局曲线（右下角，不打扰统计文字）
            self.draw_hist_chart(FIELD_W - 336, FIELD_H - 150, 320, 96)
            if self.mode == 'endless':
                top = self.profile.get('endless_top') or []
                if top:
                    lt = self.f1.render('无尽榜：' + ' > '.join(str(x) for x in top), True, GOLD)
                    s.blit(lt, (WIN_W // 2 - lt.get_width() // 2, y2 + 32))
        # toast
        self.draw_toasts()

    def draw_hist_chart(self, x, y, w, h):
        """结算时的本局曲线：绿线生命、金线金币（对数压缩）。"""
        s = self.screen
        hist = list(getattr(self, 'hist', []) or [])
        panel = pygame.Surface((w, h), pygame.SRCALPHA)
        panel.fill((10, 14, 16, 180))
        s.blit(panel, (x, y))
        pygame.draw.rect(s, (64, 80, 74), (x, y, w, h), 1, border_radius=6)
        s.blit(self.f0.render('本局曲线 · 绿=生命 金=金币', True, (150, 166, 156)),
               (x + 8, y + 4))
        if len(hist) < 2:
            return
        px0, py0 = x + 10, y + h - 8
        pw, ph = w - 20, h - 26
        n = len(hist)
        max_life = max(1, max(hh[1] for hh in hist))
        max_money = max(1, max(hh[2] for hh in hist))
        pts_l, pts_m = [], []
        for i, hh in enumerate(hist):
            fx = px0 + int(pw * i / float(n - 1))
            ly = py0 - int(ph * min(1.0, hh[1] / float(max_life)))
            my_ = py0 - int(ph * min(1.0, math.log10(hh[2] + 10) / math.log10(max_money + 10)))
            pts_l.append((fx, ly))
            pts_m.append((fx, my_))
        if len(pts_m) >= 2:
            pygame.draw.lines(s, (200, 170, 90), False, pts_m, 1)
        if len(pts_l) >= 2:
            pygame.draw.lines(s, (120, 220, 150), False, pts_l, 2)

    def draw_toasts(self):
        s = self.screen
        for i, (txt, col, left) in enumerate(self.toasts):
            surf = self.f1.render(txt, True, col)
            w = surf.get_width() + 24
            x = (FIELD_W - w) // 2
            y = 14 + i * 24
            bg = pygame.Surface((w, 26), pygame.SRCALPHA)
            bg.fill((0, 0, 0, 140))
            pygame.draw.rect(bg, (90, 110, 96), bg.get_rect(), 1, border_radius=6)
            s.blit(bg, (x, y - 3))
            s.blit(surf, (x + 12, y))

    def tick_toasts(self, dt):
        for tst in self.toasts:
            tst[2] -= dt
        self.toasts = [t for t in self.toasts if t[2] > 0]

    # --- 菜单 ---
    def draw_menu(self):
        s = self.screen
        s.fill((18, 24, 20))
        full_cols = WIN_W // TILE + 1
        for col in range(full_cols):
            for row in range(ROWS):
                c = (30, 52, 38) if (col + row) % 2 == 0 else (27, 47, 34)
                if (col, row) in PATH_TILES:
                    c = (62, 50, 34) if (col + row) % 2 == 0 else (56, 45, 30)
                pygame.draw.rect(s, c, (col * TILE, row * TILE, TILE, TILE))
        for kind, c, r in (('arrow', 3, 4), ('arrow', 13, 7), ('cannon', 6, 10),
                           ('cannon', 16, 6), ('frost', 11, 10), ('frost', 2, 1)):
            t = Tower(kind, c, r)
            t.angle = -55.0
            t.draw(s, False)
        veil = pygame.Surface((WIN_W, WIN_H), pygame.SRCALPHA)
        veil.fill((6, 10, 8, 158))
        s.blit(veil, (0, 0))

        has_run = self.has_run()
        cy0 = 12 if has_run else 26
        title = self.f4.render('塔 防', True, (152, 255, 200))
        s.blit(title, (WIN_W // 2 - title.get_width() // 2, cy0))
        st = self.f2.render('TOWER   DEFENSE', True, (116, 172, 146))
        s.blit(st, (WIN_W // 2 - st.get_width() // 2, cy0 + (56 if has_run else 58)))
        line = pygame.Surface((320, 2), pygame.SRCALPHA)
        line.fill((90, 160, 128, 120))
        s.blit(line, (WIN_W // 2 - 160, cy0 + (88 if has_run else 92)))

        items = []
        if has_run:
            items.append(('继续上局', '接着上次的进度打（自动存档）', 'resume'))
        items += [('战役模式', '60 波 + 大 BOSS，全部守住即通关', 'campaign'),
                  ('无尽模式', '波次无上限，冲击最高纪录', 'endless'),
                  ('每日挑战', '今天的固定地图，一天一图冲当日纪录', 'daily'),
                  ('种子模式', '自己输入种子，同一个种子生成同一张图', 'seed'),
                  ('挑战模式', '铁血 / 精简 / 限时 / 三塔 四种限制', 'challenges'),
                  ('技能树', '用技能点永久强化：金库·生命·火力·攻速·冷却', 'skilltree'),
                  ('记录榜', '成绩与成就：战役 / 挑战 / 自定义 / 无尽', 'records'),
                  ('自定义关卡', '玩你自己画的地图（可画多个起点）', 'levels'),
                  ('关卡编辑器', '在网格上画路线，存成自己的关卡', 'editor'),
                  ('设置', '音量 / BGM / 分辨率 / 全屏 / 粒子', 'settings'),
                  ('退出游戏', '关闭游戏窗口', 'quit')]
        self.menu_acts = [act for _l, _d, act in items]
        mx, my = pygame.mouse.get_pos()
        self.menu_rects = []
        many = len(items) > 7
        tight = len(items) >= 10
        n11 = has_run
        y = (110 if n11 else 126) if tight else (162 if many else 194)
        step = (33 if n11 else 37) if tight else (43 if many else 50)
        hh = (31 if n11 else 36) if tight else (41 if many else 46)
        for i, (label, desc, act) in enumerate(items):
            r = pygame.Rect(WIN_W // 2 - 215, y, 430, hh)
            self.menu_rects.append((r, act))
            hov = r.collidepoint(mx, my) or self.menu_sel == i
            bg = (42, 68, 54) if hov else (24, 32, 28)
            pygame.draw.rect(s, bg, r, border_radius=10)
            pygame.draw.rect(s, (112, 226, 164) if hov else (58, 76, 66), r, 2, border_radius=10)
            lb = (self.f1 if many else self.f2).render(label, True, (238, 248, 242) if hov else (194, 204, 198))
            s.blit(lb, (r.x + 26, r.y + (2 if tight else (4 if many else 3))))
            ds = (self.f0 if many else self.f1).render(desc, True, (138, 158, 148))
            s.blit(ds, (r.x + 26, r.y + (16 if tight else (23 if many else 22))))
            if hov:
                rx, ry = r.right - 32, r.centery
                pygame.draw.polygon(s, (112, 226, 164),
                                    [(rx, ry - 9), (rx + 13, ry), (rx, ry + 9)])
            if act == 'skilltree':
                pts = int(self.profile.get('pts', 0) or 0)
                if pts > 0:
                    pt = self.f1.render('可用 %d 点' % pts, True, GOLD)
                    s.blit(pt, (r.right - 30 - pt.get_width(), r.y + 11))
            if act == 'resume':
                tag = self.f1.render('有存档', True, (150, 226, 176))
                s.blit(tag, (r.right - 30 - tag.get_width(), r.y + 11))
            if act == 'daily':
                dd = (self.profile.get('rec') or {}).get('daily') or {}
                if str(dd.get('date') or '') == today_str() and int(dd.get('best') or 0) > 0:
                    tg = self.f0.render('今日 %d 波' % int(dd['best']), True, GOLD)
                    s.blit(tg, (r.right - 30 - tg.get_width(), r.y + 13))
            y += step

        st = self.profile['stats']
        got = len(self.profile['achv'])
        pts = int(self.profile.get('pts', 0) or 0)
        info = '无尽最佳 %d 波 · 成就 %d/%d · 击杀 %d · 通关 %d 局 · 技能点 %d' % (
            self.best, got, len(ACHV), st['kills'], st['games'], pts)
        it = self.f1.render(info, True, (132, 148, 138))
        s.blit(it, (WIN_W // 2 - it.get_width() // 2, 554))
        ft = self.f1.render('↑ ↓ 选择     Enter 确认     也可以直接鼠标点击', True, (104, 120, 110))
        s.blit(ft, (WIN_W // 2 - ft.get_width() // 2, 576))

    def handle_menu(self, ev):
        n = max(1, len(getattr(self, 'menu_acts', [])) or 5)
        if ev.type == pygame.KEYDOWN:
            if ev.key in (pygame.K_UP, pygame.K_w):
                self.menu_sel = (self.menu_sel - 1) % n
            elif ev.key in (pygame.K_DOWN, pygame.K_s):
                self.menu_sel = (self.menu_sel + 1) % n
            elif ev.key in (pygame.K_RETURN, pygame.K_KP_ENTER, pygame.K_SPACE):
                self.choose(self.menu_sel)
            elif pygame.K_1 <= ev.key <= pygame.K_8:
                if ev.key - pygame.K_1 < n:
                    self.choose(ev.key - pygame.K_1)
            elif ev.key == pygame.K_ESCAPE:
                pygame.event.post(pygame.event.Event(pygame.QUIT))
        elif ev.type == pygame.MOUSEMOTION:
            for i, (r, act) in enumerate(getattr(self, 'menu_rects', [])):
                if r.collidepoint(ev.pos):
                    self.menu_sel = i
        elif ev.type == pygame.MOUSEBUTTONDOWN and ev.button == 1:
            for i, (r, act) in enumerate(getattr(self, 'menu_rects', [])):
                if r.collidepoint(ev.pos):
                    self.choose(i)
                    break

    def choose(self, i):
        acts = getattr(self, 'menu_acts', None) or \
            ['campaign', 'endless', 'levels', 'editor', 'quit']
        if i < 0 or i >= len(acts):
            return
        act = acts[i]
        if act == 'quit':
            pygame.event.post(pygame.event.Event(pygame.QUIT))
        elif act == 'levels':
            self.levels_pick = 'play'
            self.scene = 'levels'
            self.refresh_levels()
        elif act == 'editor':
            self.edit_src = None
            self.scene = 'editor'
        elif act == 'challenges':
            self.scene = 'challenge'
            self.chal_sel = 0
        elif act == 'seed':
            self.scene = 'seed'
            self.seed_text = self.seed_text or ''
            keyboard_on(self, True)
        elif act == 'skilltree':
            self.scene = 'skilltree'
            self.tree_sel = 0
        elif act == 'settings':
            self.scene = 'settings'
        elif act == 'records':
            self.scene = 'records'
            self.rec_tab = 0
        elif act == 'resume':
            self.scene = 'saves'
            self.save_sel = 0
        elif act == 'daily':
            self.challenge = 'none'
            self.start('daily')
        else:
            self.start(act)

    # --- 种子模式 ---
    def draw_seed(self):
        s = self.screen
        s.fill((14, 20, 20))
        for col in range(WIN_W // TILE + 1):
            for row in range(ROWS):
                c = (26, 38, 34) if (col + row) % 2 == 0 else (23, 34, 30)
                pygame.draw.rect(s, c, (col * TILE, row * TILE, TILE, TILE))
        veil = pygame.Surface((WIN_W, WIN_H), pygame.SRCALPHA)
        veil.fill((4, 8, 8, 130))
        s.blit(veil, (0, 0))

        t1 = self.f4.render('种 子 模 式', True, (156, 246, 200))
        s.blit(t1, (WIN_W // 2 - t1.get_width() // 2, 46))
        tips = ['同一个种子 → 同一张图：出生点 / 家 / 路径 / 障碍 / 加成格 全由种子决定',
                '规则跟无尽一样：波次无上限，守住多少波算多少波']
        for i, tp in enumerate(tips):
            tx = self.f1.render(tp, True, (146, 170, 158))
            s.blit(tx, (WIN_W // 2 - tx.get_width() // 2, 104 + i * 24))

        box = pygame.Rect(WIN_W // 2 - 220, 176, 440, 46)
        self.seed_box = box
        pygame.draw.rect(s, (32, 48, 44), box, border_radius=10)
        pygame.draw.rect(s, (120, 236, 176), box, 2, border_radius=10)
        txt = self.seed_text or '输入任意种子（数字或文字）'
        col = TEXT if self.seed_text else (116, 134, 126)
        s.blit(self.f2.render(txt, True, col), (box.x + 16, box.y + 12))
        if pygame.time.get_ticks() % 1000 < 520:
            cx = box.x + 16 + (self.f2.size(self.seed_text)[0] if self.seed_text else 0) + 2
            pygame.draw.line(s, (200, 250, 220), (cx, box.y + 12), (cx, box.bottom - 12), 2)

        # 换算出来的地图编号（同样的输入永远是同一个）
        h = seed_hash(self.seed_text) if self.seed_text else 0
        if h:
            hv = self.f1.render('地图编号 %d（同一输入永远是这张图）' % h, True, (140, 200, 168))
            s.blit(hv, (WIN_W // 2 - hv.get_width() // 2, 232))

        self.seed_rects = {}
        btns = [('开始（Enter）', 'go'), ('随机来一张', 'rand'), ('返回菜单（Esc）', 'back')]
        y = 286
        mx, my = pygame.mouse.get_pos()
        for label, act in btns:
            r = pygame.Rect(WIN_W // 2 - 170, y, 340, 42)
            self.seed_rects[act] = r
            hov = r.collidepoint(mx, my)
            pygame.draw.rect(s, (46, 74, 60) if hov else (26, 36, 32), r, border_radius=9)
            pygame.draw.rect(s, (124, 232, 172) if hov else (62, 84, 74), r, 2, border_radius=9)
            lb = self.f2.render(label, True, (240, 250, 244) if hov else (192, 206, 198))
            s.blit(lb, (r.centerx - lb.get_width() // 2, r.y + 9))
            y += 52

        rec = (self.profile.get('rec') or {}).get('seed') or {}
        if rec:
            info = '种子榜最佳：%d 波 · 种子 %s · 已打 %d 局' % (
                int(rec.get('best_wave', 0)), rec.get('seed', '?'), int(rec.get('runs', 0)))
            iv = self.f1.render(info, True, (140, 158, 146))
            s.blit(iv, (WIN_W // 2 - iv.get_width() // 2, 468))
        ft = self.f1.render('直接打字输入 · Backspace 删除 · Enter 开局', True, (104, 122, 112))
        s.blit(ft, (WIN_W // 2 - ft.get_width() // 2, 512))

    def begin_seed_run(self):
        t = (self.seed_text or '').strip()
        if not t:
            t = str(random.randint(1, 999999))
        self.seed_text = t[:20]
        self.seed_value = seed_hash(self.seed_text)
        keyboard_on(self, False)
        self.start('seedmap')

    def handle_seed(self, ev):
        if ev.type == pygame.TEXTINPUT:
            t = ev.text.replace('\n', '').replace('\r', '')
            if t:
                self.seed_text = (self.seed_text + t)[:20]
            return
        if ev.type == pygame.KEYDOWN:
            if ev.key in (pygame.K_RETURN, pygame.K_KP_ENTER):
                self.begin_seed_run()
            elif ev.key == pygame.K_ESCAPE:
                keyboard_on(self, False)
                self.scene = 'menu'
            elif ev.key == pygame.K_BACKSPACE:
                self.seed_text = self.seed_text[:-1]
            elif ev.key == pygame.K_v and (pygame.key.get_mods() & pygame.KMOD_CTRL):
                try:
                    pygame.scrap.init()
                    raw = pygame.scrap.get(pygame.SCRAP_TEXT)
                    if raw:
                        add = raw.decode('utf-8', 'ignore').replace('\x00', '').strip()
                        self.seed_text = (self.seed_text + add)[:20]
                except Exception:
                    pass
            return
        if ev.type == pygame.MOUSEBUTTONDOWN and ev.button == 1:
            for act, r in getattr(self, 'seed_rects', {}).items():
                if r.collidepoint(ev.pos):
                    if act == 'go':
                        self.begin_seed_run()
                    elif act == 'rand':
                        self.seed_text = str(random.randint(1, 999999))
                    else:
                        keyboard_on(self, False)
                        self.scene = 'menu'
                    return

    # --- 挑战模式 ---
    def draw_challenge(self):
        s = self.screen
        s.fill((16, 20, 24))
        for col in range(WIN_W // TILE + 1):
            for row in range(ROWS):
                c = (26, 34, 30) if (col + row) % 2 == 0 else (23, 30, 27)
                pygame.draw.rect(s, c, (col * TILE, row * TILE, TILE, TILE))
        veil = pygame.Surface((WIN_W, WIN_H), pygame.SRCALPHA)
        veil.fill((6, 10, 8, 120))
        s.blit(veil, (0, 0))
        t1 = self.f4.render('挑战模式', True, (246, 214, 140))
        s.blit(t1, (WIN_W // 2 - t1.get_width() // 2, 36))
        t2 = self.f1.render('选一种规则，战役照常打 60 波', True, (150, 164, 152))
        s.blit(t2, (WIN_W // 2 - t2.get_width() // 2, 96))

        mx, my = pygame.mouse.get_pos()
        self.chal_rects = []
        y = 132
        for i, (key, name, desc, mods) in enumerate(CHALLENGES):
            r = pygame.Rect(WIN_W // 2 - 230, y, 460, 66)
            self.chal_rects.append((r, key))
            hov = r.collidepoint(mx, my) or self.chal_sel == i
            bg = (44, 62, 74) if hov else (24, 30, 34)
            pygame.draw.rect(s, bg, r, border_radius=10)
            pygame.draw.rect(s, (120, 200, 240) if hov else (56, 72, 84), r, 2,
                             border_radius=10)
            lb = self.f2.render(name, True, (236, 244, 250) if hov else (186, 196, 204))
            s.blit(lb, (r.x + 24, r.y + 6))
            ds = self.f1.render(desc, True, (136, 156, 168))
            s.blit(ds, (r.x + 24, r.y + 36))
            if hov:
                pygame.draw.polygon(s, (120, 200, 240),
                                    [(r.right - 30, r.centery - 9),
                                     (r.right - 17, r.centery),
                                     (r.right - 30, r.centery + 9)])
            y += 74
        ft = self.f1.render('↑ ↓ 选择   Enter 开打   Esc 返回菜单', True, (104, 120, 110))
        s.blit(ft, (WIN_W // 2 - ft.get_width() // 2, 552))

    def handle_challenge(self, ev):
        n = len(CHALLENGES)
        if ev.type == pygame.KEYDOWN:
            if ev.key in (pygame.K_UP, pygame.K_w):
                self.chal_sel = (self.chal_sel - 1) % n
            elif ev.key in (pygame.K_DOWN, pygame.K_s):
                self.chal_sel = (self.chal_sel + 1) % n
            elif ev.key in (pygame.K_RETURN, pygame.K_KP_ENTER, pygame.K_SPACE):
                self.challenge = CHALLENGES[self.chal_sel][0]
                self.start('campaign')
            elif ev.key == pygame.K_ESCAPE:
                self.scene = 'menu'
            elif pygame.K_1 <= ev.key < pygame.K_1 + n:
                self.chal_sel = ev.key - pygame.K_1
                self.challenge = CHALLENGES[self.chal_sel][0]
                self.start('campaign')
        elif ev.type == pygame.MOUSEMOTION:
            for i, (r, key) in enumerate(getattr(self, 'chal_rects', [])):
                if r.collidepoint(ev.pos):
                    self.chal_sel = i
        elif ev.type == pygame.MOUSEBUTTONDOWN and ev.button == 1:
            for i, (r, key) in enumerate(getattr(self, 'chal_rects', [])):
                if r.collidepoint(ev.pos):
                    self.challenge = key
                    self.start('campaign')
                    break
            else:
                self.scene = 'menu'

    # --- 技能树 ---
    def draw_skilltree(self):
        s = self.screen
        s.fill((14, 18, 24))
        s.fill((16, 20, 26))
        for col in range(WIN_W // TILE + 1):
            for row in range(ROWS):
                c = (25, 29, 36) if (col + row) % 2 == 0 else (22, 26, 32)
                pygame.draw.rect(s, c, (col * TILE, row * TILE, TILE, TILE))
        veil = pygame.Surface((WIN_W, WIN_H), pygame.SRCALPHA)
        veil.fill((4, 6, 10, 140))
        s.blit(veil, (0, 0))
        t1 = self.f4.render('技 能 树', True, (250, 224, 150))
        s.blit(t1, (WIN_W // 2 - t1.get_width() // 2, 30))
        pts = int(self.profile.get('pts', 0) or 0)
        p1 = self.f2.render('可用技能点 %d' % pts, True, GOLD if pts else TEXT_DIM)
        s.blit(p1, (WIN_W // 2 - p1.get_width() // 2, 82))

        mx, my = pygame.mouse.get_pos()
        self.tree_rects = []
        y = 116
        for i, (key, name, desc, maxlv, per) in enumerate(SKILL_TREE):
            lv = self.skill_lv(key)
            r = pygame.Rect(WIN_W // 2 - 250, y, 500, 68)
            self.tree_rects.append((r, key))
            hov = r.collidepoint(mx, my) or self.tree_sel == i
            full = lv >= maxlv
            bg = (48, 58, 46) if full else ((44, 62, 74) if hov else (24, 30, 34))
            pygame.draw.rect(s, bg, r, border_radius=10)
            pygame.draw.rect(s, (150, 226, 170) if full else
                             ((120, 200, 240) if hov else (56, 72, 84)),
                             r, 2, border_radius=10)
            lb = self.f2.render('%s  Lv.%d/%d' % (name, lv, maxlv), True,
                                (238, 246, 232) if hov or full else (188, 198, 204))
            s.blit(lb, (r.x + 22, r.y + 6))
            ds = self.f1.render(desc, True, (134, 154, 148))
            s.blit(ds, (r.x + 22, r.y + 38))
            # 等级小方块
            for k in range(maxlv):
                bx = r.right - 28 - (maxlv - k) * 16
                by = r.y + 30
                pygame.draw.rect(s, (130, 210, 150) if k < lv else (52, 60, 66),
                                 (bx, by, 12, 12), border_radius=3)
            tip = '+' if not full else '满'
            tc = GOLD if (not full and pts > 0) else TEXT_DIM
            tp = self.f1.render(tip, True, tc)
            s.blit(tp, (r.right - 20, r.y + 8))
            y += 76
        ft = self.f1.render('↑ ↓ 选择   Enter / 点击 加点   Esc 返回菜单', True, (104, 120, 110))
        s.blit(ft, (WIN_W // 2 - ft.get_width() // 2, 556))

    def handle_skilltree(self, ev):
        n = len(SKILL_TREE)

        def add(key):
            pts = int(self.profile.get('pts', 0) or 0)
            lv = self.skill_lv(key)
            maxlv = dict((k, m) for k, _n, _d, m, _v in SKILL_TREE)[key]
            if pts <= 0:
                self.toast('技能点不够，打一局再来', DANGER)
                return
            if lv >= maxlv:
                self.toast('这个已经满级了', TEXT_DIM)
                return
            tree = self.profile.setdefault('skill', {})
            tree[key] = lv + 1
            self.profile['pts'] = pts - 1
            save_profile(self.profile)
            self.sfx.play('upgrade', 0.06)
            self.toast('%s 升到 Lv.%d' % (SKILL_NAME[key], lv + 1), OK)

        if ev.type == pygame.KEYDOWN:
            if ev.key in (pygame.K_UP, pygame.K_w):
                self.tree_sel = (self.tree_sel - 1) % n
            elif ev.key in (pygame.K_DOWN, pygame.K_s):
                self.tree_sel = (self.tree_sel + 1) % n
            elif ev.key in (pygame.K_RETURN, pygame.K_KP_ENTER, pygame.K_SPACE):
                add(SKILL_TREE[self.tree_sel][0])
            elif ev.key == pygame.K_ESCAPE:
                self.scene = 'menu'
        elif ev.type == pygame.MOUSEMOTION:
            for i, (r, key) in enumerate(getattr(self, 'tree_rects', [])):
                if r.collidepoint(ev.pos):
                    self.tree_sel = i
        elif ev.type == pygame.MOUSEBUTTONDOWN and ev.button == 1:
            for i, (r, key) in enumerate(getattr(self, 'tree_rects', [])):
                if r.collidepoint(ev.pos):
                    self.tree_sel = i
                    add(key)
                    break
            else:
                self.scene = 'menu'

    # --- 设置（BGM / 音量） ---
    def draw_settings(self):
        s = self.screen
        s.fill((16, 20, 26))
        for col in range(WIN_W // TILE + 1):
            for row in range(ROWS):
                c = (26, 30, 36) if (col + row) % 2 == 0 else (23, 27, 33)
                pygame.draw.rect(s, c, (col * TILE, row * TILE, TILE, TILE))
        veil = pygame.Surface((WIN_W, WIN_H), pygame.SRCALPHA)
        veil.fill((4, 6, 10, 140))
        s.blit(veil, (0, 0))
        t1 = self.f4.render('设 置', True, (232, 240, 250))
        s.blit(t1, (WIN_W // 2 - t1.get_width() // 2, 70))

        card = pygame.Rect(WIN_W // 2 - 250, 118, 500, 430)
        pygame.draw.rect(s, (26, 32, 38), card, border_radius=12)
        pygame.draw.rect(s, (72, 92, 104), card, 2, border_radius=12)
        mx, my = pygame.mouse.get_pos()

        # 总音量滑条
        s.blit(self.f2.render('总音量  %d%%' % int(self.sfx.master * 100), True,
                              (222, 234, 244)), (card.x + 26, card.y + 22))
        self.vol_rect = pygame.Rect(card.x + 26, card.y + 58, card.w - 52, 14)
        pygame.draw.rect(s, (44, 52, 60), self.vol_rect, border_radius=7)
        kx = self.vol_rect.x + int(self.vol_rect.w * self.sfx.master)
        pygame.draw.rect(s, (120, 200, 160), (self.vol_rect.x, self.vol_rect.y,
                                             kx - self.vol_rect.x, self.vol_rect.h),
                         border_radius=7)
        pygame.draw.circle(s, (230, 250, 240), (kx, self.vol_rect.centery), 9)
        pygame.draw.circle(s, (60, 90, 76), (kx, self.vol_rect.centery), 9, 1)

        # BGM 开关
        self.bgm_rect = pygame.Rect(card.x + 26, card.y + 100, card.w - 52, 40)
        on = self.sfx.music_on
        hov = self.bgm_rect.collidepoint(mx, my)
        pygame.draw.rect(s, (42, 74, 58) if on else (40, 44, 50), self.bgm_rect, border_radius=8)
        pygame.draw.rect(s, (130, 210, 160) if on else (78, 86, 96), self.bgm_rect, 1,
                         border_radius=8)
        s.blit(self.f2.render('背景音乐：%s' % ('开' if on else '关'), True,
                              (222, 246, 230) if on else TEXT_DIM),
               (self.bgm_rect.x + 16, self.bgm_rect.y + 9))
        dtxt = self.f0.render('点击切换 · 进游戏自动播放', True, (130, 150, 140))
        s.blit(dtxt, (self.bgm_rect.right - 16 - dtxt.get_width(),
                      self.bgm_rect.y + 14))

        # 音效开关
        self.sfx_rect = pygame.Rect(card.x + 26, card.y + 152, card.w - 52, 40)
        on2 = not self.sfx.mute
        pygame.draw.rect(s, (42, 74, 58) if on2 else (40, 44, 50), self.sfx_rect, border_radius=8)
        pygame.draw.rect(s, (130, 210, 160) if on2 else (78, 86, 96), self.sfx_rect, 1,
                         border_radius=8)
        s.blit(self.f2.render('音效：%s' % ('开' if on2 else '关'), True,
                              (222, 246, 230) if on2 else TEXT_DIM),
               (self.sfx_rect.x + 16, self.sfx_rect.y + 9))
        dtxt2 = self.f0.render('点击切换 · 游戏里按 S 也能开关', True, (130, 150, 140))
        s.blit(dtxt2, (self.sfx_rect.right - 16 - dtxt2.get_width(),
                       self.sfx_rect.y + 14))

        ft = self.f1.render('拖动滑条调音量 · Esc 返回菜单', True, (110, 126, 118))
        s.blit(ft, (WIN_W // 2 - ft.get_width() // 2, 570))

        def row(yy, label, value, hint, on, rect_name):
            r = pygame.Rect(card.x + 26, yy, card.w - 52, 34)
            setattr(self, rect_name, r)
            h = r.collidepoint(mx, my)
            pygame.draw.rect(s, (42, 74, 58) if on else (38, 42, 48), r, border_radius=8)
            pygame.draw.rect(s, (130, 210, 160) if on else (72, 82, 92), r, 1,
                             border_radius=8)
            lt = self.f1.render(label, True, (222, 246, 230) if on else (200, 210, 206))
            s.blit(lt, (r.x + 14, r.y + 7))
            ht = self.f0.render(hint, True, (118, 136, 126))
            s.blit(ht, (r.x + 20 + lt.get_width(), r.y + 10))
            vt = self.f1.render(value, True, (250, 216, 140) if on else (206, 214, 220))
            s.blit(vt, (r.right - 14 - vt.get_width(), r.y + 7))
            return r

        # 分辨率 / 全屏 / 粒子
        ri = int(self.profile.get('res', 0) or 0)
        res_lbl, res_k = RES_STEPS[ri][1], RES_STEPS[ri][0]
        row(card.y + 202, '窗口尺寸', '%s · %d×%d' % (
            res_lbl, int(WIN_W * res_k), int(WIN_H * res_k)),
            '点一下换档', True, 'res_rect')
        isfull = bool(self.profile.get('full'))
        row(card.y + 244, '全屏', '开' if isfull else '关',
            'F11', isfull, 'full_rect')
        pon = bool(int(self.profile.get('particles', 1) or 0))
        row(card.y + 286, '粒子特效', '开' if pon else '关',
            '关掉更省 CPU', pon, 'part_rect')

        # 存档导出 / 导入（没有 tkinter，走固定文件名的中转文件）
        bw = (card.w - 52 - 12) // 2
        self.export_rect = pygame.Rect(card.x + 26, card.y + 330, bw, 44)
        self.import_rect = pygame.Rect(self.export_rect.right + 12, card.y + 330, bw, 44)
        for rr, lbl, hint in ((self.export_rect, '导出存档', '→ save_export.json'),
                              (self.import_rect, '导入存档', '← save_import.json')):
            hv = rr.collidepoint(mx, my)
            pygame.draw.rect(s, (52, 86, 66) if hv else (38, 50, 44), rr, border_radius=8)
            pygame.draw.rect(s, (150, 226, 176) if hv else (84, 112, 96), rr, 1,
                             border_radius=8)
            s.blit(self.f1.render(lbl, True, (232, 248, 238)), (rr.x + 14, rr.y + 4))
            s.blit(self.f0.render(hint, True, (128, 150, 138)), (rr.x + 14, rr.y + 25))
        msg = getattr(self, 'set_msg', '')
        if msg:
            mt = self.f0.render(msg, True, GOLD)
            s.blit(mt, (WIN_W // 2 - mt.get_width() // 2, card.y + 380))
        tip = self.f0.render('存档目录：%APPDATA%\\TowerDefense（两个文件都放这儿）',
                             True, (104, 120, 110))
        s.blit(tip, (WIN_W // 2 - tip.get_width() // 2, card.bottom - 18))

    def set_display(self, res=None, full=None):
        """切换窗口尺寸 / 全屏，重建立即生效并存进存档。"""
        try:
            self.screen = apply_display(res, full)
        except Exception:
            return
        if res is not None:
            self.profile['res'] = int(VIEW['res'])
        if full is not None:
            self.profile['full'] = 1 if VIEW['full'] else 0
        save_profile(self.profile)

    def toggle_fullscreen(self):
        self.set_display(full=not bool(self.profile.get('full')))
        self.toast('全屏：%s' % ('开' if self.profile.get('full') else '关'), TEXT_DIM)

    def handle_settings(self, ev):
        if ev.type == pygame.KEYDOWN:
            if ev.key == pygame.K_ESCAPE:
                self.scene = 'menu'
            elif ev.key == pygame.K_LEFT:
                self.sfx.master = max(0.0, round(self.sfx.master - 0.1, 2))
                self.sfx.apply_music()
            elif ev.key == pygame.K_RIGHT:
                self.sfx.master = min(1.0, round(self.sfx.master + 0.1, 2))
                self.sfx.apply_music()
        elif ev.type == pygame.MOUSEBUTTONDOWN and ev.button == 1:
            mx, my = ev.pos
            if getattr(self, 'vol_rect', None) and \
                    self.vol_rect.inflate(0, 16).collidepoint(mx, my):
                self.vol_drag = True
                self.set_vol(mx)
                return
            if getattr(self, 'bgm_rect', None) and self.bgm_rect.collidepoint(mx, my):
                self.sfx.music_on = not self.sfx.music_on
                self.profile['bgm'] = 1 if self.sfx.music_on else 0
                save_profile(self.profile)
                self.sfx.apply_music()
                return
            if getattr(self, 'sfx_rect', None) and self.sfx_rect.collidepoint(mx, my):
                self.sfx.mute = not self.sfx.mute
                self.profile['mute'] = 1 if self.sfx.mute else 0
                save_profile(self.profile)
                return
            if getattr(self, 'res_rect', None) and self.res_rect.collidepoint(mx, my):
                nxt = (int(self.profile.get('res', 0) or 0) + 1) % len(RES_STEPS)
                self.set_display(res=nxt)
                self.toast('窗口 %s' % RES_STEPS[nxt][1], TEXT_DIM)
                return
            if getattr(self, 'full_rect', None) and self.full_rect.collidepoint(mx, my):
                self.toggle_fullscreen()
                return
            if getattr(self, 'part_rect', None) and self.part_rect.collidepoint(mx, my):
                self.profile['particles'] = 0 if int(self.profile.get('particles', 1) or 0) else 1
                save_profile(self.profile)
                if not self.profile['particles']:
                    self.particles = []
                self.toast('粒子特效：%s' % ('开' if self.profile['particles'] else '关'),
                           TEXT_DIM)
                return
            if getattr(self, 'export_rect', None) and self.export_rect.collidepoint(mx, my):
                self.export_save()
                return
            if getattr(self, 'import_rect', None) and self.import_rect.collidepoint(mx, my):
                self.import_save()
                return
            self.scene = 'menu'
        elif ev.type == pygame.MOUSEMOTION and getattr(self, 'vol_drag', False):
            self.set_vol(ev.pos[0])
        elif ev.type == pygame.MOUSEBUTTONUP:
            self.vol_drag = False

    def export_save(self):
        """把当前总存档复制成 save_export.json（存档目录里），方便备份/换电脑。"""
        try:
            os.makedirs(SAVE_DIR, exist_ok=True)
            save_profile(self.profile)
            dst = os.path.join(SAVE_DIR, 'save_export.json')
            with open(SAVE_PATH, 'r', encoding='utf-8') as f:
                data = f.read()
            with open(dst, 'w', encoding='utf-8') as f:
                f.write(data)
            self.set_msg = '已导出 save_export.json（%d 字节）' % len(data.encode('utf-8'))
        except Exception as e:
            self.set_msg = '导出失败：%s' % e

    def import_save(self):
        """把存档目录里的 save_import.json 覆盖成当前存档。"""
        src = os.path.join(SAVE_DIR, 'save_import.json')
        if not os.path.isfile(src):
            self.set_msg = '没找到 save_import.json，先把它放进存档目录'
            return
        try:
            with open(src, 'r', encoding='utf-8') as f:
                d = json.load(f)
            if not isinstance(d, dict):
                raise ValueError('不是存档格式')
            with open(SAVE_PATH, 'w', encoding='utf-8') as f:
                json.dump(d, f, ensure_ascii=False)
            self.profile = load_profile()
            self.best = int(self.profile.get('endless_best') or 0)
            self.sfx.mute = bool(int(self.profile.get('mute', 0) or 0))
            self.set_msg = '已导入：成就 %d 项 · 无尽最佳 %d 波' % (
                len(self.profile['achv']), self.best)
        except Exception as e:
            self.set_msg = '导入失败：%s' % e

    def set_vol(self, mx):
        if not getattr(self, 'vol_rect', None):
            return
        t = (mx - self.vol_rect.x) / float(max(1, self.vol_rect.w))
        self.sfx.master = max(0.0, min(1.0, round(t, 2)))
        self.sfx.apply_music()
        self.profile['vol'] = self.sfx.master
        save_profile(self.profile)

    # --- 记录榜 ---
    def rec_tabs(self):
        """记录榜顶部两个切换按钮：成绩 / 成就。"""
        s = self.screen
        mx, my = pygame.mouse.get_pos()
        cur = int(getattr(self, 'rec_tab', 0) or 0)
        self.rec_tab_rects = []
        out = []
        for i, label in enumerate(('成绩', '成就')):
            r = pygame.Rect(WIN_W - 182 + i * 82, 26, 76, 26)
            self.rec_tab_rects.append((r, i))
            on = (i == cur)
            hov = r.collidepoint(mx, my)
            pygame.draw.rect(s, (44, 68, 56) if on else ((34, 40, 36) if hov else (24, 30, 26)),
                             r, border_radius=8)
            pygame.draw.rect(s, (120, 226, 168) if on else (58, 72, 64), r, 1,
                             border_radius=8)
            t = self.f1.render(label, True, (232, 248, 240) if on else (150, 166, 156))
            s.blit(t, (r.centerx - t.get_width() // 2, r.y + 6))
            out.append((r, i))
        return out

    def achv_progress(self, key):
        """成就进度：(当前, 目标)，取不到的返回 None。"""
        st = self.profile.get('stats') or {}
        rec = self.profile.get('rec') or {}

        def gv(d, k, sub=None):
            v = (d or {}).get(k)
            if sub is not None:
                v = (v or {}).get(sub)
            return int(v or 0)

        if key == 'kills_1000':
            return (gv(st, 'kills'), 1000)
        best = int(self.profile.get('endless_best') or 0)
        if key == 'endless30':
            return (best, 30)
        if key == 'endless100':
            return (best, 100)
        if key == 'endless200':
            return (best, 200)
        if key == 'endless500':
            return (best, 500)
        if key == 'region30':
            return (gv(st, 'best_region'), 30)
        if key == 'region100':
            return (gv(st, 'best_region'), 100)
        if key == 'seed50':
            return (gv(st, 'seed_best'), 50)
        if key == 'doom5000':
            return (gv(st, 'doom_kills'), 5000)
        if key == 'boss10':
            return (gv(st, 'boss'), 10)
        if key == 'builder':
            return (gv(st, 'best_towers'), 30)
        if key == 'author':
            return (gv(st, 'custom_win') + gv(rec, 'custom', 'wins'), 1)
        if key == 'first_win':
            return (gv(rec, 'campaign', 'wins'), 1)
        if key == 'perfect':
            return (gv(st, 'perfect') + gv(rec, 'campaign', 'perfect'), 1)
        if key == 'rich':
            return None
        return None

    def draw_achv_page(self):
        s = self.screen
        s.fill((16, 20, 24))
        for col in range(WIN_W // TILE + 1):
            for row in range(ROWS):
                c = (26, 34, 30) if (col + row) % 2 == 0 else (23, 30, 27)
                pygame.draw.rect(s, c, (col * TILE, row * TILE, TILE, TILE))
        veil = pygame.Surface((WIN_W, WIN_H), pygame.SRCALPHA)
        veil.fill((6, 10, 8, 130))
        s.blit(veil, (0, 0))
        t1 = self.f4.render('成  就', True, (246, 214, 140))
        s.blit(t1, (WIN_W // 2 - t1.get_width() // 2, 24))
        self.rec_tabs()
        got = self.profile.get('achv') or []
        n_got = len(got)
        head = self.f1.render('已解锁 %d / %d · %s' % (
            n_got, len(ACHV), '全部拿齐了！' if n_got >= len(ACHV) else '继续加油'),
            True, (150, 166, 156))
        s.blit(head, (WIN_W // 2 - head.get_width() // 2, 92))
        y0 = 108
        n = len(ACHV)
        cols = 2 if n > 9 else 1
        per = (n + cols - 1) // cols
        for i, (key, name, desc) in enumerate(ACHV):
            un = key in got
            ci, ri = i // per, i % per
            if cols == 2:
                x = WIN_W // 2 - 560 + ci * 567
                cw = 555
            else:
                x = WIN_W // 2 - 300
                cw = 600
            y = y0 + ri * 53
            r = pygame.Rect(x, y, cw, 48)
            pygame.draw.rect(s, (30, 46, 36) if un else (22, 26, 24), r, border_radius=8)
            pygame.draw.rect(s, (110, 200, 150) if un else (48, 56, 50), r, 1,
                             border_radius=8)
            # 左边图标：解锁是勾，没解锁是锁孔
            cx, cy = r.x + 24, r.centery
            if un:
                pygame.draw.circle(s, (120, 220, 160), (cx, cy), 11)
                pygame.draw.lines(s, (16, 30, 22), False,
                                  [(cx - 5, cy), (cx - 1, cy + 4), (cx + 6, cy - 5)], 3)
            else:
                pygame.draw.circle(s, (52, 60, 54), (cx, cy), 11)
                pygame.draw.circle(s, (96, 106, 98), (cx, cy), 11, 1)
                pygame.draw.circle(s, (96, 106, 98), (cx, cy - 1), 3, 1)
            nm = self.f2.render(name, True, (232, 244, 236) if un else (128, 138, 132))
            s.blit(nm, (r.x + 46, r.y + 3))
            pr = None if un else self.achv_progress(key)
            line = desc
            if pr:
                cur, goal = pr
                line = '%s · %s / %s' % (desc, min(cur, goal), goal)
            ds = self.f1.render(line, True, (146, 166, 152) if un else (100, 110, 104))
            s.blit(ds, (r.x + 46, r.y + 27))
            tag = self.f1.render('已解锁' if un else '未解锁', True,
                                 (130, 226, 172) if un else (110, 118, 112))
            s.blit(tag, (r.right - 16 - tag.get_width(), r.y + 16))
        ft = self.f1.render('Tab 切换成绩/成就 · Esc / 点击空白返回菜单', True, (104, 120, 110))
        s.blit(ft, (WIN_W // 2 - ft.get_width() // 2, 556))

    def draw_records(self):
        if int(getattr(self, 'rec_tab', 0) or 0) == 1:
            self.draw_achv_page()
            return
        s = self.screen
        s.fill((16, 20, 24))
        for col in range(WIN_W // TILE + 1):
            for row in range(ROWS):
                c = (26, 34, 30) if (col + row) % 2 == 0 else (23, 30, 27)
                pygame.draw.rect(s, c, (col * TILE, row * TILE, TILE, TILE))
        veil = pygame.Surface((WIN_W, WIN_H), pygame.SRCALPHA)
        veil.fill((6, 10, 8, 130))
        s.blit(veil, (0, 0))
        t1 = self.f4.render('记录榜', True, (246, 214, 140))
        s.blit(t1, (WIN_W // 2 - t1.get_width() // 2, 28))
        rec = self.profile.get('rec') or {}

        def line(y, name, d, extra=''):
            r = pygame.Rect(WIN_W // 2 - 300, y, 600, 34)
            pygame.draw.rect(s, (24, 30, 34), r, border_radius=6)
            pygame.draw.rect(s, (56, 72, 84), r, 1, border_radius=6)
            s.blit(self.f2.render(name, True, TEXT), (r.x + 14, r.y + 6))
            if d:
                txt = '最佳 %d 波 · 通关 %d 次' % (int(d.get('best_wave', 0)),
                                                int(d.get('wins', 0)))
                if d.get('best_lives'):
                    txt += ' · 剩 %d 命' % int(d['best_lives'])
                if d.get('best_time'):
                    txt += ' · 最快 %.0fs' % float(d['best_time'])
            else:
                txt = '还没打过'
            s.blit(self.f1.render(txt + extra, True, (170, 186, 178)),
                   (r.right - 14 - self.f1.size(txt + extra)[0], r.y + 9))

        y = 92
        line(y, '战役模式', rec.get('campaign'))
        y += 40
        for key, name, _desc, _mods in CHALLENGES:
            if key == 'none':
                continue
            line(y, '挑战 · ' + name, rec.get('chal:' + key))
            y += 40
        line(y, '自定义关卡', rec.get('custom'))
        y += 40
        # 无尽（沿用旧榜）
        top = self.profile.get('endless_top') or []
        r = pygame.Rect(WIN_W // 2 - 300, y, 600, 34)
        pygame.draw.rect(s, (24, 30, 34), r, border_radius=6)
        pygame.draw.rect(s, (56, 72, 84), r, 1, border_radius=6)
        s.blit(self.f2.render('无尽模式', True, TEXT), (r.x + 14, r.y + 6))
        t = '最佳 %d 波' % self.best
        if top:
            t += ' · Top5 ' + ' / '.join(str(x) for x in top)
        s.blit(self.f1.render(t, True, GOLD), (r.right - 14 - self.f1.size(t)[0], r.y + 9))
        y += 40
        # 每日挑战（今天）
        dd = rec.get('daily') or {}
        r = pygame.Rect(WIN_W // 2 - 300, y, 600, 34)
        pygame.draw.rect(s, (24, 30, 34), r, border_radius=6)
        pygame.draw.rect(s, (56, 72, 84), r, 1, border_radius=6)
        s.blit(self.f2.render('每日挑战', True, TEXT), (r.x + 14, r.y + 6))
        if str(dd.get('date') or '') == today_str():
            dtxt = '今日最佳 %d 波 · 跑了 %d 次' % (
                int(dd.get('best', 0) or 0), int(dd.get('runs', 0) or 0))
        else:
            dtxt = '今天还没打 · 种子 %d' % daily_seed()
        s.blit(self.f1.render(dtxt, True, (170, 186, 178)),
               (r.right - 14 - self.f1.size(dtxt)[0], r.y + 9))
        y += 48
        emph = self.f1.render('每局结束自动记录（无尽按最高波次）', True, (120, 136, 128))
        s.blit(emph, (WIN_W // 2 - emph.get_width() // 2, y))
        self.rec_tabs()
        ft = self.f1.render('Tab 切换成就 · Esc / 点击 返回菜单', True, (104, 120, 110))
        s.blit(ft, (WIN_W // 2 - ft.get_width() // 2, 556))

    def handle_records(self, ev):
        if ev.type == pygame.KEYDOWN:
            if ev.key == pygame.K_TAB:
                self.rec_tab = 0 if int(getattr(self, 'rec_tab', 0) or 0) == 1 else 1
                return
            if ev.key in (pygame.K_ESCAPE, pygame.K_RETURN, pygame.K_KP_ENTER):
                self.scene = 'menu'
        elif ev.type == pygame.MOUSEBUTTONDOWN and ev.button == 1:
            for r, i in getattr(self, 'rec_tab_rects', []):
                if r.collidepoint(ev.pos):
                    self.rec_tab = i
                    return
            self.scene = 'menu'

    # --- 存档槽 ---
    def draw_saves(self):
        s = self.screen
        s.fill((16, 20, 24))
        for col in range(WIN_W // TILE + 1):
            for row in range(ROWS):
                c = (26, 34, 30) if (col + row) % 2 == 0 else (23, 30, 27)
                pygame.draw.rect(s, c, (col * TILE, row * TILE, TILE, TILE))
        veil = pygame.Surface((WIN_W, WIN_H), pygame.SRCALPHA)
        veil.fill((6, 10, 8, 130))
        s.blit(veil, (0, 0))
        t1 = self.f4.render('继续上局', True, (152, 255, 200))
        s.blit(t1, (WIN_W // 2 - t1.get_width() // 2, 34))
        s.blit(self.f1.render('三个槽位，每清一波自动保存', True, (150, 164, 152)),
               (WIN_W // 2 - 110, 96))
        info = self.slot_info()
        mx, my = pygame.mouse.get_pos()
        self.save_rects = []
        y = 130
        for i in range(RUN_SLOTS):
            d = info[i]
            r = pygame.Rect(WIN_W // 2 - 260, y, 520, 92)
            self.save_rects.append((r, i))
            hov = r.collidepoint(mx, my) or getattr(self, 'save_sel', 0) == i
            bg = (38, 56, 46) if (hov and d) else ((30, 36, 32) if d else (22, 26, 24))
            pygame.draw.rect(s, bg, r, border_radius=10)
            pygame.draw.rect(s, (120, 210, 160) if hov and d else (58, 76, 66), r, 2,
                             border_radius=10)
            s.blit(self.f2.render('槽位 %d' % (i + 1), True, TEXT if d else TEXT_DIM),
                   (r.x + 20, r.y + 10))
            if not d:
                s.blit(self.f1.render('空', True, (96, 106, 100)), (r.x + 20, r.y + 44))
            else:
                mode = str(d.get('mode') or 'campaign')
                nm = {'campaign': '战役', 'endless': '无尽', 'custom': '自定义',
                      'seedmap': '种子', 'daily': '每日挑战'}.get(mode, mode)
                if mode == 'campaign' and d.get('challenge') not in (None, '', 'none'):
                    nm += ' · ' + str(d.get('challenge'))
                ln = '第 %d 波 · %d 金 · %d 命 · 塔 %d 座' % (
                    int(d.get('wave', 0)) + 1, int(d.get('money', 0)),
                    int(d.get('lives', 0)), len(d.get('towers') or []))
                s.blit(self.f1.render(nm, True, (200, 230, 210)), (r.x + 20, r.y + 36))
                s.blit(self.f1.render(ln, True, (150, 166, 156)), (r.x + 20, r.y + 58))
                sv = str(d.get('saved') or '')
                if sv:
                    s.blit(self.f0.render('存于 ' + sv, True, (110, 124, 116)),
                           (r.right - 20 - self.f0.size('存于 ' + sv)[0], r.y + 12))
            y += 104
        ft = self.f1.render('↑ ↓ 选择  Enter 继续  D 删除该槽  Esc 返回', True, (104, 120, 110))
        s.blit(ft, (WIN_W // 2 - ft.get_width() // 2, 500))

    def handle_saves(self, ev):
        info = self.slot_info()
        if ev.type == pygame.KEYDOWN:
            if ev.key in (pygame.K_UP, pygame.K_w):
                self.save_sel = (getattr(self, 'save_sel', 0) - 1) % RUN_SLOTS
            elif ev.key in (pygame.K_DOWN, pygame.K_s):
                self.save_sel = (getattr(self, 'save_sel', 0) + 1) % RUN_SLOTS
            elif ev.key in (pygame.K_RETURN, pygame.K_KP_ENTER, pygame.K_SPACE):
                self.open_slot(getattr(self, 'save_sel', 0), info)
            elif ev.key == pygame.K_ESCAPE:
                self.scene = 'menu'
            elif ev.key == pygame.K_d:
                i = getattr(self, 'save_sel', 0)
                try:
                    p = run_path(i)
                    if os.path.exists(p):
                        os.remove(p)
                    if i == 0 and os.path.exists(RUN_PATH):
                        os.remove(RUN_PATH)
                    self.toast('槽位 %d 已删除' % (i + 1), TEXT_DIM)
                except Exception:
                    pass
            elif pygame.K_1 <= ev.key <= pygame.K_3:
                self.open_slot(ev.key - pygame.K_1, info)
        elif ev.type == pygame.MOUSEMOTION:
            for r, i in getattr(self, 'save_rects', []):
                if r.collidepoint(ev.pos):
                    self.save_sel = i
        elif ev.type == pygame.MOUSEBUTTONDOWN and ev.button == 1:
            for r, i in getattr(self, 'save_rects', []):
                if r.collidepoint(ev.pos):
                    self.open_slot(i, info)
                    break

    def open_slot(self, i, info=None):
        info = info if info is not None else self.slot_info()
        if not info[i]:
            self.toast('槽位 %d 是空的' % (i + 1), TEXT_DIM)
            return
        self.slot = i
        self.resume_run(i)

    # --- 遗物 / 事件抉择面板 ---
    def draw_choice(self):
        s = self.screen
        ov = pygame.Surface((WIN_W, WIN_H), pygame.SRCALPHA)
        ov.fill((4, 6, 8, 185))
        s.blit(ov, (0, 0))
        title = self.f3.render(getattr(self, 'choice_title', '抉择'), True, GOLD)
        s.blit(title, (WIN_W // 2 - title.get_width() // 2, 92))
        s.blit(self.f1.render('1 / 2 / 3 或点击选择  ·  自动模式下会自动选', True,
                              (150, 164, 152)),
               (WIN_W // 2 - 168, 130))
        opts = getattr(self, 'choice_opts', [])
        n = max(1, len(opts))
        cw, ch, gap = 230, 190, 22
        total = n * cw + (n - 1) * gap
        x0 = WIN_W // 2 - total // 2
        y = 176
        mx, my = pygame.mouse.get_pos()
        self.choice_rects = []
        for i, (key, nm, desc) in enumerate(opts):
            r = pygame.Rect(x0 + i * (cw + gap), y, cw, ch)
            self.choice_rects.append((r, i))
            hov = r.collidepoint(mx, my) or getattr(self, 'choice_sel', 0) == i
            col = {'dmg': (236, 120, 110), 'rate': (240, 190, 100), 'gold': (245, 200, 90),
                   'life': (120, 220, 160), 'rng': (140, 200, 250), 'slow': (150, 200, 220),
                   'disc': (210, 200, 120), 'cool': (170, 180, 250)}.get(key, (180, 220, 200))
            pygame.draw.rect(s, (34, 42, 40) if hov else (24, 30, 28), r, border_radius=12)
            pygame.draw.rect(s, col if hov else (70, 84, 78), r, 2, border_radius=12)
            s.blit(self.f2.render(nm, True, TEXT if hov else (196, 204, 198)),
                   (r.centerx - self.f2.size(nm)[0] // 2, r.y + 16))
            pygame.draw.line(s, (60, 74, 68), (r.x + 24, r.y + 50), (r.right - 24, r.y + 50), 1)
            # 按像素宽度换行显示描述
            line = ''
            yy = r.y + 62
            for ci in desc:
                if self.f1.size(line + ci)[0] > cw - 44:
                    s.blit(self.f1.render(line, True, (176, 192, 182)), (r.x + 22, yy))
                    yy += 22
                    line = ci
                else:
                    line += ci
            if line:
                s.blit(self.f1.render(line, True, (176, 192, 182)), (r.x + 22, yy))
            if key != 'life':
                s.blit(self.f0.render('可叠加', True, (140, 168, 150)), (r.x + 22, r.bottom - 26))
            s.blit(self.f0.render('[%d]' % (i + 1), True, col), (r.right - 34, r.bottom - 24))

    def handle_choice(self, ev):
        opts = getattr(self, 'choice_opts', [])
        n = max(1, len(opts))
        if ev.type == pygame.KEYDOWN:
            if ev.key in (pygame.K_LEFT, pygame.K_a):
                self.choice_sel = (self.choice_sel - 1) % n
            elif ev.key in (pygame.K_RIGHT, pygame.K_d):
                self.choice_sel = (self.choice_sel + 1) % n
            elif ev.key in (pygame.K_RETURN, pygame.K_KP_ENTER, pygame.K_SPACE):
                self.pick_choice(self.choice_sel)
            elif ev.key == pygame.K_ESCAPE:
                self.choice_open = False
            elif pygame.K_1 <= ev.key <= pygame.K_9:
                self.pick_choice(ev.key - pygame.K_1)
        elif ev.type == pygame.MOUSEMOTION:
            for r, i in getattr(self, 'choice_rects', []):
                if r.collidepoint(ev.pos):
                    self.choice_sel = i
        elif ev.type == pygame.MOUSEBUTTONDOWN and ev.button == 1:
            for r, i in getattr(self, 'choice_rects', []):
                if r.collidepoint(ev.pos):
                    self.pick_choice(i)
                    break

    # --- 自定义关卡列表 ---
    def refresh_levels(self):
        self.levels = list_levels()
        self.level_sel = 0
        self.level_scroll = 0
        self.level_del_ask = None

    def load_into_editor(self, lv):
        """把一张已有关卡载入编辑器继续改（保存时原地覆盖）。"""
        self.edit_tiles = set(lv['tiles'])
        self.edit_block = set(lv.get('block') or set())
        self.edit_boost = set(lv.get('boost') or set())
        self.edit_starts = set(lv.get('starts') or set())
        self.edit_exits = set(lv.get('exits') or set())
        self.edit_money = lv.get('money', 250)
        self.edit_waves = lv.get('waves', TOTAL_WAVES)
        self.edit_src = lv.get('path')
        self.name_text = (lv.get('name') or '')[:12]
        self.share_code = ''
        self.editor_recalc()
        self.scene = 'editor'
        self.toast('已打开「%s」，改完点「保存关卡」就地覆盖' % lv.get('name', ''), OK)

    def draw_levels(self):
        s = self.screen
        s.fill((16, 21, 18))
        for col in range(WIN_W // TILE + 1):
            for row in range(ROWS):
                c = (26, 44, 33) if (col + row) % 2 == 0 else (23, 40, 30)
                pygame.draw.rect(s, c, (col * TILE, row * TILE, TILE, TILE))
        veil = pygame.Surface((WIN_W, WIN_H), pygame.SRCALPHA)
        veil.fill((6, 10, 8, 130))
        s.blit(veil, (0, 0))

        title = self.f3.render('自定义关卡', True, (206, 240, 218))
        s.blit(title, (WIN_W // 2 - title.get_width() // 2, 46))
        sub = self.f1.render(
            ('点一个关卡载入编辑器（改完就地覆盖）' if getattr(self, 'levels_pick', 'play') == 'edit'
             else '共 %d 个 · 左键开始 · 点右侧「删除」删掉' % len(getattr(self, 'levels', []))),
            True, (140, 158, 146))
        s.blit(sub, (WIN_W // 2 - sub.get_width() // 2, 84))

        mx, my = pygame.mouse.get_pos()
        levels = getattr(self, 'levels', [])
        self.level_rects = []
        rows = 7
        step = 54
        top = 116
        if not levels:
            tip = self.f2.render('还没有自定义关卡', True, (176, 190, 180))
            s.blit(tip, (WIN_W // 2 - tip.get_width() // 2, 250))
            tip2 = self.f1.render('回到主菜单点「关卡编辑器」画一张吧', True, (130, 146, 136))
            s.blit(tip2, (WIN_W // 2 - tip2.get_width() // 2, 286))
        maxs = max(0, len(levels) - rows)
        self.level_scroll = max(0, min(int(getattr(self, 'level_scroll', 0)), maxs))
        shown = levels[self.level_scroll:self.level_scroll + rows]
        y = top
        for i, lv in enumerate(shown):
            r = pygame.Rect(WIN_W // 2 - 250, y, 500, 48)
            self.level_rects.append((r, lv))
            hov = r.collidepoint(mx, my)
            pygame.draw.rect(s, (40, 62, 50) if hov else (24, 32, 28), r, border_radius=8)
            pygame.draw.rect(s, (110, 220, 160) if hov else (56, 72, 64), r, 2, border_radius=8)
            nm = self.f2.render(lv['name'], True, (234, 244, 238) if hov else (196, 206, 200))
            s.blit(nm, (r.x + 20, r.y + 15))
            mv = lv.get('money', 250)
            cnt = self.f1.render('%d 格路面 · %s 金起手 · %s' % (
                len(lv['tiles']), '∞' if mv is None else int(mv),
                '∞ 波' if lv.get('waves', TOTAL_WAVES) is None else '%d 波' % lv.get('waves')),
                True, (132, 148, 138))
            s.blit(cnt, (r.x + 214, r.y + 19))
            dl = self.f1.render(
                '确认删除' if getattr(self, 'level_del_ask', None) == lv['path'] else '删除',
                True, (255, 120, 120) if getattr(self, 'level_del_ask', None) == lv['path']
                else ((226, 140, 140) if hov else (150, 110, 110)))
            s.blit(dl, (r.right - 8 - dl.get_width(), r.y + 14))
            y += step

        if maxs > 0:
            hint = self.f0.render('滚轮翻页  %d/%d' % (self.level_scroll + 1, maxs + 1),
                                  True, (120, 138, 126))
            s.blit(hint, (WIN_W // 2 - hint.get_width() // 2, WIN_H - 78))

        back = pygame.Rect(WIN_W // 2 - 90, WIN_H - 52, 180, 36)
        self.back_rect = back
        bh = back.collidepoint(mx, my)
        pygame.draw.rect(s, (44, 56, 48) if bh else (28, 34, 30), back, border_radius=8)
        pygame.draw.rect(s, (96, 128, 108), back, 1, border_radius=8)
        bt = self.f1.render('返回菜单 (Esc)', True, (208, 218, 212))
        s.blit(bt, (back.centerx - bt.get_width() // 2, back.y + 9))

    def handle_levels(self, ev):
        if ev.type == pygame.KEYDOWN:
            if ev.key == pygame.K_ESCAPE:
                self.to_menu()
            return
        if ev.type == pygame.MOUSEWHEEL:
            self.level_scroll = max(0, int(getattr(self, 'level_scroll', 0)) - ev.y)
            return
        if ev.type == pygame.MOUSEBUTTONDOWN:
            mx, my = ev.pos
            if getattr(self, 'back_rect', None) and self.back_rect.collidepoint(mx, my):
                self.to_menu()
                return
            for r, lv in getattr(self, 'level_rects', []):
                if not r.collidepoint(mx, my):
                    continue
                if mx > r.right - 70:
                    # 删除：第一次点变成「确认删除」，再点一下才真删
                    if getattr(self, 'level_del_ask', None) == lv['path']:
                        try:
                            os.remove(lv['path'])
                            self.toast('已删除 %s' % lv['file'])
                        except Exception:
                            self.toast('删除失败', DANGER)
                        self.level_del_ask = None
                        self.refresh_levels()
                    else:
                        self.level_del_ask = lv['path']
                        self.toast('再点一次「确认删除」才真的删掉', DANGER)
                else:
                    self.level_del_ask = None
                    if getattr(self, 'levels_pick', 'play') == 'edit':
                        self.levels_pick = 'play'
                        self.load_into_editor(lv)
                    else:
                        self.start('custom', lv)
                        self.return_scene = 'levels'
                return

    # --- 关卡编辑器 ---
    def draw_editor(self):
        s = self.screen
        for col in range(COLS):
            for row in range(ROWS):
                c = GRASS_A if (col + row) % 2 == 0 else GRASS_B
                if (col, row) in self.edit_tiles:
                    c = PATH_A if (col + row) % 2 == 0 else PATH_B
                pygame.draw.rect(s, c, (col * TILE, row * TILE, TILE, TILE))
        for (col, row) in self.edit_tiles:
            for dc, dr in ((1, 0), (-1, 0), (0, 1), (0, -1)):
                if (col + dc, row + dr) not in self.edit_tiles:
                    x, y = col * TILE, row * TILE
                    if dc == 1:
                        pygame.draw.line(s, PATH_EDGE, (x + TILE - 1, y), (x + TILE - 1, y + TILE), 2)
                    elif dc == -1:
                        pygame.draw.line(s, PATH_EDGE, (x, y), (x, y + TILE), 2)
                    elif dr == 1:
                        pygame.draw.line(s, PATH_EDGE, (x, y + TILE - 1), (x + TILE, y + TILE - 1), 2)
                    else:
                        pygame.draw.line(s, PATH_EDGE, (x, y), (x + TILE, y), 2)
        # 预览路线（多起点/多终点都会画出来）
        if getattr(self, 'edit_routes', None):
            for i, rt in enumerate(self.edit_routes):
                pts = [(int(x), int(y)) for x, y in rt]
                if not pts:
                    continue
                ccol = (250, 236, 170) if i == 0 else (200, 226, 186)
                pygame.draw.lines(s, ccol, False, pts, 2 if i == 0 else 1)
                for x, y in pts[1:-1]:
                    pygame.draw.circle(s, ccol, (x, y), 3 if i == 0 else 2)
        # 入口/出口标记
        exits = getattr(self, 'edit_exits', set())
        for (col, row) in self.edit_tiles:
            if col == 0:
                pygame.draw.circle(s, (90, 200, 120), (10, row * TILE + TILE // 2), 7, 2)
            if col == COLS - 1:
                rad = 10 if (col, row) in exits else 6
                colr = (255, 120, 110) if (col, row) in exits else (150, 80, 80)
                pygame.draw.circle(s, colr, (FIELD_W - 10, row * TILE + TILE // 2), rad, 2)
                if (col, row) in exits:
                    cy = row * TILE + TILE // 2
                    pygame.draw.polygon(s, (255, 120, 110),
                                        [(FIELD_W - 24, cy - 5), (FIELD_W - 16, cy),
                                         (FIELD_W - 24, cy + 5)])
        # 手动指定的起点
        for (col, row) in getattr(self, 'edit_starts', set()):
            cx = col * TILE + TILE // 2
            cy = row * TILE + TILE // 2
            pygame.draw.circle(s, (90, 230, 140), (cx, cy), 11, 2)
            pygame.draw.polygon(s, (90, 230, 140),
                                [(cx - 5, cy - 4), (cx + 5, cy), (cx - 5, cy + 4)])

        # 障碍格 / 加成格
        for (col, row) in self.edit_block:
            x, y = col * TILE, row * TILE
            pygame.draw.rect(s, (46, 48, 54), (x + 2, y + 2, TILE - 4, TILE - 4), border_radius=5)
            pygame.draw.line(s, (96, 100, 110), (x + 9, y + 9), (x + TILE - 9, y + TILE - 9), 2)
            pygame.draw.line(s, (96, 100, 110), (x + TILE - 9, y + 9), (x + 9, y + TILE - 9), 2)
        for (col, row) in self.edit_boost:
            x, y = col * TILE, row * TILE
            ov = pygame.Surface((TILE, TILE), pygame.SRCALPHA)
            ov.fill((255, 210, 90, 40))
            s.blit(ov, (x, y))
            pygame.draw.rect(s, (216, 178, 80), (x + 1, y + 1, TILE - 2, TILE - 2), 1)
            pygame.draw.circle(s, (252, 226, 130), (x + TILE // 2, y + TILE // 2), 5, 1)

        # 网格
        for col in range(COLS + 1):
            pygame.draw.line(s, (34, 62, 44), (col * TILE, 0), (col * TILE, FIELD_H))
        mx, my = pygame.mouse.get_pos()
        if mx < FIELD_W:
            col, row = int(mx // TILE), int(my // TILE)
            pygame.draw.rect(s, (255, 255, 255), (col * TILE, row * TILE, TILE, TILE), 1)

        # 面板
        px = FIELD_W
        pygame.draw.rect(s, PANEL_BG, (px, 0, PANEL_W, WIN_H))
        pygame.draw.line(s, PANEL_LINE, (px, 0), (px, WIN_H), 2)
        t = self.f3.render('关卡编辑器', True, TEXT)
        s.blit(t, (px + 18, 14))
        lines = ['左键画路面，右键擦除', '路面要从左边缘连到右边缘',
                 '起点=出生点，终点=出口（可多个）']
        for i, ln in enumerate(lines):
            s.blit(self.f1.render(ln, True, TEXT_DIM), (px + 18, 54 + i * 20))

        ok = self.edit_path is not None
        st = '路径已连通' if ok else '路径未连通'
        s.blit(self.f1.render(st, True, OK if ok else DANGER), (px + 18, 118))
        s.blit(self.f1.render('路面 %d · 起点 %d · 终点 %d' % (
            len(self.edit_tiles), len(getattr(self, 'edit_starts', set())),
            len(getattr(self, 'edit_exits', set()))), True, TEXT_DIM), (px + 18, 138))
        s.blit(self.f0.render('障碍 %d · 加成 %d · 终点留空=全开' % (
            len(self.edit_block), len(self.edit_boost)),
            True, (120, 132, 126)), (px + 18, 157))

        # 画笔模式：路面 / 障碍 / 加成格 / 起点 / 终点
        self.ed_mode_rects = {}
        chips = [('路面', 'path', (74, 58, 40)), ('障碍', 'block', (56, 56, 62)),
                 ('加成', 'boost', (74, 66, 32)), ('起点', 'start', (36, 66, 50)),
                 ('终点', 'exit', (74, 40, 40))]
        cw = (PANEL_W - 36 - 4 * 4) // 5
        for i, (label, mode, base) in enumerate(chips):
            r = pygame.Rect(px + 16 + i * (cw + 4), 178, cw, 24)
            self.ed_mode_rects[mode] = r
            on = self.edit_mode == mode
            hov = r.collidepoint(mx, my)
            c0 = base if not on else tuple(min(255, int(c * 1.6) + 20) for c in base)
            if hov and not on:
                c0 = tuple(min(255, int(c * 1.2)) for c in base)
            pygame.draw.rect(s, c0, r, border_radius=6)
            pygame.draw.rect(s, (200, 230, 210) if on else (84, 96, 104), r,
                             2 if on else 1, border_radius=6)
            lb = self.f1.render(label, True, TEXT if on else TEXT_DIM)
            s.blit(lb, (r.centerx - lb.get_width() // 2, r.y + 3))

        # 关卡名输入框
        s.blit(self.f1.render('关卡名（支持中文输入）', True, TEXT_DIM), (px + 18, 208))
        self.name_rect = pygame.Rect(px + 16, 226, PANEL_W - 32, 28)
        editing = self.name_edit
        pygame.draw.rect(s, (32, 44, 50) if not editing else (38, 56, 64), self.name_rect, border_radius=6)
        pygame.draw.rect(s, (120, 230, 170) if editing else (76, 90, 98), self.name_rect,
                         2 if editing else 1, border_radius=6)
        nm = self.name_text or '点这里输入名字'
        s.blit(self.f1.render(nm, True, TEXT if self.name_text else (118, 130, 124)),
               (self.name_rect.x + 10, self.name_rect.y + 7))
        if editing and pygame.time.get_ticks() % 1000 < 520:
            cx = self.name_rect.x + 10 + (self.f1.size(self.name_text)[0] if self.name_text else 0) + 2
            pygame.draw.line(s, (200, 245, 220), (cx, self.name_rect.y + 7),
                             (cx, self.name_rect.bottom - 7), 2)

        # 初始金币 / 总波数（波数填 inf = 无限）
        self.num_rects = {}
        rows = (('money', '初始金币', '∞' if getattr(self, 'edit_money', 250) is None
                 else str(getattr(self, 'edit_money', 250))),
                ('waves', '总波数', '∞' if getattr(self, 'edit_waves', TOTAL_WAVES) is None
                 else str(getattr(self, 'edit_waves', TOTAL_WAVES))))
        for i, (key, lab, val) in enumerate(rows):
            ry = 262 + i * 28
            s.blit(self.f1.render(lab, True, TEXT_DIM), (px + 18, ry + 4))
            box = pygame.Rect(px + 96, ry, PANEL_W - 112, 24)
            self.num_rects[key] = box
            cur = getattr(self, 'num_edit', None) == key
            pygame.draw.rect(s, (38, 56, 64) if cur else (32, 44, 50), box, border_radius=6)
            pygame.draw.rect(s, (120, 230, 170) if cur else (76, 90, 98), box,
                             2 if cur else 1, border_radius=6)
            if cur:
                txt = self.num_text or ('inf = 无限' if key == 'waves' else '输入数字')
                tcol = TEXT if self.num_text else (118, 130, 124)
            else:
                txt, tcol = val, TEXT
            s.blit(self.f1.render(txt, True, tcol), (box.x + 10, box.y + 4))
            if cur and pygame.time.get_ticks() % 1000 < 520:
                cx = box.x + 10 + (self.f1.size(self.num_text)[0] if self.num_text else 0) + 2
                pygame.draw.line(s, (200, 245, 220), (cx, box.y + 5), (cx, box.bottom - 5), 2)

        btns = [('测试游玩', 'test'), ('保存关卡', 'save'), ('打开关卡', 'open'),
                ('复制分享码', 'share'), ('粘贴导入码', 'import'), ('清空画布', 'clear'),
                ('恢复默认', 'default'), ('返回菜单', 'back')]
        self.ed_rects = {}
        y = 320
        for label, act in btns:
            r = pygame.Rect(px + 16, y, PANEL_W - 32, 26)
            self.ed_rects[act] = r
            hov = r.collidepoint(mx, my)
            if act == 'test':
                base = (52, 96, 68) if ok else (40, 44, 50)
            elif act == 'save':
                base = (52, 88, 104) if ok else (40, 44, 50)
            elif act in ('share', 'import'):
                base = (54, 60, 88)
            else:
                base = (44, 52, 60)
            col = tuple(min(255, int(c * (1.25 if hov else 1.0))) for c in base)
            pygame.draw.rect(s, col, r, border_radius=7)
            pygame.draw.rect(s, (90, 110, 122), r, 1, border_radius=7)
            lb = self.f1.render(label, True, TEXT if (ok or act not in ('test', 'save')) else TEXT_DIM)
            s.blit(lb, (r.centerx - lb.get_width() // 2, r.y + 4))
            y += 29
        if self.share_code:
            box = pygame.Surface((FIELD_W - 40, 46), pygame.SRCALPHA)
            box.fill((8, 14, 10, 200))
            s.blit(box, (20, FIELD_H - 56))
            pygame.draw.rect(s, (96, 130, 106), (20, FIELD_H - 56, FIELD_W - 40, 46), 1, border_radius=6)
            s.blit(self.f1.render('分享码（已复制到剪贴板，Ctrl+V 发给别人就能导入）', True, (150, 218, 170)),
                   (30, FIELD_H - 51))
            s.blit(self.f1.render(self.share_code, True, (226, 236, 228)), (30, FIELD_H - 33))
        if getattr(self, 'edit_src', None):
            tp = '改：%s（保存覆盖）' % os.path.basename(self.edit_src)[:14]
        else:
            tp = 'Esc 返回菜单 · Ctrl+V 导入分享码'
        tip = self.f0.render(tp, True, (104, 116, 132))
        s.blit(tip, (px + 18, 566))

    def editor_recalc(self):
        routes = solve_paths(self.edit_tiles, self.edit_starts, self.edit_exits)
        self.edit_routes = routes
        self.edit_path = routes[0] if routes else None

    def editor_paint(self, mx, my, button):
        t = self.tile_under(mx, my)
        if not t:
            return
        c, r = t
        self.share_code = ''
        if self.edit_mode == 'block':
            if button == 1:
                if (c, r) not in self.edit_tiles:
                    self.edit_block.add((c, r))
                    self.edit_boost.discard((c, r))
            else:
                self.edit_block.discard((c, r))
            return
        if self.edit_mode == 'boost':
            if button == 1:
                if (c, r) not in self.edit_tiles:
                    self.edit_boost.add((c, r))
                    self.edit_block.discard((c, r))
            else:
                self.edit_boost.discard((c, r))
            return
        if self.edit_mode == 'start':
            if (c, r) not in self.edit_tiles:
                self.toast('起点要画在路面上', DANGER)
                return
            if button == 1:
                if (c, r) in self.edit_starts:
                    self.edit_starts.discard((c, r))
                else:
                    self.edit_starts.add((c, r))
                    self.toast('起点 +1（共 %d 个，怪会随机挑一条道）' %
                               len(self.edit_starts), OK)
            else:
                self.edit_starts.discard((c, r))
            self.editor_recalc()
            return
        if self.edit_mode == 'exit':
            if (c, r) not in self.edit_tiles or c != COLS - 1:
                self.toast('终点只能点在右边缘的路面上', DANGER)
                return
            if button == 1:
                if (c, r) in self.edit_exits:
                    self.edit_exits.discard((c, r))
                else:
                    self.edit_exits.add((c, r))
                    self.toast('终点 +1（共 %d 个，怪会随机挑一个出口）' %
                               len(self.edit_exits), OK)
            else:
                self.edit_exits.discard((c, r))
            self.editor_recalc()
            return
        if button == 1:
            if (c, r) not in self.edit_tiles:
                self.edit_tiles.add((c, r))
                self.edit_block.discard((c, r))
                self.edit_boost.discard((c, r))
                self.editor_recalc()
        else:
            if (c, r) in self.edit_tiles:
                self.edit_tiles.discard((c, r))
                self.editor_recalc()

    def handle_editor(self, ev):
        if ev.type == pygame.TEXTINPUT:
            if self.name_edit:
                t = ev.text.replace('\n', '').replace('\r', '')
                if t and len(self.name_text) < 12:
                    self.name_text = (self.name_text + t)[:12]
            elif getattr(self, 'num_edit', None):
                t = ''.join(ch for ch in ev.text if ch.isdigit() or ch in 'iI')
                if t:
                    self.num_text = (self.num_text + t)[:9]
            return
        if ev.type == pygame.KEYDOWN:
            if getattr(self, 'num_edit', None):
                if ev.key == pygame.K_ESCAPE:
                    self.num_edit = None
                elif ev.key in (pygame.K_RETURN, pygame.K_KP_ENTER, pygame.K_TAB):
                    self.commit_num()
                elif ev.key == pygame.K_BACKSPACE:
                    self.num_text = self.num_text[:-1]
                elif pygame.K_0 <= ev.key <= pygame.K_9:
                    self.num_text = (self.num_text + chr(ev.key))[:9]
                elif ev.key == pygame.K_i and self.num_edit in ('waves', 'money'):
                    self.num_text = 'inf'
                return
            if self.name_edit:
                mods = pygame.key.get_mods()
                if ev.key == pygame.K_ESCAPE:
                    self.stop_name_edit()
                elif ev.key in (pygame.K_RETURN, pygame.K_KP_ENTER, pygame.K_TAB):
                    self.stop_name_edit()
                elif ev.key == pygame.K_BACKSPACE:
                    self.name_text = self.name_text[:-1]
                elif ev.key == pygame.K_v and (mods & pygame.KMOD_CTRL):
                    try:
                        pygame.scrap.init()
                        raw = pygame.scrap.get(pygame.SCRAP_TEXT)
                        if raw:
                            add = raw.decode('utf-8', 'ignore').replace('\x00', '').strip()
                            self.name_text = (self.name_text + add)[:12]
                    except Exception:
                        pass
                return
            if ev.key == pygame.K_ESCAPE:
                self.to_menu()
            elif ev.key == pygame.K_v and (pygame.key.get_mods() & pygame.KMOD_CTRL):
                self.import_code()
            return
        if ev.type == pygame.MOUSEBUTTONDOWN:
            mx, my = ev.pos
            if mx >= FIELD_W:
                self.editor_click(mx, my)
            else:
                if self.name_edit:
                    self.stop_name_edit()
                self.editor_paint(mx, my, ev.button)
        elif ev.type == pygame.MOUSEMOTION:
            if ev.buttons[0] and not self.name_edit:
                self.editor_paint(ev.pos[0], ev.pos[1], 1)
            elif ev.buttons[2] and not self.name_edit:
                self.editor_paint(ev.pos[0], ev.pos[1], 3)

    def start_name_edit(self):
        self.name_edit = True
        keyboard_on(self, True)

    def stop_name_edit(self):
        self.name_edit = False
        keyboard_on(self, False)

    def start_num_edit(self, key):
        if self.name_edit:
            self.stop_name_edit()
        self.num_edit = key
        self.num_text = ''
        keyboard_on(self, True)

    def commit_num(self):
        key = self.num_edit
        self.num_edit = None
        keyboard_on(self, self.name_edit)
        t = (self.num_text or '').strip().lower()
        if not t:
            return
        if key == 'money':
            if t in ('i', 'in', 'inf', '∞'):
                self.edit_money = None
                self.toast('初始金币 = 无限', OK)
            elif t.isdigit():
                self.edit_money = max(0, min(9999999, int(t)))
        else:
            if t in ('i', 'in', 'inf', '∞'):
                self.edit_waves = None
                self.toast('波数 = 无限（不会通关，一直打下去）', OK)
            elif t.isdigit():
                self.edit_waves = max(1, min(9999, int(t)))

    def editor_click(self, mx, my):
        for mode, r in getattr(self, 'ed_mode_rects', {}).items():
            if r.collidepoint(mx, my):
                self.edit_mode = mode
                if self.name_edit:
                    self.stop_name_edit()
                return
        if getattr(self, 'name_rect', None) and self.name_rect.collidepoint(mx, my):
            self.start_name_edit()
            return
        for key, r in getattr(self, 'num_rects', {}).items():
            if r.collidepoint(mx, my):
                self.start_num_edit(key)
                return
        act = None
        for k, r in getattr(self, 'ed_rects', {}).items():
            if r.collidepoint(mx, my):
                act = k
                break
        if act is None:
            if self.name_edit:
                self.stop_name_edit()
            return
        if self.name_edit:
            self.stop_name_edit()
        if act == 'back':
            self.to_menu()
        elif act == 'clear':
            self.edit_tiles = set()
            self.edit_block = set()
            self.edit_boost = set()
            self.edit_starts = set()
            self.edit_exits = set()
            self.edit_money, self.edit_waves = 250, TOTAL_WAVES
            self.share_code = ''
            self.editor_recalc()
        elif act == 'default':
            self.edit_tiles = default_tiles()
            self.edit_block = set()
            self.edit_boost = set()
            self.edit_starts = set()
            self.edit_exits = set()
            self.edit_money, self.edit_waves = 250, TOTAL_WAVES
            self.share_code = ''
            self.editor_recalc()
        elif act == 'share':
            if not self.edit_path:
                self.toast('路面还没连通左右两边', DANGER)
                return
            self.share_code = encode_level(
                self.edit_tiles, self.edit_block, self.edit_boost,
                self.edit_starts, self.edit_exits,
                money=self.edit_money, waves=self.edit_waves,
                name=self.name_text.strip())
            okc = clip_put(self.share_code)
            self.toast('分享码已复制（含起点/终点/金币/波数）' if okc
                       else '分享码已生成（剪贴板不可用）', OK)
        elif act == 'import':
            self.import_code()
        elif act == 'open':
            self.levels_pick = 'edit'
            self.refresh_levels()
            self.scene = 'levels'
        elif act == 'test':
            if not self.edit_path:
                self.toast('路面还没连通左右两边', DANGER)
                return
            self.start('custom', dict(name='测试关卡', tiles=set(self.edit_tiles),
                                      block=set(self.edit_block), boost=set(self.edit_boost),
                                      starts=list(self.edit_starts),
                                      exits=list(self.edit_exits),
                                      money=self.edit_money, waves=self.edit_waves))
            self.return_scene = 'editor'
        elif act == 'save':
            if not self.edit_path:
                self.toast('路面还没连通左右两边', DANGER)
                return
            name = self.name_text.strip() or ('关卡%d' % (len(list_levels()) + 1))
            try:
                fn = save_level(name, self.edit_tiles, self.edit_block, self.edit_boost,
                                self.edit_starts, self.edit_exits,
                                money=self.edit_money, waves=self.edit_waves,
                                path=getattr(self, 'edit_src', None))
                self.toast(('已覆盖保存 %s' if getattr(self, 'edit_src', None)
                            else '已保存 %s') % fn, OK)
            except Exception:
                self.toast('保存失败', DANGER)

    def import_code(self, code=None):
        raw = code if code is not None else clip_get()
        got = decode_level(raw)
        if not got:
            self.toast('剪贴板里没有有效的分享码', DANGER)
            return False
        tiles, extra = got
        self.edit_tiles = set(tiles)
        self.share_code = ''
        if extra:
            self.edit_block = set(extra.get('block') or set())
            self.edit_boost = set(extra.get('boost') or set())
            self.edit_starts = set(extra.get('starts') or set())
            self.edit_exits = set(extra.get('exits') or set())
            self.edit_money = extra.get('money', 250)
            self.edit_waves = extra.get('waves', TOTAL_WAVES)
            nm = (extra.get('name') or '').strip()
            if nm:
                self.name_text = nm[:12]
        self.editor_recalc()
        if self.edit_path:
            if extra:
                self.toast('已导入 %d 格路面 + 起点/终点/金币/波数' % len(tiles), OK)
            else:
                self.toast('已导入 %d 格路面（老 TD1 码，只带路面）' % len(tiles), OK)
        else:
            self.toast('已导入，但路线还没连通左右', DANGER)
        return True

    def draw_build_hint(self):
        """选中要建的塔后，鼠标所指格子会画出射程和“能打到几格路面”。"""
        if self.state != 'play' or not self.build_type:
            return
        mx, my = pygame.mouse.get_pos()
        tile = self.tile_under(mx, my)
        if not tile:
            return
        col, row = tile
        if not self.can_build(col, row):
            return
        d = TOWER_TYPES[self.build_type]
        cx = col * TILE + TILE // 2
        cy = row * TILE + TILE // 2
        rng = d['rng']
        cov = self.path_coverage(col, row, rng)
        s = self.screen
        if cov:
            ov = pygame.Surface((FIELD_W, FIELD_H), pygame.SRCALPHA)
            for pc, pr in cov:
                pygame.draw.rect(ov, d['color'] + (70,), (pc * TILE + 3, pr * TILE + 3, TILE - 6, TILE - 6), border_radius=6)
            pygame.draw.rect(ov, d['color'] + (120,), (col * TILE + 2, row * TILE + 2, TILE - 4, TILE - 4), 2, border_radius=6)
            s.blit(ov, (0, 0))
            pygame.draw.circle(s, (30, 40, 34), (cx, cy), int(rng), 1)
        else:
            pygame.draw.rect(s, (200, 90, 90), (col * TILE + 2, row * TILE + 2, TILE - 4, TILE - 4), 2, border_radius=6)
        tip = '覆盖 %d 格路面' % len(cov) if cov else '打不到路面'
        surf = self.f1.render(tip, True, (235, 245, 235))
        bx = min(max(4, cx - surf.get_width() // 2), FIELD_W - surf.get_width() - 4)
        by = cy + TILE // 2 + 4
        if by > FIELD_H - 24:
            by = cy - TILE // 2 - 22
        bg = pygame.Surface((surf.get_width() + 10, 20), pygame.SRCALPHA)
        pygame.draw.rect(bg, (18, 24, 20, 205), bg.get_rect(), border_radius=6)
        s.blit(bg, (bx - 5, by))
        s.blit(surf, (bx, by + 2))

    def draw(self):
        s = self.screen
        if self.scene == 'menu':
            self.draw_menu()
            return
        if self.scene == 'levels':
            self.draw_levels()
            self.draw_toasts()
            return
        if self.scene == 'editor':
            self.draw_editor()
            self.draw_toasts()
            return
        if self.scene in ('challenge', 'skilltree', 'settings', 'records', 'saves', 'seed'):
            if self.scene == 'challenge':
                self.draw_challenge()
            elif self.scene == 'seed':
                self.draw_seed()
            elif self.scene == 'skilltree':
                self.draw_skilltree()
            elif self.scene == 'records':
                self.draw_records()
            elif self.scene == 'saves':
                self.draw_saves()
            else:
                self.draw_settings()
            self.draw_toasts()
            return
        s.fill(BG)
        field = pygame.Surface((FIELD_W, FIELD_H))
        old = self.screen
        self.screen = field
        self.draw_field()
        self.screen = old
        ox = oy = 0
        if self.shake > 0:
            ox = random.randint(-int(self.shake), int(self.shake))
            oy = random.randint(-int(self.shake), int(self.shake))
        s.blit(field, (ox, oy))
        self.draw_build_hint()
        self.draw_panel()
        self.draw_overlay()
        if getattr(self, 'choice_open', False):
            self.draw_choice()
            self.draw_toasts()
        if getattr(self, 'save_pick', False):
            self.draw_save_pick()
        if getattr(self, 'help_open', False):
            self.draw_help()

    # --- 操作说明浮层 ---
    HELP_LEFT = [
        ('1 – 7', '选塔：箭 / 炮 / 冰 / 穿 / 毒 / 魔 / 毁'),
        ('左键', '建塔、点塔、点按钮'),
        ('右键 · Esc', '取消建造 / 取消选中'),
        ('Enter · N', '立即开下一波'),
        ('空格', '暂停（浮层里可存档）'),
        ('F5', '手动存档，选 1/2/3 槽位'),
        ('Tab', '加速一档 · Shift+Tab 减速'),
        ('右上「速度」', '下拉直选 0.5x – 50x'),
    ]
    HELP_RIGHT = [
        ('点已建塔', '升级 / 专精 A·B / 洗点 / 搬塔'),
        ('A · U · B', '自动补塔 / 自动升级 / 买命'),
        ('T', '切攻击优先级：最前/最肉/最快/最近'),
        ('Q · W · E', '空袭 / 冰冻 / 超频'),
        ('面板「全自动」', '一键开 自动塔+升+命+波'),
        ('R · M · S', '重开 / 回主菜单 / 音效'),
        ('F11', '全屏 / 退出全屏（设置里也能切）'),
        ('H · F1', '就是这页说明，随时可看'),
    ]
    HELP_TIPS = [
        '每 10 波：遗物三选一，拿到就永久加持本局',
        '每 5 波：波间事件二选一（金币雨 / 补给箱）',
        '满级塔：选 A / B 专精；洗点退掉专精，花费 30% 投入',
        '区域：战役每 10 关、无尽每 30 波换一张场景',
        '连杀：一直不漏怪，金币收益最多 +50%；漏一只立刻清零',
        '无尽：波次无上限，每清一波都存最高波次',
    ]

    def draw_help(self):
        s = self.screen
        ov = pygame.Surface((WIN_W, WIN_H), pygame.SRCALPHA)
        ov.fill((4, 8, 6, 190))
        s.blit(ov, (0, 0))
        card = pygame.Rect(WIN_W // 2 - 384, 54, 768, 492)
        pv = pygame.Surface(card.size, pygame.SRCALPHA)
        pygame.draw.rect(pv, (14, 20, 17, 244), pv.get_rect(), border_radius=14)
        pygame.draw.rect(pv, (76, 112, 92, 230), pv.get_rect(), 2, border_radius=14)
        s.blit(pv, card.topleft)
        t = self.f3.render('操作说明', True, (208, 244, 222))
        s.blit(t, (card.centerx - t.get_width() // 2, card.y + 14))
        sub = self.f0.render('H 或 F1 开关 · Esc 关闭', True, (128, 146, 134))
        s.blit(sub, (card.centerx - sub.get_width() // 2, card.y + 50))
        for col, rows in ((0, self.HELP_LEFT), (1, self.HELP_RIGHT)):
            x = card.x + 26 + col * 386
            yy = card.y + 84
            for key, txt in rows:
                kt = self.f1.render(key, True, (250, 214, 140))
                s.blit(kt, (x, yy))
                s.blit(self.f0.render(txt, True, (196, 210, 200)),
                       (x + 118, yy + 1))
                yy += 27
        pygame.draw.line(s, (52, 72, 60), (card.x + 20, card.y + 300),
                         (card.right - 20, card.y + 300), 1)
        yy = card.y + 312
        for tip in self.HELP_TIPS:
            pygame.draw.circle(s, (120, 200, 158), (card.x + 30, yy + 8), 3)
            s.blit(self.f0.render(tip, True, (172, 190, 178)), (card.x + 42, yy))
            yy += 27
        ft = self.f0.render('对局中随时按 H 再看一遍', True, (110, 126, 114))
        s.blit(ft, (card.centerx - ft.get_width() // 2, card.bottom - 26))

    # --- 手动存档 ---
    def open_save_pick(self):
        self.save_pick = True
        self.save_pick_sel = int(getattr(self, 'slot', 0) or 0)
        self.paused = True

    def save_to_slot(self, i):
        ok = self.save_run(slot=i)
        self.save_pick = False
        if ok:
            self.toast('已存入槽位 %d · 之后自动存档也跟着这个槽' % (i + 1), OK)
            self.sfx.play('achv', 0.2)
        else:
            self.toast('存档失败（当前不在对局中？）', DANGER)

    def handle_save_pick(self, ev):
        if ev.type == pygame.KEYDOWN:
            if ev.key == pygame.K_ESCAPE:
                self.save_pick = False
            elif ev.key in (pygame.K_UP, pygame.K_w):
                self.save_pick_sel = (getattr(self, 'save_pick_sel', 0) - 1) % RUN_SLOTS
            elif ev.key in (pygame.K_DOWN, pygame.K_s):
                self.save_pick_sel = (getattr(self, 'save_pick_sel', 0) + 1) % RUN_SLOTS
            elif ev.key in (pygame.K_RETURN, pygame.K_KP_ENTER, pygame.K_SPACE):
                self.save_to_slot(getattr(self, 'save_pick_sel', 0))
            elif ev.key in (pygame.K_1, pygame.K_2, pygame.K_3):
                self.save_to_slot({pygame.K_1: 0, pygame.K_2: 1, pygame.K_3: 2}[ev.key])
        elif ev.type == pygame.MOUSEBUTTONDOWN and ev.button == 1:
            for r, i in getattr(self, 'save_pick_rects', []):
                if r.collidepoint(ev.pos):
                    self.save_to_slot(i)
                    return
            self.save_pick = False

    def draw_save_pick(self):
        s = self.screen
        ov = pygame.Surface((WIN_W, WIN_H), pygame.SRCALPHA)
        ov.fill((0, 0, 0, 175))
        s.blit(ov, (0, 0))
        t = self.f4.render('手动存档', True, (200, 240, 218))
        s.blit(t, (WIN_W // 2 - t.get_width() // 2, 76))
        sub = self.f1.render('选一个槽位写入当前进度（该槽原有存档会被覆盖）· Esc 取消',
                             True, (150, 166, 156))
        s.blit(sub, (WIN_W // 2 - sub.get_width() // 2, 128))
        info = self.slot_info()
        mx, my = pygame.mouse.get_pos()
        sel = int(getattr(self, 'save_pick_sel', 0) or 0)
        self.save_pick_rects = []
        y = 168
        for i in range(RUN_SLOTS):
            d = info[i]
            r = pygame.Rect(WIN_W // 2 - 260, y, 520, 88)
            self.save_pick_rects.append((r, i))
            hov = r.collidepoint(mx, my) or sel == i
            pygame.draw.rect(s, (40, 62, 50) if hov else (24, 32, 28), r, border_radius=10)
            pygame.draw.rect(s, (120, 220, 160) if hov else (58, 76, 66), r, 2,
                             border_radius=10)
            s.blit(self.f2.render('槽位 %d' % (i + 1), True, TEXT), (r.x + 20, r.y + 10))
            if d:
                mode = str(d.get('mode') or 'campaign')
                nm = {'campaign': '战役', 'endless': '无尽', 'custom': '自定义',
                      'seedmap': '种子', 'daily': '每日挑战'}.get(mode, mode)
                mv = d.get('money')
                txt = '%s · 第 %d 波 · %s 金 · %d 命 · %d 座塔' % (
                    nm, int(d.get('wave', 0)) + 1,
                    '∞' if mv is None else int(mv), int(d.get('lives', 0)),
                    len(d.get('towers') or []))
                s.blit(self.f1.render(txt, True, (168, 184, 176)), (r.x + 20, r.y + 38))
                s.blit(self.f0.render('存档于 %s' % d.get('saved', '?'), True, (120, 136, 128)),
                       (r.x + 20, r.y + 60))
                tag = self.f1.render('覆盖', True, (230, 170, 120))
            else:
                s.blit(self.f1.render('空槽位', True, (110, 122, 114)), (r.x + 20, r.y + 38))
                tag = self.f1.render('写入', True, (150, 226, 180))
            s.blit(tag, (r.right - 20 - tag.get_width(), r.y + 34))
            y += 96
        ft = self.f1.render('↑ ↓ 选择 · Enter / 1 2 3 存档 · Esc 取消', True, (120, 136, 128))
        s.blit(ft, (WIN_W // 2 - ft.get_width() // 2, y + 12))

    # --- 输入 ---
    def handle(self, ev):
        if self.scene == 'menu':
            self.handle_menu(ev)
            return
        if self.scene == 'levels':
            self.handle_levels(ev)
            return
        if self.scene == 'editor':
            self.handle_editor(ev)
            return
        if self.scene == 'challenge':
            self.handle_challenge(ev)
            return
        if self.scene == 'seed':
            self.handle_seed(ev)
            return
        if self.scene == 'skilltree':
            self.handle_skilltree(ev)
            return
        if self.scene == 'settings':
            self.handle_settings(ev)
            return
        if self.scene == 'records':
            self.handle_records(ev)
            return
        if self.scene == 'saves':
            self.handle_saves(ev)
            return
        if getattr(self, 'choice_open', False):
            self.handle_choice(ev)
            return
        if getattr(self, 'save_pick', False):
            self.handle_save_pick(ev)
            return
        if ev.type == pygame.KEYDOWN:
            k = ev.key
            if k in (pygame.K_h, pygame.K_F1) and self.state == 'play':
                self.help_open = not getattr(self, 'help_open', False)
                return
            if getattr(self, 'help_open', False):
                if k == pygame.K_ESCAPE:
                    self.help_open = False
                return
            if k == pygame.K_F5 and self.state == 'play':
                self.open_save_pick()
                return
            if self.speed_open and k in (pygame.K_UP, pygame.K_DOWN, pygame.K_PAGEUP,
                                         pygame.K_PAGEDOWN, pygame.K_HOME, pygame.K_END):
                rows = getattr(self, 'speed_rows', 12)
                maxs = max(0, len(SPEED_STEPS) - rows)
                if k == pygame.K_UP:
                    self.speed_scroll = max(0, self.speed_scroll - 1)
                elif k == pygame.K_DOWN:
                    self.speed_scroll = min(maxs, self.speed_scroll + 1)
                elif k == pygame.K_PAGEUP:
                    self.speed_scroll = max(0, self.speed_scroll - rows)
                elif k == pygame.K_PAGEDOWN:
                    self.speed_scroll = min(maxs, self.speed_scroll + rows)
                elif k == pygame.K_HOME:
                    self.speed_scroll = 0
                else:
                    self.speed_scroll = maxs
                return
            if k == pygame.K_ESCAPE:
                if self.speed_open:
                    self.speed_open = False
                else:
                    self.build_type = None
                    self.selected = None
            elif k == pygame.K_m:
                self.to_menu()
            elif k == pygame.K_SPACE and self.state == 'play':
                self.paused = not self.paused
            elif k == pygame.K_TAB:
                idx = SPEED_STEPS.index(self.speed) if self.speed in SPEED_STEPS else 1
                step = -1 if (ev.mod & pygame.KMOD_SHIFT) else 1
                self.speed = SPEED_STEPS[(idx + step) % len(SPEED_STEPS)]
                self.toast('速度 %s' % speed_text(self.speed), TEXT_DIM)
            elif k == pygame.K_t:
                if self.selected:
                    self.cycle_tmode(self.selected)
                else:
                    self.default_tmode = (self.default_tmode + 1) % len(TMODE_NAMES)
                    self.toast('新建塔默认优先级：%s（%s）' % (
                        TMODE_NAMES[self.default_tmode],
                        TMODE_TIPS[self.default_tmode]), TEXT_DIM)
            elif k == pygame.K_r:
                self.reset()
            elif k in (pygame.K_1, pygame.K_2, pygame.K_3, pygame.K_4, pygame.K_5,
                       pygame.K_6, pygame.K_7):
                idx = {pygame.K_1: 0, pygame.K_2: 1, pygame.K_3: 2,
                       pygame.K_4: 3, pygame.K_5: 4, pygame.K_6: 5,
                       pygame.K_7: 6}[k]
                if idx < len(TOWER_ORDER):
                    key = TOWER_ORDER[idx]
                    if not self.allow_kind(key):
                        self.toast('本挑战不允许这种塔', DANGER)
                        return
                    self.build_type = None if self.build_type == key else key
                    self.selected = None
                    self.scroll_to_card(key)
            elif k in (pygame.K_RETURN, pygame.K_KP_ENTER) and self.state == 'play':
                self.start_wave(manual=True)
            elif k in SKILL_BY_KEY:
                self.use_skill(SKILL_BY_KEY[k])
            elif k == pygame.K_b:
                self.buy_life()
            elif k == pygame.K_n and self.state == 'play':
                self.start_wave(manual=True)
            elif k == pygame.K_a:
                self.auto_build = not self.auto_build
                msg = '自动补塔：%s' % ('开' if self.auto_build else '关')
                if self.auto_build:
                    msg += '（%d 座上限定型，钱先喂升级）' % self.auto_cap()
                self.toast(msg, OK if self.auto_build else TEXT_DIM)
            elif k == pygame.K_u:
                self.auto_upg = not self.auto_upg
                self.toast('自动升级：%s' % ('开' if self.auto_upg else '关'),
                           OK if self.auto_upg else TEXT_DIM)
            elif k == pygame.K_s:
                self.sfx.mute = not self.sfx.mute
                self.profile['mute'] = 1 if self.sfx.mute else 0
                save_profile(self.profile)
                self.toast('音效已关闭（S 再开）' if self.sfx.mute else '音效已开启', TEXT_DIM)

        elif ev.type == pygame.MOUSEMOTION:
            if self.speed_drag == 'slider':
                self.speed_slider_apply(ev.pos[0])
            elif self.speed_drag == 'sb':
                self.speed_scrollbar_apply(ev.pos[1])

        elif ev.type == pygame.MOUSEBUTTONUP and ev.button == 1:
            self.speed_drag = None

        elif ev.type == pygame.MOUSEWHEEL:
            mpos = pygame.mouse.get_pos()
            if getattr(self, 'speed_btn_rect', None) and \
                    self.speed_btn_rect.collidepoint(mpos):
                try:
                    ci = SPEED_STEPS.index(self.speed)
                except ValueError:
                    ci = 0
                ci = max(0, min(len(SPEED_STEPS) - 1, ci + ev.y))
                self.speed = SPEED_STEPS[ci]
                self.toast('速度 %s' % speed_text(self.speed), TEXT_DIM)
                return
            if self.speed_open:
                rows = getattr(self, 'speed_rows', 12)
                maxs = max(0, len(SPEED_STEPS) - rows)
                self.speed_scroll = max(0, min(maxs, self.speed_scroll - ev.y))
                return
            if getattr(self, 'shop_view_rect', None) and self.shop_scroll_max() > 0:
                if self.shop_view_rect.collidepoint(mpos):
                    self.shop_scroll = max(0.0, min(self.shop_scroll - ev.y * 26,
                                                    self.shop_scroll_max()))

        elif ev.type == pygame.MOUSEBUTTONDOWN:
            mx, my = ev.pos
            if getattr(self, 'help_open', False):
                self.help_open = False
                return
            if ev.button == 1 and self.speed_drag:
                self.speed_drag = None
            if ev.button == 1 and getattr(self, 'speed_btn_rect', None) \
                    and self.speed_btn_rect.collidepoint(mx, my):
                self.speed_open = not self.speed_open
                if self.speed_open:
                    rows = getattr(self, 'speed_rows', 12)
                    try:
                        cur = SPEED_STEPS.index(self.speed)
                    except ValueError:
                        cur = 0
                    self.speed_scroll = max(0, min(max(0, len(SPEED_STEPS) - rows),
                                                   cur - rows // 2))
                return
            if self.speed_open:
                rows = getattr(self, 'speed_rows', 12)
                maxs = max(0, len(SPEED_STEPS) - rows)
                if getattr(self, 'speed_up_rect', None) and \
                        self.speed_up_rect.collidepoint(mx, my):
                    self.speed_scroll = max(0, self.speed_scroll - (rows - 1))
                    return
                if getattr(self, 'speed_dn_rect', None) and \
                        self.speed_dn_rect.collidepoint(mx, my):
                    self.speed_scroll = min(maxs, self.speed_scroll + (rows - 1))
                    return
                if getattr(self, 'speed_slider_rect', None) and \
                        self.speed_slider_rect.collidepoint(mx, my):
                    self.speed_drag = 'slider'
                    self.speed_slider_apply(mx)
                    return
                if getattr(self, 'speed_sb_rect', None) and \
                        self.speed_sb_rect.inflate(10, 0).collidepoint(mx, my):
                    self.speed_drag = 'sb'
                    self.speed_scrollbar_apply(my)
                    return
                if getattr(self, 'speed_list_rect', None) and \
                        self.speed_list_rect.collidepoint(mx, my):
                    for i, r in self.speed_item_rects:
                        if r.collidepoint(mx, my):
                            self.speed = SPEED_STEPS[i]
                            self.speed_open = False
                            self.toast('速度 %s' % speed_text(self.speed), TEXT_DIM)
                            self.sfx.play('build', 0.05)
                            return
                    return
                if getattr(self, 'speed_popup_rect', None) and \
                        self.speed_popup_rect.collidepoint(mx, my):
                    return
                self.speed_open = False
            if ev.button == 3:
                self.build_type = None
                self.selected = None
                return
            if ev.button == 1 and getattr(self, 'save_btn_rect', None) and \
                    self.save_btn_rect.collidepoint(mx, my):
                self.open_save_pick()
                return
            if ev.button == 1 and mx >= FIELD_W:
                # 面板：全部自动（一把开四个）
                if getattr(self, 'all_auto_rect', None) and \
                        self.all_auto_rect.collidepoint(mx, my):
                    on = not (self.auto_build and self.auto_upg
                              and self.auto_life and self.auto_wave
                              and self.auto_skill)
                    self.auto_build = self.auto_upg = self.auto_life = on
                    self.auto_wave = self.auto_skill = on
                    self.toast('全部自动：%s' % ('开' if on else '关'), OK if on else TEXT_DIM)
                    self.sfx.play('build' if on else 'sell', 0.05)
                    return
                for r, attr, nm in ((getattr(self, 'auto_build_rect', None), 'auto_build', '自动补塔'),
                                    (getattr(self, 'auto_upg_rect', None), 'auto_upg', '自动升级'),
                                    (getattr(self, 'auto_skill_rect', None), 'auto_skill', '自动放技能'),
                                    (getattr(self, 'auto_life_rect', None), 'auto_life', '自动买命')):
                    if r and r.collidepoint(mx, my):
                        setattr(self, attr, not getattr(self, attr))
                        self.toast('%s：%s' % (nm, '开' if getattr(self, attr) else '关'),
                                   OK if getattr(self, attr) else TEXT_DIM)
                        self.sfx.play('build' if getattr(self, attr) else 'sell', 0.05)
                        return
                if getattr(self, 'shop_view_rect', None) and self.shop_view_rect.collidepoint(mx, my):
                    for key, r in self.shop_rects.items():
                        if r.collidepoint(mx, my):
                            if not self.allow_kind(key):
                                self.toast('本挑战不允许这种塔', DANGER)
                                return
                            self.build_type = None if self.build_type == key else key
                            self.selected = None
                            return
                if self.selected and getattr(self, 'tmode_rect', None) and \
                        self.tmode_rect.collidepoint(mx, my):
                    self.cycle_tmode(self.selected)
                    return
                if self.selected and self.up_rect and self.up_rect.collidepoint(mx, my):
                    t = self.selected
                    if t.can_upgrade():
                        c = t.upgrade_cost()
                        if self.money >= c:
                            self.money -= c
                            t.upgrade()
                            self.toast('升级成功 Lv.%d' % t.level, OK)
                            self.sfx.play('upgrade', 0.05)
                        else:
                            self.toast('金币不足', DANGER)
                    return
                if self.selected and self.sell_rect and self.sell_rect.collidepoint(mx, my):
                    t = self.selected
                    self.money += t.sell_value()
                    self.towers.remove(t)
                    self._bond_dirty = True
                    self.selected = None
                    self.toast('已出售 +%d' % t.sell_value(), GOLD)
                    self.sfx.play('sell', 0.05)
                    return
                if self.selected and getattr(self, 'spec_a_rect', None) and \
                        self.spec_a_rect.collidepoint(mx, my):
                    self.selected.set_spec('A')
                    self.toast('专精：%s' % self.selected.spec_text(), GOLD)
                    self.sfx.play('upgrade', 0.05)
                    return
                if self.selected and getattr(self, 'spec_b_rect', None) and \
                        self.spec_b_rect.collidepoint(mx, my):
                    self.selected.set_spec('B')
                    self.toast('专精：%s' % self.selected.spec_text(), GOLD)
                    self.sfx.play('upgrade', 0.05)
                    return
                if self.selected and getattr(self, 'respec_rect', None) and \
                        self.respec_rect.collidepoint(mx, my):
                    t = self.selected
                    rc = max(60, int(t.invested * 0.3))
                    if self.money < rc:
                        self.toast('金币不足（洗点 %d）' % rc, DANGER)
                    else:
                        self.money -= rc
                        t.set_spec(None)
                        self.toast('已洗掉专精，重新选 A/B', GOLD)
                        self.sfx.play('sell', 0.05)
                    return
                if self.selected and getattr(self, 'move_rect', None) and \
                        self.move_rect.collidepoint(mx, my):
                    t = self.selected
                    cost = max(10, int(t.invested * 0.2))
                    if self.money < cost:
                        self.toast('金币不足', DANGER)
                    else:
                        self.move_tower = t
                        self.build_type = None
                        self.toast('点一个空位放下这座塔（%d 金）' % cost, GOLD)
                    return
                if self.wave_rect and self.wave_rect.collidepoint(mx, my):
                    self.start_wave(manual=True)
                    return
                if getattr(self, 'wave_auto_rect', None) and self.wave_auto_rect.collidepoint(mx, my):
                    self.auto_wave = not self.auto_wave
                    self.toast('自动下一波：%s' % ('开' if self.auto_wave else '关'),
                               OK if self.auto_wave else TEXT_DIM)
                    self.sfx.play('build' if self.auto_wave else 'sell', 0.05)
                    return
                if getattr(self, 'home_rect', None) and self.home_rect.collidepoint(mx, my):
                    self.return_scene = 'menu'
                    self.scene = 'menu'
                    self.reset()
                    return
                if getattr(self, 'life_rect', None) and self.life_rect.collidepoint(mx, my):
                    self.buy_life()
                    return
                if getattr(self, 'quit_rect', None) and self.quit_rect.collidepoint(mx, my):
                    pygame.event.post(pygame.event.Event(pygame.QUIT))
                    return
                return

            if ev.button == 1 and mx < FIELD_W:
                for sk, r in (getattr(self, 'skill_rects', None) or {}).items():
                    if r.collidepoint(mx, my):
                        self.use_skill(sk)
                        return
                tile = self.tile_under(mx, my)
                if not tile:
                    return
                col, row = tile
                t = self.tower_at(col, row)
                # 搬移模式：点空位放下
                if self.move_tower is not None:
                    mv = self.move_tower
                    if t is not None:
                        self.move_tower = None
                        self.toast('那里有塔，换个空位', DANGER)
                        return
                    if not self.can_build(col, row):
                        self.toast('这里放不了', DANGER)
                        return
                    cost = max(10, int(mv.invested * 0.2))
                    if self.money < cost:
                        self.toast('金币不足', DANGER)
                        self.move_tower = None
                        return
                    self.money -= cost
                    mv.col, mv.row = col, row
                    self._bond_dirty = True
                    mv.x = col * TILE + TILE // 2
                    mv.y = row * TILE + TILE // 2
                    self.move_tower = None
                    self.selected = mv
                    self.toast('塔已搬到这里（-%d）' % cost, OK)
                    self.sfx.play('build', 0.05)
                    return
                if t:
                    self.selected = t
                    self.build_type = None
                    return
                if self.build_type:
                    d = TOWER_TYPES[self.build_type]
                    if not self.allow_kind(self.build_type):
                        self.toast('本挑战不允许这种塔', DANGER)
                        return
                    hard = self.tower_cap_hard()
                    if hard and len(self.towers) >= hard:
                        self.toast('本挑战塔位上限 %d 座' % hard, DANGER)
                        return
                    if not self.can_build(col, row):
                        self.toast('这里不能建造', DANGER)
                        return
                    if self.money < self.bprice(self.build_type):
                        self.toast('金币不足', DANGER)
                        return
                    self.money -= self.bprice(self.build_type)
                    nt = Tower(self.build_type, col, row)
                    nt.tmode = int(getattr(self, 'default_tmode', 0) or 0)
                    self.towers.append(nt)
                    self._bond_dirty = True
                    self.run_towers += 1
                    self.burst(col * TILE + TILE // 2, row * TILE + TILE // 2, 8, d['color'], 90, 0.3, 3)
                    self.sfx.play('build', 0.05)
                    if self.run_towers >= 30:
                        self.unlock('builder')
                else:
                    self.selected = None


def enable_dpi_awareness():
    """让 Windows 别再把 1140x600 的画面拉伸放大，避免整屏发虚、底部文字被切。"""
    if sys.platform != 'win32':
        return
    try:
        import ctypes
    except Exception:
        return
    try:
        ctypes.windll.shcore.SetProcessDpiAwareness(1)   # 系统级 DPI 感知
        return
    except Exception:
        pass
    try:
        ctypes.windll.user32.SetProcessDPIAware()
    except Exception:
        pass


def main():
    isolate_autotest_save()      # 冒烟测试写临时目录，真实存档一个字节都不动
    enable_dpi_awareness()
    pygame.init()
    pygame.display.set_caption('塔防 Tower Defense')
    icon_path = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'icon.ico')
    if os.path.exists(icon_path):
        try:
            pygame.display.set_icon(pygame.image.load(icon_path))
        except Exception:
            pass
    scr = apply_display(int(load_profile().get('res', 0) or 0),
                        bool(load_profile().get('full')))
    install_mouse_scaling()
    clock = pygame.time.Clock()
    game = Game(scr)
    game.screen = scr
    game.sfx.apply_music()

    autotest = os.environ.get('TD_AUTOTEST') == '1'
    frame = 0
    running = True

    while running:
        dt = clock.tick(FPS) / 1000.0
        dt = min(dt, 0.05)
        if autotest:
            dt = 1.0 / FPS
        for ev in pygame.event.get():
            if ev.type == pygame.QUIT:
                running = False
            elif ev.type == pygame.KEYDOWN and ev.key == pygame.K_F11:
                game.toggle_fullscreen()
            else:
                game.handle(scale_event(ev))

        if autotest:
            frame += 1
            if frame == 2:
                shotm = os.environ.get('TD_SHOT_MENU')
                if shotm:
                    game.draw()
                    pygame.image.save(game.screen, shotm)
            if frame == 4:
                game.start(os.environ.get('TD_MODE', 'campaign'))
            if frame == 10:
                game.build_type = 'arrow'
                game.money = 9999
                for (c, r) in [(0, 0), (3, 4), (5, 8), (8, 10), (12, 8), (13, 5)]:
                    game.handle(pygame.event.Event(pygame.MOUSEBUTTONDOWN, button=1,
                                                   pos=(c * TILE + 5, r * TILE + 5)))
                game.build_type = 'cannon'
                for (c, r) in [(2, 9), (12, 14), (16, 2)]:
                    game.handle(pygame.event.Event(pygame.MOUSEBUTTONDOWN, button=1,
                                                   pos=(c * TILE + 5, r * TILE + 5)))
                game.build_type = 'frost'
                for (c, r) in [(6, 4), (9, 6)]:
                    game.handle(pygame.event.Event(pygame.MOUSEBUTTONDOWN, button=1,
                                                   pos=(c * TILE + 5, r * TILE + 5)))
                game.build_type = None
                game.start_wave(manual=True)
            if frame == 60 and game.towers:
                game.selected = game.towers[0]
            if frame == 70 and game.up_rect:
                game.handle(pygame.event.Event(pygame.MOUSEBUTTONDOWN, button=1,
                                               pos=(game.up_rect.centerx, game.up_rect.centery)))
            if frame == 80 and game.sell_rect:
                game.handle(pygame.event.Event(pygame.MOUSEBUTTONDOWN, button=1,
                                               pos=(game.sell_rect.centerx, game.sell_rect.centery)))
            if frame == 400 and game.towers:
                game.selected = game.towers[-1]
            if frame == 420:
                shot = os.environ.get('TD_SHOT')
                game.draw()
                if shot:
                    pygame.image.save(game.screen, shot)
            if frame > 1600:
                running = False

        sp = game.speed
        if autotest:
            sp = 1.0
        if sp <= 1.0:
            game.update(dt * sp)
            game.actual_speed = sp
        else:
            # 分步推进：每步最多 0.05 秒游戏时间（子弹不会跳过敌人），
            # 倍速越高，允许这一帧花在模拟上的时间越多（帧率换速度），
            # 预算耗尽就少走一点，实际速度会自动降档，不会卡死
            target = dt * sp
            rem = target
            if sp >= 20:
                step, cap = 0.08, 0.050
            elif sp >= 10:
                step, cap = 0.05, 0.034
            elif sp >= 3:
                step, cap = 0.033, 0.020
            else:
                step, cap = 0.025, 0.014
            budget = time.perf_counter() + cap
            while rem > 1e-6:
                st = min(step, rem)
                game.update(st)
                rem -= st
                if time.perf_counter() > budget:
                    break
            got = target - rem
            game.actual_speed = got / max(1e-6, dt)
        game.tick_toasts(dt)
        game.draw()
        present(game.screen)

    pygame.quit()


if __name__ == '__main__':
    main()




