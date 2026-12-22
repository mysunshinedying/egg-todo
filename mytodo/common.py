"""여러 화면이 같이 쓰는 것: 글꼴, 화면 크기, 선 아이콘, 버튼, 스위치."""
import re
from pathlib import Path

from PySide6.QtCore import QPointF, QRectF, QSize, Qt
from PySide6.QtGui import QColor, QFont, QFontDatabase, QPainter, QPainterPath, QPen
from PySide6.QtWidgets import QAbstractButton, QComboBox, QSizePolicy, QSlider

HERE = Path(__file__).resolve().parent
IMAGES = "그림 (*.png *.jpg *.jpeg *.bmp *.gif *.webp)"
SUIT, FAMILY = {}, {}
SCALE = [1.0]
TEXT = [1.0]  # 글자만 따로 키우는 배율. 화면 크기에 곱해진다


def px(n):
    """화면 크기 설정이 적용된 길이."""
    return max(1, round(n * SCALE[0]))


def load_fonts():
    for weight, file in ((500, "Medium"), (700, "Bold")):
        fid = QFontDatabase.addApplicationFont(str(HERE / "fonts" / f"SUIT-{file}.ttf"))
        names = QFontDatabase.applicationFontFamilies(fid) if fid >= 0 else []
        SUIT[weight] = names[0] if names else "Malgun Gothic"
    FAMILY.update(SUIT)


def set_family(name):
    FAMILY.update({w: name for w in (500, 700)} if name and name not in SUIT.values() else SUIT)


def font(size, weight=500, scaled=True):
    f = QFont((FAMILY if scaled else SUIT).get(weight, "Malgun Gothic"))
    f.setPixelSize(px(size * TEXT[0]) if scaled else size)
    f.setWeight(QFont.Weight(weight))
    f.setHintingPreference(QFont.PreferNoHinting)
    return f


# 18x18 칸에 그린 선 아이콘. 대문자는 절대, 소문자는 상대 좌표. O = 원(중심 x, y, 반지름)
ICONS = {
    "pin": "M6 2h6l-1 5 3 3H4l3-3zM9 10v6", "mini": "M7 2v5H2M11 16v-5h5M2 2l5 5M16 16l-5-5",
    "big": "M11 2h5v5M7 16H2v-5M16 2l-6 6M2 16l6-6", "gear": "M3 5h12M3 9h12M3 13h12M6 3.5v3M12 7.5v3M8 11.5v3",
    "x": "M4 4l10 10M14 4L4 14", "minus": "M4 13h10", "plus": "M9 3v12M3 9h12", "note": "M4 2h7l3 3v11H4zM7 8h4M7 11h4",
    "cal": "M3 4h12v11H3zM3 7.5h12M6 2v3M12 2v3", "trash": "M3 5h12M7 5V3h4v2M5 5l.7 10h6.6L13 5",
    "chev": "M6 4l5 5-5 5", "down": "M4 6l5 5 5-5", "left": "M11 4L6 9l5 5", "check": "M4 9.5L7.5 13 14 5.5",
    "box": "M2 4h14v3H2zM3.5 7v8h11V7M7 10h4", "hide": "M2 9Q9 0 16 9Q9 18 2 9zO9 9 2",
    "back": "M6 4L2.500 7.500L6 11M2.500 7.500h8a4 4 0 0 1 0 8h-3",
}
ICONS["back"] = "M6 4L2.5 7.5 6 11M2.5 7.5H11Q15 7.5 15 11Q15 14.5 11 14.5H8"
_paths = {}


def icon_path(name):
    if name in _paths:
        return _paths[name]
    path, x, y = QPainterPath(), 0.0, 0.0
    for cmd, body in re.findall(r"([A-Za-z])([^A-Za-z]*)", ICONS[name]):
        n = [float(v) for v in re.findall(r"-?(?:\d+\.?\d*|\.\d+)", body)]
        rel, c = cmd.islower(), cmd.upper()
        if c == "Z":
            path.closeSubpath()
        elif c in "HV":
            for v in n:
                if c == "H":
                    x = x + v if rel else v
                else:
                    y = y + v if rel else v
                path.lineTo(x, y)
        elif c == "O":
            path.addEllipse(QPointF(n[0], n[1]), n[2], n[2])
        elif c == "Q":
            for i in range(0, len(n), 4):
                x, y = n[i + 2], n[i + 3]
                path.quadTo(n[i], n[i + 1], x, y)
        else:
            for i in range(0, len(n), 2):
                x, y = (x + n[i], y + n[i + 1]) if rel else (n[i], n[i + 1])
                path.moveTo(x, y) if c == "M" and i == 0 else path.lineTo(x, y)
    _paths[name] = path
    return path


def draw_icon(p, name, rect, color, size=16, width=1.4, turn=0):
    """rect 가운데에 아이콘을 그린다. size는 실제 픽셀."""
    p.save()
    p.setRenderHint(QPainter.Antialiasing)
    p.translate(QRectF(rect).center())
    p.rotate(turn)
    p.scale(size / 18, size / 18)
    p.translate(-9, -9)
    p.setBrush(Qt.NoBrush)
    p.setPen(QPen(QColor(color), width, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
    p.drawPath(icon_path(name))
    p.restore()


class IconButton(QAbstractButton):
    def __init__(self, win, icon, tip, act, size=28, glyph=16, width=1.4):
        super().__init__()
        self.win, self.icon_, self.size_, self.glyph, self.width_, self.lit = win, icon, size, glyph, width, False
        self.setToolTip(tip)
        self.setAccessibleName(tip)
        self.setCursor(Qt.PointingHandCursor)
        self.setFocusPolicy(Qt.TabFocus)
        self.setAttribute(Qt.WA_Hover)
        self.clicked.connect(lambda: act())
        self.fit()

    def fit(self):
        self.setFixedSize(px(self.size_), px(self.size_))

    def paintEvent(self, _):
        p, t = QPainter(self), self.win.t
        if self.lit:
            p.fillRect(self.rect(), QColor(t["accent"]))
        elif self.underMouse() or self.hasFocus():
            p.fillRect(self.rect(), QColor(t["soft"]))
        draw_icon(p, self.icon_, self.rect(), t["on_accent"] if self.lit else t["icon"], px(self.glyph), self.width_)


def hand(root):
    """누를 수 있는 것들 위에서는 손가락 커서가 나오게 한다."""
    for kind in (QAbstractButton, QComboBox, QSlider):
        for w in root.findChildren(kind):
            w.setCursor(Qt.PointingHandCursor)
            if kind is QComboBox:
                w.view().viewport().setCursor(Qt.PointingHandCursor)


# ── 설정 같은 창: 테마와 상관없이 흰색 또는 검정 ──
def plain(dark):
    return dict(paper="#232326", ink="#FBF9FD", sub="#B7B0BC", line="#3D3B41", edge="#5A5760", main="#FBF9FD", on_main="#232326",
                off="#5A5760", soft="#333237") if dark else \
        dict(paper="#FFFFFF", ink="#35313A", sub="#6B6472", line="#E8E6EA", edge="#C9C5CD", main="#35313A", on_main="#FFFFFF",
             off="#A8A3AD", soft="#F1F0F2")


def style(c):
    down = (HERE / "data" / "down.png").as_posix()
    return f"""
        * {{ font-family: '{SUIT.get(500)}'; font-size: 14px; color: {c['ink']}; }}
        QMessageBox QPushButton, QProgressDialog QPushButton {{ min-width: 84px; }}
        QDialog, QScrollArea, QWidget#page {{ background: {c['paper']}; border: 0; }}
        QLabel {{ background: transparent; }}
        QLabel#head {{ font-family: '{SUIT.get(700)}'; font-weight: 700; font-size: 13px; }}
        QLabel#title {{ font-family: '{SUIT.get(700)}'; font-weight: 700; font-size: 16px; }}
        QLabel#sub {{ font-size: 12px; color: {c['sub']}; }}
        QPushButton {{ background: {c['paper']}; border: 1px solid {c['edge']}; padding: 0 12px; min-height: 30px; font-size: 13px; }}
        QPushButton:hover, QPushButton:focus {{ background: {c['soft']}; }}
        QPushButton:disabled {{ color: {c['off']}; }}
        QPushButton#main {{ background: {c['main']}; color: {c['on_main']}; border: 0; font-family: '{SUIT.get(700)}'; font-weight: 700; }}
        QPushButton#main:disabled {{ background: {c['off']}; }}
        QPushButton#sticker {{ padding: 0; min-height: 0; border: 2px solid {c['line']}; font-size: 20px; }}
        QPushButton#sticker:checked {{ border: 2px solid {c['main']}; }}
        QPushButton#danger {{ background: #9E0000; color: #FFFFFF; border: 0; }}
        QComboBox, QLineEdit, QKeySequenceEdit QLineEdit {{ background: {c['paper']}; border: 1px solid {c['edge']}; padding: 0 9px; min-height: 30px;
            selection-background-color: {c['main']}; selection-color: {c['on_main']}; }}
        QComboBox::drop-down {{ border: 0; width: 24px; }}
        QComboBox::down-arrow {{ image: url("{down}"); width: 12px; height: 12px; }}
        QComboBox QAbstractItemView {{ background: {c['paper']}; selection-background-color: {c['soft']}; selection-color: {c['ink']}; }}
        QCheckBox {{ background: transparent; }}
        QListWidget {{ background: {c['paper']}; border: 1px solid {c['line']}; }}
        QListWidget::item {{ padding: 5px; }}
        QListWidget::item:selected {{ background: {c['soft']}; color: {c['ink']}; }}
        QSlider {{ background: transparent; }}
        QSlider::groove:horizontal {{ height: 4px; border-radius: 2px; background: {c['edge']}; }}
        QSlider::sub-page:horizontal {{ border-radius: 2px; background: {c['main']}; }}
        QSlider::handle:horizontal {{ width: 14px; margin: -5px 0; border-radius: 7px; background: {c['main']}; }}
        QToolTip {{ color: #35313A; background: #FFFFFF; border: 1px solid #C9C5CD; }}
    """


class Switch(QAbstractButton):
    def __init__(self, c, text, on, changed, sub=""):
        super().__init__(checkable=True, checked=bool(on))
        self.c, self.sub = c, sub
        self.setText(text)
        self.setFixedHeight(46 if sub else 34)
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
        self.setAttribute(Qt.WA_Hover)
        self.toggled.connect(changed)

    def sizeHint(self):
        return QSize(200, self.height())

    def paintEvent(self, _):
        p, c, w, h = QPainter(self), self.c, self.width(), self.height()
        p.setRenderHint(QPainter.Antialiasing)
        p.setPen(QColor(c["ink"] if self.isEnabled() else c["off"]))
        p.setFont(font(14, scaled=False))
        p.drawText(QRectF(0, 4 if self.sub else 0, w - 44, 20 if self.sub else h), Qt.AlignLeft | Qt.AlignVCenter, self.text())
        if self.sub:
            p.setPen(QColor(c["sub"]))
            p.setFont(font(12, scaled=False))
            p.drawText(QRectF(0, 24, w - 44, 18), Qt.AlignLeft | Qt.AlignVCenter, self.sub)
        r = QRectF(w - 35, h / 2 - 9, 34, 18)
        p.setPen(QPen(QColor(c["ink"]), 1) if self.hasFocus() else Qt.NoPen)
        p.setBrush(QColor(c["main"] if self.isChecked() and self.isEnabled() else c["off"]))
        p.drawRoundedRect(r, 9, 9)
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(c["paper"] if self.isChecked() else "#FFFFFF"))
        p.drawEllipse(QPointF(r.right() - 9 if self.isChecked() else r.left() + 9, r.center().y()), 7, 7)
