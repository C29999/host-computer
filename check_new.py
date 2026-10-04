# -*- coding: utf-8 -*-
import importlib.util
from collections import Counter
spec = importlib.util.spec_from_file_location("gnss_host", "gnss_host.py")
m = importlib.util.module_from_spec(spec)
try: spec.loader.exec_module(m)
except SystemExit: pass

buf=b""
for line in open(r'recorded_data/smartcar_raw_20260921_122554.txt','r',encoding='utf-8',errors='ignore'):
    if line.startswith("HEX:"):
        try: buf+=bytes(int(h,16) for h in line[4:].split())
        except: pass
print("总字节:", len(buf))

# 1. 原始帧头统计（看都有哪些帧）
heads = Counter()
i=0
while True:
    p = buf.find(b"\xAA", i)
    if p<0 or p+3>len(buf): break
    heads[(buf[p+1], buf[p+2])] += 1
    i = p+1
print("帧头统计 (checksum, cmd):", dict(heads))

# 2. 用解析器跑
events,_ = m.parse_seekfree_binary_frames(buf)
kinds = Counter(e[0] for e in events)
print("解析事件:", dict(kinds))

# 3. boundary 颜色统计
bcnt = Counter()
sample={}
for k,pl in events:
    if k=="boundary":
        col=pl["color"]; n=len(pl["points"])
        bcnt[col]+=1
        if n>sample.get(col,(0,))[0]:
            sample[col]=(n,pl["points"][:6])
print("\nboundary 颜色: 帧数 | 最大点数样例")
for col,c in sorted(bcnt.items()):
    n,pts = sample[col]
    print(f"  {hex(col)}: {c}帧, 最多{n}点 样例{pts}")
