# -*- coding: utf-8 -*-
"""平衡性模拟：战役 61 波 / 无尽模式各跑一遍"""
import os
import math
os.environ.setdefault('SDL_VIDEODRIVER', 'dummy')
import pygame
import td_game

pygame.init()
screen = pygame.display.set_mode((td_game.WIN_W, td_game.WIN_H))


def spots(n):
    """按离路径远近挑 n 个可建位置"""
    res = []
    for c in range(td_game.COLS):
        for r in range(td_game.ROWS):
            if (c, r) in td_game.PATH_TILES:
                continue
            cx, cy = c * td_game.TILE + 20, r * td_game.TILE + 20
            d = min(math.hypot(cx - wx, cy - wy) for wx, wy in td_game.WAYPOINTS)
            res.append((d, c, r))
    res.sort()
    return [(c, r) for d, c, r in res[:n]]


def run(mode, max_waves=999, slots=40):
    g = td_game.Game(screen)
    g.start(mode)
    plan = spots(slots)
    idx = 0
    dt = 1.0 / 60
    for step in range(int(60 * 60 * 60)):
        if idx < len(plan):
            c, r = plan[idx]
            kind = ['arrow', 'cannon', 'frost'][idx % 3]
            cost = td_game.TOWER_TYPES[kind]['cost']
            if g.money >= cost:
                g.money -= cost
                g.towers.append(td_game.Tower(kind, c, r))
                idx += 1
        else:
            cands = [t for t in g.towers if t.can_upgrade()]
            if cands:
                t = min(cands, key=lambda x: x.upgrade_cost())
                if g.money >= t.upgrade_cost():
                    g.money -= t.upgrade_cost()
                    t.upgrade()
        g.update(dt)
        if g.state != 'play':
            break
    lv = {}
    for t in g.towers:
        lv[t.level] = lv.get(t.level, 0) + 1
    return dict(mode=mode, state=g.state, cleared=g.wave_index, lives=g.lives,
                towers=len(g.towers), levels=lv, money=g.money)


for mode in ('campaign', 'endless'):
    r = run(mode)
    print('%s -> state=%s 清理波数=%d 剩余生命=%d 塔数=%d 等级=%s 余钱=%d'
          % (r['mode'], r['state'], r['cleared'], r['lives'], r['towers'], r['levels'], r['money']))

pygame.quit()