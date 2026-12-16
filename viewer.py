"""Read-only sequence preview with adjacent images decoded ahead of time."""

from datetime import datetime

from PySide6.QtCore import QSize, Qt, QThreadPool
from PySide6.QtGui import QPixmap
from PySide6.QtWidgets import QDialog, QHBoxLayout, QLabel, QPushButton, QVBoxLayout

from preview import Thumbnail


class Viewer(QDialog):
    def __init__(self, changes, index, parent):
        super().__init__(parent)
        self.setWindowTitle("FileOrder   ·   顺序试看")
        self.resize(parent.size())
        self.setStyleSheet("QDialog{background:#101316}")
        self.index = index
        self.changes = changes
        self.pool = QThreadPool.globalInstance()
        self.cache = {}
        self.pending = set()
        self.picture = QLabel()
        self.picture.setAlignment(Qt.AlignCenter)
        self.picture.setMinimumSize(1, 1)
        from PySide6.QtWidgets import QSizePolicy

        self.picture.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Ignored)
        self.title = QLabel()
        self.title.setTextFormat(Qt.PlainText)
        self.title.setMinimumWidth(0)
        self.title.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Preferred)
        self.title.setStyleSheet("color:#79edbe;font-weight:bold")
        layout = QVBoxLayout(self)
        layout.setContentsMargins(18, 14, 18, 14)
        layout.addWidget(self.picture, 1)
        controls = QHBoxLayout()
        controls.addWidget(self.title, 1)
        controls.addWidget(QLabel("滚轮 / ← → 翻图    "))
        self.buttons = []
        for name, d in [("上一张", -1), ("下一张", 1), ("返回队列   Esc", 0)]:
            b = QPushButton(name)
            b.setAutoDefault(False)
            b.clicked.connect(
                lambda _, step=d: self.step(step) if step else self.accept()
            )
            controls.addWidget(b)
            self.buttons.append(b)
        layout.addLayout(controls)
        self.render()

    def step(self, d):
        new = max(0, min(self.index + d, len(self.changes) - 1))
        if new != self.index:
            self.index = new
            self.render()

    def render(self):
        for i, b in enumerate(self.buttons[:2]):
            b.setEnabled(
                self.index > 0 if i == 0 else self.index + 1 < len(self.changes)
            )
        c = self.changes[self.index]
        stamp = datetime.fromtimestamp(c.modified / 1e9).strftime("%H:%M:%S")
        self.title.setText(
            f"{self.index + 1} / {len(self.changes)}     {stamp}     {c.target.name}"
        )
        self.title.setToolTip(str(c.source.path))
        self.display()
        near = [
            self.changes[j].source
            for j in (self.index, self.index + 1, self.index - 1)
            if 0 <= j < len(self.changes)
        ]
        self.wanted = set(near)
        self.cache = {k: v for k, v in self.cache.items() if k in self.wanted}
        for f in near:
            if f in self.pending or f in self.cache:
                continue
            job = Thumbnail(f, QSize(2200, 1600))
            job.signals.ready.connect(self.loaded)
            self.pending.add(f)
            self.pool.start(job, 1 if f == c.source else 0)

    def loaded(self, file, image):
        self.pending.discard(file)
        if file in self.wanted:
            self.cache[file] = QPixmap.fromImage(image)
            if file == self.changes[self.index].source:
                self.display()

    def display(self):
        pic = self.cache.get(self.changes[self.index].source)
        if pic is None:
            self.picture.setText("正在加载…")
        elif pic.isNull():
            self.picture.setText("无法预览此文件，可继续翻页")
        else:
            ratio = self.devicePixelRatioF()
            scaled = pic.scaled(
                self.picture.size() * ratio, Qt.KeepAspectRatio, Qt.SmoothTransformation
            )
            scaled.setDevicePixelRatio(ratio)
            self.picture.setPixmap(scaled)

    def resizeEvent(self, e):
        super().resizeEvent(e)
        self.display()

    def keyPressEvent(self, e):
        if e.key() in (Qt.Key_Right, Qt.Key_Down):
            self.step(1)
        elif e.key() in (Qt.Key_Left, Qt.Key_Up):
            self.step(-1)
        elif e.key() == Qt.Key_Space:
            self.accept()
        else:
            super().keyPressEvent(e)

    def wheelEvent(self, e):
        if e.angleDelta().y():
            self.step(1 if e.angleDelta().y() < 0 else -1)
        e.accept()
