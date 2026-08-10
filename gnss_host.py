import json
import math
import os
import re
import queue
import sys
import threading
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

from PyQt5.QtCore import Qt, QTimer
from PyQt5.QtGui import QIcon, QPixmap, QPainter, QPen, QBrush
from PyQt5.QtWidgets import (
    QApplication,
    QComboBox,
    QCheckBox,
    QDialog,
    QDialogButtonBox,
    QFormLayout,
    QGridLayout,
    QGroupBox,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMainWindow,
    QMessageBox,
    QPlainTextEdit,
    QPushButton,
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
CONFIG_PATH = RUN_DIR / "amap_config.json"
TILE_DIR = RESOURCE_DIR / "assets" / "tiles" / "16"
OSM_PATH = RESOURCE_DIR / "assets" / "school.osm"
AMAP_KEY_DEFAULT = "fe76f3a78c7e5e2f7bbf98b78f1d345c"
AMAP_SECURITY_DEFAULT = "fb5258d15490c0e4e5cb991540f4cfed"


class CompassWidget(QWidget):
    """Small 360-degree compass driven by the BDTA heading message."""
    def __init__(self, parent=None):
        super().__init__(parent)
        self.heading = None
        self.setFixedSize(116, 116)

    def set_heading(self, heading):
        try:
            self.heading = float(heading) % 360.0
        except (TypeError, ValueError):
            self.heading = None
        self.update()

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing)
        center = self.rect().center()
        radius = min(self.width(), self.height()) // 2 - 8
        painter.setPen(QPen(Qt.white, 2))
        painter.setBrush(QBrush(Qt.white))
        painter.setOpacity(0.72)
        painter.drawEllipse(center, radius, radius)
        painter.setOpacity(1.0)

        painter.setPen(QPen(Qt.darkBlue, 1))
        for degree in range(0, 360, 30):
            angle = math.radians(degree - 90)
            outer_x = center.x() + math.cos(angle) * (radius - 3)
            outer_y = center.y() + math.sin(angle) * (radius - 3)
            inner_r = radius - (12 if degree % 90 == 0 else 8)
            inner_x = center.x() + math.cos(angle) * inner_r
            inner_y = center.y() + math.sin(angle) * inner_r
            painter.drawLine(int(inner_x), int(inner_y), int(outer_x), int(outer_y))

        painter.setPen(QPen(Qt.darkBlue))
        painter.drawText(center.x() - 5, center.y() - radius + 16, "N")
        painter.drawText(center.x() + radius - 17, center.y() + 5, "E")
        painter.drawText(center.x() - 5, center.y() + radius - 7, "S")
        painter.drawText(center.x() - radius + 10, center.y() + 5, "W")

        if self.heading is not None:
            angle = math.radians(self.heading - 90)
            tip_x = center.x() + math.cos(angle) * (radius - 18)
            tip_y = center.y() + math.sin(angle) * (radius - 18)
            painter.setPen(QPen(Qt.red, 3))
            painter.drawLine(center.x(), center.y(), int(tip_x), int(tip_y))
            painter.setBrush(QBrush(Qt.red))
            painter.drawEllipse(center, 4, 4)
            painter.setPen(QPen(Qt.darkBlue))
            painter.drawText(8, self.height() - 4, f"{self.heading:.1f}°")
        else:
            painter.setPen(QPen(Qt.darkGray))
            painter.drawText(8, self.height() - 4, "--.-°")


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

    def run(self):
        try:
            self.ser = serial.Serial(self.port, self.baud, timeout=0.2)
        except Exception as e:
            self.queue_out.put(("error", self.channel, f"串口打开失败: {e}"))
            return

        self.queue_out.put(("status", self.channel, f"已连接 {self.port} @ {self.baud}"))
        buf = b""
        while not self.stop_event.is_set():
            try:
                data = self.ser.read(256)
            except Exception as e:
                self.queue_out.put(("error", self.channel, f"串口读取失败: {e}"))
                break

            if not data:
                continue

            buf += data
            while b"\n" in buf:
                raw, buf = buf.split(b"\n", 1)
                line = raw.decode("ascii", errors="ignore").strip("\r")
                if line:
                    self.queue_out.put(("line", self.channel, line))

        self.queue_out.put(("status", self.channel, "已断开"))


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
        self.page_stack = QStackedWidget()

        self._build_ui()
        self.refresh_ports()
        QTimer.singleShot(500, self.reload_map)

        self.timer = QTimer(self)
        self.timer.timeout.connect(self.poll_queue)
        self.timer.start(80)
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
        title_layout.addWidget(title_icon)
        title_layout.addSpacing(6)
        title_layout.addWidget(title_text)
        title_layout.addStretch(1)
        min_btn = QPushButton("－")
        max_btn = QPushButton("□")
        close_btn = QPushButton("×")
        switch_btn = QPushButton("调参")
        for btn in (min_btn, max_btn, close_btn):
            btn.setObjectName("titleButton")
            btn.setFixedSize(42, 30)
        switch_btn.setObjectName("pageSwitch")
        switch_btn.setFixedSize(64, 30)
        close_btn.setObjectName("closeButton")
        min_btn.clicked.connect(self.showMinimized)
        max_btn.clicked.connect(self.toggle_maximize)
        close_btn.clicked.connect(self.close)
        switch_btn.clicked.connect(self.open_tuning_page)
        title_layout.addWidget(min_btn)
        title_layout.addWidget(switch_btn)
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
        self.log.setStyleSheet("color: #1e3a5f; background: transparent;")
        self.send_log.setStyleSheet("color: #6d28d9; background: transparent;")

        top = QHBoxLayout()
        avatar = QLabel()
        avatar.setFixedSize(88, 88)
        avatar.setScaledContents(True)
        if AVATAR_PATH.exists():
            avatar.setPixmap(QPixmap(str(AVATAR_PATH)))
        top.addWidget(avatar)

        header = QVBoxLayout()
        title = QLabel(APP_TITLE)
        title.setStyleSheet("font-size: 22px; font-weight: 700;")
        sub = QLabel("BDGGA / BDRMC 解析，经纬度自动标点到高德地图")
        sub.setStyleSheet("color: #666;")
        header.addWidget(title)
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
        main.addWidget(self.page_stack, 1)

        self.setCentralWidget(root)

    def build_tuning_page(self):
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.setContentsMargins(10, 0, 10, 10)
        layout.setSpacing(8)

        title_row = QHBoxLayout()
        back_btn = QPushButton("返回")
        back_btn.clicked.connect(self.open_main_page)
        title_label = QLabel("调参界面")
        title_label.setStyleSheet("font-size: 18px; font-weight: 700; color: #15324a;")
        title_row.addWidget(title_label)
        title_row.addStretch(1)
        title_row.addWidget(back_btn)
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
        layout.addWidget(pid_group)

        nav_group = QGroupBox("导航指令")
        nav_layout = QVBoxLayout(nav_group)
        row1 = QHBoxLayout()
        self.nav_sway_edit = QLineEdit("5")
        self.nav_throttle_edit = QLineEdit("2.5")
        self.nav_preview_edit = QLineEdit("$NAV,5,2.5*CS")
        self.nav_preview_edit.setReadOnly(True)
        row1.addWidget(QLabel("舵角"))
        row1.addWidget(self.nav_sway_edit)
        row1.addWidget(QLabel("油门"))
        row1.addWidget(self.nav_throttle_edit)
        preview_btn = QPushButton("生成指令")
        preview_btn.clicked.connect(self.update_nav_preview)
        row1.addWidget(preview_btn)
        nav_layout.addLayout(row1)
        nav_layout.addWidget(self.nav_preview_edit)
        layout.addWidget(nav_group)

        self.update_nav_preview()
        self.update_tuning_status()
        return page

    def update_tuning_status(self):
        try:
            target_heading = float(self.target_heading_edit.text().strip())
        except ValueError:
            target_heading = 0.0
        current_heading = self.current_course if self.current_course is not None else 0.0
        angle_error = ((target_heading - current_heading + 540.0) % 360.0) - 180.0
        pid_output = (self.kp_slider.value() / 100.0) * angle_error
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
            rudder = float(self.nav_sway_edit.text().strip())
            throttle = float(self.nav_throttle_edit.text().strip())
        except ValueError:
            self.nav_preview_edit.setText("$NAV,0,0*00")
            return
        body = f"NAV,{rudder:g},{throttle:g}"
        checksum = 0
        for ch in body:
            checksum ^= ord(ch)
        self.nav_preview_edit.setText(f"${body}*{checksum:02X}")

    def open_tuning_page(self):
        self.page_stack.setCurrentIndex(1)

    def open_main_page(self):
        self.page_stack.setCurrentIndex(0)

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

    def disconnect_serial(self):
        if self.gnss_worker:
            self.gnss_worker.stop()
            self.gnss_worker = None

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
        self.map_view.page().runJavaScript(f"setManualMarkMode({str(bool(enabled)).lower()});")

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
                elif kind == "error":
                    if channel == "GNSS":
                        self.status_label.setText(payload)
                    self.append_log(f"[{channel}错误] {payload}")
                elif kind == "line":
                    self.append_log(f"[{channel}] {payload}")
                    if channel == "GNSS":
                        self.raw_edit.setText(payload)
                        self.handle_parsed(parse_nmea(payload))
                    elif channel == "船控" and payload.strip().upper().startswith("$BDTA"):
                        self.handle_parsed(parse_nmea(payload))
        except queue.Empty:
            pass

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

    def closeEvent(self, event):
        self.disconnect_serial()
        self.disconnect_boat_serial()
        event.accept()


def main():
    app = QApplication(sys.argv)
    app.setApplicationName(APP_TITLE)
    window = MainWindow()
    window.show()
    sys.exit(app.exec_())


if __name__ == "__main__":
    main()



