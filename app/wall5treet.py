"""Wall5Treet Player: offline desktop media player (Qt Multimedia + FFmpeg).
(c) 2026 Kayiira Tonny, Wall5Treet Corporations. Licence: GPL-3.0."""
import hashlib, json, os, random, subprocess, sys, re, tempfile, threading, urllib.request, zlib
from pathlib import Path

HERE = Path(__file__).resolve().parent
RUNTIME = HERE / "runtime"
if sys.platform == "win32" and RUNTIME.is_dir():
    dll = RUNTIME / "Library" / "bin"
    os.add_dll_directory(str(dll))
    os.environ["PATH"] = str(dll) + os.pathsep + os.environ.get("PATH", "")
    os.environ["QT_PLUGIN_PATH"] = str(RUNTIME / "Library" / "lib" / "qt6" / "plugins")
os.environ.setdefault("QT_MEDIA_BACKEND", "ffmpeg")
sys.path.insert(0, str(HERE))

from PySide6.QtCore import Qt, QUrl, QTimer, QSettings, QSizeF, QRectF, QPointF, QSize, QObject, Signal
from PySide6.QtGui import QAction, QKeySequence, QColor, QFont, QIcon, QBrush, QPainter, QPalette, QPen, QPolygonF, QDesktopServices
from PySide6.QtMultimedia import QMediaPlayer, QAudioOutput, QMediaDevices, QMediaMetaData
from PySide6.QtMultimediaWidgets import QGraphicsVideoItem
from PySide6.QtWidgets import (QApplication, QMainWindow, QWidget, QGraphicsView, QGraphicsScene,
    QGraphicsTextItem, QGraphicsDropShadowEffect, QVBoxLayout, QHBoxLayout, QPushButton, QLabel,
    QComboBox, QFileDialog, QInputDialog, QMenu, QMessageBox, QFrame, QSizePolicy, QToolTip,
    QDialog, QFormLayout, QCheckBox, QSpinBox, QTextBrowser, QDialogButtonBox)
from PySide6.QtGui import QOpenGLContext
from PySide6.QtOpenGLWidgets import QOpenGLWidget
import effects

VERSION = "1.5"   # set by build.sh
AUTHOR, COMPANY = "Kayiira Tonny", "Wall5Treet Corporations"
REPO = ""         # "owner/name" on GitHub, set by build.sh; empty = no update check
BG, PANEL, LINE, GOLD, GREEN, INK, DIM = "#07110d", "#0e1c16", "#1f3a2e", "#f2b83b", "#2fd38a", "#f3efe2", "#7f9a8c"
MEDIA = set(("mp4 mkv avi mov wmv flv webm m4v mpg mpeg mpe ts m2ts mts 3gp 3g2 vob ogv asf rm rmvb divx f4v dat mxf "
             "mp3 m4a aac flac wav ogg oga opus wma ac3 eac3 dts amr aiff aif ape mka mid wv").split())
SUBS = {"srt", "vtt"}
SPEEDS = [0.25, 0.5, 0.75, 1.0, 1.25, 1.5, 2.0, 3.0, 4.0]

def ext(p): return os.path.splitext(p)[1][1:].lower()
def natural(p): return [int(x) if x.isdigit() else x for x in re.split(r"(\d+)", os.path.basename(p).lower())]
def clock(ms):
    s = max(0, int(ms // 1000)); h, m, s = s // 3600, s % 3600 // 60, s % 60
    return f"{h}:{m:02}:{s:02}" if h else f"{m:02}:{s:02}"

def parse_subs(path):
    raw = Path(path).read_bytes()
    for enc in ("utf-8-sig", "cp1252", "latin-1"):
        try: text = raw.decode(enc); break
        except UnicodeDecodeError: pass
    def ms(t):
        total = 0.0
        for part in t.strip().replace(",", ".").split(":"): total = total * 60 + float(part)
        return int(total * 1000)
    cues = []
    for block in re.split(r"\n\s*\n", text.replace("\r", "")):
        lines = block.split("\n")
        for i, line in enumerate(lines):
            if "-->" in line:
                try:
                    a, b = line.split("-->"); cues.append((ms(a), ms(b.split()[0]), re.sub(r"<[^>]*>|\{[^}]*\}", "", "\n".join(lines[i+1:]))))
                except (ValueError, IndexError): pass
                break
    return cues

def logo(g, x, y, k):
    """The Wall5Treet mark: two rising bars and a play triangle."""
    g.setPen(Qt.NoPen)
    g.setBrush(QColor(GREEN)); g.drawRect(QRectF(x, y + 11 * k, 4 * k, 10 * k))
    g.setBrush(QColor(GOLD)); g.drawRect(QRectF(x + 6 * k, y + 6 * k, 4 * k, 15 * k))
    g.setBrush(QColor(INK)); g.drawPolygon(QPolygonF([QPointF(x + 12 * k, y + k), QPointF(x + 21 * k, y + 11 * k), QPointF(x + 12 * k, y + 21 * k)]))

class Mark(QWidget):
    def __init__(self): super().__init__(); self.setFixedSize(26, 24)
    def paintEvent(self, e):
        g = QPainter(self); g.setRenderHint(QPainter.Antialiasing); logo(g, 2, 1, 1.05)

class Chart(QWidget):
    """Seek bar drawn as a market chart. The bar heights are decoration, fixed per file name."""
    sliderMoved = Signal(int)
    def __init__(self):
        super().__init__(); self.total, self.pos, self.down = 0, 0, False
        self.setFixedHeight(38); self.setMouseTracking(True); self.setCursor(Qt.PointingHandCursor); self.reseed("")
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
        g = QPainter(self); w, h = self.width(), self.height()
        n = max(20, w // 6); step = w / n; head = w * self.pos / self.total if self.total else 0
        for i in range(n):
            level, up = self.levels[i * len(self.levels) // n]; x = i * step; bar = 4 + level * (h - 10)
            color = QColor(GREEN if up else GOLD) if x + step / 2 <= head else QColor(LINE)
            g.fillRect(QRectF(x + 1, h - bar - 2, max(2.0, step - 2), bar), color)
        g.fillRect(QRectF(0, h - 1, w, 1), QColor(LINE))
        if self.total: g.fillRect(QRectF(min(w - 2, head), 0, 2, h), QColor(INK))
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
    """Volume control: a row of rising bars."""
    valueChanged = Signal(int)
    def __init__(self):
        super().__init__(); self.total = 200; self.setFixedSize(112, 24)
    def value(self): return self.pos
    def paintEvent(self, e):
        g = QPainter(self)
        for i in range(16):
            bar = 4 + i * 1.3; step = (i + 1) * 12.5
            on = GREEN if step > 100 else GOLD
            g.fillRect(QRectF(i * 7, 24 - bar, 5, bar), QColor(on if step - 6 <= self.pos else LINE))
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
        g.setPen(Qt.NoPen if main else QPen(QColor(GOLD if self.underMouse() else LINE), 1.5))
        g.setBrush(QColor("#ffcb5c" if self.underMouse() else GOLD) if main else QColor(PANEL))
        g.drawEllipse(QRectF(1, 1, s - 2, s - 2))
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

class Screen(QGraphicsView):
    clicked, doubled, wheeled, moved, resized = Signal(), Signal(), Signal(int), Signal(), Signal()
    zoom, lift = 100, 0
    def __init__(self):
        super().__init__()
        self.setScene(QGraphicsScene(self)); self.setFrameShape(QFrame.NoFrame)
        self.setBackgroundBrush(QBrush(QColor("black"))); self.setStyleSheet("QGraphicsView { background: black; border: 0 }"); 
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff); self.setVerticalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.setFocusPolicy(Qt.NoFocus); self.setAcceptDrops(False); self.setMouseTracking(True)
        self.video = QGraphicsVideoItem(); self.scene().addItem(self.video)
        self.sub = self._text(); self.note = self._text()
        self.mode, self.angle, self.sub_size = Qt.KeepAspectRatio, 0, 24
        self.sub.hide(); self.note.hide()   # an empty shadowed text item still costs time on every frame
        self.single = QTimer(self, singleShot=True, interval=250); self.single.timeout.connect(self.clicked)
        self.clear = QTimer(self, singleShot=True); self.clear.timeout.connect(self.note.hide)
        self.sub.document().contentsChanged.connect(lambda: self.sub.setVisible(bool(self.sub.toPlainText())))
    def use_graphics_card(self):
        """Scale and paint the picture on the graphics card when it offers OpenGL 2 or newer."""
        context = QOpenGLContext()
        if not context.create() or context.format().majorVersion() < 2: return False
        self.setViewport(QOpenGLWidget()); self.setViewportUpdateMode(QGraphicsView.FullViewportUpdate)
        self.viewport().setMouseTracking(True); return True
    def _text(self):
        t = QGraphicsTextItem(); t.setDefaultTextColor(QColor("white"))
        glow = QGraphicsDropShadowEffect(); glow.setBlurRadius(5); glow.setOffset(1, 1); glow.setColor(QColor("black"))
        t.setGraphicsEffect(glow); t.setZValue(2); self.scene().addItem(t); return t
    def layout_items(self):
        w, h = self.viewport().width(), self.viewport().height()
        self.scene().setSceneRect(QRectF(0, 0, w, h))
        vw, vh = (h, w) if self.angle % 180 else (w, h)
        self.video.setAspectRatioMode(self.mode); self.video.setSize(QSizeF(vw, vh))
        self.video.setPos((w - vw) / 2, (h - vh) / 2)
        self.video.setTransformOriginPoint(vw / 2, vh / 2); self.video.setRotation(self.angle); self.video.setScale(self.zoom / 100)
        self.place_sub()
    def place_sub(self):
        w, h = self.viewport().width(), self.viewport().height()
        self.sub.setFont(QFont("Segoe UI", self.sub_size)); self.sub.setTextWidth(w)
        o = self.sub.document().defaultTextOption(); o.setAlignment(Qt.AlignHCenter); self.sub.document().setDefaultTextOption(o)
        self.sub.setPos(0, h - self.sub.boundingRect().height() - max(h * 0.04, self.lift))
        self.note.setPos(8, 6)
    def say(self, text, ms=1800):
        self.note.setFont(QFont("Consolas", 13)); self.note.setDefaultTextColor(QColor("#f2b83b"))
        self.note.setPlainText(text); self.note.show(); self.clear.start(ms)
    def resizeEvent(self, e): super().resizeEvent(e); self.layout_items(); self.resized.emit()
    idle = True
    def set_idle(self, on): self.idle = on; self.video.setVisible(not on); self.viewport().update()
    def drawForeground(self, g, rect):
        if not self.idle: return
        g.setRenderHint(QPainter.Antialiasing); w, h = rect.width(), rect.height(); logo(g, w / 2 - 42, h / 2 - 104, 4)
        g.setPen(QColor(INK)); g.setFont(QFont("Segoe UI", 22, QFont.Bold)); g.drawText(QRectF(0, h / 2 + 4, w, 40), Qt.AlignCenter, "Drop a movie or song here")
        g.setPen(QColor(DIM)); g.setFont(QFont("Segoe UI", 11)); g.drawText(QRectF(0, h / 2 + 48, w, 26), Qt.AlignCenter, "or press Ctrl+O to open files")
    def mouseReleaseEvent(self, e):
        if e.button() == Qt.LeftButton and not getattr(self, "skip", False): self.single.start()
        self.skip = False
    def mouseDoubleClickEvent(self, e): self.single.stop(); self.skip = True; self.doubled.emit()
    def mouseMoveEvent(self, e): self.moved.emit()
    def wheelEvent(self, e): self.wheeled.emit(5 if e.angleDelta().y() > 0 else -5)

class Player(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("Wall5Treet Player"); self.resize(1150, 720); self.setMinimumSize(900, 520); self.setAcceptDrops(True)
        self.store = QSettings("Wall5Treet", "Player")
        self.files, self.index, self.cues, self.sub_delay, self.a, self.b = [], -1, [], 0, None, None
        self.loop, self.shuffle, self.pending_resume, self.full = 0, False, 0, False
        self.offer_time, self.effects_window = 0, None
        self.media = QMediaPlayer(self); self.audio = QAudioOutput(self); self.media.setAudioOutput(self.audio)
        self.screen = Screen()
        self.hardware = "--software" not in sys.argv and self.store.value("graphics_card", False, type=bool)
        if not (self.hardware and self.screen.use_graphics_card()): pass   # plain drawing still works
        else: self.screen.setRenderHint(QPainter.SmoothPixmapTransform)
        self.watch = QTimer(self, singleShot=True, interval=3500); self.watch.timeout.connect(self.check_picture)
        self.picture = effects.Video(self.media, self.screen.video.videoSink(), self.store)
        self.sound = effects.Audio(self.media, self.audio, self.store)
        self.devices = QMediaDevices(self); self.devices.audioOutputsChanged.connect(self.sound.device_changed)
        self.release, self.installer, self.downloading = None, "", False
        self.updates = Updates(self); self.updates.result.connect(self.on_update)
        self.updates.progress.connect(self.on_download); self.updates.finished.connect(self.on_downloaded)
        self.build_ui(); self.build_menus(); self.build_offer()
        self.screen.resized.connect(self.place_overlays)
        self.media.positionChanged.connect(self.on_position); self.media.durationChanged.connect(self.on_duration)
        self.media.playbackStateChanged.connect(self.on_state); self.media.mediaStatusChanged.connect(self.on_status)
        self.media.errorOccurred.connect(lambda *_: self.screen.say("Cannot play this file: " + self.media.errorString(), 5000))
        self.media.tracksChanged.connect(self.fill_tracks)
        self.screen.clicked.connect(self.toggle); self.screen.doubled.connect(self.toggle_full)
        self.screen.wheeled.connect(lambda d: self.set_volume(self.vol.value() + d)); self.screen.moved.connect(self.wake)
        self.idle = QTimer(self, singleShot=True, interval=2500); self.idle.timeout.connect(self.hide_controls)
        self.saver = QTimer(self, interval=5000); self.saver.timeout.connect(self.save_position); self.saver.start()
        self.apply_preferences()
        self.set_volume(int(self.store.value("volume", 80)) if self.pref("remember_volume") else 80, quiet=True)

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
        self.seek = Chart(); self.seek.sliderMoved.connect(self.media.setPosition)
        top.addWidget(self.now, 0, Qt.AlignBottom); top.addWidget(self.seek, 1); top.addWidget(self.total, 0, Qt.AlignBottom); bar.addLayout(top)
        row = QHBoxLayout(); row.setSpacing(0)
        left, mid, right = (QHBoxLayout() for _ in range(3))
        self.loop_btn = self.button(left, self.chip("Repeat: off"), self.cycle_loop, "Repeat (L)")
        self.shuffle_btn = self.button(left, self.chip("Shuffle"), self.toggle_shuffle, "Shuffle (R)")
        self.ab_btn = self.button(left, self.chip("A-B"), self.ab, "Repeat a section (A)")
        self.speed = QComboBox(); self.speed.addItems([f"{s:g}x" for s in SPEEDS]); self.speed.setCurrentIndex(3)
        self.speed.setFocusPolicy(Qt.NoFocus); self.speed.currentIndexChanged.connect(lambda i: self.media.setPlaybackRate(SPEEDS[i])); left.addWidget(self.speed); left.addStretch(1)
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
        main = QMenu(self); self.menu_btn.setMenu(main)
        m = main.addMenu("&Media")
        self.act(m, "Open files...", self.open_files, "Ctrl+O"); self.act(m, "Open folder...", self.open_folder, "Ctrl+F")
        self.act(m, "Open network stream...", self.open_url, "Ctrl+N"); self.act(m, "Quit", self.close, "Ctrl+Q")
        m = main.addMenu("&Playback")
        for text, slot, key in [("Play / pause", self.toggle, ["Space", "K"]), ("Stop", self.stop, "S"), ("Next", lambda: self.step(1), "N"),
                ("Previous", lambda: self.step(-1), "P"), ("Jump back", lambda: self.skip(-1), "Left"),
                ("Jump forward", lambda: self.skip(1), "Right"), ("Slower", lambda: self.change_speed(-1), "["),
                ("Faster", lambda: self.change_speed(1), "]"), ("Repeat", self.cycle_loop, "L"), ("Shuffle", self.toggle_shuffle, "R"),
                ("Repeat a section (A-B)", self.ab, "A")]: self.act(m, text, slot, key)
        m = main.addMenu("&Audio")
        self.audio_menu = m.addMenu("Audio track")
        self.act(m, "Volume up", lambda: self.set_volume(self.vol.value() + 5), "Up")
        self.act(m, "Volume down", lambda: self.set_volume(self.vol.value() - 5), "Down"); self.act(m, "Mute", self.mute, "M")
        m = main.addMenu("&Video")
        self.act(m, "Full screen", self.toggle_full, "F"); self.act(m, "Leave full screen", self.leave_full, "Esc")
        am = m.addMenu("Aspect ratio")
        for text, mode in [("Fit", Qt.KeepAspectRatio), ("Fill (crop)", Qt.KeepAspectRatioByExpanding), ("Stretch", Qt.IgnoreAspectRatio)]:
            self.act(am, text, lambda mode=mode: self.set_view(mode=mode))
        self.act(m, "Rotate", lambda: self.set_view(angle=(self.screen.angle + 90) % 360), "Ctrl+R")
        self.act(m, "Take snapshot", self.snapshot, "Shift+S")
        m = main.addMenu("&Subtitles")
        self.act(m, "Add subtitle file...", self.open_sub); self.track_menu = m.addMenu("Track inside the file")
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
            if self.store.value("updates", True, type=bool): QTimer.singleShot(3000, lambda: self.updates.check(False))
        self.act(main, "About", self.about)

    def about(self):
        d = QDialog(self); d.setWindowTitle("About Wall5Treet Player"); d.resize(520, 480); box = QVBoxLayout(d)
        text = QTextBrowser(); text.setOpenExternalLinks(True); box.addWidget(text)
        text.setHtml(f"""<h2>WALL<span style="color:{GOLD}">5</span>TREET Player</h2>
            <p>Version {VERSION}<br>A free, offline media player.</p>
            <p><b>Developer:</b> {AUTHOR}<br><b>Company:</b> {COMPANY}<br>&copy; 2026 {AUTHOR}, {COMPANY}</p>
            <h3>Acknowledgements</h3><p>Wall5Treet Player is built on the work of these free software projects:</p>
            <ul><li><b>FFmpeg</b> &ndash; audio and video decoding</li><li><b>dav1d</b> (VideoLAN) &ndash; AV1 video decoding</li>
            <li><b>Qt</b> and <b>Qt for Python (PySide6)</b> &ndash; the window and media playback</li><li><b>Python</b></li>
            <li><b>conda-forge</b> &ndash; packaged builds of the above</li><li><b>MinGW-w64</b> and <b>NSIS</b> &ndash; launcher and installer</li></ul>
            <p>These projects belong to their own authors and do not endorse this player.</p>
            <h3>Licence</h3><p>Free software under the GNU General Public License version 3. It comes with no warranty.
            You may share and change it under that licence. The source code is at
            <a style="color:{GOLD}" href="https://github.com/{REPO}">github.com/{REPO}</a>, and the licences of
            bundled components are in the <i>licenses</i> folder of the installation.</p>""")
        buttons = QDialogButtonBox(QDialogButtonBox.Close); buttons.rejected.connect(d.reject); box.addWidget(buttons); d.exec()

    # preferences and effects
    DEFAULTS = {"resume": "ask", "skip": 10, "auto_subs": True, "remember_volume": True, "pause_minimised": False,
                "sub_size": 24, "sub_colour": "#ffffff", "hide_after": 3, "graphics_card": False}
    def pref(self, name):
        d = self.DEFAULTS[name]; return self.store.value(name, d, type=type(d))
    def apply_preferences(self):
        self.screen.sub_size = self.pref("sub_size"); self.screen.sub.setDefaultTextColor(QColor(self.pref("sub_colour")))
        self.screen.place_sub()
        Icon.seconds = self.pref("skip"); self.back_btn.update(); self.fwd_btn.update()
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
            "graphics_card": check("graphics_card", "Use the graphics card (experimental, after restart)")}
        for label, name in [("When reopening a video", "resume"), ("Jump buttons move", "skip"), ("Full screen controls hide after", "hide_after"),
                            ("Sound", "remember_volume"), ("Window", "pause_minimised"), ("Subtitles", "auto_subs"), ("Subtitle size", "sub_size"),
                            ("Subtitle colour", "sub_colour"), ("Performance", "graphics_card")]:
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

    # the Continue offer
    def build_offer(self):
        self.offer = QWidget(self.screen); self.offer.setObjectName("offer"); self.offer.setAttribute(Qt.WA_StyledBackground)
        self.offer.setAttribute(Qt.WA_NoMousePropagation); row = QHBoxLayout(self.offer); row.setContentsMargins(10, 8, 10, 8)
        self.offer_btn = self.button(row, self.chip(""), self.resume, "Continue where you stopped (C)")
        self.button(row, self.chip("Start over"), self.hide_offer)
        self.offer.hide(); self.offer_timer = QTimer(self, singleShot=True, interval=15000); self.offer_timer.timeout.connect(self.hide_offer)
        a = QAction("Continue", self); a.setShortcut("C"); a.triggered.connect(lambda *_: self.resume()); self.addAction(a)
    def show_offer(self, t):
        self.offer_time = t; self.offer_btn.setText("▶  Continue from " + clock(t))
        self.offer.adjustSize(); self.offer.show(); self.offer.raise_(); self.place_overlays(); self.offer_timer.start()
    def hide_offer(self): self.offer_time = 0; self.offer.hide(); self.offer_timer.stop()
    def resume(self):
        if self.offer_time: t = self.offer_time; self.hide_offer(); self.media.setPosition(t)
    def place_overlays(self):
        w, h = self.screen.width(), self.screen.height(); floating = self.full and self.bar.isVisible()
        if self.full:
            bw, bh = min(w - 40, 1040), self.bar.sizeHint().height()
            self.bar.setGeometry((w - bw) // 2, h - bh - 24, bw, bh)
        self.screen.lift = self.bar.height() + 40 if floating else 0; self.screen.place_sub()
        if not self.offer.isHidden(): self.offer.move((w - self.offer.width()) // 2, 18)
    def float_bar(self, on):
        if on: self.box.removeWidget(self.bar); self.bar.setParent(self.screen)
        else: self.box.addWidget(self.bar)
        self.bar.setProperty("floating", on); self.bar.style().unpolish(self.bar); self.bar.style().polish(self.bar); self.bar.show(); self.bar.raise_()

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
            self.screen.say("Update download failed: " + error, 6000); return
        self.installer = path; self.update_btn.setText("Install update"); self.screen.say("Update downloaded", 4000)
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
        f, _ = QFileDialog.getOpenFileName(self, "Subtitle file", self.store.value("folder", ""), "Subtitles (*.srt *.vtt)")
        if f: self.load_sub(f)
    def load_sub(self, path):
        try: self.cues = parse_subs(path)
        except OSError: self.cues = []
        if self.cues: self.media.setActiveSubtitleTrack(-1)
        self.screen.say("Subtitles: " + os.path.basename(path) if self.cues else "No subtitle lines found"); self.draw_sub()

    # playback
    def key(self, p): return "pos/" + re.sub(r"[\\/]", "|", p)
    def save_position(self):
        if 0 <= self.index < len(self.files) and self.media.duration() > 60000 and self.media.position() > 0 and not self.pending_resume and not self.offer_time:
            self.store.setValue(self.key(self.files[self.index]), self.media.position())
    def play(self, i):
        if not 0 <= i < len(self.files): return
        self.save_position(); self.hide_offer(); self.index = i; p = self.files[i]
        self.picture.last = None; self.watch.stop()
        self.cues, self.sub_delay, self.a, self.b = [], 0, None, None; self.screen.sub.setPlainText(""); self.ab_btn.setText("A-B")
        self.pending_resume = int(self.store.value(self.key(p), 0))
        self.media.setSource(QUrl(p) if "://" in p else QUrl.fromLocalFile(p))
        self.media.setPlaybackRate(SPEEDS[self.speed.currentIndex()]); self.media.play()
        name = self.name_of(p); self.seek.reseed(name); self.screen.set_idle(False); self.title.setText(name)
        self.setWindowTitle(name + " - Wall5Treet Player"); self.screen.say(name, 2500)
        if "://" not in p and self.pref("auto_subs"):
            for s in SUBS:
                f = os.path.splitext(p)[0] + "." + s
                if os.path.isfile(f): self.load_sub(f); break
    def toggle(self):
        if not self.files: return self.open_files()
        if self.index < 0: return self.play(0)
        self.media.pause() if self.media.playbackState() == QMediaPlayer.PlayingState else self.media.play()
    def stop(self): self.save_position(); self.media.stop(); self.screen.sub.setPlainText("")
    def reset(self):
        self.stop(); self.hide_offer(); self.media.setSource(QUrl()); self.picture.last = None; self.index, self.cues = -1, []; self.title.setText(""); self.screen.set_idle(True)
    def step(self, d, auto=False):
        if not self.files: return
        if self.shuffle and len(self.files) > 1: i = random.choice([x for x in range(len(self.files)) if x != self.index])
        else:
            i = self.index + d
            if i >= len(self.files) and auto and self.loop != 1: return
            i %= len(self.files)
        self.play(i)
    def jump(self, ms):
        if self.media.duration():
            t = max(0, min(self.media.duration(), self.media.position() + ms)); self.media.setPosition(t)
            self.screen.say(f"{clock(t)} / {clock(self.media.duration())}")
    def on_duration(self, d): self.seek.setRange(0, d); self.total.setText(clock(d))
    def on_position(self, p):
        if self.b is not None and p >= self.b: self.media.setPosition(self.a)
        if not self.seek.isSliderDown(): self.seek.setValue(p)
        self.now.setText(clock(p)); self.draw_sub()
    def on_state(self, state):
        playing = state == QMediaPlayer.PlayingState
        self.play_btn.set_kind("pause" if playing else "play")
        if sys.platform == "win32":  # keep the screen awake during playback
            import ctypes
            ctypes.windll.kernel32.SetThreadExecutionState(0x80000003 if playing else 0x80000000)
        if not playing: self.save_position()
    def check_picture(self):
        """Some cards cannot decode some formats (often AV1): reopen in compatibility mode if no picture arrives."""
        if (not self.hardware or self.picture.last is not None or not self.media.hasVideo()
                or self.media.playbackState() != QMediaPlayer.PlayingState or self.media.position() < 1500): return
        exe = HERE / "Wall5Treet Player.exe"
        start = [str(exe)] if exe.is_file() else [sys.executable, str(Path(__file__))]
        try: subprocess.Popen(start + ["--software"] + self.files[self.index:self.index + 40])
        except OSError: return self.screen.say("This video needs graphics card decoding turned off (Preferences)", 8000)
        self.close()
    def on_status(self, status):
        if status in (QMediaPlayer.LoadedMedia, QMediaPlayer.BufferedMedia) and self.hardware: self.watch.start()
        if status in (QMediaPlayer.LoadedMedia, QMediaPlayer.BufferedMedia) and self.pending_resume:
            t, self.pending_resume = self.pending_resume, 0
            mode = self.pref("resume")
            if mode != "never" and 10000 < t < self.media.duration() - 15000:
                if mode == "always": self.media.setPosition(t); self.screen.say("Resumed at " + clock(t), 3000)
                else: self.show_offer(t)
        elif status == QMediaPlayer.EndOfMedia:
            self.store.remove(self.key(self.files[self.index]))
            if self.loop == 2: self.media.setPosition(0); self.media.play()
            else: QTimer.singleShot(0, lambda: self.step(1, True))
    def change_speed(self, d):
        self.speed.setCurrentIndex(max(0, min(len(SPEEDS) - 1, self.speed.currentIndex() + d))); self.screen.say("Speed " + self.speed.currentText())
    def cycle_loop(self):
        self.loop = (self.loop + 1) % 3; t = "Repeat: " + ["off", "all", "one"][self.loop]; self.loop_btn.setText(t); self.screen.say(t)
    def toggle_shuffle(self):
        self.shuffle = not self.shuffle; t = "Shuffle on" if self.shuffle else "Shuffle"; self.shuffle_btn.setText(t); self.screen.say("Shuffle " + ("on" if self.shuffle else "off"))
    def ab(self):
        if not self.media.duration(): return
        p = self.media.position()
        if self.a is None: self.a = p; self.ab_btn.setText("A..."); self.screen.say("Start set. Press again for the end.")
        elif self.b is None:
            if p <= self.a + 500: return self.screen.say("Play past the start point first")
            self.b = p; self.ab_btn.setText("A-B on"); self.media.setPosition(self.a)
        else: self.a = self.b = None; self.ab_btn.setText("A-B"); self.screen.say("Section repeat off")
    def set_volume(self, v, quiet=False):
        v = max(0, min(200, int(v)))
        self.vol.setValue(v); self.vol_text.setText(f"{v}%"); self.store.setValue("volume", v)
        self.sound.volume = v
        if v and self.sound.muted: self.mute()
        self.sound.update()
        if not quiet: self.screen.say(f"Volume {v}%")
    def mute(self):
        m = self.sound.muted = not self.sound.muted; self.sound.update()
        self.mute_btn.set_kind("muted" if m else "sound")

    # tracks, subtitles, picture
    def fill_tracks(self):
        for menu, tracks, choose, active, off in [
                (self.audio_menu, self.media.audioTracks(), self.media.setActiveAudioTrack, self.media.activeAudioTrack(), False),
                (self.track_menu, self.media.subtitleTracks(), self.choose_sub, self.media.activeSubtitleTrack(), True)]:
            menu.clear()
            if off: self.act(menu, "Off", lambda choose=choose: choose(-1))
            for i, t in enumerate(tracks):
                label = f"Track {i+1} " + " ".join(filter(None, [t.stringValue(QMediaMetaData.Language), t.stringValue(QMediaMetaData.Title)]))
                self.act(menu, label, lambda i=i, choose=choose: choose(i))
    def choose_sub(self, i):
        self.cues = []; self.screen.sub.setPlainText("")
        self.media.setActiveSubtitleTrack(i); self.media.setPosition(self.media.position())  # re-read the current line
    def draw_sub(self):
        if not self.cues: return
        t = self.media.position() - self.sub_delay
        text = "\n".join(c[2] for c in self.cues if c[0] <= t <= c[1])
        if text != self.screen.sub.toPlainText(): self.screen.sub.setPlainText(text); self.screen.place_sub()
    def delay(self, d): self.sub_delay += d; self.screen.say(f"Subtitle delay {self.sub_delay/1000:+.1f}s"); self.draw_sub()
    def sub_size(self, d): self.screen.sub_size = max(12, min(60, self.screen.sub_size + d)); self.screen.place_sub()
    def set_view(self, mode=None, angle=None, zoom=None):
        if zoom is not None: self.screen.zoom = zoom
        if mode is not None: self.screen.mode = mode
        if angle is not None: self.screen.angle = angle
        self.screen.layout_items()
    def snapshot(self):
        img = self.screen.video.videoSink().videoFrame().toImage()
        if img.isNull(): return self.screen.say("Play a video first")
        folder = Path.home() / "Pictures"; folder.mkdir(exist_ok=True)
        n = 1
        while (f := folder / f"Wall5Treet {n}.png").exists(): n += 1
        self.screen.say(f"Saved {f}" if img.save(str(f)) else "Could not save the picture", 3500)

    # queue
    def clear(self): self.reset(); self.files.clear()

    # window
    def toggle_full(self):
        if self.full: return self.leave_full()
        self.full, self.was_max = True, self.isMaximized()
        self.head.hide(); self.float_bar(True); self.showFullScreen(); self.idle.setInterval(self.pref("hide_after") * 1000)
        self.idle.start(); QTimer.singleShot(0, self.place_overlays)
    def leave_full(self):
        if not self.full: return
        self.full = False; self.idle.stop(); self.head.show(); self.float_bar(False); self.place_overlays()
        self.screen.viewport().unsetCursor(); self.showMaximized() if self.was_max else self.showNormal()
    def wake(self):
        if self.full:
            if self.bar.isHidden(): self.bar.show(); self.place_overlays()
            self.screen.viewport().unsetCursor(); self.idle.start()
    def hide_controls(self):
        if not self.full: return
        if self.bar.underMouse() or QApplication.activePopupWidget(): return self.idle.start()
        self.bar.hide(); self.screen.viewport().setCursor(Qt.BlankCursor); self.place_overlays()
    def dragEnterEvent(self, e):
        if e.mimeData().hasUrls(): e.acceptProposedAction()
    def dropEvent(self, e): self.add([u.toLocalFile() or u.toString() for u in e.mimeData().urls()])
    def changeEvent(self, e):
        super().changeEvent(e)
        if (e.type() == e.Type.WindowStateChange and self.isMinimized() and self.pref("pause_minimised")
                and self.media.playbackState() == QMediaPlayer.PlayingState and self.media.hasVideo()): self.media.pause()
    def closeEvent(self, e): self.save_position(); self.media.stop(); super().closeEvent(e)

def theme(app):
    app.setStyle("Fusion"); pal = QPalette()
    for role, c in [(QPalette.Window, BG), (QPalette.WindowText, INK), (QPalette.Base, PANEL), (QPalette.AlternateBase, BG), (QPalette.Text, INK),
            (QPalette.Button, PANEL), (QPalette.ButtonText, INK), (QPalette.Highlight, GOLD), (QPalette.HighlightedText, BG),
            (QPalette.ToolTipBase, PANEL), (QPalette.ToolTipText, INK)]:
        pal.setColor(role, QColor(c))
    app.setPalette(pal)
    app.setStyleSheet(f"""
        #head {{ background: {PANEL}; border-bottom: 2px solid {GOLD}; }}
        #bar {{ background: {BG}; }}
        #bar[floating="true"] {{ background: rgba(9, 22, 17, 232); border: 1px solid {GOLD}; border-radius: 16px; }}
        #offer {{ background: rgba(9, 22, 17, 232); border: 1px solid {GOLD}; border-radius: 14px; }}
        QTabWidget::pane {{ border: 1px solid {LINE}; }}
        QTabBar::tab {{ padding: 6px 16px; }}
        QTabBar::tab:selected {{ color: {GOLD}; border-bottom: 2px solid {GOLD}; }}
        #brand {{ font: 800 16px "Segoe UI"; letter-spacing: 2px; }}
        #title {{ color: {DIM}; font-size: 13px; }}
        #time {{ color: {GREEN}; font: 13px Consolas, monospace; }}
        #chip {{ background: transparent; border: 1px solid {LINE}; border-radius: 11px; padding: 3px 13px; min-height: 18px; }}
        #chip:hover {{ border-color: {GOLD}; color: {GOLD}; }}
        #chip::menu-indicator {{ width: 0; }}
        QComboBox {{ background: transparent; border: 1px solid {LINE}; border-radius: 11px; padding: 2px 10px; min-width: 42px; min-height: 20px; }}
        QMenu {{ background: {PANEL}; border: 1px solid {GOLD}; padding: 4px; }}
        QMenu::item {{ padding: 6px 28px; }}
        QMenu::item:selected {{ background: {GOLD}; color: {BG}; }}
    """)

def main():
    if sys.platform == "win32":
        import ctypes
        ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("Wall5Treet.Player")
    # Graphics card decoding is opt-in: with this picture widget it stutters or freezes on some computers.
    if "--software" in sys.argv or not QSettings("Wall5Treet", "Player").value("graphics_card", False, type=bool):
        os.environ["QT_FFMPEG_DECODING_HW_DEVICE_TYPES"] = "none"
    app = QApplication(sys.argv); app.setApplicationName("Wall5Treet Player"); theme(app)
    app.setWindowIcon(QIcon(str(HERE / "icon.ico")))
    w = Player(); w.show()
    files = [a for a in sys.argv[1:] if a != "--software"]
    if files: QTimer.singleShot(0, lambda: w.add(files))
    sys.exit(app.exec())

if __name__ == "__main__":
    main()
