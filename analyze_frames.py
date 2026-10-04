# -*- coding: utf-8 -*-
"""顺序解析整个数据包，用checksum定帧边界，搞清0x03帧和0x10帧结构"""
import struct
from collections import Counter

record_path = r'recorded_data\smartcar_raw_20260921_111900.txt'
buf = bytearray()
with open(record_path, 'r', encoding='utf-8', errors='ignore') as f:
    for line in f:
        if line.startswith('HEX:'):
            try:
                buf.extend(bytes(int(h,16) for h in line[4:].strip().split()))
            except ValueError:
                pass
d = bytes(buf)
N = len(d)

def cksum(frame_from2):
    return (0xAA + sum(frame_from2)) & 0xFF

i = 0
frame_types = Counter()
samples_03 = {}
scope_sample = None
cycle = 0

while i < N - 3:
    if d[i] != 0xAA:
        i += 1
        continue
    cmd = d[i+2]
    # ---- 图像帧 0x02 ----
    if cmd == 0x02 and i+10 <= N:
        cam = d[i+3]; w = d[i+4]|d[i+5]<<8; h = d[i+6]|d[i+7]<<8
        if cam==1 and w==188 and h==120:
            flen = 10 + w*h//8
            if i+flen <= N and cksum(d[i+2:i+10])==d[i+1]:
                frame_types['image'] += 1
                i += flen
                continue
    # ---- 示波器帧 0x10 ----
    if cmd == 0x10 and i+7 <= N:
        cnt = d[i+3]
        flen = 7 + cnt*4
        if 1 <= cnt <= 16 and i+flen <= N and cksum(d[i+2:i+flen])==d[i+1]:
            frame_types[f'scope_{cnt}ch'] += 1
            if scope_sample is None:
                vals = struct.unpack(f'<{cnt}f', d[i+7:i+flen])
                scope_sample = (cnt, vals, d[i:i+flen].hex(' ').upper())
            i += flen
            continue
    # ---- 0x03 点/线帧，试探不同长度找checksum ----
    if cmd == 0x03:
        subtype = d[i+3]
        found = False
        for flen in range(5, 40):
            if i+flen > N: break
            if cksum(d[i+2:i+flen]) == d[i+1]:
                # 下一帧头应在 i+flen
                if i+flen >= N or d[i+flen]==0xAA:
                    key = f'03_type{subtype:02X}_len{flen}'
                    frame_types[key] += 1
                    if key not in samples_03:
                        samples_03[key] = d[i:i+flen].hex(' ').upper()
                    i += flen
                    found = True
                    break
        if found:
            continue
    i += 1

print("帧类型统计:")
for k,v in frame_types.most_common():
    print(f"  {k}: {v}")

print("\n示波器帧样例:")
if scope_sample:
    cnt, vals, hexs = scope_sample
    print(f"  {cnt}通道: {hexs}")
    print(f"  数值: {[round(v,2) for v in vals]}")

print("\n0x03 帧样例（每类第一个）:")
for k,v in samples_03.items():
    print(f"  {k}:")
    print(f"    {v}")
