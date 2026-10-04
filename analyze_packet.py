# -*- coding: utf-8 -*-
"""全面分析 smartcar 数据包的帧结构"""
import numpy as np
from collections import Counter, defaultdict

record_path = r'recorded_data\smartcar_raw_20260921_111900.txt'

buf = bytearray()
n_chunks = 0
with open(record_path, 'r', encoding='utf-8', errors='ignore') as f:
    for line in f:
        if line.startswith('HEX:'):
            try:
                buf.extend(bytes(int(h, 16) for h in line[4:].strip().split()))
                n_chunks += 1
            except ValueError:
                pass
data = bytes(buf)
print(f"TCP块数: {n_chunks}, 总字节: {len(data)}")
print("="*70)

# 扫描所有 AA 开头的帧头，统计第二、三字节
head_counter = Counter()
samples = defaultdict(list)
for i in range(len(data)-3):
    if data[i] == 0xAA:
        key = (data[i+1], data[i+2], data[i+3])
        head_counter[key] += 1
        if len(samples[key]) < 2:
            samples[key].append(i)

print("所有 AA xx xx xx 帧头统计（前20种）:")
for (b1,b2,b3), cnt in head_counter.most_common(20):
    print(f"  AA {b1:02X} {b2:02X} {b3:02X}  出现 {cnt} 次")

print("="*70)
# 逐飞协议帧：
# cmd=0x10 示波器数据: AA checksum 10 count ...
# cmd=0x02 图像: AA checksum 02 camtype wL wH hL hH datatype ??
# 统计完整图像帧
W,H = 188,120
img_len = 10 + (W*H)//8
img_frames = 0
i = 0
while i < len(data) - img_len:
    if data[i:i+8] == bytes([0xAA,0xE2,0x02,0x01,0xBC,0x00,0x78,0x00]):
        calc = (data[i] + sum(data[i+2:i+10])) & 0xFF
        if calc == data[i+1]:
            img_frames += 1
            i += img_len
            continue
    i += 1
print(f"完整二值化图像帧: {img_frames} 帧 (每帧 {img_len} 字节, 图像 {W}x{H})")

# 示波器帧 cmd=0x10
scope_frames = 0
ch_counter = Counter()
i = 0
while i < len(data) - 7:
    if data[i]==0xAA and data[i+2]==0x10:
        cnt = data[i+3]
        flen = 7 + cnt*4
        if 1 <= cnt <= 16 and i+flen <= len(data):
            frame = data[i:i+flen]
            calc = (frame[0] + sum(frame[2:])) & 0xFF
            if calc == frame[1]:
                scope_frames += 1
                ch_counter[cnt] += 1
                i += flen
                continue
    i += 1
print(f"示波器数据帧(cmd=0x10): {scope_frames} 帧, 通道数分布: {dict(ch_counter)}")

# 边线帧 AA A9 03 / 其他 03 开头
print("="*70)
print("检查边线/其他功能帧 (第三字节=03 等):")
edge_keys = [(k,c) for k,c in head_counter.most_common(30) if k[1] in (0x03,)]
for (b1,b2,b3),cnt in edge_keys:
    idx = samples[(b1,b2,b3)][0]
    print(f"  AA {b1:02X} {b2:02X} {b3:02X} x{cnt}, 样例: {data[idx:idx+16].hex(' ').upper()}")
