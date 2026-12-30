"""无尽后期性能体检：几百座塔 + 满屏敌人时的 update / draw 耗时。

用法（无窗口）：

    $env:SDL_VIDEODRIVER="dummy"; $env:SDL_AUDIODRIVER="dummy"
    python perf_check.py

预算参考：60 FPS 下一帧 16.7ms（update + draw 加起来）。
"""
import os
import time

os.environ.setdefault('SDL_VIDEODRIVER', 'dummy')
os.environ.setdefault('SDL_AUDIODRIVER', 'dummy')

import pygame
import td_game as T

LIMIT_MS = 60.0   # 合计（update 5x + draw）上限，超过就让打包失败


def build_heavy(game, kinds):
    made = 0
    for col in range(T.COLS):
        for row in range(T.ROWS):
            if made >= len(kinds):
                return made
            if game.can_build(col, row) and len(game.path_coverage(col, row, 140)) >= 2:
                game.towers.append(T.Tower(kinds[made], col, row))
                made += 1
    return made


def main():
    pygame.init()
    scr = pygame.display.set_mode((T.WIN_W, T.WIN_H))
    game = T.Game(scr)
    game.start('endless')

    kinds = (['arrow'] * 150 + ['pierce'] * 90 + ['poison'] * 30 +
             ['doom'] * 20 + ['frost'] * 10)
    n = build_heavy(game, kinds)
    for t in game.towers:
        t.level = T.MAX_LEVEL
        t._apply_stats()

    game.wave_index = 199
    game.start_wave()
    for _ in range(60 * 30):
        game.update(1 / 60)

    dt = 1 / 60
    frames = 120
    t0 = time.perf_counter()
    for _ in range(frames):
        for _ in range(4):
            game.update(dt * 5.0 / 4)
    t1 = time.perf_counter()

    game.draw()
    t2 = time.perf_counter()
    for _ in range(30):
        game.draw()
    t3 = time.perf_counter()

    upd = (t1 - t0) / frames * 1000
    drw = (t3 - t2) / 30 * 1000
    tot = upd + drw
    print('塔 %d / 敌人 %d / 子弹 %d / 粒子 %d'
          % (n, len(game.enemies), len(game.projectiles), len(game.particles)))
    print('update(5x) 每帧 %.2f ms' % upd)
    print('draw       每帧 %.2f ms' % drw)
    print('合计约     每帧 %.2f ms（60fps 预算 16.7ms，本自检上限 %.0fms）'
          % (tot, LIMIT_MS))
    pygame.quit()
    if n < 60:
        print('!! 建塔太少（%d 座），体检不可信' % n)
        return 1
    if tot > LIMIT_MS:
        print('!! 性能超预算：%.2fms > %.0fms' % (tot, LIMIT_MS))
        return 1
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
