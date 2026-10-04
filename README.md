# GNSS NMEA 上位机

一个轻量 Windows 上位机，用来读取 GNSS 的 NMEA 数据包，自动解析 `BDGGA / BDRMC`，显示十进制度经纬度、定位质量、卫星数、HDOP 和高度，并把定位点实时标到高德地图上。

## 依赖

- Python 3.9+
- `pyserial`
- `PyQt5`

安装依赖：

```bash
pip install pyserial
```

如果要自己运行源码版，再装：

```bash
pip install PyQt5 PyQtWebEngine
```

## 启动

```bash
python gnss_host.py
```

## 接线

```text
GNSS TX -> USB转TTL RX
GNSS GND -> USB转TTL GND
GNSS VCC -> 对应供电
```

## 高德地图配置

首次使用点界面里的“地图配置”，填入：

- `高德 JS API Key`
- `SecurityJsCode`

程序会把配置保存到 `amap_config.json`，放在 exe 同目录。

## 说明

- 支持 `$BDGGA / $BDRMC / $GNGGA / $GNRMC / $GPGGA / $GPRMC`
- 自动把 `3043.79809,N` 转成 `30.729968`
- 右侧会自动标点并连出轨迹
