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
for i,(k,pl) in enumerate(events):
    if k!="image": continue
    ov={}; j=i+1
    while j<len(events) and events[j][0]!="image":
        if events[j][0]=="boundary": ov[events[j][1]["color"]]=events[j][1]["points"]
        j+=1
    if len(ov.get(0xf800,[]))>=30 and len(ov.get(0x001f,[]))>=30: break
w,h=pl["width"],pl["height"]
raw=np.frombuffer(pl["data"][:(w*h+7)//8],dtype=np.uint8)
bits=np.unpackbits(raw)[:w*h].reshape(h,w)
canvas=cv2.cvtColor((bits*255).astype(np.uint8),cv2.COLOR_GRAY2BGR)
def c565b(c): return (((c&0x1F)<<3),(((c>>5)&0x3F)<<2),(((c>>11)&0x1F)<<3))
OFF=16
for col,pts in ov.items():
    cc=c565b(col); P=[(x+OFF,y) for x,y in pts]
    for i in range(1,len(P)): cv2.line(canvas,P[i-1],P[i],cc,1,cv2.LINE_AA)
    for (x,y) in P: cv2.circle(canvas,(x,y),2,cc,-1)
big=cv2.resize(canvas,(w*4,h*4),interpolation=cv2.INTER_NEAREST)
cv2.imwrite(r"recorded_data/offset16.png",big)
# 验证对齐
L=dict((y,x+OFF) for x,y in ov[0xf800]); R=dict((y,x+OFF) for x,y in ov[0x001f])
for y in [118,90,60,20]:
    wx=np.where(bits[y]>0)[0]
    print(f"y={y} 白[{wx.min()},{wx.max()}] 左线{L[y]} 右线{R[y]}")
