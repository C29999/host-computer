# 春之雪上位机

基于 Python、PyQt5 和 Qt WebEngine 的 Windows 桌面调试工具，集成 GNSS / 船控、航模调参、智能车图传及 CAN 电机调试。

顶部常驻四个页面标签，启动后进入主界面，可随时切换到智能车和电机调试页。

| 页面 | 功能 |
| --- | --- |
| 主界面 | GNSS / 船控串口、NMEA 解析、高德地图、定位轨迹、手动标点、收发日志 |
| 航模调参 | PID 参数、目标航向 / 航速 / 坐标、姿态与航向显示、PWM 指令 |
| 智能车调试 | 串口 / TCP / UDP、通道曲线、摄像头图像、边线监视、三环独立调参、曝光设置、数据记录 |
| 电机调试 | PCAN 接口连接、状态与波形、使能 / 失能、独立控制面板、CAN 报文日志 |

## 安装与启动

在 Windows 上准备 Python。当前源码在 Python 3.13、PyQt5 5.15.11、PyQtWebEngine 5.15.7 环境下完成了启动与地图加载验证。

```powershell
git clone https://github.com/C29999/host-computer.git
cd host-computer
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe gnss_host.py
```

已安装依赖时，直接运行 `python gnss_host.py`。请保留 `assets/`，其中包含背景、头像和图传占位图等资源。

## 主界面与高德地图

主界面使用**在线高德地图**，需要网络以及自己的高德 Web JS API Key、SecurityJsCode。

1. 点击地图区域上方的「地图配置」。
2. 填入 Key 和 SecurityJsCode，保存后地图会自动重新加载。
3. 后续启动自动加载地图；网络恢复后也可点击「重新加载」。

配置保存在 `amap_config.json`：源码运行时位于项目目录，打包运行时位于 EXE 同目录。仓库仅提供空白的 `amap_config.example.json`，实际配置已加入 Git 忽略规则。

没有配置文件时，也可使用环境变量 `AMAP_KEY` 和 `AMAP_SECURITY_JS_CODE`。已有配置文件优先于环境变量。

未填写 Key 时会显示配置提示；脚本下载或初始化失败时会显示对应错误。地图不可用不影响串口解析和其他调试页面。`assets/tiles/` 中的历史离线资源不代表当前主界面可以离线加载高德地图。

地图操作：

- 收到有效 GNSS 定位后显示坐标、定位点及轨迹。
- 勾选「标点模式」后，可在地图上点击标点。
- 在输入框填写经纬度后，点击「坐标标点」添加位置。
- `Ctrl+Z` 撤销手动标点 / 航线点；「清屏」清除地图轨迹和主界面日志。

## GNSS 与船控

支持 `$BDGGA / $GNGGA / $GPGGA` 和 `$BDRMC / $GNRMC / $GPRMC`，解析十进制度坐标、定位质量、卫星数、HDOP、高度和航向；也处理项目使用的 BDTA、PWMSTAT 等文本消息。

选择 COM 口和波特率，再点击「连接」或「连接船控」。常用接线：

```text
GNSS TX  -> USB 转 TTL RX
GNSS GND -> USB 转 TTL GND
GNSS VCC -> 模块要求的供电
```

需要发送指令时，还应按设备接口连接 USB 转 TTL TX 与接收端 RX。

## 智能车调试

- **串口**：先在主界面连接 GNSS 串口，智能车串口模式复用这条连接。
- **TCP**：选择本机监听 IP 和端口，点击「侦听」，等待车端 Wi-Fi 模块连接；上位机作为 TCP 服务端。
- **UDP**：填写车端目标 IP 和端口，点击「侦听」，程序尝试监听该端口接收数据。

网络端口默认 `8080`。支持逐飞格式的灰度、二值、鸟瞰二值和 RGB565 图像，以及边线叠加、通道数据和项目自定义消息。独立调参窗口提供 PID、轮速目标、控制环开关及手动曝光等入口。

逆透视标定按钮依赖外部标定脚本。路径在 `gnss_host.py` 的 `IPM_CALIBRATION_SCRIPT` 和 `IPM_CALIBRATION_CAPTURE_DIR` 中配置；仓库不包含该脚本，使用前需按自己的环境调整。

## CAN 电机调试

当前实现通过 `python-can` 的 `pcan` 后端访问 `PCAN_USBBUS1`，用于项目中的 USBCAN-UCP100 / dgm FOC 调试环境。其他适配器需要调整后端和通道配置。

1. 安装适配器对应驱动，准备与 Python 位数匹配的 `PCANBasic.dll`。
2. 将 DLL 放在程序目录，或使用驱动配置好的 DLL 搜索路径。厂商 DLL 不随源码提交。
3. 打开「电机调试」，选择波特率和 Node ID，再点击「连接电机」。
4. 点击「打开电机控制面板」设置目标值、控制模式或发送其他命令。

默认波特率为 `500K`。协议使用标准 11 位帧，ID 为 `(NodeID << 6) | CMD`，数值载荷使用小端格式。协议定义见 `CAN_CMD`、`CANWorker`。

页面、协议与图表可在桌面验证；实际电机、车端通信和控制效果需要对应硬件联调。

## 打包

PyInstaller 是额外的构建依赖：

```powershell
python -m pip install -r requirements.txt pyinstaller
python -m PyInstaller --noconfirm "春之雪上位机_当前轨迹版.spec"
```

输出目录为 `dist/春之雪上位机_当前轨迹版/`，需分发整个目录。打包配置包含 `assets/` 和 PCAN 后端；项目根目录存在 `PCANBasic.dll` 时会一并打包，目标电脑仍需安装硬件驱动。地图密钥不打入程序，首次运行时通过「地图配置」填写。

## 仓库与本地数据

```text
gnss_host.py                   主程序与通信、解析、图形界面
assets/                        运行资源及保留的地图资源
requirements.txt               Python 运行依赖
amap_config.example.json        空白地图配置示例
春之雪上位机_当前轨迹版.spec    PyInstaller 打包配置
README.md                      使用说明
```

录屏 / 抓包 `recorded_data/`、电机日志 `motor_logs/`、截图 `saved_images/`、标定预览、打包产物、个人地图配置以及临时分析脚本均不进入源码提交。运行时按需生成这些文件；仓库整理不会删除本地已有数据。
