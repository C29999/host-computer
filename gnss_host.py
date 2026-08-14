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

from PyQt5.QtCore import Qt, QTimer, QPoint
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
TILE_DIR = RESOURCE_DIR / "assets" / "tiles" / "16"
OSM_PATH = RESOURCE_DIR / "assets" / "school.osm"
AMAP_KEY_DEFAULT = "fe76f3a78c7e5e2f7bbf98b78f1d345c"
AMAP_SECURITY_DEFAULT = "fb5258d15490c0e4e5cb991540f4cfed"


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
    ]

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setMinimumHeight(260)
        self.channels = []
        self.max_points = 2400
        self.view_points = 420
        self.visible_channels = [True] * 8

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
            return
        draw = self.image_draw_rect()
        if not draw:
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
            frame_len = 7 + channel_count * 4
            if len(buffer) - start < frame_len:
                return events, buffer[start:]
            frame = buffer[start:start + frame_len]
            checksum = frame[1]
            calc = (frame[0] + sum(frame[2:])) & 0xFF
            if checksum != calc:
                pos = start + 1
                continue
            data = frame[7:]
            values = [struct.unpack("<f", data[i * 4:i * 4 + 4])[0] for i in range(channel_count)]
            events.append(("values", values))
            pos = start + frame_len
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
        if ip.startswith("192.168.220."):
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
      <b>高德地图还没配置 Key</b><br>
      点击上方「地图配置」，填入高德 Web JS API Key 和 SecurityJsCode。<br>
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

    function showMissing() {{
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
      script.onload = initMap;
      script.onerror = showMissing;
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


class MainWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle(APP_TITLE)
        self.setWindowFlags(Qt.FramelessWindowHint | Qt.Window)
        self.resize(1180, 720)
        self._drag_pos = None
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
        self.car_udp_target = None
        self.car_connect_btn = None
        self.car_recording = False
        self.car_record_chunks = []
        self.car_record_start_time = None
        self.car_record_btn = None
        self.last_car_image_pixmap = None
        self.last_car_image_qimage = None
        self.car_image_inspect_dialog = None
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
        title_bar.setFixedHeight(30)
        title_layout = QHBoxLayout(title_bar)
        title_layout.setContentsMargins(8, 0, 0, 0)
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
        home_btn = QPushButton("航模")
        car_btn = QPushButton("智能车")
        for btn in (min_btn, max_btn, close_btn):
            btn.setObjectName("titleButton")
            btn.setFixedSize(42, 30)
        home_btn.setObjectName("pageSwitch")
        car_btn.setObjectName("pageSwitch")
        home_btn.setFixedSize(64, 30)
        car_btn.setFixedSize(74, 30)
        close_btn.setObjectName("closeButton")
        min_btn.clicked.connect(self.showMinimized)
        max_btn.clicked.connect(self.toggle_maximize)
        close_btn.clicked.connect(self.close)
        home_btn.clicked.connect(self.open_tuning_page)
        car_btn.clicked.connect(self.open_smartcar_page)
        title_layout.addWidget(title_icon)
        title_layout.addSpacing(6)
        title_layout.addWidget(title_text)
        title_layout.addSpacing(28)
        title_layout.addWidget(home_btn)
        title_layout.addWidget(car_btn)
        title_layout.addStretch(1)
        title_layout.addWidget(min_btn)
        title_layout.addWidget(max_btn)
        title_layout.addWidget(close_btn)
        title_bar.mousePressEvent = self.title_mouse_press
        title_bar.mouseMoveEvent = self.title_mouse_move
        title_bar.mouseReleaseEvent = self.title_mouse_release
        main.addWidget(title_bar)

        content = QWidget()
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
        model_tune_btn = QPushButton("航模调参")
        model_tune_btn.clicked.connect(self.open_tuning_page)
        controls.addWidget(model_tune_btn)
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

        map_group = QGroupBox("离线地图")
        map_layout = QVBoxLayout(map_group)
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
        self.page_stack.addWidget(content)
        self.page_stack.addWidget(self.build_tuning_page())
        self.page_stack.addWidget(self.build_smartcar_page())
        self.page_stack.setCurrentIndex(1)
        main.addWidget(self.page_stack, 1)

        self.setCentralWidget(root)

    def build_tuning_page(self):
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.setContentsMargins(10, 0, 10, 10)
        layout.setSpacing(8)

        title_row = QHBoxLayout()
        title_label = QLabel("调参界面")
        title_label.setStyleSheet("font-size: 18px; font-weight: 700; color: #15324a;")
        title_row.addWidget(title_label)
        title_row.addStretch(1)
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
        back_btn = QPushButton("返回地图")
        back_btn.clicked.connect(self.open_tuning_page)
        title_label = QLabel("智能车调参页面")
        title_label.setStyleSheet("font-size: 18px; font-weight: 700; color: #15324a;")
        title_row.addWidget(title_label)
        title_row.addStretch(1)
        title_row.addWidget(back_btn)
        layout.addLayout(title_row)

        raw_group = QGroupBox("最近一行原始数据")
        raw_layout = QVBoxLayout(raw_group)
        self.car_raw_edit = QLineEdit("-")
        self.car_raw_edit.setReadOnly(True)
        self.car_raw_edit.setStyleSheet("color: #334155; background: transparent;")
        raw_layout.addWidget(self.car_raw_edit)
        layout.addWidget(raw_group)

        body = QSplitter(Qt.Horizontal)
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
        channel_row = QHBoxLayout()
        for index in range(6):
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
            channel_row.addLayout(box)
        scope_layout.addLayout(channel_row)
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

        right = QWidget()
        right_layout = QVBoxLayout(right)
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
        pid_scroll.setMinimumHeight(210)
        pid_scroll.setMaximumHeight(300)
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
        self.car_image_label.setMinimumSize(320, 260)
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
        save_image_btn = QPushButton("保存当前图像")
        save_image_btn.clicked.connect(self.save_current_car_image)
        zoom_image_btn = QPushButton("放大图像")
        zoom_image_btn.clicked.connect(self.open_car_image_inspector)
        image_info.addWidget(save_image_btn)
        image_info.addWidget(zoom_image_btn)
        image_layout.addLayout(image_info)
        right_layout.addWidget(image_group, 1)

        body.addWidget(left)
        body.addWidget(right)
        body.setSizes([760, 360])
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
        if not hasattr(self, "car_conn_status_edit"):
            return
        if self.car_tcp_listener:
            self.car_conn_status_edit.setText("TCP侦听中：正在搜寻目标WiFi")
            return
        mode = self.car_conn_mode_combo.currentText()
        if mode == "串口":
            port = self.port_combo.currentText().strip() if hasattr(self, "port_combo") else ""
            baud = self.baud_combo.currentText().strip() if hasattr(self, "baud_combo") else ""
            if self.gnss_worker and port:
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

    def get_smartcar_ip_text(self):
        if not hasattr(self, "car_ip_edit"):
            return ""
        if isinstance(self.car_ip_edit, QComboBox):
            text = self.car_ip_edit.currentText().strip()
            return text.split()[0].strip() if text else ""
        return self.car_ip_edit.text().strip()

    def refresh_local_wifi_ips(self):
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

    def save_current_car_image(self):
        if not hasattr(self, "car_image_label"):
            return
        pixmap = self.last_car_image_pixmap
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

    def open_car_image_inspector(self):
        if self.car_image_inspect_dialog is None:
            self.car_image_inspect_dialog = ImageInspectDialog(self)
        if self.last_car_image_qimage is not None and not self.last_car_image_qimage.isNull():
            self.car_image_inspect_dialog.set_image(self.last_car_image_qimage)
        self.car_image_inspect_dialog.show()
        self.car_image_inspect_dialog.raise_()
        self.car_image_inspect_dialog.activateWindow()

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
        self.page_stack.setCurrentIndex(1)

    def open_smartcar_page(self):
        self.page_stack.setCurrentIndex(2)

    def open_main_page(self):
        self.page_stack.setCurrentIndex(1)

    def toggle_maximize(self):
        if self.isMaximized():
            self.showNormal()
        else:
            self.showMaximized()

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

    def reload_map(self):
        self.map_view.setHtml(make_map_html(self.config.get("amap_key", ""), self.config.get("security_js_code", "")))
        QTimer.singleShot(800, lambda: self.set_manual_mark_mode(self.manual_mark_mode.isChecked()))

    def append_log(self, text):
        self.log.appendPlainText(text)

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
                    if channel == "GNSS":
                        self.status_label.setText(payload)
                    self.append_log(f"[{channel}状态] {payload}")
                    if channel == "CAR":
                        if hasattr(self, "car_conn_status_edit"):
                            self.car_conn_status_edit.setText(payload)
                        self.update_smartcar_connect_button()
                elif kind == "error":
                    if channel == "GNSS":
                        self.status_label.setText(payload)
                    self.append_log(f"[{channel}错误] {payload}")
                    if channel == "CAR" and hasattr(self, "car_conn_status_edit"):
                        self.car_conn_status_edit.setText(payload)
                elif kind == "line":
                    self.append_log(f"[{channel}] {payload}")
                    if hasattr(self, "car_raw_edit"):
                        self.car_raw_edit.setText(payload)
                    self.handle_smartcar_line(channel, payload)
                    if channel == "GNSS":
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
                    self.handle_smartcar_image(channel, payload)
                elif kind == "car_listen":
                    self.handle_smartcar_listen_event(channel, payload)
                elif kind == "raw_bytes":
                    self.record_smartcar_raw_bytes(channel, payload)
        except queue.Empty:
            pass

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

    def handle_smartcar_image(self, channel, image_info):
        if not hasattr(self, "car_image_label"):
            return
        width = int(image_info.get("width", 0))
        height = int(image_info.get("height", 0))
        camera_type = int(image_info.get("camera_type", 0))
        data = bytes(image_info.get("data", b""))
        if width <= 0 or height <= 0 or not data:
            return

        image = None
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
            image = QImage(width, height, QImage.Format_Grayscale8)
            bytes_per_row = width // 8
            for y in range(height):
                for x_byte in range(bytes_per_row):
                    value = data[y * bytes_per_row + x_byte]
                    for bit in range(8):
                        x = x_byte * 8 + bit
                        color = 255 if (value & (0x80 >> bit)) else 0
                        image.setPixel(x, y, QColor(color, color, color).rgb())
        else:
            if len(data) < width * height:
                return
            image = QImage(data, width, height, width, QImage.Format_Grayscale8).copy()

        if image is None or image.isNull():
            return
        pixmap = QPixmap.fromImage(image)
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
            type_name = {0x01: "BIN", 0x02: "GRAY", 0x03: "RGB565"}.get(camera_type, f"TYPE{camera_type}")
            self.car_image_size_edit.setText(f"{width}x{height} {type_name}")
        if hasattr(self, "car_raw_edit"):
            self.car_raw_edit.setText(f"逐飞图像 {width}x{height} type={camera_type} bytes={len(data)}")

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
    app = QApplication(sys.argv)
    app.setApplicationName(APP_TITLE)
    window = MainWindow()
    window.show()
    sys.exit(app.exec_())


if __name__ == "__main__":
    main()



