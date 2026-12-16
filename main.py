import itertools
import re
import sys
from pathlib import Path

from PySide6.QtCore import QItemSelectionModel, QSettings, Qt, QThread, QTimer, Signal
from PySide6.QtGui import QColor, QIcon, QPalette, QShortcut
from PySide6.QtWidgets import (
    QApplication,
    QButtonGroup,
    QFileDialog,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QListWidgetItem,
    QMenu,
    QMessageBox,
    QPushButton,
    QSpinBox,
    QStackedWidget,
    QVBoxLayout,
    QWidget,
)

from engine import File, apply, check, plan
from motion import Switch
from preview import Queue, mark, mint, muted

STYLE = """
QWidget {color:#eef4f5;font:14px "Microsoft YaHei UI";background:transparent}
QWidget#window,QMessageBox,QMenu,QAbstractItemView,QToolTip {background:#13171b}
QWidget#side {background:#1c2227;border-left:1px solid #30373d}
QLabel#brand {font:700 23px "Segoe UI"}
QLabel#title {font:700 18px "Microsoft YaHei UI"}
QLabel#dim {color:#a3b0b9;font-size:13px}
QPushButton,QLineEdit,QComboBox,QSpinBox {border:1px solid #384048;border-radius:7px;padding:7px 12px;min-height:20px;background:#232a30}
QLineEdit,QComboBox,QSpinBox {background:#14191d;padding:8px}
QPushButton:hover,QPushButton:checked,QMenu::item:selected,QComboBox QAbstractItemView::item:selected {background:#344047;color:#86f6ca}
QPushButton:pressed {background:#40564e}
QPushButton:disabled,QComboBox:disabled,QLineEdit:disabled,QSpinBox:disabled {color:#66727c;background:#1c2227;border-color:#293137}
QPushButton#run:enabled,QPushButton#add {background:#79edbe;color:#102520;border:none;font-weight:bold}
QPushButton#run:enabled:hover,QPushButton#add:hover {background:#9ffbd7}
QPushButton#run {font-size:15px;font-weight:bold}
QPushButton#flat {border:none;background:transparent;padding:7px}
QPushButton#flat:hover {color:#79edbe;background:#242e33}
QLineEdit:focus,QSpinBox:focus,QComboBox:focus {border:1px solid #79edbe}
QListWidget {border:none;outline:none;background:#13171b}
QWidget#empty {border:1px dashed #41534f;border-radius:16px;background:#171e21}
QMenu::item {padding:8px 22px}
QToolTip {padding:6px;color:white;border:1px solid #435159}
QScrollBar:vertical{background:transparent;width:9px}
QScrollBar::handle:vertical{background:#425058;border-radius:4px;min-height:24px}
QScrollBar::add-line:vertical,QScrollBar::sub-line:vertical {height:0}
QPushButton#choice:checked {background:#233e37;border-color:#5fc79e;color:#90f5cc;font-weight:bold}
QPushButton#choice {padding:7px 8px}
QSpinBox::up-button,QSpinBox::down-button {width:24px;background:#262e34;border-radius:4px}
QSpinBox::up-arrow {image:url(ASSETS/up.svg)}
QSpinBox::down-arrow,QComboBox::down-arrow {image:url(ASSETS/down.svg)}
QSpinBox::up-arrow,QSpinBox::down-arrow {width:12px;height:9px}
QComboBox::drop-down {border:none;width:28px}
QComboBox::down-arrow {width:12px;height:9px}
"""


def label(t, style="dim"):
    obj = QLabel(t)
    obj.setObjectName(style)
    obj.setTextFormat(Qt.PlainText)
    return obj


def button(t, action, style="", tip=""):
    b = QPushButton(t)
    b.setObjectName(style)
    b.setCursor(Qt.PointingHandCursor)
    if action:
        b.clicked.connect(action)
    if tip:
        b.setToolTip(tip)
    return b


def row(parent, *items):
    layout = QHBoxLayout()
    layout.setSpacing(9)
    for item in items:
        if item is None:
            layout.addStretch()
        else:
            layout.addWidget(item)
    parent.addLayout(layout)
    return layout


def spin(value, low, high):
    obj = QSpinBox()
    obj.setRange(low, high)
    obj.setValue(value)
    return obj


class Writer(QThread):
    result = Signal(object, str)

    def __init__(self, changes):
        super().__init__()
        self.changes = changes

    def run(self):
        try:
            self.result.emit(apply(self.changes), "")
        except (OSError, ValueError, OverflowError) as e:
            self.result.emit(None, str(e))


class Window(QWidget):
    def __init__(self):
        super().__init__()
        self.setObjectName("window")
        self.setWindowTitle("FileOrder   ·   文件排序")
        self.setWindowIcon(QIcon(mark(128)))
        self.resize(1120, 720)
        self.setMinimumSize(1000, 660)
        self.setAcceptDrops(True)
        self.files = []
        self.orders = []
        self.history = []
        self.busy = False
        self.prefs = QSettings("Godons", "FileOrder")
        outer = QHBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(0)
        left = QVBoxLayout()
        outer.addLayout(left, 1)
        left.setContentsMargins(24, 21, 24, 16)
        left.setSpacing(16)
        logo = QLabel()
        logo.setPixmap(mark(36))
        self.undo = button(
            "↶  撤销上批",
            lambda: self.submit(True),
            "flat",
            "恢复上次操作的文件名和修改时间",
        )
        self.undo.hide()
        self.add = button("＋  添加文件", self.pick, "", "Ctrl + O")
        self.folder = button("添加文件夹", self.folder_pick, "", "仅导入第一层文件")
        row(
            left,
            logo,
            label("FileOrder", "brand"),
            None,
            self.undo,
            self.folder,
            self.add,
        )
        self.count = label("文件队列", "title")
        self.sort = button("排序  ▾", self.menu)
        self.reverse = button("反转", self.flip, "", "反转整个队列   Ctrl + R")
        self.play = button("试看", self.watch, "", "按队列顺序看图   空格")
        self.view = button("网格", self.toggle)
        self.view.setCheckable(True)
        self.view.setToolTip("切换列表 / 网格，Ctrl + 滚轮缩放网格")
        self.up = button("↑", lambda: self.step(-1), "", "上移  Alt + ↑")
        self.down = button("↓", lambda: self.step(1), "", "下移  Alt + ↓")
        self.remove = button("移出", self.delete, "", "从队列移出，保留磁盘文件  Del")
        self.clear = button("清空", self.clear_all, "flat")
        row(
            left,
            self.count,
            None,
            self.sort,
            self.reverse,
            self.play,
            self.view,
            self.up,
            self.down,
            self.remove,
            self.clear,
        )
        self.stack = QStackedWidget()
        left.addWidget(self.stack, 1)
        empty = QWidget()
        empty.setObjectName("empty")
        box = QVBoxLayout(empty)
        box.setSpacing(14)
        box.addStretch()
        art = QLabel()
        art.setPixmap(mark(68))
        for obj in [
            art,
            label("将文件或文件夹拖到这里", "title"),
            label("拖动调整顺序，预览新文件名和修改时间"),
        ]:
            box.addWidget(obj, 0, Qt.AlignCenter)
        box.addSpacing(8)
        box.addWidget(
            button("  选择文件    Ctrl + O  ", self.pick, "add"), 0, Qt.AlignCenter
        )
        box.addStretch()
        self.stack.addWidget(empty)
        self.queue = Queue()
        self.stack.addWidget(self.queue)
        self.queue.imported.connect(self.import_paths)
        self.queue.reordered.connect(self.reorder)
        self.queue.itemSelectionChanged.connect(self.selection)
        self.queue.itemDoubleClicked.connect(self.inspect)
        self.info = label("")
        self.info.setWordWrap(True)
        self.info.setMaximumHeight(46)
        left.addWidget(self.info)

        panel = QWidget()
        panel.setObjectName("side")
        panel.setFixedWidth(310)
        outer.addWidget(panel)
        side = QVBoxLayout(panel)
        side.setContentsMargins(24, 22, 24, 24)
        side.setSpacing(9)
        row(
            side,
            label("应用设置", "title"),
            None,
            button("恢复默认", self.reset, "flat"),
        )
        self.timing = Switch("调整修改时间")
        side.addWidget(self.timing)
        self.mode = QButtonGroup(self)
        self.time_options = QWidget()
        opt = QVBoxLayout(self.time_options)
        opt.setContentsMargins(0, 0, 0, 0)
        opt.setSpacing(10)
        choices = []
        for i, text in enumerate(("第一张最新", "第一张最早")):
            choice = button(text, None, "choice")
            choice.setCheckable(True)
            self.mode.addButton(choice, i)
            choices.append(choice)
        choices[0].setChecked(True)
        row(opt, *choices)
        self.interval = spin(1, 1, 86400)
        self.interval.setSuffix(" 秒")
        self.interval.setFixedWidth(126)
        row(opt, label("时间间隔"), None, self.interval)
        self.timeline = label("")
        opt.addWidget(self.timeline)
        side.addWidget(self.time_options)
        self.keep_time = label("保留原修改时间")
        side.addWidget(self.keep_time)
        line = QWidget()
        line.setFixedHeight(1)
        line.setStyleSheet("background:#354047")
        side.addSpacing(4)
        side.addWidget(line)
        self.naming = Switch("按顺序重命名")
        side.addWidget(self.naming)
        self.name_options = QWidget()
        form = QVBoxLayout(self.name_options)
        form.setContentsMargins(0, 0, 0, 0)
        form.setSpacing(8)
        side.addWidget(self.name_options)
        self.keep_name = label("保留原文件名")
        side.addWidget(self.keep_name)
        self.prefix = QLineEdit("P")
        self.suffix = QLineEdit()
        self.suffix.setPlaceholderText("可选")
        self.start = spin(1, 0, 99999999)
        self.digits = spin(2, 1, 12)
        for a, b, x, y in [
            ("前缀", "后缀", self.prefix, self.suffix),
            ("起始编号", "最少位数", self.start, self.digits),
        ]:
            for obj in [x, y]:
                obj.setFixedWidth(126)
            labels = [label(a), label(b)]
            for obj in labels:
                obj.setFixedWidth(126)
            row(form, *labels)
            row(form, x, y)
        self.sample = label("")
        self.sample.setStyleSheet(
            "color:#79edbe;font:bold 14px 'Microsoft YaHei UI';padding:6px 0"
        )
        row(form, label("首项示例"), self.sample, None)
        side.addStretch()
        self.status = label("")
        self.status.setWordWrap(True)
        self.status.setMaximumHeight(68)
        side.addWidget(self.status)
        self.run = button("应用排序", lambda: self.submit(False), "run")
        self.run.setFixedHeight(48)
        side.addWidget(self.run)
        self.timer = QTimer(self)
        self.timer.setSingleShot(True)
        self.timer.timeout.connect(self.refresh)
        for sig in (
            self.prefix.textChanged,
            self.suffix.textChanged,
            self.digits.valueChanged,
            self.start.valueChanged,
            self.interval.valueChanged,
        ):
            sig.connect(self.schedule)
        self.timing.toggled.connect(lambda: self.refresh())
        self.naming.toggled.connect(lambda: self.refresh())
        self.mode.idClicked.connect(lambda: self.refresh())
        for key, fn in [
            ("Ctrl+R", self.flip),
            ("Ctrl+O", self.pick),
            ("Alt+Up", lambda: self.step(-1)),
            ("Alt+Down", lambda: self.step(1)),
        ]:
            QShortcut(key, self, activated=fn)
        QShortcut(
            "Delete", self.queue, activated=self.delete, context=Qt.WidgetShortcut
        )
        QShortcut(
            "Ctrl+Z", self.queue, activated=self.undo_order, context=Qt.WidgetShortcut
        )
        QShortcut("Space", self.queue, activated=self.watch, context=Qt.WidgetShortcut)
        self.view.setChecked(self.prefs.value("grid", False, type=bool))
        self.toggle()
        self.refresh()

    def schedule(self):
        self.run.setEnabled(False)
        self.timer.start(110)

    def toggle(self):
        grid = self.view.isChecked()
        self.queue.toggle(grid)
        self.view.setText("列表" if grid else "网格")
        self.prefs.setValue("grid", grid)

    def reset(self):
        self.naming.setChecked(True)
        self.prefix.setText("P")
        self.suffix.clear()
        self.start.setValue(1)
        self.digits.setValue(2)
        self.timing.setChecked(True)
        self.mode.button(0).setChecked(True)
        self.interval.setValue(1)
        self.refresh()

    def pick(self):
        self.import_paths(QFileDialog.getOpenFileNames(self, "添加文件")[0])

    def folder_pick(self):
        folder = QFileDialog.getExistingDirectory(self, "添加文件夹")
        if folder:
            self.import_paths([folder])

    def dragEnterEvent(self, e):
        if not self.busy and e.mimeData().hasUrls():
            e.acceptProposedAction()

    def dropEvent(self, e):
        if not self.busy:
            self.import_paths(
                [u.toLocalFile() for u in e.mimeData().urls() if u.isLocalFile()]
            )
            e.acceptProposedAction()

    def import_paths(self, paths):
        seen = {f.path for f in self.files}
        old_count = len(self.files)
        skipped = []
        for raw in paths:
            p = Path(raw)
            try:
                group = sorted(p.iterdir(), key=natural) if p.is_dir() else [p]
            except OSError as e:
                skipped.append(str(e))
                continue
            for path in group:
                try:
                    if path.is_dir() or path in seen:
                        continue
                    if path != p and (
                        path.name.startswith(".")
                        or getattr(path.stat(), "st_file_attributes", 0) & 6
                    ):
                        continue
                    file = File.read(path)
                    seen.add(file.path)
                    self.files.append(file)
                except (ValueError, OSError) as e:
                    skipped.append(str(e))
        if len(self.files) != old_count:
            self.orders.clear()
        self.refresh()
        if self.files:
            self.queue.setFocus()
        if skipped:
            self.warn(f"跳过 {len(skipped)} 项\n" + "\n".join(skipped[:4]))

    def selected(self):
        return sorted(i.row() for i in self.queue.selectedIndexes())

    def selection(self):
        ids = self.selected()
        self.up.setEnabled(bool(ids and ids[0] > 0))
        self.down.setEnabled(bool(ids and ids[-1] < len(self.files) - 1))
        self.remove.setEnabled(bool(ids))
        self.count.setText(f"文件队列   {len(self.files)}")
        self.info.setStyleSheet("")
        self.info.setText(
            (f"已选 {len(ids)} 项   ·   " if ids else "")
            + (
                "拖动排序    ·    Ctrl+Z 撤回排序    ·    空格试看    ·    双击详情"
                if self.files
                else "仅在本机处理    ·    添加文件夹时只读取第一层文件"
            )
        )

    def remember(self):
        self.orders.append((self.files.copy(), self.selected()))
        self.orders = self.orders[-30:]

    def undo_order(self):
        if not self.orders or self.queue.drag_rows:
            return
        self.files, selected = self.orders.pop()
        self.refresh(selected)
        self.queue.pulse()
        self.info.setText("已撤回上一步排序   ·   磁盘文件未变动")

    def step(self, d):
        ids = self.selected()
        if not ids or ids[0] + d < 0 or ids[-1] + d >= len(self.files):
            return
        self.remember()
        for i in ids if d < 0 else reversed(ids):
            self.files[i], self.files[i + d] = self.files[i + d], self.files[i]
        self.refresh([i + d for i in ids])

    def reorder(self, ids, dest):
        selected = set(ids)
        rest = [f for i, f in enumerate(self.files) if i not in selected]
        at = dest - sum(i < dest for i in ids)
        result = rest[:at] + [self.files[i] for i in ids] + rest[at:]
        if result == self.files:
            return
        self.remember()
        self.files = result
        self.refresh(range(at, at + len(ids)))

    def delete(self):
        self.orders.clear()
        for i in reversed(self.selected()):
            self.files.pop(i)
        self.refresh([])

    def clear_all(self):
        self.orders.clear()
        self.files.clear()
        self.queue.cache.clear()
        self.queue.pool.clear()
        self.refresh()

    def flip(self):
        if len(self.files) < 2:
            return
        selected = [len(self.files) - 1 - i for i in reversed(self.selected())]
        self.remember()
        self.files.reverse()
        self.refresh(selected)
        self.queue.pulse()

    def watch(self):
        if not self.files:
            return
        from viewer import Viewer

        if self.timer.isActive():
            self.refresh()
        viewer = Viewer(
            self.queue.changes,
            max(0, self.queue.currentRow() if self.selected() else 0),
            self,
        )
        viewer.exec()
        self.queue.setCurrentRow(viewer.index)
        self.queue.scrollToItem(self.queue.currentItem())
        self.queue.setFocus()
        viewer.deleteLater()

    def menu(self):
        menu = QMenu(self)
        for text in [
            "文件名 · 自然排序",
            "修改时间 · 最新在前",
            "修改时间 · 最早在前",
        ]:
            menu.addAction(text)
        a = menu.exec(self.sort.mapToGlobal(self.sort.rect().bottomLeft()))
        if not a:
            return
        self.remember()
        idx = menu.actions().index(a)
        if idx == 0:
            self.files.sort(key=lambda f: natural(f.path))
        else:
            self.files.sort(key=lambda f: f.modified, reverse=idx == 1)
        self.refresh([])

    def direction(self):
        return (
            (-1 if self.mode.checkedId() == 0 else 1) if self.timing.isChecked() else 0
        )

    def make_plan(self):
        return plan(
            self.files,
            self.prefix.text(),
            self.start.value(),
            self.digits.value(),
            self.suffix.text(),
            self.direction(),
            self.interval.value(),
            self.naming.isChecked(),
        )

    def refresh(self, select=None, applied=False):
        self.timer.stop()
        n = len(self.files)
        naming = self.naming.isChecked()
        timing = self.timing.isChecked()
        self.time_options.setVisible(timing)
        self.keep_time.setVisible(not timing)
        self.name_options.setVisible(naming)
        self.keep_name.setVisible(not naming)
        for obj in (self.clear, self.view, self.play):
            obj.setEnabled(n > 0)
        for obj in (self.sort, self.reverse):
            obj.setEnabled(n > 1)
        self.stack.setCurrentIndex(int(bool(n)))
        example = (
            self.prefix.text()
            + str(self.start.value()).zfill(self.digits.value())
            + self.suffix.text()
        )
        self.sample.setText(
            self.sample.fontMetrics().elidedText(
                example + (self.files[0].path.suffix if n else ".jpg")
                if naming
                else "保留原文件名",
                Qt.ElideMiddle,
                184,
            )
        )
        self.run.setText(f"应用到全部 {n} 个文件" if n else "等待添加文件")
        error = ""
        changes = plan(self.files, rename=False, direction=0)
        try:
            if not applied:
                changes = self.make_plan()
            check(changes)
            if (
                n
                and not applied
                and all(
                    c.target.name == c.source.path.name
                    and c.modified == c.source.modified
                    for c in changes
                )
            ):
                error = "没有需要应用的更改"
        except (ValueError, OSError) as e:
            error = str(e)
        if not naming and not timing:
            error = "请开启修改时间或重命名"
        from datetime import datetime

        if n > 1 and timing and not error:

            def stamp(c):
                return datetime.fromtimestamp(c.modified / 1e9).strftime(
                    "%H:%M:%S"
                    if (n - 1) * self.interval.value() < 86400
                    else "%m/%d %H:%M"
                )

            self.timeline.setText(
                f"首张 {stamp(changes[0])}   →   末张 {stamp(changes[-1])}"
            )
        else:
            self.timeline.setText(
                "每张比上一张"
                + ("早" if self.direction() < 0 else "晚")
                + f" {self.interval.value()} 秒"
            )
        self.queue.changes = changes
        q = self.queue
        q.blockSignals(True)
        while q.count() > n:
            q.takeItem(q.count() - 1)
        while q.count() < n:
            q.addItem(QListWidgetItem())
        for i, c in enumerate(changes):
            q.item(i).setToolTip(f"{c.source.path}\n→ {c.target.name}")
        if select is not None:
            q.clearSelection()
            for i in select:
                q.item(i).setSelected(True)
            if select:
                q.setCurrentRow(select[0], QItemSelectionModel.NoUpdate)
                q.scrollToItem(q.item(select[0]))
        q.blockSignals(False)
        q.viewport().update()
        self.selection()
        if select is not None:
            q.setFocus()
        self.run.setEnabled(bool(n and not error and not applied))
        if applied:
            self.run.setText("已应用排序")
        self.status.setStyleSheet(f"color:{'#ffae93' if error else muted}")
        self.status.setToolTip(error)
        self.status.setText(
            error if len(error) < 72 else error[:18] + "…" + error[-48:]
        )
        if not error:
            order = (
                "修改时间" + ("降序" if self.direction() < 0 else "升序")
                if timing
                else "文件名升序"
            )
            self.status.setText(
                "看图软件中选择「"
                + order
                + "」"
                + ("\n也可按文件名升序浏览" if naming and timing else "")
            )

        if (
            applied
            and timing
            and any(
                (a.modified - b.modified) * self.direction() >= 0
                for a, b in itertools.pairwise(changes)
            )
        ):
            self.status.setStyleSheet("color:#ffae93")
            self.status.setText("磁盘未保留时间顺序，请增大时间间隔或按文件名查看")

    def inspect(self, item):
        c = self.queue.changes[self.queue.row(item)]
        from datetime import datetime

        def date(ns):
            return datetime.fromtimestamp(ns / 1e9).strftime("%Y-%m-%d %H:%M:%S")

        QMessageBox.information(
            self,
            "文件详情",
            f"原文件   {c.source.path}\n新名称   {c.target.name}\n大小   {c.source.identity[2]:,} B\n修改时间   {date(c.source.modified)} → {date(c.modified)}",
        )

    def warn(self, text):
        dialog = QMessageBox(QMessageBox.Warning, "请检查文件", "", parent=self)
        dialog.setTextFormat(Qt.PlainText)
        dialog.setText(text)
        dialog.exec()

    def submit(self, undo):
        if self.busy:
            return
        if not undo:
            if self.timer.isActive():
                self.refresh()
            if not self.run.isEnabled():
                return
        changes = self.history if undo else self.queue.changes
        title = "撤销上批" if undo else "应用排序"
        message = (
            "恢复上一批文件的原名和修改时间。"
            if undo
            else (
                "在原文件夹内"
                + ("重命名" if self.naming.isChecked() else "保留原名")
                + "，"
                + (
                    f"修改时间每张相隔 {self.interval.value()} 秒，{self.mode.checkedButton().text()}"
                    if self.timing.isChecked()
                    else "保留修改时间"
                )
                + "。"
            )
        )
        if self.history and not undo:
            message += "\n成功后将替换上一批撤销记录。"
        dialog = QMessageBox(
            QMessageBox.Question,
            title,
            f"{message}\n共 {len(changes)} 个文件。",
            parent=self,
        )
        ok = dialog.addButton(title, QMessageBox.AcceptRole)
        cancel = dialog.addButton("取消", QMessageBox.RejectRole)
        dialog.setDefaultButton(cancel)
        dialog.exec()
        if dialog.clickedButton() != ok:
            return
        self.busy = True
        self.setEnabled(False)
        self.run.setText("处理中…")
        self.worker = Writer(changes)
        self.worker.result.connect(self.done)
        self.undoing = undo
        self.worker.start()

    def done(self, result, error):
        self.worker.wait()
        self.busy = False
        self.setEnabled(True)
        if error:
            self.refresh()
            self.warn(error)
            return
        if self.undoing:
            # Inverse of undo has the restored files as its sources.
            mapping = {c.target: c.source for c in result}
            restored_paths = {f.path for f in mapping.values()}
            self.files = [
                mapping.get(f.path, f)
                for f in self.files
                if f.path in mapping or f.path not in restored_paths
            ]
            self.history = []
        else:
            self.history = result
            self.files = [c.source for c in result]
        self.orders.clear()
        self.undo.setVisible(bool(self.history))
        self.refresh([], applied=not self.undoing)
        self.info.setStyleSheet(f"color:{mint}")
        self.info.setText(
            ("已恢复 " if self.undoing else "已处理 ")
            + f"{len(result)} 个文件   ·   "
            + ("已撤销上批操作" if self.undoing else "关闭窗口前可撤销上批操作")
        )

    def closeEvent(self, event):
        if self.busy:
            event.ignore()
        else:
            self.queue.pool.clear()


def natural(path):
    return [
        int(s) if s.isdigit() else s for s in re.split(r"(\d+)", path.name.casefold())
    ]


def application():
    app = QApplication(sys.argv)
    app.setStyle("Fusion")
    palette = app.palette()
    for role, color in [
        (QPalette.Window, "#1c2227"),
        (QPalette.Base, "#161a1e"),
        (QPalette.Text, "#eef4f5"),
        (QPalette.ButtonText, "#eef4f5"),
        (QPalette.Button, "#30373d"),
        (QPalette.Highlight, "#29624e"),
        (QPalette.WindowText, "#eef4f5"),
    ]:
        palette.setColor(role, QColor(color))
    app.setPalette(palette)
    app.setStyleSheet(
        STYLE.replace("ASSETS", (Path(__file__).parent / "assets").as_posix())
    )
    return app


if __name__ == "__main__":
    app = application()
    window = Window()
    window.show()
    if sys.argv[1:] == ["--smoke-test"]:
        QTimer.singleShot(600, app.quit)
    sys.exit(app.exec())
