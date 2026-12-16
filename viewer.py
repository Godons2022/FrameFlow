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
    scroll = Signal(int, int, bool, bool)
    activated = Signal(int)
    maximize = Signal()
    transformed = Signal(int)

    def __init__(self, side):
        super().__init__()
        self.side = side
        self.fill = False
        self.image = None
        self.message = ""
        self.setMinimumSize(80, 80)
        self.zoom = 1.0
        self.focus = QPointF(0.5, 0.5)
        self.anchor = None
        self.delta = 0
        self.setMouseTracking(True)

    def fit(self):
        self.zoom = 1.0
        self.focus = QPointF(0.5, 0.5)
        self.setCursor(Qt.OpenHandCursor if self.fill else Qt.ArrowCursor)
        self.update()

    def extent(self):
        if self.image is None or self.image.isNull():
            return self.size()
        mode = Qt.KeepAspectRatioByExpanding if self.fill else Qt.KeepAspectRatio
        return self.image.size().scaled(self.size(), mode) * self.zoom

    def bounded_focus(self, point):
        size = self.extent()

        def limit(value, pane, length):
            margin = min(0.5, pane / (2 * max(1, length)))
            return max(margin, min(1 - margin, value))

        return QPointF(
            limit(point.x(), self.width(), size.width()),
            limit(point.y(), self.height(), size.height()),
        )

    def translate_view(self, delta):
        # Store the image coordinate under the panel center, independent of pixels.
        size = self.extent()
        focus = self.bounded_focus(self.focus)
        self.focus = self.bounded_focus(
            focus
            - QPointF(
                delta.x() / max(1, size.width()), delta.y() / max(1, size.height())
            )
        )
        self.update()
        self.transformed.emit(self.side)

    def copy_view(self, source):
        self.focus = QPointF(source.focus)
        self.zoom = source.zoom
        self.setCursor(
            Qt.OpenHandCursor if self.zoom > 1 or self.fill else Qt.ArrowCursor
        )
        self.update()

    def magnify(self, factor, point=None):
        self.focus = self.bounded_focus(self.focus)
        old = self.zoom
        self.zoom = min(16.0, max(1.0, old * factor))
        relative = (
            point - QRectF(self.rect()).center() if point is not None else QPointF()
        )
        self.setCursor(
            Qt.OpenHandCursor if self.zoom > 1 or self.fill else Qt.ArrowCursor
        )
        self.translate_view(relative * (1 - self.zoom / old))

    def paintEvent(self, event):
        p = QPainter(self)
        p.fillRect(self.rect(), QColor("#0c0f11"))
        if self.image is None or self.image.isNull():
            p.setPen(QColor("#87949d"))
            p.drawText(self.rect(), Qt.AlignCenter, self.message)
        else:
            p.setRenderHint(QPainter.SmoothPixmapTransform)
            size = self.extent()
            center = QRectF(self.rect()).center()
            focus = self.bounded_focus(self.focus)
            dest = QRectF(
                center.x() - focus.x() * size.width(),
                center.y() - focus.y() * size.height(),
                size.width(),
                size.height(),
            )
            p.drawPixmap(dest, self.image, QRectF(self.image.rect()))
        p.end()

    def wheelEvent(self, e):
        self.delta += e.angleDelta().y()
        steps = int(self.delta / 120)
        if not steps:
            return
        self.delta -= steps * 120
        if e.modifiers() & Qt.ControlModifier:
            if self.image is not None and not self.image.isNull():
                self.magnify(1.25**steps, e.position())
        else:
            self.scroll.emit(
                self.side,
                -steps,
                bool(e.modifiers() & Qt.ShiftModifier),
                bool(e.modifiers() & Qt.AltModifier),
            )
        e.accept()

    def mousePressEvent(self, e):
        self.activated.emit(self.side)
        if (self.zoom > 1 or self.fill) and e.button() == Qt.LeftButton:
            self.anchor = e.position()
            self.setCursor(Qt.ClosedHandCursor)

    def mouseMoveEvent(self, e):
        if self.anchor is not None:
            self.translate_view(e.position() - self.anchor)
            self.anchor = e.position()
            self.update()

    def mouseReleaseEvent(self, e):
        self.anchor = None
        if self.zoom > 1 or self.fill:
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
        self.setWindowTitle("FrameFlow   ·   排图看图")
        self.resize(parent.size())
        self.setMinimumSize(970, 500)
        self.setStyleSheet("""
        QDialog {background:#161a1e}
        QPushButton {padding:6px 9px;background:#22292e;border:1px solid #343e45}
        QPushButton:checked {color:#85f3c6;background:#203d35;border-color:#4c8977}
        QPushButton:hover {background:#33423f;color:white}
        QPushButton#page {min-height:34px;max-height:34px;font-size:15px;font-weight:bold;background:#263037;border:1px solid #3b484e;border-radius:9px}
        QPushButton#page:hover {background:#314942;border-color:#74dcb1;color:#adffdf}
        QPushButton#page:pressed {background:#21443b}
        QPushButton#page:disabled {background:#1b2125;color:#718089;border-color:#283037}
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
        self.page_buttons = []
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
        bar.setSpacing(5)
        self.group = QButtonGroup(self)
        for i, (name, tip) in enumerate(
            [
                ("单图", "一张一张翻看"),
                ("两张一组", "1 | 2   →   3 | 4"),
                ("隔张一组", "按奇数位或偶数位对比"),
                ("独立翻页", "滚轮只翻动指针下的图片"),
            ]
        ):
            b = control(name, lambda i=i: self.set_mode(i), tip)
            b.setCheckable(True)
            b.setEnabled(i == 0 or self.total > 1)
            self.group.addButton(b, i)
            bar.addWidget(b)
        self.group.button(0).setChecked(True)
        bar.addSpacing(9)
        self.parity = QButtonGroup(self)
        for i, (text, tip) in enumerate(
            [("奇数位", "1、3、5、7 …"), ("偶数位", "2、4、6、8 …")]
        ):
            b = control(text, lambda i=i: self.select_parity(i), tip)
            b.setCheckable(True)
            self.parity.addButton(b, i)
            bar.addWidget(b)
        bar.addSpacing(7)
        self.paging = QButtonGroup(self)
        for i, (name, tip) in enumerate(
            [("分组", "1、3 → 5、7"), ("连续", "1、3 → 3、5 → 5、7")]
        ):
            b = control(name, lambda i=i: self.change_paging(i), tip)
            b.setCheckable(True)
            self.paging.addButton(b, i)
            bar.addWidget(b)
        self.paging.button(
            int(parent.prefs.value("continuous", False, type=bool))
        ).setChecked(True)
        bar.addStretch()
        self.link = control("联动缩放", self.toggle_link, "同步两侧缩放与平移   L")
        self.link.setCheckable(True)
        self.link.setChecked(parent.prefs.value("linked_zoom", True, type=bool))
        bar.addWidget(self.link)
        bar.addSpacing(6)
        bar.addWidget(control("−", lambda: self.zoom(0.8), "缩小   Ctrl + 滚轮"))
        self.sizing = QButtonGroup(self)
        for i, (text, tip) in enumerate(
            [("适应", "显示完整图片   0"), ("铺满", "等比铺满窗格，可拖动查看边缘   F")]
        ):
            b = control(text, lambda i=i: self.set_sizing(bool(i)), tip)
            b.setCheckable(True)
            self.sizing.addButton(b, i)
            bar.addWidget(b)
        self.sizing.button(0).setChecked(True)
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
            image.transformed.connect(self.sync_view)
            image.scroll.connect(self.navigate)
            image.activated.connect(self.activate)
            image.maximize.connect(self.maximize)
            stack.addWidget(image, 1)
            foot = QWidget()
            self.footers.append(foot)
            footer = QHBoxLayout(foot)
            footer.setContentsMargins(12, 9, 12, 9)
            footer.setSpacing(8)
            badge = QLabel()
            caption = QLabel()
            caption.setTextFormat(Qt.PlainText)
            caption.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Preferred)
            footer.addWidget(badge)
            footer.addSpacing(6)
            footer.addWidget(caption, 1)
            for title, d in [("←  上一页", -1), ("下一页  →", 1)]:
                button = control(
                    title,
                    lambda i=i, d=d: self.navigate(i, d),
                    "Shift + 空格" if d < 0 else "空格",
                )
                button.setObjectName("page")
                button.setFixedHeight(48)
                button.setMinimumWidth(112)
                button.setMaximumWidth(196)
                button.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
                footer.addWidget(button, 1)
                self.page_buttons.append((i, d, button))
            stack.addWidget(foot)
            panes.addWidget(panel, 1)
            self.panels.append(panel)
            self.images.append(image)
            self.captions.append(caption)
            self.badges.append(badge)
        for key, fn in [
            ("F11", self.fullscreen),
            ("L", lambda: self.link.click() if self.mode else None),
            ("+", lambda: self.zoom(1.25)),
            ("-", lambda: self.zoom(0.8)),
            ("0", self.fit),
            ("F", lambda: self.set_sizing(not self.images[0].fill)),
            ("Space", lambda: self.navigate(self.active, 1)),
            ("Shift+Space", lambda: self.navigate(self.active, -1)),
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
        focus = (
            self.index
            if mode == 0 or self.mode == 3 or self.positions[0] >= self.total
            else self.positions[0]
        )
        previous = self.mode
        self.mode = mode
        self.group.button(mode).setChecked(True)
        if mode == 3 and previous in (1, 2) and max(self.positions) < self.total:
            self.render()
            return
        if mode == 1:
            origin = focus - focus % 2
        elif mode == 2:
            origin = focus - focus % self.stride + focus % 2
            if self.continuous and origin + 2 >= self.total and origin >= 2:
                origin -= 2
        elif mode == 3:
            origin = min(focus, self.total - 2)
        else:
            origin = focus
        self.positions = [origin, origin + (2 if mode == 2 else 1)]
        self.active = int(focus == self.positions[1])
        self.set_sizing(self.images[0].fill)
        self.render()

    @property
    def continuous(self):
        return self.mode == 2 and self.paging.checkedId() == 1

    @property
    def stride(self):
        return 2 if self.continuous else (1, 2, 4, 1)[self.mode]

    def change_paging(self, index):
        self.parent().prefs.setValue("continuous", bool(index))
        self.select_parity(min(self.positions) % 2)

    def select_parity(self, parity):
        base = min(self.positions) // self.stride * self.stride + parity
        if base >= self.total or (
            self.continuous and base + 2 >= self.total and base >= 2
        ):
            base -= self.stride
        self.positions = [base, base + 2]
        self.render()

    def page_delta(self, d):
        # In continuous mode the last visible pair is the end, not a half-empty page.
        base = min(self.positions) if self.mode else self.positions[0]
        end = self.total - 1
        if self.continuous:
            end -= max(self.positions) - base
        steps = max(-(base // self.stride), min(max(0, (end - base) // self.stride), d))
        return steps * self.stride

    def navigate(self, side, d, independent=False, temporary=False):
        if temporary and self.mode:
            self.positions[side] = max(0, min(self.total - 1, self.positions[side] + d))
            self.active = side
            self.render()
            return
        if self.mode == 3 or (independent and self.mode):
            if self.mode != 3:
                self.mode = 3
                self.group.button(3).setChecked(True)
            self.positions[1 - side] = min(self.total - 1, self.positions[1 - side])
            self.positions[side] = max(0, min(self.total - 1, self.positions[side] + d))
            self.active = side
        else:
            delta = self.page_delta(d)
            self.positions = [j + delta for j in self.positions]
            self.active = side if self.positions[side] < self.total else 1 - side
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
        self.set_sizing(False)

    def set_sizing(self, fill):
        self.sizing.button(int(fill)).setChecked(True)
        for image in self.images:
            image.fill = fill
            image.fit()
        self.update_zoom_labels()

    def update_zoom_labels(self):
        for i, image in enumerate(self.images):
            j = self.positions[i]
            if j >= self.total:
                continue
            text = f"{j + 1} / {self.total}"
            if image.zoom > 1:
                text += f"    ×{image.zoom:.2f}".rstrip("0").rstrip(".")
            self.badges[i].setText(text)

    def toggle_link(self):
        self.parent().prefs.setValue("linked_zoom", self.link.isChecked())
        if self.link.isChecked():
            self.sync_view(self.active)

    def sync_view(self, side):
        if self.positions[side] >= self.total:
            return
        self.activate(side)
        if self.mode and self.link.isChecked():
            self.images[1 - side].copy_view(self.images[side])
        self.update_zoom_labels()

    def zoom(self, factor):
        self.images[self.active].magnify(factor)

    def render(self):
        self.panels[1].setVisible(self.mode != 0)
        self.link.setVisible(self.mode != 0)
        for side, d, button in self.page_buttons:
            can_move = (
                0 <= self.positions[side] + d < self.total
                if self.mode == 3
                else bool(self.page_delta(d))
            )
            button.setEnabled(can_move)
        for button in self.parity.buttons() + self.paging.buttons():
            button.setVisible(self.mode == 2)
        self.parity.setExclusive(False)
        for i in range(2):
            self.parity.button(i).setChecked(all(j % 2 == i for j in self.positions))
        self.parity.setExclusive(True)
        if self.positions[self.active] >= self.total:
            self.active = 1 - self.active
        self.activate(self.active)
        current = self.positions[: 2 if self.mode else 1]
        stride = self.stride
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
        self.update_zoom_labels()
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
