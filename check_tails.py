# -*- coding: utf-8 -*-
"""确认图像帧/示波器帧尾部额外字节，并解析03帧"""
import struct
buf = bytearray()
with open(r'recorded_data\smartcar_raw_20260921_111900.txt','r',encoding='utf-8',errors='ignore') as f:
    for line in f:
        if line.startswith('HEX:'):
            try: buf.extend(bytes(int(h,16) for h in line[4:].strip().split()))
            except ValueError: pass
d = bytes(buf)

# 第一个图像帧 @36，标准长2830，实际到下一帧2832
print("图像帧头10字节:", d[36:46].hex(' ').upper())
print("标准图像数据结束位置(36+2830)处的6字节:", d[36+2830-2:36+2830+4].hex(' ').upper())
print("A7帧头位置@2868:", d[2868:2880].hex(' ').upper())
print()
# 图像帧最后4字节
print("图像帧最后4字节(36+2828..2832):", d[36+2828:36+2832].hex(' ').upper())

# 示波器帧 @2914 len44, 标准43
print()
print("示波器帧完整44字节:", d[2914:2958].hex(' ').upper())
print("标准43字节后多出的1字节:", f"{d[2914+43]:02X}")

# 03帧详细解析（小端u16）
print("\n===== 03帧 u16小端解析 =====")
def parse03(pos, name, length):
    raw = d[pos:pos+length]
    head = raw[:4]
    payload = raw[4:]
    u16s = [payload[i] | payload[i+1]<<8 for i in range(0, len(payload)-1, 2)]
    u16s_signed = [v-65536 if v>=32768 else v for v in u16s]
    print(f"{name}: {raw.hex(' ').upper()}")
    print(f"   u16小端(无符号): {u16s}")
    print(f"   u16小端(有符号): {u16s_signed}")

parse03(2868, 'A7_03_01', 12)
parse03(2880, 'CE_03_01', 12)
parse03(2892, '96_03_00', 12)
parse03(2904, '8D_03_00', 10)
