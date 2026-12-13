"""Audio and video effects for Wall5Treet Player. GPL-3.0. (c) 2026 Kayiira Tonny"""
import ctypes, json, sys
from pathlib import Path
from PySide6.QtCore import Qt, QObject, QTimer
from PySide6.QtGui import QImage
from PySide6.QtMultimedia import QAudioBufferOutput, QAudioFormat, QAudioSink, QMediaDevices, QVideoFrame, QVideoSink, QMediaPlayer
from PySide6.QtWidgets import (QCheckBox, QComboBox, QDialog, QGridLayout, QHBoxLayout, QLabel, QPushButton, QSlider,
    QTabWidget, QVBoxLayout, QWidget)

lib = ctypes.CDLL(str(Path(__file__).resolve().parent / ("dsp.dll" if sys.platform == "win32" else "dsp.so")))
F10 = ctypes.c_float * 10
lib.audio_config.argtypes = [F10, ctypes.c_float, ctypes.c_float, ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_float, ctypes.c_float]
lib.audio_process.argtypes = [ctypes.c_void_p, ctypes.c_int]
lib.video_process.argtypes = [ctypes.c_void_p] + [ctypes.c_int] * 14
RATE = 48000
BANDS = ["60", "170", "310", "600", "1K", "3K", "6K", "12K", "14K", "16K"]
PRESETS = {"Flat": [0] * 10, "Movie voices": [-3, -2, 0, 2, 4, 5, 3, 1, 0, 0], "Bass boost": [8, 6, 4, 2, 0, 0, 0, 0, 0, 0],
    "Treble boost": [0, 0, 0, 0, 0, 2, 4, 6, 7, 7], "Rock": [5, 3, -2, -4, -1, 2, 5, 7, 7, 7], "Pop": [-1, 3, 4, 5, 3, -1, -1, -1, -1, -1],
    "Classical": [0, 0, 0, 0, 0, 0, -3, -3, -3, -5], "Dance": [6, 4, 1, 0, 0, -3, -4, -4, 0, 0]}
AUDIO = {"eq": [0] * 10, "preamp": 0, "night": False, "voices": False, "mono": False, "width": 100}
VIDEO = {"brightness": 0, "contrast": 0, "saturation": 0, "hue": 0, "gamma": 100, "sharpen": 0,
         "gray": False, "sepia": False, "invert": False, "mirror": False, "flip": False}

def load(store, name, default):
    out = json.loads(json.dumps(default))
    try:
        saved = json.loads(store.value(name, "{}"))
        out.update({k: v for k, v in saved.items() if k in out and type(v) is type(out[k])})
    except (ValueError, TypeError, AttributeError): pass
    if "eq" in out and len(out["eq"]) != 10: out["eq"] = [0] * 10
    return out

class Audio(QObject):
    """Plays sound normally; switches to the processing path only when an effect or a volume above 100% needs it."""
    def __init__(self, media, output, store):
        super().__init__(media)
        self.media, self.output, self.store = media, output, store
        self.set = load(store, "fx/audio", AUDIO)
        self.volume, self.muted, self.active, self.sink, self.io = 100, False, False, None, None
        self.pending = bytearray()
        self.format = QAudioFormat(); self.format.setSampleRate(RATE); self.format.setChannelCount(2); self.format.setSampleFormat(QAudioFormat.Float)
        self.tap = QAudioBufferOutput(self.format, self); self.tap.audioBufferReceived.connect(self.receive)
        self.timer = QTimer(self, interval=15); self.timer.timeout.connect(self.flush)
        media.playbackStateChanged.connect(self.on_state)

    def wanted(self): return self.volume > 100 or self.set != AUDIO
    def update(self):
        self.store.setValue("fx/audio", json.dumps(self.set))
        s = self.set
        lib.audio_config(F10(*s["eq"]), s["preamp"], (0 if self.muted else self.volume / 100), s["night"], s["voices"], s["mono"], s["width"] / 100, RATE)
        self.output.setVolume(min(1.0, self.volume / 100)); self.output.setMuted(self.muted)
        if self.wanted() != self.active: self.switch(self.wanted())
    def switch(self, on):
        self.active = on; position = self.media.position()
        if on:
            lib.audio_reset(); self.media.setAudioOutput(None); self.media.setAudioBufferOutput(self.tap); self.open_sink(); self.timer.start()
        else:
            self.timer.stop(); self.close_sink(); self.media.setAudioBufferOutput(None); self.media.setAudioOutput(self.output)
        if self.media.playbackState() != QMediaPlayer.StoppedState: self.media.setPosition(position)
    def open_sink(self):
        self.close_sink()
        self.sink = QAudioSink(QMediaDevices.defaultAudioOutput(), self.format, self); self.sink.setBufferSize(RATE * 8 // 10); self.io = self.sink.start()
    def close_sink(self):
        self.pending.clear()
        if self.sink: self.sink.stop(); self.sink.deleteLater(); self.sink = self.io = None
    def device_changed(self):
        self.output.setDevice(QMediaDevices.defaultAudioOutput())
        if self.active: self.open_sink()
    def on_state(self, state):
        if state != QMediaPlayer.PlayingState: self.pending.clear()
    def receive(self, buffer):
        if not self.active or not buffer.isValid() or buffer.format().sampleFormat() != QAudioFormat.Float or buffer.format().channelCount() != 2: return
        data = bytearray(bytes(buffer.constData())[:buffer.byteCount()])
        lib.audio_process((ctypes.c_char * len(data)).from_buffer(data), len(data) // 8)
        self.pending += data
        self.flush()
        limit = RATE * 8 // 20   # never let sound fall behind the picture: drop anything more than 50 ms late
        if len(self.pending) > limit: del self.pending[:(len(self.pending) - limit) // 8 * 8]
    def flush(self):
        if not self.io or not self.pending: return
        n = min(len(self.pending), self.sink.bytesFree()) // 8 * 8
        if n > 0:
            written = self.io.write(bytes(self.pending[:n]))
            if written > 0: del self.pending[:written]

class Video(QObject):
    """Receives decoded frames and passes them to the screen, applying effects when any are on."""
    def __init__(self, media, target, store):
        super().__init__(media)
        self.target, self.store, self.last = target, store, None
        self.set = load(store, "fx/video", VIDEO)
        self.sink = QVideoSink(self); self.sink.videoFrameChanged.connect(self.receive)
        self.sink.subtitleTextChanged.connect(lambda text: target.setSubtitleText(text))
        media.setVideoOutput(self.sink)
    def active(self): return self.set != VIDEO
    def receive(self, frame):
        self.last = frame; self.show()
    def show(self):
        frame = self.last
        if frame is None: return
        if self.active() and frame.isValid():
            image = frame.toImage().convertToFormat(QImage.Format_RGB32)
            if not image.isNull():
                s, bits = self.set, image.bits()
                address = ctypes.addressof(ctypes.c_char.from_buffer(bits))
                lib.video_process(address, image.width(), image.height(), image.bytesPerLine(), *[int(s[k]) for k in VIDEO])
                out = QVideoFrame(image)
                frame = out
        self.target.setSubtitleText(self.sink.subtitleText()); self.target.setVideoFrame(frame)
    def update(self):
        self.store.setValue("fx/video", json.dumps(self.set)); self.show()

class Dialog(QDialog):
    """The Adjustments and effects window."""
    def __init__(self, player):
        super().__init__(player); self.player = player; self.setWindowTitle("Adjustments and effects"); self.refreshers = []
        tabs = QTabWidget(); box = QVBoxLayout(self); box.addWidget(tabs)
        a, v = player.sound, player.picture
        page = QWidget(); col = QVBoxLayout(page); tabs.addTab(page, "Audio effects")
        row = QHBoxLayout(); row.addWidget(QLabel("Equalizer preset")); self.preset = QComboBox(); self.preset.addItems(["Custom", *PRESETS])
        self.preset.activated.connect(self.use_preset); row.addWidget(self.preset, 1); col.addLayout(row)
        grid = QGridLayout(); col.addLayout(grid)
        for i, name in enumerate(["Preamp", *BANDS]):
            slider = QSlider(Qt.Vertical); slider.setRange(-12, 12); slider.setMinimumHeight(130); value = QLabel(); value.setAlignment(Qt.AlignCenter)
            grid.addWidget(value, 0, i); grid.addWidget(slider, 1, i, Qt.AlignHCenter); grid.addWidget(QLabel(name), 2, i, Qt.AlignHCenter)
            def changed(x, i=i, value=value):
                value.setText(f"{x:+d}")
                if i == 0: a.set["preamp"] = x
                else: a.set["eq"][i - 1] = x; self.preset.setCurrentIndex(0)
                a.update()
            slider.valueChanged.connect(changed)
            self.refreshers.append(lambda i=i, s=slider, value=value: self.quiet(s, a.set["preamp"] if i == 0 else a.set["eq"][i - 1], value, "+d"))
        for key, text in [("night", "Night mode (level out loud and quiet parts)"), ("voices", "Clearer voices"), ("mono", "Mono sound")]:
            self.check(col, text, a, key)
        self.slide(col, "Stereo width %", a, "width", 0, 200)
        page = QWidget(); col = QVBoxLayout(page); tabs.addTab(page, "Video effects")
        for key, text, low, high in [("brightness", "Brightness", -100, 100), ("contrast", "Contrast", -100, 100), ("saturation", "Saturation", -100, 100),
                                     ("hue", "Hue", -180, 180), ("gamma", "Gamma", 40, 250), ("sharpen", "Sharpen", 0, 100)]:
            self.slide(col, text, v, key, low, high)
        row = QGridLayout(); col.addLayout(row)
        for n, (key, text) in enumerate([("gray", "Black and white"), ("sepia", "Sepia"), ("invert", "Invert colours"), ("mirror", "Mirror"), ("flip", "Upside down")]):
            self.check(None, text, v, key, lambda w, n=n: row.addWidget(w, n // 3, n % 3))
        row = QHBoxLayout(); row.addWidget(QLabel("Rotate")); self.rotate = QComboBox(); self.rotate.addItems(["0°", "90°", "180°", "270°"])
        self.rotate.currentIndexChanged.connect(lambda i: player.set_view(angle=i * 90)); row.addWidget(self.rotate, 1)
        row.addWidget(QLabel("Zoom")); zoom = QComboBox(); zoom.addItems(["100%", "110%", "125%", "150%", "200%"]); self.zoom = zoom
        zoom.currentTextChanged.connect(lambda t: player.set_view(zoom=int(t[:-1]))); row.addWidget(zoom, 1); col.addLayout(row)
        col.addStretch(1)
        buttons = QHBoxLayout(); reset = QPushButton("Reset all effects"); reset.clicked.connect(self.reset); close = QPushButton("Close"); close.clicked.connect(self.close)
        buttons.addWidget(reset); buttons.addStretch(1); buttons.addWidget(close); box.addLayout(buttons)
        self.refresh()
    def quiet(self, widget, value, label=None, spec="d"):
        widget.blockSignals(True); widget.setValue(value); widget.blockSignals(False)
        if label: label.setText(format(int(value), spec))
    def slide(self, col, text, engine, key, low, high):
        row = QHBoxLayout(); name = QLabel(text); name.setFixedWidth(100); slider = QSlider(Qt.Horizontal); slider.setRange(low, high); value = QLabel(); value.setFixedWidth(36)
        def changed(x): engine.set[key] = x; value.setText(str(x)); engine.update()
        slider.valueChanged.connect(changed); row.addWidget(name); row.addWidget(slider, 1); row.addWidget(value); col.addLayout(row)
        self.refreshers.append(lambda: self.quiet(slider, engine.set[key], value))
    def check(self, col, text, engine, key, place=None):
        box = QCheckBox(text)
        def changed(on): engine.set[key] = on; engine.update()
        box.toggled.connect(changed); place(box) if place else col.addWidget(box)
        def refresh(): box.blockSignals(True); box.setChecked(engine.set[key]); box.blockSignals(False)
        self.refreshers.append(refresh)
    def use_preset(self, index):
        if index:
            self.player.sound.set["eq"] = list(PRESETS[self.preset.currentText()]); self.player.sound.update(); self.refresh()
    def refresh(self):
        for f in self.refreshers: f()
        eq = self.player.sound.set["eq"]
        self.preset.setCurrentText(next((n for n, g in PRESETS.items() if g == eq), "Custom"))
        self.rotate.blockSignals(True); self.rotate.setCurrentIndex(self.player.screen.angle // 90); self.rotate.blockSignals(False)
        self.zoom.setCurrentText(f"{self.player.screen.zoom}%")
    def reset(self):
        self.player.sound.set = json.loads(json.dumps(AUDIO)); self.player.picture.set = dict(VIDEO)
        self.player.set_view(angle=0, zoom=100); self.player.sound.update(); self.player.picture.update(); self.refresh()
