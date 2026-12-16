from PySide6.QtCore import QEasingCurve, QSize, Qt, QVariantAnimation
from PySide6.QtGui import QColor, QFont, QPainter
from PySide6.QtWidgets import QAbstractButton


def tween(parent, duration, callback):
    animation = QVariantAnimation(parent)
    animation.setDuration(duration)
    animation.setEasingCurve(QEasingCurve.OutCubic)
    animation.setStartValue(0.0)
    animation.setEndValue(1.0)
    animation.valueChanged.connect(callback)
    return animation


class Switch(QAbstractButton):
    def __init__(self, title):
        super().__init__()
        self.setText(title)
        self.setCheckable(True)
        self.setChecked(True)
        self.setFixedHeight(34)
        self.setCursor(Qt.PointingHandCursor)
        self.progress = 1.0
        self.motion = tween(self, 155, self.frame)
        self.toggled.connect(self.animate)

    def sizeHint(self):
        return QSize(260, 34)

    def animate(self, on):
        self.motion.stop()
        self.motion.setStartValue(self.progress)
        self.motion.setEndValue(float(on))
        self.motion.start()

    def frame(self, t):
        self.progress = t
        self.update()

    def paintEvent(self, e):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.setPen(QColor("#eef4f5" if self.isChecked() else "#a6b1ba"))
        font = QFont("Microsoft YaHei UI")
        font.setPixelSize(16)
        font.setBold(True)
        p.setFont(font)
        p.drawText(self.rect(), Qt.AlignVCenter | Qt.AlignLeft, self.text())
        x = self.width() - 45
        p.setPen(
            QColor("#effff7") if self.hasFocus() or self.underMouse() else Qt.NoPen
        )
        p.setBrush(QColor("#79edbe" if self.isChecked() else "#48535d"))
        p.drawRoundedRect(x, 5, 44, 24, 12, 12)
        p.setPen(Qt.NoPen)
        p.setBrush(QColor("#113327" if self.isChecked() else "#e1e7ec"))
        p.drawEllipse(x + 4 + round(20 * self.progress), 9, 16, 16)
        p.end()
