# -*- coding: utf-8 -*-
"""严格按 checksum 定位二值化帧，紧密MSB解析，连续渲染多帧验证"""
import numpy as np
import cv2

record_path = r'recorded_data\smartcar_raw_20260921_111900.txt'

buf = bytearray()
with open(record_path, 'r', encoding='utf-8', errors='ignore') as f:
    for line in f:
        if line.startswith('HEX:'):
            try:
                buf.extend(bytes(int(h, 16) for h in line[4:].strip().split()))
            except ValueError:
                pass
data = bytes(buf)
print(f"总字节数: {len(data)}")

W, H = 188, 120
IMG_SIZE = (W * H) // 8  # 2820 紧密排列
FRAME_LEN = 10 + IMG_SIZE

def tight_msb(d):
    img = np.zeros((H, W), dtype=np.uint8)
    bits = np.unpackbits(np.frombuffer(d[:IMG_SIZE], dtype=np.uint8))
    # unpackbits 默认 MSB first，正好
    img = bits[:W*H].reshape(H, W) * 255
    return img.astype(np.uint8)

# 严格定位：AA E2 02 01 BC 00 78 00 01 00 且 checksum 正确
frames = []
i = 0
while i < len(data) - FRAME_LEN:
    if data[i:i+8] == bytes([0xAA, 0xE2, 0x02, 0x01, 0xBC, 0x00, 0x78, 0x00]):
        frame = data[i:i+10]
        calc = (frame[0] + sum(frame[2:10])) & 0xFF
        if calc == frame[1]:
            frames.append(i)
            i += FRAME_LEN  # 跳过整帧
            continue
    i += 1

print(f"严格校验通过的完整帧数: {len(frames)}")

if frames:
    # 连续渲染前6帧，横向拼接
    picks = frames[:6] if len(frames) >= 6 else frames
    imgs = []
    for k, st in enumerate(picks):
        img = tight_msb(data[st+10:st+FRAME_LEN])
        img = cv2.resize(img, (W*2, H*2), interpolation=cv2.INTER_NEAREST)
        cv2.putText(img, f"frame {k}", (5, 20), cv2.FONT_HERSHEY_SIMPLEX, 0.5, 128, 1)
        imgs.append(img)
    strip = np.hstack(imgs)
    cv2.imwrite('recorded_data/decode_strict_multi.png', strip)
    # 单独存一张最大的
    cv2.imwrite('recorded_data/decode_strict_single.png',
                cv2.resize(tight_msb(data[frames[len(frames)//2]+10:frames[len(frames)//2]+FRAME_LEN]),
                           (W*4, H*4), interpolation=cv2.INTER_NEAREST))
    print("已生成 decode_strict_multi.png 和 decode_strict_single.png")
