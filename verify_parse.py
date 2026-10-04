# -*- coding: utf-8 -*-
# 离线验证：用录制数据跑 parse_seekfree_binary_frames
import sys, os
sys.argv = ['gnss_host.py']
import importlib.util
spec = importlib.util.spec_from_file_location("gnss_host", "gnss_host.py")
m = importlib.util.module_from_spec(spec)
try:
    spec.loader.exec_module(m)
except SystemExit:
    pass
parse = m.parse_seekfree_binary_frames

# 读录制数据
buf = b""
for line in open(r'recorded_data/smartcar_raw_20260921_111900.txt','r',encoding='utf-8',errors='ignore'):
    if line.startswith('HEX:'):
        try: buf += bytes(int(h,16) for h in line[4:].split())
        except ValueError: pass

events, leftover = parse(buf)
from collections import Counter
kinds = Counter(e[0] for e in events)
print("事件统计:", dict(kinds))

# boundary 按颜色统计点数
COLOR = {0xF800:"左边线(红)",0x001F:"右边线(蓝)",0x07E0:"中线(绿)",
         0xFFE0:"前瞻点(黄)",0xF81F:"近角点(紫)",0x07FF:"远角点(青)"}
bcnt = Counter()
sample = {}
for kind, pl in events:
    if kind == "boundary":
        col = pl["color"]; pts = pl["points"]
        bcnt[(col, COLOR.get(col,hex(col)))] += 1
        sample.setdefault(col, pts)
print("\nboundary 帧统计 (颜色, 名称): 帧数")
for k,v in sorted(bcnt.items()):
    print(f"  {k[1]} {hex(k[0])}: {v} 帧, 样例点={sample[k[0]][:4]}")

# 示波器样例
vals = [pl for k,pl in events if k=="values"]
if vals:
    print(f"\n示波器: {len(vals)} 帧, 通道数={len(vals[0])}")
    print("  首帧:", [round(v,2) for v in vals[0]])

# 图像
imgs = [pl for k,pl in events if k=="image"]
print(f"\n图像: {len(imgs)} 帧")
if imgs:
    p0 = imgs[0]
    print("  首帧尺寸:", p0.get("width"), "x", p0.get("height"), "type=", p0.get("camera_type"), "数据长度=", len(p0.get("data",b"")))
