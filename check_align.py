# -*- coding: utf-8 -*-
import importlib.util, numpy as np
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
# 复用上面那个左右齐全的帧
for i,(k,pl) in enumerate(events):
    if k!="image": continue
    ov={}; j=i+1
    while j<len(events) and events[j][0]!="image":
        if events[j][0]=="boundary": ov[events[j][1]["color"]]=events[j][1]["points"]
        j+=1
    if len(ov.get(0xf800,[]))>=30 and len(ov.get(0x001f,[]))>=30:
        break
w,h=pl["width"],pl["height"]
raw=np.frombuffer(pl["data"][:(w*h+7)//8],dtype=np.uint8)
bits=np.unpackbits(raw)[:w*h].reshape(h,w)
L=dict((y,x) for x,y in ov[0xf800])
R=dict((y,x) for x,y in ov[0x001f])
print(" y | 白左缘 白右缘 | 左线x 右线x | 左差 右差")
for y in [118,110,100,90,80,60,40,20,12]:
    row=bits[y]
    wx=np.where(row>0)[0]
    if len(wx)==0: continue
    wl,wr=wx.min(),wx.max()
    lx=L.get(y,-1); rx=R.get(y,-1)
    dl = lx-wl if lx>=0 else None
    dr = rx-wr if rx>=0 else None
    print(f"{y:3d} | {wl:5d} {wr:5d} | {lx:5d} {rx:5d} | {dl} {dr}")
