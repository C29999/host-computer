# -*- coding: utf-8 -*-
"""从记录文件提取二值化帧，对比三种解析方式，找出正确的那个"""
import re
import numpy as np
import cv2
import os

record_path = r'recorded_data\smartcar_raw_20260921_111900.txt'

# 1. 从 txt 提取所有 HEX 字节，拼成原始字节流
buf = bytearray()
with open(record_path, 'r', encoding='utf-8', errors='ignore') as f:
    for line in f:
        if line.startswith('HEX:'):
            hex_part = line[4:].strip()
            try:
                bs = bytes(int(h, 16) for h in hex_part.split())
                buf.extend(bs)
            except ValueError:
                pass
data = bytes(buf)
print(f"总字节数: {len(data)}")

# 2. 找二值化图像帧：AA ?? 02 01 BC 00 78 00 (width=188, height=120, camera_type=01)
frames = []
i = 0
while i < len(data) - 10:
    if data[i] == 0xAA and data[i+2] == 0x02 and data[i+3] == 0x01:
        width = data[i+4] | (data[i+5] << 8)
        height = data[i+6] | (data[i+7] << 8)
        if width == 188 and height == 120:
            frames.append(i)
            i += 10
            continue
    i += 1

print(f"找到 {len(frames)} 个候选二值化帧头")
if not frames:
    raise SystemExit("没找到帧")

# 取中间一个帧（避免开头不完整）
start = frames[len(frames)//2]
img_data = data[start+10:]  # 跳过10字节帧头
print(f"帧头位置 {start}, 帧头: {data[start:start+10].hex(' ').upper()}")

W, H = 188, 120

def render_tight(d):
    """方式A：紧密 bit 流，每像素连续"""
    img = np.zeros((H, W), dtype=np.uint8)
    total_bits = W * H
    for y in range(H):
        for x in range(W):
            bit_idx = y * W + x
            if bit_idx // 8 < len(d):
                v = d[bit_idx // 8] & (0x80 >> (bit_idx % 8))
                img[y, x] = 255 if v else 0
    return img

def render_23(d):
    """方式B：每行23字节（现在代码的错误方式）"""
    bpr = W // 8  # 23
    img = np.zeros((H, W), dtype=np.uint8)
    for y in range(H):
        for xb in range(bpr):
            if y*bpr+xb < len(d):
                v = d[y*bpr+xb]
                for bit in range(8):
                    x = xb*8+bit
                    if x < W:
                        img[y, x] = 255 if (v & (0x80 >> bit)) else 0
    return img

def render_24(d):
    """方式C：每行24字节（字节对齐，末尾4bit填充）"""
    bpr = (W + 7) // 8  # 24
    img = np.zeros((H, W), dtype=np.uint8)
    for y in range(H):
        for xb in range(bpr):
            if y*bpr+xb < len(d):
                v = d[y*bpr+xb]
                for bit in range(8):
                    x = xb*8+bit
                    if x < W:
                        img[y, x] = 255 if (v & (0x80 >> bit)) else 0
    return img

def render_tight_lsb(d):
    """方式D：紧密 bit 流，LSB first"""
    img = np.zeros((H, W), dtype=np.uint8)
    for y in range(H):
        for x in range(W):
            bit_idx = y * W + x
            if bit_idx // 8 < len(d):
                v = d[bit_idx // 8] & (0x01 << (bit_idx % 8))
                img[y, x] = 255 if v else 0
    return img

def up(img):
    return cv2.resize(img, (W*3, H*3), interpolation=cv2.INTER_NEAREST)

cv2.imwrite('recorded_data/decode_A_tight_msb.png', up(render_tight(img_data)))
cv2.imwrite('recorded_data/decode_B_23row.png', up(render_23(img_data)))
cv2.imwrite('recorded_data/decode_C_24row.png', up(render_24(img_data)))
cv2.imwrite('recorded_data/decode_D_tight_lsb.png', up(render_tight_lsb(img_data)))
print("已生成4张对比图: decode_A/B/C/D")

