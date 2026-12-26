"""A window for building vegetation: python -m worldveg.ui"""
import ctypes
import json
import math
import os
import random
import re
import shutil
import signal
import subprocess
import sys
import threading
import time
from pathlib import Path

from PySide6.QtCore import QPointF, QRectF, QSize, QSizeF, Qt, QTimer, QUrl, Signal
from PySide6.QtGui import QColor, QDesktopServices, QFont, QFontMetricsF, QIcon, QPainter, QPainterPath, QPen, QPixmap
from PySide6.QtNetwork import QNetworkAccessManager, QNetworkDiskCache, QNetworkReply, QNetworkRequest
from PySide6.QtWidgets import (QApplication, QCheckBox, QComboBox, QCompleter, QFileDialog, QFrame, QHBoxLayout, QLabel,
                               QLineEdit, QMessageBox, QPlainTextEdit, QProgressBar, QPushButton, QSizePolicy, QSpinBox,
                               QStyledItemDelegate, QToolTip, QVBoxLayout, QWidget)

from . import config, countries

ASSETS = Path(__file__).with_name("assets")
FLAG = QSize(24, 18)
STEP = re.compile(r"\[(\d+)/(\d+)\] (\S+)")
CELLS = re.compile(r"\s+(\d+)/(\d+)\s+\d+ s")
STAGE = re.compile(r"\s*(Preparing: .+|Saving the tile)")
PERCENT = re.compile(r"\s+(\d+)% of (\d+) MB")


def steam_folders():
    """Folders where Steam itself may be installed."""
    if os.name == "nt":
        import winreg
        for root, key, name in ((winreg.HKEY_CURRENT_USER, r"Software\Valve\Steam", "SteamPath"),
                                (winreg.HKEY_LOCAL_MACHINE, r"SOFTWARE\WOW6432Node\Valve\Steam", "InstallPath")):
            try:
                with winreg.OpenKey(root, key) as k:
                    yield Path(winreg.QueryValueEx(k, name)[0])
            except OSError:
                pass
    elif sys.platform == "darwin":
        yield Path.home() / "Library/Application Support/Steam"
    else:
        yield Path.home() / ".local/share/Steam"
        yield Path.home() / ".steam/steam"
        yield Path.home() / ".var/app/com.valvesoftware.Steam/data/Steam"


def steam_libraries(steam):
    """Steam's own folder and the libraries on other drives."""
    listing = steam / "steamapps" / "libraryfolders.vdf"
    text = listing.read_text(encoding="utf-8", errors="replace") if listing.is_file() else ""
    return [steam, *(Path(p.replace("\\\\", "\\")) for p in re.findall(r'"path"\s+"([^"]+)"', text))]


def find_xplane():
    """X-Plane's installer keeps a list of its folders; a Steam copy is in one of Steam's libraries."""
    listing = Path(os.environ.get("LOCALAPPDATA", "")) / "x-plane_install_12.txt"
    lines = listing.read_text(encoding="utf-8", errors="replace").splitlines() if listing.is_file() else []
    found = [Path(line.strip()) for line in lines if line.strip()]
    found += [lib / "steamapps/common/X-Plane 12" for steam in steam_folders() for lib in steam_libraries(steam)]
    return next((p.resolve().as_posix() for p in found if (p / "Custom Scenery").is_dir()), "")


def read_settings(path):
    return json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}


def save_settings(path, values):
    """Changes only the given keys: the file may hold others that the window does not show."""
    path.write_text(json.dumps({**read_settings(path), **values}, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")


def problems(v):
    """-> {field: what stops a build from starting}"""
    out = {}
    if not v["xplane"] or not (Path(v["xplane"]) / "Custom Scenery").is_dir():
        out["xplane"] = "There is no Custom Scenery folder inside. Choose the X-Plane 12 folder."
    if not Path(v["dsftool"]).is_file():
        out["dsftool"] = "Choose DSFTool.exe from the X-Plane Scenery Tools."
    if not v["data"]:
        out["data"] = "Choose where to keep downloads and finished packages."
    if not v["country"]:
        out["country"] = "Choose a country from the list."
    return out


def progress(line, state):
    """Updates state (done, total, part, text, tiles, busy: work without a count) from a line of the queue's output. -> percent"""
    state["busy"] = bool(STAGE.match(line)) or state.get("busy", False) and not (
        STEP.match(line) or CELLS.match(line) or PERCENT.match(line) or line.startswith("Finished: "))
    tiles = state.setdefault("tiles", {})                # name -> waiting, now, done or failed
    if line.startswith("Tiles: "):
        tiles.update(dict.fromkeys(line.split()[1:], "waiting"))
    elif m := STEP.match(line):
        end_tile(tiles, "done")
        tiles[m[3]] = "now"
        state.update(done=int(m[1]) - 1, total=int(m[2]), part=0, text=f"Tile {m[1]} of {m[2]}: {m[3]}")
        state["tile"] = state["text"]
    elif line.strip() == "failed":
        end_tile(tiles, "failed")
    elif line.startswith("Finished: "):
        end_tile(tiles, "done")
    elif m := CELLS.match(line):
        state.update(part=int(m[1]) / int(m[2]), text=f"{state.get('tile', 'Tile')}, cell {m[1]} of {m[2]}")
    elif m := STAGE.match(line):
        state["text"] = "\n".join(filter(None, (state.get("tile"), m[1])))
        if "tile" not in state:                          # the download is over, the tiles have not started
            state["part"] = 0
    elif m := PERCENT.match(line):
        state.update(part=int(m[1]) / 100, text=f"Downloading map data: {m[1]}% of {m[2]} MB")
    return min(100, 100 * (state["done"] + state["part"]) / max(1, state["total"]))


def end_tile(tiles, result):
    for name in [n for n, s in tiles.items() if s == "now"]:
        tiles[name] = result


# The map panel is the same in both themes; its greens are the logo's.
SPRUCE, CANOPY, LEAF, LIGHT = "#123A33", "#2F8060", "#79B87F", "#E3EDB0"
LIGHT_THEME = dict(window="#EEF2F0", field="#FFFFFF", line="#C3CFCA", ink="#17302A", muted="#586B65", hover="#E1E8E5",
                   main="#1F6B4F", mainhover="#185841", ontop="#FFFFFF", error="#A8402A", off="#94A39D")
DARK_THEME = dict(window="#17211E", field="#202D29", line="#40524C", ink="#E4ECE8", muted="#9DB0A9", hover="#2A3A35",
                  main="#2F8060", mainhover="#389571", ontop="#FFFFFF", error="#F0967C", off="#677A73")
STYLE = """
QWidget { color: @ink; font-size: 13px; }
#window { background: @window; }
#name { font-size: 20px; font-weight: 600; }
#hint { color: @muted; font-size: 12px; }
#hint[error="true"] { color: @error; }
QLineEdit, QComboBox, QSpinBox { background: @field; border: 1px solid @line; border-radius: 6px; padding: 0 10px;
    min-height: 32px; selection-background-color: @main; selection-color: @ontop; }
QLineEdit:focus, QComboBox:focus, QSpinBox:focus { border: 2px solid @main; padding: 0 9px; min-height: 30px; }
QLineEdit:disabled, QComboBox:disabled, QSpinBox:disabled { color: @off; background: @window; }
QComboBox QLineEdit { border: none; background: transparent; padding: 0; min-height: 0; }
QComboBox::drop-down { border: none; width: 30px; }
QComboBox::down-arrow { image: url("@assets/chevron.svg"); width: 16px; height: 16px; }
QAbstractItemView { background: @field; border: 1px solid @line; outline: none; selection-background-color: @main;
    selection-color: @ontop; }
QAbstractItemView::item { min-height: 28px; padding: 0 6px; }
QCheckBox { spacing: 9px; }
QCheckBox:disabled { color: @off; }
QCheckBox::indicator { width: 18px; height: 18px; border: 1px solid @line; border-radius: 5px; background: @field; }
QCheckBox::indicator:checked { background: @main; border-color: @main; image: url("@assets/check.svg"); }
QCheckBox::indicator:checked:disabled { background: @off; border-color: @off; }
QCheckBox::indicator:focus { border: 2px solid @mainhover; }
QPushButton { background: @field; border: 1px solid @line; border-radius: 6px; padding: 0 14px; min-height: 32px; }
QPushButton:hover { background: @hover; }
QPushButton:focus { border: 2px solid @main; padding: 0 13px; min-height: 30px; }
QPushButton:disabled { color: @off; background: @window; }
#build { background: @main; border-color: @main; color: @ontop; font-weight: 600; font-size: 14px; min-height: 40px; }
#build:hover { background: @mainhover; }
#build:focus { border: 2px solid @ink; min-height: 38px; }
#build:disabled { background: @line; border-color: @line; color: @muted; }
#stop { min-height: 40px; }
#stop:focus { min-height: 38px; }
#panel { background: #123A33; border-radius: 14px; }
#panel QLabel { color: #A9C4B8; }
#panel #status { color: #FFFFFF; font-size: 18px; font-weight: 600; }
#panel #percent { color: #E3EDB0; font-size: 18px; font-weight: 600; }
#panel QProgressBar { background: #1C4C42; border: none; border-radius: 3px; max-height: 6px; }
#panel QProgressBar::chunk { background: #79B87F; border-radius: 3px; }
#panel QPushButton { background: transparent; border: 1px solid #3F6B60; color: #E6F0EB; }
#panel QPushButton:hover { background: #1C4C42; }
#panel QPushButton:focus { border: 2px solid #E3EDB0; }
#panel QPlainTextEdit { background: #0D2C27; color: #C9DBD3; border: none; border-radius: 8px; padding: 6px;
    font-family: "Cascadia Mono", Consolas, Menlo, monospace; font-size: 12px; }
QScrollBar { background: transparent; border: none; }
QScrollBar:vertical { width: 10px; }
QScrollBar:horizontal { height: 10px; }
QScrollBar::handle { background: @off; border-radius: 3px; margin: 2px; min-width: 28px; min-height: 28px; }
QScrollBar::add-line, QScrollBar::sub-line { width: 0; height: 0; }
QScrollBar::add-page, QScrollBar::sub-page { background: transparent; }
#panel QScrollBar::handle { background: #3F6B60; }
QToolTip { background: @field; color: @ink; border: 1px solid @line; padding: 4px; }
"""


def style(dark):
    text = STYLE.replace("@assets", ASSETS.as_posix())
    colors = DARK_THEME if dark else LIGHT_THEME
    return re.sub(r"@(\w+)", lambda m: colors[m[1]], text)


# The left half of the logo's spruce, from the top to the foot; the width of the tree is 1.
SPRUCE_SIDE = ((0, -1.5), (0.26, -1), (0.11, -1), (0.38, -0.5), (0.16, -0.5), (0.5, 0), (0, 0))


def mercator(lon, lat):
    """-> position on the web map, 0..1 from the north-west corner"""
    lat = math.radians(max(-85.05, min(85.05, lat)))
    return (lon + 180) / 360, (1 - math.asinh(math.tan(lat)) / math.pi) / 2


class TileMap(QWidget):
    """OpenStreetMap with the tiles of the build on it: a tile grows trees as it is built. Drag to move, wheel to zoom."""
    WORDS = dict(waiting="waiting", now="building", done="finished", failed="failed")
    ROWS, COLUMNS = 2, 2
    ADDRESS = "https://tile.openstreetmap.org/{}/{}/{}.png"
    CREDIT = "© OpenStreetMap contributors"

    def __init__(self):
        super().__init__()
        self.tiles, self.part = {}, 0
        self.bounds, self.moved, self.grabbed = (-170, -56, 180, 75), False, None
        self.center, self.zoom = (0.5, 0.5), 0
        self.images = {}                                 # (level, x, y) -> picture, or None: asked for or not available
        self.net = QNetworkAccessManager(self)
        cache = QNetworkDiskCache(self)
        cache.setCacheDirectory(str(config.ROOT / ".cache" / "map"))
        self.net.setCache(cache)
        self.net.finished.connect(self.loaded)
        self.setMouseTracking(True)
        self.setMinimumHeight(160)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)

    def show_state(self, tiles, part):
        if tiles and set(tiles) != set(self.tiles):
            at = [(int(n[3:]), int(n[:3])) for n in tiles]
            self.show_bounds((min(x for x, _ in at), min(y for _, y in at),
                              max(x for x, _ in at) + 1, max(y for _, y in at) + 1))
        self.tiles, self.part = dict(tiles), part
        self.update()

    def show_bounds(self, bounds):
        """west, south, east, north"""
        self.bounds, self.moved = bounds, False
        self.fit()

    def fit(self):
        """Shows the bounds with the neighbours around them."""
        w, s, e, n = self.bounds
        (x0, y0), (x1, y1) = mercator(w, n), mercator(e, s)
        size = min(self.width() / (x1 - x0), self.height() / (y1 - y0)) * 0.72
        self.center = (x0 + x1) / 2, (y0 + y1) / 2
        self.zoom = max(0, min(8, math.log2(max(1, size) / 256)))
        self.update()

    def resizeEvent(self, event):
        if not self.moved:
            self.fit()

    def corner(self):
        """-> (size of the whole world in pixels, position of its north-west corner in the window)"""
        size = 256 * 2 ** self.zoom
        return size, self.width() / 2 - self.center[0] * size, self.height() / 2 - self.center[1] * size

    def places(self):
        """-> {tile: rectangle}"""
        size, ox, oy = self.corner()
        out = {}
        for name in self.tiles:
            lat, lon = int(name[:3]), int(name[3:])
            (x0, y0), (x1, y1) = mercator(lon, lat + 1), mercator(lon + 1, lat)
            out[name] = QRectF(ox + x0 * size, oy + y0 * size, (x1 - x0) * size, (y1 - y0) * size)
        return out

    def loaded(self, reply):
        image = QPixmap()
        if reply.error() == QNetworkReply.NetworkError.NoError:
            image.loadFromData(reply.readAll())
        self.images[reply.property("key")] = None if image.isNull() else image
        reply.deleteLater()
        self.update()

    def picture(self, key):
        if key not in self.images:
            while len(self.images) > 400:
                self.images.pop(next(iter(self.images)))
            self.images[key] = None
            request = QNetworkRequest(QUrl(self.ADDRESS.format(*key)))
            request.setHeader(QNetworkRequest.KnownHeaders.UserAgentHeader, countries.AGENT["User-Agent"])
            self.net.get(request).setProperty("key", key)
        return self.images[key]

    def paint_base(self, p):
        size, ox, oy = self.corner()
        level = min(19, round(self.zoom))
        count = 2 ** level
        step = size / count
        for x in range(max(0, int(-ox // step)), min(count, int((self.width() - ox) // step) + 1)):
            for y in range(max(0, int(-oy // step)), min(count, int((self.height() - oy) // step) + 1)):
                r = QRectF(ox + x * step, oy + y * step, step + 0.5, step + 0.5)
                if image := self.picture((level, x, y)):
                    p.drawPixmap(r, image, QRectF(image.rect()))
                else:                                    # until it comes, the part of a coarser picture
                    for up in range(1, level + 1):
                        if image := self.images.get((level - up, x >> up, y >> up)):
                            k = 256 / 2 ** up
                            p.drawPixmap(r, image, QRectF((x % 2 ** up) * k, (y % 2 ** up) * k, k, k))
                            break

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHints(QPainter.RenderHint.Antialiasing | QPainter.RenderHint.SmoothPixmapTransform)
        edge = QPainterPath()
        edge.addRoundedRect(QRectF(self.rect()), 8, 8)
        p.setClipPath(edge)
        p.fillRect(self.rect(), QColor("#AAD3DF"))       # the colour of the sea on the map
        self.paint_base(p)
        shown = QRectF(self.rect())
        for name, r in self.places().items():
            if r.intersects(shown):
                self.paint_tile(p, name, self.tiles[name], r)
        r = self.credit_place()
        p.fillRect(r, QColor(255, 255, 255, 215))
        p.setPen(QColor("#17302A"))
        p.setFont(self.credit_font())
        p.drawText(r, Qt.AlignmentFlag.AlignCenter, self.CREDIT)

    def credit_font(self):
        font = QFont(self.font())
        font.setPixelSize(11)
        return font

    def credit_place(self):
        w = QFontMetricsF(self.credit_font()).horizontalAdvance(self.CREDIT) + 12
        return QRectF(self.width() - w, self.height() - 18, w, 18)

    def paint_tile(self, p, name, state, r):
        fill = QColor(dict(waiting=SPRUCE, now=SPRUCE, done=CANOPY, failed="#C4472B")[state])
        fill.setAlpha(dict(waiting=55, now=110, done=150, failed=190)[state])
        small = r.width() < 14
        p.setPen(Qt.PenStyle.NoPen if small else QPen(QColor(18, 58, 51, 130), 1))
        p.setBrush(fill)
        p.drawRect(r)
        if small or state not in ("now", "done"):
            return
        rnd = random.Random(name)                        # the same trees at every repaint
        trees = [((col + rnd.uniform(0.42, 0.58)) / self.COLUMNS, (row + rnd.uniform(0.86, 0.96)) / self.ROWS,
                  rnd.uniform(0.3, 0.42)) for row in range(self.ROWS) for col in range(self.COLUMNS)]
        rnd.shuffle(trees)
        if state == "now":
            trees = trees[:round(len(trees) * self.part)]
        p.setPen(Qt.PenStyle.NoPen)
        for x, y, size in sorted(trees, key=lambda tree: tree[1]):
            at, k = QPointF(r.x() + x * r.width(), r.y() + y * r.height()), size * r.width()
            for side, color in ((-1, LIGHT), (1, LEAF)):
                p.setBrush(QColor(color))
                p.drawPolygon([at + QPointF(side * dx * k, dy * k) for dx, dy in SPRUCE_SIDE])
        if state == "now":
            p.setPen(QPen(QColor("#E08A00"), 3))
            p.setBrush(Qt.BrushStyle.NoBrush)
            p.drawRect(r)

    def wheelEvent(self, event):
        size, ox, oy = self.corner()
        at = event.position()
        x, y = (at.x() - ox) / size, (at.y() - oy) / size                 # this point stays under the pointer
        self.zoom = max(0, min(12, self.zoom + event.angleDelta().y() / 240))
        size = 256 * 2 ** self.zoom
        self.move_to(x - (at.x() - self.width() / 2) / size, y - (at.y() - self.height() / 2) / size)
        event.accept()

    def move_to(self, x, y):
        self.center, self.moved = (max(0, min(1, x)), max(0, min(1, y))), True
        self.update()

    def mousePressEvent(self, event):
        if event.button() != Qt.MouseButton.LeftButton:
            return
        if self.credit_place().contains(event.position()):
            QDesktopServices.openUrl(QUrl("https://www.openstreetmap.org/copyright"))
        else:
            self.grabbed = event.position()
            self.setCursor(Qt.CursorShape.ClosedHandCursor)

    def mouseReleaseEvent(self, event):
        self.grabbed = None
        self.unsetCursor()

    def mouseDoubleClickEvent(self, event):
        self.show_bounds(self.bounds)

    def mouseMoveEvent(self, event):
        at = event.position()
        if self.grabbed is not None:
            size, moved = 256 * 2 ** self.zoom, at - self.grabbed
            self.grabbed = at
            self.move_to(self.center[0] - moved.x() / size, self.center[1] - moved.y() / size)
            return
        name = next((n for n, r in self.places().items() if r.contains(at)), None)
        if name:
            QToolTip.showText(event.globalPosition().toPoint(), f"{name}: {self.WORDS[self.tiles[name]]}", self)
        else:
            QToolTip.hideText()


def flag(code, ratio=1):
    """The country's flag; flags differ in shape, so each is centred in the same frame. Empty if there is none."""
    frame = QPixmap(FLAG * ratio)
    frame.setDevicePixelRatio(ratio)
    frame.fill(Qt.GlobalColor.transparent)
    image = QPixmap(str(ASSETS / "flags" / f"{code.lower()}.png"))
    if not image.isNull():
        size = QSizeF(image.size()).scaled(QSizeF(FLAG), Qt.AspectRatioMode.KeepAspectRatio)
        r = QRectF(QPointF((FLAG.width() - size.width()) / 2, (FLAG.height() - size.height()) / 2), size)
        p = QPainter(frame)
        p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
        p.drawPixmap(r, image, QRectF(image.rect()))
        p.setPen(QColor(0, 0, 0, 50))                    # an edge for white flags
        p.drawRect(r.adjusted(0.5, 0.5, -0.5, -0.5))
        p.end()
    icon = QIcon(frame)
    for mode in (QIcon.Mode.Selected, QIcon.Mode.Disabled):                          # otherwise Qt tints it
        icon.addPixmap(frame, mode)
    return icon


class App(QWidget):
    arrived = Signal(str, object)                        # from the reading threads to the window

    def __init__(self, settings=config.LOCAL):
        super().__init__(objectName="window")
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground)
        self.path, self.process, self.stopped = settings, None, False
        self.codes, self.hints, self.bounds = {}, {}, {}
        self.state = dict(done=0, total=1, part=0, text="")
        saved = read_settings(settings)
        self.wanted = saved.get("country", "").upper()
        self.setWindowTitle("World Vegetation for X-Plane 12")
        self.setMinimumSize(900, 660)
        self.resize(1060, 700)
        self.build_widgets(saved)
        self.arrived.connect(self.receive)
        self.since = 0                                   # when the stage in work began
        self.timer = QTimer(self, interval=1000)
        self.timer.timeout.connect(self.tick)
        self.timer.start()
        threading.Thread(target=self.load_countries, daemon=True).start()

    def build_widgets(self, saved):
        columns = QHBoxLayout(self)
        columns.setContentsMargins(24, 20, 20, 20)
        columns.setSpacing(24)
        form = QVBoxLayout()
        form.setSpacing(0)
        columns.addLayout(form, 2)
        columns.addWidget(self.build_panel(), 3)

        title = QHBoxLayout()
        title.setSpacing(12)
        mark = QLabel()
        mark.setPixmap(QIcon(str(ASSETS / "logo.svg")).pixmap(QSize(40, 40), self.devicePixelRatioF()))
        title.addWidget(mark)
        title.addWidget(QLabel("World Vegetation", objectName="name"), 1)
        form.addLayout(title)
        form.addSpacing(18)

        self.country = QComboBox(editable=True, insertPolicy=QComboBox.InsertPolicy.NoInsert, maxVisibleItems=16)
        self.country.lineEdit().setPlaceholderText("Loading the list...")
        self.country.completer().setCompletionMode(QCompleter.CompletionMode.PopupCompletion)
        self.country.completer().setFilterMode(Qt.MatchFlag.MatchContains)
        self.country.setSizeAdjustPolicy(QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon)
        self.country.setIconSize(FLAG)
        self.country.setItemDelegate(QStyledItemDelegate(self.country))              # these two obey the style sheet
        self.country.completer().popup().setItemDelegate(QStyledItemDelegate(self.country))
        self.country.completer().popup().setIconSize(FLAG)
        self.country.currentTextChanged.connect(self.country_changed)
        self.add(form, "country", "Country", self.country)
        self.area = QLineEdit(placeholderText="Whole country")
        self.add(form, "area", "Area", self.area, "To build only a part, list regions or tiles: RO-CJ +46+023")
        found = "" if saved.get("xplane") else find_xplane()
        self.paths = {
            "xplane": QLineEdit(saved.get("xplane") or found),
            "dsftool": QLineEdit(saved.get("dsftool") or shutil.which("DSFTool") or ""),
            "data": QLineEdit(saved.get("data") or str(Path.home() / "world-vegetation-data")),
        }
        self.buttons = []
        self.add(form, "xplane", "X-Plane 12 folder", self.paths["xplane"], "Found automatically." if found else "")
        self.add(form, "dsftool", "DSFTool", self.paths["dsftool"])
        self.add(form, "data", "Data folder", self.paths["data"],
                 "Downloads and finished packages: tens of gigabytes for a whole country.")

        self.workers = QSpinBox(minimum=1, maximum=61, value=saved.get("workers", 4),
                                buttonSymbols=QSpinBox.ButtonSymbols.NoButtons)
        self.workers.setFixedWidth(64)
        self.workers.setAlignment(Qt.AlignmentFlag.AlignCenter)
        less, more = QPushButton("−"), QPushButton("+")
        for b, name, move in ((less, "Fewer processes", self.workers.stepDown), (more, "More processes", self.workers.stepUp)):
            b.setFixedWidth(40)
            b.setAccessibleName(name)
            b.clicked.connect(move)
        label = QLabel("Parallel processes")
        label.setBuddy(self.workers)
        line = QHBoxLayout()
        line.setSpacing(6)
        line.addWidget(label, 1)
        for w in (less, self.workers, more):
            line.addWidget(w)
        form.addLayout(line)
        form.addSpacing(10)
        self.installing = QCheckBox("Install finished tiles into Custom Scenery", checked=True)
        form.addWidget(self.installing)
        form.addStretch(1)
        form.addSpacing(14)

        self.start_button = QPushButton("Build", objectName="build", enabled=False)
        self.start_button.clicked.connect(self.start)
        self.stop_button = QPushButton("Stop", objectName="stop", enabled=False)
        self.stop_button.clicked.connect(self.stop)
        line = QHBoxLayout()
        line.setSpacing(8)
        line.addWidget(self.start_button, 1)
        line.addWidget(self.stop_button)
        form.addLayout(line)
        self.inputs = [self.country, self.area, *self.paths.values(), *self.buttons, less, self.workers, more, self.installing]

    def add(self, form, key, text, widget, hint=""):
        """A label, the field and a line below it for a hint or an error."""
        label = QLabel(text)
        label.setBuddy(widget)
        form.addWidget(label)
        form.addSpacing(5)
        line = QHBoxLayout()
        line.setSpacing(6)
        line.addWidget(widget, 1)
        if key in ("xplane", "dsftool", "data"):
            widget.setCursorPosition(0)
            widget.textEdited.connect(lambda: self.hint(key))
            button = QPushButton("Browse")
            button.setAccessibleName(f"Browse: {text}")
            button.clicked.connect(lambda: self.browse(key))
            self.buttons.append(button)
            line.addWidget(button)
        form.addLayout(line)
        below = QLabel(objectName="hint", wordWrap=True)
        below.setContentsMargins(0, 4, 0, 0)
        form.addWidget(below)
        form.addSpacing(12)
        self.hints[key] = below, "" if hint == "Found automatically." else hint
        self.hint(key, hint)

    def hint(self, key, text=None, error=False):
        """Without text, the field's usual hint."""
        label, usual = self.hints[key]
        label.setText(usual if text is None else text)
        label.setVisible(bool(label.text()))
        label.setProperty("error", error)
        label.style().unpolish(label)
        label.style().polish(label)

    def build_panel(self):
        panel = QFrame(objectName="panel")
        box = QVBoxLayout(panel)
        box.setContentsMargins(22, 18, 22, 18)
        box.setSpacing(12)
        self.status = QLabel("Loading the list of countries...", objectName="status", wordWrap=True)
        self.percent = QLabel(objectName="percent")
        line = QHBoxLayout()
        line.addWidget(self.status, 1)
        line.addWidget(self.percent, 0, Qt.AlignmentFlag.AlignTop)
        box.addLayout(line)
        self.bar = QProgressBar(maximum=1000, textVisible=False)
        box.addWidget(self.bar)
        self.map = TileMap()
        box.addWidget(self.map, 3)
        self.log = QPlainTextEdit(readOnly=True, maximumBlockCount=5000, visible=False)
        self.log.setLineWrapMode(QPlainTextEdit.LineWrapMode.NoWrap)
        box.addWidget(self.log, 2)
        self.log_button = QPushButton("Show log")
        self.log_button.clicked.connect(lambda: self.show_log(self.log.isHidden()))
        packages = QPushButton("Open packages folder")
        packages.clicked.connect(self.open_packages)
        line = QHBoxLayout()
        line.addWidget(self.log_button)
        line.addStretch(1)
        line.addWidget(packages)
        box.addLayout(line)
        return panel

    def show_log(self, on):
        self.log.setVisible(on)
        self.log_button.setText("Hide log" if on else "Show log")

    def show_percent(self, value):
        self.bar.setValue(round(value * 10))
        self.percent.setText(f"{value:.0f}%")

    def browse(self, key):
        start = self.paths[key].text()
        if key == "dsftool":
            path = QFileDialog.getOpenFileName(self, "DSFTool", str(Path(start).parent) if start else "")[0]
        else:
            path = QFileDialog.getExistingDirectory(self, self.windowTitle(), start)
        if path:
            self.paths[key].setText(path)
            self.hint(key)

    def load_countries(self):
        try:
            self.arrived.emit("countries", countries.load())
        except Exception as ex:                          # shown in the window: there is no console
            self.arrived.emit("no countries", str(ex))
            return
        try:
            self.arrived.emit("bounds", countries.bounds())
        except Exception as ex:                          # the map then shows the country only when its tiles are known
            self.arrived.emit("no bounds", str(ex))

    def show_countries(self, known):
        self.codes = {f"{name} ({code})": code for code, (name, *_) in known.items()}
        for text in sorted(self.codes):
            self.country.addItem(flag(self.codes[text], self.devicePixelRatioF()), text)
        self.country.lineEdit().setPlaceholderText("Choose or type a name")
        self.country.setCurrentIndex(self.country.findText(
            next((k for k, c in self.codes.items() if c == self.wanted), "-"), Qt.MatchFlag.MatchExactly))
        self.start_button.setEnabled(True)
        self.status.setText("Ready to build")

    def country_changed(self):
        self.hint("country")
        text = self.country.currentText().strip()
        code = self.codes.get(text)
        if code:                                         # a typed name gets its flag too
            self.country.setCurrentIndex(self.country.findText(text, Qt.MatchFlag.MatchExactly))
        if code in self.bounds:
            self.map.show_state({}, 0)
            self.map.show_bounds(self.bounds[code])

    def values(self):
        return dict({k: w.text().strip() for k, w in self.paths.items()}, workers=self.workers.value(),
                    country=self.codes.get(self.country.currentText().strip(), ""))

    def start(self):
        v = self.values()
        bad = problems(v)
        for key in ("country", *self.paths):
            self.hint(key, bad.get(key), key in bad)
        if bad:
            first = next(k for k in ("country", *self.paths) if k in bad)
            self.paths.get(first, self.country).setFocus()
            return
        save_settings(self.path, v)
        args = [sys.executable.replace("pythonw", "python"), "-m", "worldveg.batch", *self.area.text().upper().replace(",", " ").split(),
                "--settings", str(self.path)]
        args += [] if self.installing.isChecked() else ["--no-install"]
        self.stopped, self.state = False, dict(done=0, total=1, part=0, text="Starting...", tiles={})
        self.log.clear()
        self.status.setText(self.state["text"])
        self.show_percent(0)
        self.map.show_state({}, 0)
        self.process = subprocess.Popen(
            args, cwd=config.ROOT, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, encoding="utf-8",
            errors="replace", env=dict(os.environ, PYTHONIOENCODING="utf-8"),
            **(dict(creationflags=subprocess.CREATE_NO_WINDOW) if os.name == "nt" else dict(start_new_session=True)))
        self.running(True)
        threading.Thread(target=self.read, args=(self.process,), daemon=True).start()

    def read(self, process):
        for line in process.stdout:
            self.arrived.emit("line", line.rstrip("\n"))
        self.arrived.emit("end", process.wait())

    def running(self, on):
        for w in self.inputs:
            w.setEnabled(not on)
        self.start_button.setEnabled(not on)
        self.stop_button.setEnabled(on)
        (self.stop_button if on else self.start_button).setFocus()
        for w in self.paths.values():
            w.setCursorPosition(0)

    def receive(self, kind, value):
        if kind == "line":
            self.log.appendPlainText(value)
            before = self.state["text"]
            self.show_percent(progress(value, self.state))
            if self.state["text"] != before:
                self.since = time.monotonic()
            self.show_status()
            self.map.show_state(self.state["tiles"], self.state["part"])
        elif kind == "countries":
            self.show_countries(value)
        elif kind == "bounds":
            self.bounds = value
            if not self.process:
                self.country_changed()
        elif kind == "no bounds":
            self.log.appendPlainText(f"Could not load the outlines of the countries: {value}")
        elif kind == "no countries":
            self.status.setText(f"Could not load the list of countries: {value}")
        else:
            self.finish(value)

    def show_status(self):
        """While there is nothing to count, the bar moves and the time goes, so that it does not look like a hang."""
        busy = self.state.get("busy", False)
        self.bar.setMaximum(0 if busy else 1000)
        spent = int(time.monotonic() - self.since)
        self.status.setText(self.state["text"] + (f"  {spent // 60}:{spent % 60:02d}" if busy else ""))

    def tick(self):
        if self.state.get("busy"):
            self.show_status()

    def finish(self, code):
        self.process = None
        self.state["busy"] = False
        self.bar.setMaximum(1000)
        self.running(False)
        if self.stopped or code:                         # the tile in work was not finished
            end_tile(self.state["tiles"], "waiting")
        else:
            self.show_percent(100)
        self.map.show_state(self.state["tiles"], 0)
        if code and not self.stopped:
            self.show_log(True)
        self.status.setText("Stopped. Finished tiles are kept: Build continues from here." if self.stopped
                            else "Done" if code == 0 else "Finished with errors: see the log below.")

    def stop(self):
        """Ends the queue with all the processes it started."""
        if self.process and self.process.poll() is None:
            self.stopped = True
            if os.name == "nt":
                subprocess.run(["taskkill", "/PID", str(self.process.pid), "/T", "/F"], capture_output=True,
                               creationflags=subprocess.CREATE_NO_WINDOW)
            else:
                os.killpg(self.process.pid, signal.SIGTERM)

    def open_packages(self):
        path = Path(self.paths["data"].text()) / "packages"
        if path.is_dir():
            QDesktopServices.openUrl(QUrl.fromLocalFile(str(path)))
        else:
            QMessageBox.information(self, "World Vegetation", "There are no finished packages yet.")

    def closeEvent(self, event):
        if self.process:
            answer = QMessageBox.question(self, "World Vegetation", "A build is running. Stop it and close?")
            if answer != QMessageBox.StandardButton.Yes:
                event.ignore()
                return
            self.stop()
        event.accept()


def main():
    if os.name == "nt":                                  # its own taskbar button and icon instead of Python's
        ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("worldveg.ui")
    app = QApplication(sys.argv[:1])
    app.setStyle("Fusion")
    app.setFont(QFont(["Segoe UI Variable Text", "Segoe UI", app.font().family()]))
    app.setWindowIcon(QIcon(str(ASSETS / "logo.svg")))
    hints = app.styleHints()
    paint = lambda *_: app.setStyleSheet(style(hints.colorScheme() == Qt.ColorScheme.Dark))
    hints.colorSchemeChanged.connect(paint)
    paint()
    window = App()
    window.show()
    return app.exec()


if __name__ == "__main__":
    sys.exit(main())
