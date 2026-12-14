"""VLC engine and audio/video effects for Wall5Treet Player. GPL-3.0. (c) 2026 Kayiira Tonny"""
import json, os, sys
from pathlib import Path
from PySide6.QtCore import Qt
from PySide6.QtWidgets import (QCheckBox, QComboBox, QDialog, QGridLayout, QHBoxLayout, QLabel, QPushButton, QSlider,
    QTabWidget, QVBoxLayout, QWidget)

HERE = Path(__file__).resolve().parent
if sys.platform == "win32" and (HERE / "vlc" / "libvlc.dll").is_file():   # the copy of VLC installed with the player
    os.add_dll_directory(str(HERE / "vlc"))
    os.environ["PYTHON_VLC_LIB_PATH"] = str(HERE / "vlc" / "libvlc.dll")
    os.environ["PYTHON_VLC_MODULE_PATH"] = str(HERE / "vlc")
    os.environ.pop("VLC_PLUGIN_PATH", None)
import vlc

BANDS = ["60", "170", "310", "600", "1K", "3K", "6K", "12K", "14K", "16K"]
PRESETS = {"Flat": [0] * 10, "Movie voices": [-3, -2, 0, 2, 4, 5, 3, 1, 0, 0], "Bass boost": [8, 6, 4, 2, 0, 0, 0, 0, 0, 0],
    "Treble boost": [0, 0, 0, 0, 0, 2, 4, 6, 7, 7], "Rock": [5, 3, -2, -4, -1, 2, 5, 7, 7, 7], "Pop": [-1, 3, 4, 5, 3, -1, -1, -1, -1, -1],
    "Classical": [0, 0, 0, 0, 0, 0, -3, -3, -3, -5], "Dance": [6, 4, 1, 0, 0, -3, -4, -4, 0, 0]}
VOICE_BOOST = [-3, -2, 0, 2, 4, 5, 3, 1, 0, 0]
AUDIO = {"eq": [0] * 10, "preamp": 0, "night": False, "voices": False, "mono": False, "wide": False}
VIDEO = {"brightness": 0, "contrast": 0, "saturation": 0, "hue": 0, "gamma": 100, "sharpen": False,
         "gray": False, "sepia": False, "invert": False, "mirror": False, "flip": False}

def load(store, name, default):
    out = json.loads(json.dumps(default))
    try:
        saved = json.loads(store.value(name, "{}"))
        out.update({k: v for k, v in saved.items() if k in out and type(v) is type(out[k])})
    except (ValueError, TypeError, AttributeError): pass
    if "eq" in out and len(out["eq"]) != 10: out["eq"] = [0] * 10
    return out

def transform(angle, mirror, flip):
    """Combine rotation and mirroring into the single transformation VLC applies."""
    def turn(p): return (1 - p[1], p[0])          # a quarter turn clockwise, in a unit square
    def apply(p):
        if mirror: p = (1 - p[0], p[1])
        if flip: p = (p[0], 1 - p[1])
        for _ in range(angle // 90): p = turn(p)
        return p
    probe = [(0.1, 0.2), (0.7, 0.4)]
    names = {"90": turn, "180": lambda p: turn(turn(p)), "270": lambda p: turn(turn(turn(p))),
             "hflip": lambda p: (1 - p[0], p[1]), "vflip": lambda p: (p[0], 1 - p[1]),
             "transpose": lambda p: (p[1], p[0]), "antitranspose": lambda p: (1 - p[1], 1 - p[0])}
    result = [apply(p) for p in probe]
    for name, f in names.items():
        if all(abs(a - c) < 1e-6 and abs(b - d) < 1e-6 for (a, b), (c, d) in zip(result, map(f, probe))): return name
    return ""

class Engine:
    """One VLC instance and its player. It is rebuilt when a setting that VLC only reads at start changes."""
    def __init__(self):
        self.options, self.instance, self.mp, self.media, self.window = None, None, None, None, 0
    def build(self, options, window):
        """Returns True when a new player was made."""
        if options == self.options and self.mp: return False
        base = ["--no-video-title-show", "--quiet", "--no-snapshot-preview", "--no-metadata-network-access"]
        base += os.environ.get("W5_VLC_ARGS", "").split()      # used by the automatic tests
        instance = vlc.Instance(base + options) or vlc.Instance(base)
        if instance is None: raise RuntimeError("The VLC engine could not start. Please reinstall Wall5Treet Player.")
        self.release()
        self.options, self.instance, self.window = list(options), instance, window
        self.mp = instance.media_player_new()
        self.mp.video_set_mouse_input(False); self.mp.video_set_key_input(False)   # clicks and keys belong to the player
        if sys.platform == "win32": self.mp.set_hwnd(window)
        elif sys.platform == "darwin": self.mp.set_nsobject(window)
        else: self.mp.set_xwindow(window)
        return True
    def load(self, source, media_options=()):
        self.media = self.instance.media_new(source) if "://" in source else self.instance.media_new_path(source)
        for option in media_options: self.media.add_option(option)
        self.mp.set_media(self.media)
    def release(self):
        if self.mp: self.mp.stop(); self.mp.release()
        if self.instance: self.instance.release()
        self.mp = self.instance = self.media = None

class Effects:
    """Keeps the effect settings and turns them into what VLC understands."""
    def __init__(self, store):
        self.store = store
        self.audio, self.video = load(store, "fx/audio", AUDIO), load(store, "fx/video", VIDEO)
    def save(self):
        self.store.setValue("fx/audio", json.dumps(self.audio)); self.store.setValue("fx/video", json.dumps(self.video))
    def options(self, angle):
        """Filters, which VLC reads when it starts."""
        out, a, v = [], self.audio, self.video
        audio = [name for name, on in (("compressor", a["night"]), ("stereo_widen", a["wide"]), ("mono", a["mono"])) if on]
        if audio: out.append("--audio-filter=" + ":".join(audio))
        video = [name for name in ("sharpen", "sepia", "invert") if v[name]]
        turned = transform(angle, v["mirror"], v["flip"])
        if turned: video.append("transform"); out.append("--transform-type=" + turned)
        if video: out.append("--video-filter=" + ":".join(video))
        return out
    def apply(self, mp):
        """Settings that change while playing."""
        a, v = self.audio, self.video
        gains = [max(-20, min(20, g + (VOICE_BOOST[i] if a["voices"] else 0))) for i, g in enumerate(a["eq"])]
        if a["preamp"] or any(gains):
            eq = vlc.AudioEqualizer(); eq.set_preamp(12.0 if not a["preamp"] else float(12 + a["preamp"]))
            for i, g in enumerate(gains): eq.set_amp_at_index(float(g), i)
            mp.set_equalizer(eq); eq.release()
        else: mp.set_equalizer(None)
        o = vlc.VideoAdjustOption
        changed = any(v[k] != VIDEO[k] for k in ("brightness", "contrast", "saturation", "hue", "gamma", "gray"))
        mp.video_set_adjust_int(o.Enable, 1 if changed else 0)
        if changed:
            mp.video_set_adjust_float(o.Brightness, 1 + v["brightness"] / 100)
            mp.video_set_adjust_float(o.Contrast, 1 + v["contrast"] / 100)
            mp.video_set_adjust_float(o.Saturation, 0.0 if v["gray"] else 1 + v["saturation"] / 100)
            mp.video_set_adjust_float(o.Hue, float(v["hue"]))
            mp.video_set_adjust_float(o.Gamma, v["gamma"] / 100)

class Dialog(QDialog):
    """The Adjustments and effects window."""
    def __init__(self, player):
        super().__init__(player); self.player = player; self.setWindowTitle("Adjustments and effects"); self.refreshers = []
        tabs = QTabWidget(); box = QVBoxLayout(self); box.addWidget(tabs)
        page = QWidget(); col = QVBoxLayout(page); tabs.addTab(page, "Audio effects")
        row = QHBoxLayout(); row.addWidget(QLabel("Equalizer preset")); self.preset = QComboBox(); self.preset.addItems(["Custom", *PRESETS])
        self.preset.activated.connect(self.use_preset); row.addWidget(self.preset, 1); col.addLayout(row)
        grid = QGridLayout(); col.addLayout(grid)
        for i, name in enumerate(["Preamp", *BANDS]):
            slider = QSlider(Qt.Vertical); slider.setRange(-12, 12); slider.setMinimumHeight(130); value = QLabel(); value.setAlignment(Qt.AlignCenter)
            grid.addWidget(value, 0, i); grid.addWidget(slider, 1, i, Qt.AlignHCenter); grid.addWidget(QLabel(name), 2, i, Qt.AlignHCenter)
            def changed(x, i=i, value=value):
                value.setText(f"{x:+d}")
                if i == 0: player.fx.audio["preamp"] = x
                else: player.fx.audio["eq"][i - 1] = x; self.preset.setCurrentIndex(0)
                player.effects_changed()
            slider.valueChanged.connect(changed)
            self.refreshers.append(lambda i=i, s=slider, value=value: self.quiet(s, player.fx.audio["preamp"] if i == 0 else player.fx.audio["eq"][i - 1], value, "+d"))
        for key, text in [("night", "Night mode (level out loud and quiet parts)"), ("voices", "Clearer voices"), ("wide", "Wider stereo"), ("mono", "Mono sound")]:
            self.check(col.addWidget, text, "audio", key)
        page = QWidget(); col = QVBoxLayout(page); tabs.addTab(page, "Video effects")
        for key, text, low, high in [("brightness", "Brightness", -100, 100), ("contrast", "Contrast", -100, 100), ("saturation", "Saturation", -100, 100),
                                     ("hue", "Hue", -180, 180), ("gamma", "Gamma", 40, 250)]:
            self.slide(col, text, key, low, high)
        row = QGridLayout(); col.addLayout(row)
        for n, (key, text) in enumerate([("gray", "Black and white"), ("sepia", "Sepia"), ("invert", "Invert colours"), ("mirror", "Mirror"),
                                         ("flip", "Upside down"), ("sharpen", "Sharpen")]):
            self.check(lambda w, n=n: row.addWidget(w, n // 3, n % 3), text, "video", key)
        row = QHBoxLayout(); row.addWidget(QLabel("Rotate")); self.rotate = QComboBox(); self.rotate.addItems(["0°", "90°", "180°", "270°"])
        self.rotate.currentIndexChanged.connect(lambda i: player.set_view(angle=i * 90)); row.addWidget(self.rotate, 1)
        row.addWidget(QLabel("Zoom")); self.zoom = QComboBox(); self.zoom.addItems(["100%", "110%", "125%", "150%", "200%"])
        self.zoom.currentTextChanged.connect(lambda t: player.set_view(zoom=int(t[:-1]))); row.addWidget(self.zoom, 1); col.addLayout(row)
        col.addStretch(1)
        buttons = QHBoxLayout(); reset = QPushButton("Reset all effects"); reset.clicked.connect(self.reset); close = QPushButton("Close"); close.clicked.connect(self.close)
        buttons.addWidget(reset); buttons.addStretch(1); buttons.addWidget(close); box.addLayout(buttons)
        self.refresh()
    def quiet(self, widget, value, label=None, spec="d"):
        widget.blockSignals(True); widget.setValue(value); widget.blockSignals(False)
        if label: label.setText(format(int(value), spec))
    def slide(self, col, text, key, low, high):
        row = QHBoxLayout(); name = QLabel(text); name.setFixedWidth(100); slider = QSlider(Qt.Horizontal); slider.setRange(low, high); value = QLabel(); value.setFixedWidth(36)
        def changed(x): self.player.fx.video[key] = x; value.setText(str(x)); self.player.effects_changed()
        slider.valueChanged.connect(changed); row.addWidget(name); row.addWidget(slider, 1); row.addWidget(value); col.addLayout(row)
        self.refreshers.append(lambda: self.quiet(slider, self.player.fx.video[key], value))
    def check(self, place, text, group, key):
        box = QCheckBox(text)
        def changed(on): getattr(self.player.fx, group)[key] = on; self.player.effects_changed()
        box.toggled.connect(changed); place(box)
        def refresh(): box.blockSignals(True); box.setChecked(getattr(self.player.fx, group)[key]); box.blockSignals(False)
        self.refreshers.append(refresh)
    def use_preset(self, index):
        if index:
            self.player.fx.audio["eq"] = list(PRESETS[self.preset.currentText()]); self.player.effects_changed(); self.refresh()
    def refresh(self):
        for f in self.refreshers: f()
        eq = self.player.fx.audio["eq"]
        self.preset.setCurrentText(next((n for n, g in PRESETS.items() if g == eq), "Custom"))
        self.rotate.blockSignals(True); self.rotate.setCurrentIndex(self.player.angle // 90); self.rotate.blockSignals(False)
        self.zoom.blockSignals(True); self.zoom.setCurrentText(f"{self.player.zoom}%"); self.zoom.blockSignals(False)
    def reset(self):
        self.player.fx.audio = json.loads(json.dumps(AUDIO)); self.player.fx.video = dict(VIDEO)
        self.player.set_view(angle=0, zoom=100); self.player.effects_changed(); self.refresh()
