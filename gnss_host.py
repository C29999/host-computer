import cv2
import numpy as np
import json
import math
import os
import re
import queue
import socket
import struct
import subprocess
import sys
import threading
import time
from datetime import datetime
import xml.etree.ElementTree as ET
from pathlib import Path

# Keep Qt WebEngine stable on Windows machines without compatible GPU drivers.
os.environ.setdefault("QTWEBENGINE_CHROMIUM_FLAGS", "--disable-gpu --disable-gpu-compositing")
os.environ.setdefault("QT_OPENGL", "software")
os.environ.setdefault("QTWEBENGINE_DISABLE_SANDBOX", "1")
if getattr(sys, "frozen", False):
    _bundle_dir = Path(getattr(sys, "_MEIPASS", Path(sys.executable).parent))
    os.environ.setdefault("QTWEBENGINEPROCESS_PATH", str(_bundle_dir / "PyQt5" / "Qt5" / "bin" / "QtWebEngineProcess.exe"))

try:
    import serial
    from serial.tools import list_ports
except Exception:
    serial = None
    list_ports = None

from PyQt5.QtCore import Qt, QTimer, QPoint, QPointF, QRectF
from PyQt5.QtGui import QIcon, QPixmap, QPainter, QPen, QBrush, QColor, QPolygon, QImage, QPainterPath
from PyQt5.QtWidgets import (
    QApplication,
    QComboBox,
    QCheckBox,
    QDialog,
    QDialogButtonBox,
    QFileDialog,
    QFormLayout,
    QGridLayout,
    QGroupBox,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMainWindow,
    QMessageBox,
    QPlainTextEdit,
    QProgressBar,
    QPushButton,
    QScrollArea,
    QSizePolicy,
    QSplitter,
    QSlider,
    QVBoxLayout,
    QWidget,
    QShortcut,
    QStackedWidget,
    QTabBar,
)
from PyQt5.QtGui import QKeySequence
from PyQt5.QtWebEngineWidgets import QWebEngineView


APP_TITLE = "春之雪上位机"
BASE_DIR = Path(__file__).resolve().parent
RESOURCE_DIR = Path(getattr(sys, "_MEIPASS", BASE_DIR))
RUN_DIR = Path(sys.executable).resolve().parent if getattr(sys, "frozen", False) else BASE_DIR
ASSET_DIR = RESOURCE_DIR / "assets"
AVATAR_PATH = ASSET_DIR / "avatar.jpg"
BACKGROUND_PATH = ASSET_DIR / "background.png"
SMARTCAR_WAIT_IMAGE_PATH = ASSET_DIR / "smartcar_wait.jpg"
CONFIG_PATH = RUN_DIR / "amap_config.json"
IPM_CALIBRATION_SCRIPT = Path(r"D:\code\tc264\calibrate_ipm_ls2k.py")
IPM_CALIBRATION_CAPTURE_DIR = Path(r"D:\code\tc264\ipm_captures")
TILE_DIR = RESOURCE_DIR / "assets" / "tiles" / "16"
OSM_PATH = RESOURCE_DIR / "assets" / "school.osm"
AMAP_KEY_DEFAULT = os.environ.get("AMAP_KEY", "")
AMAP_SECURITY_DEFAULT = os.environ.get("AMAP_SECURITY_JS_CODE", "")


class CompassWidget(QWidget):
    """Dashboard-style heading gauge driven by the BDTA heading message."""
    def __init__(self, parent=None):
        super().__init__(parent)
        self.heading = None
        self.setFixedSize(150, 86)

    def set_heading(self, heading):
        try:
            self.heading = float(heading) % 360.0
        except (TypeError, ValueError):
            self.heading = None
        self.update()

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing)
        rect = self.rect().adjusted(5, 4, -5, -3)
        center = QPoint(rect.center().x(), rect.bottom() - 7)
        radius = min(rect.width() // 2, rect.height() + 20)

        painter.setPen(QPen(QColor(214, 245, 255, 150), 1))
        painter.setBrush(QBrush(QColor(5, 24, 44, 125)))
        painter.drawRoundedRect(rect, 12, 12)

        # 油表式 180° 仪表盘：把 0~360 航向映射到左到右的半圆扫动。
        start_deg = 200
        span_deg = -220
        painter.setPen(QPen(QColor(42, 157, 244, 75), 13, Qt.SolidLine, Qt.RoundCap))
        painter.drawArc(
            center.x() - radius,
            center.y() - radius,
            radius * 2,
            radius * 2,
            start_deg * 16,
            span_deg * 16,
        )
        painter.setPen(QPen(QColor(34, 211, 238, 190), 7, Qt.SolidLine, Qt.RoundCap))
        painter.drawArc(
            center.x() - radius,
            center.y() - radius,
            radius * 2,
            radius * 2,
            start_deg * 16,
            span_deg * 16,
        )

        for idx, degree in enumerate(range(0, 361, 30)):
            ratio = degree / 360.0
            gauge_deg = start_deg + span_deg * ratio
            angle = math.radians(gauge_deg)
            major = degree % 90 == 0
            outer_r = radius - 1
            inner_r = radius - (18 if major else 11)
            outer_x = center.x() + math.cos(angle) * outer_r
            outer_y = center.y() - math.sin(angle) * outer_r
            inner_x = center.x() + math.cos(angle) * inner_r
            inner_y = center.y() - math.sin(angle) * inner_r
            painter.setPen(QPen(QColor(255, 255, 255, 220 if major else 130), 2 if major else 1))
            painter.drawLine(int(inner_x), int(inner_y), int(outer_x), int(outer_y))

        font = painter.font()
        font.setBold(True)
        font.setPointSize(7)
        painter.setFont(font)
        labels = [(0, "N"), (90, "E"), (180, "S"), (270, "W"), (360, "N")]
        for degree, text in labels:
            ratio = degree / 360.0
            gauge_deg = start_deg + span_deg * ratio
            angle = math.radians(gauge_deg)
            lx = center.x() + math.cos(angle) * (radius - 27)
            ly = center.y() - math.sin(angle) * (radius - 27)
            painter.setPen(QPen(QColor("#fff36d") if text == "N" else QColor("#dff7ff")))
            painter.drawText(int(lx) - 4, int(ly) + 4, text)

        if self.heading is not None:
            gauge_deg = start_deg + span_deg * ((self.heading % 360.0) / 360.0)
            angle = math.radians(gauge_deg)
            tip_x = center.x() + math.cos(angle) * (radius - 22)
            tip_y = center.y() - math.sin(angle) * (radius - 22)
            tail_x = center.x() - math.cos(angle) * 11
            tail_y = center.y() + math.sin(angle) * 11
            painter.setPen(QPen(QColor("#ff4d6d"), 4, Qt.SolidLine, Qt.RoundCap))
            painter.drawLine(int(tail_x), int(tail_y), int(tip_x), int(tip_y))
            painter.setPen(QPen(QColor(255, 255, 255, 210), 1))
            painter.setBrush(QBrush(QColor("#ff4d6d")))
            painter.drawEllipse(center, 5, 5)
            painter.setPen(QPen(QColor("#ffffff")))
            painter.drawText(rect.left() + 9, rect.bottom() - 6, f"航向 {self.heading:.1f}°")
        else:
            painter.setPen(QPen(QColor("#dff7ff")))
            painter.drawText(rect.left() + 9, rect.bottom() - 6, "航向 --.-°")


class CircularCompassWidget(QWidget):
    """360-degree circular compass for the attitude area."""
    def __init__(self, parent=None):
        super().__init__(parent)
        self.heading = None
        self.setMinimumSize(170, 170)

    def set_heading(self, heading):
        try:
            self.heading = float(heading) % 360.0
        except (TypeError, ValueError):
            self.heading = None
        self.update()

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing)
        rect = self.rect().adjusted(10, 10, -10, -10)
        center = rect.center()
        radius = min(rect.width(), rect.height()) // 2 - 4

        painter.setPen(QPen(QColor(214, 245, 255, 165), 2))
        painter.setBrush(QBrush(QColor(5, 24, 44, 120)))
        painter.drawEllipse(center, radius, radius)
        painter.setPen(QPen(QColor(88, 203, 255, 95), 1))
        painter.drawEllipse(center, radius - 13, radius - 13)
        painter.drawEllipse(center, radius - 30, radius - 30)

        for degree in range(0, 360, 10):
            angle = math.radians(degree - 90)
            major = degree % 90 == 0
            middle = degree % 30 == 0
            outer = radius - 4
            inner = radius - (18 if major else 12 if middle else 7)
            painter.setPen(QPen(QColor(255, 255, 255, 225 if major else 145), 2 if major else 1))
            painter.drawLine(
                int(center.x() + math.cos(angle) * inner),
                int(center.y() + math.sin(angle) * inner),
                int(center.x() + math.cos(angle) * outer),
                int(center.y() + math.sin(angle) * outer),
            )

        font = painter.font()
        font.setBold(True)
        font.setPointSize(10)
        painter.setFont(font)
        painter.setPen(QPen(QColor("#fff36d")))
        painter.drawText(center.x() - 6, center.y() - radius + 26, "N")
        painter.setPen(QPen(QColor("#dff7ff")))
        painter.drawText(center.x() + radius - 26, center.y() + 5, "E")
        painter.drawText(center.x() - 6, center.y() + radius - 14, "S")
        painter.drawText(center.x() - radius + 17, center.y() + 5, "W")

        if self.heading is not None:
            angle = math.radians(self.heading - 90)
            tip_x = center.x() + math.cos(angle) * (radius - 24)
            tip_y = center.y() + math.sin(angle) * (radius - 24)
            tail_x = center.x() - math.cos(angle) * 18
            tail_y = center.y() - math.sin(angle) * 18
            left_x = center.x() + math.cos(angle + 2.55) * 13
            left_y = center.y() + math.sin(angle + 2.55) * 13
            right_x = center.x() + math.cos(angle - 2.55) * 13
            right_y = center.y() + math.sin(angle - 2.55) * 13
            painter.setPen(QPen(QColor("#ff4d6d"), 2))
            painter.setBrush(QBrush(QColor("#ff4d6d")))
            painter.drawPolygon(QPolygon([
                QPoint(int(tip_x), int(tip_y)),
                QPoint(int(left_x), int(left_y)),
                QPoint(int(tail_x), int(tail_y)),
                QPoint(int(right_x), int(right_y)),
            ]))
            painter.setBrush(QBrush(QColor("#ffffff")))
            painter.drawEllipse(center, 5, 5)
            painter.setPen(QPen(QColor("#ffffff")))
            painter.drawText(rect.left() + 12, rect.bottom() - 8, f"{self.heading:.1f}°")
        else:
            painter.setPen(QPen(QColor("#dff7ff")))
            painter.drawText(rect.left() + 12, rect.bottom() - 8, "--.-°")


class AttitudeWidget(QWidget):
    """Realtime attitude/heading panel for the model tuning page."""
    def __init__(self, parent=None):
        super().__init__(parent)
        self.current_heading = None
        self.target_heading = 0.0
        self.angle_error = 0.0
        self.pid_output = 0.0
        self.view_yaw = -35.0
        self.view_pitch = 24.0
        self.drag_pos = None
        self.anim_frame = 0
        self.setMinimumSize(460, 260)
        self.setMouseTracking(True)
        self.timer = QTimer(self)
        self.timer.timeout.connect(self.next_frame)
        self.timer.start(80)

    def next_frame(self):
        self.anim_frame = (self.anim_frame + 1) % 360
        self.update()

    def set_values(self, current_heading, target_heading, angle_error, pid_output):
        self.current_heading = current_heading
        self.target_heading = target_heading % 360.0
        self.angle_error = angle_error
        self.pid_output = pid_output
        self.update()

    def mousePressEvent(self, event):
        if event.button() == Qt.LeftButton:
            self.drag_pos = event.pos()
            event.accept()

    def mouseMoveEvent(self, event):
        if self.drag_pos is not None and event.buttons() & Qt.LeftButton:
            dx = event.pos().x() - self.drag_pos.x()
            dy = event.pos().y() - self.drag_pos.y()
            self.view_yaw += dx * 0.6
            self.view_pitch = max(-70.0, min(70.0, self.view_pitch + dy * 0.45))
            self.drag_pos = event.pos()
            self.update()
            event.accept()

    def mouseReleaseEvent(self, event):
        self.drag_pos = None
        event.accept()

    def _project(self, point, center, scale):
        x, y, z = point
        yaw = math.radians(self.view_yaw)
        pitch = math.radians(self.view_pitch)
        cy, sy = math.cos(yaw), math.sin(yaw)
        cp, sp = math.cos(pitch), math.sin(pitch)

        x1 = x * cy + z * sy
        z1 = -x * sy + z * cy
        y1 = y * cp - z1 * sp
        z2 = y * sp + z1 * cp

        depth = 420.0
        factor = depth / (depth + z2 * scale * 0.55)
        sx = center[0] + x1 * scale * factor
        sy2 = center[1] - y1 * scale * factor
        return sx, sy2, z2

    def _rotate_model(self, point):
        x, y, z = point
        heading = float(self.current_heading) if self.current_heading is not None else 0.0
        yaw = math.radians(heading)
        roll = math.radians(max(-28.0, min(28.0, self.pid_output * 0.18)))
        pitch = math.radians(math.sin(self.anim_frame / 18.0) * 3.0)

        # yaw around Y
        cy, sy = math.cos(yaw), math.sin(yaw)
        x, z = x * cy + z * sy, -x * sy + z * cy
        # pitch around X
        cp, sp = math.cos(pitch), math.sin(pitch)
        y, z = y * cp - z * sp, y * sp + z * cp
        # roll around Z
        cr, sr = math.cos(roll), math.sin(roll)
        x, y = x * cr - y * sr, x * sr + y * cr
        return x, y, z

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing)
        rect = self.rect().adjusted(12, 12, -12, -12)
        painter.setPen(QPen(QColor(255, 255, 255, 80), 1))
        painter.setBrush(QBrush(QColor(6, 31, 54, 80)))
        painter.drawRoundedRect(rect, 14, 14)

        center = (rect.left() + rect.width() * 0.62, rect.top() + rect.height() * 0.57)
        scale = min(rect.width(), rect.height()) * 0.34

        # Water/grid plane.
        painter.setPen(QPen(QColor(180, 235, 255, 75), 1))
        for i in range(-4, 5):
            a = self._project((-1.2, -0.45, i * 0.25), center, scale)
            b = self._project((1.2, -0.45, i * 0.25), center, scale)
            painter.drawLine(int(a[0]), int(a[1]), int(b[0]), int(b[1]))
            a = self._project((i * 0.25, -0.45, -1.2), center, scale)
            b = self._project((i * 0.25, -0.45, 1.2), center, scale)
            painter.drawLine(int(a[0]), int(a[1]), int(b[0]), int(b[1]))

        # Simple 3D boat/airframe points. Nose points to +Z before heading rotation.
        pts = {
            "nose": (0, 0.06, 1.05),
            "tail": (0, 0.02, -0.82),
            "left": (-0.42, 0, -0.10),
            "right": (0.42, 0, -0.10),
            "top": (0, 0.22, -0.08),
            "keel": (0, -0.18, -0.05),
        }
        projected = {k: self._project(self._rotate_model(v), center, scale) for k, v in pts.items()}

        faces = [
            ("top", "left", "nose", QColor(59, 130, 246, 185)),
            ("top", "nose", "right", QColor(14, 165, 233, 190)),
            ("keel", "nose", "left", QColor(244, 114, 182, 135)),
            ("keel", "right", "nose", QColor(34, 211, 238, 130)),
            ("tail", "left", "top", QColor(255, 255, 255, 110)),
            ("tail", "top", "right", QColor(255, 255, 255, 95)),
        ]
        for a, b, c, color in sorted(faces, key=lambda f: sum(projected[k][2] for k in f[:3]) / 3):
            painter.setPen(QPen(QColor(255, 255, 255, 140), 1))
            painter.setBrush(QBrush(color))
            painter.drawPolygon(QPolygon([
                QPoint(int(projected[a][0]), int(projected[a][1])),
                QPoint(int(projected[b][0]), int(projected[b][1])),
                QPoint(int(projected[c][0]), int(projected[c][1])),
            ]))

        # Target heading arrow on the plane.
        target_rad = math.radians(self.target_heading)
        arrow_start = self._project((0, -0.42, 0), center, scale)
        arrow_end = self._project((math.sin(target_rad) * 1.05, -0.42, math.cos(target_rad) * 1.05), center, scale)
        painter.setPen(QPen(QColor("#22c55e"), 4))
        painter.drawLine(int(arrow_start[0]), int(arrow_start[1]), int(arrow_end[0]), int(arrow_end[1]))
        painter.drawText(int(arrow_end[0]) + 6, int(arrow_end[1]) - 6, "目标航向")

        heading_text = f"{float(self.current_heading) % 360.0:.1f}°" if self.current_heading is not None else "--.-°"

        painter.setPen(QPen(QColor("#ffffff")))
        painter.drawText(rect.left() + 12, rect.top() + 22, "3D实时姿态变化")
        painter.setPen(QPen(QColor("#ef4444")))
        painter.drawText(rect.left() + 12, rect.top() + 44, f"当前航向: {heading_text}")
        painter.setPen(QPen(QColor("#22c55e")))
        painter.drawText(rect.left() + 12, rect.top() + 66, f"目标航向: {self.target_heading:.1f}°")
        painter.setPen(QPen(QColor("#fff36d")))
        painter.drawText(rect.left() + 12, rect.top() + 88, f"误差: {self.angle_error:.2f}°  PID: {self.pid_output:.2f}")
        painter.setPen(QPen(QColor("#dff7ff")))
        painter.drawText(rect.left() + 12, rect.bottom() - 12, "按住鼠标左键拖动可转换视角")


class SmartCarScopeWidget(QWidget):
    """VOFA-like lightweight multi-channel scope for smart-car tuning."""
    COLORS = [
        "#00F5FF",  # CH1 cyan
        "#FFE600",  # CH2 yellow
        "#FF4FD8",  # CH3 pink
        "#39FF14",  # CH4 green
        "#FF3B30",  # CH5 red
        "#B388FF",  # CH6 purple
        "#FF9F0A",  # CH7 orange
        "#FFFFFF",  # CH8 white
        "#00B7C9",  # CH9
        "#C0FF00",  # CH10
        "#FF6B9D",  # CH11
        "#7CFFB2",  # CH12
        "#FF8E72",  # CH13
        "#9D4EDD",  # CH14
        "#4CC9F0",  # CH15
        "#F72585",  # CH16
        "#7209B7",  # CH17
        "#3A0CA3",  # CH18
        "#4361EE",  # CH19
        "#4CC9F0",  # CH20
    ]

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setMinimumHeight(260)
        self.channels = []
        self.max_points = 2400
        self.view_points = 420
        self.visible_channels = [True] * 20

    def add_sample(self, values):
        if not values:
            return
        while len(self.channels) < len(values):
            self.channels.append([])
        for index, value in enumerate(values):
            self.channels[index].append(float(value))
            self.channels[index] = self.channels[index][-self.max_points:]
        self.update()

    def clear(self):
        self.channels = []
        self.update()

    def set_channel_visible(self, index, visible):
        while len(self.visible_channels) <= index:
            self.visible_channels.append(True)
        self.visible_channels[index] = bool(visible)
        self.update()

    def wheelEvent(self, event):
        if event.angleDelta().y() > 0:
            self.view_points = max(80, int(self.view_points * 0.82))
        else:
            self.view_points = min(self.max_points, int(self.view_points * 1.22))
        self.update()
        event.accept()

    @staticmethod
    def make_smooth_path(points):
        path = QPainterPath()
        if not points:
            return path
        path.moveTo(points[0][0], points[0][1])
        if len(points) == 2:
            path.lineTo(points[1][0], points[1][1])
            return path
        for index in range(1, len(points)):
            p0 = points[index - 2] if index >= 2 else points[index - 1]
            p1 = points[index - 1]
            p2 = points[index]
            p3 = points[index + 1] if index + 1 < len(points) else p2
            c1x = p1[0] + (p2[0] - p0[0]) / 6.0
            c1y = p1[1] + (p2[1] - p0[1]) / 6.0
            c2x = p2[0] - (p3[0] - p1[0]) / 6.0
            c2y = p2[1] - (p3[1] - p1[1]) / 6.0
            path.cubicTo(c1x, c1y, c2x, c2y, p2[0], p2[1])
        return path

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing)
        rect = self.rect().adjusted(14, 18, -14, -24)
        painter.fillRect(self.rect(), QBrush(Qt.transparent))

        painter.setPen(QPen(QColor(180, 240, 255, 130), 2))
        painter.setBrush(QBrush(QColor(2, 12, 28, 170)))
        painter.drawRoundedRect(self.rect().adjusted(3, 3, -3, -3), 12, 12)

        painter.setPen(QPen(QColor(125, 211, 252, 120), 1))
        painter.setBrush(Qt.NoBrush)
        painter.drawRoundedRect(rect.adjusted(-1, -1, 1, 1), 6, 6)

        painter.setPen(QPen(QColor(125, 211, 252, 72), 1))
        for i in range(5):
            y = rect.top() + rect.height() * i / 4
            painter.drawLine(rect.left(), int(y), rect.right(), int(y))
        for i in range(7):
            x = rect.left() + rect.width() * i / 6
            painter.drawLine(int(x), rect.top(), int(x), rect.bottom())

        visible_data = [
            channel[-self.view_points:]
            for index, channel in enumerate(self.channels)
            if index < len(self.visible_channels) and self.visible_channels[index]
        ]
        all_values = [v for channel in visible_data for v in channel]
        if not all_values:
            painter.setPen(QPen(QColor("#E0F7FF")))
            painter.drawText(rect.left() + 12, rect.top() + 24, "等待智能车数据，滚轮可缩放曲线窗口")
            return
        min_v = min(all_values)
        max_v = max(all_values)
        if abs(max_v - min_v) < 0.001:
            max_v += 1.0
            min_v -= 1.0
        padding = (max_v - min_v) * 0.08
        max_v += padding
        min_v -= padding
        if min_v < 0 < max_v:
            zero_y = rect.bottom() - (0 - min_v) / (max_v - min_v) * rect.height()
            painter.setPen(QPen(QColor(255, 255, 255, 115), 2, Qt.DashLine))
            painter.drawLine(rect.left(), int(zero_y), rect.right(), int(zero_y))

        painter.setPen(QPen(QColor("#E0F7FF")))
        painter.drawText(rect.left(), rect.top() - 2, f"MAX {max_v:.2f}   VIEW {self.view_points}")
        painter.drawText(rect.left(), rect.bottom() + 14, f"MIN {min_v:.2f}")

        for channel_index, values in enumerate(self.channels):
            if channel_index >= len(self.visible_channels) or not self.visible_channels[channel_index]:
                continue
            values = values[-self.view_points:]
            if len(values) < 2:
                continue
            step = rect.width() / max(1, self.view_points - 1)
            start = self.view_points - len(values)
            last_x = rect.left() + start * step
            last_y = rect.bottom() - (values[0] - min_v) / (max_v - min_v) * rect.height()
            color = QColor(self.COLORS[channel_index % len(self.COLORS)])
            glow = QColor(color)
            glow.setAlpha(75)
            painter.setPen(QPen(glow, 7, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
            points = []
            points.append((last_x, last_y))
            for i, value in enumerate(values[1:], 1):
                x = rect.left() + (start + i) * step
                y = rect.bottom() - (value - min_v) / (max_v - min_v) * rect.height()
                points.append((x, y))
            smooth_path = self.make_smooth_path(points)
            painter.setBrush(Qt.NoBrush)
            painter.setPen(QPen(color, 2, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
            painter.drawPath(smooth_path)
            end_x, end_y = points[-1]
            painter.setPen(QPen(QColor(255, 255, 255, 180), 1))
            painter.setBrush(QBrush(color))
            painter.drawEllipse(int(end_x - 4), int(end_y - 4), 8, 8)

        legend_x = rect.right() - 172
        legend_h = min(8, len(self.channels)) * 18 + 10
        painter.setPen(QPen(QColor(125, 211, 252, 95), 1))
        painter.setBrush(QBrush(QColor(0, 0, 0, 90)))
        painter.drawRoundedRect(legend_x - 8, rect.top() + 6, 164, max(34, legend_h), 8, 8)
        for channel_index, values in enumerate(self.channels[:8]):
            if channel_index >= len(self.visible_channels) or not self.visible_channels[channel_index]:
                continue
            color = self.COLORS[channel_index % len(self.COLORS)]
            painter.setPen(QPen(QColor(color), 3))
            painter.drawText(legend_x, rect.top() + 18 + channel_index * 18,
                             f"CH{channel_index + 1}: {values[-1]:.3f}" if values else f"CH{channel_index + 1}: -")


class ImageInspectLabel(QLabel):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.source_image = None
        self.marker = None
        self.info_callback = None
        self.setAlignment(Qt.AlignCenter)
        self.setMinimumSize(760, 520)
        self.setStyleSheet(
            "background: #061426; color: #e0f7ff; "
            "border: 1px solid rgba(75,139,170,105); border-radius: 7px;"
        )

    def set_image(self, image):
        self.source_image = image.copy() if image is not None and not image.isNull() else None
        self.marker = None
        self.update()

    def image_draw_rect(self):
        if self.source_image is None or self.source_image.isNull():
            return None
        image_w = self.source_image.width()
        image_h = self.source_image.height()
        if image_w <= 0 or image_h <= 0:
            return None
        scale = min(self.width() / image_w, self.height() / image_h)
        draw_w = image_w * scale
        draw_h = image_h * scale
        left = (self.width() - draw_w) / 2
        top = (self.height() - draw_h) / 2
        return left, top, draw_w, draw_h, scale

    def mousePressEvent(self, event):
        if event.button() != Qt.LeftButton or self.source_image is None:
            return
        draw = self.image_draw_rect()
        if not draw:
            return
        left, top, draw_w, draw_h, scale = draw
        if not (left <= event.x() <= left + draw_w and top <= event.y() <= top + draw_h):
            return
        x = int((event.x() - left) / scale)
        y = int((event.y() - top) / scale)
        x = max(0, min(self.source_image.width() - 1, x))
        y = max(0, min(self.source_image.height() - 1, y))
        self.marker = (x, y)
        color = QColor(self.source_image.pixel(x, y))
        if color.red() == color.green() == color.blue():
            value_text = f"灰度={color.red()}"
        else:
            value_text = f"RGB=({color.red()},{color.green()},{color.blue()})"
        if self.info_callback:
            self.info_callback(f"O=(0,0)  X={x}  Y={y}  {value_text}")
        self.update()

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing)
        painter.fillRect(self.rect(), QBrush(QColor("#061426")))
        if self.source_image is None or self.source_image.isNull():
            painter.setPen(QPen(QColor("#e0f7ff")))
            painter.drawText(self.rect(), Qt.AlignCenter, "暂无图像\n先连接智能车并接收摄像头数据")
            painter.end()
            return
        draw = self.image_draw_rect()
        if not draw:
            painter.end()
            return
        left, top, draw_w, draw_h, scale = draw
        pix = QPixmap.fromImage(self.source_image)
        painter.drawPixmap(int(left), int(top), int(draw_w), int(draw_h), pix)
        painter.setPen(QPen(QColor(125, 211, 252, 150), 1))
        painter.setBrush(Qt.NoBrush)
        painter.drawRect(int(left), int(top), int(draw_w), int(draw_h))

        # Image coordinates use the top-left pixel as the origin: X grows right,
        # Y grows down. Keep the marker inside the image even when it is scaled.
        axis_len = max(26, min(76, int(34 * scale)))
        origin_x = int(left)
        origin_y = int(top)
        painter.setPen(QPen(QColor("#ffd166"), 2, Qt.SolidLine, Qt.RoundCap))
        painter.drawLine(origin_x, origin_y, origin_x + axis_len, origin_y)
        painter.drawLine(origin_x, origin_y, origin_x, origin_y + axis_len)
        painter.setPen(QPen(QColor("#fff3c4"), 1))
        painter.drawText(origin_x + 5, origin_y + 14, "O(0,0)")
        painter.drawText(origin_x + axis_len + 4, origin_y + 5, "X")
        painter.drawText(origin_x + 5, origin_y + axis_len + 15, "Y")
        if self.marker:
            x, y = self.marker
            sx = left + x * scale
            sy = top + y * scale
            painter.setPen(QPen(QColor("#ff2d55"), 2))
            painter.drawLine(int(sx - 14), int(sy), int(sx + 14), int(sy))
            painter.drawLine(int(sx), int(sy - 14), int(sx), int(sy + 14))
            painter.setPen(QPen(QColor("#ffffff"), 1))
            painter.setBrush(QBrush(QColor("#ff2d55")))
            painter.drawEllipse(int(sx - 4), int(sy - 4), 8, 8)
        painter.end()


class ImageInspectDialog(QDialog):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle("智能车图像放大查看")
        self.resize(980, 720)
        self.setMinimumSize(820, 600)
        self.setStyleSheet(
            "QDialog { background: #071a2d; color: #e8f7ff; "
            "border: 1px solid rgba(66, 125, 157, 130); border-radius: 8px; }"
            "QLabel#inspectTitle { color: #f3fbff; font-size: 17px; font-weight: 800; }"
            "QLabel#inspectHint { color: #9fc5d8; font-size: 12px; }"
            "QLabel#pixelInfo { color: #f4fbff; background: #0b2941; "
            "border: 1px solid rgba(56, 125, 157, 150); border-radius: 6px; "
            "padding: 8px 12px; font-size: 15px; font-weight: 800; }"
            "QPushButton { color: #e8f7ff; background: #123b59; border: 1px solid #2b7394; "
            "border-radius: 6px; padding: 6px 14px; }"
            "QPushButton:hover { background: #185377; }"
        )
        layout = QVBoxLayout(self)
        layout.setContentsMargins(12, 10, 12, 12)
        layout.setSpacing(7)

        heading = QHBoxLayout()
        title = QLabel("智能车图像查看")
        title.setObjectName("inspectTitle")
        hint = QLabel("左上角为原点 O=(0,0)，向右为 X，向下为 Y；点击图像查看像素值")
        hint.setObjectName("inspectHint")
        heading.addWidget(title)
        heading.addSpacing(14)
        heading.addWidget(hint)
        heading.addStretch(1)
        layout.addLayout(heading)

        self.info_label = QLabel("O=(0,0)  X=--  Y=--  灰度=--")
        self.info_label.setObjectName("pixelInfo")
        self.info_label.setMinimumHeight(38)
        self.info_label.setAlignment(Qt.AlignVCenter | Qt.AlignLeft)
        self.image_label = ImageInspectLabel()
        self.image_label.info_callback = self.info_label.setText
        layout.addWidget(self.info_label)
        layout.addWidget(self.image_label, 1)

    def set_image(self, image):
        self.image_label.set_image(image)
class EdgeLineLabel(QLabel):
    """纯边线监视画布：黑底，只画边线点。
    每个采样点单独显示，方便观察直角和毛刺。"""
    def __init__(self, parent=None, point_radius=0.42, auto_fit=False,
                 fixed_pixel_radius=None):
        super().__init__(parent)
        self.overlay = {}          # color565 -> [(x,y),...]
        self.frame_w = 160
        self.frame_h = 120
        self.loss_segs = {}        # color565 -> [(start_y, end_y, length),...] 丢线段
        self.start_lines = []      # [(y, side),...] 起始行横线（side: 'L'/'R'）
        # 点半径使用图像逻辑坐标；画布放大时会同步放大，便于辨认相邻采样点。
        self.point_radius = float(point_radius)
        # 非 None 时点半径保持为屏幕像素大小，用于放大观察时只拉开点间距。
        self.fixed_pixel_radius = (float(fixed_pixel_radius)
                                   if fixed_pixel_radius is not None else None)
        # 自动等比例满幅：用有效点包围框确定视窗，只用于近端调试图。
        self.auto_fit = bool(auto_fit)
        self.zoom_factor = 1.0
        self.zoom_anchor = None
        self._last_view = None
        self.setMinimumSize(640, 480)
        self.setStyleSheet(
            "background: #000810; color: #e0f7ff; "
            "border: 1px solid rgba(75,139,170,105); border-radius: 7px;"
        )

    def set_overlay(self, overlay, width, height, loss_segs=None, start_lines=None):
        self.overlay = dict(overlay) if overlay else {}
        self.frame_w = int(width) if width else 160
        self.frame_h = int(height) if height else 120
        self.loss_segs = dict(loss_segs) if loss_segs else {}
        self.start_lines = list(start_lines) if start_lines else []
        self.update()

    def wheelEvent(self, event):
        """鼠标滚轮等比例放大/缩小当前边线视图。"""
        delta = event.angleDelta().y()
        if not delta:
            event.ignore()
            return
        step = 1.25 if delta > 0 else 0.80
        new_zoom = max(1.0, min(16.0, self.zoom_factor * step))
        if new_zoom == self.zoom_factor:
            event.accept()
            return
        # 用鼠标所在的图像坐标作为缩放中心。
        if self._last_view:
            vx, vy, vw, vh, scale, left, top = self._last_view
            if scale > 0:
                self.zoom_anchor = (
                    vx + (event.pos().x() - left) / scale,
                    vy + (event.pos().y() - top) / scale,
                )
        self.zoom_factor = new_zoom
        self.update()
        event.accept()

    def mouseDoubleClickEvent(self, event):
        """双击恢复自动满幅（或完整图像）视图。"""
        self.zoom_factor = 1.0
        self.zoom_anchor = None
        self.update()
        event.accept()

    def _rgb565(self, c565):
        return QColor(((c565 >> 11) & 0x1F) << 3,
                      ((c565 >> 5) & 0x3F) << 2,
                      (c565 & 0x1F) << 3)

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing)
        painter.fillRect(self.rect(), QBrush(QColor("#000810")))
        if not self.overlay:
            painter.setPen(QPen(QColor("#4a6a7a")))
            painter.drawText(self.rect(), Qt.AlignCenter,
                             "边线监视\n等待 boundary 边线数据…")
            painter.end()
            return
        # 默认显示完整图像坐标。近端调试图启用 auto_fit 时，视窗包住所有
        # 有效点并保留小边距；随后按画布比例扩展短边，绝不拉伸 x/y 坐标。
        view_x, view_y = 0.0, 0.0
        view_w, view_h = float(self.frame_w), float(self.frame_h)
        if self.auto_fit:
            all_valid = [(float(x), float(y))
                         for pts in self.overlay.values() for (x, y) in pts
                         if 0 <= x < self.frame_w and 0 <= y < self.frame_h]
            if all_valid:
                min_x = min(p[0] for p in all_valid)
                max_x = max(p[0] for p in all_valid)
                min_y = min(p[1] for p in all_valid)
                max_y = max(p[1] for p in all_valid)
                span_x = max(4.0, max_x - min_x)
                span_y = max(4.0, max_y - min_y)
                pad_x = max(2.0, span_x * 0.10)
                pad_y = max(2.0, span_y * 0.10)
                view_x, view_y = min_x - pad_x, min_y - pad_y
                view_w, view_h = span_x + 2.0 * pad_x, span_y + 2.0 * pad_y
                canvas_aspect = self.width() / max(1.0, float(self.height()))
                view_aspect = view_w / view_h
                if view_aspect < canvas_aspect:
                    new_w = view_h * canvas_aspect
                    view_x -= (new_w - view_w) * 0.5
                    view_w = new_w
                else:
                    new_h = view_w / canvas_aspect
                    view_y -= (new_h - view_h) * 0.5
                    view_h = new_h
        if self.zoom_factor > 1.0:
            anchor_x, anchor_y = self.zoom_anchor or (view_x + view_w * 0.5,
                                                        view_y + view_h * 0.5)
            ratio_x = max(0.0, min(1.0, (anchor_x - view_x) / view_w))
            ratio_y = max(0.0, min(1.0, (anchor_y - view_y) / view_h))
            view_w /= self.zoom_factor
            view_h /= self.zoom_factor
            view_x = anchor_x - ratio_x * view_w
            view_y = anchor_y - ratio_y * view_h
        scale = min(self.width() / view_w, self.height() / view_h)
        draw_w = view_w * scale
        draw_h = view_h * scale
        left = (self.width() - draw_w) / 2
        top = (self.height() - draw_h) / 2
        self._last_view = (view_x, view_y, view_w, view_h, scale, left, top)
        painter.translate(left - view_x * scale, top - view_y * scale)
        painter.scale(scale, scale)
        # 图像区域边框
        painter.setPen(QPen(QColor(40, 90, 120, 120), 0))
        painter.setBrush(Qt.NoBrush)
        painter.drawRect(QRectF(view_x, view_y, view_w, view_h))
        # 画每条边线：仅显示板端发送的真实采样点，不连接、不重采样。
        for color565, pts in self.overlay.items():
            if not pts:
                continue
            col = self._rgb565(color565)
            valid = [(x, y) for (x, y) in pts
                     if 0 <= x < self.frame_w and 0 <= y < self.frame_h]
            if not valid:
                continue
            # 洋红=前瞻点，浅灰=车头横向中心；两者以十字单独显示，
            # 避免与边线采样点混淆。
            if color565 in (0xF81F, 0xBDF7):
                # 十字尺寸和线宽固定为屏幕像素，放大边线图时仍保持细小美观。
                marker_half = (3.2 if color565 == 0xF81F else 2.6) / max(scale, 0.01)
                painter.setBrush(Qt.NoBrush)
                painter.setPen(QPen(QColor("#000810"), 1.6 / max(scale, 0.01)))
                for (x, y) in valid:
                    painter.drawLine(QPointF(x - marker_half, y), QPointF(x + marker_half, y))
                    painter.drawLine(QPointF(x, y - marker_half), QPointF(x, y + marker_half))
                painter.setPen(QPen(col, 0.8 / max(scale, 0.01)))
                for (x, y) in valid:
                    painter.drawLine(QPointF(x - marker_half, y), QPointF(x + marker_half, y))
                    painter.drawLine(QPointF(x, y - marker_half), QPointF(x, y + marker_half))
                continue
            # 点间不连线，避免把采样间距、直角断点或跳点遮住。
            # 每个圆只对应一个真实坐标点，点之间不连接。
            r = (self.fixed_pixel_radius / scale
                 if self.fixed_pixel_radius is not None and scale > 0
                 else self.point_radius)
            painter.setPen(QPen(col, 0))
            painter.setBrush(col)
            for (x, y) in valid:
                painter.drawEllipse(QPointF(float(x), float(y)), r, r)
            # 丢线段标记：在丢线段中点画红色 X（x 取上下最近有效点的插值）
            segs = self.loss_segs.get(color565, [])
            if segs and valid:
                # 按 y 排序的有效点，用于找丢线段上下的最近点
                by_y = sorted(valid, key=lambda p: p[1])
                ys = [p[1] for p in by_y]
                for (sy, ey, ln) in segs:
                    mid_y = (sy + ey) // 2
                    # 找下方最近有效点（y >= mid_y 的最小 y）
                    x_down = None
                    for i in range(len(by_y)):
                        if by_y[i][1] >= mid_y:
                            x_down = by_y[i][0]
                            break
                    # 找上方最近有效点（y <= mid_y 的最大 y）
                    x_up = None
                    for i in range(len(by_y) - 1, -1, -1):
                        if by_y[i][1] <= mid_y:
                            x_up = by_y[i][0]
                            break
                    if x_down is not None and x_up is not None:
                        # 两有效点横坐标平均作为 X 位置
                        mx = (x_down + x_up) * 0.5
                    elif x_down is not None:
                        mx = float(x_down)
                    elif x_up is not None:
                        mx = float(x_up)
                    else:
                        continue
                    painter.setPen(QPen(QColor(255, 60, 60), 0))
                    painter.setBrush(Qt.NoBrush)
                    xs, xr = mx - 2.0, mx + 2.0
                    painter.drawLine(QPointF(xs, mid_y - 2), QPointF(xr, mid_y + 2))
                    painter.drawLine(QPointF(xs, mid_y + 2), QPointF(xr, mid_y - 2))
        # 起始行横线（原图坐标，全宽虚线：黄=左、橙=右；青=远端左、粉=远端右）
        _col_map = {"L": QColor(255, 224, 102), "R": QColor(255, 170, 64),
                    "FL": QColor(96, 220, 255), "FR": QColor(255, 120, 180)}
        for (sy, side) in self.start_lines:
            if sy is not None and sy >= 0 and sy < self.frame_h:
                painter.setPen(QPen(_col_map.get(side, QColor(255, 224, 102)), 0, Qt.DashLine))
                painter.drawLine(0, sy, self.frame_w - 1, sy)
        painter.resetTransform()
        painter.end()


class AimErrorBar(QWidget):
    """前瞻点相对图像中值的横向误差条。"""
    def __init__(self, parent=None):
        super().__init__(parent)
        self.aim_x = None
        self.center_x = 80.0
        self.frame_w = 160.0
        self.setFixedHeight(58)
        self.setStyleSheet(
            "background: #061426; border: 1px solid rgba(75,139,170,105); "
            "border-radius: 7px;")

    def set_aim_x(self, aim_x):
        self.aim_x = float(aim_x) if aim_x is not None else None
        self.update()

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing)
        painter.fillRect(self.rect(), QColor("#061426"))
        left, right = 16.0, max(17.0, float(self.width() - 16))
        bar_y = 39.0
        bar_w = right - left
        center_px = left + self.center_x / self.frame_w * bar_w

        painter.setPen(QPen(QColor("#9fc5d8"), 1.0))
        painter.drawText(QRectF(left, 3, 180, 18), Qt.AlignLeft | Qt.AlignVCenter,
                         "前瞻点 / 图像中值横向误差")
        painter.setPen(QPen(QColor("#2b7394"), 1.0))
        painter.drawLine(QPointF(left, bar_y), QPointF(right, bar_y))

        # 图像中值 x=80：浅灰白竖线。
        painter.setPen(QPen(QColor("#d9f5ff"), 1.3))
        painter.drawLine(QPointF(center_px, bar_y - 10), QPointF(center_px, bar_y + 10))
        painter.setPen(QPen(QColor("#9fc5d8"), 1.0))
        painter.drawText(QRectF(center_px - 38, bar_y - 26, 76, 14), Qt.AlignCenter,
                         "中值 x=80")

        if self.aim_x is None:
            painter.setPen(QPen(QColor("#4a6a7a"), 1.0))
            painter.drawText(QRectF(200, 3, max(1, self.width() - 216), 18),
                             Qt.AlignRight | Qt.AlignVCenter, "等待前瞻点")
            return

        aim_x = max(0.0, min(self.frame_w - 1.0, self.aim_x))
        aim_px = left + aim_x / self.frame_w * bar_w
        error = self.aim_x - self.center_x
        direction = "右" if error > 0 else ("左" if error < 0 else "居中")
        error_text = f"差值 {error:+.1f}px（{direction}）"

        painter.setPen(QPen(QColor("#f81ff8"), 1.4))
        painter.drawLine(QPointF(center_px, bar_y), QPointF(aim_px, bar_y))
        painter.setBrush(QColor("#f81ff8"))
        painter.setPen(QPen(QColor("#1b0620"), 1.0))
        painter.drawEllipse(QPointF(aim_px, bar_y), 4.0, 4.0)
        painter.setPen(QPen(QColor("#f9b6ff"), 1.0))
        painter.drawText(QRectF(200, 3, max(1, self.width() - 216), 18),
                         Qt.AlignRight | Qt.AlignVCenter, error_text)


class EdgeMonitorDialog(QDialog):
    """综合调参界面：上方三块图像（二值图+边线 / 纯边线 / 鸟瞰图），下方数字调参区。"""
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle("独立调参界面")
        self.resize(1880, 1040)
        self.setMinimumSize(1760, 980)
        self.setStyleSheet(
            "QDialog { background: #071a2d; color: #e8f7ff; "
            "border: 1px solid rgba(66, 125, 157, 130); border-radius: 8px; }"
            "QLabel#edgeTitle { color: #f3fbff; font-size: 17px; font-weight: 800; }"
            "QLabel#edgeHint { color: #9fc5d8; font-size: 12px; }"
            "QLabel#edgeStat { color: #ffd166; font-size: 14px; font-weight: 700; background: #0b2941; "
            "border: 1px solid rgba(56,125,157,150); border-radius: 6px; padding: 6px 12px; }"
            "QGroupBox { color: #d7f2ff; border: 1px solid rgba(66,125,157,120); border-radius: 6px; margin-top: 8px; }"
            "QGroupBox::title { subcontrol-origin: margin; left: 10px; padding: 0 4px; color: #9fc5d8; }"
            "QPushButton { color: #e8f7ff; background: #123b59; border: 1px solid #2b7394; "
            "border-radius: 6px; padding: 5px 14px; }"
            "QPushButton:hover { background: #185377; }"
            "QLineEdit { color: #ffd166; background: #0b2941; border: 1px solid #2b7394; "
            "border-radius: 5px; padding: 3px 8px; }"
        )
        layout = QVBoxLayout(self)
        layout.setContentsMargins(12, 10, 12, 12)
        layout.setSpacing(7)

        heading = QHBoxLayout()
        title = QLabel("独立调参界面")
        title.setObjectName("edgeTitle")
        hint = QLabel("二值图+边线(实线) / 原图轨迹 + 近远端鸟瞰等距点 / 鸟瞰图")
        hint.setObjectName("edgeHint")
        heading.addWidget(title)
        heading.addSpacing(14)
        heading.addWidget(hint)
        heading.addStretch(1)
        layout.addLayout(heading)

        split = QHBoxLayout()
        split.setSpacing(10)

        # 第一块：二值图 + 连续实线边线
        self.left_label = QLabel()
        self.left_label.setMinimumSize(360, 320)
        self.left_label.setAlignment(Qt.AlignCenter)
        self.left_label.setStyleSheet(
            "background: #061426; color: #e0f7ff; "
            "border: 1px solid rgba(75,139,170,105); border-radius: 7px;")
        split.addWidget(self.left_label, 3)

        # 第二块：上半原图完整轨迹，下半鸟瞰平滑+等距重采样轨迹。
        edge_column = QWidget()
        edge_column_layout = QVBoxLayout(edge_column)
        edge_column_layout.setContentsMargins(0, 0, 0, 0)
        edge_column_layout.setSpacing(3)
        # 独立误差横条位于二值图（左）和鸟瞰图（右）之间。
        self.aim_error_bar = AimErrorBar()
        edge_column_layout.addWidget(self.aim_error_bar)
        raw_caption = QLabel("原图边线（真实轨迹点）")
        raw_caption.setAlignment(Qt.AlignCenter)
        raw_caption.setStyleSheet("color: #9fc5d8; font-size: 11px;")
        edge_column_layout.addWidget(raw_caption)
        self.edge_label = EdgeLineLabel(point_radius=0.42)
        self.edge_label.setMinimumSize(740, 260)
        edge_column_layout.addWidget(self.edge_label, 1)
        resample_caption = QLabel("鸟瞰重采样边线（左：近端｜右：远端；7点平滑 + 1px 等距）")
        resample_caption.setAlignment(Qt.AlignCenter)
        resample_caption.setStyleSheet("color: #9fc5d8; font-size: 11px;")
        edge_column_layout.addWidget(resample_caption)
        resample_row = QHBoxLayout()
        resample_row.setSpacing(5)
        near_box = QWidget()
        near_box_layout = QVBoxLayout(near_box)
        near_box_layout.setContentsMargins(0, 0, 0, 0)
        near_box_layout.setSpacing(2)
        self.near_resample_caption = QLabel("近端：左 0 点｜右 0 点")
        self.near_resample_caption.setAlignment(Qt.AlignCenter)
        self.near_resample_caption.setStyleSheet("color: #ffd166; font-size: 11px;")
        near_box_layout.addWidget(self.near_resample_caption)
        # 近端点用于转向误差和前瞻观察，使用完整 4:3 放大画布；
        # EdgeLineLabel 按统一 scale 绘制，x/y 不会被拉伸变形。
        # 近端自动放大时，点固定为与右侧远端图相近的视觉大小；只增大点间距。
        self.near_resample_edge_label = EdgeLineLabel(
            point_radius=0.42, auto_fit=True, fixed_pixel_radius=0.95)
        self.near_resample_edge_label.setMinimumSize(640, 480)
        near_box_layout.addWidget(self.near_resample_edge_label, 1)
        resample_row.addWidget(near_box, 2)
        far_box = QWidget()
        far_box_layout = QVBoxLayout(far_box)
        far_box_layout.setContentsMargins(0, 0, 0, 0)
        far_box_layout.setSpacing(2)
        self.far_resample_caption = QLabel("远端：左 0 点｜右 0 点")
        self.far_resample_caption.setAlignment(Qt.AlignCenter)
        self.far_resample_caption.setStyleSheet("color: #72dfff; font-size: 11px;")
        far_box_layout.addWidget(self.far_resample_caption)
        self.far_resample_edge_label = EdgeLineLabel(point_radius=0.42)
        self.far_resample_edge_label.setMinimumSize(360, 270)
        far_box_layout.addWidget(self.far_resample_edge_label, 1)
        resample_row.addWidget(far_box, 1)
        edge_column_layout.addLayout(resample_row, 2)
        # 中列承载三张逐点图，宽度加倍；下方近端、远端各有足够空间显示 160×120 坐标。
        split.addWidget(edge_column, 6)

        # 第三块：鸟瞰二值图及其边线叠加。
        self.bird_label = QLabel()
        self.bird_label.setMinimumSize(360, 320)
        self.bird_label.setAlignment(Qt.AlignCenter)
        self.bird_label.setStyleSheet(
            "background: #000810; color: #e0f7ff; "
            "border: 1px solid rgba(75,139,170,105); border-radius: 7px;")
        split.addWidget(self.bird_label, 3)

        layout.addLayout(split, 1)

        # 底部：数字/调参区
        bottom = QHBoxLayout()
        bottom.setSpacing(10)

        stat_group = QGroupBox("实时数据")
        stat_layout = QVBoxLayout(stat_group)
        self.stat_label = QLabel("FPS=--  阈值=--  Lstart=(--,--)  Rstart=(--,--)  点数 L=--/R=--")
        self.stat_label.setObjectName("edgeStat")
        stat_layout.addWidget(self.stat_label)
        self.trace_points_view = QPlainTextEdit()
        self.trace_points_view.setReadOnly(True)
        self.trace_points_view.setLineWrapMode(QPlainTextEdit.NoWrap)
        self.trace_points_view.setMinimumHeight(92)
        self.trace_points_view.setStyleSheet(
            "font-family: Consolas, 'Microsoft YaHei'; font-size: 11px; "
            "color: #d9f5ff; background: #061426; border: 1px solid #2b7394; border-radius: 5px;")
        self.trace_points_view.setPlainText("等待原图边线帧…")
        stat_layout.addWidget(self.trace_points_view)
        bottom.addWidget(stat_group, 4)

        tune_group = QGroupBox("参数调节")
        tune_layout = QGridLayout(tune_group)
        tune_layout.setSpacing(6)
        self.th_edit = QLineEdit("128")
        self.kp_edit = QLineEdit("1.0")
        self.ki_edit = QLineEdit("0.0")
        self.kd_edit = QLineEdit("0.0")
        tune_layout.addWidget(QLabel("阈值t"), 0, 0)
        tune_layout.addWidget(self.th_edit, 0, 1)
        tune_layout.addWidget(QLabel("Kp"), 1, 0)
        tune_layout.addWidget(self.kp_edit, 1, 1)
        tune_layout.addWidget(QLabel("Ki"), 2, 0)
        tune_layout.addWidget(self.ki_edit, 2, 1)
        tune_layout.addWidget(QLabel("Kd"), 3, 0)
        tune_layout.addWidget(self.kd_edit, 3, 1)
        tune_layout.addWidget(QLabel("手动曝光"), 5, 0)
        self.exposure_slider = QSlider(Qt.Horizontal)
        self.exposure_slider.setRange(50, 1000)
        self.exposure_slider.setValue(200)
        self.exposure_value_label = QLabel("200")
        self.exposure_slider.valueChanged.connect(lambda value: self.exposure_value_label.setText(str(value)))
        self.exposure_slider.sliderReleased.connect(self._apply_exposure)
        tune_layout.addWidget(self.exposure_slider, 5, 1)
        tune_layout.addWidget(self.exposure_value_label, 5, 2)
        exposure_btn = QPushButton("应用曝光")
        exposure_btn.clicked.connect(self._apply_exposure)
        tune_layout.addWidget(exposure_btn, 6, 0, 1, 3)
        apply_btn = QPushButton("下发参数")
        apply_btn.clicked.connect(self._apply_params)
        tune_layout.addWidget(apply_btn, 4, 0, 1, 2)
        bottom.addWidget(tune_group, 3)

        layout.addLayout(bottom)

        self._left_image = None
        self._overlay = {}
        self._bird_image = None
        self._raw_image = None
        self._frame_w = 160
        self._frame_h = 120
        self._throttle_active = False

    def _apply_exposure(self):
        """下发手动曝光值；滑条释放或点击按钮时发送，避免拖动期间堆积 TCP 命令。"""
        value = self.exposure_slider.value()
        if self.parent() is not None and hasattr(self.parent(), "send_car_bytes"):
            self.parent().send_car_bytes(f"$EXPOSURE,{value}\r\n".encode("ascii"), f"手动曝光={value}")

    def _apply_params(self):
        # 通过父窗口 TCP 通道下发参数（父窗口需实现 send_car_text 之类，未实现则仅打印）
        try:
            th = int(self.th_edit.text().strip())
            kp = float(self.kp_edit.text().strip())
            ki = float(self.ki_edit.text().strip())
            kd = float(self.kd_edit.text().strip())
            txt = f" {th} {kp} {ki} {kd}"
            if self.parent() is not None and hasattr(self.parent(), "send_car_bytes"):
                self.parent().send_car_bytes(txt.encode(), "调参下发")
            else:
                print("[TUNE]", txt)
        except Exception as e:
            print(f"[TUNE] 参数格式错误: {e}")

    def set_data(self, raw_image, overlay, width, height, bird_image=None):
        """raw_image: 二值图像 QImage；overlay: color565 -> 点列表；bird_image: 鸟瞰二值图
        只缓存最新数据，由 100ms 定时器统一重绘，避免高频 setPixmap 闪烁。"""
        # 统一用持久 overlay（boundary 帧实时更新的最新数据），
        # 避免图线配对机制让新旧代际数据交替推送造成位置跳变
        src = getattr(self.parent(), 'overlay_points', None) if self.parent() else None
        if src is None or not src:
            src = overlay
        self._raw_image = raw_image
        self._overlay = dict(src) if src else {}
        self._bird_image = bird_image
        # 主图帧 width 含信息栏(+138，如 160+138=298)，裁回真实图宽 160；
        # 鸟瞰帧 width 为真实鸟瞰宽（BIRD_W=188），保持原值让中间图红蓝(鸟瞰坐标)完整显示
        width = int(width) if width else 160
        height = int(height) if height else 120
        if width > 200:
            width = 160
        self._frame_w = width
        self._frame_h = height
        if not self._throttle_active:
            self._throttle_active = True
            QTimer.singleShot(100, self._flush)

    def _flush(self):
        """定时重绘：合并最新缓存一次性刷新三个显示区"""
        self._throttle_active = False
        raw_image = getattr(self, "_raw_image", None)
        overlay = getattr(self, "_overlay", {})
        bird_image = getattr(self, "_bird_image", None)
        width = getattr(self, "_frame_w", 160)
        height = getattr(self, "_frame_h", 120)
        # 起始行起点（原图 + 鸟瞰坐标），供三图横线绘制
        parent = self.parent()
        lx, ly = getattr(parent, "car_lstart", (-1, -1)) if parent else (-1, -1)
        rx, ry = getattr(parent, "car_rstart", (-1, -1)) if parent else (-1, -1)
        blx, bly = getattr(parent, "car_bird_lstart", (-1, -1)) if parent else (-1, -1)
        brx, bry = getattr(parent, "car_bird_rstart", (-1, -1)) if parent else (-1, -1)
        flx, fly = getattr(parent, "car_far_lstart", (-1, -1)) if parent else (-1, -1)
        frx, fry = getattr(parent, "car_far_rstart", (-1, -1)) if parent else (-1, -1)
        fblx, fbly = getattr(parent, "car_far_bird_lstart", (-1, -1)) if parent else (-1, -1)
        fbrx, fbry = getattr(parent, "car_far_bird_rstart", (-1, -1)) if parent else (-1, -1)
        # 中间图：只显示原图坐标边线（黄=近端左/橙=近端右/紫=远端左/浅蓝=远端右，像素点）。
        # 鸟瞰坐标红/蓝线已从中间图移除（只看第三块鸟瞰监视），避免重复
        raw_only = {k: v for k, v in overlay.items()
                    if k in (0xFFE0, 0xFDC0, 0xA81F, 0x05FF, 0xFD20)}
        # 近端鸟瞰小图直接使用板端的完整迷宫轨迹：近左红、近右蓝。
        # 不取等距重采样数组，确保原图找到的 39 个点逐点显示。
        near_resampled_bird = {k: v for k, v in overlay.items()
                                if k in (0xF800, 0x001F, 0x07E0)}
        # 误差参考须与前瞻点位于同一行：参考点固定 x=80、y 取前瞻点 y。
        # 这样线路居中时灰白参考十字和洋红前瞻十字完全重合。
        aim_pts = list(overlay.get(0xF81F, []))
        if aim_pts:
            near_resampled_bird[0xBDF7] = [(80.0, float(aim_pts[0][1]))]
            near_resampled_bird[0xF81F] = aim_pts
        far_resampled_bird = {k: v for k, v in overlay.items()
                               if k in (0xA83F, 0x05DF)}
        resampled_bird = {**near_resampled_bird, **far_resampled_bird}
        # 原图 boundary 帧逐点发送的真实数据：中间图的点数及坐标直接以此处为准。
        trace_rows = []
        for color565, name in ((0xFFE0, "近左 黄"), (0xFDC0, "近右 橙"),
                               (0xA81F, "远左 紫"), (0x05FF, "远右 浅蓝"),
                               (0xFD20, "近端中线 紫")):
            points = raw_only.get(color565, [])
            coordinates = " ".join(f"({int(x)},{int(y)})" for x, y in points)
            trace_rows.append(f"{name}: {len(points)} 点  {coordinates}")
        trace_text = "\n".join(trace_rows)
        if self.trace_points_view.toPlainText() != trace_text:
            self.trace_points_view.setPlainText(trace_text)
        # 丢线段映射到颜色：左线(0xFFE0)->L段 右线(0xFDC0)->R段，用于左图(原图坐标) X 标记
        loss_map = {}
        parent = self.parent()
        loss = getattr(parent, "car_loss", None) if parent else None
        if loss:
            _lv, _ls, lsegs, _rv, _rs, rsegs = loss
            if lsegs:
                loss_map[0xFFE0] = lsegs
            if rsegs:
                loss_map[0xFDC0] = rsegs
        # 近端鸟瞰小图：红蓝天线贴左右边缘显示太宽，绕中心x=80收窄到0.5
        _nBIRD_W = 160.0
        _nCX = _nBIRD_W / 2.0
        _nXS = 0.2
        for _c in list(near_resampled_bird.keys()):
            near_resampled_bird[_c] = [(_nCX + (x - _nCX) * _nXS, y)
                                        for (x, y) in near_resampled_bird[_c]]
        self.edge_label.set_overlay(raw_only, width, height, loss_map,
                                    start_lines=[(ly, "L"), (ry, "R")])
        self.near_resample_edge_label.set_overlay(near_resampled_bird, 160, 120)
        self.far_resample_edge_label.set_overlay(far_resampled_bird, 160, 120)
        aim_pts = near_resampled_bird.get(0xF81F, [])
        lateral_error = "横向差=--"
        if aim_pts:
            aim_x = float(aim_pts[0][0])
            lateral_error = f"横向差={aim_x - 80.0:+.1f}px"
            self.aim_error_bar.set_aim_x(aim_x)
        else:
            self.aim_error_bar.set_aim_x(None)
        self.near_resample_caption.setText(
            f"近端完整轨迹：左 {len(near_resampled_bird.get(0xF800, []))} 点｜右 {len(near_resampled_bird.get(0x001F, []))} 点｜"
            f"逐点鸟瞰显示｜滚轮缩放/双击复位｜洋红=前瞻｜灰白=同前瞻行的图像中值(x=80)｜{lateral_error}")
        self.far_resample_caption.setText(
            f"远端：左 {len(far_resampled_bird.get(0xA83F, []))} 点｜右 {len(far_resampled_bird.get(0x05DF, []))} 点")

        # 第三块：鸟瞰二值图为底图，叠加四条鸟瞰边线与起始行横线。
        # 同样用 (80, 前瞻 y) 显示误差参考点，避免与前瞻点比较时跨行。
        bird_overlay = dict(overlay)
        if aim_pts:
            bird_overlay[0xBDF7] = [(80.0, float(aim_pts[0][1]))]
        bw = bh = 0
        if bird_image is not None and not bird_image.isNull():
            bw, bh = bird_image.width(), bird_image.height()
        if bw <= 0 or bh <= 0:
            bw, bh = 160, 120   # IPM_BIRD_W × IPM_BIRD_H 兜底尺寸（160x120）
        if bird_image is not None and not bird_image.isNull():
            bimg = bird_image.copy().convertToFormat(QImage.Format_RGB32)
        else:
            bimg = QImage(bw, bh, QImage.Format_RGB32)
            bimg.fill(QColor(18, 22, 30))
        bp = QPainter(bimg)
        bp.setRenderHint(QPainter.Antialiasing)
        # 鸟瞰二值图叠加完整迷宫轨迹和重采样轨迹；洋红十字=前瞻点，浅灰白十字=同一行 x=80 基准。
        # 前瞻点最后绘制，居中重合时仍能看到洋红标记。
        for color565, pts in sorted(bird_overlay.items(), key=lambda item: item[0] == 0xF81F):
            if not pts or color565 not in (0xF800, 0x001F, 0xFFFF, 0x07FF,
                                            0xFFE1, 0xFDC1, 0xA83F, 0x05DF,
                                            0x07E0, 0xF81F, 0xBDF7):
                continue
            valid = [(x, y) for (x, y) in pts
                     if 0 <= x < bw and 0 <= y < bh]
            if not valid:
                continue
            # 显示层保持原坐标（背景二值图和overlay点必须对齐，不再压缩）
            valid = [(x, y) for (x, y) in valid]
            color = self.edge_label._rgb565(color565)
            bp.setPen(QPen(color, 1.4 if color565 in (0xF81F, 0xBDF7) else 0))
            bp.setBrush(color)
            if color565 in (0xF81F, 0xBDF7):
                for (x, y) in valid:
                    bp.drawLine(int(x) - 3, int(y), int(x) + 3, int(y))
                    bp.drawLine(int(x), int(y) - 3, int(x), int(y) + 3)
                continue
            if color565 == 0x07E0:
                # 中线：大点+十字，在鸟瞰图上明显区分于红蓝边线
                bp.setPen(QPen(QColor(0, 255, 0), 1))
                bp.setBrush(QColor(0, 255, 0))
                for (x, y) in valid:
                    bp.drawEllipse(QPointF(float(x), float(y)), 1.8, 1.8)
                    bp.drawLine(int(x) - 3, int(y), int(x) + 3, int(y))
                    bp.drawLine(int(x), int(y) - 3, int(x), int(y) + 3)
                continue
            radius = 0.75
            for (x, y) in valid:
                bp.drawEllipse(QPointF(float(x), float(y)), radius, radius)
        # 起始行横线（鸟瞰坐标：黄=左、橙=右）
        for (by0, side) in ((bly, "L"), (bry, "R")):
            if by0 is not None and by0 >= 0 and by0 < bh:
                col = (QColor(255, 224, 102) if side == "L" else QColor(255, 170, 64))
                bp.setPen(QPen(col, 1, Qt.DashLine))
                bp.drawLine(0, by0, bw - 1, by0)
        # 远端起始行：一根青色虚线（鸟瞰坐标，FBL/FR 平均 y）
        _far_by = [v for v in (fbly, fbry) if v is not None and v >= 0 and v < bh]
        if _far_by:
            _far_y = int(sum(_far_by) / len(_far_by))
            bp.setPen(QPen(QColor(96, 220, 255), 1, Qt.DashLine))
            bp.drawLine(0, _far_y, bw - 1, _far_y)
        bp.end()
        try:
            pix = QPixmap.fromImage(bimg)
            if not pix.isNull():
                self.bird_label.setPixmap(pix.scaled(
                    self.bird_label.width(), self.bird_label.height(),
                    Qt.KeepAspectRatio, Qt.SmoothTransformation))
        except Exception as e:
            print(f"[FLUSH-bird] setPixmap 异常: {e}")

        # 第一块：二值图 + 原图坐标原始边线（黄/橙像素点）+ 丢线 X 标记
        if raw_image is not None and not raw_image.isNull():
            rgb = raw_image.copy().convertToFormat(QImage.Format_RGB32)
            painter = QPainter(rgb)
            painter.setRenderHint(QPainter.Antialiasing)
            for color565, pts in overlay.items():
                if not pts:
                    continue
                # 第一块画原图坐标边线，并显示近端中线（紫 0xFD20）。
                # 鸟瞰坐标红/蓝留给右侧鸟瞰监视图。
                if color565 not in (0xFFE0, 0xFDC0, 0xA81F, 0x05FF, 0xFD20):
                    continue
                col = self.edge_label._rgb565(color565)
                valid = [(x, y) for (x, y) in pts
                         if 0 <= x < width and 0 <= y < height]
                if not valid:
                    continue
                # 点线显示：虚线按顺序连接相邻点 + 每个点画小圆点（连成线又能看清每个点/毛刺）
                painter.setPen(QPen(col, 0, Qt.DashLine))
                for i in range(len(valid) - 1):
                    x1, y1 = valid[i]
                    x2, y2 = valid[i + 1]
                    painter.drawLine(QPointF(float(x1), float(y1)),
                                     QPointF(float(x2), float(y2)))
                painter.setPen(QPen(col, 0))
                painter.setBrush(col)
                for (x, y) in valid:
                    painter.drawEllipse(QPointF(float(x), float(y)), 0.7, 0.7)
                # 丢线段 X 标记（原图坐标）
                segs = loss_map.get(color565, [])
                if segs and valid:
                    by_y = sorted(valid, key=lambda p: p[1])
                    for (sy, ey, ln) in segs:
                        mid_y = (sy + ey) // 2
                        x_down = None
                        for i in range(len(by_y)):
                            if by_y[i][1] >= mid_y:
                                x_down = by_y[i][0]
                                break
                        x_up = None
                        for i in range(len(by_y) - 1, -1, -1):
                            if by_y[i][1] <= mid_y:
                                x_up = by_y[i][0]
                                break
                        if x_down is not None and x_up is not None:
                            mx = (x_down + x_up) // 2   # int：drawLine 不收 float
                            painter.setPen(QPen(QColor(255, 60, 60), 1))
                            painter.drawLine(mx - 2, mid_y - 2, mx + 2, mid_y + 2)
                            painter.drawLine(mx - 2, mid_y + 2, mx + 2, mid_y - 2)
            # 起始行横线（原图坐标，全宽虚线：黄=左、橙=右）
            for (sy, side) in ((ly, "L"), (ry, "R")):
                if sy is not None and sy >= 0 and sy < height:
                    col = (QColor(255, 224, 102) if side == "L" else QColor(255, 170, 64))
                    painter.setPen(QPen(col, 1, Qt.DashLine))
                    painter.drawLine(0, sy, width - 1, sy)
            # 远端起始行：一根青色虚线（FL/FR 平均 y，只画一根避免两根线）
            _far_ys = [v for v in (fly, fry) if v is not None and v >= 0 and v < height]
            if _far_ys:
                _far_y = int(sum(_far_ys) / len(_far_ys))
                painter.setPen(QPen(QColor(96, 220, 255), 1, Qt.DashLine))
                painter.drawLine(0, _far_y, width - 1, _far_y)
            painter.end()
            try:
                pix = QPixmap.fromImage(rgb)
                if not pix.isNull():
                    self.left_label.setPixmap(pix.scaled(
                        self.left_label.width(), self.left_label.height(),
                        Qt.KeepAspectRatio, Qt.SmoothTransformation))
            except Exception as e:
                print(f"[FLUSH-left] setPixmap 异常: {e}")

        # 底部数据刷新
        parent = self.parent()
        fps = getattr(parent, "car_fps", 0) if parent else 0
        th = getattr(parent, "car_threshold", -1) if parent else -1
        lx, ly = getattr(parent, "car_lstart", (-1, -1)) if parent else (-1, -1)
        rx, ry = getattr(parent, "car_rstart", (-1, -1)) if parent else (-1, -1)
        left_n = len(raw_only.get(0xFFE0, []))   # 原图近端左线图传实点数
        right_n = len(raw_only.get(0xFDC0, []))  # 原图近端右线图传实点数
        far_left_n = len(raw_only.get(0xA81F, []))
        far_right_n = len(raw_only.get(0x05FF, []))
        res_l = len(overlay.get(0xF800, []))    # 鸟瞰重采样左线点数
        res_r = len(overlay.get(0x001F, []))    # 鸟瞰重采样右线点数
        th_str = "--" if th < 0 else str(th)
        # 近端/远端起始行（起点 y，-1 = 未找到）
        far_counts = getattr(parent, "car_far_counts", (-1, -1))
        fln_str = str(far_counts[0]) if far_counts and far_counts[0] >= 0 else "--"
        frn_str = str(far_counts[1]) if far_counts and far_counts[1] >= 0 else "--"
        rc = getattr(parent, "car_resampled_counts", (-1, -1, -1)) if parent else (-1, -1, -1)
        rln_str = str(rc[0]) if rc and rc[0] >= 0 else "--"
        rrn_str = str(rc[1]) if rc and rc[1] >= 0 else "--"
        mn_str = str(rc[2]) if rc and rc[2] >= 0 else "--"
        fly, fry = getattr(parent, "car_far_lstart", (-1, -1))[1] if parent else -1, \
                   getattr(parent, "car_far_rstart", (-1, -1))[1] if parent else -1
        ly_str = "--" if ly < 0 else str(ly)
        ry_str = "--" if ry < 0 else str(ry)
        fly_str = "--" if fly < 0 else str(fly)
        fry_str = "--" if fry < 0 else str(fry)
        self.stat_label.setText(
            f"FPS={fps}  阈值={th_str}\n"
            f"图传实点：近端 左={left_n} 右={right_n} | 远端 左={far_left_n} 右={far_right_n}\n"
            f"重采样后：边线 左={rln_str} 右={rrn_str} | 中线={mn_str}\n"
            f"按行有效：远端 左={fln_str} 右={frn_str} | 近起 左={ly_str} 右={ry_str} | 远起 左={fly_str} 右={fry_str}")
class OfflineMapWidget(QWidget):
    """Native Qt map canvas backed by downloaded 16-z zoom tiles."""
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setMinimumSize(320, 240)
        self.lat = 30.7299
        self.lon = 103.9468
        self.track = []
        self.has_gps_fix = False
        self.manual_points = []
        self.manual_track = []
        self.pan_x = 0
        self.pan_y = 0
        self.press_pos = None
        self.dragging = False
        self.setMouseTracking(True)
        self.zoom = 16
        self.osm_ways = []
        self.osm_bounds = None
        self.load_osm()

    def load_osm(self):
        if not OSM_PATH.exists():
            return
        try:
            root = ET.parse(str(OSM_PATH)).getroot()
            nodes = {n.attrib["id"]: (float(n.attrib["lat"]), float(n.attrib["lon"]))
                     for n in root.findall("node")}
            bounds = root.find("bounds")
            if bounds is not None:
                self.osm_bounds = tuple(float(bounds.attrib[k]) for k in ("minlat", "minlon", "maxlat", "maxlon"))
            for way in root.findall("way"):
                pts = [nodes[r.attrib["ref"]] for r in way.findall("nd") if r.attrib["ref"] in nodes]
                if len(pts) >= 2:
                    self.osm_ways.append(pts)
            if self.osm_bounds:
                self.lat = (self.osm_bounds[0] + self.osm_bounds[2]) / 2
                self.lon = (self.osm_bounds[1] + self.osm_bounds[3]) / 2
        except Exception:
            self.osm_ways = []

    @staticmethod
    def tile_xy(lat, lon, zoom):
        import math
        n = 2 ** zoom
        x = (lon + 180.0) / 360.0 * n
        y = (1.0 - math.asinh(math.tan(math.radians(lat))) / math.pi) / 2.0 * n
        return x, y

    def set_point(self, lat, lon):
        self.lat, self.lon = lat, lon
        self.has_gps_fix = True
        self.track.append((lat, lon))
        self.track = self.track[-1000:]
        self.update()

    def center_on(self, lat, lon):
        self.lat, self.lon = lat, lon
        self.pan_x = 0
        self.pan_y = 0
        self.update()

    def wheelEvent(self, event):
        step = 1 if event.angleDelta().y() > 0 else -1
        self.zoom = max(14, min(19, self.zoom + step))
        self.update()
        event.accept()

    def screen_to_geo(self, pos):
        import math
        cx, cy = self.tile_xy(self.lat, self.lon, 16)
        tile_size = 256 * (2 ** (self.zoom - 16))
        x = cx + (pos.x() - self.width() / 2 - self.pan_x) / tile_size
        y = cy + (pos.y() - self.height() / 2 - self.pan_y) / tile_size
        n = 2 ** 16
        lon = x / n * 360.0 - 180.0
        lat = math.degrees(math.atan(math.sinh(math.pi * (1.0 - 2.0 * y / n))))
        return lat, lon

    def mousePressEvent(self, event):
        if event.button() == Qt.LeftButton:
            self.press_pos = event.pos()
            self.dragging = False
        event.accept()

    def mouseMoveEvent(self, event):
        if self.press_pos is not None and event.buttons() & Qt.LeftButton:
            dx = event.pos().x() - self.press_pos.x()
            dy = event.pos().y() - self.press_pos.y()
            if abs(dx) + abs(dy) > 4:
                self.dragging = True
                self.pan_x += dx
                self.pan_y += dy
                self.press_pos = event.pos()
                self.update()
        event.accept()

    def mouseReleaseEvent(self, event):
        if event.button() == Qt.LeftButton and self.press_pos is not None:
            if not self.dragging:
                self.manual_track.append(self.screen_to_geo(event.pos()))
                self.manual_track = self.manual_track[-1000:]
                self.update()
            self.press_pos = None
            self.dragging = False
        event.accept()

    def mouseDoubleClickEvent(self, event):
        point = self.screen_to_geo(event.pos())
        self.manual_points.append(point)
        self.manual_track.append(point)
        self.update()
        event.accept()

    def paintEvent(self, event):
        p = QPainter(self)
        p.fillRect(self.rect(), QBrush(Qt.white))
        cx, cy = self.tile_xy(self.lat, self.lon, 16)
        tile_size = 256 * (2 ** (self.zoom - 16))
        px, py = self.width() / 2 + self.pan_x, self.height() / 2 + self.pan_y
        x0, y0 = int(cx), int(cy)
        radius = max(3, int(max(self.width(), self.height()) / max(tile_size, 1)) + 2)
        for ty in range(y0 - radius, y0 + radius + 1):
            for tx in range(x0 - radius, x0 + radius + 1):
                path = TILE_DIR / f"{tx}_{ty}.png"
                if path.exists():
                    img = QPixmap(str(path))
                    p.drawPixmap(int(px + (tx - cx) * tile_size), int(py + (ty - cy) * tile_size), int(tile_size), int(tile_size), img)
        def point(pos):
            x, y = self.tile_xy(pos[0], pos[1], 16)
            return px + (x - cx) * tile_size, py + (y - cy) * tile_size
        if self.osm_ways:
            p.setPen(QPen(Qt.darkGray, 1))
            for way in self.osm_ways:
                pts = [point for point in (self.tile_xy(a, b, self.zoom) for a, b in way)]
                for a, b in zip(pts, pts[1:]):
                    p.drawLine(int(px + (a[0] - cx) * tile_size), int(py + (a[1] - cy) * tile_size),
                               int(px + (b[0] - cx) * tile_size), int(py + (b[1] - cy) * tile_size))
        if len(self.track) > 1:
            pen = QPen(Qt.red, 3)
            p.setPen(pen)
            for a, b in zip(self.track, self.track[1:]):
                p.drawLine(*map(int, point(a) + point(b)))
        if len(self.manual_track) > 1:
            p.setPen(QPen(Qt.blue, 2))
            for a, b in zip(self.manual_track, self.manual_track[1:]):
                p.drawLine(*map(int, point(a) + point(b)))
        if self.has_gps_fix:
            mx, my = point((self.lat, self.lon))
            p.setPen(QPen(Qt.darkRed, 2))
            p.setBrush(QBrush(Qt.red))
            p.drawEllipse(int(mx - 7), int(my - 7), 14, 14)
        for index, manual_point in enumerate(self.manual_points, 1):
            mx, my = point(manual_point)
            p.setPen(QPen(Qt.darkBlue, 2))
            p.setBrush(QBrush(Qt.blue))
            p.drawEllipse(int(mx - 7), int(my - 7), 14, 14)
            p.drawText(int(mx + 10), int(my - 10), f"标记{index} {manual_point[0]:.6f}, {manual_point[1]:.6f}")
        p.setPen(Qt.darkGray)
        p.drawText(10, 22, f"学校离线地图  LAT {self.lat:.6f}  LON {self.lon:.6f}")


def nmea_to_decimal(value: str, hemi: str):
    if not value:
        return None
    try:
        raw = float(value)
    except ValueError:
        return None
    deg = int(raw / 100)
    minute = raw - deg * 100
    dec = deg + minute / 60.0
    if hemi in ("S", "W"):
        dec = -dec
    return dec


def parse_nmea(line: str):
    line = line.strip()
    if not line.startswith("$"):
        return None

    bdta_match = re.match(r"^\$BDTA\s*,?\s*([-+]?\d+(?:\.\d+)?)", line, re.IGNORECASE)
    if bdta_match:
        return {"raw": line, "type": "BDTA", "kind": "BDTA", "heading": bdta_match.group(1)}

    body = line[1:].split("*", 1)[0]
    parts = body.split(",")
    if not parts:
        return None

    if parts[0].upper() == "TX":
        return {
            "raw": line,
            "type": "TX",
            "kind": "TX",
            "payload": ",".join(parts[1:]),
        }

    if parts[0].upper() == "PWM":
        return {
            "raw": line,
            "type": "PWM",
            "kind": "PWM_ECHO",
            "cmd": parts[1] if len(parts) > 1 else "",
        }

    if parts[0].upper() == "PWMSTAT" and len(parts) >= 8:
        try:
            return {
                "raw": line,
                "type": "PWMSTAT",
                "kind": "PWMSTAT",
                "lat": float(parts[1]),
                "lon": float(parts[2]),
                "heading": float(parts[3]),
                "steer_pwm": parts[4],
                "throttle_pwm": parts[5],
                "enable": parts[6],
                "flag": parts[7],
            }
        except ValueError:
            return {"raw": line, "type": "PWMSTAT", "kind": "PWMSTAT"}

    msg_type = parts[0][-3:]
    result = {"raw": line, "type": msg_type}

    if msg_type == "GGA" and len(parts) >= 10:
        result.update(
            {
                "kind": "GGA",
                "utc": parts[1],
                "lat": nmea_to_decimal(parts[2], parts[3]),
                "lon": nmea_to_decimal(parts[4], parts[5]),
                "fix": parts[6] or "0",
                "sats": parts[7] or "0",
                "hdop": parts[8] or "",
                "alt": parts[9] or "",
            }
        )
        return result

    if msg_type == "RMC" and len(parts) >= 10:
        result.update(
            {
                "kind": "RMC",
                "utc": parts[1],
                "status": parts[2] or "V",
                "lat": nmea_to_decimal(parts[3], parts[4]),
                "lon": nmea_to_decimal(parts[5], parts[6]),
                "speed_knots": parts[7] or "",
                "course": parts[8] or "",
                "date": parts[9] or "",
            }
        )
        return result

    return result


def parse_smartcar_values(line: str):
    """Parse VOFA/FireWater-like numeric channels from CSV text."""
    text = line.strip()
    if not text:
        return None
    if text.startswith("$"):
        body = text[1:].split("*", 1)[0]
        parts = body.split(",")
        if not parts:
            return None
        tag = parts[0].upper()
        if tag in ("CAR", "VOFA", "DATA"):
            parts = parts[1:]
        else:
            return None
    else:
        parts = re.split(r"[,\s]+", text)
    values = []
    for part in parts:
        if part == "":
            continue
        try:
            values.append(float(part))
        except ValueError:
            return None
    return values if values else None


def parse_seekfree_oscilloscope_frames(buffer: bytes):
    """Parse SeekFree assistant oscilloscope frames.

    Frame sent by seekfree_assistant_oscilloscope_send:
    0xAA, checksum, 0x10, channel_count, data_type, reserve[3], float data...
    checksum = sum(all bytes with checksum byte treated as 0) & 0xFF.
    """
    frames = []
    pos = 0
    while True:
        start = buffer.find(b"\xAA", pos)
        if start < 0:
            return frames, b""
        if len(buffer) - start < 7:
            return frames, buffer[start:]

        cmd = buffer[start + 2]
        if cmd != 0x10:
            pos = start + 1
            continue

        channel_count = buffer[start + 3]
        if not (1 <= channel_count <= 16):
            pos = start + 1
            continue

        frame_len = 7 + channel_count * 4
        if len(buffer) - start < frame_len:
            return frames, buffer[start:]

        frame = buffer[start:start + frame_len]
        checksum = frame[1]
        calc = (frame[0] + sum(frame[2:])) & 0xFF
        if checksum != calc:
            pos = start + 1
            continue

        values = []
        data = frame[7:]
        for index in range(channel_count):
            raw = data[index * 4:index * 4 + 4]
            # 逐飞 TC264 默认小端 float；如果以后接 STC 大端，再在这里补切换。
            values.append(struct.unpack("<f", raw)[0])
        frames.append(values)
        pos = start + frame_len


def parse_seekfree_binary_frames(buffer: bytes):
    """Parse SeekFree assistant binary frames for smart-car page.

    Supported:
    - 0xAA/0x10 oscilloscope float channels
    - 0xAA/0x02 camera grayscale/RGB565/binary image
    - 0xAA/0xA9 lane edge (left + right, 120 rows)
    """
    events = []
    pos = 0
    while True:
        start = buffer.find(b"\xAA", pos)
        if start < 0:
            return events, b""
        if len(buffer) - start < 4:
            return events, buffer[start:]

        # STC32G144K 新版逐飞助手协议：
        # AA, function(02), camera_type, length, width(BE), height(BE)
        # 图像头共 8 字节，后面直接跟图像数据，无额外校验字节。
        if buffer[start + 1] == 0x02:
            if len(buffer) - start < 8:
                return events, buffer[start:]
            camera_field = buffer[start + 2]
            header_length = buffer[start + 3]
            width_be = (buffer[start + 4] << 8) | buffer[start + 5]
            height_be = (buffer[start + 6] << 8) | buffer[start + 7]
            width_le = buffer[start + 4] | (buffer[start + 5] << 8)
            height_le = buffer[start + 6] | (buffer[start + 7] << 8)
            # STC32/C251 工程实际 TCP 流里宽高是 BC 00 / 78 00，即小端；
            # 部分逐飞库资料/平台可能表现为大端，所以这里自动兼容两种。
            if 0 < width_le <= 1000 and 0 < height_le <= 1000:
                width, height = width_le, height_le
                endian = "LE"
            else:
                width, height = width_be, height_be
                endian = "BE"
            camera_type = (camera_field >> 5) & 0x07
            has_image = not bool(camera_field & 0x10)
            if header_length < 8 or width <= 0 or height <= 0 or width > 1000 or height > 1000:
                pos = start + 1
                continue
            if camera_type == 1:
                image_size = (width * height) // 8
            elif camera_type == 2:
                image_size = (width * height) // 8   # 鸟瞰二值图（LS2K0300 net_send_bird）
            elif camera_type == 3:
                image_size = width * height * 2
            else:
                image_size = width * height
            if not has_image:
                frame_len = 8
            else:
                frame_len = 8 + image_size
            if len(buffer) - start < frame_len:
                return events, buffer[start:]
            if has_image:
                events.append(("image", {
                    "camera_type": camera_type,
                    "data_type": 0,
                    "width": width,
                    "height": height,
                    "data": buffer[start + 8:start + frame_len],
                    "protocol": "stc32",
                    "endian": endian,
                }))
            pos = start + frame_len
            continue

        # TC264/旧版协议：
        # AA, checksum, command(10/02), ...
        if len(buffer) - start < 7:
            return events, buffer[start:]
        cmd = buffer[start + 2]
        if cmd == 0x10:
            channel_count = buffer[start + 3]
            if not (1 <= channel_count <= 16):
                pos = start + 1
                continue
            frame_len = 8 + channel_count * 4
            if len(buffer) - start < frame_len:
                return events, buffer[start:]
            frame = buffer[start:start + frame_len]
            checksum = frame[1]
            calc = (frame[0] + sum(frame[2:])) & 0xFF
            if checksum != calc:
                pos = start + 1
                continue
            data = frame[8:]
            values = [struct.unpack("<f", data[i * 4:i * 4 + 4])[0] for i in range(channel_count)]
            events.append(("values", values))
            pos = start + frame_len
            continue

        # 逐飞 CAMERA BOUNDARY 点/线帧:
        # AA checksum 03 data_type count(LE16) color(LE16,RGB565) + points
        # data_type: 0=UINT8(2B/pt) 1=UINT16(4B/pt); checksum只覆盖config的[2..7]
        if cmd == 0x03:
            if len(buffer) - start < 8:
                return events, buffer[start:]
            data_type = buffer[start + 3]
            pt_count = buffer[start + 4] | (buffer[start + 5] << 8)
            color = buffer[start + 6] | (buffer[start + 7] << 8)
            point_size = 4 if data_type == 0x01 else 2
            bframe_len = 8 + pt_count * point_size
            if pt_count > 512 or len(buffer) - start < bframe_len:
                pos = start + 1
                continue
            calc_bs = (buffer[start] + sum(buffer[start + 2:start + 8])) & 0xFF
            if calc_bs != buffer[start + 1]:
                pos = start + 1
                continue
            pts = []
            p = start + 8
            ok = True
            for _pt in range(pt_count):
                if data_type == 0x01:
                    if p + 4 > len(buffer):
                        ok = False
                        break
                    x = buffer[p] | (buffer[p + 1] << 8)
                    y = buffer[p + 2] | (buffer[p + 3] << 8)
                    p += 4
                else:
                    if p + 2 > len(buffer):
                        ok = False
                        break
                    x = buffer[p]
                    y = buffer[p + 1]
                    p += 2
                # 完整鸟瞰轨迹使用 UINT16 定点格式：值为鸟瞰坐标 × 16。
                # 其它 UINT16 boundary 协议仍保持原有整数坐标含义。
                if data_type == 0x01 and color in (0xF800, 0x001F, 0xFFFF, 0x07FF,
                                                   0xA83F, 0x05DF, 0xF81F, 0xBDF7,
                                                   0x07E0):
                    x /= 16.0
                    y /= 16.0
                pts.append((x, y))
            if ok:
                events.append(("boundary", {"color": color, "points": pts}))
            pos = start + bframe_len
            continue

        if cmd == 0x02:
            if len(buffer) - start < 10:
                return events, buffer[start:]
            camera_type = buffer[start + 3]
            width = buffer[start + 4] | (buffer[start + 5] << 8)
            height = buffer[start + 6] | (buffer[start + 7] << 8)
            data_type = buffer[start + 8]
            if width <= 0 or height <= 0 or width > 1000 or height > 1000:
                pos = start + 1
                continue
            if camera_type == 0x03:
                image_size = width * height * 2
            elif camera_type == 0x01:
                image_size = (width * height) // 8
            elif camera_type == 0x02:
                image_size = (width * height) // 8   # 鸟瞰二值图（LS2K0300 net_send_bird）
            else:
                image_size = width * height
            frame_len = 10 + image_size
            if len(buffer) - start < frame_len:
                return events, buffer[start:]
            frame = buffer[start:start + frame_len]
            checksum = frame[1]
            calc = (frame[0] + sum(frame[2:10])) & 0xFF
            if checksum != calc:
                pos = start + 1
                continue
            image_data = frame[10:]
            events.append(("image", {
                "camera_type": camera_type,
                "data_type": data_type,
                "width": width,
                "height": height,
                "data": image_data,
            }))
            pos = start + frame_len
            continue

        pos = start + 1


def make_seekfree_debug_param_frame(channel_index: int, value: float) -> bytes:
    """Build one SeekFree assistant debug-param frame: 0x55, sum, 0x20, channel, float."""
    channel = max(1, min(255, int(channel_index)))
    body = bytes([0x55, 0x00, 0x20, channel]) + struct.pack("<f", float(value))
    checksum = sum(body) & 0xFF
    return bytes([0x55, checksum, 0x20, channel]) + body[4:]


def get_local_ipv4_addresses():
    addresses = []
    seen = set()

    def add_ip(ip, name=""):
        if not ip or ip.startswith("127.") or ip in seen:
            return
        parts = ip.split(".")
        if len(parts) != 4:
            return
        try:
            nums = [int(p) for p in parts]
        except ValueError:
            return
        if any(n < 0 or n > 255 for n in nums):
            return
        seen.add(ip)
        score = 0
        text = f"{name} {ip}".lower()
        if "wi-fi" in text or "wlan" in text or "wireless" in text or "无线" in text:
            score -= 30
        if ip == "192.168.146.248":
            score -= 100   # 当前 LS2K0300 Wi-Fi 网段的上位机地址。
        elif ip.startswith("192.168.220."):
            score -= 25
        elif ip.startswith("192.168."):
            score -= 15
        elif ip.startswith("10.") or ip.startswith("172."):
            score -= 8
        addresses.append((score, ip, name))

    try:
        host = socket.gethostname()
        for item in socket.getaddrinfo(host, None, socket.AF_INET):
            add_ip(item[4][0], "本机")
    except Exception:
        pass

    if sys.platform.startswith("win"):
        try:
            output = subprocess.check_output(
                ["ipconfig"],
                text=True,
                encoding="gbk",
                errors="ignore",
                timeout=2,
            )
            current_name = ""
            for raw_line in output.splitlines():
                line = raw_line.strip()
                if line and not raw_line.startswith(" "):
                    current_name = line.rstrip(":")
                match = re.search(r"IPv4.*?:\s*([0-9]+(?:\.[0-9]+){3})", line)
                if match:
                    add_ip(match.group(1), current_name)
        except Exception:
            pass

    addresses.sort(key=lambda item: (item[0], item[1]))
    return [(ip, name) for _score, ip, name in addresses]


def load_config():
    if not CONFIG_PATH.exists():
        return {"amap_key": AMAP_KEY_DEFAULT, "security_js_code": AMAP_SECURITY_DEFAULT}
    try:
        return json.loads(CONFIG_PATH.read_text(encoding="utf-8"))
    except Exception:
        return {"amap_key": "", "security_js_code": ""}


def save_config(config):
    CONFIG_PATH.write_text(json.dumps(config, ensure_ascii=False, indent=2), encoding="utf-8")


def make_map_html(amap_key: str, security_js_code: str):
    amap_key_js = json.dumps(amap_key or "")
    security_js_code_js = json.dumps(security_js_code or "")

    return f"""
<!doctype html>
<html>
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="initial-scale=1.0, user-scalable=no, width=device-width">
  <style>
    html, body, #map {{
      width: 100%;
      height: 100%;
      margin: 0;
      padding: 0;
      font-family: "Microsoft YaHei", Arial, sans-serif;
    }}
    #tip {{
      position: absolute;
      left: 12px;
      top: 12px;
      z-index: 999;
      max-width: 380px;
      padding: 10px 12px;
      background: rgba(255, 255, 255, 0.95);
      border-radius: 8px;
      box-shadow: 0 2px 8px rgba(0,0,0,.18);
      font-size: 13px;
      line-height: 1.6;
    }}
    #tip .title {{
      font-weight: bold;
      color: #222;
      margin-bottom: 4px;
    }}
    #tip .coord {{
      color: #1677ff;
      word-break: break-all;
    }}
    #map-missing {{
      display: none;
      height: 100%;
      align-items: center;
      justify-content: center;
      text-align: center;
      color: #555;
      background: linear-gradient(135deg, #f6f8fb, #eef3f8);
      font-size: 16px;
      line-height: 2;
      padding: 30px;
      box-sizing: border-box;
    }}
    #click-capture {{
      position: absolute;
      inset: 0;
      z-index: 800;
      display: none;
      background: transparent;
      cursor: crosshair;
    }}
  </style>
</head>
<body>
  <div id="map"></div>
  <div id="click-capture"></div>
  <div id="map-missing">
    <div>
      <b id="map-error-title">高德地图还没配置 Key</b><br>
      <span id="map-error-detail">点击上方「地图配置」，填入高德 Web JS API Key 和 SecurityJsCode。</span><br>
      串口解析仍然可正常使用。
    </div>
  </div>
  <div id="tip">
    <div class="title">春之雪上位机 · 高德地图</div>
    <div>等待 GNSS 有效定位后自动标点。</div>
    <div id="coord" class="coord">LAT: - / LON: -</div>
    <div id="mark-status">标点模式：关闭</div>
  </div>
  <script>
    const AMAP_KEY = {amap_key_js};
    const SECURITY_CODE = {security_js_code_js};
    let map = null;
    let marker = null;
    let polyline = null;
    let path = [];
    let gpsPointMarkers = [];
    let manualPoints = [];
    let routePoints = [];
    let manualPolyline = null;
    let routePolyline = null;
    let actionStack = [];
    let manualMarkMode = false;

    function setManualMarkMode(enabled) {{
      manualMarkMode = !!enabled;
      const capture = document.getElementById("click-capture");
      const status = document.getElementById("mark-status");
      if (capture) {{
        capture.style.display = manualMarkMode ? "block" : "none";
      }}
      if (status) {{
        status.textContent = manualMarkMode ? "标点模式：已开启，请单击地图" : "标点模式：关闭";
        status.style.color = manualMarkMode ? "#1677ff" : "#555";
      }}
      if (map && map.getContainer()) {{
        map.getContainer().style.cursor = manualMarkMode ? "crosshair" : "";
      }}
    }}

    if (SECURITY_CODE) {{
      window._AMapSecurityConfig = {{
        securityJsCode: SECURITY_CODE
      }};
    }}

    function showMissing(title, detail) {{
      document.getElementById("map-error-title").textContent = title || "高德地图还没配置 Key";
      document.getElementById("map-error-detail").textContent = detail || "点击上方「地图配置」，填入高德 Web JS API Key 和 SecurityJsCode。";
      document.getElementById("map").style.display = "none";
      document.getElementById("map-missing").style.display = "flex";
    }}

    function loadAmap() {{
      if (!AMAP_KEY) {{
        showMissing();
        return;
      }}
      const script = document.createElement("script");
      script.src = "https://webapi.amap.com/maps?v=2.0&plugin=AMap.ToolBar,AMap.Scale&key=" + encodeURIComponent(AMAP_KEY);
      script.onload = function() {{
        try {{
          if (!window.AMap || !AMap.Map) throw new Error("地图 SDK 未就绪，请检查 Key 和 SecurityJsCode");
          initMap();
        }} catch (error) {{
          showMissing("高德地图初始化失败", error.message);
        }}
      }};
      script.onerror = function() {{
        showMissing("高德地图加载失败", "请检查网络连接，再点击「重新加载」。");
      }};
      document.head.appendChild(script);
    }}

    function initMap() {{
      map = new AMap.Map("map", {{
        zoom: 18,
        center: [103.9468, 30.7299],
        viewMode: "2D"
      }});

      map.on("rightclick", function(e) {{
        if (manualMarkMode) {{
          addRoutePoint(e.lnglat.getLat(), e.lnglat.getLng(), true);
        }}
      }});
      map.on("click", function(e) {{
        if (manualMarkMode) {{
          addManualPoint(e.lnglat.getLat(), e.lnglat.getLng(), true);
        }}
      }});

      const capture = document.getElementById("click-capture");
      capture.addEventListener("click", function(e) {{
        if (!manualMarkMode) {{
          return;
        }}
        try {{
          const rect = document.getElementById("map").getBoundingClientRect();
          const pixel = new AMap.Pixel(e.clientX - rect.left, e.clientY - rect.top);
          const lnglat = map.containerToLngLat(pixel);
          addManualPoint(lnglat.getLat(), lnglat.getLng(), true);
        }} catch (error) {{
          const status = document.getElementById("mark-status");
          status.textContent = "标点失败：" + error.message;
          status.style.color = "#dc2626";
        }}
        e.preventDefault();
        e.stopPropagation();
      }});

      try {{
        if (AMap.Scale) map.addControl(new AMap.Scale());
        if (AMap.ToolBar) map.addControl(new AMap.ToolBar({{ position: {{ right: "10px", top: "60px" }} }}));
      }} catch (error) {{
        console.warn("AMap controls unavailable", error);
      }}
      if (window.pendingGpsPoint) {{
        const p = window.pendingGpsPoint;
        window.pendingGpsPoint = null;
        setGpsPoint(p.lat, p.lon, p.text);
      }}
    }}

    function makeLabel(lat, lon, title, color) {{
      return `<div style="font-size:12px;line-height:1.3;padding:2px 6px;background:rgba(255,255,255,.95);border:1px solid ${{color}};border-radius:4px;color:#111;white-space:nowrap;">
        <b>${{title}}</b> ${{lat.toFixed(6)}}, ${{lon.toFixed(6)}}
      </div>`;
    }}

    function addMarker(lat, lon, title, color, convert = true) {{
      const pos = convert ? wgs84ToGcj02(lat, lon) : [lon, lat];
      const itemMarker = new AMap.Marker({{
        position: pos,
        title: title,
        label: {{
          content: makeLabel(lat, lon, title, color),
          direction: "top",
          offset: new AMap.Pixel(8, -8)
        }}
      }});
      map.add(itemMarker);
      map.setCenter(pos);
      return {{ lat: lat, lon: lon, marker: itemMarker, mapPoint: !convert }};
    }}

    function redrawManualPolyline() {{
      const pts = manualPoints.map(p => p.mapPoint ? [p.lon, p.lat] : wgs84ToGcj02(p.lat, p.lon));
      if (!manualPolyline) {{
        manualPolyline = new AMap.Polyline({{
          path: pts,
          strokeColor: "#1d4ed8",
          strokeWeight: 3,
          strokeOpacity: 0.9
        }});
        map.add(manualPolyline);
      }} else {{
        manualPolyline.setPath(pts);
      }}
    }}

    function redrawRoutePolyline() {{
      const pts = routePoints.map(p => p.mapPoint ? [p.lon, p.lat] : wgs84ToGcj02(p.lat, p.lon));
      if (!routePolyline) {{
        routePolyline = new AMap.Polyline({{
          path: pts,
          strokeColor: "#f97316",
          strokeWeight: 3,
          strokeOpacity: 0.9
        }});
        map.add(routePolyline);
      }} else {{
        routePolyline.setPath(pts);
      }}
    }}

    function addManualPoint(lat, lon, fromMap = false) {{
      if (!map || !window.AMap) {{
        return;
      }}
      const item = addMarker(lat, lon, "标点", "#1d4ed8", !fromMap);
      manualPoints.push(item);
      actionStack.push({{ kind: "manual" }});
      redrawManualPolyline();
      const status = document.getElementById("mark-status");
      status.textContent = "已标点：" + lat.toFixed(6) + ", " + lon.toFixed(6);
      status.style.color = "#1677ff";
    }}

    function addRoutePoint(lat, lon, fromMap = false) {{
      if (!map || !window.AMap) {{
        return;
      }}
      const item = addMarker(lat, lon, "航线", "#f97316", !fromMap);
      routePoints.push(item);
      actionStack.push({{ kind: "route" }});
      redrawRoutePolyline();
    }}

    function setGpsPoint(lat, lon, text) {{
      if (!map || !window.AMap) {{
        window.pendingGpsPoint = {{ lat: lat, lon: lon, text: text }};
        return;
      }}
      const pos = wgs84ToGcj02(lat, lon);
      document.getElementById("coord").textContent =
        "LAT: " + lat.toFixed(8) + " / LON: " + lon.toFixed(8);

      if (!marker) {{
        marker = new AMap.CircleMarker({{
          center: pos,
          radius: 6,
          strokeColor: "#ffffff",
          strokeWeight: 2,
          strokeOpacity: 1,
          fillColor: "#f97316",
          fillOpacity: 1,
          zIndex: 120
        }});
        map.add(marker);
      }} else {{
        marker.setCenter(pos);
      }}

      path.push(pos);
      const gpsDot = new AMap.CircleMarker({{
        center: pos,
        radius: 4,
        strokeColor: "#ea580c",
        strokeWeight: 1,
        strokeOpacity: 0.95,
        fillColor: "#f97316",
        fillOpacity: 0.95,
        zIndex: 80
      }});
      map.add(gpsDot);
      gpsPointMarkers.push(gpsDot);
      if (path.length > 1000) {{
        path.shift();
        const oldDot = gpsPointMarkers.shift();
        if (oldDot) oldDot.setMap(null);
      }}

      if (!polyline) {{
        polyline = new AMap.Polyline({{
          path: path,
          strokeColor: "#f97316",
          strokeWeight: 4,
          strokeOpacity: 0.85
        }});
        map.add(polyline);
      }} else {{
        polyline.setPath(path);
      }}

      map.setCenter(pos);
    }}

    function wgs84ToGcj02(lat, lon) {{
      if (lon < 72.004 || lon > 137.8347 || lat < 0.8293 || lat > 55.8271) return [lon, lat];
      const a = 6378245.0, ee = 0.00669342162296594323;
      function transformLat(x, y) {{
        let r = -100.0 + 2.0*x + 3.0*y + 0.2*y*y + 0.1*x*y + 0.2*Math.sqrt(Math.abs(x));
        r += (20.0*Math.sin(6.0*x*Math.PI) + 20.0*Math.sin(2.0*x*Math.PI))*2.0/3.0;
        r += (20.0*Math.sin(y*Math.PI) + 40.0*Math.sin(y/3.0*Math.PI))*2.0/3.0;
        r += (160.0*Math.sin(y/12.0*Math.PI) + 320*Math.sin(y*Math.PI/30.0))*2.0/3.0;
        return r;
      }}
      function transformLon(x, y) {{
        let r = 300.0 + x + 2.0*y + 0.1*x*x + 0.1*x*y + 0.1*Math.sqrt(Math.abs(x));
        r += (20.0*Math.sin(6.0*x*Math.PI) + 20.0*Math.sin(2.0*x*Math.PI))*2.0/3.0;
        r += (20.0*Math.sin(x*Math.PI) + 40.0*Math.sin(x/3.0*Math.PI))*2.0/3.0;
        r += (150.0*Math.sin(x/12.0*Math.PI) + 300.0*Math.sin(x/30.0*Math.PI))*2.0/3.0;
        return r;
      }}
      const dLat = transformLat(lon-105.0, lat-35.0), dLon = transformLon(lon-105.0, lat-35.0);
      const rad = lat*Math.PI/180.0, magic = 1-ee*Math.sin(rad)*Math.sin(rad);
      const sqrtMagic = Math.sqrt(magic);
      return [lon + dLon*180.0/(a/magic*Math.cos(rad)*Math.PI), lat + dLat*180.0/(a*(1-ee)/(magic*sqrtMagic)*Math.PI)];
    }}

    window.onload = loadAmap;
    function clearMap() {{
      path = [];
      gpsPointMarkers = [];
      manualPoints = [];
      routePoints = [];
      actionStack = [];
      if (polyline) polyline.setPath([]);
      if (manualPolyline) manualPolyline.setPath([]);
      if (routePolyline) routePolyline.setPath([]);
      if (marker) marker.setMap(null);
      marker = null;
      if (map) map.clearMap();
      polyline = null;
      manualPolyline = null;
      routePolyline = null;
    }}
    function undoMap() {{
      const last = actionStack.pop();
      if (!last) {{
        return;
      }}
      if (last.kind === "manual" && manualPoints.length) {{
        const item = manualPoints.pop();
        item.marker.setMap(null);
        redrawManualPolyline();
      }}
      if (last.kind === "route" && routePoints.length) {{
        const item = routePoints.pop();
        item.marker.setMap(null);
        redrawRoutePolyline();
      }}
    }}
  </script>
</body>
</html>
"""


class AmapConfigDialog(QDialog):
    def __init__(self, parent, config):
        super().__init__(parent)
        self.setWindowTitle("地图配置")
        self.resize(520, 140)
        self.key_edit = QLineEdit(config.get("amap_key", ""))
        self.security_edit = QLineEdit(config.get("security_js_code", ""))
        self.security_edit.setEchoMode(QLineEdit.Password)

        form = QFormLayout(self)
        form.addRow("高德 JS API Key", self.key_edit)
        form.addRow("SecurityJsCode", self.security_edit)

        buttons = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        form.addRow(buttons)

    def get_config(self):
        return {
            "amap_key": self.key_edit.text().strip(),
            "security_js_code": self.security_edit.text().strip(),
        }


# ==============================================================================
# dgm FOC 电机驱动 CAN 协议（对应 Firmware_app/Source/can.h / util.c）
# 帧 ID = (NodeID << 6) | CMD，标准帧(11位)，数据小端序，最多 8 字节
# ==============================================================================
CAN_CMD = {
    "MOTOR_DISABLE": 0,
    "MOTOR_ENABLE": 1,
    "SET_TORQUE": 2,
    "SET_VELOCITY": 3,
    "SET_POSITION": 4,
    "SYNC": 5,
    "CALIB_START": 6,
    "CALIB_REPORT": 7,
    "CALIB_ABORT": 8,
    "ANTICOGGING_START": 9,
    "ANTICOGGING_REPORT": 10,
    "ANTICOGGING_ABORT": 11,
    "SET_HOME": 12,
    "ERROR_RESET": 13,
    "GET_STATUSWORD": 14,
    "STATUSWORD_REPORT": 15,
    "GET_TORQUE": 16,
    "GET_VELOCITY": 17,
    "GET_POSITION": 18,
    "GET_I_Q": 19,
    "GET_VBUS": 20,
    "GET_IBUS": 21,
    "GET_POWER": 22,
    "SET_CONFIG": 23,
    "GET_CONFIG": 24,
    "SAVE_ALL_CONFIG": 25,
    "RESET_ALL_CONFIG": 26,
    "GET_FW_VERSION": 50,
    "WRITE_APP_BACK_START": 51,
    "WRITE_APP_BACK": 52,
    "CHECK_APP_BACK": 53,
    "DFU_START": 54,
    "HEARTBEAT": 63,
}
CAN_CMD_NAME = {v: k for k, v in CAN_CMD.items()}

# 需要 4 字节 float 载荷的 SET 命令
CAN_FLOAT_SET_CMDS = {"SET_TORQUE", "SET_VELOCITY", "SET_POSITION"}

CAN_BAUDRATES = {
    "250K": 250000,
    "500K": 500000,
    "800K": 800000,
    "1000K": 1000000,
}


def can_pack_float(val):
    """float -> 小端 4 字节（对应固件 float_to_data）"""
    return struct.pack("<f", float(val))


def can_pack_int32(val):
    """int32 -> 小端 4 字节（对应固件 int32_to_data）"""
    return struct.pack("<i", int(val))


def can_pack_uint32(val):
    """uint32 -> 小端 4 字节（对应固件 uint32_to_data）"""
    return struct.pack("<I", int(val) & 0xFFFFFFFF)


def can_unpack_float(data, off=0):
    return struct.unpack("<f", bytes(data[off:off + 4]))[0]


def can_unpack_int32(data, off=0):
    return struct.unpack("<i", bytes(data[off:off + 4]))[0]


def can_unpack_uint32(data, off=0):
    return struct.unpack("<I", bytes(data[off:off + 4]))[0]


def can_build_frame_id(node_id, cmd):
    return ((node_id & 0x1F) << 6) | (cmd & 0x3F)


def can_parse_frame_id(frame_id):
    return ((frame_id >> 6) & 0x1F), (frame_id & 0x3F)


class CANWorker:
    """通过 python-can (PCAN 接口) 访问 USBCAN-UCP100 的线程。

    复用主窗口的 queue_out 队列，消息格式 (kind, channel, payload)：
      - ("can_status", "CAN", 文本)     连接/断开/错误状态
      - ("can_rx", "CAN", (frame_id, data_bytes))  收到的报文
      - ("can_tx", "CAN", (frame_id, data_bytes))  发出的报文（回显）
    """

    def __init__(self, channel_name, bitrate, node_id, queue_out):
        self.channel_name = channel_name
        self.bitrate = bitrate
        self.node_id = node_id
        self.queue_out = queue_out
        self.stop_event = threading.Event()
        self.thread = None
        self.bus = None
        # 原始数据日志（完整记录 TX/RX，不做任何过滤）
        self.log_fh = None
        self.log_lock = threading.Lock()

    def start(self):
        self.stop_event.clear()
        self.thread = threading.Thread(target=self.run, daemon=True)
        self.thread.start()

    def start_logging(self, path):
        """开启原始数据记录（线程安全）。"""
        with self.log_lock:
            try:
                if self.log_fh is not None:
                    self.log_fh.close()
                self.log_fh = open(path, "w", encoding="utf-8")
            except Exception as e:
                self.log_fh = None
                raise e

    def stop_logging(self):
        """关闭原始数据记录。"""
        with self.log_lock:
            if self.log_fh is not None:
                try:
                    self.log_fh.close()
                except Exception:
                    pass
                self.log_fh = None

    def _write_log(self, direction, frame_id, data):
        """写一行原始数据：时间戳 方向 ID DLC DATA(hex)。"""
        fh = self.log_fh
        if fh is None:
            return
        try:
            ts = datetime.now().strftime("%H:%M:%S.%f")[:-3]
            hex_data = " ".join(f"{b:02X}" for b in data) if data else "-"
            line = f"{ts} [{direction}] ID=0x{frame_id & 0x7FF:03X} DLC={len(data)} DATA={hex_data}\n"
            with self.log_lock:
                if self.log_fh is not None:
                    self.log_fh.write(line)
                    self.log_fh.flush()
        except Exception:
            pass

    def stop(self):
        self.stop_event.set()
        if self.bus is not None:
            try:
                self.bus.shutdown()
            except Exception:
                pass
            self.bus = None
        self.stop_logging()

    def send(self, frame_id, data=b""):
        """发送一帧。data 为 bytes（0~8 字节）"""
        if self.bus is None:
            raise RuntimeError("CAN 未连接")
        try:
            import can
            msg = can.Message(arbitration_id=frame_id & 0x7FF,
                              is_extended_id=False,
                              data=bytes(data[:8]))
            self.bus.send(msg)
            self._write_log("TX", frame_id, bytes(data[:8]))
        except Exception as e:
            raise RuntimeError(f"CAN 发送失败: {e}")

    def run(self):
        # 确保 PCANBasic.dll 可被 python-can 找到：把程序目录/运行目录加入 DLL 搜索路径
        try:
            import ctypes
            import os as _os
            for _d in (BASE_DIR, RUN_DIR):
                if _d is not None and (_d / "PCANBasic.dll").exists():
                    _os.add_dll_directory(str(_d))
        except Exception:
            pass

        try:
            import can
        except Exception as e:
            self.queue_out.put(("can_status", self.channel_name,
                                f"缺少 python-can 库: {e}"))
            return

        try:
            self.bus = can.interface.Bus(
                interface="pcan",
                channel="PCAN_USBBUS1",
                bitrate=self.bitrate,
            )
        except Exception as e:
            self.queue_out.put(("can_status", self.channel_name,
                                f"CAN 打开失败: {e}"))
            self.bus = None
            return

        self.queue_out.put(("can_status", self.channel_name,
                            f"已连接 PCAN_USBBUS1 @ {self.bitrate // 1000}Kbps"))

        while not self.stop_event.is_set():
            try:
                msg = self.bus.recv(timeout=0.2)
            except Exception as e:
                self.queue_out.put(("can_status", self.channel_name,
                                    f"CAN 读取失败: {e}"))
                break

            if msg is not None:
                data = bytes(msg.data) if msg.data is not None else b""
                # 原始数据记录（完整 RX，不经过任何过滤）
                self._write_log("RX", msg.arbitration_id, data)
                # 把帧类型信息也一并传出去，方便日志区分普通帧/错误帧/远程帧
                meta = {
                    "is_error_frame": bool(getattr(msg, "is_error_frame", False)),
                    "is_remote_frame": bool(getattr(msg, "is_remote_frame", False)),
                    "is_extended_id": bool(getattr(msg, "is_extended_id", False)),
                }
                self.queue_out.put(("can_rx", self.channel_name,
                                    (msg.arbitration_id, data, meta)))

        self.queue_out.put(("can_status", self.channel_name, "已断开"))


class SerialWorker:
    def __init__(self, channel, port, baud, queue_out):
        self.channel = channel
        self.port = port
        self.baud = baud
        self.queue_out = queue_out
        self.stop_event = threading.Event()
        self.thread = None
        self.ser = None
        self.binary_buf = b""
        self.last_left_edge = None
        self.last_right_edge = None
        self.recording = False
        self.video_writer = None
        self.video_path = None
        # 录屏功能已移除
        self.last_right_edge = None

    def start(self):
        self.stop_event.clear()
        self.thread = threading.Thread(target=self.run, daemon=True)
        self.thread.start()

    def stop(self):
        self.stop_event.set()
        if self.ser and self.ser.is_open:
            try:
                self.ser.close()
            except Exception:
                pass

    def send(self, data):
        if not self.ser or not self.ser.is_open:
            raise RuntimeError("串口未连接")
        self.ser.write(data)

    def emit_serial_frames(self, text):
        frames = []
        for ch in text:
            if ch == "$":
                if getattr(self, "text_buf", "").strip():
                    frames.append(self.text_buf.strip())
                self.text_buf = "$"
            elif ch in "\r\n":
                if getattr(self, "text_buf", "").strip():
                    frames.append(self.text_buf.strip())
                self.text_buf = ""
            else:
                self.text_buf += ch
        for frame in frames:
            if frame:
                self.queue_out.put(("line", self.channel, frame))

    def emit_binary_frames(self, data):
        self.binary_buf += data
        events, self.binary_buf = parse_seekfree_binary_frames(self.binary_buf)
        for event_type, payload in events:
            if event_type == "values":
                self.queue_out.put(("smartcar_values", self.channel, payload))
            elif event_type == "image":
                self.queue_out.put(("smartcar_image", self.channel, payload))
            elif event_type == "boundary":
                self.queue_out.put(("boundary", self.channel, payload))

    def run(self):
        connected = False
        try:
            self.ser = serial.Serial(self.port, self.baud, timeout=0.2)
        except Exception as e:
            self.queue_out.put(("error", self.channel, f"串口打开失败: {e}"))
            return

        self.queue_out.put(("status", self.channel, f"已连接 {self.port} @ {self.baud}"))
        self.text_buf = ""
        while not self.stop_event.is_set():
            try:
                data = self.ser.read(256)
            except Exception as e:
                self.queue_out.put(("error", self.channel, f"串口读取失败: {e}"))
                break

            if not data:
                continue

            self.queue_out.put(("raw_bytes", self.channel, data))
            self.emit_binary_frames(data)
            self.emit_serial_frames(data.decode("ascii", errors="ignore"))

        self.queue_out.put(("status", self.channel, "已断开"))


class SmartCarNetReceiver:
    def __init__(self, mode, sock, queue_out):
        self.mode = mode
        self.sock = sock
        self.queue_out = queue_out
        self.stop_event = threading.Event()
        self.thread = None
        self.text_buf = ""
        self.binary_buf = b""

    def start(self):
        self.stop_event.clear()
        self.thread = threading.Thread(target=self.run, daemon=True)
        self.thread.start()

    def stop(self):
        self.stop_event.set()

    def emit_text_frames(self, text):
        frames = []
        for ch in text:
            if ch == "$":
                if self.text_buf.strip():
                    frames.append(self.text_buf.strip())
                self.text_buf = "$"
            elif ch in "\r\n":
                if self.text_buf.strip():
                    frames.append(self.text_buf.strip())
                self.text_buf = ""
            else:
                self.text_buf += ch
        for frame in frames:
            if frame:
                self.queue_out.put(("line", "CAR", frame))

    def emit_binary_frames(self, data):
        self.binary_buf += data
        events, self.binary_buf = parse_seekfree_binary_frames(self.binary_buf)
        for event_type, payload in events:
            if event_type == "values":
                self.queue_out.put(("smartcar_values", "CAR", payload))
            elif event_type == "image":
                self.queue_out.put(("smartcar_image", "CAR", payload))
            elif event_type == "boundary":
                self.queue_out.put(("boundary", "CAR", payload))

    def run(self):
        while not self.stop_event.is_set():
            try:
                if self.mode == "TCP":
                    data = self.sock.recv(2048)
                    if not data:
                        break
                else:
                    data, _addr = self.sock.recvfrom(2048)
            except socket.timeout:
                continue
            except OSError:
                break
            except Exception as e:
                self.queue_out.put(("error", "CAR", f"{self.mode}读取失败: {e}"))
                break
            self.queue_out.put(("raw_bytes", "CAR", data))
            self.emit_binary_frames(data)
            self.emit_text_frames(data.decode("ascii", errors="ignore"))
        self.queue_out.put(("status", "CAR", f"{self.mode}接收已停止"))


class SmartCarTcpListener:
    def __init__(self, ip, port, queue_out):
        self.ip = ip
        self.port = port
        self.queue_out = queue_out
        self.stop_event = threading.Event()
        self.thread = None
        self.server_sock = None

    def start(self):
        self.stop_event.clear()
        self.thread = threading.Thread(target=self.run, daemon=True)
        self.thread.start()

    def stop(self):
        self.stop_event.set()
        if self.server_sock:
            try:
                self.server_sock.close()
            except Exception:
                pass

    def run(self):
        connected = False
        try:
            self.server_sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
            self.server_sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
            bind_ip = self.ip.strip() if self.ip else ""
            if bind_ip in ("0.0.0.0", "全部", "*"):
                bind_ip = ""
            shown_ip = bind_ip if bind_ip else "0.0.0.0"
            try:
                self.server_sock.bind((bind_ip, self.port))
            except OSError as e:
                if not bind_ip:
                    raise
                self.queue_out.put((
                    "car_listen",
                    "status",
                    f"绑定 {bind_ip}:{self.port} 失败，自动改为 0.0.0.0:{self.port}：{e}",
                ))
                self.server_sock.close()
                self.server_sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
                self.server_sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
                self.server_sock.bind(("", self.port))
                shown_ip = "0.0.0.0"
            self.server_sock.listen(1)
            self.server_sock.settimeout(0.5)
            self.queue_out.put(("car_listen", "status", f"TCP Server侦听中：{shown_ip}:{self.port}，等待WiFi模块连接"))
            while not self.stop_event.is_set():
                try:
                    client_sock, addr = self.server_sock.accept()
                except socket.timeout:
                    continue
                client_sock.settimeout(0.2)
                if self.stop_event.is_set():
                    client_sock.close()
                    return
                connected = True
                self.queue_out.put(("car_listen", "connected", (client_sock, addr)))
                return
        except Exception as e:
            self.queue_out.put(("car_listen", "retry", f"TCP Server侦听失败：{e}。可换端口8081/9000，或检查端口占用/防火墙。"))
        finally:
            if self.server_sock:
                try:
                    self.server_sock.close()
                except Exception:
                    pass
            self.server_sock = None
        if not connected:
            self.queue_out.put(("car_listen", "stopped", "侦听已停止"))


class MotorControlDialog(QDialog):
    """电机独立控制面板：承载电机控制/目标设置/模式切换/其他命令/手动发送，空间充足不挤压。"""
    def __init__(self, owner):
        super().__init__(owner)
        self.owner = owner
        self.setWindowTitle("电机控制面板")
        self.resize(460, 720)
        self.setStyleSheet(
            "QDialog { background:#071827; color:#e5f6ff; } "
            "QGroupBox { border:1px solid #276581; border-radius:7px; margin-top:12px; padding-top:10px; font-weight:700; } "
            "QGroupBox::title { color:#7dd3fc; left:10px; padding:0 4px; } "
            "QLabel { color:#cdeeff; } "
            "QLineEdit { color:#fff3a3; background:#102b3d; border:1px solid #3b7895; border-radius:4px; padding:5px; } "
            "QPushButton { background:#0e7490; color:white; border-radius:5px; padding:8px; font-weight:700; } "
            "QPushButton:hover { background:#0891b2; } "
            "QComboBox { background:#102b3d; color:#fff3a3; border:1px solid #3b7895; border-radius:4px; padding:4px; } "
            "QCheckBox { color:#dff6ff; }"
        )
        root = QVBoxLayout(self)
        root.setSpacing(10)

        # 电机控制（使能/失能/设零点/错误复位）
        enable_group = QGroupBox("电机控制")
        enable_layout = QGridLayout(enable_group)
        enable_btn = QPushButton("使能")
        enable_btn.clicked.connect(lambda: self.owner._send_motor_cmd("MOTOR_ENABLE"))
        disable_btn = QPushButton("失能")
        disable_btn.clicked.connect(lambda: self.owner._send_motor_cmd("MOTOR_DISABLE"))
        home_btn = QPushButton("设零点")
        home_btn.clicked.connect(lambda: self.owner._send_motor_cmd("SET_HOME"))
        reset_err_btn = QPushButton("错误复位")
        reset_err_btn.clicked.connect(lambda: self.owner._send_motor_cmd("ERROR_RESET"))
        enable_layout.addWidget(enable_btn, 0, 0)
        enable_layout.addWidget(disable_btn, 0, 1)
        enable_layout.addWidget(home_btn, 1, 0)
        enable_layout.addWidget(reset_err_btn, 1, 1)
        root.addWidget(enable_group)

        # 目标设置
        target_group = QGroupBox("目标设置")
        target_layout = QGridLayout(target_group)
        target_layout.setVerticalSpacing(8)
        target_layout.addWidget(QLabel("模式"), 0, 0)
        self.target_mode_combo = QComboBox()
        self.target_mode_combo.addItems(["速度", "扭矩", "位置"])
        target_layout.addWidget(self.target_mode_combo, 0, 1)
        target_layout.addWidget(QLabel("目标值"), 1, 0)
        self.target_value_edit = QLineEdit("1.0")
        target_layout.addWidget(self.target_value_edit, 1, 1)
        send_target_btn = QPushButton("发送目标")
        send_target_btn.clicked.connect(self.send_target)
        target_layout.addWidget(send_target_btn, 2, 0, 1, 2)
        root.addWidget(target_group)

        # 控制模式切换
        ctrl_group = QGroupBox("控制模式切换")
        ctrl_layout = QHBoxLayout(ctrl_group)
        self.ctrl_mode_combo = QComboBox()
        self.ctrl_mode_combo.addItem("速度模式", 1)
        self.ctrl_mode_combo.addItem("扭矩模式", 0)
        self.ctrl_mode_combo.addItem("位置模式(滤波)", 2)
        self.ctrl_mode_combo.addItem("位置模式(轨迹)", 3)
        self.ctrl_mode_combo.addItem("开环模式(测试)", 4)
        ctrl_layout.addWidget(self.ctrl_mode_combo, 1)
        ctrl_apply_btn = QPushButton("切换模式")
        ctrl_apply_btn.clicked.connect(self.switch_control_mode)
        ctrl_layout.addWidget(ctrl_apply_btn)
        root.addWidget(ctrl_group)

        # 电流限幅设置（current_limit，字段索引7）
        curlim_group = QGroupBox("电流限幅设置")
        curlim_layout = QHBoxLayout(curlim_group)
        curlim_layout.addWidget(QLabel("current_limit(A)"))
        self.cur_limit_edit = QLineEdit("20")
        curlim_layout.addWidget(self.cur_limit_edit, 1)
        curlim_apply_btn = QPushButton("设置")
        curlim_apply_btn.clicked.connect(self.set_current_limit)
        curlim_layout.addWidget(curlim_apply_btn)
        root.addWidget(curlim_group)

        # 其他命令
        other_group = QGroupBox("其他命令")
        other_layout = QVBoxLayout(other_group)
        self.cmd_combo = QComboBox()
        cmd_items = [
            ("读取状态字", "GET_STATUSWORD"),
            ("读取固件版本", "GET_FW_VERSION"),
            ("保存配置", "SAVE_ALL_CONFIG"),
            ("恢复默认配置", "RESET_ALL_CONFIG"),
            ("标定开始", "CALIB_START"),
            ("标定中止", "CALIB_ABORT"),
            ("抗齿槽开始", "ANTICOGGING_START"),
            ("抗齿槽中止", "ANTICOGGING_ABORT"),
        ]
        for label, cmd in cmd_items:
            self.cmd_combo.addItem(label, cmd)
        other_layout.addWidget(self.cmd_combo)
        send_other_btn = QPushButton("发送命令")
        send_other_btn.clicked.connect(lambda: self.owner._send_motor_cmd(self.cmd_combo.currentData()))
        other_layout.addWidget(send_other_btn)
        root.addWidget(other_group)

        # 手动发送
        manual_group = QGroupBox("手动发送")
        manual_layout = QVBoxLayout(manual_group)
        manual_row1 = QHBoxLayout()
        manual_row1.addWidget(QLabel("帧ID(hex)"))
        self.send_id_edit = QLineEdit("0x041")
        manual_row1.addWidget(self.send_id_edit, 1)
        manual_layout.addLayout(manual_row1)
        manual_row2 = QHBoxLayout()
        manual_row2.addWidget(QLabel("数据(hex)"))
        self.send_data_edit = QLineEdit("")
        manual_row2.addWidget(self.send_data_edit, 1)
        manual_layout.addLayout(manual_row2)
        manual_send_btn = QPushButton("发送帧")
        manual_send_btn.clicked.connect(self.send_manual)
        manual_layout.addWidget(manual_send_btn)
        root.addWidget(manual_group)

        root.addStretch(1)

    def send_target(self):
        self.owner.can_target_mode_combo = self.target_mode_combo
        self.owner.can_target_value_edit = self.target_value_edit
        self.owner.send_can_target()

    def switch_control_mode(self):
        self.owner.can_ctrl_mode_combo = self.ctrl_mode_combo
        self.owner.switch_control_mode()

    def set_current_limit(self):
        self.owner.cur_limit_edit = self.cur_limit_edit
        self.owner.set_current_limit()

    def send_manual(self):
        self.owner.can_send_id_edit = self.send_id_edit
        self.owner.can_send_data_edit = self.send_data_edit
        self.owner.send_can_manual()


class SmartCarPidTuningDialog(QDialog):
    """独立三环调参窗口：不承载图像显示，只负责板端控制与实时状态。"""
    def __init__(self, owner):
        super().__init__(owner)
        self.owner = owner
        self.setWindowTitle("智能车三环独立调参")
        self.resize(760, 720)
        self.setStyleSheet("QDialog { background:#071827; color:#e5f6ff; } QGroupBox { border:1px solid #276581; border-radius:7px; margin-top:10px; padding-top:8px; font-weight:700; } QGroupBox::title { color:#7dd3fc; left:10px; padding:0 4px; } QLabel { color:#cdeeff; } QLineEdit { color:#fff3a3; background:#102b3d; border:1px solid #3b7895; border-radius:4px; padding:3px; } QPushButton { background:#0e7490; color:white; border-radius:5px; padding:7px; font-weight:700; } QPushButton:hover { background:#0891b2; } QCheckBox { color:#dff6ff; }")
        root = QVBoxLayout(self)
        self.edits = {}
        self.sliders = {}
        self.status = QLabel("等待板端实时数据")
        self.status.setStyleSheet("background:#0b2941; color:#fef08a; padding:8px; border-radius:5px; font-family:Consolas;")

        speed_box = QGroupBox("左右速度环：增量 PID")
        speed_grid = QGridLayout(speed_box)
        self._add_pid_row(speed_grid, 0, "左轮 Kp", "left_kp", 12.0, 30.0)
        self._add_pid_row(speed_grid, 1, "左轮 Ki", "left_ki", 2.0, 10.0)
        self._add_pid_row(speed_grid, 2, "左轮 Kd", "left_kd", 6.0, 100.0)
        self._add_pid_row(speed_grid, 3, "右轮 Kp", "right_kp", 12.0, 30.0)
        self._add_pid_row(speed_grid, 4, "右轮 Ki", "right_ki", 2.0, 10.0)
        self._add_pid_row(speed_grid, 5, "右轮 Kd", "right_kd", 6.0, 100.0)
        send_speed_pid = QPushButton("发送左右速度 PID")
        send_speed_pid.clicked.connect(self.send_speed_pid)
        speed_grid.addWidget(send_speed_pid, 6, 0, 1, 3)
        root.addWidget(speed_box)

        control_box = QGroupBox("循迹串级：图像外环 P + 角速度内环 PD")
        control_grid = QGridLayout(control_box)
        self._add_pid_row(control_grid, 0, "图像外环 gp", "steering_kp", 3.0, 20.0)
        self._add_pid_row(control_grid, 1, "角速度 Kp", "gyro_kp", 5.0, 20.0)
        self._add_pid_row(control_grid, 2, "角速度 Kd", "gyro_kd", 3.0, 10.0)
        send_control_pid = QPushButton("发送外环与角速度 PID")
        send_control_pid.clicked.connect(self.send_control_pid)
        control_grid.addWidget(send_control_pid, 3, 0, 1, 3)
        root.addWidget(control_box)

        run_box = QGroupBox("发车、停车与环路使能")
        run_grid = QGridLayout(run_box)
        self.left_speed = QLineEdit("80")
        self.right_speed = QLineEdit("80")
        run_grid.addWidget(QLabel("左轮目标"), 0, 0); run_grid.addWidget(self.left_speed, 0, 1)
        run_grid.addWidget(QLabel("右轮目标"), 0, 2); run_grid.addWidget(self.right_speed, 0, 3)
        self.steering_enabled = QCheckBox("启用图像外环 2 ms")
        self.gyro_enabled = QCheckBox("启用角速度环 5 ms")
        self.speed_enabled = QCheckBox("启用速度环 10 ms")
        self.speed_enabled.setChecked(True)
        run_grid.addWidget(self.steering_enabled, 1, 0, 1, 2)
        run_grid.addWidget(self.gyro_enabled, 1, 2, 1, 2)
        run_grid.addWidget(self.speed_enabled, 2, 0, 1, 2)
        control_btn = QPushButton("下发环路使能")
        control_btn.clicked.connect(self.send_enable)
        run_btn = QPushButton("发车")
        run_btn.setStyleSheet("background:#15803d; color:white; padding:7px; font-weight:700;")
        run_btn.clicked.connect(self.run_car)
        stop_btn = QPushButton("停车")
        stop_btn.setStyleSheet("background:#b91c1c; color:white; padding:7px; font-weight:700;")
        stop_btn.clicked.connect(lambda: self.owner.send_to_gnss_from_car_page("$STOP"))
        run_grid.addWidget(control_btn, 2, 2); run_grid.addWidget(run_btn, 3, 0, 1, 2); run_grid.addWidget(stop_btn, 3, 2, 1, 2)
        root.addWidget(run_box)

        exposure_box = QGroupBox("摄像头手动曝光")
        exposure_layout = QHBoxLayout(exposure_box)
        self.exposure_slider = QSlider(Qt.Horizontal)
        self.exposure_slider.setRange(50, 1000); self.exposure_slider.setValue(200)
        self.exposure_label = QLabel("200")
        self.exposure_slider.valueChanged.connect(lambda value: self.exposure_label.setText(str(value)))
        self.exposure_slider.sliderReleased.connect(self.send_exposure)
        exposure_btn = QPushButton("应用曝光")
        exposure_btn.clicked.connect(self.send_exposure)
        exposure_layout.addWidget(QLabel("曝光")); exposure_layout.addWidget(self.exposure_slider, 1); exposure_layout.addWidget(self.exposure_label); exposure_layout.addWidget(exposure_btn)
        root.addWidget(exposure_box)
        root.addWidget(self.status)
        self.timer = QTimer(self); self.timer.timeout.connect(self.refresh_status); self.timer.start(150)

    def _add_pid_row(self, layout, row, label, key, value, maximum):
        edit = QLineEdit(f"{value:.2f}"); edit.setFixedWidth(78)
        slider = QSlider(Qt.Horizontal); slider.setRange(0, 1000); slider.setValue(round(value / maximum * 1000))
        slider.valueChanged.connect(lambda raw, k=key, e=edit, m=maximum: e.setText(f"{raw * m / 1000.0:.3f}"))
        self.edits[key] = edit; self.sliders[key] = slider
        layout.addWidget(QLabel(label), row, 0); layout.addWidget(slider, row, 1); layout.addWidget(edit, row, 2)

    def _float(self, key):
        return float(self.edits[key].text().strip())

    def send_speed_pid(self):
        try:
            values = [self._float(key) for key in ("left_kp", "left_ki", "left_kd", "right_kp", "right_ki", "right_kd")]
        except ValueError:
            self.status.setText("速度 PID 参数格式错误"); return
        self.owner.send_to_gnss_from_car_page("$CARPID," + ",".join(f"{v:.3f}" for v in values))

    def send_control_pid(self):
        try:
            gp, gyro_kp, gyro_kd = self._float("steering_kp"), self._float("gyro_kp"), self._float("gyro_kd")
        except ValueError:
            self.status.setText("串级 PID 参数格式错误"); return
        self.owner.send_to_gnss_from_car_page(f"$CTRLPID,{gp:.3f},0.000,{gyro_kp:.3f},{gyro_kd:.3f}")

    def send_enable(self):
        self.owner.send_to_gnss_from_car_page(f"$CTRL,{int(self.steering_enabled.isChecked())},{int(self.gyro_enabled.isChecked())},{int(self.speed_enabled.isChecked())}")

    def run_car(self):
        try:
            left, right = int(self.left_speed.text()), int(self.right_speed.text())
        except ValueError:
            self.status.setText("目标速度必须是整数"); return
        self.owner.send_to_gnss_from_car_page(f"$RUN,{max(0,left)},{max(0,right)},{int(self.steering_enabled.isChecked())},{int(self.gyro_enabled.isChecked())}")

    def send_exposure(self):
        self.owner.send_to_gnss_from_car_page(f"$EXPOSURE,{self.exposure_slider.value()}")

    def refresh_status(self):
        enc = getattr(self.owner, "car_speed_debug", None)
        pwm_l = getattr(self.owner, "car_left_pwm", "-")
        pwm_r = getattr(self.owner, "car_right_pwm", "-")
        if enc and len(enc) >= 2:
            self.status.setText(f"编码器(10ms)：左={enc[0]} 右={enc[1]}    PWM：左={pwm_l} 右={pwm_r}")
        else:
            self.status.setText(f"等待 $ENC 数据    PWM：左={pwm_l} 右={pwm_r}")

class MainWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle(APP_TITLE)
        self.setWindowFlags(Qt.FramelessWindowHint | Qt.Window)
        self.resize(1280, 800)
        self.setMinimumSize(800, 500)
        self._drag_pos = None
        self._resize_pos = None
        self.queue_out = queue.Queue()
        self.gnss_worker = None
        self.boat_worker = None
        self.config = load_config()
        self.last_lat = None
        self.last_lon = None
        self.current_course = None

        if AVATAR_PATH.exists():
            self.setWindowIcon(QIcon(str(AVATAR_PATH)))

        self.port_combo = QComboBox()
        self.baud_combo = QComboBox()
        self.boat_port_combo = QComboBox()
        self.boat_baud_combo = QComboBox()
        self.status_label = QLabel("未连接")
        self.fix_edit = QLineEdit("-")
        self.sats_edit = QLineEdit("-")
        self.hdop_edit = QLineEdit("-")
        self.alt_edit = QLineEdit("-")
        self.lat_edit = QLineEdit("-")
        self.lon_edit = QLineEdit("-")
        self.rmc_edit = QLineEdit("-")
        self.raw_edit = QLineEdit("-")
        self.log = QPlainTextEdit()
        self.send_log = QPlainTextEdit()
        self.mark_lat_edit = QLineEdit()
        self.mark_lon_edit = QLineEdit()
        self.manual_mark_mode = QCheckBox("标点模式")
        self.send_edit = QLineEdit()
        self.send_target = QComboBox()
        self.auto_gps_send = QCheckBox("自动发送坐标到GNSS")
        self.map_view = QWebEngineView()
        self.compass_widget = CompassWidget()
        self.car_scope = SmartCarScopeWidget()
        self.car_channel_edits = []
        self.car_param_edits = {}
        self.car_image_label = QLabel()
        self.car_net_socket = None
        self.car_net_receiver = None
        self.car_tcp_listener = None
        self.can_worker = None
        self.can_baud_combo = None
        self.can_node_id_edit = None
        self.can_status_edit = None
        self.can_log = None
        self.can_send_id_edit = None
        self.can_send_data_edit = None
        self.can_cmd_combo = None
        self.can_target_mode_combo = None
        self.can_target_value_edit = None
        self.can_ctrl_mode_combo = None
        self.motor_control_dialog = None
        self.can_monitor_check = None
        self.motor_scope = None
        self.motor_value_edits = {}
        self.car_udp_target = None
        self.car_connect_btn = None
        self.car_pid_tuning_dialog = None
        self.car_recording = False
        self.recording = False
        self.video_writer = None
        self.video_path = None
        self.car_record_chunks = []
        self.car_record_start_time = None
        self.car_record_btn = None
        self.last_car_image_pixmap = None
        self.last_car_image_qimage = None
        self.last_car_raw_image = None
        self.last_car_bird_image = None   # 鸟瞰二值图（camera_type=2 通道）
        self._last_full_overlay = {}      # 最近一次攒齐的完整 overlay（供鸟瞰帧/弹窗用）
        # 逐飞 boundary 叠加层：color(RGB565) -> [(x,y),...]
        self.overlay_points = {}
        # 图线配对缓冲：暂存上一张图和本周期攒的边线
        self._hold_image = None
        self._hold_overlay = {}
        # $CORNERS 文本角点：NL/NR/FL/FR -> (x,y)
        self.corner_points = {}
        # $DBG 车端帧率与图像误差
        self.car_fps = 0
        self.car_error = 0
        self.car_threshold = -1   # 大津法阈值（$DBG 第3段）
        self.car_lstart = (-1, -1)  # 左起点原图坐标（$START）
        self.car_rstart = (-1, -1)  # 右起点原图坐标（$START）
        self.car_bird_lstart = (-1, -1)  # 左起点鸟瞰坐标（$START）
        self.car_bird_rstart = (-1, -1)  # 右起点鸟瞰坐标（$START）
        self.car_far_lstart = (-1, -1)  # 远端左起点原图坐标（$FSTART）
        self.car_far_rstart = (-1, -1)  # 远端右起点原图坐标（$FSTART）
        self.car_far_bird_lstart = (-1, -1)  # 远端左起点鸟瞰坐标（$FSTART）
        self.car_far_bird_rstart = (-1, -1)  # 远端右起点鸟瞰坐标（$FSTART）
        self.car_loss = None        # 丢线统计（$LOSS）
        # $TMODE: 0=普通寻线模式, 1=预十字, 2=十字中
        self.car_track_mode = 0
        # $CROSS: state,confirm,near_pair,geometry,touch_l,touch_r,NLx,NLy,NRx,NRy,phase_mm,exit_ok,exit_frames
        self.car_cross_debug = None
        # $SPD: left_encoder,right_encoder,average_speed_mmps
        self.car_speed_debug = None
        self.car_image_inspect_dialog = None
        self.car_edge_monitor_dialog = None
        self.car_image_frame_count = 0
        self.car_image_last_time = time.time()
        self.page_stack = QStackedWidget()

        self._build_ui()
        self.refresh_ports()
        QTimer.singleShot(500, self.reload_map)

        self.timer = QTimer(self)
        self.timer.timeout.connect(self.poll_queue)
        self.timer.start(20)
        self.auto_send_timer = QTimer(self)
        self.auto_send_timer.setInterval(100)
        self.auto_send_timer.timeout.connect(self.auto_send_tick)
        self.undo_shortcut = QShortcut(QKeySequence("Ctrl+Z"), self)
        self.undo_shortcut.setContext(Qt.ApplicationShortcut)
        self.undo_shortcut.activated.connect(self.undo_map_action)
        self.auto_gps_send.toggled.connect(self.auto_send_toggled)
        self.manual_mark_mode.toggled.connect(self.set_manual_mark_mode)
        self.map_view.loadFinished.connect(self.on_map_loaded)

    def _build_ui(self):
        root = QWidget()
        root.setObjectName("mainRoot")
        if BACKGROUND_PATH.exists():
            bg_path = str(BACKGROUND_PATH).replace("\\", "/")
            root.setStyleSheet(f"""
                QWidget#mainRoot {{
                    border-image: url("{bg_path}") 0 0 0 0 stretch stretch;
                }}
                QWidget {{
                    font-family: "SimSun", "宋体";
                }}
                QGroupBox {{
                    background-color: rgba(255, 255, 255, 28);
                    border: 1px solid transparent;
                    border-radius: 6px;
                    margin-top: 10px;
                    padding-top: 10px;
                }}
                QGroupBox::title {{
                    subcontrol-origin: margin;
                    left: 10px;
                    padding: 0 4px;
                    color: #24517a;
                    font-weight: 600;
                }}
                QLabel {{
                    color: #20384f;
                }}
                QLineEdit, QComboBox, QPlainTextEdit {{
                    background-color: rgba(255, 255, 255, 24);
                    border: 1px solid transparent;
                    border-radius: 4px;
                    padding: 3px;
                }}
                QComboBox {{
                    color: #102a43;
                    background-color: rgba(255, 255, 255, 110);
                    border: 1px solid rgba(255, 255, 255, 120);
                    border-radius: 8px;
                    padding: 4px 28px 4px 8px;
                    min-height: 22px;
                }}
                QComboBox:hover {{
                    background-color: rgba(255, 255, 255, 150);
                    border: 1px solid rgba(125, 211, 252, 180);
                }}
                QComboBox::drop-down {{
                    subcontrol-origin: padding;
                    subcontrol-position: top right;
                    width: 24px;
                    border-left: 1px solid rgba(255, 255, 255, 90);
                    border-top-right-radius: 8px;
                    border-bottom-right-radius: 8px;
                    background: rgba(14, 165, 233, 80);
                }}
                QComboBox::down-arrow {{
                    image: none;
                    width: 0;
                    height: 0;
                    border-left: 5px solid transparent;
                    border-right: 5px solid transparent;
                    border-top: 6px solid #15324a;
                    margin-right: 7px;
                }}
                QComboBox QAbstractItemView {{
                    color: #eaffff;
                    background-color: rgba(8, 31, 52, 238);
                    border: 1px solid rgba(125, 211, 252, 180);
                    border-radius: 8px;
                    padding: 4px;
                    selection-background-color: rgba(14, 165, 233, 210);
                    selection-color: white;
                    outline: none;
                }}
                QPushButton {{
                    background-color: rgba(255, 255, 255, 72);
                    border: 1px solid transparent;
                    border-radius: 4px;
                    padding: 4px 10px;
                }}
                QPushButton:hover {{
                    background-color: rgba(255, 255, 255, 120);
                }}
                QPlainTextEdit {{
                    background-color: transparent;
                    border: none;
                }}
                QCheckBox {{
                    color: #20384f;
                }}
                QWidget#titleBar {{
                    background: qlineargradient(x1:0, y1:0, x2:1, y2:0,
                        stop:0 rgba(102, 190, 224, 155),
                        stop:0.55 rgba(185, 220, 244, 108),
                        stop:1 rgba(246, 193, 224, 135));
                }}
                QLabel#titleBarText {{
                    color: #15324a;
                    font-size: 14px;
                    font-weight: 700;
                }}
                QPushButton#titleButton, QPushButton#closeButton {{
                    background: transparent;
                    color: #15324a;
                    border: none;
                    border-radius: 0px;
                    font-family: "Microsoft YaHei";
                    font-size: 14px;
                    padding: 0px;
                }}
                QPushButton#titleButton:hover {{
                    background: rgba(255, 255, 255, 90);
                }}
                QPushButton#closeButton:hover {{
                    background: rgba(239, 68, 68, 190);
                    color: white;
                }}
                QPushButton#pageSwitch {{
                    background: rgba(255, 255, 255, 120);
                    color: #15324a;
                    border: none;
                    border-radius: 0px;
                    font-family: "Microsoft YaHei";
                    font-size: 13px;
                    padding: 0 12px;
                }}
                QPushButton#pageSwitch:hover {{
                    background: rgba(255, 255, 255, 170);
                }}
            """)
        main = QVBoxLayout(root)
        main.setContentsMargins(0, 0, 0, 0)
        main.setSpacing(8)

        title_bar = QWidget()
        title_bar.setObjectName("titleBar")
        title_bar.setFixedHeight(32)
        title_layout = QHBoxLayout(title_bar)
        title_layout.setContentsMargins(10, 0, 0, 0)
        title_layout.setSpacing(0)
        title_icon = QLabel()
        title_icon.setFixedSize(22, 22)
        title_icon.setScaledContents(True)
        if AVATAR_PATH.exists():
            title_icon.setPixmap(QPixmap(str(AVATAR_PATH)))
        title_text = QLabel(APP_TITLE)
        title_text.setObjectName("titleBarText")
        min_btn = QPushButton("－")
        max_btn = QPushButton("□")
        close_btn = QPushButton("×")
        for btn in (min_btn, max_btn, close_btn):
            btn.setObjectName("titleButton")
            btn.setFixedSize(46, 32)
        close_btn.setObjectName("closeButton")
        min_btn.clicked.connect(self.showMinimized)
        max_btn.clicked.connect(self.toggle_maximize)
        close_btn.clicked.connect(self.close)
        
        title_layout.addWidget(title_icon)
        title_layout.addSpacing(6)
        title_layout.addWidget(title_text)
        title_layout.addStretch(1)
        title_layout.addWidget(min_btn)
        title_layout.addWidget(max_btn)
        title_layout.addWidget(close_btn)
        title_bar.mousePressEvent = self.title_mouse_press
        title_bar.mouseMoveEvent = self.title_mouse_move
        title_bar.mouseReleaseEvent = self.title_mouse_release
        title_layout.addWidget(min_btn)
        title_layout.addWidget(max_btn)
        title_layout.addWidget(close_btn)
        title_bar.mousePressEvent = self.title_mouse_press
        title_bar.mouseMoveEvent = self.title_mouse_move
        title_bar.mouseReleaseEvent = self.title_mouse_release
        main.addWidget(title_bar)

        self.page_tabs = QTabBar()
        self.page_tabs.setObjectName("pageTabs")
        self.page_tabs.setExpanding(False)
        self.page_tabs.setDrawBase(False)
        self.page_tabs.setStyleSheet("""
            QTabBar::tab {
                color: #15324a;
                background: rgba(255, 255, 255, 180);
                padding: 8px 18px;
                margin: 0 3px;
                border-radius: 6px;
                font-weight: 700;
            }
            QTabBar::tab:selected { color: white; background: #167bb5; }
            QTabBar::tab:hover:!selected { background: #d9f1ff; }
        """)
        for label in ("主界面", "航模调参", "智能车调试", "电机调试"):
            self.page_tabs.addTab(label)
        main.addWidget(self.page_tabs)
        
        content = QWidget()
        content.setStyleSheet("background: transparent;")
        content_layout = QVBoxLayout(content)
        content_layout.setContentsMargins(10, 0, 10, 10)
        content_layout.setSpacing(8)

        self.status_label.setStyleSheet("color: #0f766e; font-weight: 700;")
        self.fix_edit.setStyleSheet("color: #7c3aed; font-weight: 700; background: transparent;")
        self.sats_edit.setStyleSheet("color: #0ea5e9; font-weight: 700; background: transparent;")
        self.hdop_edit.setStyleSheet("color: #2563eb; font-weight: 700; background: transparent;")
        self.alt_edit.setStyleSheet("color: #0891b2; font-weight: 700; background: transparent;")
        self.lat_edit.setStyleSheet("color: #1d4ed8; font-weight: 700; background: transparent;")
        self.lon_edit.setStyleSheet("color: #9333ea; font-weight: 700; background: transparent;")
        self.rmc_edit.setStyleSheet("color: #db2777; font-weight: 700; background: transparent;")
        self.raw_edit.setStyleSheet("color: #334155; background: transparent;")
        self.log.setStyleSheet(
            "color: #eaffff; "
            "background-color: rgba(8, 31, 52, 125); "
            "border: 1px solid rgba(160, 230, 255, 90); "
            "border-radius: 6px; "
            "selection-background-color: rgba(34, 211, 238, 160);"
        )
        self.send_log.setStyleSheet(
            "color: #fff36d; "
            "background-color: rgba(34, 18, 64, 135); "
            "border: 1px solid rgba(255, 240, 140, 100); "
            "border-radius: 6px; "
            "selection-background-color: rgba(217, 70, 239, 150);"
        )

        top = QHBoxLayout()
        avatar = QLabel()
        avatar.setFixedSize(88, 88)
        avatar.setScaledContents(True)
        if AVATAR_PATH.exists():
            avatar.setPixmap(QPixmap(str(AVATAR_PATH)))
        top.addWidget(avatar)

        header = QVBoxLayout()
        sub = QLabel("BDGGA / BDRMC 解析，经纬度自动标点到高德地图")
        sub.setStyleSheet("color: #666;")
        logo = QLabel("春之雪上位机")
        logo.setStyleSheet(
            "font-size: 28px; font-weight: 900; letter-spacing: 4px; "
            "color: #ffffff; padding: 4px 12px; border-radius: 10px; "
            "background: qlineargradient(x1:0, y1:0, x2:1, y2:0, "
            "stop:0 rgba(37, 99, 235, 170), stop:0.5 rgba(14, 165, 233, 115), "
            "stop:1 rgba(217, 70, 239, 125));"
        )
        header.addWidget(logo)
        header.addWidget(sub)

        controls = QHBoxLayout()
        controls.addWidget(QLabel("GNSS"))
        controls.addWidget(self.port_combo)
        refresh_btn = QPushButton("刷新")
        refresh_btn.clicked.connect(self.refresh_ports)
        controls.addWidget(refresh_btn)
        controls.addSpacing(12)
        controls.addWidget(QLabel("波特率"))
        self.baud_combo.addItems(["9600", "38400", "57600", "115200"])
        self.baud_combo.setCurrentText("115200")
        controls.addWidget(self.baud_combo)
        connect_btn = QPushButton("连接")
        connect_btn.clicked.connect(self.connect_serial)
        controls.addWidget(connect_btn)
        disconnect_btn = QPushButton("断开")
        disconnect_btn.clicked.connect(self.disconnect_serial)
        controls.addWidget(disconnect_btn)
        controls.addSpacing(12)
        controls.addWidget(QLabel("船控"))
        controls.addWidget(self.boat_port_combo)
        self.boat_baud_combo.addItems(["9600", "38400", "57600", "115200"])
        self.boat_baud_combo.setCurrentText("115200")
        controls.addWidget(self.boat_baud_combo)
        boat_connect_btn = QPushButton("连接船控")
        boat_connect_btn.clicked.connect(self.connect_boat_serial)
        controls.addWidget(boat_connect_btn)
        boat_disconnect_btn = QPushButton("断开船控")
        boat_disconnect_btn.clicked.connect(self.disconnect_boat_serial)
        controls.addWidget(boat_disconnect_btn)
        clear_btn = QPushButton("清屏")
        clear_btn.clicked.connect(self.clear_screen)
        controls.addWidget(clear_btn)
        controls.addWidget(self.auto_gps_send)
        controls.addStretch(1)
        header.addLayout(controls)
        top.addLayout(header, 1)
        top.addWidget(self.compass_widget)
        content_layout.addLayout(top)

        result = QGroupBox("定位结果")
        grid = QHBoxLayout(result)
        self._add_readonly(grid, "状态", self.status_label)
        self._add_readonly(grid, "定位质量", self.fix_edit)
        self._add_readonly(grid, "卫星数", self.sats_edit)
        self._add_readonly(grid, "HDOP", self.hdop_edit)
        self._add_readonly(grid, "高度(m)", self.alt_edit)
        self._add_readonly(grid, "纬度", self.lat_edit)
        self._add_readonly(grid, "经度", self.lon_edit)
        self._add_readonly(grid, "RMC状态", self.rmc_edit)
        content_layout.addWidget(result)

        raw_group = QGroupBox("最近一行原始数据")
        raw_layout = QVBoxLayout(raw_group)
        self.raw_edit.setReadOnly(True)
        raw_layout.addWidget(self.raw_edit)
        content_layout.addWidget(raw_group)

        splitter = QSplitter(Qt.Horizontal)
        log_group = QGroupBox("解析日志")
        log_layout = QVBoxLayout(log_group)
        self.log.setReadOnly(True)
        self.log.setMaximumBlockCount(2000)
        log_layout.addWidget(self.log)
        send_group = QGroupBox("发送区")
        send_layout = QVBoxLayout(send_group)
        send_controls = QHBoxLayout()
        self.send_target.addItems(["GNSS串口", "船控串口"])
        self.send_edit.setPlaceholderText("输入发送内容，例如：START")
        send_btn = QPushButton("发送")
        send_btn.clicked.connect(self.send_serial_data)
        self.send_edit.returnPressed.connect(self.send_serial_data)
        send_controls.addWidget(self.send_target)
        send_controls.addWidget(self.send_edit, 1)
        send_controls.addWidget(send_btn)
        self.send_log.setReadOnly(True)
        self.send_log.setMaximumBlockCount(500)
        self.send_log.setFixedHeight(92)
        self.send_log.setPlaceholderText("发送日志")
        send_layout.addLayout(send_controls)
        send_layout.addWidget(self.send_log)
        log_layout.addWidget(send_group)
        log_group.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Expanding)

        map_group = QGroupBox("高德地图（在线）")
        map_layout = QVBoxLayout(map_group)
        map_controls = QHBoxLayout()
        map_config_btn = QPushButton("地图配置")
        map_config_btn.clicked.connect(self.open_map_config)
        map_reload_btn = QPushButton("重新加载")
        map_reload_btn.clicked.connect(self.reload_map)
        map_controls.addWidget(map_config_btn)
        map_controls.addWidget(map_reload_btn)
        map_controls.addStretch(1)
        map_layout.addLayout(map_controls)
        mark_controls = QHBoxLayout()
        self.mark_lat_edit.setPlaceholderText("纬度，例如 30.729968")
        self.mark_lon_edit.setPlaceholderText("经度，例如 103.946800")
        mark_btn = QPushButton("坐标标点")
        mark_btn.clicked.connect(self.add_coordinate_marker)
        self.mark_lon_edit.returnPressed.connect(self.add_coordinate_marker)
        mark_controls.addWidget(self.mark_lat_edit)
        mark_controls.addWidget(self.mark_lon_edit)
        mark_controls.addWidget(self.manual_mark_mode)
        mark_controls.addWidget(mark_btn)
        map_layout.addLayout(mark_controls)
        map_layout.addWidget(self.map_view)
        map_group.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Expanding)

        splitter.addWidget(log_group)
        splitter.addWidget(map_group)
        splitter.setSizes([560, 560])
        content_layout.addWidget(splitter, 1)
        self.page_stack.addWidget(content)  # index 0 = 航模首页（地图界面）
        self.page_stack.addWidget(self.build_tuning_page())  # index 1 = 航模调参（二级页）
        self.page_stack.addWidget(self.build_smartcar_page())  # index 2 = 智能车
        self.page_stack.addWidget(self.build_motor_page())  # index 3 = 电机调试
        self.page_tabs.currentChanged.connect(self.page_stack.setCurrentIndex)
        self.page_stack.currentChanged.connect(self.page_tabs.setCurrentIndex)
        self.page_stack.setCurrentIndex(0)  # 启动显示航模首页（地图）
        
        main.addWidget(self.page_stack, 1)
        self.setCentralWidget(root)

    def build_motor_page(self):
        """电机调试页面：连接 USBCAN-UCP100，调试 dgm FOC 电机驱动，实时波形显示。"""
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.setContentsMargins(10, 0, 10, 10)
        layout.setSpacing(8)

        title_row = QHBoxLayout()
        tuning_btn = QPushButton("航模")
        tuning_btn.clicked.connect(self.open_main_page)
        car_btn = QPushButton("智能车")
        car_btn.clicked.connect(self.open_smartcar_page)
        motor_btn = QPushButton("电机")
        motor_btn.clicked.connect(self.open_can_page)
        title_label = QLabel("电机调试（dgm FOC 驱动）")
        title_label.setStyleSheet("font-size: 18px; font-weight: 700; color: #15324a;")
        title_row.addWidget(title_label)
        title_row.addStretch(1)
        title_row.addWidget(tuning_btn)
        title_row.addWidget(car_btn)
        title_row.addWidget(motor_btn)
        layout.addLayout(title_row)

        # 连接控制行
        conn_group = QGroupBox("连接设置")
        conn_layout = QHBoxLayout(conn_group)
        conn_layout.addWidget(QLabel("波特率"))
        self.can_baud_combo = QComboBox()
        self.can_baud_combo.addItems(["250K", "500K", "800K", "1000K"])
        self.can_baud_combo.setCurrentText("500K")
        conn_layout.addWidget(self.can_baud_combo)
        conn_layout.addSpacing(12)
        conn_layout.addWidget(QLabel("Node ID"))
        self.can_node_id_edit = QLineEdit("1")
        self.can_node_id_edit.setFixedWidth(60)
        conn_layout.addWidget(self.can_node_id_edit)
        conn_layout.addSpacing(12)
        connect_btn = QPushButton("连接电机")
        connect_btn.clicked.connect(self.connect_can)
        conn_layout.addWidget(connect_btn)
        disconnect_btn = QPushButton("断开")
        disconnect_btn.clicked.connect(self.disconnect_can)
        conn_layout.addWidget(disconnect_btn)
        conn_layout.addSpacing(16)
        # 实时监控开关（默认关闭，避免物理层异常时自动刷屏加剧 bus-off）
        self.can_monitor_check = QCheckBox("实时监控")
        self.can_monitor_check.setChecked(False)
        self.can_monitor_check.toggled.connect(self._on_monitor_toggled)
        conn_layout.addWidget(self.can_monitor_check)
        # 精简日志开关：隐藏轮询 GET 回帧，只显示命令反馈和异常
        self.can_quiet_check = QCheckBox("精简日志")
        self.can_quiet_check.setChecked(True)
        conn_layout.addWidget(self.can_quiet_check)
        conn_layout.addStretch(1)
        layout.addWidget(conn_group)

        # 状态行
        status_group = QGroupBox("连接状态")
        status_layout = QHBoxLayout(status_group)
        self.can_status_edit = QLineEdit("未连接")
        self.can_status_edit.setReadOnly(True)
        self.can_status_edit.setStyleSheet("color: #0f766e; font-weight: 700; background: transparent;")
        status_layout.addWidget(self.can_status_edit)
        layout.addWidget(status_group)

        # 实时数值显示行（速度/位置/扭矩/Iq/Vbus/Ibus/功率/状态）
        value_group = QGroupBox("实时状态")
        value_layout = QHBoxLayout(value_group)
        self.motor_value_edits = {}
        value_items = [
            ("vel", "速度(turn/s)", "#00F5FF"),
            ("pos", "位置(turn)", "#FFE600"),
            ("torque", "扭矩(N·m)", "#FF4FD8"),
            ("iq", "Iq电流(A)", "#39FF14"),
            ("vbus", "母线电压(V)", "#FF3B30"),
            ("ibus", "母线电流(A)", "#B388FF"),
            ("power", "功率(W)", "#FF9F0A"),
            ("state", "状态", "#FFFFFF"),
        ]
        for key, label, color in value_items:
            box = QVBoxLayout()
            name = QLabel(label)
            name.setStyleSheet(f"color: {color}; font-weight: 700; font-size: 11px;")
            edit = QLineEdit("-")
            edit.setReadOnly(True)
            edit.setStyleSheet(f"color: {color}; font-weight: 900; background: rgba(0,0,0,80); border: 1px solid rgba(255,255,255,40);")
            self.motor_value_edits[key] = edit
            box.addWidget(name)
            box.addWidget(edit)
            value_layout.addLayout(box)
        layout.addWidget(value_group)

        # 波形显示
        scope_group = QGroupBox("实时波形")
        scope_layout = QVBoxLayout(scope_group)
        self.motor_scope = SmartCarScopeWidget()
        self.motor_scope.setMinimumHeight(240)
        self.motor_scope.setStyleSheet(
            "background-color: rgba(4, 22, 42, 145); "
            "border: 1px solid rgba(125, 240, 255, 90); border-radius: 8px;"
        )
        scope_layout.addWidget(self.motor_scope, 1)
        # 波形图例说明行
        legend_row = QHBoxLayout()
        legend_items = [
            ("CH1 速度", "#00F5FF"), ("CH2 位置", "#FFE600"),
            ("CH3 扭矩", "#FF4FD8"), ("CH4 Iq", "#39FF14"),
            ("CH5 Vbus", "#FF3B30"), ("CH6 Ibus", "#B388FF"),
            ("CH7 功率", "#FF9F0A"), ("CH8 状态", "#FFFFFF"),
        ]
        # 通道勾选框：勾选=显示该通道波形，取消=隐藏
        self.motor_channel_checks = []
        for index, (label, color) in enumerate(legend_items):
            chk = QCheckBox(label)
            chk.setChecked(True)
            chk.setStyleSheet(
                f"color: {color}; font-weight: 700; font-size: 11px; "
                f"QCheckBox::indicator {{ width: 12px; height: 12px; }}"
            )
            chk.toggled.connect(
                lambda checked, idx=index: self._on_motor_channel_toggled(idx, checked)
            )
            self.motor_channel_checks.append(chk)
            legend_row.addWidget(chk)
        legend_row.addStretch(1)
        clear_scope_btn = QPushButton("清空波形")
        clear_scope_btn.clicked.connect(self.clear_motor_scope)
        legend_row.addWidget(clear_scope_btn)
        scope_layout.addLayout(legend_row)
        layout.addWidget(scope_group, 3)

        # 控制区 + 日志
        body = QSplitter(Qt.Horizontal)
        body.setChildrenCollapsible(False)

        # 左侧：控制入口（独立控制面板，空间充足不挤压）
        left = QWidget()
        left_layout = QVBoxLayout(left)
        left_layout.setContentsMargins(0, 0, 0, 0)
        open_panel_btn = QPushButton("打开电机控制面板")
        open_panel_btn.setMinimumHeight(48)
        open_panel_btn.setStyleSheet(
            "QPushButton { background:#0e7490; color:white; border-radius:6px; "
            "padding:10px; font-size:15px; font-weight:700; } "
            "QPushButton:hover { background:#0891b2; }"
        )
        open_panel_btn.clicked.connect(self.open_motor_control_panel)
        left_layout.addWidget(open_panel_btn)

        # 快速操作：使能/失能（高频操作直接放在主页面）
        quick_group = QGroupBox("快速操作")
        quick_layout = QGridLayout(quick_group)
        quick_enable_btn = QPushButton("使能")
        quick_enable_btn.clicked.connect(lambda: self._send_motor_cmd("MOTOR_ENABLE"))
        quick_disable_btn = QPushButton("失能")
        quick_disable_btn.clicked.connect(lambda: self._send_motor_cmd("MOTOR_DISABLE"))
        quick_layout.addWidget(quick_enable_btn, 0, 0)
        quick_layout.addWidget(quick_disable_btn, 0, 1)
        left_layout.addWidget(quick_group)
        left_layout.addStretch(1)

        # 右侧：日志
        right = QWidget()
        right_layout = QVBoxLayout(right)
        right_layout.setContentsMargins(0, 0, 0, 0)
        log_group = QGroupBox("CAN 日志")
        log_layout = QVBoxLayout(log_group)
        self.can_log = QPlainTextEdit()
        self.can_log.setReadOnly(True)
        self.can_log.setMaximumBlockCount(2000)
        self.can_log.setStyleSheet(
            "color: #d9f99d; background-color: rgba(8, 31, 52, 125); "
            "border: 1px solid rgba(190, 255, 150, 90); border-radius: 6px;"
        )
        log_layout.addWidget(self.can_log)
        # 日志控制按钮行
        log_btn_row = QHBoxLayout()
        clear_log_btn = QPushButton("清空日志")
        clear_log_btn.clicked.connect(lambda: self.can_log.clear() if self.can_log else None)
        log_btn_row.addWidget(clear_log_btn)
        self.can_log_file_check = QCheckBox("记录到文件")
        self.can_log_file_check.setToolTip("勾选后所有 TX/RX 报文写入电机日志文件，便于导出分析")
        self.can_log_file_check.toggled.connect(self._on_log_file_toggled)
        log_btn_row.addWidget(self.can_log_file_check)
        self.can_log_open_btn = QPushButton("打开日志目录")
        self.can_log_open_btn.clicked.connect(self._open_log_dir)
        log_btn_row.addWidget(self.can_log_open_btn)
        log_btn_row.addStretch(1)
        log_layout.addLayout(log_btn_row)
        right_layout.addWidget(log_group)

        body.addWidget(left)
        body.addWidget(right)
        body.setSizes([340, 640])
        layout.addWidget(body, 2)

        return page

    def connect_can(self):
        if self.can_worker is not None:
            return
        baud_text = self.can_baud_combo.currentText() if self.can_baud_combo else "500K"
        bitrate = CAN_BAUDRATES.get(baud_text, 500000)
        try:
            node_id = int(self.can_node_id_edit.text().strip()) if self.can_node_id_edit else 1
        except ValueError:
            node_id = 1
        node_id = max(0, min(31, node_id))
        self.can_worker = CANWorker("CAN", bitrate, node_id, self.queue_out)
        self.can_worker.start()
        # 若「记录到文件」已勾选，连接后立即开始记录完整原始数据
        if (hasattr(self, "can_log_file_check") and self.can_log_file_check.isChecked()
                and not hasattr(self, "_motor_log_path")):
            stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
            path = self._log_dir() / f"motor_{stamp}.log"
            self._motor_log_path = str(path)
            try:
                self.can_worker.start_logging(self._motor_log_path)
            except Exception:
                pass
        # 仅在勾选「实时监控」时才启动轮询（默认关闭，避免物理层异常时自动刷屏）
        if self.can_monitor_check and self.can_monitor_check.isChecked():
            self._start_motor_monitor()
        if self.can_status_edit:
            self.can_status_edit.setText(f"正在连接 PCAN_USBBUS1 @ {baud_text}")

    def disconnect_can(self):
        self._stop_motor_monitor()
        if self.can_worker:
            self.can_worker.stop()
            self.can_worker = None
        if self.can_status_edit:
            self.can_status_edit.setText("未连接")

    def _start_motor_monitor(self):
        if not hasattr(self, "_motor_monitor_timer"):
            self._motor_monitor_timer = QTimer(self)
            self._motor_monitor_timer.setInterval(100)  # 100ms 轮询一次
            self._motor_monitor_timer.timeout.connect(self._motor_monitor_tick)
        self._motor_monitor_seq = 0
        self._motor_monitor_timer.start()

    def _stop_motor_monitor(self):
        if hasattr(self, "_motor_monitor_timer"):
            self._motor_monitor_timer.stop()

    def _on_monitor_toggled(self, checked):
        """勾选/取消「实时监控」时启停轮询。"""
        if checked:
            self._start_motor_monitor()
        else:
            self._stop_motor_monitor()

    def _motor_monitor_tick(self):
        """周期性查询电机状态，喂给波形。"""
        if self.can_worker is None or self.can_worker.bus is None:
            return
        if not (hasattr(self, "can_monitor_check") and self.can_monitor_check.isChecked()):
            return
        node_id = self._can_current_node_id()
        # 依次查询：速度、位置、扭矩、Iq、Vbus、Ibus、功率、状态字
        query_cmds = ["GET_VELOCITY", "GET_POSITION", "GET_TORQUE", "GET_I_Q",
                      "GET_VBUS", "GET_IBUS", "GET_POWER", "GET_STATUSWORD"]
        cmd = query_cmds[self._motor_monitor_seq % len(query_cmds)]
        self._motor_monitor_seq += 1
        try:
            frame_id = can_build_frame_id(node_id, CAN_CMD[cmd])
            self.can_worker.send(frame_id, b"")
        except Exception:
            pass

    def clear_motor_scope(self):
        if hasattr(self, "motor_scope") and self.motor_scope is not None:
            self.motor_scope.clear()

    def _on_motor_channel_toggled(self, index, checked):
        """勾选/取消通道勾选框，控制波形对应通道显示/隐藏。"""
        if hasattr(self, "motor_scope") and self.motor_scope is not None:
            self.motor_scope.set_channel_visible(index, checked)

    # ---------- 电机日志文件记录 ----------
    def _log_dir(self):
        """日志文件目录：脚本同目录下的 motor_logs。"""
        d = Path(__file__).resolve().parent / "motor_logs"
        try:
            d.mkdir(parents=True, exist_ok=True)
        except Exception:
            pass
        return d

    def _on_log_file_toggled(self, checked):
        """勾选后新建日志文件，让 CANWorker 记录完整原始 TX/RX（不用精简、不过滤）；取消则关闭。"""
        if checked:
            try:
                stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
                path = self._log_dir() / f"motor_{stamp}.log"
                self._motor_log_path = str(path)
                # 关键：让 CANWorker 在收发源头记录完整原始数据
                if self.can_worker is not None:
                    self.can_worker.start_logging(self._motor_log_path)
                if self.can_log:
                    self.can_log.appendPlainText(f"[日志] 已开始完整记录到 {self._motor_log_path}")
            except Exception as e:
                if self.can_log:
                    self.can_log.appendPlainText(f"[日志] 打开文件失败: {e}")
                if hasattr(self, "can_log_file_check"):
                    self.can_log_file_check.blockSignals(True)
                    self.can_log_file_check.setChecked(False)
                    self.can_log_file_check.blockSignals(False)
        else:
            if self.can_worker is not None:
                self.can_worker.stop_logging()
            if self.can_log:
                self.can_log.appendPlainText(f"[日志] 已停止记录，文件: {getattr(self, '_motor_log_path', '')}")

    def _write_log_line(self, line):
        """保留空实现：原始数据记录已由 CANWorker 负责，此方法仅作兼容占位。"""
        pass

    def _open_log_dir(self):
        """打开日志目录（跨平台）。"""
        d = self._log_dir()
        try:
            if sys.platform.startswith("win"):
                os.startfile(str(d))
            elif sys.platform.startswith("darwin"):
                subprocess.Popen(["open", str(d)])
            else:
                subprocess.Popen(["xdg-open", str(d)])
        except Exception as e:
            QMessageBox.warning(self, "提示", f"无法打开目录: {e}")

    def _send_motor_cmd(self, cmd):
        """发送无载荷命令（使能/失能/设零点/复位等）。"""
        if self.can_worker is None:
            QMessageBox.warning(self, "提示", "请先连接电机")
            return
        node_id = self._can_current_node_id()
        try:
            frame_id = can_build_frame_id(node_id, CAN_CMD[cmd])
            self.can_worker.send(frame_id, b"")
            line = f"[TX] {cmd} (node={node_id}, ID=0x{frame_id:03X})"
            if self.can_log:
                self.can_log.appendPlainText(line)
            self._write_log_line(line)
        except Exception as e:
            if self.can_log:
                self.can_log.appendPlainText(f"[发送失败] {e}")
            self._write_log_line(f"[发送失败] {e}")

    def send_can_target(self):
        """发送目标值（速度/扭矩/位置）。"""
        if self.can_worker is None:
            QMessageBox.warning(self, "提示", "请先连接电机")
            return
        mode = self.can_target_mode_combo.currentText()
        mode_map = {"速度": "SET_VELOCITY", "扭矩": "SET_TORQUE", "位置": "SET_POSITION"}
        cmd = mode_map[mode]
        try:
            val = float(self.can_target_value_edit.text())
        except ValueError:
            QMessageBox.warning(self, "提示", "目标值必须是数字")
            return
        node_id = self._can_current_node_id()
        try:
            frame_id = can_build_frame_id(node_id, CAN_CMD[cmd])
            data = can_pack_float(val)
            self.can_worker.send(frame_id, data)
            line = f"[TX] {cmd}={val} (node={node_id}, ID=0x{frame_id:03X})"
            if self.can_log:
                self.can_log.appendPlainText(line)
            self._write_log_line(line)
        except Exception as e:
            if self.can_log:
                self.can_log.appendPlainText(f"[发送失败] {e}")
            self._write_log_line(f"[发送失败] {e}")

    def _can_current_node_id(self):
        try:
            return int(self.can_node_id_edit.text().strip())
        except (ValueError, AttributeError):
            return 1

    def switch_control_mode(self):
        """通过 SET_CONFIG 动态切换控制模式（需在 IDLE 失能状态）。"""
        if self.can_worker is None:
            QMessageBox.warning(self, "提示", "请先连接电机")
            return
        mode = self.can_ctrl_mode_combo.currentData()
        node_id = self._can_current_node_id()
        # SET_CONFIG 帧数据：前4字节=字段索引(1-based, control_mode=11)，后4字节=值
        import struct
        data = struct.pack("<ii", 11, mode)
        try:
            frame_id = can_build_frame_id(node_id, CAN_CMD["SET_CONFIG"])
            self.can_worker.send(frame_id, data)
            mode_name = self.can_ctrl_mode_combo.currentText()
            line = f"[TX] SET_CONFIG control_mode={mode} ({mode_name}) node={node_id}"
            if self.can_log:
                self.can_log.appendPlainText(line)
            self._write_log_line(line)
        except Exception as e:
            if self.can_log:
                self.can_log.appendPlainText(f"[切换模式失败] {e}")
            self._write_log_line(f"[切换模式失败] {e}")

    def set_current_limit(self):
        """通过 SET_CONFIG 动态设置电流限幅 current_limit（字段索引7，需在 IDLE 失能状态）。"""
        if self.can_worker is None:
            QMessageBox.warning(self, "提示", "请先连接电机")
            return
        try:
            val = float(self.cur_limit_edit.text().strip())
        except (ValueError, AttributeError):
            QMessageBox.warning(self, "提示", "电流限幅值必须是数字")
            return
        node_id = self._can_current_node_id()
        import struct
        # SET_CONFIG 帧数据：前4字节=字段索引(1-based, current_limit=7)，后4字节=float值
        data = struct.pack("<if", 7, val)
        try:
            frame_id = can_build_frame_id(node_id, CAN_CMD["SET_CONFIG"])
            self.can_worker.send(frame_id, data)
            line = f"[TX] SET_CONFIG current_limit={val}A node={node_id}"
            if self.can_log:
                self.can_log.appendPlainText(line)
            self._write_log_line(line)
        except Exception as e:
            if self.can_log:
                self.can_log.appendPlainText(f"[设置电流限幅失败] {e}")
            self._write_log_line(f"[设置电流限幅失败] {e}")

    def send_can_manual(self):
        if self.can_worker is None:
            QMessageBox.warning(self, "提示", "请先连接 CAN")
            return
        try:
            id_text = self.can_send_id_edit.text().strip()
            frame_id = int(id_text, 16) if id_text.lower().startswith("0x") else int(id_text, 16)
            data_text = self.can_send_data_edit.text().strip()
            if data_text:
                data = bytes.fromhex(data_text.replace(" ", ""))
            else:
                data = b""
            if len(data) > 8:
                raise ValueError("数据超过 8 字节")
            self.can_worker.send(frame_id & 0x7FF, data)
            line = (f"[TX] ID=0x{frame_id & 0x7FF:03X} DLC={len(data)} "
                    f"DATA={' '.join(f'{b:02X}' for b in data) if data else '-'}")
            if self.can_log:
                self.can_log.appendPlainText(line)
            self._write_log_line(line)
        except Exception as e:
            if self.can_log:
                self.can_log.appendPlainText(f"[发送失败] {e}")
            self._write_log_line(f"[发送失败] {e}")

    def build_tuning_page(self):
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.setContentsMargins(10, 0, 10, 10)
        layout.setSpacing(8)

        title_row = QHBoxLayout()
        back_btn = QPushButton("返回地图")
        back_btn.clicked.connect(self.open_main_page)
        car_btn = QPushButton("智能车")
        car_btn.clicked.connect(self.open_smartcar_page)
        motor_btn = QPushButton("电机")
        motor_btn.clicked.connect(self.open_can_page)
        title_label = QLabel("航模调参页面")
        title_label.setStyleSheet("font-size: 18px; font-weight: 700; color: #15324a;")
        title_row.addWidget(title_label)
        title_row.addStretch(1)
        title_row.addWidget(back_btn)
        title_row.addWidget(car_btn)
        title_row.addWidget(motor_btn)
        layout.addLayout(title_row)

        pid_group = QGroupBox("PID 参数")
        pid_layout = QGridLayout(pid_group)
        self.kp_slider = QSlider(Qt.Horizontal)
        self.kp_slider.setRange(0, 1000)
        self.kp_slider.setValue(100)
        self.kp_value = QLabel("1.00")
        self.ki_slider = QSlider(Qt.Horizontal)
        self.ki_slider.setRange(0, 1000)
        self.ki_slider.setValue(0)
        self.ki_value = QLabel("0.00")
        self.kd_slider = QSlider(Qt.Horizontal)
        self.kd_slider.setRange(0, 1000)
        self.kd_slider.setValue(0)
        self.kd_value = QLabel("0.00")
        self.target_heading_edit = QLineEdit("0")
        self.target_speed_edit = QLineEdit("2.5")
        self.target_lat_edit = QLineEdit()
        self.target_lon_edit = QLineEdit()
        self.current_lat_tune_edit = QLineEdit("-")
        self.current_lon_tune_edit = QLineEdit("-")
        self.angle_error_edit = QLineEdit("0.00°")
        self.pid_output_edit = QLineEdit("0.00")
        self.route_distance_edit = QLineEdit("-")
        for item in (
            self.current_lat_tune_edit,
            self.current_lon_tune_edit,
            self.angle_error_edit,
            self.pid_output_edit,
            self.route_distance_edit,
        ):
            item.setReadOnly(True)
            item.setStyleSheet("color: #db2777; font-weight: 700; background: transparent;")
        self.nav_enable_box = QCheckBox("启用导航控制")
        pid_layout.addWidget(QLabel("Kp"), 0, 0)
        pid_layout.addWidget(self.kp_slider, 0, 1, 1, 4)
        pid_layout.addWidget(self.kp_value, 0, 5)
        pid_layout.addWidget(QLabel("Ki"), 1, 0)
        pid_layout.addWidget(self.ki_slider, 1, 1, 1, 4)
        pid_layout.addWidget(self.ki_value, 1, 5)
        pid_layout.addWidget(QLabel("Kd"), 2, 0)
        pid_layout.addWidget(self.kd_slider, 2, 1, 1, 4)
        pid_layout.addWidget(self.kd_value, 2, 5)
        pid_layout.addWidget(QLabel("目标航向"), 3, 0)
        pid_layout.addWidget(self.target_heading_edit, 3, 1)
        pid_layout.addWidget(QLabel("目标航速"), 3, 2)
        pid_layout.addWidget(self.target_speed_edit, 3, 3)
        pid_layout.addWidget(self.nav_enable_box, 3, 4, 1, 2)
        pid_layout.addWidget(QLabel("目标纬度"), 4, 0)
        pid_layout.addWidget(self.target_lat_edit, 4, 1)
        pid_layout.addWidget(QLabel("目标经度"), 4, 2)
        pid_layout.addWidget(self.target_lon_edit, 4, 3)
        pid_layout.addWidget(QLabel("当前纬度"), 4, 4)
        pid_layout.addWidget(self.current_lat_tune_edit, 4, 5)
        pid_layout.addWidget(QLabel("当前经度"), 4, 6)
        pid_layout.addWidget(self.current_lon_tune_edit, 4, 7)
        pid_layout.addWidget(QLabel("角度误差"), 5, 0)
        pid_layout.addWidget(self.angle_error_edit, 5, 1)
        pid_layout.addWidget(QLabel("PID输出值"), 5, 2)
        pid_layout.addWidget(self.pid_output_edit, 5, 3)
        pid_layout.addWidget(QLabel("航线距离"), 5, 4)
        pid_layout.addWidget(self.route_distance_edit, 5, 5)
        self.kp_slider.valueChanged.connect(lambda v: self.kp_value.setText(f"{v / 100.0:.2f}"))
        self.ki_slider.valueChanged.connect(lambda v: self.ki_value.setText(f"{v / 100.0:.2f}"))
        self.kd_slider.valueChanged.connect(lambda v: self.kd_value.setText(f"{v / 100.0:.2f}"))
        self.kp_slider.valueChanged.connect(lambda _v: self.update_tuning_status())
        self.target_heading_edit.textChanged.connect(self.update_tuning_status)
        self.target_lat_edit.textChanged.connect(self.update_tuning_status)
        self.target_lon_edit.textChanged.connect(self.update_tuning_status)
        attitude_group = QGroupBox("3D姿态变化")
        attitude_layout = QVBoxLayout(attitude_group)
        self.attitude_widget = AttitudeWidget()
        attitude_layout.addWidget(self.attitude_widget, 1)
        compass_group = QGroupBox("360°罗盘")
        compass_layout = QVBoxLayout(compass_group)
        self.tuning_compass_widget = CircularCompassWidget()
        compass_layout.addWidget(self.tuning_compass_widget, 1)

        top_tune_splitter = QSplitter(Qt.Horizontal)
        top_tune_splitter.addWidget(pid_group)
        top_tune_splitter.addWidget(compass_group)
        top_tune_splitter.addWidget(attitude_group)
        top_tune_splitter.setSizes([560, 190, 520])
        layout.addWidget(top_tune_splitter, 1)

        nav_group = QGroupBox("导航指令")
        nav_layout = QVBoxLayout(nav_group)
        row1 = QHBoxLayout()
        self.steer_pwm_edit = QLineEdit("1500")
        self.throttle_pwm_edit = QLineEdit("1500")
        self.pwm_enable_edit = QLineEdit("1")
        self.pwm_status_edit = QLineEdit("-")
        self.pwm_status_edit.setReadOnly(True)
        self.pwm_status_edit.setStyleSheet("color: #0f766e; font-weight: 700; background: transparent;")
        self.nav_preview_edit = QLineEdit("$PWM,SET,1500,1500,1*00")
        self.nav_preview_edit.setReadOnly(True)
        row1.addWidget(QLabel("转向PWM"))
        row1.addWidget(self.steer_pwm_edit)
        row1.addWidget(QLabel("油门PWM"))
        row1.addWidget(self.throttle_pwm_edit)
        row1.addWidget(QLabel("启用标志"))
        row1.addWidget(self.pwm_enable_edit)
        row1.addWidget(QLabel("接收状态"))
        row1.addWidget(self.pwm_status_edit)
        preview_btn = QPushButton("生成指令")
        preview_btn.clicked.connect(self.update_nav_preview)
        row1.addWidget(preview_btn)
        send_pwm_btn = QPushButton("发送PWM")
        send_pwm_btn.clicked.connect(self.send_pwm_command)
        row1.addWidget(send_pwm_btn)
        self.steer_pwm_edit.textChanged.connect(self.update_nav_preview)
        self.throttle_pwm_edit.textChanged.connect(self.update_nav_preview)
        self.pwm_enable_edit.textChanged.connect(self.update_nav_preview)
        nav_layout.addLayout(row1)
        nav_layout.addWidget(self.nav_preview_edit)
        layout.addWidget(nav_group)
        layout.addStretch(1)

        self.update_nav_preview()
        self.update_tuning_status()
        return page

    def build_smartcar_page(self):
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.setContentsMargins(10, 0, 10, 10)
        layout.setSpacing(8)

        title_row = QHBoxLayout()
        tuning_btn = QPushButton("航模")
        tuning_btn.clicked.connect(self.open_main_page)
        car_btn = QPushButton("智能车")
        car_btn.clicked.connect(self.open_smartcar_page)
        motor_btn = QPushButton("电机")
        motor_btn.clicked.connect(self.open_can_page)
        title_label = QLabel("智能车调参页面")
        title_label.setStyleSheet("font-size: 18px; font-weight: 700; color: #15324a;")
        title_row.addWidget(title_label)
        title_row.addStretch(1)
        title_row.addWidget(tuning_btn)
        title_row.addWidget(car_btn)
        title_row.addWidget(motor_btn)
        layout.addLayout(title_row)

        raw_group = QGroupBox("最近一行原始数据")
        raw_layout = QVBoxLayout(raw_group)
        self.car_raw_edit = QLineEdit("-")
        self.car_raw_edit.setReadOnly(True)
        self.car_raw_edit.setStyleSheet("color: #334155; background: transparent;")
        raw_layout.addWidget(self.car_raw_edit)
        layout.addWidget(raw_group)

        body = QSplitter(Qt.Horizontal)
        body.setChildrenCollapsible(False)  # 不允许完全折叠
        body.setOpaqueResize(True)  # 拖动时实时更新
        left = QWidget()
        left_layout = QVBoxLayout(left)
        left_layout.setContentsMargins(0, 0, 0, 0)

        scope_group = QGroupBox("实时通道曲线")
        scope_layout = QVBoxLayout(scope_group)
        self.car_scope.setStyleSheet(
            "background-color: rgba(4, 22, 42, 145); "
            "border: 1px solid rgba(125, 240, 255, 90); "
            "border-radius: 8px;"
        )
        scope_layout.addWidget(self.car_scope, 1)
        self.car_channel_edits = []
        self.car_channel_checks = []
        # 两行显示通道，一行10个
        channel_row1 = QHBoxLayout()
        channel_row2 = QHBoxLayout()
        for index in range(20):
            edit = QLineEdit("-")
            edit.setReadOnly(True)
            color = SmartCarScopeWidget.COLORS[index % len(SmartCarScopeWidget.COLORS)]
            edit.setStyleSheet(
                f"color: {color}; font-weight: 900; "
                "background: rgba(0,0,0,90); border: 1px solid rgba(255,255,255,50);"
            )
            self.car_channel_edits.append(edit)
            check = QCheckBox(f"CH{index + 1}")
            check.setChecked(True)
            check.setStyleSheet(f"color: {color}; font-weight: 900;")
            check.toggled.connect(lambda checked, i=index: self.car_scope.set_channel_visible(i, checked))
            self.car_channel_checks.append(check)
            box = QVBoxLayout()
            box.addWidget(check)
            box.addWidget(edit)
            # 前10个放第一行，后10个放第二行
            if index < 10:
                channel_row1.addLayout(box)
            else:
                channel_row2.addLayout(box)
        scope_layout.addLayout(channel_row1)
        scope_layout.addLayout(channel_row2)
        clear_scope_btn = QPushButton("清空曲线")
        clear_scope_btn.clicked.connect(self.clear_smartcar_scope)
        scope_layout.addWidget(clear_scope_btn)
        left_layout.addWidget(scope_group, 2)

        log_group = QGroupBox("智能车日志")
        log_layout = QVBoxLayout(log_group)
        self.car_log = QPlainTextEdit()
        self.car_log.setReadOnly(True)
        self.car_log.setMaximumBlockCount(800)
        self.car_log.setStyleSheet(
            "color: #d9f99d; background-color: rgba(8, 31, 52, 125); "
            "border: 1px solid rgba(190, 255, 150, 90); border-radius: 6px;"
        )
        log_layout.addWidget(self.car_log)
        left_layout.addWidget(log_group, 1)

        right_content = QWidget()
        right_content.setStyleSheet("background: transparent;")
        right_layout = QVBoxLayout(right_content)
        right_layout.setContentsMargins(0, 0, 0, 0)

        conn_group = QGroupBox("智能车连接模式")
        conn_group.setStyleSheet(
            "QGroupBox { background-color: rgba(7, 35, 64, 92); "
            "border: 1px solid rgba(125, 211, 252, 95); border-radius: 10px; "
            "margin-top: 10px; padding-top: 10px; } "
            "QGroupBox::title { color: #e0f2fe; font-weight: 700; left: 10px; padding: 0 4px; } "
            "QLabel { color: #e0f2fe; }"
        )
        conn_layout = QGridLayout(conn_group)
        self.car_conn_mode_combo = QComboBox()
        self.car_conn_mode_combo.addItems(["串口", "TCP", "UDP"])
        self.car_conn_mode_combo.setCurrentText("TCP")
        self.car_ip_edit = QComboBox()
        self.car_ip_edit.setEditable(True)
        self.car_port_edit = QLineEdit("8080")
        self.car_conn_status_edit = QLineEdit("串口模式：等待选择COM口")
        self.car_conn_status_edit.setReadOnly(True)
        self.car_conn_status_edit.setStyleSheet("color: #fff36d; font-weight: 700; background: rgba(0,0,0,70);")
        self.car_connect_btn = QPushButton("侦听")
        car_disconnect_btn = QPushButton("断开CAR")
        refresh_ip_btn = QPushButton("刷新IP")
        self.car_connect_btn.clicked.connect(self.connect_smartcar_link)
        car_disconnect_btn.clicked.connect(self.disconnect_smartcar_link)
        refresh_ip_btn.clicked.connect(self.refresh_local_wifi_ips)
        self.car_conn_mode_combo.currentTextChanged.connect(self.update_smartcar_conn_hint)
        conn_layout.addWidget(QLabel("模式"), 0, 0)
        conn_layout.addWidget(self.car_conn_mode_combo, 0, 1)
        conn_layout.addWidget(QLabel("IP"), 1, 0)
        conn_layout.addWidget(self.car_ip_edit, 1, 1)
        conn_layout.addWidget(QLabel("端口"), 2, 0)
        conn_layout.addWidget(self.car_port_edit, 2, 1)
        conn_layout.addWidget(self.car_connect_btn, 3, 0)
        conn_layout.addWidget(car_disconnect_btn, 3, 1)
        conn_layout.addWidget(refresh_ip_btn, 5, 0, 1, 2)
        conn_layout.addWidget(QLabel("状态"), 4, 0)
        conn_layout.addWidget(self.car_conn_status_edit, 4, 1)
        right_layout.addWidget(conn_group)

        pid_group = QGroupBox("智能车 PID 参数")
        pid_layout = QGridLayout(pid_group)
        self.car_param_edits = {}
        self.car_param_name_edits = {}
        self.car_param_range_edits = {}
        self.car_param_sliders = {}
        params = [
            ("speed_kp", "速度PID", "Kp", "1.00"),
            ("speed_ki", "速度PID", "Ki", "0.00"),
            ("speed_kd", "速度PID", "Kd", "0.00"),
            ("turn_kp", "转向PID", "Kp", "1.00"),
            ("turn_ki", "转向PID", "Ki", "0.00"),
            ("turn_kd", "转向PID", "Kd", "0.00"),
            ("gyro_kp", "陀螺仪PID", "Kp", "1.00"),
            ("gyro_ki", "陀螺仪PID", "Ki", "0.00"),
            ("gyro_kd", "陀螺仪PID", "Kd", "0.00"),
        ]
        current_group = None
        row = 0
        for key, group_name, label, default in params:
            if group_name != current_group:
                group_label = QLabel(group_name)
                group_label.setStyleSheet(
                    "color: #e0f2fe; font-size: 14px; font-weight: 900; "
                    "padding-top: 6px;"
                )
                pid_layout.addWidget(group_label, row, 0, 1, 3)
                row += 1
                current_group = group_name
            slider = QSlider(Qt.Horizontal)
            slider.setRange(0, 1000)
            slider.setValue(int(float(default) * 100))
            edit = QLineEdit(default)
            edit.setFixedWidth(70)
            edit.setStyleSheet("color: #fff36d; font-weight: 800; background: rgba(0,0,0,70);")
            range_edit = QLineEdit("10.00")
            range_edit.setFixedWidth(64)
            range_edit.setToolTip("滑条最大值/数量级，例如 1、10、100")
            range_edit.setStyleSheet("color: #a7f3d0; font-weight: 800; background: rgba(0,0,0,55);")
            slider.valueChanged.connect(lambda _value, k=key: self.update_smartcar_param_from_slider(k))
            range_edit.textChanged.connect(lambda _text, k=key: self.update_smartcar_param_from_slider(k))
            edit.textChanged.connect(lambda _text: self.update_smartcar_preview())
            slider.valueChanged.connect(lambda _value: self.update_smartcar_preview())
            self.car_param_edits[key] = edit
            self.car_param_range_edits[key] = range_edit
            self.car_param_sliders[key] = slider
            name_edit = QLineEdit(label)
            name_edit.setFixedWidth(58)
            name_edit.setStyleSheet("color: #e0f2fe; font-weight: 800; background: rgba(0,0,0,45);")
            self.car_param_name_edits[key] = name_edit
            pid_layout.addWidget(name_edit, row, 0)
            pid_layout.addWidget(slider, row, 1)
            pid_layout.addWidget(edit, row, 2)
            pid_layout.addWidget(range_edit, row, 3)
            row += 1
        send_pid_btn = QPushButton("发送PID参数")
        send_pid_btn.clicked.connect(self.send_smartcar_pid)
        pid_layout.addWidget(send_pid_btn, row, 0, 1, 4)
        pid_scroll = QScrollArea()
        pid_scroll.setWidgetResizable(True)
        pid_scroll.setMinimumHeight(150)
        pid_scroll.setMaximumHeight(250)
        pid_scroll.setFrameShape(QScrollArea.NoFrame)
        pid_scroll.setStyleSheet(
            "QScrollArea { background: transparent; border: none; } "
            "QScrollBar:vertical { background: rgba(255,255,255,40); width: 10px; border-radius: 5px; } "
            "QScrollBar::handle:vertical { background: rgba(14,165,233,170); border-radius: 5px; min-height: 24px; } "
            "QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical { height: 0px; } "
            "QScrollBar::add-page:vertical, QScrollBar::sub-page:vertical { background: transparent; }"
        )
        pid_scroll.setWidget(pid_group)
        right_layout.addWidget(pid_scroll)

        speed_group = QGroupBox("巡线速度")
        speed_layout = QHBoxLayout(speed_group)
        speed_layout.addWidget(QLabel("直道"))
        self.straight_speed_edit = QLineEdit("-220")
        self.straight_speed_edit.setFixedWidth(58)
        self.straight_speed_edit.setToolTip("前进方向为负，范围 -500 到 -10")
        speed_layout.addWidget(self.straight_speed_edit)
        speed_layout.addWidget(QLabel("弯道"))
        self.corner_speed_edit = QLineEdit("-180")
        self.corner_speed_edit.setFixedWidth(58)
        self.corner_speed_edit.setToolTip("前进方向为负，范围 -500 到 -10")
        speed_layout.addWidget(self.corner_speed_edit)
        apply_speed_btn = QPushButton("应用速度")
        apply_speed_btn.clicked.connect(self.send_track_speeds)
        speed_layout.addWidget(apply_speed_btn)
        right_layout.addWidget(speed_group)

        preview_group = QGroupBox("PID 指令预览")
        preview_layout = QVBoxLayout(preview_group)
        self.car_preview_edit = QLineEdit()
        self.car_preview_edit.setReadOnly(True)
        self.car_preview_edit.setStyleSheet("color: #fff36d; font-weight: 700; background: rgba(0,0,0,70);")
        preview_layout.addWidget(self.car_preview_edit)
        right_layout.addWidget(preview_group)

        raw_group = QGroupBox("自定义显示")
        raw_layout = QVBoxLayout(raw_group)
        raw_row = QHBoxLayout()
        self.car_raw_cmd_edit = QLineEdit("$CAR,MODE,DEBUG")
        raw_send_btn = QPushButton("发送到CAR")
        raw_send_btn.clicked.connect(self.send_smartcar_raw)
        self.car_record_btn = QPushButton("开始记录数据")
        self.car_record_btn.clicked.connect(self.toggle_smartcar_recording)
        raw_row.addWidget(self.car_raw_cmd_edit, 1)
        raw_row.addWidget(raw_send_btn)
        raw_row.addWidget(self.car_record_btn)
        raw_layout.addLayout(raw_row)
        right_layout.addWidget(raw_group)

        image_group = QGroupBox("图像显示")
        image_layout = QVBoxLayout(image_group)
        self.car_image_label.setMinimumSize(200, 160)
        self.car_image_label.setAlignment(Qt.AlignCenter)
        self.car_image_label.setScaledContents(False)
        self.car_image_label.setStyleSheet(
            "color: #eaffff; background-color: rgba(4, 22, 42, 115); "
            "border: 1px solid rgba(160, 230, 255, 90); border-radius: 8px;"
        )
        self.refresh_smartcar_image_placeholder()
        image_layout.addWidget(self.car_image_label, 1)
        image_info = QHBoxLayout()
        image_info.setSpacing(6)
        self.car_image_status_edit = QLineEdit("等待图像")
        self.car_image_size_edit = QLineEdit("-")
        self.car_image_fps_edit = QLineEdit("0 FPS")
        for edit in (self.car_image_status_edit, self.car_image_size_edit, self.car_image_fps_edit):
            edit.setReadOnly(True)
            edit.setMinimumHeight(28)
            edit.setStyleSheet(
                "color: #e8f7ff; font-weight: 800; background: rgba(7, 35, 57, 210); "
                "border: 1px solid rgba(81, 170, 205, 150); border-radius: 5px; padding: 2px 7px;"
            )
        status_label = QLabel("状态")
        size_label = QLabel("分辨率")
        fps_label = QLabel("帧率")
        for label in (status_label, size_label, fps_label):
            label.setStyleSheet("color: #b9e8f7; font-weight: 700;")
        image_info.addWidget(status_label)
        image_info.addWidget(self.car_image_status_edit)
        image_info.addWidget(size_label)
        image_info.addWidget(self.car_image_size_edit)
        image_info.addWidget(fps_label)
        image_info.addWidget(self.car_image_fps_edit)
        
        # 录屏按钮
        self.record_btn = QPushButton("开始录屏")
        self.record_btn.setCheckable(True)
        self.record_btn.clicked.connect(self.toggle_recording)
        self.record_btn.setStyleSheet(
            "QPushButton { background: rgba(200, 50, 50, 200); color: white; font-weight: bold; padding: 4px 12px; border-radius: 5px; }"
            "QPushButton:checked { background: rgba(50, 180, 50, 200); }"
        )
        image_info.addWidget(self.record_btn)

        start_car_btn = QPushButton("发车")
        start_car_btn.setStyleSheet("QPushButton { background: #27894f; color: white; font-weight: bold; padding: 4px 12px; }")
        start_car_btn.clicked.connect(self.send_car_start)
        stop_car_btn = QPushButton("停车")
        stop_car_btn.setStyleSheet("QPushButton { background: #b53b35; color: white; font-weight: bold; padding: 4px 12px; }")
        stop_car_btn.clicked.connect(self.send_car_stop)
        image_info.addWidget(start_car_btn)
        image_info.addWidget(stop_car_btn)
        
        save_image_btn = QPushButton("保存当前图像")
        save_image_btn.clicked.connect(self.save_current_car_image)
        calibrate_ipm_btn = QPushButton("保存当前帧并打表")
        calibrate_ipm_btn.setToolTip("保存当前 160×120 原始帧，并打开双正方形八点逆透视标定")
        calibrate_ipm_btn.clicked.connect(self.calibrate_current_car_image)
        zoom_image_btn = QPushButton("放大图像")
        zoom_image_btn.clicked.connect(self.open_car_image_inspector)
        edge_monitor_btn = QPushButton("边线监视")
        edge_monitor_btn.clicked.connect(self.open_car_edge_monitor)
        pid_tuning_btn = QPushButton("三环独立调参")
        pid_tuning_btn.clicked.connect(self.open_car_pid_tuning)
        image_info.addWidget(save_image_btn)
        image_info.addWidget(calibrate_ipm_btn)
        image_info.addWidget(zoom_image_btn)
        image_info.addWidget(edge_monitor_btn)
        image_info.addWidget(pid_tuning_btn)
        image_layout.addLayout(image_info)
        right_layout.addWidget(image_group, 1)

        # 右边整体放到滚动区
        right_scroll = QScrollArea()
        right_scroll.setWidgetResizable(True)
        right_scroll.setFrameShape(QScrollArea.NoFrame)
        right_scroll.setStyleSheet("background: transparent;")
        right_scroll.setStyleSheet(
            "QScrollArea { background: transparent; border: none; } "
            "QScrollBar:vertical { background: rgba(255,255,255,40); width: 10px; border-radius: 5px; } "
            "QScrollBar::handle:vertical { background: rgba(14,165,233,170); border-radius: 5px; min-height: 24px; } "
            "QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical { height: 0px; } "
            "QScrollBar::add-page:vertical, QScrollBar::sub-page:vertical { background: transparent; }"
        )
        right_scroll.setWidget(right_content)
        
        body.addWidget(left)
        body.addWidget(right_scroll)
        body.setStretchFactor(0, 1)  # 左栏
        body.setStretchFactor(1, 1)  # 右栏
        body.setSizes([600, 700])  # 初始左小右大
        layout.addWidget(body, 1)
        self.refresh_local_wifi_ips()
        self.update_smartcar_preview()
        return page

    def update_smartcar_preview(self):
        if not hasattr(self, "car_preview_edit"):
            return
        try:
            values = [float(self.car_param_edits[key].text().strip()) for key in (
                "speed_kp", "speed_ki", "speed_kd",
                "turn_kp", "turn_ki", "turn_kd",
                "gyro_kp", "gyro_ki", "gyro_kd"
            )]
        except ValueError:
            self.car_preview_edit.setText("$CARPID,ERR")
            return
        self.car_preview_edit.setText("$CARPID," + ",".join(f"{value:.3f}" for value in values))

    def update_smartcar_param_from_slider(self, key):
        if key not in self.car_param_sliders or key not in self.car_param_range_edits:
            return
        try:
            scale = float(self.car_param_range_edits[key].text().strip())
        except ValueError:
            return
        value = self.car_param_sliders[key].value() / 1000.0 * scale
        if key in self.car_param_edits:
            self.car_param_edits[key].setText(f"{value:.3f}")

    def update_smartcar_conn_hint(self):
        try:
            if not hasattr(self, "car_conn_status_edit"):
                return
            if hasattr(self, "car_tcp_listener") and self.car_tcp_listener:
                self.car_conn_status_edit.setText("TCP侦听中：正在搜寻目标WiFi")
                return
            mode = self.car_conn_mode_combo.currentText() if hasattr(self, "car_conn_mode_combo") else "TCP"
            if mode == "串口":
                port = self.port_combo.currentText().strip() if hasattr(self, "port_combo") else ""
                baud = self.baud_combo.currentText().strip() if hasattr(self, "baud_combo") else ""
                if hasattr(self, "gnss_worker") and self.gnss_worker and port:
                    self.car_conn_status_edit.setText(f"串口模式：{port} @ {baud}")
                elif port:
                    self.car_conn_status_edit.setText(f"串口模式：{port}")
                else:
                    self.car_conn_status_edit.setText("串口模式：等待选择COM口")
            elif mode == "TCP":
                self.car_conn_status_edit.setText("TCP Server：选择本机IP和本机端口后点击侦听")
            else:
                self.car_conn_status_edit.setText("UDP：填写目标IP/端口后点击侦听")
            self.update_smartcar_connect_button()
        except Exception as e:
            pass  # 防止闪退

    def get_smartcar_ip_text(self):
        if not hasattr(self, "car_ip_edit"):
            return ""
        if isinstance(self.car_ip_edit, QComboBox):
            text = self.car_ip_edit.currentText().strip()
            return text.split()[0].strip() if text else ""
        return self.car_ip_edit.text().strip()

    def refresh_local_wifi_ips(self):
        try:
            if not hasattr(self, "car_ip_edit") or not isinstance(self.car_ip_edit, QComboBox):
                return
            old_ip = self.get_smartcar_ip_text()
            self.car_ip_edit.blockSignals(True)
            self.car_ip_edit.clear()
            local_ips = get_local_ipv4_addresses()
            if local_ips:
                for ip, name in local_ips:
                    label = f"{ip}  {name}" if name else ip
                    self.car_ip_edit.addItem(label)
                if old_ip:
                    index = next((i for i in range(self.car_ip_edit.count())
                                  if self.car_ip_edit.itemText(i).startswith(old_ip)), -1)
                    if index >= 0:
                        self.car_ip_edit.setCurrentIndex(index)
            else:
                self.car_ip_edit.addItem("0.0.0.0")
            self.car_ip_edit.blockSignals(False)
            selected = self.get_smartcar_ip_text()
            if hasattr(self, "car_conn_status_edit"):
                self.car_conn_status_edit.setText(f"已检测本机IP：{selected}")
            self.update_smartcar_conn_hint()
        except Exception as e:
            pass  # 防止闪退

    def update_smartcar_connect_button(self, text=None):
        if not hasattr(self, "car_connect_btn") or self.car_connect_btn is None:
            return
        if text:
            self.car_connect_btn.setText(text)
            return
        mode = self.car_conn_mode_combo.currentText() if hasattr(self, "car_conn_mode_combo") else "串口"
        if mode == "TCP":
            if self.car_net_socket:
                self.car_connect_btn.setText("已连接")
            elif self.car_tcp_listener:
                self.car_connect_btn.setText("侦听中")
            else:
                self.car_connect_btn.setText("侦听")
        elif mode == "UDP":
            self.car_connect_btn.setText("侦听")
        else:
            self.car_connect_btn.setText("侦听")

    def disconnect_smartcar_link(self):
        if self.car_tcp_listener:
            try:
                self.car_tcp_listener.stop()
            except Exception:
                pass
        self.car_tcp_listener = None
        if self.car_net_receiver:
            try:
                self.car_net_receiver.stop()
            except Exception:
                pass
        self.car_net_receiver = None
        if self.car_net_socket:
            try:
                self.car_net_socket.close()
            except Exception:
                pass
        self.car_net_socket = None
        self.car_udp_target = None
        if hasattr(self, "car_conn_status_edit"):
            self.update_smartcar_conn_hint()
        self.update_smartcar_connect_button()

    def connect_smartcar_link(self):
        mode = self.car_conn_mode_combo.currentText()
        if mode == "串口":
            self.update_smartcar_conn_hint()
            return
        ip = self.get_smartcar_ip_text()
        try:
            port = int(self.car_port_edit.text().strip())
            if not ip or not (1 <= port <= 65535):
                raise ValueError
        except ValueError:
            self.car_conn_status_edit.setText("IP或端口错误")
            return
        self.disconnect_smartcar_link()
        try:
            if mode == "TCP":
                self.car_tcp_listener = SmartCarTcpListener(ip, port, self.queue_out)
                self.car_tcp_listener.start()
                self.car_conn_status_edit.setText(f"TCP Server侦听中：{ip}:{port}，等待WiFi模块连接")
                self.update_smartcar_connect_button("侦听中")
            else:
                sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
                sock.settimeout(0.2)
                self.car_net_socket = sock
                self.car_udp_target = (ip, port)
                try:
                    sock.bind(("", port))
                    self.car_net_receiver = SmartCarNetReceiver(mode, sock, self.queue_out)
                    self.car_net_receiver.start()
                    self.car_conn_status_edit.setText(f"UDP已侦听 {port}，目标 {ip}:{port}")
                except Exception:
                    self.car_conn_status_edit.setText(f"UDP目标 {ip}:{port}")
        except Exception as e:
            self.car_net_socket = None
            self.car_udp_target = None
            self.car_conn_status_edit.setText(f"{mode}连接失败：{e}")

    def send_car_bytes(self, data, label):
        mode = self.car_conn_mode_combo.currentText() if hasattr(self, "car_conn_mode_combo") else "串口"
        if mode == "串口":
            if not self.gnss_worker:
                self.car_log.appendPlainText(f"[发送失败] CAR串口未连接：{label}")
                return False
            try:
                self.gnss_worker.send(data)
                self.car_log.appendPlainText(f"[发送->CAR串口] {label}")
                self.send_log.appendPlainText(f"[智能车发送->CAR串口] {label}")
                return True
            except Exception as e:
                self.car_log.appendPlainText(f"[发送失败] {e}")
                return False

        if not self.car_net_socket:
            self.car_log.appendPlainText(f"[发送失败] {mode}未连接：{label}")
            return False
        try:
            if mode == "TCP":
                self.car_net_socket.sendall(data)
            else:
                self.car_net_socket.sendto(data, self.car_udp_target)
            self.car_log.appendPlainText(f"[发送->CAR {mode}] {label}")
            self.send_log.appendPlainText(f"[智能车发送->CAR {mode}] {label}")
            return True
        except Exception as e:
            self.car_log.appendPlainText(f"[发送失败] {e}")
            return False

    def send_to_gnss_from_car_page(self, text):
        data = (text + "\r\n").encode("ascii", errors="ignore")
        return self.send_car_bytes(data, text)

    def send_smartcar_pid(self):
        self.update_smartcar_preview()
        try:
            values = [float(self.car_param_edits[key].text().strip()) for key in (
                "speed_kp", "speed_ki", "speed_kd",
                "turn_kp", "turn_ki", "turn_kd",
                "gyro_kp", "gyro_ki", "gyro_kd"
            )]
        except ValueError:
            self.car_log.appendPlainText("[PID发送失败] 参数不是数字")
            return
        text = "$CARPID," + ",".join(f"{value:.3f}" for value in values)
        self.send_to_gnss_from_car_page(text)
        sent_count = 0
        for index, value in enumerate(values, start=1):
            frame = make_seekfree_debug_param_frame(index, value)
            if self.send_car_bytes(frame, f"逐飞PID CH{index}={value:.3f}"):
                sent_count += 1
        if hasattr(self, "car_log"):
            self.car_log.appendPlainText(f"[逐飞兼容] 已发送 {sent_count}/{len(values)} 个调参通道")

    def send_track_speeds(self):
        try:
            straight = int(self.straight_speed_edit.text().strip())
            corner = int(self.corner_speed_edit.text().strip())
        except ValueError:
            if hasattr(self, "car_log"):
                self.car_log.appendPlainText("[速度设置失败] 请输入整数，例如 -220、-180")
            return
        straight = max(-500, min(-10, straight))
        corner = max(-500, min(-10, corner))
        self.straight_speed_edit.setText(str(straight))
        self.corner_speed_edit.setText(str(corner))
        self.send_car_bytes(f"$TRACKSPD {straight},{corner}\r\n".encode("ascii"),
                            f"巡线速度 直道={straight} 弯道={corner}")

    def send_smartcar_raw(self):
        text = self.car_raw_cmd_edit.text().strip()
        if text:
            self.send_to_gnss_from_car_page(text)

    def clear_smartcar_scope(self):
        self.car_scope.clear()
        for edit in self.car_channel_edits:
            edit.setText("-")
        if hasattr(self, "car_log"):
            self.car_log.appendPlainText("[曲线] 已清空")

    def refresh_smartcar_image_placeholder(self):
        if not hasattr(self, "car_image_label"):
            return
        image_path = SMARTCAR_WAIT_IMAGE_PATH if SMARTCAR_WAIT_IMAGE_PATH.exists() else BACKGROUND_PATH
        if image_path.exists():
            pix = QPixmap(str(image_path))
            if not pix.isNull():
                self.last_car_image_pixmap = pix
                self.car_image_label.setPixmap(pix.scaled(
                    380,
                    260,
                    Qt.KeepAspectRatioByExpanding,
                    Qt.SmoothTransformation,
                ))
                return
        self.car_image_label.setText("图像显示区\n等待摄像头/视觉数据")

    def toggle_smartcar_recording(self):
        if getattr(self, "car_recording", False):
            self.stop_smartcar_recording()
        else:
            self.start_smartcar_recording()

    def start_smartcar_recording(self):
        self.car_recording = True
        self.car_record_chunks = []
        self.car_record_start_time = time.time()
        if hasattr(self, "car_record_btn") and self.car_record_btn:
            self.car_record_btn.setText("停止记录数据")
        if hasattr(self, "car_log"):
            self.car_log.appendPlainText("[数据记录] 已开始记录原始数据流")

    def record_smartcar_raw_bytes(self, channel, data):
        if not getattr(self, "car_recording", False):
            return
        if not data:
            return
        elapsed = time.time() - (self.car_record_start_time or time.time())
        self.car_record_chunks.append((elapsed, channel, bytes(data)))

    def stop_smartcar_recording(self):
        self.car_pid_tuning_dialog = None
        self.car_recording = False
        if hasattr(self, "car_record_btn") and self.car_record_btn:
            self.car_record_btn.setText("开始记录数据")

        save_dir = RUN_DIR / "recorded_data"
        save_dir.mkdir(parents=True, exist_ok=True)
        default_path = save_dir / f"smartcar_raw_{time.strftime('%Y%m%d_%H%M%S')}.txt"
        chunks = list(getattr(self, "car_record_chunks", []))
        self.car_record_chunks = []

        total_bytes = sum(len(data) for _elapsed, _channel, data in chunks)
        try:
            with open(default_path, "w", encoding="utf-8") as f:
                f.write("春之雪上位机 智能车原始数据记录\r\n")
                f.write(f"生成时间: {time.strftime('%Y-%m-%d %H:%M:%S')}\r\n")
                f.write(f"数据块数量: {len(chunks)}\r\n")
                f.write(f"总字节数: {total_bytes}\r\n")
                f.write("说明: HEX 是原始字节十六进制；ASCII 只显示可见字符，不可见字节用点号代替。\r\n")
                f.write("=" * 80 + "\r\n")
                for index, (elapsed, channel, data) in enumerate(chunks, start=1):
                    ascii_text = "".join(chr(b) if 32 <= b <= 126 else "." for b in data)
                    hex_text = data.hex(" ").upper()
                    f.write(f"\r\n[{index:05d}] t={elapsed:.3f}s channel={channel} len={len(data)}\r\n")
                    f.write(f"HEX: {hex_text}\r\n")
                    f.write(f"ASCII: {ascii_text}\r\n")
        except Exception as e:
            if hasattr(self, "car_log"):
                self.car_log.appendPlainText(f"[数据记录失败] {e}")
            return

        if hasattr(self, "car_log"):
            self.car_log.appendPlainText(f"[数据记录] 已保存 {total_bytes} 字节：{default_path}")
        if hasattr(self, "car_conn_status_edit"):
            self.car_conn_status_edit.setText(f"数据已保存：{default_path.name}")

    def toggle_recording(self, checked):
        import os
        if checked:
            # 开始录屏
            timestamp = time.strftime("%Y%m%d_%H%M%S")
            base_dir = os.path.dirname(os.path.abspath(__file__))
            self.video_path = os.path.join(base_dir, "recorded_data", f"recording_{timestamp}.mp4")
            os.makedirs(os.path.dirname(self.video_path), exist_ok=True)
            # 当前画面为 188x120 图像加 138px 左侧诊断栏，30 FPS XVID。
            self.video_path = self.video_path.replace('.mp4', '.avi')
            fourcc = cv2.VideoWriter_fourcc(*'XVID')
            self.video_writer = cv2.VideoWriter(self.video_path, fourcc, 30, (326, 120))
            self.recording = True
            self.record_btn.setText("停止录屏")
            print(f"开始录屏: {self.video_path}")
        else:
            # 停止录屏
            self.recording = False
            if self.video_writer:
                self.video_writer.release()
                self.video_writer = None
            self.record_btn.setText("开始录屏")
            print(f"录屏完成: {self.video_path}")

    def send_car_start(self):
        self.send_car_bytes(b"$GO\r\n", "上位机发车 $GO")

    def send_car_stop(self):
        self.send_car_bytes(b"$STOP\r\n", "上位机停车 $STOP")

    def save_current_car_image(self):
        if not hasattr(self, "car_image_label"):
            return
        raw_image = getattr(self, "last_car_raw_image", None)
        pixmap = QPixmap.fromImage(raw_image) if raw_image is not None and not raw_image.isNull() else self.last_car_image_pixmap
        if pixmap is None or pixmap.isNull():
            pixmap = self.car_image_label.pixmap()
        if pixmap is None or pixmap.isNull():
            pixmap = self.car_image_label.grab()
        if pixmap is None or pixmap.isNull():
            if hasattr(self, "car_log"):
                self.car_log.appendPlainText("[图像保存失败] 当前没有可保存的图像")
            return

        save_dir = RUN_DIR / "saved_images"
        save_dir.mkdir(parents=True, exist_ok=True)
        default_path = save_dir / f"smartcar_image_{time.strftime('%Y%m%d_%H%M%S')}.png"
        file_path, _ = QFileDialog.getSaveFileName(
            self,
            "保存当前图像",
            str(default_path),
            "PNG图像 (*.png);;JPG图像 (*.jpg);;BMP图像 (*.bmp)",
        )
        if not file_path:
            return
        ok = pixmap.save(file_path)
        if hasattr(self, "car_log"):
            if ok:
                self.car_log.appendPlainText(f"[图像已保存] {file_path}")
            else:
                self.car_log.appendPlainText(f"[图像保存失败] {file_path}")

    def calibrate_current_car_image(self):
        """保存当前无叠加原始帧，并交给四点 IPM 标定脚本。"""
        raw_image = getattr(self, "last_car_raw_image", None)
        if raw_image is None or raw_image.isNull():
            QMessageBox.warning(self, "逆透视标定", "当前没有收到可用于标定的原始图像。")
            return
        if raw_image.width() != 160 or raw_image.height() != 120:
            QMessageBox.warning(
                self,
                "逆透视标定",
                f"标定脚本要求 160×120 图像，当前为 {raw_image.width()}×{raw_image.height()}。",
            )
            return
        if not IPM_CALIBRATION_SCRIPT.is_file():
            QMessageBox.warning(self, "逆透视标定", f"找不到标定脚本：\n{IPM_CALIBRATION_SCRIPT}")
            return

        IPM_CALIBRATION_CAPTURE_DIR.mkdir(parents=True, exist_ok=True)
        image_path = IPM_CALIBRATION_CAPTURE_DIR / f"ipm_gray_{time.strftime('%Y%m%d_%H%M%S')}.png"
        if not raw_image.save(str(image_path), "PNG"):
            QMessageBox.warning(self, "逆透视标定", f"无法保存标定图像：\n{image_path}")
            return

        try:
            subprocess.Popen(
                [sys.executable, str(IPM_CALIBRATION_SCRIPT), "--image", str(image_path)],
                cwd=str(IPM_CALIBRATION_SCRIPT.parent),
            )
        except OSError as exc:
            QMessageBox.warning(self, "逆透视标定", f"无法启动标定程序：\n{exc}")
            return

        message = (
            f"已保存当前原始帧：\n{image_path}\n\n"
        "标定窗口已打开。先点击远端 45 cm × 45 cm 正方形四角，再点击近端正方形四角；"
        "确认紫/绿两框后按 Enter 生成 ipm.cpp/hpp。"
        )
        if hasattr(self, "car_log"):
            self.car_log.appendPlainText(f"[IPM 标定] 已保存并打开标定：{image_path}")
        QMessageBox.information(self, "逆透视标定", message)

    def open_car_image_inspector(self):
        if self.car_image_inspect_dialog is None:
            self.car_image_inspect_dialog = ImageInspectDialog(self)
        if self.last_car_image_qimage is not None and not self.last_car_image_qimage.isNull():
            self.car_image_inspect_dialog.set_image(self.last_car_image_qimage)
        self.car_image_inspect_dialog.show()
        self.car_image_inspect_dialog.raise_()
        self.car_image_inspect_dialog.activateWindow()

    def open_car_pid_tuning(self):
        if self.car_pid_tuning_dialog is None:
            self.car_pid_tuning_dialog = SmartCarPidTuningDialog(self)
        self.car_pid_tuning_dialog.show()
        self.car_pid_tuning_dialog.raise_()
        self.car_pid_tuning_dialog.activateWindow()

    def open_motor_control_panel(self):
        if self.motor_control_dialog is None:
            self.motor_control_dialog = MotorControlDialog(self)
        self.motor_control_dialog.show()
        self.motor_control_dialog.raise_()
        self.motor_control_dialog.activateWindow()

    def open_car_edge_monitor(self):
        if self.car_edge_monitor_dialog is None:
            self.car_edge_monitor_dialog = EdgeMonitorDialog(self)
        overlay = getattr(self, 'overlay_points', {})
        raw = getattr(self, 'last_car_raw_image', None)
        bird = getattr(self, 'last_car_bird_image', None)
        info = getattr(self, 'car_image_size', None)
        w = info[0] if info else 160
        h = info[1] if info else 120
        if raw is not None and not raw.isNull():
            self.car_edge_monitor_dialog.set_data(raw, overlay, w, h, bird)
        self.car_edge_monitor_dialog.show()
        self.car_edge_monitor_dialog.raise_()
        self.car_edge_monitor_dialog.activateWindow()

    def update_tuning_status(self):
        if not hasattr(self, "target_heading_edit"):
            return
        try:
            target_heading = float(self.target_heading_edit.text().strip())
        except ValueError:
            target_heading = 0.0
        current_heading = self.current_course if self.current_course is not None else 0.0
        angle_error = ((target_heading - current_heading + 540.0) % 360.0) - 180.0
        pid_output = (self.kp_slider.value() / 100.0) * angle_error
        if hasattr(self, "attitude_widget"):
            self.attitude_widget.set_values(
                self.current_course,
                target_heading,
                angle_error,
                pid_output,
            )
        if hasattr(self, "tuning_compass_widget"):
            self.tuning_compass_widget.set_heading(self.current_course)
        self.angle_error_edit.setText(f"{angle_error:.2f}°")
        self.pid_output_edit.setText(f"{pid_output:.2f}")
        if self.last_lat is None or self.last_lon is None:
            self.current_lat_tune_edit.setText("-")
            self.current_lon_tune_edit.setText("-")
        else:
            self.current_lat_tune_edit.setText(f"{self.last_lat:.8f}")
            self.current_lon_tune_edit.setText(f"{self.last_lon:.8f}")

        try:
            target_lat = float(self.target_lat_edit.text().strip())
            target_lon = float(self.target_lon_edit.text().strip())
            if self.last_lat is None or self.last_lon is None:
                raise ValueError
            distance = self.haversine_distance(self.last_lat, self.last_lon, target_lat, target_lon)
            self.route_distance_edit.setText(
                f"{distance / 1000.0:.3f} km" if distance >= 1000 else f"{distance:.1f} m"
            )
        except ValueError:
            self.route_distance_edit.setText("-")

    @staticmethod
    def haversine_distance(lat1, lon1, lat2, lon2):
        radius = 6371000.0
        phi1 = math.radians(lat1)
        phi2 = math.radians(lat2)
        d_phi = math.radians(lat2 - lat1)
        d_lam = math.radians(lon2 - lon1)
        a = math.sin(d_phi / 2) ** 2 + math.cos(phi1) * math.cos(phi2) * math.sin(d_lam / 2) ** 2
        return 2 * radius * math.atan2(math.sqrt(a), math.sqrt(1 - a))

    def update_nav_preview(self):
        try:
            steer_pwm = int(float(self.steer_pwm_edit.text().strip()))
            throttle_pwm = int(float(self.throttle_pwm_edit.text().strip()))
            enable = int(float(self.pwm_enable_edit.text().strip()))
        except ValueError:
            self.nav_preview_edit.setText("$PWM,SET,0,0,0*00")
            return
        body = f"PWM,SET,{steer_pwm},{throttle_pwm},{enable}"
        checksum = 0
        for ch in body:
            checksum ^= ord(ch)
        self.nav_preview_edit.setText(f"${body}*{checksum:02X}")

    def send_pwm_command(self):
        self.update_nav_preview()
        command = self.nav_preview_edit.text().strip()
        # PWM 指令和 32 端回传的 $PWMSTAT/$TX 都走 GNSS 无线串口。
        # 船控串口保留给普通手动发送，不参与当前 PWM 控制链路。
        if not self.gnss_worker:
            self.send_log.appendPlainText(f"[PWM发送失败->GNSS] GNSS串口未连接：{command}")
            return
        try:
            self.gnss_worker.send((command + "\r\n").encode("ascii"))
            self.send_log.appendPlainText(f"[PWM发送->GNSS] {command}")
        except Exception as e:
            self.send_log.appendPlainText(f"[PWM发送失败->GNSS] {e}")

    def open_tuning_page(self):
        self.page_stack.setCurrentIndex(1)  # 航模调参（二级页）

    def open_smartcar_page(self):
        self.page_stack.setCurrentIndex(2)  # 智能车

    def open_can_page(self):
        self.page_stack.setCurrentIndex(3)  # 电机调试

    def open_main_page(self):
        self.page_stack.setCurrentIndex(0)  # 航模首页（地图界面）

    def toggle_maximize(self):
        if self.isMaximized():
            self.showNormal()
        else:
            self.showMaximized()

    def mousePressEvent(self, event):
        # 右下角拉伸
        if event.button() == Qt.LeftButton:
            margin = 10
            if event.x() >= self.width() - margin and event.y() >= self.height() - margin:
                self._resize_pos = event.globalPos()
                self._resize_geom = self.geometry()
                event.accept()
                return
        super().mousePressEvent(event)

    def mouseMoveEvent(self, event):
        if self._resize_pos is not None:
            delta = event.globalPos() - self._resize_pos
            new_width = max(self.minimumWidth(), self._resize_geom.width() + delta.x())
            new_height = max(self.minimumHeight(), self._resize_geom.height() + delta.y())
            self.resize(new_width, new_height)
            event.accept()
            return
        super().mouseMoveEvent(event)

    def mouseReleaseEvent(self, event):
        self._resize_pos = None
        super().mouseReleaseEvent(event)

    def title_mouse_press(self, event):
        if event.button() == Qt.LeftButton:
            self._drag_pos = event.globalPos() - self.frameGeometry().topLeft()
            event.accept()

    def title_mouse_move(self, event):
        if self._drag_pos is not None and event.buttons() & Qt.LeftButton:
            if self.isMaximized():
                self.showNormal()
            self.move(event.globalPos() - self._drag_pos)
            event.accept()

    def title_mouse_release(self, event):
        self._drag_pos = None
        event.accept()

    def _add_readonly(self, layout, name, widget):
        box = QVBoxLayout()
        box.addWidget(QLabel(name))
        if isinstance(widget, QLineEdit):
            widget.setReadOnly(True)
        box.addWidget(widget)
        layout.addLayout(box)

    def refresh_ports(self):
        self.port_combo.clear()
        self.boat_port_combo.clear()
        if list_ports is None:
            self.status_label.setText("缺少 pyserial")
            return
        ports = [p.device for p in list_ports.comports()]
        self.port_combo.addItems(ports)
        self.boat_port_combo.addItems(ports)
        self.update_smartcar_conn_hint()

    def connect_serial(self):
        if serial is None:
            QMessageBox.critical(self, "缺少依赖", "请先安装 pyserial：pip install pyserial")
            return
        port = self.port_combo.currentText().strip()
        if not port:
            QMessageBox.warning(self, "提示", "先选择串口")
            return
        baud = int(self.baud_combo.currentText())
        self.disconnect_serial()
        self.gnss_worker = SerialWorker("GNSS", port, baud, self.queue_out)
        self.gnss_worker.start()
        self.status_label.setText(f"正在连接 {port} @ {baud}")
        self.update_smartcar_conn_hint()

    def disconnect_serial(self):
        if self.gnss_worker:
            self.gnss_worker.stop()
            self.gnss_worker = None
        self.update_smartcar_conn_hint()

    def connect_boat_serial(self):
        if serial is None:
            QMessageBox.critical(self, "缺少依赖", "请先安装 pyserial：pip install pyserial")
            return
        port = self.boat_port_combo.currentText().strip()
        if not port:
            QMessageBox.warning(self, "提示", "先选择船控串口")
            return
        self.disconnect_boat_serial()
        self.boat_worker = SerialWorker("船控", port, int(self.boat_baud_combo.currentText()), self.queue_out)
        self.boat_worker.start()

    def disconnect_boat_serial(self):
        if self.boat_worker:
            self.boat_worker.stop()
            self.boat_worker = None

    def send_serial_data(self):
        text = self.send_edit.text()
        if not text:
            return
        worker = self.gnss_worker if self.send_target.currentIndex() == 0 else self.boat_worker
        target = self.send_target.currentText()
        try:
            worker.send((text + "\r\n").encode("utf-8"))
            self.send_log.appendPlainText(f"[发送->{target}] {text}")
            self.send_edit.clear()
        except Exception as e:
            self.send_log.appendPlainText(f"[发送失败->{target}] {e}")

    def auto_send_toggled(self, enabled):
        if enabled:
            self.auto_send_timer.start()
        else:
            self.auto_send_timer.stop()

    def auto_send_tick(self):
        if self.last_lat is not None and self.last_lon is not None:
            self.send_auto_position(f"GPS,{self.last_lat:.6f},{self.last_lon:.6f}")
        else:
            self.send_auto_position("FALL")

    def undo_map_action(self):
        self.map_view.page().runJavaScript("undoMap();")

    def clear_screen(self):
        self.log.clear()
        self.send_log.clear()
        self.raw_edit.setText("-")
        self.map_view.page().runJavaScript("clearMap();")
        self.lat_edit.setText("-")
        self.lon_edit.setText("-")

    def add_coordinate_marker(self):
        try:
            lat = float(self.mark_lat_edit.text().strip())
            lon = float(self.mark_lon_edit.text().strip())
            if not (-90 <= lat <= 90 and -180 <= lon <= 180):
                raise ValueError
        except ValueError:
            QMessageBox.warning(self, "坐标错误", "请输入有效的十进制度纬度和经度")
            return
        self.map_view.page().runJavaScript(f"addManualPoint({lat:.8f}, {lon:.8f});")
        self.append_log(f"[手动标点] LAT {lat:.6f}, LON {lon:.6f}")

    def set_manual_mark_mode(self, enabled):
        enabled_js = str(bool(enabled)).lower()
        self.map_view.page().runJavaScript(
            f"if (typeof setManualMarkMode === 'function') {{ setManualMarkMode({enabled_js}); }}"
        )

    def open_map_config(self):
        dialog = AmapConfigDialog(self, self.config)
        if dialog.exec_() == QDialog.Accepted:
            self.config = dialog.get_config()
            save_config(self.config)
            self.reload_map()

    def reload_map(self):
        self.map_view.setHtml(make_map_html(self.config.get("amap_key", ""), self.config.get("security_js_code", "")))

    def on_map_loaded(self, ok):
        if ok:
            self.set_manual_mark_mode(self.manual_mark_mode.isChecked())

    def append_log(self, text):
        try:
            if hasattr(self, 'car_log') and self.car_log is not None:
                self.car_log.appendPlainText(text)
        except Exception:
            pass

    def update_map_point(self, lat, lon, source):
        self.last_lat = lat
        self.last_lon = lon
        js = f"setGpsPoint({lat:.8f}, {lon:.8f}, {json.dumps(source, ensure_ascii=False)});"
        self.map_view.page().runJavaScript(f"setGpsPoint({lat:.8f}, {lon:.8f}, {json.dumps(source)});")
        self.send_auto_position(f"GPS,{lat:.6f},{lon:.6f}")

    def send_auto_position(self, message):
        if self.auto_gps_send.isChecked() and self.gnss_worker:
            try:
                self.gnss_worker.send((message + "\r\n").encode("ascii"))
                self.send_log.appendPlainText(f"[自动发送->GNSS] {message}")
            except Exception as e:
                self.send_log.appendPlainText(f"[自动发送失败->GNSS] {e}")

    def poll_queue(self):
        try:
            while True:
                kind, channel, payload = self.queue_out.get_nowait()
                if kind == "status":
                    if channel == "GNSS" and hasattr(self, 'status_label'):
                        self.status_label.setText(payload)
                    self.append_log(f"[{channel}状态] {payload}")
                    if channel == "CAR":
                        if hasattr(self, "car_conn_status_edit"):
                            self.car_conn_status_edit.setText(payload)
                        self.update_smartcar_connect_button()
                elif kind == "error":
                    if channel == "GNSS" and hasattr(self, 'status_label'):
                        self.status_label.setText(payload)
                    self.append_log(f"[{channel}错误] {payload}")
                    if channel == "CAR" and hasattr(self, "car_conn_status_edit"):
                        self.car_conn_status_edit.setText(payload)
                elif kind == "line":
                    # 识别车端 $CORNERS 文本角点行
                    if payload and isinstance(payload, str) and payload.startswith("$CORNERS"):
                        try:
                            body = payload.split("$CORNERS",1)[1].strip().rstrip("\r\n")
                            nums = [int(v) for v in body.split(",")]
                            if len(nums) == 8:
                                self.corner_points = {
                                    "NL":(nums[0],nums[1]), "NR":(nums[2],nums[3]),
                                    "FL":(nums[4],nums[5]), "FR":(nums[6],nums[7])}
                        except Exception:
                            pass
                    elif payload.startswith("$DBG"):
                        try:
                            parts = payload.split()
                            self.car_fps = int(parts[1])
                            self.car_error = int(parts[2])
                            # 第 3 段为大津法阈值（板端 $DBG fps th）
                            if len(parts) >= 3:
                                self.car_threshold = int(parts[2])
                            else:
                                self.car_threshold = -1
                        except Exception:
                            pass
                    elif payload.startswith("$START"):
                        # 板端起点坐标帧：$START lx ly rx ry blx bly brx bry（未找到为 -1）
                        try:
                            parts = payload.split()
                            self.car_lstart = (int(parts[1]), int(parts[2]))
                            self.car_rstart = (int(parts[3]), int(parts[4]))
                            if len(parts) >= 9:
                                self.car_bird_lstart = (int(parts[5]), int(parts[6]))
                                self.car_bird_rstart = (int(parts[7]), int(parts[8]))
                        except Exception:
                            pass
                    elif payload.startswith("$FSTART"):
                        # 板端远端起点帧：$FSTART flx fly frx fry fblx fbly fbrx fbry（未找到为 -1）
                        try:
                            parts = payload.split()
                            self.car_far_lstart = (int(parts[1]), int(parts[2]))
                            self.car_far_rstart = (int(parts[3]), int(parts[4]))
                            if len(parts) >= 9:
                                self.car_far_bird_lstart = (int(parts[5]), int(parts[6]))
                                self.car_far_bird_rstart = (int(parts[7]), int(parts[8]))
                        except Exception:
                            pass
                    elif payload.startswith("$FCNT"):
                        # $FCNT fln frn rln rrn mn
                        # fln/frn=远端有效点数；rln/rrn=重采样后近左/近右；mn=重采样后中线
                        try:
                            parts = payload.split()
                            self.car_far_counts = (int(parts[1]), int(parts[2]))
                            self.car_resampled_counts = (
                                int(parts[3]) if len(parts) > 3 else -1,
                                int(parts[4]) if len(parts) > 4 else -1,
                                int(parts[5]) if len(parts) > 5 else -1,
                            )
                        except Exception:
                            pass
                    elif payload.startswith("$LOSS"):
                        # 边线丢线统计帧：$LOSS lv ls L0s L0e L0len ... R0s R0e R0len ...
                        # 每线后跟最多 6 段，每段 3 个数(起始行 结束行 长度)，不足用 -1 补齐
                        try:
                            parts = [int(v) for v in payload.split()[1:]]
                            lv, ls = parts[0], parts[1]
                            lsegs = [tuple(parts[2 + i*3: 5 + i*3]) for i in range(6)
                                     if parts[2 + i*3] >= 0]
                            off = 2 + 6 * 3
                            rv, rs = parts[off], parts[off + 1]
                            rsegs = [tuple(parts[off + 2 + i*3: off + 5 + i*3]) for i in range(6)
                                     if parts[off + 2 + i*3] >= 0]
                            self.car_loss = (lv, ls, lsegs, rv, rs, rsegs)
                        except Exception:
                            pass
                    elif payload.startswith("$TRACK"):
                        try:
                            parts = payload.split()
                            self.car_track_debug = tuple(int(v) for v in parts[1:8])
                        except Exception:
                            pass
                    elif payload.startswith("$CROSS"):
                        try:
                            body = payload.split("$CROSS", 1)[1].strip().rstrip("\r\n")
                            values = tuple(int(v) for v in body.split(","))
                            if len(values) in (11, 13):
                                self.car_cross_debug = values
                        except Exception:
                            pass
                    elif payload.startswith("$SPD"):
                        try:
                            body = payload.split("$SPD", 1)[1].strip().rstrip("\r\n")
                            values = tuple(int(v) for v in body.split(","))
                            if len(values) == 3:
                                self.car_speed_debug = values
                        except Exception:
                            pass
                    elif payload.startswith("$TMODE"):
                        try:
                            mode = int(payload.split()[1])
                            if mode in (0, 1, 2):
                                self.car_track_mode = mode
                        except Exception:
                            pass
                    # 过滤二进制乱码：可打印字符比例太低就不显示到日志
                    if payload:
                        printable = sum(1 for c in payload if 32 <= ord(c) < 127 or c in '\r\n\t')
                        if len(payload) > 0 and printable / len(payload) > 0.85:
                            self.append_log(f"[{channel}] {payload}")
                            if hasattr(self, "car_raw_edit"):
                                self.car_raw_edit.setText(payload)
                    self.handle_smartcar_line(channel, payload)
                    if channel == "GNSS":
                        if hasattr(self, 'raw_edit'):
                            self.raw_edit.setText(payload)
                        self.handle_parsed(parse_nmea(payload))
                    elif channel == "船控" and payload.strip().startswith("$"):
                        self.handle_parsed(parse_nmea(payload))
                elif kind == "smartcar_values":
                    values = payload
                    if hasattr(self, "car_raw_edit"):
                        self.car_raw_edit.setText(
                            "逐飞示波器: " + ", ".join(f"{value:.3f}" for value in values[:6])
                        )
                    self.handle_smartcar_values(channel, values, source="逐飞示波器")
                elif kind == "smartcar_image":
                    # 图线配对：上一拍暂存的图，配上这一周期攒齐的边线一起画，
                    # 避免图已更新、边线还停在上一拍(车端先发图后发线)。
                    if getattr(self, "_hold_image", None) is not None:
                        self.handle_smartcar_image(channel, self._hold_image,
                                                   overlay=getattr(self, "_hold_overlay", {}))
                    self._hold_image = payload
                    self._hold_overlay = {}
                elif kind == "boundary":
                    self._hold_overlay[payload.get("color")] = payload.get("points", [])
                    # 同步到持久 overlay：配对机制清空 _hold_overlay 时弹窗/主图仍有最新边线
                    self.overlay_points[payload.get("color")] = payload.get("points", [])
                elif kind == "car_listen":
                    self.handle_smartcar_listen_event(channel, payload)
                elif kind == "raw_bytes":
                    self.record_smartcar_raw_bytes(channel, payload)
                elif kind == "can_status":
                    if self.can_status_edit is not None:
                        self.can_status_edit.setText(payload)
                    if self.can_log is not None:
                        self.can_log.appendPlainText(f"[状态] {payload}")
                elif kind == "can_rx":
                    self.handle_can_rx(payload)
        except queue.Empty:
            pass
        except Exception as e:
            # 主界面已删，忽略所有主界面控件相关错误，防止闪退
            pass

    def handle_can_rx(self, payload):
        """解析并显示收到的 CAN 报文，同时更新实时数值和波形。payload = (frame_id, data_bytes[, meta])"""
        if self.can_log is None:
            return
        # 兼容旧格式（2元组）和新格式（3元组带 meta）
        if len(payload) == 3:
            frame_id, data, meta = payload
        else:
            frame_id, data = payload
            meta = {}
        is_error = bool(meta.get("is_error_frame", False))
        is_remote = bool(meta.get("is_remote_frame", False))

        node_id, cmd = can_parse_frame_id(frame_id)
        cmd_name = CAN_CMD_NAME.get(cmd, f"CMD_{cmd}")

        # 错误帧/远程帧：直接原样打印，不做命令解析
        if is_error:
            self.can_log.appendPlainText(
                f"[RX-ERROR] 错误帧 (总线检测到错误，通常由接线/波特率/终端电阻引起)"
            )
            return
        if is_remote:
            self.can_log.appendPlainText(
                f"[RX-RTR] ID=0x{frame_id:03X} 远程帧(请求发送)"
            )
            return

        # 维护电机状态字典（用于攒齐一帧波形数据）
        if not hasattr(self, "_motor_state"):
            self._motor_state = {}

        # 尝试按命令类型解码数值
        decoded = ""
        try:
            if cmd in (CAN_CMD["GET_TORQUE"], CAN_CMD["GET_VELOCITY"],
                       CAN_CMD["GET_POSITION"], CAN_CMD["GET_I_Q"],
                       CAN_CMD["GET_VBUS"], CAN_CMD["GET_IBUS"],
                       CAN_CMD["GET_POWER"]) and len(data) >= 4:
                value = can_unpack_float(data)
                decoded = f" = {value:.4f}"
                self._update_motor_value(cmd, value)
            elif cmd in (CAN_CMD["HEARTBEAT"],) and len(data) > 0:
                # 心跳帧：按 ASCII 解码成文本显示
                text = "".join(chr(b) if 32 <= b < 127 else "." for b in data)
                decoded = f" 文本=\"{text}\""
            elif cmd in (CAN_CMD["GET_STATUSWORD"],) and len(data) >= 8:
                status = can_unpack_uint32(data, 0)
                errors = can_unpack_uint32(data, 4)
                decoded = f" status={status} errors={errors}"
                self._update_motor_value(cmd, float(status))
                self._motor_state["errors"] = errors
            elif cmd in (CAN_CMD["GET_FW_VERSION"],) and len(data) >= 8:
                major = can_unpack_int32(data, 0)
                minor = can_unpack_int32(data, 4)
                decoded = f" v{major}.{minor}"
            elif cmd in (CAN_CMD["MOTOR_ENABLE"], CAN_CMD["MOTOR_DISABLE"],
                         CAN_CMD["CALIB_START"], CAN_CMD["CALIB_ABORT"],
                         CAN_CMD["ANTICOGGING_START"], CAN_CMD["ANTICOGGING_ABORT"],
                         CAN_CMD["SET_HOME"], CAN_CMD["ERROR_RESET"],
                         CAN_CMD["SAVE_ALL_CONFIG"], CAN_CMD["RESET_ALL_CONFIG"]) and len(data) >= 4:
                ret = can_unpack_int32(data)
                decoded = f" ret={ret}"
        except Exception:
            decoded = ""

        hex_data = " ".join(f"{b:02X}" for b in data) if data else "-"
        line = (f"[RX] ID=0x{frame_id:03X} node={node_id} {cmd_name} DLC={len(data)} "
                f"DATA={hex_data}{decoded}")
        # 精简日志模式：隐藏轮询查询类(GET_*)回帧（屏幕不刷屏），但若开启记录则仍写入文件
        quiet = bool(getattr(self, "can_quiet_check", None) and self.can_quiet_check.isChecked())
        if quiet and cmd in (CAN_CMD["GET_TORQUE"], CAN_CMD["GET_VELOCITY"],
                             CAN_CMD["GET_POSITION"], CAN_CMD["GET_I_Q"],
                             CAN_CMD["GET_VBUS"], CAN_CMD["GET_IBUS"],
                             CAN_CMD["GET_POWER"], CAN_CMD["GET_STATUSWORD"]):
            self._write_log_line(line)
            return
        self.can_log.appendPlainText(line)
        self._write_log_line(line)

    def _update_motor_value(self, cmd, value):
        """更新单个电机状态量，并在攒齐后喂给波形。"""
        # 命令 -> (波形通道索引, 数值编辑框 key)
        cmd_map = {
            CAN_CMD["GET_VELOCITY"]: (0, "vel"),
            CAN_CMD["GET_POSITION"]: (1, "pos"),
            CAN_CMD["GET_TORQUE"]: (2, "torque"),
            CAN_CMD["GET_I_Q"]: (3, "iq"),
            CAN_CMD["GET_VBUS"]: (4, "vbus"),
            CAN_CMD["GET_IBUS"]: (5, "ibus"),
            CAN_CMD["GET_POWER"]: (6, "power"),
            CAN_CMD["GET_STATUSWORD"]: (7, "state"),
        }
        if cmd not in cmd_map:
            return
        channel_index, edit_key = cmd_map[cmd]
        self._motor_state[channel_index] = value

        # 更新数值显示框
        if hasattr(self, "motor_value_edits") and edit_key in self.motor_value_edits:
            if edit_key == "state":
                # 状态码显示为状态名
                self.motor_value_edits[edit_key].setText(self._motor_state_name(int(value)))
            else:
                self.motor_value_edits[edit_key].setText(f"{value:.4f}")

        # 攒齐 8 个通道后喂给波形
        if hasattr(self, "motor_scope") and self.motor_scope is not None:
            if len(self._motor_state) >= 8:
                sample = [self._motor_state.get(i, 0.0) for i in range(8)]
                self.motor_scope.add_sample(sample)

    @staticmethod
    def _motor_state_name(status):
        """把 status_code 转成可读状态名。"""
        # status_code 的低位是 FSM 状态：1=IDLE 2=RUN 3=CALIBRATION 4=ANTICOGGING
        # 但固件 GET_STATUSWORD 返回的是 statusword.status.status_code
        names = {1: "IDLE", 2: "RUN", 3: "CALIB", 4: "ANTICOG"}
        # 也可能返回位掩码形式
        if status in names:
            return names[status]
        # 位掩码形式：bit0=switched_on, bit1=target_reached, bit2=current_limit
        flags = []
        if status & 0x01:
            flags.append("ON")
        if status & 0x02:
            flags.append("TGT")
        if status & 0x04:
            flags.append("CLIM")
        if flags:
            return "+".join(flags)
        return str(status)

    def handle_smartcar_listen_event(self, event, payload):
        if event == "status":
            if hasattr(self, "car_conn_status_edit"):
                self.car_conn_status_edit.setText(payload)
            self.update_smartcar_connect_button("侦听中")
        elif event == "retry":
            if hasattr(self, "car_conn_status_edit"):
                self.car_conn_status_edit.setText(payload)
            self.car_tcp_listener = None
            self.update_smartcar_connect_button("侦听")
        elif event == "connected":
            if isinstance(payload, tuple):
                sock, addr = payload
            else:
                sock, addr = payload, None
            if self.car_net_socket:
                try:
                    self.car_net_socket.close()
                except Exception:
                    pass
            self.car_net_socket = sock
            self.car_tcp_listener = None
            self.car_net_receiver = SmartCarNetReceiver("TCP", sock, self.queue_out)
            self.car_net_receiver.start()
            ip = self.get_smartcar_ip_text() if hasattr(self, "car_ip_edit") else ""
            port = self.car_port_edit.text().strip() if hasattr(self, "car_port_edit") else ""
            peer_text = f"{addr[0]}:{addr[1]}" if addr else f"{ip}:{port}"
            if hasattr(self, "car_conn_status_edit"):
                self.car_conn_status_edit.setText(f"已连接 {peer_text}")
            self.update_smartcar_connect_button("已连接")
            if hasattr(self, "car_log"):
                self.car_log.appendPlainText(f"[TCP Server] WiFi模块已连接 {peer_text}")
        elif event == "stopped":
            if self.car_net_socket:
                self.update_smartcar_connect_button("已连接")
                return
            if self.car_tcp_listener:
                self.car_tcp_listener = None
            if hasattr(self, "car_conn_status_edit"):
                self.car_conn_status_edit.setText(payload)
            self.update_smartcar_connect_button()

    def handle_smartcar_line(self, channel, payload):
        values = parse_smartcar_values(payload)
        if not values:
            return
        self.handle_smartcar_values(channel, values, source="文本")

    def handle_smartcar_values(self, channel, values, source=""):
        self.car_scope.add_sample(values)
        for index, value in enumerate(values[:len(self.car_channel_edits)]):
            self.car_channel_edits[index].setText(f"{value:.3f}")
        if hasattr(self, "car_log"):
            prefix = f"[{channel}/{source}]" if source else f"[{channel}]"
            self.car_log.appendPlainText(
                prefix + " " + ", ".join(f"CH{i + 1}={value:.3f}" for i, value in enumerate(values[:6]))
            )

    def handle_smartcar_image(self, channel, image_info, overlay=None):
        if not hasattr(self, "car_image_label"):
            return
        width = int(image_info.get("width", 0))
        height = int(image_info.get("height", 0))
        camera_type = int(image_info.get("camera_type", 0))
        data = bytes(image_info.get("data", b""))
        if width <= 0 or height <= 0 or not data:
            return

        image = None
        # 鸟瞰二值图通道（LS2K0300 net_send_bird，camera_type=2）：单独存图，不覆盖主图
        if camera_type in (0x02, 2) and len(data) >= (width * height) // 8:
            needed = (width * height + 7) // 8
            raw = np.frombuffer(data[:needed], dtype=np.uint8)
            bits = np.unpackbits(raw)[:width * height].reshape(height, width)
            gray = (bits * 255).astype(np.uint8)
            self.last_car_bird_image = QImage(gray.data, width, height, width, QImage.Format_Grayscale8).copy()
            # 若综合调参弹窗开着，只推送鸟瞰图（其它块用各自最新缓存）
            if getattr(self, 'car_edge_monitor_dialog', None) is not None and self.car_edge_monitor_dialog.isVisible():
                # 合并两个缓存源：主图配对 overlay + 逐条累积 overlay，缺啥补啥，防边线闪
                full = dict(getattr(self, '_last_full_overlay', {}))
                full.update(getattr(self, 'overlay_points', {}))
                self.car_edge_monitor_dialog.set_data(
                    getattr(self, 'last_car_raw_image', None),
                    full,
                    width, height,
                    getattr(self, 'last_car_bird_image', None))
            return
        if camera_type == 0x03 and len(data) >= width * height * 2:
            image = QImage(width, height, QImage.Format_RGB888)
            idx = 0
            for y in range(height):
                for x in range(width):
                    value = data[idx] | (data[idx + 1] << 8)
                    idx += 2
                    r = ((value >> 11) & 0x1F) << 3
                    g = ((value >> 5) & 0x3F) << 2
                    b = (value & 0x1F) << 3
                    image.setPixel(x, y, QColor(r, g, b).rgb())
        elif camera_type == 0x01 and len(data) >= (width * height) // 8:
            # 二值化图：1bit/像素，紧密排列(MSB在前)，每行188像素=23.5字节，不能按整字节行跳
            needed = (width * height + 7) // 8
            raw = np.frombuffer(data[:needed], dtype=np.uint8)
            bits = np.unpackbits(raw)[:width * height].reshape(height, width)
            gray = (bits * 255).astype(np.uint8)
            image = QImage(gray.data, width, height, width, QImage.Format_Grayscale8).copy()
        else:
            if len(data) < width * height:
                return
            image = QImage(data, width, height, width, QImage.Format_Grayscale8).copy()

        if image is None or image.isNull():
            return

        # 崩溃定位插桩：每 30 帧打印一次当前处理阶段
        self._dbg_cnt = getattr(self, "_dbg_cnt", 0) + 1
        if self._dbg_cnt % 30 == 1:
            print(f"[DBG-img] {self._dbg_cnt} phase=decoded cam={camera_type} {width}x{height}")

        # Keep the received frame separate so saved images can omit all visual overlays.
        self.last_car_raw_image = image.copy()
        self.car_image_size = (width, height)
        
        # 叠加显示逐飞 boundary：左线红/右线蓝/中线绿/前瞻黄/近角紫/远角青
        # 必须先转RGB格式，否则在灰度图上画彩色会被压成灰阶
        overlay_src = overlay if overlay is not None else getattr(self, 'overlay_points', {})
        # 合并而非替换：本周期缺的线（边界帧偶发解析失败）沿用上一周期，
        # 避免边线一帧消失一帧出现造成"一闪一闪"
        prev_overlay = getattr(self, '_last_full_overlay', {})
        merged_overlay = dict(prev_overlay)
        if overlay_src:
            merged_overlay.update(overlay_src)
        self._last_full_overlay = merged_overlay
        overlay_src = merged_overlay
        if self._dbg_cnt % 30 == 1:
            print(f"[DBG-img] {self._dbg_cnt} phase=canvas_pre")
        image = image.convertToFormat(QImage.Format_RGB32)
        if self._dbg_cnt % 30 == 1:
            print(f"[DBG-img] {self._dbg_cnt} phase=after_convert")
        info_w = 138
        canvas = QImage(width + info_w, height, QImage.Format_RGB32)
        canvas.fill(QColor(5, 16, 28))
        canvas_painter = QPainter(canvas)
        canvas_painter.drawImage(info_w, 0, image)
        canvas_painter.end()
        if self._dbg_cnt % 30 == 1:
            print(f"[DBG-img] {self._dbg_cnt} phase=after_canvas_draw ov_keys={list(overlay_src.keys())}")
        image = canvas
        width += info_w
        painter = QPainter(image)
        painter.setRenderHint(QPainter.Antialiasing)
        painter.translate(info_w, 0)
        if self._dbg_cnt % 30 == 1:
            print(f"[DBG-img] {self._dbg_cnt} phase=painter_ready")

        def _rgb565(c565):
            return QColor(((c565 >> 11) & 0x1F) << 3,
                          ((c565 >> 5) & 0x3F) << 2,
                          (c565 & 0x1F) << 3)

        # 车端边线/中线/前瞻点坐标系相对发送的image_binary左边偏移16px(车端屏用另一张对齐图)
        BND_OFFSET_X = 0  # LS2K0300 工程无信息栏，偏移为0
        # 0xFFE0 黄=左原始边线 / 0xFDC0 橙黄=右原始边线（板端 net_send_edges_raw 发送），都画虚线
        DASH_COLORS = {0xFFE0, 0xFDC0}
        for color565, pts in overlay_src.items():
            if not pts:
                continue
            col = _rgb565(color565)
            valid = [(x + BND_OFFSET_X, y) for (x, y) in pts
                     if 0 <= x < width and 0 <= y < height]
            if self._dbg_cnt == 1:
                print(f"[DBG-img]   ov color={hex(color565)} raw_pts={len(pts)} valid={len(valid)}")
            if not valid:
                continue
            # 原始近端轨迹（黄/橙）仅显示采样点，断线时不在上位机跨段补画虚线。
            # 其余边线/中线按接收顺序连成实线。
            if len(valid) >= 2 and color565 not in DASH_COLORS:
                painter.setPen(QPen(col, 1, Qt.SolidLine))
                for i in range(1, len(valid)):
                    painter.drawLine(int(valid[i-1][0]), int(valid[i-1][1]),
                                     int(valid[i][0]), int(valid[i][1]))
            # 每个点画实心圆；单点(前瞻/角点)画大一些
            painter.setPen(QPen(col, 1))
            painter.setBrush(col)
            r = 3 if len(valid) == 1 else 1
            for (x, y) in valid:
                painter.drawEllipse(QPoint(int(x), int(y)), r, r)

        # $CORNERS 角点十字：近端紫(NL/NR)，远端青(FL/FR)
        for cname, ccolor in (("NL", QColor(255,0,255)), ("NR", QColor(255,0,255)),
                              ("FL", QColor(0,255,255)), ("FR", QColor(0,255,255))):
            pt = getattr(self, "corner_points", {}).get(cname)
            if not pt:
                continue
            cx = int(pt[0]) + BND_OFFSET_X
            cy = int(pt[1])
            if 0 <= cx < width and 0 <= cy < height:
                painter.setPen(QPen(ccolor, 2))
                painter.drawLine(cx - 5, cy, cx + 5, cy)
                painter.drawLine(cx, cy - 5, cx, cy + 5)

        painter.translate(-info_w, 0)
        painter.fillRect(0, 0, info_w, height, QColor(5, 16, 28))
        painter.setPen(QPen(QColor(255, 255, 0), 1))
        font = painter.font()
        font.setPointSize(7)
        painter.setFont(font)
        painter.drawText(5, 10, f"帧:{getattr(self, 'car_fps', 0)} 误:{getattr(self, 'car_error', 0)}")
        speed_dbg = getattr(self, "car_speed_debug", None)
        if speed_dbg and len(speed_dbg) == 3:
            enc_l, enc_r, speed_mmps = speed_dbg
            painter.drawText(5, 20, f"编码 L/R:{enc_l}/{enc_r}")
            painter.drawText(5, 30, f"平均速:{speed_mmps / 1000.0:.3f}m/s")
        track_dbg = getattr(self, "car_track_debug", None)
        if track_dbg and len(track_dbg) == 7:
            sy, entry_l, entry_r, raw_l, raw_r, touch_l, touch_r = track_dbg
            painter.drawText(5, 40, f"起始行: {sy}")
            painter.drawText(5, 50, f"入口: {entry_l}/{entry_r}")
            painter.drawText(5, 60, f"边线: {raw_l}/{raw_r}")
            painter.drawText(5, 70, f"触界: {touch_l}{touch_r}")

        cross_dbg = getattr(self, "car_cross_debug", None)
        if cross_dbg and len(cross_dbg) in (11, 13):
            state, confirm, near_pair, geometry, touch_l, touch_r, nl_x, nl_y, nr_x, nr_y, phase_mm = cross_dbg[:11]
            exit_ok, exit_frames = cross_dbg[11:13] if len(cross_dbg) == 13 else (0, 0)
            span = nr_x - nl_x if nl_x >= 0 and nr_x >= 0 else -1
            y_gap = abs(nr_y - nl_y) if nl_y >= 0 and nr_y >= 0 else -1
            painter.drawText(5, 80, f"CR:{state} 确认:{confirm}/3")
            painter.drawText(5, 90, f"近角:{near_pair} 补线:{geometry}")
            painter.drawText(5, 100, f"出口:{exit_ok} 连续:{exit_frames}/5")
            painter.drawText(5, 110, f"跨度:{span} 高差:{y_gap}")
            painter.drawText(5, 119, f"十字距:{phase_mm / 1000.0:.2f}m")

        # 左侧显示当前寻线状态，与该帧 boundary 一起到达。
        mode = int(getattr(self, "car_track_mode", 0))
        mode_text = {0: "普通寻线模式", 1: "预十字", 2: "十字中"}.get(mode, "普通寻线模式")
        mode_color = {0: QColor(80, 220, 120),
                      1: QColor(255, 205, 60),
                      2: QColor(255, 90, 90)}.get(mode, QColor(80, 220, 120))
        label_x = 5
        # 当前模式已在图像右上角显示，左侧面板保留给十字判据和轮速。

        painter.end()
        
        if self._dbg_cnt % 30 == 1:
            print(f"[DBG-img] {self._dbg_cnt} phase=painted")

        # 录屏：把当前帧写入视频
        if getattr(self, 'recording', False) and getattr(self, 'video_writer', None):
            try:
                ptr = image.constBits()
                ptr.setsize(image.byteCount())
                arr = np.frombuffer(ptr, dtype=np.uint8).reshape((height, width, 4))
                bgr = cv2.cvtColor(arr, cv2.COLOR_BGRA2BGR)
                self.video_writer.write(bgr)
            except Exception as e:
                print(f"录屏帧写入失败: {e}")
        
        pixmap = QPixmap.fromImage(image)
        if self._dbg_cnt % 30 == 1:
            print(f"[DBG-img] {self._dbg_cnt} phase=setpixmap w={self.car_image_label.width()} h={self.car_image_label.height()}")
        self.last_car_image_qimage = image.copy()
        self.last_car_image_pixmap = pixmap
        self.car_image_label.setPixmap(pixmap.scaled(
            self.car_image_label.width(),
            self.car_image_label.height(),
            Qt.KeepAspectRatio,
            Qt.SmoothTransformation,
        ))
        if self.car_image_inspect_dialog is not None and self.car_image_inspect_dialog.isVisible():
            self.car_image_inspect_dialog.set_image(self.last_car_image_qimage)
        if getattr(self, 'car_edge_monitor_dialog', None) is not None and self.car_edge_monitor_dialog.isVisible():
            self.car_edge_monitor_dialog.set_data(self.last_car_raw_image, overlay_src, width, height,
                                                  getattr(self, 'last_car_bird_image', None))
        self.car_image_frame_count += 1
        now = time.time()
        dt = now - self.car_image_last_time
        if dt >= 1.0:
            fps = self.car_image_frame_count / dt
            self.car_image_frame_count = 0
            self.car_image_last_time = now
            if hasattr(self, "car_image_fps_edit"):
                self.car_image_fps_edit.setText(f"{fps:.1f} FPS")
        if hasattr(self, "car_image_status_edit"):
            self.car_image_status_edit.setText(f"{channel}图像正常")
        if hasattr(self, "car_image_size_edit"):
            type_name = {0x00: "GRAY", 0x01: "BIN", 0x02: "BIRD-BIN", 0x03: "RGB565"}.get(camera_type, f"TYPE{camera_type}")
            self.car_image_size_edit.setText(f"{width}x{height} {type_name}")
        if hasattr(self, "car_raw_edit"):
            # 显示各类 boundary 叠加层的点数
            ov = overlay_src
            def _n(key):
                return len(ov[key]) if key in ov else 0
            edge_info = (f" | 左={_n(0xF800)} 右={_n(0x001F)} 中={_n(0x07E0)}"
                         f" 前瞻={_n(0xFFE0)} 近角={_n(0xF81F)} 远角={_n(0x07FF)}")
            self.car_raw_edit.setText(f"逐飞图像 {width}x{height} type={camera_type}{edge_info}")

    def handle_parsed(self, parsed):
        if not parsed:
            return

        lat = parsed.get("lat")
        lon = parsed.get("lon")

        if parsed.get("kind") == "GGA":
            self.fix_edit.setText(parsed.get("fix", "-"))
            self.sats_edit.setText(parsed.get("sats", "-"))
            self.hdop_edit.setText(parsed.get("hdop", "-"))
            self.alt_edit.setText(parsed.get("alt", "-"))
            if lat is not None and lon is not None and parsed.get("fix", "0") != "0":
                self.lat_edit.setText(f"{lat:.8f}")
                self.lon_edit.setText(f"{lon:.8f}")
                self.update_map_point(lat, lon, "GGA")
            else:
                self.last_lat = None
                self.last_lon = None
                self.send_auto_position("FALL")
                self.update_tuning_status()

        elif parsed.get("kind") == "RMC":
            self.rmc_edit.setText(parsed.get("status", "-"))
            course = parsed.get("course")
            try:
                self.current_course = float(course) if course not in (None, "") else None
            except ValueError:
                self.current_course = None
            if lat is not None and lon is not None and parsed.get("status") == "A":
                self.lat_edit.setText(f"{lat:.8f}")
                self.lon_edit.setText(f"{lon:.8f}")
                self.update_map_point(lat, lon, "RMC")
                self.update_tuning_status()
        elif parsed.get("kind") == "BDTA":
            try:
                self.current_course = float(parsed.get("heading"))
                self.compass_widget.set_heading(self.current_course)
                self.update_tuning_status()
            except (TypeError, ValueError):
                pass
        elif parsed.get("kind") == "PWMSTAT":
            if lat is not None and lon is not None:
                self.lat_edit.setText(f"{lat:.8f}")
                self.lon_edit.setText(f"{lon:.8f}")
                self.update_map_point(lat, lon, "PWMSTAT")
            heading = parsed.get("heading")
            try:
                self.current_course = float(heading)
                self.compass_widget.set_heading(self.current_course)
            except (TypeError, ValueError):
                pass
            if hasattr(self, "steer_pwm_edit"):
                self.pwm_status_edit.setText(
                    f"转向{parsed.get('steer_pwm', '-')}, 油门{parsed.get('throttle_pwm', '-')}, 启用{parsed.get('enable', '-')}"
                )
            self.update_tuning_status()
        elif parsed.get("kind") == "TX":
            # 32 端收到完整帧后回传 $TX，单独放进发送日志方便核对无线链路。
            self.send_log.appendPlainText(f"[32接收确认] {parsed.get('raw', '-')}")
        elif parsed.get("kind") == "PWM_ECHO":
            # 32 端原封不动回传收到的 PWM 指令。
            self.send_log.appendPlainText(f"[32原样回传] {parsed.get('raw', '-')}")

    def closeEvent(self, event):
        self.disconnect_serial()
        self.disconnect_boat_serial()
        self.disconnect_smartcar_link()
        event.accept()


def main():
    # 全局异常钩子：闪退前打印 Python 堆栈，便于定位崩溃行
    def _excepthook(etype, evalue, etb):
        import traceback
        traceback.print_exception(etype, evalue, etb)
        print("[CRASH] Python 异常如上，程序即将退出")
    sys.excepthook = _excepthook
    app = QApplication(sys.argv)
    app.setApplicationName(APP_TITLE)
    window = MainWindow()
    window.show()
    sys.exit(app.exec_())


if __name__ == "__main__":
    main()



