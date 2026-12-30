# -*- coding: utf-8 -*-
"""生成一张实战截图，用于交付展示"""
import os
os.environ.setdefault('SDL_VIDEODRIVER', 'dummy')
import pygame
os.makedirs('previews', exist_ok=True)
import td_game

pygame.init()
screen = pygame.display.set_mode((td_game.WIN_W, td_game.WIN_H))
g = td_game.Game(screen)
g.start('campaign')
g.money = 1200

plan = [
    ('arrow', 2, 1), ('arrow', 5, 4), ('arrow', 3, 8), ('arrow', 12, 6),
    ('arrow', 12, 13), ('arrow', 13, 1), ('arrow', 17, 7), ('arrow', 11, 10),
    ('cannon', 2, 3), ('cannon', 5, 10), ('cannon', 16, 5),
    ('frost', 2, 10), ('frost', 11, 7), ('frost', 16, 11),
]
for kind, c, r in plan:
    if g.can_build(c, r) and g.money >= td_game.TOWER_TYPES[kind]['cost']:
        g.money -= td_game.TOWER_TYPES[kind]['cost']
        g.towers.append(td_game.Tower(kind, c, r))

for t in g.towers[:3]:
    if g.money >= t.upgrade_cost():
        g.money -= t.upgrade_cost()
        t.upgrade()

g.money = 486
g.start_wave(manual=True)
dt = 1.0 / 60
shot_done = False
for i in range(int(60 * 120)):
    g.update(dt)
    if not shot_done and g.wave_index >= 1 and len(g.enemies) >= 6:
        g.selected = g.towers[4]
        g.draw()
        pygame.image.save(screen, 'previews/screenshot.png')
        shot_done = True
        print('shot at frame', i, 'wave', g.wave_index + 1, 'enemies', len(g.enemies))
if not shot_done:
    g.selected = g.towers[4]
    g.draw()
    pygame.image.save(screen, 'previews/screenshot.png')
    print('fallback shot, enemies', len(g.enemies))
print('wave=', g.wave_index + 1, 'lives=', g.lives)
pygame.quit()
