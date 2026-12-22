"""Wall5Treet Player: offline desktop media player on the VLC engine (libVLC).
(c) 2026 Kayiira Tonny, Wall5Treet Corporations. Licence: GPL-3.0."""
import hashlib, json, os, random, subprocess, sys, re, tempfile, threading, time, traceback, urllib.request, zlib
from pathlib import Path

HERE = Path(__file__).resolve().parent
RUNTIME = HERE / "runtime"
if sys.platform == "win32" and RUNTIME.is_dir():
    dll = RUNTIME / "Library" / "bin"
    os.add_dll_directory(str(dll))
    os.environ["PATH"] = str(dll) + os.pathsep + os.environ.get("PATH", "")
    os.environ["QT_PLUGIN_PATH"] = str(RUNTIME / "Library" / "lib" / "qt6" / "plugins")
sys.path.insert(0, str(HERE))

from PySide6.QtCore import Qt, QEvent, QUrl, QTimer, QSettings, QRectF, QPoint, QPointF, QObject, Signal, QLockFile
from PySide6.QtNetwork import QLocalServer, QLocalSocket
from PySide6.QtGui import QAction, QKeySequence, QColor, QFont, QIcon, QPainter, QPalette, QPen, QPolygonF, QDesktopServices, QCursor, QLinearGradient, QPainterPath, QImage
from PySide6.QtWidgets import (QApplication, QMainWindow, QWidget, QVBoxLayout, QHBoxLayout, QStackedLayout, QPushButton, QLabel,
    QComboBox, QFileDialog, QInputDialog, QMenu, QMessageBox, QSizePolicy, QToolTip,
    QDialog, QFormLayout, QCheckBox, QSpinBox, QTextBrowser, QDialogButtonBox)
import effects
from effects import vlc

VERSION = "1.8.1"   # set by build.sh
AUTHOR, COMPANY = "Kayiira Tonny", "Wall5Treet Corporations"
REPO = ""         # "owner/name" on GitHub, set by build.sh; empty = no update check
BG, PANEL, LINE, GOLD, GREEN, INK, DIM = "#07110d", "#0e1c16", "#1f3a2e", "#f2b83b", "#2fd38a", "#f3efe2", "#7f9a8c"
MEDIA = set(("mp4 mkv avi mov wmv flv webm m4v mpg mpeg mpe ts m2ts mts 3gp 3g2 vob ogv asf rm rmvb divx f4v dat mxf "
             "mp3 m4a aac flac wav ogg oga opus wma ac3 eac3 dts amr aiff aif ape mka mid wv").split())
SUBS = {"srt", "vtt", "ass", "ssa", "sub"}
SPEEDS = [0.25, 0.5, 0.75, 1.0, 1.25, 1.5, 2.0, 3.0, 4.0]

def ext(p): return os.path.splitext(p)[1][1:].lower()
def natural(p): return [int(x) if x.isdigit() else x for x in re.split(r"(\d+)", os.path.basename(p).lower())]
def clock(ms):
    s = max(0, int(ms // 1000)); h, m, s = s // 3600, s % 3600 // 60, s % 60
    return f"{h}:{m:02}:{s:02}" if h else f"{m:02}:{s:02}"

def logo(g, x, y, k):
    """The Wall5Treet mark: two rising bars and a play triangle."""
    g.setPen(Qt.NoPen)
    g.setBrush(QColor(GREEN)); g.drawRect(QRectF(x, y + 11 * k, 4 * k, 10 * k))
    g.setBrush(QColor(GOLD)); g.drawRect(QRectF(x + 6 * k, y + 6 * k, 4 * k, 15 * k))
    g.setBrush(QColor(INK)); g.drawPolygon(QPolygonF([QPointF(x + 12 * k, y + k), QPointF(x + 21 * k, y + 11 * k), QPointF(x + 12 * k, y + 21 * k)]))

def glass(g, rect, radius, tint=(255, 255, 255), alpha=26, edge=70):
    """Frosted glass: a tinted translucent fill, a bright top sheen and a thin light edge."""
    path = QPainterPath(); path.addRoundedRect(rect, radius, radius)
    g.save(); g.setRenderHint(QPainter.Antialiasing); g.setPen(Qt.NoPen)
    g.setBrush(QColor(tint[0], tint[1], tint[2], alpha)); g.drawPath(path)
    sheen = QLinearGradient(rect.topLeft(), rect.bottomLeft())
    sheen.setColorAt(0, QColor(255, 255, 255, 70)); sheen.setColorAt(0.5, QColor(255, 255, 255, 8)); sheen.setColorAt(1, QColor(255, 255, 255, 22))
    g.setBrush(sheen); g.drawPath(path)
    rim = QLinearGradient(rect.topLeft(), rect.bottomLeft())
    rim.setColorAt(0, QColor(255, 255, 255, edge + 60)); rim.setColorAt(1, QColor(255, 255, 255, edge // 2))
    g.setPen(QPen(rim, 1.0)); g.setBrush(Qt.NoBrush)
    g.drawRoundedRect(rect.adjusted(0.5, 0.5, -0.5, -0.5), radius, radius); g.restore()

class GlassPanel(QWidget):
    """The floating control bar: frosted glass that shows a soft, blurred copy of the video behind it."""
    def __init__(self, parent, flags):
        super().__init__(parent, flags)
        self.cur = self.prev = None; self.mix = 1.0
        self.fade = QTimer(self, interval=30); self.fade.timeout.connect(self.step)
    def set_backdrop(self, img):
        self.prev, self.cur, self.mix = self.cur, img, 0.0 if img is not None and self.cur is not None else 1.0
        if self.mix < 1: self.fade.start()
        self.update()
    def step(self):
        self.mix = min(1.0, self.mix + 0.15); self.update()
        if self.mix >= 1: self.fade.stop(); self.prev = None
    def paintEvent(self, e):
        g = QPainter(self); g.setRenderHint(QPainter.SmoothPixmapTransform); g.setRenderHint(QPainter.Antialiasing)
        rect = QRectF(self.rect()); clip = QPainterPath(); clip.addRoundedRect(rect, 26, 26); g.setClipPath(clip)
        g.fillRect(rect, QColor(8, 16, 12, 170))
        if self.prev is not None and self.mix < 1: g.setOpacity(1 - self.mix); g.drawImage(rect, self.prev)
        if self.cur is not None: g.setOpacity(self.mix if self.prev is not None else 1.0); g.drawImage(rect, self.cur)
        g.setOpacity(1.0); g.fillRect(rect, QColor(8, 16, 12, 85)); g.setClipping(False); glass(g, rect, 26, (255, 255, 255), 18, 90)

class GlassMenus(QObject):
    """Menus get rounded, see-through corners (set before the menu is first shown)."""
    def eventFilter(self, obj, e):
        if e.type() == QEvent.Polish and isinstance(obj, QMenu) and obj.isWindow():
            obj.setWindowFlag(Qt.FramelessWindowHint, True); obj.setWindowFlag(Qt.NoDropShadowWindowHint, True)
            obj.setAttribute(Qt.WA_TranslucentBackground, True)
        return False

class Mark(QWidget):
    def __init__(self): super().__init__(); self.setFixedSize(26, 24)
    def paintEvent(self, e):
        g = QPainter(self); g.setRenderHint(QPainter.Antialiasing); logo(g, 2, 1, 1.05)

class Chart(QWidget):
    """Seek bar drawn as a market chart. The bar heights are decoration, fixed per file name."""
    sliderMoved = Signal(int)
    def __init__(self):
        super().__init__(); self.total, self.pos, self.down = 0, 0, False
        self.setFixedHeight(26); self.setMouseTracking(True); self.setCursor(Qt.PointingHandCursor); self.reseed("")
    def reseed(self, name):
        rng = random.Random(zlib.crc32(name.encode())); level = 0.5; self.levels = []
        for _ in range(240):
            move = rng.uniform(-0.16, 0.17); new = min(1.0, max(0.15, level + move))
            self.levels.append((new, new >= level)); level = new
        self.update()
    def setRange(self, a, b): self.total = b; self.update()
    def setValue(self, v): self.pos = v; self.update()
    def isSliderDown(self): return self.down
    def paintEvent(self, e):
        g = QPainter(self); g.setRenderHint(QPainter.Antialiasing); w, h = self.width(), self.height(); y = h / 2
        g.setPen(Qt.NoPen); g.setBrush(QColor(255, 255, 255, 60)); g.drawRoundedRect(QRectF(0, y - 2, w, 4), 2, 2)
        head = (w - 12) * self.pos / self.total + 6 if self.total else 6
        if self.total:
            g.setBrush(QColor(GOLD)); g.drawRoundedRect(QRectF(0, y - 2, head, 4), 2, 2)
            r = 7 if self.underMouse() or self.down else 5
            g.setBrush(QColor(0, 0, 0, 70)); g.drawEllipse(QPointF(head, y + 1), r + 1, r + 1)
            g.setBrush(QColor("#fff7e0")); g.drawEllipse(QPointF(head, y), r, r)
    def _at(self, x): return int(max(0, min(1, x / max(1, self.width()))) * self.total)
    def mousePressEvent(self, e):
        if e.button() == Qt.LeftButton and self.total:
            self.down = True; self.setValue(self._at(e.position().x())); self.sliderMoved.emit(self.pos)
    def mouseMoveEvent(self, e):
        if not self.total: return
        t = self._at(e.position().x()); QToolTip.showText(e.globalPosition().toPoint(), clock(t), self)
        if self.down: self.setValue(t); self.sliderMoved.emit(t)
    def mouseReleaseEvent(self, e): self.down = False

class Level(Chart):
    """Volume control: a thin line. Gold up to 100%, green above."""
    valueChanged = Signal(int)
    def __init__(self):
        super().__init__(); self.total = 200; self.setFixedSize(112, 24)
    def value(self): return self.pos
    def paintEvent(self, e):
        g = QPainter(self); g.setRenderHint(QPainter.Antialiasing); w, y = self.width(), self.height() / 2
        g.setPen(Qt.NoPen); g.setBrush(QColor(255, 255, 255, 60)); g.drawRoundedRect(QRectF(0, y - 2, w, 4), 2, 2)
        at = (w - 10) * self.pos / 200 + 5
        g.setBrush(QColor(GOLD if self.pos <= 100 else GREEN)); g.drawRoundedRect(QRectF(0, y - 2, at, 4), 2, 2)
        g.setBrush(QColor(255, 255, 255, 120)); g.drawRect(QRectF((w - 10) / 2 + 4.5, y - 5, 1, 10))      # the 100% mark
        g.setBrush(QColor("#fff7e0")); g.drawEllipse(QPointF(at, y), 5.5, 5.5)
    def mousePressEvent(self, e):
        if e.button() == Qt.LeftButton: self.down = True; self._set(e)
    def mouseMoveEvent(self, e):
        if self.down: self._set(e)
    def _set(self, e): v = self._at(e.position().x()); self.setValue(v); self.valueChanged.emit(v)

class Icon(QPushButton):
    """Round button with a hand-drawn symbol."""
    seconds = 10
    def __init__(self, kind, size=40):
        super().__init__(); self.kind = kind; self.setFixedSize(size, size); self.setFocusPolicy(Qt.NoFocus); self.setCursor(Qt.PointingHandCursor)
    def set_kind(self, kind): self.kind = kind; self.update()
    def paintEvent(self, e):
        g = QPainter(self); g.setRenderHint(QPainter.Antialiasing); s = self.width(); main = self.kind in ("play", "pause")
        hot, disc = self.underMouse(), QRectF(1, 1, s - 2, s - 2)
        if main: glass(g, disc, s / 2, (242, 184, 59), 215 if hot else 180, 120)
        else: glass(g, disc, s / 2, (255, 255, 255), 46 if hot else 26, 90 if hot else 60)
        g.setPen(Qt.NoPen)
        g.translate(s / 2, s / 2); g.scale(s / 40, s / 40); g.setPen(Qt.NoPen); g.setBrush(QColor(BG if main else INK))
        tri = lambda *pts: g.drawPolygon(QPolygonF([QPointF(x, y) for x, y in pts]))
        k = self.kind
        if k == "play": tri((-5, -9), (10, 0), (-5, 9))
        elif k == "pause": g.drawRect(QRectF(-7, -8, 5, 16)); g.drawRect(QRectF(2, -8, 5, 16))
        elif k == "stop": g.drawRect(QRectF(-6, -6, 12, 12))
        elif k in ("prev", "next"):
            if k == "prev": g.scale(-1, 1)
            tri((-7, -7), (4, 0), (-7, 7)); g.drawRect(QRectF(5, -7, 3, 14))
        elif k in ("back", "fwd"):
            g.setPen(QColor(INK)); g.setFont(QFont("Segoe UI", 9, QFont.Bold))
            g.drawText(QRectF(-20, -20, 40, 40), Qt.AlignCenter, ("-" if k == "back" else "+") + str(self.seconds))
        elif k in ("sound", "muted"):
            tri((-9, -4), (-4, -4), (2, -9), (2, 9), (-4, 4), (-9, 4))
            g.setPen(QPen(QColor(INK), 2))
            if k == "sound": g.drawArc(QRectF(-4, -7, 12, 14), -60 * 16, 120 * 16)
            else: g.drawLine(5, -4, 11, 4); g.drawLine(11, -4, 5, 4)
        elif k == "full":
            g.setPen(QPen(QColor(INK), 2.2))
            for x in (-1, 1):
                for y in (-1, 1): g.drawLine(x * 8, y * 8, x * 3, y * 8); g.drawLine(x * 8, y * 8, x * 8, y * 3)

class Updates(QObject):
    """Finds newer releases on GitHub and downloads their installer in the background."""
    result = Signal(object, bool)     # release details (or None), asked by the user
    progress = Signal(int)
    finished = Signal(str, str)       # installer path, error message

    def open(self, url):
        return urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": "Wall5Treet-Player"}), timeout=20)
    def check(self, asked):
        def work():
            try:
                with self.open(f"https://api.github.com/repos/{REPO}/releases/latest") as r: data = json.load(r)
                asset = next((a for a in data.get("assets", []) if str(a.get("name", "")).endswith("Setup.exe")), {})
                self.result.emit({"version": str(data["tag_name"]).lstrip("v"), "page": str(data["html_url"]),
                    "url": str(asset.get("browser_download_url", "")), "size": int(asset.get("size", 0)), "digest": str(asset.get("digest") or "")}, asked)
            except Exception:
                self.result.emit(None, asked)
        threading.Thread(target=work, daemon=True).start()
    def download(self, release):
        def work():
            try:
                url, size = release["url"], release["size"]
                if not url.startswith(f"https://github.com/{REPO}/releases/download/"): raise ValueError("unexpected download address")
                path = os.path.join(tempfile.mkdtemp(prefix="wall5treet-"), f"Wall5Treet-Setup-{'.'.join(map(str, number(release['version'])))}.exe")
                check, got, shown = hashlib.sha256(), 0, -1
                with self.open(url) as r, open(path, "wb") as f:
                    while chunk := r.read(65536):
                        f.write(chunk); check.update(chunk); got += len(chunk)
                        percent = min(99, got * 100 // max(1, size))
                        if percent != shown: shown = percent; self.progress.emit(percent)
                if got != size: raise ValueError("the download was cut off")
                if release["digest"].startswith("sha256:") and release["digest"][7:] != check.hexdigest(): raise ValueError("the file is damaged")
                self.finished.emit(path, "")
            except Exception as e:
                self.finished.emit("", str(e))
        threading.Thread(target=work, daemon=True).start()

def number(v): return tuple(int(x) for x in re.findall(r"\d+", v))

class Art(QWidget):
    """Shown when there is no picture: before anything is opened, and while music plays."""
    name = ""
    def paintEvent(self, e):
        g = QPainter(self); g.fillRect(self.rect(), QColor("black")); g.setRenderHint(QPainter.Antialiasing)
        w, h = self.width(), self.height(); logo(g, w / 2 - 42, h / 2 - 104, 4)
        g.setPen(QColor(INK)); g.setFont(QFont("Segoe UI", 22, QFont.Bold))
        g.drawText(QRectF(20, h / 2 + 4, w - 40, 40), Qt.AlignCenter, g.fontMetrics().elidedText(self.name or "Drop a movie or song here", Qt.ElideMiddle, w - 40))
        if not self.name:
            g.setPen(QColor(DIM)); g.setFont(QFont("Segoe UI", 11)); g.drawText(QRectF(0, h / 2 + 48, w, 26), Qt.AlignCenter, "or press Ctrl+O to open files")

class Surface(QWidget):
    """A plain native window that VLC draws the video into, using the graphics card."""
    def __init__(self):
        super().__init__(); self.setAttribute(Qt.WA_DontCreateNativeAncestors); self.setAttribute(Qt.WA_NativeWindow)
        self.setAttribute(Qt.WA_OpaquePaintEvent); self.setMouseTracking(True)
    def paintEvent(self, e): QPainter(self).fillRect(self.rect(), QColor("black"))

class Note(QWidget):
    """The player's own on-screen message: a small window over the top left of the picture."""
    BARS = 20
    def __init__(self, parent):
        super().__init__(parent, Qt.Tool | Qt.FramelessWindowHint | Qt.WindowDoesNotAcceptFocus | Qt.WindowTransparentForInput)
        self.setAttribute(Qt.WA_ShowWithoutActivating); self.setAttribute(Qt.WA_TranslucentBackground)
        self.text, self.level = "", None
        self.setFont(QFont("Segoe UI", 12, QFont.DemiBold))
        self.timer = QTimer(self, singleShot=True); self.timer.timeout.connect(self.hide)
    def message(self, text, ms, level, widest):
        self.text, self.level = text, level
        need = self.fontMetrics().horizontalAdvance(text) + 36
        if level is not None: need = max(need, self.BARS * 7 + 32)
        self.resize(max(80, min(need, widest)), 40 if level is None else 70)
        self.timer.start(ms); self.update()
    def paintEvent(self, e):
        g = QPainter(self); w, h = self.width(), self.height()
        glass(g, QRectF(self.rect()), 16, (10, 24, 18), 150, 90); g.setPen(QColor(INK))
        g.drawText(QRectF(18, 0, w - 30, 40), Qt.AlignVCenter | Qt.AlignLeft, g.fontMetrics().elidedText(self.text, Qt.ElideMiddle, w - 30))
        if self.level is None: return
        for i in range(self.BARS):
            bar, step = 4 + i * 0.9, (i + 1) * 200 / self.BARS
            on = GREEN if step > 100 else GOLD
            g.fillRect(QRectF(18 + i * 7, h - 10 - bar, 5, bar), QColor(on if step - 5 <= self.level else LINE))

class Screen(QWidget):
    clicked, doubled, wheeled, moved, resized, menu = Signal(), Signal(), Signal(int), Signal(), Signal(), Signal()
    def __init__(self):
        super().__init__(); self.setMouseTracking(True)
        self.stack = QStackedLayout(self); self.stack.setContentsMargins(0, 0, 0, 0)
        self.surface, self.art = Surface(), Art(); self.art.setMouseTracking(True)
        self.stack.addWidget(self.art); self.stack.addWidget(self.surface)
        self.single = QTimer(self, singleShot=True, interval=250); self.single.timeout.connect(self.clicked)
    def show_video(self, on): self.stack.setCurrentWidget(self.surface if on else self.art)
    def show_art(self, name): self.art.name = name; self.art.update(); self.show_video(False)
    def resizeEvent(self, e): super().resizeEvent(e); self.resized.emit()
    def mouseReleaseEvent(self, e):
        if e.button() == Qt.LeftButton and not getattr(self, "skip", False): self.single.start()
        self.skip = False
    def mouseDoubleClickEvent(self, e): self.single.stop(); self.skip = True; self.doubled.emit()
    def mouseMoveEvent(self, e): self.moved.emit()
    def contextMenuEvent(self, e): self.single.stop(); self.menu.emit()
    def wheelEvent(self, e): self.wheeled.emit(5 if e.angleDelta().y() > 0 else -5)

# ---- the right-click menu in Windows Explorer
MENU_VERBS = [("Wall5Treet.Play", "Play with Wall5Treet Player", ""),
              ("Wall5Treet.Enqueue", "Add to Wall5Treet Player's Playlist", "--enqueue ")]

def explorer_menu(on):
    """Add or remove the two entries for the current user (no administrator rights needed).
    Written again at every start, so the path stays right if the program is moved."""
    exe = HERE / "Wall5Treet Player.exe"
    if sys.platform != "win32" or not exe.is_file(): return
    import ctypes, winreg
    places = [rf"Software\Classes\SystemFileAssociations\.{e}\shell" for e in sorted(MEDIA)] + [r"Software\Classes\Directory\shell"]
    for place in places:
        for verb, label, flag in MENU_VERBS:
            key = place + "\\" + verb
            try:
                if on:
                    with winreg.CreateKey(winreg.HKEY_CURRENT_USER, key) as k:
                        winreg.SetValueEx(k, "MUIVerb", 0, winreg.REG_SZ, label)
                        winreg.SetValueEx(k, "Icon", 0, winreg.REG_SZ, f'"{exe}",0')
                        winreg.SetValueEx(k, "MultiSelectModel", 0, winreg.REG_SZ, "Player")   # allow many selected files
                    with winreg.CreateKey(winreg.HKEY_CURRENT_USER, key + r"\command") as k:
                        winreg.SetValueEx(k, "", 0, winreg.REG_SZ, f'"{exe}" {flag}"%1"')
                else:
                    for gone in (key + r"\command", key):
                        try: winreg.DeleteKey(winreg.HKEY_CURRENT_USER, gone)
                        except FileNotFoundError: pass
            except OSError: pass      # a locked-down PC: the player still works without the menu
    ctypes.windll.shell32.SHChangeNotify(0x08000000, 0, None, None)

# ---- one window only: later launches hand their files to the first
class SingleInstance(QObject):
    received = Signal(list, bool)     # paths, add to the playlist instead of replacing
    def __init__(self):
        super().__init__()
        self.name = "Wall5TreetPlayer-" + re.sub(r"\W", "", os.environ.get("USERNAME") or os.environ.get("USER") or "user")
        self.lock = QLockFile(os.path.join(tempfile.gettempdir(), self.name + ".lock")); self.lock.setStaleLockTime(0)
        self.server = None
    def first(self):
        """True for the copy that owns the window. The lock decides, even when many start at once."""
        if not self.lock.tryLock(0): return False
        QLocalServer.removeServer(self.name)
        self.server = QLocalServer(self); self.server.setSocketOptions(QLocalServer.UserAccessOption)
        self.server.newConnection.connect(self.accept); self.server.listen(self.name)
        return True
    def accept(self):
        while (socket := self.server.nextPendingConnection()):
            socket.readyRead.connect(lambda s=socket: self.read(s)); socket.disconnected.connect(socket.deleteLater)
            self.read(socket)
    def read(self, socket):
        if not socket.canReadLine(): return
        try:
            data = json.loads(bytes(socket.readLine()).decode("utf-8"))
            paths, enqueue = [p for p in data["paths"] if isinstance(p, str)], bool(data["enqueue"])
        except (ValueError, KeyError, TypeError): return
        socket.write(b"ok\n"); socket.flush()
        self.received.emit(paths, enqueue)
    def send(self, paths, enqueue):
        """Hand over to the running player. False if it does not answer."""
        if sys.platform == "win32":
            import ctypes
            ctypes.windll.user32.AllowSetForegroundWindow(-1)     # let the running window come to the front
        message = (json.dumps({"paths": paths, "enqueue": enqueue}) + "\n").encode("utf-8")
        end = time.monotonic() + 30                           # it may still be starting up
        while time.monotonic() < end:
            socket = QLocalSocket(); socket.connectToServer(self.name)
            if socket.waitForConnected(200):
                socket.write(message); socket.flush()
                while not socket.canReadLine() and time.monotonic() < end:
                    if not socket.waitForReadyRead(500) and socket.state() != QLocalSocket.ConnectedState: break
                return socket.canReadLine()
            time.sleep(0.1)
        return False
    def close(self):
        if self.server: self.server.close(); self.server = None; self.lock.unlock()

def has_media(path):
    if "://" in path: return True
    if os.path.isdir(path): return any(ext(f) in MEDIA for _, _, files in os.walk(path) for f in files)
    return os.path.isfile(path) and ext(path) not in SUBS

class Player(QMainWindow):
    floater = note = single = None
    def __init__(self):
        super().__init__()
        self.incoming, self.incoming_play, self.last_play = [], False, -10.0
        self.gather = QTimer(self, singleShot=True, interval=400); self.gather.timeout.connect(self.take_incoming)
        self.setWindowTitle("Wall5Treet Player"); self.resize(1150, 720); self.setMinimumSize(900, 520); self.setAcceptDrops(True)
        self.store = QSettings("Wall5Treet", "Player")
        self.files, self.index, self.a, self.b = [], -1, None, None
        self.loop, self.shuffle, self.pending_resume, self.full = 0, False, 0, False
        self.offer_time, self.effects_window = 0, None
        self.volume, self.muted, self.angle, self.zoom, self.aspect = 80, False, 0, 100, "fit"
        self.length, self.sub_delay, self.sub_file, self.started, self.ended, self.was_playing = 0, 0, "", False, False, False
        self.cursor_at = QCursor.pos()
        self.screen = Screen(); self.note = Note(self)
        self.engine, self.fx = effects.Engine(), effects.Effects(self.store)
        self.release, self.installer, self.downloading = None, "", False
        self.updates = Updates(self); self.updates.result.connect(self.on_update)
        self.updates.progress.connect(self.on_download); self.updates.finished.connect(self.on_downloaded)
        self.snap = os.path.join(tempfile.gettempdir(), f"Wall5Treet-glass-{os.getpid()}.png")
        self.build_ui(); self.build_menus(); self.build_offer(); self.float_bar(True)
        self.glass = QTimer(self, interval=700); self.glass.timeout.connect(self.glass_tick); self.glass.start()
        self.build_engine()
        self.screen.resized.connect(self.fit_picture)
        self.screen.clicked.connect(self.toggle); self.screen.doubled.connect(self.toggle_full)
        self.screen.menu.connect(lambda: self.main_menu.popup(QCursor.pos()))
        self.screen.wheeled.connect(lambda d: self.set_volume(self.vol.value() + d)); self.screen.moved.connect(self.wake)
        self.idle = QTimer(self, singleShot=True, interval=2500); self.idle.timeout.connect(self.hide_controls)
        self.saver = QTimer(self, interval=5000); self.saver.timeout.connect(self.save_position); self.saver.start()
        self.poller = QTimer(self, interval=200); self.poller.timeout.connect(self.poll); self.poller.start()
        self.rebuild = QTimer(self, singleShot=True, interval=350); self.rebuild.timeout.connect(self.restart_engine)
        self.apply_preferences()
        self.set_volume(int(self.store.value("volume", 80)) if self.pref("remember_volume") else 80, quiet=True)

    # the VLC engine
    def engine_options(self):
        out = ["--avcodec-hw=" + ("any" if self.pref("hardware") else "none"),
               f"--sub-text-scale={max(10, min(500, self.pref('sub_size') * 100 // 24))}",
               f"--freetype-color={int(self.pref('sub_colour')[1:], 16)}", "--freetype-font=Segoe UI",
               "--no-osd", "--no-snapshot-preview"]   # subtitles match the player; no VLC pop-ups (the glass takes small snapshots)
        if not self.pref("auto_subs"): out.append("--no-sub-autodetect-file")
        return out + self.fx.options(self.angle)
    def build_engine(self):
        made = self.engine.build(self.engine_options(), int(self.screen.surface.winId()))
        if made: self.fx.apply(self.engine.mp)
        return made
    @property
    def mp(self): return self.engine.mp
    def restart_engine(self):
        """Apply settings VLC only reads at start, carrying on from the same place."""
        if self.engine_options() == self.engine.options: return
        active = self.index >= 0 and self.mp.get_state() in (vlc.State.Playing, vlc.State.Paused, vlc.State.Opening, vlc.State.Buffering)
        at, paused = max(0, self.mp.get_time()), self.mp.get_state() == vlc.State.Paused
        self.build_engine()
        if active: self.start(self.files[self.index], at, paused)
    def effects_changed(self):
        self.fx.save(); self.fx.apply(self.mp); self.rebuild.start()   # short pause, so several clicks restart once

    def button(self, row, widget, slot, tip=""):
        widget.clicked.connect(lambda *_: slot()); widget.setToolTip(tip); row.addWidget(widget); return widget
    def chip(self, text):
        b = QPushButton(text); b.setObjectName("chip"); b.setFocusPolicy(Qt.NoFocus); b.setCursor(Qt.PointingHandCursor); return b

    def build_ui(self):
        root = QWidget(); box = QVBoxLayout(root); box.setContentsMargins(0, 0, 0, 0); box.setSpacing(0)
        self.head = QWidget(); self.head.setObjectName("head"); head = QHBoxLayout(self.head); head.setContentsMargins(14, 7, 12, 7)
        head.addWidget(Mark()); brand = QLabel(f'WALL<span style="color:{GOLD}">5</span>TREET'); brand.setObjectName("brand"); head.addWidget(brand)
        self.title = QLabel(""); self.title.setObjectName("title"); self.title.setAlignment(Qt.AlignCenter)
        self.title.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Preferred); head.addWidget(self.title, 1)
        self.update_btn = self.button(head, self.chip(""), self.update_action, "Get the new version"); self.update_btn.hide()
        self.button(head, self.chip("Open"), self.open_files, "Open files (Ctrl+O)")
        self.menu_btn = self.chip("Menu"); head.addWidget(self.menu_btn); box.addWidget(self.head)
        box.addWidget(self.screen, 1)
        self.bar = QWidget(); self.bar.setObjectName("bar"); bar = QVBoxLayout(self.bar); bar.setContentsMargins(16, 6, 16, 12); bar.setSpacing(8)
        top = QHBoxLayout(); top.setSpacing(12); self.now = QLabel("00:00"); self.total = QLabel("00:00")
        for label in (self.now, self.total): label.setObjectName("time")
        self.seek = Chart(); self.seek.sliderMoved.connect(self.go)
        top.addWidget(self.now, 0, Qt.AlignBottom); top.addWidget(self.seek, 1); top.addWidget(self.total, 0, Qt.AlignBottom); bar.addLayout(top)
        row = QHBoxLayout(); row.setSpacing(0)
        left, mid, right = (QHBoxLayout() for _ in range(3))
        self.loop_btn = self.button(left, self.chip("Repeat: off"), self.cycle_loop, "Repeat (L)")
        self.shuffle_btn = self.button(left, self.chip("Shuffle"), self.toggle_shuffle, "Shuffle (R)")
        self.ab_btn = self.button(left, self.chip("A-B"), self.ab, "Repeat a section (A)")
        self.speed = QComboBox(); self.speed.addItems([f"{s:g}x" for s in SPEEDS]); self.speed.setCurrentIndex(3)
        self.speed.setFocusPolicy(Qt.NoFocus); self.speed.currentIndexChanged.connect(lambda i: self.mp.set_rate(SPEEDS[i])); left.addWidget(self.speed); left.addStretch(1)
        self.button(mid, Icon("stop", 34), self.stop, "Stop (S)")
        self.button(mid, Icon("prev"), lambda: self.step(-1), "Previous (P)")
        self.back_btn = self.button(mid, Icon("back"), lambda: self.skip(-1), "Back (Left)")
        self.play_btn = self.button(mid, Icon("play", 54), self.toggle, "Play / pause (Space)")
        self.fwd_btn = self.button(mid, Icon("fwd"), lambda: self.skip(1), "Forward (Right)")
        self.button(mid, Icon("next"), lambda: self.step(1), "Next (N)")
        right.addStretch(1); self.mute_btn = self.button(right, Icon("sound", 34), self.mute, "Mute (M)")
        self.vol = Level(); self.vol.valueChanged.connect(self.set_volume); right.addWidget(self.vol)
        self.vol_text = QLabel(); self.vol_text.setObjectName("time"); self.vol_text.setFixedWidth(44); right.addWidget(self.vol_text)
        self.button(right, Icon("full", 34), self.toggle_full, "Full screen (F)")
        row.addLayout(left, 1); row.addLayout(mid); row.addLayout(right, 1)
        bar.addLayout(row); box.addWidget(self.bar); self.setCentralWidget(root); self.box = box
        self.bar.setAttribute(Qt.WA_StyledBackground); self.bar.setAttribute(Qt.WA_NoMousePropagation)

    def act(self, menu, text, slot, key=None):
        a = QAction(text, self); a.triggered.connect(lambda *_: slot())
        if key:
            a.setShortcuts([QKeySequence(k) for k in ([key] if isinstance(key, str) else key)])
            a.setShortcutContext(Qt.WindowShortcut); self.addAction(a)  # keep working when the menu bar is hidden
        menu.addAction(a); return a

    def build_menus(self):
        main = self.main_menu = QMenu(self); self.menu_btn.setMenu(main)
        m = main.addMenu("&Media")
        self.act(m, "Open files...", self.open_files, "Ctrl+O"); self.act(m, "Open folder...", self.open_folder, "Ctrl+F")
        self.act(m, "Open network stream...", self.open_url, "Ctrl+N")
        self.recent_menu = m.addMenu("Open recent"); self.recent_menu.aboutToShow.connect(self.fill_recent)
        self.act(m, "Quit", self.close, "Ctrl+Q")
        m = main.addMenu("&Playback")
        for text, slot, key in [("Play / pause", self.toggle, ["Space", "K"]), ("Stop", self.stop, "S"), ("Next", lambda: self.step(1), "N"),
                ("Previous", lambda: self.step(-1), "P"), ("Jump back", lambda: self.skip(-1), "Left"),
                ("Jump forward", lambda: self.skip(1), "Right"), ("Slower", lambda: self.change_speed(-1), "["),
                ("Faster", lambda: self.change_speed(1), "]"), ("Repeat", self.cycle_loop, "L"), ("Shuffle", self.toggle_shuffle, "R"),
                ("Repeat a section (A-B)", self.ab, "A")]: self.act(m, text, slot, key)
        m = main.addMenu("&Audio")
        self.audio_menu = m.addMenu("Audio track"); self.act(m, "Next audio track", self.next_audio, "B")
        self.act(m, "Volume up", lambda: self.set_volume(self.vol.value() + 5), "Up")
        self.act(m, "Volume down", lambda: self.set_volume(self.vol.value() - 5), "Down"); self.act(m, "Mute", self.mute, "M")
        m = main.addMenu("&Video")
        self.act(m, "Full screen", self.toggle_full, "F"); self.act(m, "Leave full screen", self.leave_full, "Esc")
        am = m.addMenu("Aspect ratio")
        for text, mode in [("Fit", "fit"), ("Fill (crop)", "fill"), ("Stretch", "stretch")]:
            self.act(am, text, lambda mode=mode: self.set_view(mode=mode))
        self.act(m, "Rotate", lambda: self.set_view(angle=(self.angle + 90) % 360), "Ctrl+R")
        self.act(m, "Take snapshot", self.snapshot, "Shift+S")
        m = main.addMenu("&Subtitles")
        self.act(m, "Add subtitle file...", self.open_sub); self.track_menu = m.addMenu("Track inside the file")
        self.act(m, "Next subtitle", self.next_subtitle, "V")
        self.act(m, "Earlier", lambda: self.delay(-500), "G"); self.act(m, "Later", lambda: self.delay(500), "H")
        self.act(m, "Bigger text", lambda: self.sub_size(2), "Ctrl+Up"); self.act(m, "Smaller text", lambda: self.sub_size(-2), "Ctrl+Down")
        self.queue_menu = main.addMenu("Queue"); self.queue_menu.aboutToShow.connect(self.fill_queue)
        main.addSeparator()
        self.act(main, "Audio and video effects...", self.open_effects, "Ctrl+E")
        self.act(main, "Preferences...", self.preferences, "Ctrl+P")
        if REPO:
            self.act(main, "Check for updates", lambda: self.updates.check(True))
            auto = QAction("Check for updates at start", self, checkable=True)
            auto.setChecked(self.store.value("updates", True, type=bool)); auto.toggled.connect(lambda on: self.store.setValue("updates", on)); main.addAction(auto)
            if self.store.value("updates", True, type=bool) and "--selftest" not in sys.argv: QTimer.singleShot(3000, lambda: self.updates.check(False))
        self.act(main, "About", self.about)

    def about(self):
        d = QDialog(self); d.setWindowTitle("About Wall5Treet Player"); d.resize(520, 480); box = QVBoxLayout(d)
        text = QTextBrowser(); text.setOpenExternalLinks(True); box.addWidget(text)
        text.setHtml(f"""<h2>WALL<span style="color:{GOLD}">5</span>TREET Player</h2>
            <p>Version {VERSION}<br>A free, offline media player.</p>
            <p><b>Developer:</b> {AUTHOR}<br><b>Company:</b> {COMPANY}<br>&copy; 2026 {AUTHOR}, {COMPANY}</p>
            <h3>Acknowledgements</h3><p>Wall5Treet Player is built on the work of these free software projects:</p>
            <ul><li><b>VLC / libVLC</b> (VideoLAN) &ndash; the playback engine, including FFmpeg and dav1d</li><li><b>python-vlc</b></li>
            <li><b>Qt</b> and <b>Qt for Python (PySide6)</b> &ndash; the window and controls</li><li><b>Python</b></li>
            <li><b>conda-forge</b> &ndash; packaged builds of the above</li><li><b>MinGW-w64</b> and <b>NSIS</b> &ndash; launcher and installer</li></ul>
            <p>These projects belong to their own authors and do not endorse this player.</p>
            <h3>Licence</h3><p>Free software under the GNU General Public License version 3. It comes with no warranty.
            You may share and change it under that licence. The source code is at
            <a style="color:{GOLD}" href="https://github.com/{REPO}">github.com/{REPO}</a>, and the licences of
            bundled components are in the <i>licenses</i> folder of the installation.</p>""")
        buttons = QDialogButtonBox(QDialogButtonBox.Close); buttons.rejected.connect(d.reject); box.addWidget(buttons); d.exec()

    # preferences and effects
    DEFAULTS = {"resume": "ask", "skip": 10, "auto_subs": True, "remember_volume": True, "pause_minimised": False,
                "sub_size": 24, "sub_colour": "#ffffff", "hide_after": 3, "hardware": True, "explorer_menu": True}
    def pref(self, name):
        d = self.DEFAULTS[name]; return self.store.value(name, d, type=type(d))
    def apply_preferences(self):
        Icon.seconds = self.pref("skip"); self.back_btn.update(); self.fwd_btn.update(); self.rebuild.start()
        explorer_menu(self.pref("explorer_menu"))
    def skip(self, direction): self.jump(direction * self.pref("skip") * 1000)
    def preferences(self):
        d = QDialog(self); d.setWindowTitle("Preferences"); d.setMinimumWidth(460); form = QFormLayout(d)
        def combo(name, choices):
            c = QComboBox(); [c.addItem(label, value) for label, value in choices]; c.setCurrentIndex(max(0, c.findData(self.pref(name)))); return c
        def check(name, text):
            c = QCheckBox(text); c.setChecked(self.pref(name)); return c
        def spin(name, low, high, suffix):
            c = QSpinBox(); c.setRange(low, high); c.setSuffix(suffix); c.setValue(self.pref(name)); return c
        fields = {"resume": combo("resume", [("Start again, and offer a Continue button", "ask"), ("Continue automatically", "always"), ("Always start from the beginning", "never")]),
            "skip": spin("skip", 3, 90, " seconds"), "hide_after": spin("hide_after", 1, 15, " seconds"),
            "remember_volume": check("remember_volume", "Remember the volume"), "pause_minimised": check("pause_minimised", "Pause video when the window is minimised"),
            "auto_subs": check("auto_subs", "Load subtitle files with the same name"), "sub_size": spin("sub_size", 12, 60, " pt"),
            "sub_colour": combo("sub_colour", [("White", "#ffffff"), ("Yellow", "#ffe14d"), ("Green", "#7dffb0")]),
            "hardware": check("hardware", "Use the graphics card to decode video (recommended)"),
            "explorer_menu": check("explorer_menu", "Show Play and Add to Playlist when right-clicking files and folders")}
        for label, name in [("When reopening a video", "resume"), ("Jump buttons move", "skip"), ("Full screen controls hide after", "hide_after"),
                            ("Sound", "remember_volume"), ("Window", "pause_minimised"), ("Subtitles", "auto_subs"), ("Subtitle size", "sub_size"),
                            ("Subtitle colour", "sub_colour"), ("Performance", "hardware"), ("Windows menu", "explorer_menu")]:
            form.addRow(label, fields[name])
        forget = QPushButton("Forget remembered positions"); form.addRow("Privacy", forget)
        def clear_positions():
            self.store.remove("pos"); self.hide_offer(); forget.setText("Positions forgotten"); forget.setEnabled(False)
        forget.clicked.connect(clear_positions)
        buttons = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel); buttons.accepted.connect(d.accept); buttons.rejected.connect(d.reject); form.addRow(buttons)
        if d.exec() != QDialog.Accepted: return
        for name, w in fields.items():
            self.store.setValue(name, w.currentData() if isinstance(w, QComboBox) else w.isChecked() if isinstance(w, QCheckBox) else w.value())
        self.apply_preferences()
    def open_effects(self):
        if not self.effects_window: self.effects_window = effects.Dialog(self)
        self.effects_window.refresh(); self.effects_window.show(); self.effects_window.raise_()

    # the Continue offer: a row of the control bar, because nothing can be drawn over VLC's video window
    def build_offer(self):
        self.offer = QWidget(); row = QHBoxLayout(self.offer); row.setContentsMargins(0, 0, 0, 0); row.addStretch(1)
        self.offer_btn = self.button(row, self.chip(""), self.resume, "Continue where you stopped (C)")
        self.button(row, self.chip("Start over"), self.hide_offer); row.addStretch(1)
        self.bar.layout().insertWidget(0, self.offer)
        self.offer.hide(); self.offer_timer = QTimer(self, singleShot=True, interval=15000); self.offer_timer.timeout.connect(self.hide_offer)
        a = QAction("Continue", self); a.setShortcut("C"); a.triggered.connect(lambda *_: self.resume()); self.addAction(a)
    def show_offer(self, t):
        self.offer_time = t; self.offer_btn.setText("▶  Continue from " + clock(t))
        self.offer.show(); self.offer_timer.start(); self.wake(); QTimer.singleShot(0, self.place_controls)
    def hide_offer(self):
        self.offer_time = 0; self.offer.hide(); self.offer_timer.stop(); QTimer.singleShot(0, self.place_controls)
    def resume(self):
        if self.offer_time: t = self.offer_time; self.hide_offer(); self.go(t)

    # full screen controls: a small window floating over the video, as VLC does it
    def place_controls(self):
        if not self.floater: return
        area = self.screen.rect(); origin = self.screen.mapToGlobal(area.topLeft())
        w = min(area.width() - 40, 1040); self.bar.layout().activate(); h = self.bar.sizeHint().height()
        self.floater.setGeometry(origin.x() + (area.width() - w) // 2, origin.y() + area.height() - h - 24, w, h)
    def glass_tick(self):
        """Once in a while, take a tiny picture of the video; the bar shows it blurred."""
        if not self.floater or self.floater.isHidden() or self.isMinimized(): return
        if self.index < 0 or not self.mp.has_vout(): return self.floater.set_backdrop(None)
        try: self.mp.video_take_snapshot(0, self.snap, 160, 0)
        except Exception: return
        QTimer.singleShot(200, self.glass_load)
    def glass_load(self):
        if not self.floater or not os.path.isfile(self.snap): return
        shot = QImage(self.snap)
        if shot.isNull(): return
        origin = self.screen.mapToGlobal(QPoint(0, 0)); bar = self.floater.geometry().translated(-origin)
        sw, sh = self.screen.width(), self.screen.height(); vw, vh = shot.width(), shot.height()
        if self.aspect in ("stretch", "fill"): pic = QRectF(0, 0, sw, sh)
        else:
            k = min(sw / vw, sh / vh); pic = QRectF((sw - vw * k) / 2, (sh - vh * k) / 2, vw * k, vh * k)
        small = 8; canvas = QImage(max(2, bar.width() // small), max(2, bar.height() // small), QImage.Format_ARGB32); canvas.fill(QColor(0, 0, 0))
        g = QPainter(canvas); g.setRenderHint(QPainter.SmoothPixmapTransform)
        g.drawImage(QRectF((pic.x() - bar.x()) / small, (pic.y() - bar.y()) / small, pic.width() / small, pic.height() / small), shot); g.end()
        for _ in range(2):     # blur: shrink and grow again
            canvas = canvas.scaled(max(2, canvas.width() // 3), max(2, canvas.height() // 3), Qt.IgnoreAspectRatio, Qt.SmoothTransformation)
        self.floater.set_backdrop(canvas)
    def show_controls(self):
        """The controls float over the picture in a window of frosted glass."""
        self.idle.setInterval(self.pref("hide_after") * 1000); self.place_controls(); self.floater.show()
        self.idle.start()
    def showEvent(self, e):
        super().showEvent(e)
        if self.floater and not self.full: QTimer.singleShot(0, self.show_controls)
    def float_bar(self, on):
        if on and self.floater: return
        if on:
            self.floater = GlassPanel(self, Qt.Tool | Qt.FramelessWindowHint | Qt.WindowDoesNotAcceptFocus)
            self.floater.setAttribute(Qt.WA_ShowWithoutActivating); self.floater.setAttribute(Qt.WA_TranslucentBackground)
            hold = QVBoxLayout(self.floater); hold.setContentsMargins(0, 0, 0, 0); self.box.removeWidget(self.bar); hold.addWidget(self.bar)
        else:
            self.box.addWidget(self.bar)
            if self.floater: self.floater.hide(); self.floater.deleteLater(); self.floater = None
        self.bar.setProperty("floating", on); self.bar.style().unpolish(self.bar); self.bar.style().polish(self.bar); self.bar.show()

    # updates: the start-up check only shows a button; nothing is downloaded until the user agrees
    def on_update(self, release, asked):
        if release and number(release["version"]) > number(VERSION):
            if not self.downloading and not self.installer:
                self.release = release; self.update_btn.setText(f"Update {release['version']} available"); self.update_btn.show()
            if asked: self.update_action()
        elif asked:
            QMessageBox.information(self, "Updates", "You have the newest version." if release else "Could not check. Connect to the internet and try again.")
    def update_action(self):
        if self.installer: return self.offer_install()
        if self.downloading: return QMessageBox.information(self, "Update", "The update is downloading. You can keep watching.")
        r = self.release
        if not r: return
        if not r["url"]:   # no installer attached to the release: show its page instead
            if r["page"].startswith(f"https://github.com/{REPO}/"): QDesktopServices.openUrl(QUrl(r["page"]))
            return
        if QMessageBox.question(self, "Update available", f"Version {r['version']} is available ({r['size'] / 1048576:.0f} MB). You have {VERSION}.\n"
                "Download it now? You can keep watching while it downloads.") != QMessageBox.Yes: return
        self.downloading = True; self.on_download(0); self.updates.download(r)
    def on_download(self, percent): self.update_btn.setText(f"Downloading update {percent}%")
    def on_downloaded(self, path, error):
        self.downloading = False
        if error:
            self.update_btn.setText(f"Update {self.release['version']} available")
            self.say("Update download failed: " + error, 6000); return
        self.installer = path; self.update_btn.setText("Install update"); self.say("Update downloaded", 4000)
        if not self.full: self.offer_install()
    def offer_install(self):
        if QMessageBox.question(self, "Update ready", "The update has downloaded. Install it now?\nThe player will close and the installer will open.") != QMessageBox.Yes: return
        command = f'"{self.installer}"'
        if (HERE / "Uninstall.exe").is_file(): command += f" /D={HERE}"   # NSIS: same folder; must be last and unquoted
        try: subprocess.Popen(command)
        except OSError as e:
            self.installer = ""; self.update_btn.setText(f"Update {self.release['version']} available")
            return QMessageBox.warning(self, "Update", f"The installer could not start: {e}")
        self.close()

    def fill_queue(self):
        m = self.queue_menu; m.clear()
        if not self.files: m.addAction("Nothing queued").setEnabled(False); return
        first = max(0, self.index - 5)
        for i in range(first, min(len(self.files), first + 25)):
            a = m.addAction(self.name_of(self.files[i]).replace("&", "&&"), lambda i=i: self.play(i)); a.setCheckable(True); a.setChecked(i == self.index)
        m.addSeparator(); m.addAction("Clear queue", self.clear)
    def name_of(self, p): return p.split("/")[-1] if "://" in p else os.path.basename(p)

    # files
    def add(self, paths, start=True):
        found, subs = [], []
        for p in paths:
            if "://" in p: found.append(p)
            elif os.path.isdir(p):
                found += sorted((os.path.join(d, f) for d, _, fs in os.walk(p) for f in fs if ext(f) in MEDIA), key=natural)
            elif ext(p) in SUBS: subs.append(p)
            elif os.path.isfile(p): found.append(os.path.abspath(p))
        first = len(self.files)
        for p in found:
            self.files.append(p)
        if found and start: self.play(first)
        if subs: self.load_sub(subs[0])

    # recent files
    def recent(self):
        try: return [p for p in json.loads(self.store.value("recent", "[]")) if isinstance(p, str)]
        except (ValueError, TypeError): return []
    def remember(self, path):
        self.store.setValue("recent", json.dumps(([path] + [p for p in self.recent() if p != path])[:10]))
    def fill_recent(self):
        m = self.recent_menu; m.clear()
        paths = [p for p in self.recent() if "://" in p or os.path.isfile(p)]
        if not paths: m.addAction("Nothing yet").setEnabled(False); return
        for p in paths:
            a = m.addAction(self.name_of(p).replace("&", "&&")); a.triggered.connect(lambda _=False, p=p: self.add([p]))
        m.addSeparator(); m.addAction("Clear this list", lambda: self.store.remove("recent"))

    # files handed over by Explorer
    def bring_forward(self):
        if self.isMinimized(): self.setWindowState(self.windowState() & ~Qt.WindowMinimized)
        self.show(); self.raise_(); self.activateWindow()
        if sys.platform == "win32":
            import ctypes
            ctypes.windll.user32.SetForegroundWindow(ctypes.c_void_p(int(self.winId())))
    def open_from_outside(self, paths, enqueue):
        """Explorer starts the program once for each selected file, so they are gathered for a moment."""
        if not enqueue: self.bring_forward()
        if not paths: return
        self.incoming += paths; self.incoming_play = self.incoming_play or not enqueue
        self.gather.start()
    def take_incoming(self):
        paths, play = sorted(self.incoming, key=natural), self.incoming_play
        self.incoming, self.incoming_play = [], False
        if play and any(has_media(p) for p in paths):
            # a new choice replaces the playlist, unless it is the rest of the same selection still arriving
            if time.monotonic() - self.last_play > 2.5: self.save_position(); self.clear()
            self.last_play = time.monotonic()
        before = len(self.files)
        self.add(paths, start=self.index < 0)
        if not play and len(self.files) > before: self.say(f"Added {len(self.files) - before} to the playlist")

    def open_files(self):
        names, _ = QFileDialog.getOpenFileNames(self, "Open media", self.store.value("folder", ""), "Media files (" + " ".join("*." + e for e in sorted(MEDIA)) + ");;All files (*)")
        if names: self.store.setValue("folder", os.path.dirname(names[0])); self.add(sorted(names, key=natural))
    def open_folder(self):
        d = QFileDialog.getExistingDirectory(self, "Open folder", self.store.value("folder", ""))
        if d: self.add([d])
    def open_url(self):
        url, ok = QInputDialog.getText(self, "Open network stream", "Direct link (http, https, rtsp, rtmp):")
        if ok and "://" in url: self.add([url.strip()])
    def open_sub(self):
        f, _ = QFileDialog.getOpenFileName(self, "Subtitle file", self.store.value("folder", ""), "Subtitles (*.srt *.vtt *.ass *.ssa *.sub)")
        if f: self.load_sub(f)
    def load_sub(self, path):
        self.sub_file = os.path.abspath(path)
        if self.index >= 0: self.mp.add_slave(vlc.MediaSlaveType(0), Path(self.sub_file).as_uri(), True)
        self.say("Subtitles: " + os.path.basename(path)); QTimer.singleShot(400, self.fill_tracks)

    # playback
    def key(self, p): return "pos/" + re.sub(r"[\\/]", "|", p)
    def say(self, text, ms=1800, level=None):
        """A short message over the picture, in the player's own style."""
        if not self.isVisible() or self.isMinimized(): return
        self.note.message(text, ms, level, max(200, self.screen.width() - 32))
        self.place_note(); self.note.show()
    def place_note(self):
        if self.note: self.note.move(self.screen.mapToGlobal(self.screen.rect().topLeft()) + QPoint(16, 16))
    def position(self): return max(0, self.mp.get_time())
    def go(self, t):
        t = max(0, int(t))
        if self.mp.get_state() == vlc.State.Ended: return self.start(self.files[self.index], t, False)
        self.mp.set_time(t); self.show_time(t)
    def show_time(self, t):
        if not self.seek.isSliderDown(): self.seek.setValue(t)
        self.now.setText(clock(t))
    def save_position(self):
        if 0 <= self.index < len(self.files) and self.mp and self.length > 60000 and self.position() > 0 and not self.pending_resume and not self.offer_time:
            self.store.setValue(self.key(self.files[self.index]), self.position())
    def start(self, path, at=0, paused=False):
        """Hand a file to VLC; poll() finishes the job once it is playing."""
        options = ([f":start-time={at / 1000:.3f}"] if at else []) + ([":start-paused"] if paused else [])
        self.started, self.ended = False, False
        self.screen.show_video(True); self.engine.load(path, options); self.mp.play()
    def play(self, i):
        if not 0 <= i < len(self.files): return
        self.save_position(); self.hide_offer(); self.index = i; p = self.files[i]
        self.a, self.b, self.sub_delay, self.sub_file, self.length = None, None, 0, "", 0; self.ab_btn.setText("A-B")
        self.pending_resume = int(self.store.value(self.key(p), 0))
        self.remember(p)
        name = self.name_of(p); self.seek.reseed(name); self.seek.setRange(0, 0); self.total.setText("00:00"); self.title.setText(name)
        self.setWindowTitle(name + " - Wall5Treet Player"); self.start(p); self.say(name, 2500)
    def toggle(self):
        if not self.files: return self.open_files()
        if self.index < 0: return self.play(0)
        state = self.mp.get_state()
        if state == vlc.State.Playing: self.mp.set_pause(1)
        elif state == vlc.State.Paused: self.mp.set_pause(0)
        elif state not in (vlc.State.Opening, vlc.State.Buffering): self.start(self.files[self.index])
    def stop(self):
        self.save_position(); self.mp.stop(); self.hide_offer(); self.pending_resume = 0; self.screen.show_art(""); self.show_time(0)
    def reset(self):
        self.stop(); self.index, self.length = -1, 0; self.title.setText(""); self.seek.setRange(0, 0); self.total.setText("00:00")
    def step(self, d, auto=False):
        if not self.files: return
        if self.shuffle and len(self.files) > 1: i = random.choice([x for x in range(len(self.files)) if x != self.index])
        else:
            i = self.index + d
            if i >= len(self.files) and auto and self.loop != 1: return
            i %= len(self.files)
        self.play(i)
    def jump(self, ms):
        if self.length:
            t = max(0, min(self.length, self.position() + ms)); self.go(t)
            self.say(f"{clock(t)} / {clock(self.length)}")
    def poll(self):
        """Read VLC's state a few times a second (simpler and safer than callbacks from its threads)."""
        if self.floater:
            at = QCursor.pos()
            if at != self.cursor_at:
                self.cursor_at = at
                if self.full or self.screen.rect().contains(self.screen.mapFromGlobal(at)): self.wake()
        state = self.mp.get_state(); playing = state == vlc.State.Playing
        if playing != self.was_playing:
            self.was_playing = playing; self.play_btn.set_kind("pause" if playing else "play")
            if sys.platform == "win32":  # keep the screen awake during playback
                import ctypes
                ctypes.windll.kernel32.SetThreadExecutionState(0x80000003 if playing else 0x80000000)
            if not playing: self.save_position()
        if self.index < 0: return
        length = max(0, self.mp.get_length())
        if length and length != self.length: self.length = length; self.seek.setRange(0, length); self.total.setText(clock(length))
        if state in (vlc.State.Playing, vlc.State.Paused):
            t = self.position(); self.show_time(t)
            if self.b is not None and t >= self.b: self.go(self.a)
            if not self.started and (t > 0 or state == vlc.State.Paused): self.on_started()
        elif state == vlc.State.Ended and not self.ended and not self.started:   # ended without ever playing
            self.ended = True; self.screen.show_art("Cannot play " + self.name_of(self.files[self.index]))
        elif state == vlc.State.Ended and not self.ended:
            self.ended = True; self.store.remove(self.key(self.files[self.index])); self.show_time(self.length)
            if self.loop == 2: self.start(self.files[self.index])
            else: self.step(1, True)
        elif state == vlc.State.Error and not self.ended:
            self.ended = True; self.screen.show_art("Cannot play " + self.name_of(self.files[self.index]))
    def on_started(self):
        """The file is really playing: now sound, picture and track settings can be applied."""
        self.started = True; mp = self.mp
        mp.audio_set_volume(self.volume); mp.audio_set_mute(self.muted); mp.set_rate(SPEEDS[self.speed.currentIndex()])
        self.fx.apply(mp)
        if self.sub_file: mp.add_slave(vlc.MediaSlaveType(0), Path(self.sub_file).as_uri(), True)
        if self.sub_delay: mp.video_set_spu_delay(self.sub_delay * 1000)
        self.fit_picture()
        QTimer.singleShot(900, self.after_start)
        t, self.pending_resume = self.pending_resume, 0
        mode = self.pref("resume")
        if t and mode != "never" and 10000 < t < max(0, mp.get_length()) - 15000:
            if mode == "always": self.go(t); self.say("Resumed at " + clock(t), 3000)
            else: self.show_offer(t)
    def after_start(self):
        """Tracks and picture size are known a moment after playback begins."""
        if self.index < 0 or self.mp.get_state() not in (vlc.State.Playing, vlc.State.Paused): return
        if not self.mp.has_vout() and self.mp.video_get_track_count() <= 0: self.screen.show_art(self.name_of(self.files[self.index]))
        self.fill_tracks(); self.fit_picture()
    def change_speed(self, d):
        self.speed.setCurrentIndex(max(0, min(len(SPEEDS) - 1, self.speed.currentIndex() + d))); self.say("Speed " + self.speed.currentText())
    def cycle_loop(self):
        self.loop = (self.loop + 1) % 3; t = "Repeat: " + ["off", "all", "one"][self.loop]; self.loop_btn.setText(t); self.say(t)
    def toggle_shuffle(self):
        self.shuffle = not self.shuffle; t = "Shuffle on" if self.shuffle else "Shuffle"; self.shuffle_btn.setText(t); self.say("Shuffle " + ("on" if self.shuffle else "off"))
    def ab(self):
        if not self.length: return
        p = self.position()
        if self.a is None: self.a = p; self.ab_btn.setText("A..."); self.say("Start set. Press again for the end.")
        elif self.b is None:
            if p <= self.a + 500: return self.say("Play past the start point first")
            self.b = p; self.ab_btn.setText("A-B on"); self.go(self.a)
        else: self.a = self.b = None; self.ab_btn.setText("A-B"); self.say("Section repeat off")
    def set_volume(self, v, quiet=False):
        v = max(0, min(200, int(v))); self.volume = v
        self.vol.setValue(v); self.vol_text.setText(f"{v}%"); self.store.setValue("volume", v)
        if v and self.muted: self.mute()
        self.mp.audio_set_volume(v)
        if not quiet: self.say(f"Volume  {v}%", level=v)
    def mute(self):
        self.muted = not self.muted; self.mp.audio_set_mute(self.muted)
        self.mute_btn.set_kind("muted" if self.muted else "sound")

    # tracks, subtitles, picture
    def fill_tracks(self):
        mp = self.mp
        for menu, tracks, choose, active in [(self.audio_menu, mp.audio_get_track_description(), mp.audio_set_track, mp.audio_get_track()),
                                             (self.track_menu, mp.video_get_spu_description(), mp.video_set_spu, mp.video_get_spu())]:
            menu.clear()
            for number_, label in tracks or []:
                text = label.decode("utf-8", "replace") if isinstance(label, bytes) else str(label)
                a = menu.addAction(text.replace("&", "&&")); a.setCheckable(True); a.setChecked(number_ == active)
                a.triggered.connect(lambda _=False, n=number_, choose=choose: (choose(n), QTimer.singleShot(200, self.fill_tracks)))
    def next_track(self, what, tracks, current, choose):
        """Move to the following track, as V and B do in VLC."""
        tracks = [(n, t.decode("utf-8", "replace") if isinstance(t, bytes) else str(t)) for n, t in tracks or []]
        if not tracks: return self.say(f"No {what.lower()} in this file")
        at = next((i for i, (n, _) in enumerate(tracks) if n == current), -1)
        number_, label = tracks[(at + 1) % len(tracks)]
        choose(number_); self.say(f"{what}: {label}"); QTimer.singleShot(200, self.fill_tracks)
    def next_audio(self):
        tracks = [t for t in self.mp.audio_get_track_description() or [] if t[0] >= 0]   # not "Disable"
        self.next_track("Audio", tracks, self.mp.audio_get_track(), self.mp.audio_set_track)
    def next_subtitle(self):
        self.next_track("Subtitles", self.mp.video_get_spu_description(), self.mp.video_get_spu(), self.mp.video_set_spu)
    def delay(self, d):
        self.sub_delay += d; self.mp.video_set_spu_delay(self.sub_delay * 1000); self.say(f"Subtitle delay {self.sub_delay/1000:+.1f}s")
    def sub_size(self, d):
        self.store.setValue("sub_size", max(12, min(60, self.pref("sub_size") + d))); self.rebuild.start()
    def set_view(self, mode=None, angle=None, zoom=None):
        if mode is not None: self.aspect = mode
        if zoom is not None: self.zoom = zoom
        if angle is not None and angle != self.angle: self.angle = angle; self.rebuild.start()
        self.fit_picture()
    def fit_picture(self):
        """Aspect ratio and zoom, using VLC's own scaling and cropping."""
        self.place_controls(); self.place_note()
        mp = self.mp
        if not mp: return
        w, h = max(1, self.screen.width()), max(1, self.screen.height())
        mp.video_set_scale(0)
        mp.video_set_aspect_ratio(f"{w}:{h}" if self.aspect == "stretch" else None)
        vw, vh = mp.video_get_size(0)
        crop = f"{w}:{h}" if self.aspect == "fill" else None
        if self.zoom > 100 and vw and vh:
            cw, ch = vw * 100 // self.zoom, vh * 100 // self.zoom
            if self.aspect == "fill":
                if cw * h > ch * w: cw = ch * w // h
                else: ch = cw * h // w
            crop = f"{cw}x{ch}+{(vw - cw) // 2}+{(vh - ch) // 2}"
        mp.video_set_crop_geometry(crop)
    def snapshot(self):
        if self.index < 0 or not self.mp.has_vout(): return self.say("Play a video first")
        folder = Path.home() / "Pictures"; folder.mkdir(exist_ok=True)
        n = 1
        while (f := folder / f"Wall5Treet {n}.png").exists(): n += 1
        ok = self.mp.video_take_snapshot(0, str(f), 0, 0) == 0
        self.say(f"Saved {f.name} in Pictures" if ok else "Could not save the picture", 3500)

    # queue
    def clear(self): self.reset(); self.files.clear()

    # window
    def toggle_full(self):
        if self.full: return self.leave_full()
        self.full, self.was_max = True, self.isMaximized()
        self.head.hide(); self.showFullScreen(); self.idle.setInterval(self.pref("hide_after") * 1000)
        self.cursor_at = QCursor.pos(); self.floater.show(); self.idle.start()
        for delay in (0, 300): QTimer.singleShot(delay, self.fit_picture)
    def leave_full(self):
        if not self.full: return
        self.full = False; self.head.show(); self.idle.start()
        self.screen.surface.unsetCursor(); self.screen.art.unsetCursor(); self.showMaximized() if self.was_max else self.showNormal()
    def wake(self):
        if self.floater:
            if self.floater.isHidden(): self.floater.show(); self.place_controls()
            self.screen.surface.unsetCursor(); self.screen.art.unsetCursor(); self.idle.start()
    def hide_controls(self):
        if not self.floater: return
        if self.floater.geometry().contains(QCursor.pos()) or QApplication.activePopupWidget() or self.offer_time: return self.idle.start()
        if not self.full and self.mp.get_state() != vlc.State.Playing: return      # in a window, paused video keeps its controls
        self.floater.hide()
        if self.full: self.screen.surface.setCursor(Qt.BlankCursor); self.screen.art.setCursor(Qt.BlankCursor)
    def dragEnterEvent(self, e):
        if e.mimeData().hasUrls(): e.acceptProposedAction()
    def dropEvent(self, e): self.add([u.toLocalFile() or u.toString() for u in e.mimeData().urls()])
    def changeEvent(self, e):
        super().changeEvent(e)
        if self.note and self.isMinimized(): self.note.hide()
        if (e.type() == e.Type.WindowStateChange and self.isMinimized() and self.pref("pause_minimised")
                and self.mp.get_state() == vlc.State.Playing and self.mp.has_vout()): self.mp.set_pause(1)
    def moveEvent(self, e):
        super().moveEvent(e); self.place_note()
        self.place_controls()
    def closeEvent(self, e):
        if self.single: self.single.close()
        try: os.remove(self.snap)
        except OSError: pass
        self.save_position(); self.poller.stop(); self.saver.stop(); self.rebuild.stop(); self.leave_full(); self.note.hide(); self.mp.stop(); super().closeEvent(e)

def theme(app):
    app.setStyle("Fusion"); pal = QPalette()
    for role, c in [(QPalette.Window, BG), (QPalette.WindowText, INK), (QPalette.Base, PANEL), (QPalette.AlternateBase, BG), (QPalette.Text, INK),
            (QPalette.Button, PANEL), (QPalette.ButtonText, INK), (QPalette.Highlight, GOLD), (QPalette.HighlightedText, BG),
            (QPalette.ToolTipBase, PANEL), (QPalette.ToolTipText, INK)]:
        pal.setColor(role, QColor(c))
    app.setPalette(pal); app.menus = GlassMenus(app); app.installEventFilter(app.menus)
    app.setStyleSheet(f"""
        QMainWindow {{ background: qlineargradient(x1:0, y1:0, x2:1, y2:1, stop:0 #0b2a20, stop:0.55 #07110d, stop:1 #1a2a1c); }}
        #head {{ background: qlineargradient(x1:0, y1:0, x2:0, y2:1, stop:0 rgba(255,255,255,40), stop:1 rgba(255,255,255,12));
                 border-bottom: 1px solid rgba(255,255,255,48); }}
        #bar {{ background: qlineargradient(x1:0, y1:0, x2:0, y2:1, stop:0 rgba(255,255,255,34), stop:1 rgba(255,255,255,10));
                border-top: 1px solid rgba(255,255,255,56); }}
        #bar[floating="true"] {{ background: transparent; border: none; }}
        QTabWidget::pane {{ border: 1px solid {LINE}; }}
        QTabBar::tab {{ padding: 6px 16px; }}
        QTabBar::tab:selected {{ color: {GOLD}; border-bottom: 2px solid {GOLD}; }}
        #brand {{ font: 800 16px "Segoe UI"; letter-spacing: 2px; }}
        #title {{ color: {DIM}; font-size: 13px; }}
        #time {{ color: {GREEN}; font: 13px Consolas, monospace; }}
        #chip {{ background: qlineargradient(x1:0, y1:0, x2:0, y2:1, stop:0 rgba(255,255,255,48), stop:1 rgba(255,255,255,14));
                 border: 1px solid rgba(255,255,255,70); border-radius: 12px; padding: 3px 13px; min-height: 18px; }}
        #chip:hover {{ border-color: {GOLD}; color: {GOLD}; background: rgba(255,255,255,50); }}
        #chip::menu-indicator {{ width: 0; }}
        QComboBox {{ background: rgba(255,255,255,26); border: 1px solid rgba(255,255,255,70); border-radius: 12px; padding: 2px 10px; min-width: 42px; min-height: 20px; }}
        QMenu {{ background: rgba(14,30,23,215); border: 1px solid rgba(255,255,255,80); border-radius: 14px; padding: 6px; }}
        QMenu::item {{ padding: 6px 28px; border-radius: 9px; }}
        QMenu::item:selected {{ background: rgba(242,184,59,235); color: {BG}; }}
        QMenu::separator {{ height: 1px; background: rgba(255,255,255,40); margin: 4px 10px; }}
    """)

def selftest(app, window, report, video):
    """Play a file and write down what happened; the release build runs this on Windows before publishing."""
    def finish():
        result = {"version": VERSION}
        try:
            mp = window.mp; stats = vlc.MediaStats(); window.engine.media.get_stats(stats)
            result.update(vlc=vlc.libvlc_get_version().decode(), state=str(mp.get_state()), time_ms=mp.get_time(), length_ms=mp.get_length(),
                          video_outputs=mp.has_vout(), frames_shown=stats.displayed_pictures, frames_lost=stats.lost_pictures)
            result["ok"] = mp.get_time() > 2000 and mp.has_vout() > 0 and stats.displayed_pictures > 20
        except Exception:
            result.update(ok=False, error=traceback.format_exc())
        Path(report).write_text(json.dumps(result, indent=2), encoding="utf-8")
        window.close(); app.exit(0 if result["ok"] else 1)
    def step(name, action):
        def run():
            # written before each step, so that if the player closes, the report names the step that did it
            Path(report).write_text(json.dumps({"ok": False, "stopped_during": name}), encoding="utf-8")
            action()
        return run
    def messages():
        for text in ("100% $5 %n %", "50% off.mp4"): window.say(text)
    def equalizer(): window.fx.audio["eq"] = [6] * 10; window.effects_changed()
    QTimer.singleShot(0, lambda: window.add([video]))
    for ms, name, action in [(2000, "volume up", lambda: window.set_volume(130)), (2500, "volume to maximum", lambda: window.set_volume(200)),
            (3000, "volume down", lambda: window.set_volume(40)), (3500, "messages", messages), (4000, "mute", window.mute),
            (4300, "unmute", window.mute), (4600, "equalizer", equalizer), (5000, "full screen", window.toggle_full),
            (6000, "volume in full screen", lambda: window.set_volume(110)), (6500, "leave full screen", window.leave_full),
            (7000, "pause", window.toggle), (7500, "play", window.toggle), (8000, "faster", lambda: window.change_speed(1)),
            (8300, "next audio track", window.next_audio), (8600, "next subtitle", window.next_subtitle),
            (9000, "right-click menu", lambda: window.screen.menu.emit()), (9400, "close menu", window.main_menu.hide),
            (9700, "recent files", window.fill_recent)]:
        QTimer.singleShot(ms, step(name, action))
    QTimer.singleShot(11000, finish)

def main():
    if "--unregister" in sys.argv: return explorer_menu(False)     # used by the uninstaller
    if sys.platform == "win32":
        import ctypes
        ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("Wall5Treet.Player")
    app = QApplication(sys.argv); app.setApplicationName("Wall5Treet Player"); theme(app)
    app.setWindowIcon(QIcon(str(HERE / "icon.ico")))
    testing = len(sys.argv) == 4 and sys.argv[1] == "--selftest"
    paths = [a if "://" in a else os.path.abspath(a) for a in sys.argv[1:] if not a.startswith("--")]
    enqueue = "--enqueue" in sys.argv
    single = None if testing else SingleInstance()
    if single and not single.first():
        if single.send(paths, enqueue): sys.exit(0)
        single = None      # the other copy is not answering: open here so the file is not lost
    try: w = Player()
    except Exception as e:
        if testing: Path(sys.argv[2]).write_text(json.dumps({"ok": False, "error": traceback.format_exc()}), encoding="utf-8")
        else: QMessageBox.critical(None, "Wall5Treet Player", f"The player could not start: {e}")
        sys.exit(1)
    w.show()
    if testing: selftest(app, w, sys.argv[2], sys.argv[3])
    else:
        if single: w.single = single; single.received.connect(w.open_from_outside)
        if paths: QTimer.singleShot(0, lambda: w.open_from_outside(paths, enqueue))
    sys.exit(app.exec())

if __name__ == "__main__":
    main()
