# -*- coding: utf-8 -*-
"""生成 icon.ico（用 PIL 画一个塔图标）"""
from PIL import Image, ImageDraw

S = 512
img = Image.new('RGBA', (S, S), (0, 0, 0, 0))
d = ImageDraw.Draw(img)

# 圆角背景
d.rounded_rectangle([16, 16, S - 16, S - 16], radius=110, fill=(28, 52, 40, 255))
# 草地纹理块
d.rounded_rectangle([16, 16, S - 16, S - 16], radius=110, outline=(96, 190, 132, 255), width=14)

# 路径斜带
d.polygon([(16, 360), (500, 250), (500, 330), (16, 440)], fill=(126, 100, 68, 255))

# 塔底座
cx, cy = 256, 240
d.ellipse([cx - 130, cy - 130, cx + 130, cy + 130], fill=(56, 66, 78, 255))
d.ellipse([cx - 108, cy - 108, cx + 108, cy + 108], fill=(96, 172, 255, 255))
d.ellipse([cx - 92, cy - 92, cx + 92, cy + 92], fill=(38, 48, 58, 255))

# 炮管（朝右上）
d.line([(cx, cy), (cx + 118, cy - 108)], fill=(38, 48, 58, 255), width=58)
d.line([(cx, cy), (cx + 112, cy - 102)], fill=(96, 172, 255, 255), width=40)
d.ellipse([cx - 34, cy - 34, cx + 34, cy + 34], fill=(150, 210, 255, 255))

# 弹道点
for i, (px, py, r) in enumerate([(400, 118, 16), (446, 84, 10), (480, 58, 7)]):
    d.ellipse([px - r, py - r, px + r, py + r], fill=(255, 226, 150, 255 - i * 45))

img.save('icon.ico', sizes=[(256, 256), (128, 128), (64, 64), (48, 48), (32, 32), (16, 16)])
img.save('previews/icon_preview.png')
print('icon ok')
