# -*- coding: utf-8 -*-
import importlib.util, numpy as np, cv2
spec = importlib.util.spec_from_file_location("gnss_host", "gnss_host.py")
m = importlib.util.module_from_spec(spec)
try: spec.loader.exec_module(m)
except SystemExit: pass
buf=b""
for line in open(r'recorded_data/smartcar_raw_20260921_122554.txt','r',encoding='utf-8',errors='ignore'):
    if line.startswith("HEX:"):
        try: buf+=bytes(int(h,16) for h in line[4:].split())
        except: pass
events,_=m.parse_seekfree_binary_frames(buf)
# 找左右中都>=30点的周期
found=None
for i,(k,pl) in enumerate(events):
    if k!="image": continue
    ov={}; j=i+1
    while j<len(events) and events[j][0]!="image":
        if events[j][0]=="boundary": ov[events[j][1]["color"]]=events[j][1]["points"]
        j+=1
    L=ov.get(0xf800,[]); R=ov.get(0x001f,[]); C=ov.get(0x7e0,[])
    if len(L)>=30 and len(R)>=30:
        found=(pl,ov); break
if not found:
    print("没找到左右都有的周期"); raise SystemExit
pl,ov=found
w,h=pl["width"],pl["height"]
raw=np.frombuffer(pl["data"][:(w*h+7)//8],dtype=np.uint8)
bits=np.unpackbits(raw)[:w*h].reshape(h,w)
canvas=cv2.cvtColor((bits*255).astype(np.uint8),cv2.COLOR_GRAY2BGR)
def c565b(c): return (((c&0x1F)<<3),(((c>>5)&0x3F)<<2),(((c>>11)&0x1F)<<3))
for col,pts in ov.items():
    cc=c565b(col)
    for i in range(1,len(pts)): cv2.line(canvas,pts[i-1],pts[i],cc,1,cv2.LINE_AA)
    for (x,y) in pts: cv2.circle(canvas,(x,y),2,cc,-1)
big=cv2.resize(canvas,(w*4,h*4),interpolation=cv2.INTER_NEAREST)
cv2.imwrite(r"recorded_data/overlay_both.png",big)
L=ov[0xf800]; R=ov[0x001f]; C=ov[0x7e0]
print(f"左{len(L)} 右{len(R)} 中{len(C)}")
print("左底:",L[0]," 右底:",R[0]," 中底:",C[0])
print("左顶:",L[-1]," 右顶:",R[-1])
# 每20行看右线x位置，以及该行白区右缘
row=118
rowbits=bits[row]
white_x=np.where(rowbits>0)[0]
if len(white_x): print(f"y={row} 白区范围x=[{white_x.min()},{white_x.max()}], 右线x={R[0][0]}, 左线x={L[0][0]}")
