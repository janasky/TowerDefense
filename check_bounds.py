# -*- coding: utf-8 -*-
"""回归检查：塔不会朝画面外/未出现的怪物开火"""
import os
os.environ.setdefault('SDL_VIDEODRIVER', 'dummy')
import pygame
import td_game

pygame.init()
screen = pygame.display.set_mode((td_game.WIN_W, td_game.WIN_H))
g = td_game.Game(screen)
g.start('campaign')
g.money = 5000

# 在最左侧（正对刷新点）和左右边缘建塔，最容易复现
for c, r in [(0, 0), (1, 1), (0, 3), (2, 4), (21, 7), (20, 4), (19, 11)]:
    if g.can_build(c, r):
        g.money -= 50
        g.towers.append(td_game.Tower('cannon', c, r))

min_lx, max_lx = 10 ** 9, -10 ** 9
bad = 0
min_enemy_x = 10 ** 9
for i in range(60 * 150):
    g.update(1.0 / 60)
    for p in g.projectiles:
        min_lx = min(min_lx, p.lx)
        max_lx = max(max_lx, p.lx)
        if not (0 <= p.lx <= td_game.FIELD_W):
            bad += 1
    for e in g.enemies:
        min_enemy_x = min(min_enemy_x, e.x)
    if g.state != 'play':
        break

print('越界锁定次数=%d' % bad)
print('子弹目标 x 范围: %.1f ~ %.1f  (地图 0 ~ %d)' % (min_lx, max_lx, td_game.FIELD_W))
print('敌人最小 x: %.1f' % min_enemy_x)
print('wave=%d lives=%d' % (g.wave_index + 1, g.lives))
pygame.quit()