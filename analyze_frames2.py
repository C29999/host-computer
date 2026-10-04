# -*- coding: utf-8 -*-
"""精确定位所有帧头位置，排序后用帧间距确定每帧长度和内容"""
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

# 精确帧头签名
sigs = {
    bytes([0xAA,0xBB,0x10,0x09]): 'scope9',
    bytes([0xAA,0xE2,0x02,0x01]): 'image',
    bytes([0xAA,0xA7,0x03,0x01]): 'A7_03_01',
    bytes([0xAA,0xCE,0x03,0x01]): 'CE_03_01',
    bytes([0xAA,0x96,0x03,0x00]): '96_03_00',
    bytes([0xAA,0x8D,0x03,0x00]): '8D_03_00',
}
positions = []
i = 0
while i < N-4:
    for sig, name in sigs.items():
        if d[i:i+4] == sig:
            positions.append((i, name))
            break
    i += 1
positions.sort()

print(f"定位到 {len(positions)} 个帧头")
# 统计帧间距（=前一帧长度）
len_stat = {}
for k in range(len(positions)-1):
    pos, name = positions[k]
    nxt = positions[k+1][0]
    length = nxt - pos
    len_stat.setdefault(name, Counter())[length] += 1

print("\n各帧类型长度分布（帧间距）:")
for name in sigs.values():
    if name in len_stat:
        print(f"  {name}: {dict(len_stat[name])}")

# 打印前2个完整周期的原始帧
print("\n前14帧顺序和内容:")
for k in range(min(14, len(positions))):
    pos, name = positions[k]
    end = positions[k+1][0] if k+1 < len(positions) else N
    raw = d[pos:end]
    print(f"\n[{name}] @{pos} len={end-pos}")
    print(f"  {raw.hex(' ').upper()}")

# 解析示波器帧（9通道 float32），帧长用帧间距
print("\n" + "="*70)
print("示波器帧解析（找第一个 scope9）:")
for pos,name in positions:
    if name=='scope9':
        nxt = positions[positions.index((pos,name))+1][0]
        raw = d[pos:nxt]
        cnt = d[pos+3]
        flen = 7 + cnt*4
        print(f"  帧长={nxt-pos}, count字节={cnt}, 标准帧长={flen}")
        if len(raw) >= flen:
            vals = struct.unpack(f'<{cnt}f', raw[7:7+cnt*4])
            print(f"  9通道数值: {[round(v,3) for v in vals]}")
        break
