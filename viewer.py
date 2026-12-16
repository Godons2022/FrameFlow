"""Image viewer. Page offsets refer to positions in the user's queue."""

from PySide6.QtCore import QPointF, QRectF, QSize, Qt, Signal
from PySide6.QtGui import QColor, QPainter, QPixmap, QShortcut
from PySide6.QtWidgets import (
    QButtonGroup,
    QDialog,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QSizePolicy,
    QVBoxLayout,
    QWidget,
)

from preview import Thumbnail


def control(text, slot, tip=""):
    b = QPushButton(text)
    b.setAutoDefault(False)
    b.setFocusPolicy(Qt.NoFocus)
    b.setCursor(Qt.PointingHandCursor)
    b.clicked.connect(lambda: slot())
    b.setToolTip(tip)
    return b


class Canvas(QWidget):
    scroll = Signal(int, int, bool)
    activated = Signal(int)
    maximize = Signal()

    def __init__(self, side):
        super().__init__()
        self.side = side
        self.image = None
        self.message = ""
        self.setMinimumSize(80, 80)
        self.zoom = 1.0
        self.offset = QPointF()
        self.anchor = None
        self.delta = 0
        self.setMouseTracking(True)

    def fit(self):
        self.zoom = 1.0
        self.offset = QPointF()
        self.setCursor(Qt.ArrowCursor)
        self.update()

    def magnify(self, factor, point=None):
        old = self.zoom
        self.zoom = min(12.0, max(1.0, old * factor))
        if self.zoom == 1.0:
            self.fit()
            return
        relative = (
            point - QPointF(self.rect().center()) if point is not None else QPointF()
        )
        self.offset = relative + (self.offset - relative) * self.zoom / old
        self.setCursor(Qt.OpenHandCursor)
        self.update()

    def paintEvent(self, event):
        p = QPainter(self)
        p.fillRect(self.rect(), QColor("#0c0f11"))
        if self.image is None or self.image.isNull():
            p.setPen(QColor("#87949d"))
            p.drawText(self.rect(), Qt.AlignCenter, self.message)
        else:
            p.setRenderHint(QPainter.SmoothPixmapTransform)
            size = self.image.size().scaled(self.size(), Qt.KeepAspectRatio) * self.zoom
            x = max(0, (size.width() - self.width()) / 2)
            y = max(0, (size.height() - self.height()) / 2)
            self.offset = QPointF(
                max(-x, min(x, self.offset.x())), max(-y, min(y, self.offset.y()))
            )
            dest = QRectF(0, 0, size.width(), size.height())
            dest.moveCenter(QPointF(self.rect().center()) + self.offset)
            p.drawPixmap(dest, self.image, QRectF(self.image.rect()))
        p.end()

    def wheelEvent(self, e):
        self.delta += e.angleDelta().y()
        steps = int(self.delta / 120)
        if not steps:
            return
        self.delta -= steps * 120
        if e.modifiers() & Qt.ControlModifier:
            self.magnify(1.25**steps, e.position())
        else:
            self.scroll.emit(self.side, -steps, bool(e.modifiers() & Qt.ShiftModifier))
        e.accept()

    def mousePressEvent(self, e):
        self.activated.emit(self.side)
        if self.zoom > 1 and e.button() == Qt.LeftButton:
            self.anchor = e.position()
            self.setCursor(Qt.ClosedHandCursor)

    def mouseMoveEvent(self, e):
        if self.anchor is not None:
            self.offset += e.position() - self.anchor
            self.anchor = e.position()
            self.update()

    def mouseReleaseEvent(self, e):
        self.anchor = None
        if self.zoom > 1:
            self.setCursor(Qt.OpenHandCursor)

    def mouseDoubleClickEvent(self, e):
        self.maximize.emit()


class Viewer(QDialog):
    def __init__(self, changes, index, parent):
        super().__init__(
            parent,
            Qt.Window
            | Qt.WindowMinMaxButtonsHint
            | Qt.WindowCloseButtonHint
            | Qt.WindowTitleHint
            | Qt.WindowSystemMenuHint,
        )
        self.setWindowTitle("FileOrder   ·   看图")
        self.resize(parent.size())
        self.setMinimumSize(860, 500)
        self.setStyleSheet("""
        QDialog {background:#161a1e}
        QPushButton {padding:6px 12px;background:#22292e;border:1px solid #343e45}
        QPushButton:checked {color:#85f3c6;background:#203d35;border-color:#4c8977}
        QPushButton:hover {background:#33423f;color:white}
        QPushButton:disabled {color:#59666e}
        QLabel {font-size:13px;color:#cbd5da}
        """)
        self.changes = changes
        self.total = len(changes)
        self.mode = 0
        self.active = 0
        self.positions = [index, index + 1]
        self.pool = parent.viewer_pool
        self.pending = set()
        self.cache = {}
        self.wanted = set()
        self.footers = []
        self.panels = []
        self.images = []
        self.captions = []
        self.badges = []
        self.full = False
        self.was_max = False
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)
        self.toolbar = QWidget()
        bar = QHBoxLayout(self.toolbar)
        bar.setContentsMargins(16, 12, 16, 12)
        bar.setSpacing(6)
        self.group = QButtonGroup(self)
        for i, (name, tip) in enumerate(
            [
                ("单图", "一张一张翻看"),
                ("两张一组", "1 | 2   →   3 | 4"),
                ("隔张一组", "1 | 3   →   5 | 7"),
                ("独立翻页", "滚轮只翻动指针下的图片"),
            ]
        ):
            b = control(name, lambda i=i: self.set_mode(i), tip)
            b.setCheckable(True)
            b.setEnabled(i == 0 or self.total > 1)
            self.group.addButton(b, i)
            bar.addWidget(b)
        self.group.button(0).setChecked(True)
        self.variant = control("换 B 款", self.swap_variant, "1 | 3   ⇄   2 | 4")
        bar.addWidget(self.variant)
        bar.addStretch()
        bar.addWidget(control("−", lambda: self.zoom(0.8), "缩小   Ctrl + 滚轮"))
        bar.addWidget(control("适应", self.fit, "恢复两侧比例   0"))
        bar.addWidget(control("＋", lambda: self.zoom(1.25), "放大   Ctrl + 滚轮"))
        self.expand = control("全屏", self.fullscreen, "F11")
        bar.addWidget(self.expand)
        bar.addWidget(control("返回", self.accept, "Esc"))
        layout.addWidget(self.toolbar)
        panes = QHBoxLayout()
        panes.setSpacing(2)
        layout.addLayout(panes, 1)
        for i in range(2):
            panel = QWidget()
            stack = QVBoxLayout(panel)
            stack.setContentsMargins(0, 0, 0, 0)
            stack.setSpacing(0)
            image = Canvas(i)
            image.scroll.connect(self.navigate)
            image.activated.connect(self.activate)
            image.maximize.connect(self.maximize)
            stack.addWidget(image, 1)
            foot = QWidget()
            self.footers.append(foot)
            footer = QHBoxLayout(foot)
            footer.setContentsMargins(15, 10, 15, 10)
            badge = QLabel()
            caption = QLabel()
            caption.setTextFormat(Qt.PlainText)
            caption.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Preferred)
            footer.addWidget(badge)
            footer.addSpacing(6)
            footer.addWidget(caption, 1)
            for arrow, d in [("‹", -1), ("›", 1)]:
                footer.addWidget(
                    control(
                        arrow,
                        lambda i=i, d=d: self.navigate(i, d),
                        "上一页" if d < 0 else "下一页",
                    )
                )
            stack.addWidget(foot)
            panes.addWidget(panel, 1)
            self.panels.append(panel)
            self.images.append(image)
            self.captions.append(caption)
            self.badges.append(badge)
        for key, fn in [
            ("F11", self.fullscreen),
            ("0", self.fit),
            ("Space", self.accept),
            ("Left", lambda: self.navigate(self.active, -1)),
            ("Right", lambda: self.navigate(self.active, 1)),
            ("Up", lambda: self.navigate(self.active, -1)),
            ("Down", lambda: self.navigate(self.active, 1)),
        ]:
            QShortcut(key, self, activated=fn)
        self.render()

    @property
    def index(self):
        return min(self.total - 1, self.positions[self.active])

    def activate(self, side):
        if self.positions[side] >= self.total:
            return
        self.active = side
        for i, badge in enumerate(self.badges):
            badge.setStyleSheet(
                "font-weight:bold;color:" + ("#79edbe" if i == side else "#a5b3bb")
            )

    def set_mode(self, mode):
        if mode == self.mode:
            return
        focus = self.index if mode == 0 or self.mode == 3 else self.positions[0]
        previous = self.mode
        self.mode = mode
        self.group.button(mode).setChecked(True)
        if mode == 3 and previous in (1, 2) and self.positions[1] < self.total:
            self.render()
            return
        if mode == 1:
            origin = focus - focus % 2
        elif mode == 2:
            origin = focus - focus % 4 + focus % 2
        elif mode == 3:
            origin = min(focus, self.total - 2)
        else:
            origin = focus
        self.positions = [origin, origin + (2 if mode == 2 else 1)]
        self.active = int(focus == self.positions[1])
        self.fit()
        self.render()

    def swap_variant(self):
        base = self.positions[0]
        delta = -1 if base % 2 else 1
        if base + delta < self.total:
            self.positions = [base + delta, base + delta + 2]
            self.render()

    def navigate(self, side, d, independent=False):
        if self.mode == 3 or (independent and self.mode):
            if self.mode != 3:
                self.mode = 3
                self.group.button(3).setChecked(True)
            self.positions[1 - side] = min(self.total - 1, self.positions[1 - side])
            self.positions[side] = max(0, min(self.total - 1, self.positions[side] + d))
            self.active = side
        else:
            stride = (1, 2, 4)[self.mode]
            base = self.positions[0]
            phase = base % stride
            limit = phase + ((self.total - 1 - phase) // stride) * stride
            left = max(phase, min(limit, base + d * stride))
            self.positions = [left, left + (2 if self.mode == 2 else 1)]
            self.active = side if self.positions[side] < self.total else 0
        self.render()

    def maximize(self):
        if self.full:
            self.fullscreen()
        elif self.isMaximized():
            self.showNormal()
        else:
            self.showMaximized()

    def fullscreen(self):
        if self.full:
            self.toolbar.show()
            if self.was_max:
                self.showMaximized()
            else:
                self.showNormal()
        else:
            self.was_max = self.isMaximized()
            self.toolbar.hide()
            self.showFullScreen()
        self.full = not self.full
        for footer in self.footers:
            footer.setVisible(not self.full)

    def done(self, code):
        self.pool.clear()
        self.wanted.clear()
        super().done(code)

    def reject(self):
        if self.full:
            self.fullscreen()
        else:
            super().reject()

    def fit(self):
        for image in self.images:
            image.fit()

    def zoom(self, factor):
        for image in self.images:
            image.magnify(factor)

    def render(self):
        self.panels[1].setVisible(self.mode != 0)
        self.variant.setVisible(self.mode == 2)
        self.variant.setText("换 A 款" if self.positions[0] % 2 else "换 B 款")
        self.variant.setEnabled(
            bool(self.positions[0] % 2 or self.positions[0] + 1 < self.total)
        )
        if self.positions[self.active] >= self.total:
            self.active = 0
        self.activate(self.active)
        current = self.positions[: 2 if self.mode else 1]
        stride = (1, 2, 4, 1)[self.mode]
        near = [
            j + k
            for k in (0, stride, -stride)
            for j in current
            if 0 <= j + k < self.total
        ]
        self.wanted = {self.changes[j].source for j in near}
        self.cache = {k: v for k, v in self.cache.items() if k in self.wanted}
        for i, j in enumerate(current):
            if j >= self.total:
                self.badges[i].clear()
                self.captions[i].clear()
                self.images[i].image = None
                self.images[i].message = "本组没有下一张"
                self.images[i].update()
                continue
            file = self.changes[j].source
            self.badges[i].setText(f"{j + 1} / {self.total}")
            self.captions[i].setText(file.path.name)
            self.captions[i].setToolTip(str(file.path))
            self.display(i, file)
        for j in near:
            f = self.changes[j].source
            if f in self.pending or f in self.cache:
                continue
            job = Thumbnail(f, QSize(3200, 3200))
            job.signals.ready.connect(self.loaded)
            self.pending.add(f)
            self.pool.start(job, 2 if j in current else -1)

    def loaded(self, file, image):
        self.pending.discard(file)
        if file not in self.wanted:
            return
        self.cache[file] = QPixmap.fromImage(image)
        for i, j in enumerate(self.positions):
            if j < self.total and self.changes[j].source == file:
                self.display(i, file)

    def display(self, i, file):
        canvas = self.images[i]
        canvas.image = self.cache.get(file)
        canvas.message = "正在加载…" if canvas.image is None else "无法显示此文件"
        canvas.update()
