# -*- coding: utf-8 -*-
"""新塔 / 刷怪预告 / 分享码 / 无尽榜 自测"""
import os
os.environ.setdefault('SDL_VIDEODRIVER', 'dummy')
os.environ.setdefault('SDL_AUDIODRIVER', 'dummy')
import pygame
os.makedirs('previews', exist_ok=True)
import td_game

pygame.init()
screen = pygame.display.set_mode((td_game.WIN_W, td_game.WIN_H))
g = td_game.Game(screen)

# 1. 面板 5 张塔卡
g.start('campaign')
g.draw()
print('shop cards:', sorted(g.shop_rects.keys()), 'count:', len(g.shop_rects))
assert len(g.shop_rects) == 5
pygame.image.save(screen, 'previews/shot_panel.png')

# 2. 刷怪预告（波间）
g.draw_overlay()
pygame.image.save(screen, 'previews/shot_preview.png')

# 3. 穿透塔：一发穿多个
g.enemies = []
g.money = 3000
t = td_game.Tower('pierce', 4, 3)
g.towers.append(t)
line = [(200 + i * 24, 140) for i in range(4)]
for x, y in line:
    e = td_game.Enemy('grunt', 6.0, g.waypoints)
    e.x, e.y = x, y
    e.wp = len(g.waypoints) - 1
    g.enemies.append(e)
hp0 = [e.hp for e in g.enemies]
t.cool = 0
for _ in range(8):
    t.update(1 / 60, g)
    for p in g.projectiles:
        for _ in range(30):
            p.update(1 / 60, g)
            if p.dead:
                break
    g.projectiles = [p for p in g.projectiles if not p.dead]
hit = sum(1 for e, h in zip(g.enemies, hp0) if e.hp < h)
print('pierce hits:', hit, 'of 4  (期望 >=2)')
assert hit >= 2

# 4. 毒塔：持续掉血
g.enemies = []
g.projectiles = []
pt = td_game.Tower('poison', 6, 6)
g.towers.append(pt)
e = td_game.Enemy('tank', 8.0, g.waypoints)
e.x, e.y = 260, 260
e.wp = len(g.waypoints) - 1
g.enemies.append(e)
hp_before = e.hp
pt.cool = 0
for _ in range(6):
    pt.update(1 / 60, g)
    for p in g.projectiles:
        for _ in range(40):
            p.update(1 / 60, g)
            if p.dead:
                break
    g.projectiles = [p for p in g.projectiles if not p.dead]
hp_after_hit = e.hp
for _ in range(60):
    e.update(1 / 60, g.time + 1.0)
print('poison: hit dmg %.1f, then dot %.1f over 1s' % (hp_before - hp_after_hit, hp_after_hit - e.hp))
assert hp_after_hit - e.hp > 4

# 5. 分享码往返
code = td_game.encode_tiles(g.edit_tiles)
back = td_game.decode_tiles(code)
print('share code len:', len(code), 'roundtrip ok:', back == g.edit_tiles)
assert back == g.edit_tiles
g.scene = 'editor'
g.edit_tiles = set()
g.editor_recalc()
assert g.import_code(code)
assert g.edit_tiles == back
print('import ok, tiles:', len(g.edit_tiles))
g.draw()
pygame.image.save(screen, 'previews/shot_editor.png')

# 6. 无尽榜
g.record_endless(37)
g.record_endless(52)
g.record_endless(21)
print('endless_top:', g.profile['endless_top'], 'best:', g.best)
g.scene = 'menu'
g.draw()
pygame.image.save(screen, 'previews/shot_menu.png')

pygame.quit()
print('ALL OK')
