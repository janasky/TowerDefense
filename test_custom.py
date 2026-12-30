# -*- coding: utf-8 -*-
"""自定义关卡全流程测试：编辑器 → 中文命名 → 保存 → 列表 → 游玩"""
import os
os.environ.setdefault('SDL_VIDEODRIVER', 'dummy')
import pygame
os.makedirs('previews', exist_ok=True)
import td_game

pygame.init()
screen = pygame.display.set_mode((td_game.WIN_W, td_game.WIN_H))
g = td_game.Game(screen)


def click(pos, button=1):
    g.handle(pygame.event.Event(pygame.MOUSEBUTTONDOWN, button=button, pos=pos))


def key(k, mods=0):
    g.handle(pygame.event.Event(pygame.KEYDOWN, key=k, mod=mods, unicode=''))


def typed(txt):
    for ch in txt:
        g.handle(pygame.event.Event(pygame.TEXTINPUT, text=ch))


g.draw()
pygame.image.save(screen, 'previews/shot_menu.png')

# 进入编辑器
g.choose(3)
assert g.scene == 'editor', g.scene

# 画一条新路线：横 → 竖 → 横
g.edit_tiles = set()
for c in range(0, 9):
    g.edit_tiles.add((c, 4))
for r in range(4, 11):
    g.edit_tiles.add((8, r))
for c in range(8, 22):
    g.edit_tiles.add((c, 10))
g.editor_recalc()
assert g.edit_path, '路线应可解'
print('waypoints=%d' % len(g.edit_path))
g.draw()

# 点名字框并输入中文
click(g.name_rect.center)
assert g.name_edit, '应进入输入状态'
typed('我的地图')
assert g.name_text == '我的地图', g.name_text
key(pygame.K_RETURN)
assert not g.name_edit
g.draw()
pygame.image.save(screen, 'previews/shot_editor.png')

# 保存
click(g.ed_rects['save'].center)
levels = td_game.list_levels()
print('saved:', [(l['name'], l['file'], len(l['tiles'])) for l in levels])
assert any(l['name'] == '我的地图' for l in levels), levels

# 中文名太长/非法字符的兜底
fn2 = td_game.save_level('a/b:c*?', {(0, 0)})
print('sanitized file:', fn2)
for lv in td_game.list_levels():
    if lv['file'] == fn2:
        os.remove(lv['path'])

# 关卡列表
g.refresh_levels()
g.scene = 'levels'
g.draw()
pygame.image.save(screen, 'previews/shot_levels.png')

# 游玩自定义关卡
lv = [l for l in td_game.list_levels() if l['name'] == '我的地图'][0]
g.start('custom', lv)
print('level_name:', g.level_name)
print('can_build on path (0,4):', g.can_build(0, 4), '(应为 False)')
print('can_build off path (2,2):', g.can_build(2, 2), '(应为 True)')
g.money = 4000
for c, r in [(2, 2), (3, 7), (10, 6), (12, 12), (16, 4)]:
    if g.can_build(c, r):
        g.money -= 50
        g.towers.append(td_game.Tower('arrow', c, r))
for i in range(60 * 25):
    g.update(1 / 60)
print('custom play: wave=%d enemies=%d lives=%d state=%s'
      % (g.wave_index + 1, len(g.enemies), g.lives, g.state))
g.tick_toasts(0.7)
g.draw()
pygame.image.save(screen, 'previews/shot_custom.png')

# 面板退出按钮：主菜单
click(g.home_rect.center)
print('after 主菜单 click -> scene:', g.scene)

# 清理测试存档
for lvl in td_game.list_levels():
    os.remove(lvl['path'])
print('cleaned')
pygame.quit()
