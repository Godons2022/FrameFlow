from datetime import datetime

from PySide6.QtCore import (
    QObject,
    QPoint,
    QRect,
    QRunnable,
    QSize,
    Qt,
    QThreadPool,
    QTimer,
    Signal,
)
from PySide6.QtGui import (
    QColor,
    QFont,
    QImageReader,
    QPainter,
    QPainterPath,
    QPen,
    QPixmap,
)
from PySide6.QtWidgets import QApplication, QListWidget, QStyle, QStyledItemDelegate

from motion import QVariantAnimation, tween

mint = "#79EDBE"
ink = "#121619"
muted = "#98A6AE"
white = "#EFF4F5"
center = Qt.AlignCenter


def mark(size):
    from pathlib import Path

    from PySide6.QtSvg import QSvgRenderer

    pix = QPixmap(size, size)
    pix.fill(Qt.transparent)
    painter = QPainter(pix)
    QSvgRenderer(str(Path(__file__).parent / "assets" / "fileorder.svg")).render(
        painter
    )
    painter.end()
    return pix


class Signals(QObject):
    ready = Signal(object, object)


class Thumbnail(QRunnable):
    def __init__(self, file, bounds=None):
        super().__init__()
        self.file = file
        self.bounds = bounds or QSize(440, 320)
        self.signals = Signals()

    def run(self):
        reader = QImageReader(str(self.file.path))
        reader.setAutoTransform(True)
        size = reader.size()
        if size.isValid():
            reader.setScaledSize(
                size.scaled(self.bounds, Qt.KeepAspectRatio)
                if size.width() > self.bounds.width()
                or size.height() > self.bounds.height()
                else size
            )
        self.signals.ready.emit(self.file, reader.read())


class Preview(QStyledItemDelegate):
    def sizeHint(self, opt, index):
        return self.parent().cell()

    def paint(self, p, opt, index):
        view = self.parent()
        i = index.row()
        if i >= len(view.changes):
            return
        # The drag projection collapses selected rows without mutating the queue.
        number = i
        if view.drag_rows:
            if i >= len(view.remaining):
                return
            c = view.changes[view.remaining[i]]
            if view.slot is not None:
                if i >= view.slot:
                    number += len(view.drag_rows)
                planned = view.changes[number]
                name = planned.target.name
                ext = planned.source.path.suffix
                if ext:
                    name = name[: -len(ext)]
                from engine import Change

                c = Change(
                    c.source,
                    c.source.path.with_name(name + c.source.path.suffix)
                    if view.rename
                    else c.source.path,
                    planned.modified if view.retime else c.source.modified,
                )
        else:
            c = view.changes[i]
        r = opt.rect.adjusted(3, 3, -3, -3)
        p.save()
        p.setRenderHint(QPainter.Antialiasing)
        if view.drag_rows and view.slot is not None:
            gap = round(11 * view.gap.currentValue())
            if i == view.slot:
                r.adjust(gap if view.grid else 0, 0 if view.grid else gap, 0, 0)
            if i == view.slot - 1:
                r.adjust(0, 0, -gap if view.grid else 0, 0 if view.grid else -gap)
        p.setClipRect(r)
        p.translate(r.topLeft())
        w, h = r.width(), r.height()
        selected = not view.drag_rows and opt.state & QStyle.State_Selected
        hover = not view.drag_rows and opt.state & QStyle.State_MouseOver
        p.setBrush(QColor("#203C36" if selected else "#293137" if hover else "#1D2328"))
        p.setPen(QColor(mint) if selected else Qt.NoPen)
        p.drawRoundedRect(1, 1, w - 2, h - 2, 9, 9)

        if view.flash.state() == QVariantAnimation.Running and selected:
            p.setPen(Qt.NoPen)
            p.setBrush(
                QColor(121, 237, 190, round(100 * (1 - view.flash.currentValue())))
            )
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
            label(10, h - 68, 35, 20, str(number + 1), white, True, center, 12)
            label(50, h - 68, w - 62, 20, c.source.path.name, muted, size=12)
            label(12, h - 48, w - 24, 22, c.target.name, mint, True)
            label(12, h - 25, w - 24, 19, stamp, muted, size=11)
        else:
            a = (w - 290) // 2
            label(0, 0, 48, h, f"{number + 1:02}", muted, False, center, 12)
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
        self.anchor = None
        self.slot = None
        self.drag_rows = []
        self.scroll = QTimer(self)
        self.scroll.setInterval(16)
        self.scroll.timeout.connect(self.edge_scroll)
        self.lift = tween(self, 150, lambda _: self.viewport().update())
        self.gap = tween(self, 105, lambda _: self.viewport().update())
        self.flash = tween(self, 370, lambda _: self.viewport().update())
        self.rename = self.retime = True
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
        self.setDragDropMode(QListWidget.DropOnly)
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

    def mouseDoubleClickEvent(self, event):
        self.anchor = None
        super().mouseDoubleClickEvent(event)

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

    def pulse(self):
        self.flash.stop()
        self.flash.start()

    def mousePressEvent(self, e):
        super().mousePressEvent(e)
        if e.button() == Qt.LeftButton and self.indexAt(e.pos()).isValid():
            self.anchor = e.pos()

    def mouseMoveEvent(self, e):
        if self.anchor is not None and e.buttons() & Qt.LeftButton:
            if not self.drag_rows:
                if (
                    e.pos() - self.anchor
                ).manhattanLength() < QApplication.startDragDistance():
                    return
                self.begin_drag()
            self.track(e.pos())
        else:
            super().mouseMoveEvent(e)

    def begin_drag(self):
        self.drag_rows = sorted(i.row() for i in self.selectedIndexes())
        if not self.drag_rows:
            return
        picked = set(self.drag_rows)
        self.remaining = [i for i in range(self.count()) if i not in picked]
        self.viewport().setCursor(Qt.ClosedHandCursor)
        self.lift.start()
        self.scroll.start()

    def track(self, pos):
        if not self.drag_rows:
            return
        previous = self.slot
        self.pointer = pos
        area = self.viewport().rect()
        if not area.adjusted(-20, -22, 20, 22).contains(pos):
            self.slot = None
        else:
            # Hit-test against stable cell centers, independent of the animated gap.
            x = max(0, min(pos.x(), area.width() - 2))
            y = max(0, min(pos.y(), area.height() - 2))
            idx = self.indexAt(QPoint(x, y))
            if not idx.isValid() and self.grid:
                idx = self.indexAt(QPoint(2, y))
                if idx.isValid():
                    self.slot = min(
                        self.count(), idx.row() + area.width() // self.cell().width()
                    )
                else:
                    self.slot = self.count()
            elif not idx.isValid():
                self.slot = self.count()
            else:
                center = self.visualRect(idx).center()
                self.slot = idx.row() + int(
                    x > center.x() if self.grid else y > center.y()
                )
        if self.slot is not None:
            self.slot = min(self.slot, len(self.remaining))
        if previous != self.slot:
            self.gap.stop()
            self.gap.start()
        self.viewport().update()

    def edge_scroll(self):
        if self.slot is None:
            return
        y = self.pointer.y()
        h = self.viewport().height()
        speed = min(0, y - 42) + max(0, y - h + 42)
        if speed:
            bar = self.verticalScrollBar()
            bar.setValue(bar.value() + int(speed * 0.38))
            self.track(self.pointer)

    def finish_drag(self, commit):
        self.anchor = None
        if not self.drag_rows:
            return
        rows, dest = self.drag_rows, self.slot
        self.lift.stop()
        self.gap.stop()
        self.scroll.stop()
        self.drag_rows = []
        self.slot = None
        self.viewport().unsetCursor()
        self.setState(QListWidget.NoState)
        if commit and dest is not None:
            self.reordered.emit(
                rows,
                self.remaining[dest] if dest < len(self.remaining) else self.count(),
            )
            self.pulse()
        self.viewport().update()

    def mouseReleaseEvent(self, e):
        if self.drag_rows:
            self.track(e.pos())
            self.finish_drag(e.button() == Qt.LeftButton)
            e.accept()
        else:
            self.anchor = None
            super().mouseReleaseEvent(e)

    def keyPressEvent(self, e):
        if self.drag_rows:
            if e.key() == Qt.Key_Escape:
                self.finish_drag(False)
            e.accept()
        else:
            super().keyPressEvent(e)

    def focusOutEvent(self, e):
        self.finish_drag(False)
        super().focusOutEvent(e)

    def paintEvent(self, e):
        super().paintEvent(e)
        if not self.drag_rows or self.slot is None:
            return
        p = QPainter(self.viewport())
        p.setRenderHint(QPainter.Antialiasing)
        last = self.slot == len(self.remaining) and bool(self.remaining)
        rect = self.visualItemRect(self.item(self.slot - int(last)))
        if (
            self.grid
            and not last
            and self.slot
            and rect.left() < 5
            and self.pointer.x() > self.viewport().width() // 2
        ):
            rect = self.visualItemRect(self.item(self.slot - 1))
            last = True
        p.setPen(QPen(QColor(mint), 3, Qt.SolidLine, Qt.RoundCap))
        if self.grid:
            x = rect.right() - 2 if last else rect.left() + 2
            p.drawLine(x, rect.top() + 5, x, rect.bottom() - 5)

        else:
            line_y = rect.bottom() - 2 if last else rect.top() + 2
            p.drawLine(7, line_y, rect.right() - 7, line_y)
            p.setBrush(QColor(mint))
            p.drawEllipse(QPoint(7, line_y), 3, 3)
            p.drawEllipse(QPoint(rect.right() - 7, line_y), 3, 3)
        pos = self.slot + 1
        total = len(self.drag_rows)
        file = self.changes[self.drag_rows[0]].source
        title = file.path.name if total == 1 else f"已选 {total} 项"
        t = self.lift.currentValue()
        w = round(256 + 100 * (1 - t))
        h = round(36 + 30 * (1 - t))
        x = max(5, min(self.pointer.x() - 42, self.viewport().width() - w - 6))
        y = (
            self.pointer.y() - h - 12
            if self.pointer.y() > h + 16
            else self.pointer.y() + 12
        )
        y = max(3, min(y, self.viewport().height() - h - 3))
        p.translate(x, y)
        p.setPen(Qt.NoPen)
        p.setBrush(QColor("#70000000"))
        p.drawRoundedRect(0, 4, w, h, 9, 9)
        p.setBrush(QColor(mint))
        p.drawRoundedRect(0, 0, w, h, 9, 9)
        pix = self.thumbnail(file)
        if pix and not pix.isNull():
            p.drawPixmap(
                5,
                5,
                pix.scaled(h - 10, h - 10, Qt.KeepAspectRatio, Qt.SmoothTransformation),
            )
        p.setPen(QColor(ink))
        p.drawText(
            QRect(h + 3, 0, w - h - 102, h),
            Qt.AlignVCenter,
            p.fontMetrics().elidedText(title, Qt.ElideMiddle, w - h - 102),
        )
        p.drawText(
            QRect(w - 96, 0, 84, h), Qt.AlignVCenter | Qt.AlignRight, f"→ 第 {pos} 位"
        )
        p.end()
