# -*- coding: utf-8 -*-
import importlib.util, numpy as np, cv2
spec = importlib.util.spec_from_file_location("gnss_host", "gnss_host.py")
m = importlib.util.module_from_spec(spec)
try: spec.loader.exec_module(m)
except SystemExit: pass

buf=b""
for line in open(r'recorded_data/smartcar_raw_20260921_111900.txt','r',encoding='utf-8',errors='ignore'):
    if line.startswith("HEX:"):
        try: buf+=bytes(int(h,16) for h in line[4:].split())
        except: pass
events,_=m.parse_seekfree_binary_frames(buf)
img_idx=[i for i,(k,_) in enumerate(events) if k=="image"]
last=img_idx[len(img_idx)//2]
pl=events[last][1]; w,h=pl["width"],pl["height"]
raw=np.frombuffer(pl["data"][:(w*h+7)//8],dtype=np.uint8)
bits=np.unpackbits(raw)[:w*h].reshape(h,w)
gray=(bits*255).astype(np.uint8)
canvas=cv2.cvtColor(gray,cv2.COLOR_GRAY2BGR)

ov={}
j=last+1
while j<len(events) and events[j][0]!="image":
    if events[j][0]=="boundary": ov[events[j][1]["color"]]=events[j][1]["points"]
    j+=1

def c565(c):
    return (((c>>11)&0x1F)<<3, ((c>>5)&0x3F)<<2, (c&0x1F)<<3)  # RGB
# cv2用BGR
def c565b(c):
    r,g,b=c565(c); return (b,g,r)
for col,pts in ov.items():
    if not pts: continue
    cc=c565b(col)
    if len(pts)>=2:
        for i in range(1,len(pts)):
            cv2.line(canvas,pts[i-1],pts[i],cc,1,cv2.LINE_AA)
    r=3 if len(pts)==1 else 2
    for (x,y) in pts: cv2.circle(canvas,(x,y),r,cc,-1)

# 放大4倍便于查看
big=cv2.resize(canvas,(w*4,h*4),interpolation=cv2.INTER_NEAREST)
cv2.imwrite(r"recorded_data/overlay_verify.png",big)
print("saved, points:")
for col,pts in ov.items(): print(hex(col),len(pts),pts[:5])
