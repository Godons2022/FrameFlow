from datetime import datetime

from PySide6.QtCore import QObject, QRect, QRunnable, QSize, Qt, QThreadPool, Signal
from PySide6.QtGui import (
    QColor,
    QFont,
    QImageReader,
    QPainter,
    QPainterPath,
    QPen,
    QPixmap,
)
from PySide6.QtWidgets import QListWidget, QStyle, QStyledItemDelegate

mint = "#79EDBE"
ink = "#121619"
muted = "#98A6AE"
white = "#EFF4F5"
center = Qt.AlignCenter


def mark(size):
    pic = QPixmap(size, size)
    pic.fill(Qt.transparent)
    p = QPainter(pic)
    p.setRenderHint(QPainter.Antialiasing)
    p.scale(size / 64, size / 64)
    p.setPen(Qt.NoPen)
    p.setBrush(QColor(mint))
    p.drawRoundedRect(0, 0, 64, 64, 15, 15)
    p.setPen(QPen(QColor(ink), 5, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
    for y, x in [(18, 46), (32, 38), (46, 30)]:
        p.drawLine(17, y, x, y)
    p.drawLine(46, 30, 46, 47)
    p.drawLine(40, 41, 46, 47)
    p.drawLine(52, 41, 46, 47)
    p.end()
    return pic


class Signals(QObject):
    ready = Signal(object, object)


class Thumbnail(QRunnable):
    def __init__(self, file):
        super().__init__()
        self.file = file
        self.signals = Signals()

    def run(self):
        reader = QImageReader(str(self.file.path))
        reader.setAutoTransform(True)
        size = reader.size()
        if size.isValid():
            reader.setScaledSize(size.scaled(440, 320, Qt.KeepAspectRatio))
        self.signals.ready.emit(self.file, reader.read())


class Preview(QStyledItemDelegate):
    def sizeHint(self, opt, index):
        return self.parent().cell()

    def paint(self, p, opt, index):
        view = self.parent()
        i = index.row()
        if i >= len(view.changes):
            return
        c = view.changes[i]
        r = opt.rect.adjusted(3, 3, -3, -3)
        p.save()
        p.setRenderHint(QPainter.Antialiasing)
        p.setClipRect(r)
        p.translate(r.topLeft())
        w, h = r.width(), r.height()
        selected = opt.state & QStyle.State_Selected
        hover = opt.state & QStyle.State_MouseOver
        p.setBrush(QColor("#203C36" if selected else "#293137" if hover else "#1D2328"))
        p.setPen(QColor(mint) if selected else Qt.NoPen)
        p.drawRoundedRect(1, 1, w - 2, h - 2, 9, 9)

        def label(
            x,
            y,
            width,
            height,
            text,
            color=white,
            bold=False,
            align=Qt.AlignLeft | Qt.AlignVCenter,
            size=13,
        ):
            font = QFont("Microsoft YaHei UI")
            font.setPixelSize(size)
            font.setBold(bold)
            p.setFont(font)
            p.setPen(QColor(color))
            p.drawText(
                QRect(x, y, width, height),
                align,
                p.fontMetrics().elidedText(text, Qt.ElideMiddle, width),
            )

        grid = view.grid
        box = QRect(9, 9, w - 18, h - 80) if grid else QRect(48, 8, 64, h - 16)
        path = QPainterPath()
        path.addRoundedRect(box.toRectF(), 6, 6)
        if not grid:
            p.fillPath(path, QColor("#101417"))
        pix = view.thumbnail(c.source)
        if pix and not pix.isNull():
            p.save()
            p.setClipPath(path)
            p.setRenderHint(QPainter.SmoothPixmapTransform)
            size = pix.size().scaled(
                box.size(),
                Qt.KeepAspectRatio if grid else Qt.KeepAspectRatioByExpanding,
            )
            target = QRect(0, 0, size.width(), size.height())
            target.moveCenter(box.center())
            p.drawPixmap(target, pix)
            p.restore()
        else:
            label(
                box.x(),
                box.y(),
                box.width(),
                box.height(),
                c.source.path.suffix[1:].upper() or "FILE",
                muted,
                True,
                center,
                11,
            )
        stamp = datetime.fromtimestamp(c.modified / 1e9).strftime("%m/%d  %H:%M:%S")
        if grid:
            p.setBrush(QColor("#DF121619"))
            p.setPen(Qt.NoPen)
            p.drawRoundedRect(10, h - 68, 35, 20, 5, 5)
            label(10, h - 68, 35, 20, str(i + 1), white, True, center, 12)
            label(50, h - 68, w - 62, 20, c.source.path.name, muted, size=12)
            label(12, h - 48, w - 24, 22, c.target.name, mint, True)
            label(12, h - 25, w - 24, 19, stamp, muted, size=11)
        else:
            a = (w - 290) // 2
            label(0, 0, 48, h, f"{i + 1:02}", muted, False, center, 12)
            label(126, 0, a, h, c.source.path.name)
            label(126 + a, 0, 32, h, "→", muted, False, center, 17)
            label(162 + a, 0, a, h, c.target.name, mint, True)
            label(w - 126, 0, 114, h, stamp, muted, False, center, 12)
        p.restore()


class Queue(QListWidget):
    imported = Signal(list)
    reordered = Signal(list, int)

    def __init__(self):
        super().__init__()
        self.grid = False
        self.zoom = 178
        self.changes = []
        self.cache = {}
        self.pool = QThreadPool(self)
        self.pool.setMaxThreadCount(3)
        self.setSelectionMode(QListWidget.ExtendedSelection)
        self.setMouseTracking(True)
        self.setVerticalScrollMode(QListWidget.ScrollPerPixel)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.setItemDelegate(Preview(self))
        self.setUniformItemSizes(True)
        self.setDragDropMode(QListWidget.DragDrop)
        self.setDefaultDropAction(Qt.MoveAction)
        self.setDropIndicatorShown(True)
        self.setResizeMode(QListWidget.Adjust)

    def cell(self):
        w = self.viewport().width()
        return (
            QSize((w - 16) // max(1, (w - 16) // self.zoom), self.zoom + 24)
            if self.grid
            else QSize(w, 74)
        )

    def toggle(self, grid):
        self.grid = grid
        self.setFlow(QListWidget.LeftToRight if grid else QListWidget.TopToBottom)
        self.setWrapping(grid)
        self.doItemsLayout()

    def thumbnail(self, file):
        if file not in self.cache:
            if len(self.cache) > 450:
                self.cache.pop(next(iter(self.cache)))
            self.cache[file] = None
            if file.path.suffix.lower() in {
                ".jpg",
                ".jpeg",
                ".png",
                ".bmp",
                ".webp",
                ".gif",
                ".tiff",
                ".tif",
                ".ico",
            }:
                job = Thumbnail(file)
                job.signals.ready.connect(self.loaded)
                self.pool.start(job)
        return self.cache[file]

    def loaded(self, file, image):
        if file in self.cache:
            self.cache[file] = QPixmap.fromImage(image) if not image.isNull() else None
            self.viewport().update()

    def wheelEvent(self, e):
        if self.grid and e.modifiers() & Qt.ControlModifier:
            self.zoom = max(
                140, min(340, self.zoom + (20 if e.angleDelta().y() > 0 else -20))
            )
            self.doItemsLayout()
            e.accept()
        else:
            super().wheelEvent(e)

    def dragEnterEvent(self, e):
        if e.mimeData().hasUrls():
            e.acceptProposedAction()
        else:
            super().dragEnterEvent(e)

    def dragMoveEvent(self, e):
        if e.mimeData().hasUrls():
            e.acceptProposedAction()
        else:
            super().dragMoveEvent(e)

    def dropEvent(self, e):
        if e.mimeData().hasUrls():
            self.imported.emit(
                [u.toLocalFile() for u in e.mimeData().urls() if u.isLocalFile()]
            )
            e.acceptProposedAction()
        elif e.source() == self:
            pos = e.position().toPoint()
            idx = self.indexAt(pos)
            dest = self.count()
            if idx.isValid():
                point = self.visualRect(idx).center()
                dest = idx.row() + int(
                    pos.x() > point.x() if self.grid else pos.y() > point.y()
                )
            rows = sorted(j.row() for j in self.selectedIndexes())
            e.ignore()
            self.reordered.emit(rows, dest)
