"""할일 창: 보통 모드와 미니모드."""
import datetime as dt
import time

from PySide6.QtCore import QPoint, QPointF, QRect, QRectF, Qt, QTimer
from PySide6.QtGui import QColor, QCursor, QFontMetrics, QGuiApplication, QIcon, QImageReader, QKeySequence, QPainter, QPen, QShortcut
from PySide6.QtWidgets import QApplication, QFrame, QHBoxLayout, QLineEdit, QMenu, QScrollArea, QVBoxLayout, QWidget

from . import ownicon, theme, win as winapi
from .common import HERE, IMAGES, SCALE, TEXT, IconButton, draw_icon, font, plain, px, set_family, style
from .listview import Archive, TodoList, day_text
from .slides import Slides
from .stickers import Stickers

FULL, MINI = (440, 600), 300
PAD = 200  # 스티커가 있을 때만 생기는 창 둘레의 투명한 여백


class Bar(QWidget):
    """끌어서 창을 옮길 수 있는 빈 자리."""

    def __init__(self, win):
        super().__init__()
        self.win, self.from_ = win, None
        self.setFocusPolicy(Qt.ClickFocus)

    def mousePressEvent(self, e):
        if e.button() == Qt.LeftButton:
            self.from_ = e.position()

    def mouseMoveEvent(self, e):
        if self.from_ is not None and (e.position() - self.from_).manhattanLength() > 3:
            self.from_ = None
            self.win.windowHandle().startSystemMove()

    def mouseReleaseEvent(self, e):
        self.from_ = None

    def mouseDoubleClickEvent(self, e):
        """제목 줄을 더블클릭하면 미니모드로, 미니모드에서 그림이나 할일 줄을 더블클릭하면 원래 크기로."""
        self.from_ = None
        if e.button() == Qt.LeftButton and (self.win.mini or self is self.win.title):
            QTimer.singleShot(0, lambda on=not self.win.mini: self.win.set_mini(on))


class TitleBar(Bar):
    def __init__(self, win):
        super().__init__(win)
        self.row = QHBoxLayout(self)
        self.row.setSpacing(0)
        self.row.addStretch(1)
        self.pin = IconButton(win, "pin", "항상 위에", lambda: win.set_pinned(not win.pinned))
        self.office = IconButton(win, "hide", "일코 모드", win.toggle_office)
        self.buttons = [self.pin, self.office, IconButton(win, "mini", "미니모드", lambda: win.set_mini(True)),
                        IconButton(win, "gear", "설정", win.open_settings), IconButton(win, "minus", "최소화", win.minimize), IconButton(win, "x", "닫기 (트레이에 남아 있습니다)", win.hide)]
        for b in self.buttons:
            self.row.addWidget(b)

    def fit(self):
        self.setFixedHeight(px(36))
        self.row.setContentsMargins(0, 0, px(6), 0)
        for b in self.buttons:
            b.fit()
        self.pin.lit, self.office.lit = self.win.pinned, self.win.office

    def paintEvent(self, _):
        p, w = QPainter(self), self.win
        p.setPen(QColor(w.t["ink"]))
        p.setFont(font(13, 700))
        name, x = w.name(), px(14)
        p.drawText(QRect(x, 0, px(240), self.height()), Qt.AlignVCenter, name)
        x += QFontMetrics(font(13, 700)).horizontalAdvance(name) + px(7)
        p.setFont(font(12))
        p.drawText(QRect(x, 0, px(240), self.height()), Qt.AlignVCenter, f"{w.left}개 남음")


class Header(Bar):
    """위쪽 그림. 그림 편집기와 넘기기는 캘린더와 같은 부품을 쓴다."""

    def __init__(self, win):
        super().__init__(win)
        self.store, self.adjusting, self.sizing, self.busy, self.over = win.store, False, False, False, False
        self.setAttribute(Qt.WA_Hover)
        self.setMouseTracking(True)
        self.slides = Slides(self, win.store)

    # Slides, CoverManager 가 쓰는 이름들
    @property
    def bw(self):
        return self.width()

    def cover_height(self):
        return self.height() if self.isVisibleTo(self.win) else 0

    def cover_area(self):
        return self.rect()

    def redraw(self):
        self.win.lay_out()
        self.update()

    def paintEvent(self, _):
        if self.slides.items:
            p = QPainter(self)
            p.setRenderHint(QPainter.SmoothPixmapTransform)
            self.slides.paint(p, QRectF(self.rect()), self.over)

    def mouseDoubleClickEvent(self, e):
        if self.arrow(e.position()):
            self.mousePressEvent(e)  # 화살표를 빨리 누르는 중
        else:
            super().mouseDoubleClickEvent(e)

    def enterEvent(self, _):
        self.over = True
        self.update()

    def leaveEvent(self, _):
        self.over = False
        self.update()

    def arrow(self, pos):
        if len(self.slides.items) > 1:
            for step, spot in zip((-1, 1), self.slides.arrows(QRectF(self.rect()))):
                if spot.contains(pos):
                    return step
        return 0

    def mouseMoveEvent(self, e):
        self.setCursor(Qt.PointingHandCursor if self.arrow(e.position()) else Qt.ArrowCursor)
        super().mouseMoveEvent(e)

    def mousePressEvent(self, e):
        step = self.arrow(e.position())
        if step and e.button() == Qt.LeftButton:
            self.slides.go(step)
        else:
            super().mousePressEvent(e)

    def contextMenuEvent(self, e):
        m = QMenu(self)
        if len(self.slides.items) > 1:
            m.addAction("다음 그림", lambda: self.slides.go(1))
            m.addAction("이전 그림", lambda: self.slides.go(-1))
            auto = m.addAction("자동으로 넘기기", lambda: (self.slides.set_auto(not self.slides.auto), self.win.tell()))
            auto.setCheckable(True)
            auto.setChecked(self.slides.auto)
            m.addSeparator()
        m.addAction("자르기·회전", self.edit_cover)
        m.addAction("그림 관리", self.manage)
        m.addAction("이 그림 빼기", lambda: self.remove_cover(self.slides.index))
        m.exec(e.globalPos())

    def add_covers(self, paths):
        folder, saved = self.store.folder / "cover", []
        folder.mkdir(exist_ok=True)
        for n, path in enumerate(paths):
            reader = QImageReader(str(path))
            reader.setDecideFormatFromContent(True)  # 확장자가 없거나 틀려도 읽는다
            reader.setAutoTransform(True)
            size = reader.size()
            if size.isValid() and max(size.width(), size.height()) > 2600:
                reader.setScaledSize(size.scaled(2600, 2600, Qt.KeepAspectRatio))
            image, out = reader.read(), folder / f"{dt.datetime.now():%Y%m%d%H%M%S%f}{n}.png"
            if not image.isNull() and image.save(str(out)):
                saved.append({"path": str(out), "edit": None, "focus": [0.5, 0.5]})
        if saved:
            self.slides.items += saved
            self.slides.index = len(self.slides.items) - len(saved)
            self.slides.save()
        return len(saved)

    def remove_cover(self, i):
        self.slides.anim.stop()
        del self.slides.items[i]
        if self.slides.index > i:
            self.slides.index -= 1
        self.slides.save()

    def edit_cover(self, i=None):
        from PySide6.QtGui import QImage
        from . import cover
        i = self.slides.index if i is None else i
        if not 0 <= i < len(self.slides.items):
            return
        item = self.slides.items[i]
        image = QImage(item["path"])
        if image.isNull():
            return
        self.busy = True
        dialog = cover.CoverEditor(image, item.get("edit"), 3.0, self.win.plain_css())
        if dialog.exec():
            self.slides.items[i] = {**item, "edit": dialog.result_edit(), "focus": [0.5, 0.5]}
            self.slides.index = i
            self.slides.save()
        self.busy = False

    def manage(self):
        from . import cover
        self.busy = True
        cover.CoverManager(self, self.win.plain_css(), IMAGES).exec()
        self.busy = False


class MiniRow(Bar):
    """미니모드에서 보이는 가장 급한 할일 하나."""

    def __init__(self, win):
        super().__init__(win)
        self.first, self.over = None, False
        self.setMouseTracking(True)
        self.setAttribute(Qt.WA_Hover)
        self.big = IconButton(win, "big", "원래 크기로", lambda: win.set_mini(False))
        self.big.setParent(self)

    def fit(self):
        self.setFixedHeight(px(46))
        self.big.fit()
        self.big.move(self.width() - px(34), px(9))

    def resizeEvent(self, _):
        self.big.move(self.width() - px(34), px(9))

    def box(self):
        return QRect(px(13), px(15), px(17), px(17))

    def paintEvent(self, _):
        p, t, w = QPainter(self), self.win.t, self.width()
        p.setRenderHint(QPainter.Antialiasing)
        right = w - px(40)
        if self.first:
            p.setPen(QPen(QColor(t["icon"]), 1.5 * max(1, px(10) / 10)))
            p.drawRoundedRect(QRectF(self.box()).adjusted(.75, .75, -.75, -.75), px(3), px(3))
            due, urgent = day_text(self.first["due"])
            p.setFont(font(12, 700))
            n = p.fontMetrics().horizontalAdvance(due)
            p.setPen(QColor(t["red"] if urgent else t["ink"]))
            p.drawText(QRect(right - n, 0, n + 2, self.height()), Qt.AlignVCenter, due)
            right -= n + px(8)
        x = px(39) if self.first else px(14)
        p.setFont(font(15, 700))
        p.setPen(QColor(t["ink"]))
        text = self.first["title"] if self.first else "남은 할일이 없습니다"
        if self.first and self.win.hide_titles and not self.over:
            p.setPen(Qt.NoPen)
            p.setBrush(QColor(t["line"]))
            p.drawRoundedRect(QRectF(x, self.height() / 2 - px(4), min(right - x, px(130)), px(8)), px(4), px(4))
        else:
            p.drawText(QRect(x, 0, right - x, self.height()), Qt.AlignVCenter, p.fontMetrics().elidedText(text, Qt.ElideRight, right - x))

    def on_box(self, pos):
        return self.first and self.box().adjusted(-px(6), -px(6), px(6), px(6)).contains(pos)

    def mouseMoveEvent(self, e):
        self.setCursor(Qt.PointingHandCursor if self.on_box(e.position().toPoint()) else Qt.ArrowCursor)
        super().mouseMoveEvent(e)

    def mousePressEvent(self, e):
        if e.button() == Qt.LeftButton and self.on_box(e.position().toPoint()):
            self.win.store.toggle(self.first["id"])
            self.win.reload()
        else:
            super().mousePressEvent(e)

    def mouseDoubleClickEvent(self, e):
        if not self.on_box(e.position().toPoint()):
            super().mouseDoubleClickEvent(e)

    def enterEvent(self, _):
        self.over = True
        self.update()

    def leaveEvent(self, _):
        self.over = False
        self.update()


class InputRow(QWidget):
    def __init__(self, win):
        super().__init__()
        self.win = win
        self.row = QHBoxLayout(self)
        self.row.setSpacing(0)
        self.edit = QLineEdit()
        self.edit.setPlaceholderText("할일을 쓰고 Enter")
        self.edit.setAccessibleName("새 할일")
        self.edit.returnPressed.connect(self.add)
        self.plus = IconButton(win, "plus", "추가", self.add, 30, 17, 1.7)
        self.row.addWidget(self.edit, 1)
        self.row.addWidget(self.plus)

    def fit(self):
        mini, t = self.win.mini, self.win.t
        self.setFixedHeight(px(39 if mini else 45))
        self.row.setContentsMargins(px(13), 0, px(6), 0)
        self.plus.fit()
        ink = t["on_soft"] if mini else t["ink"]
        self.edit.setFont(font(13 if mini else 15))
        self.edit.setStyleSheet(f"QLineEdit {{ background: transparent; border: 0; color: {ink}; "
                                f"selection-background-color: {t['accent']}; selection-color: {t['on_accent']}; }}")
        pal = self.edit.palette()
        pal.setColor(pal.ColorRole.PlaceholderText, QColor(theme.mix(ink, t["soft"] if mini else t["body"], .35)))
        self.edit.setPalette(pal)

    def add(self):
        text = " ".join(self.edit.text().split())
        self.edit.clear()
        if text:
            self.win.store.add(text)
            self.win.reload()
        self.edit.setFocus()

    def paintEvent(self, _):
        p, t, w, line = QPainter(self), self.win.t, self.width(), px(1.5)
        p.fillRect(QRect(0, 0 if self.win.mini else self.height() - line, w, line), QColor(t["accent"]))


class Bottom(QWidget):
    """보관함 줄. 방금 지운 게 있으면 잠깐 되돌리기를 보여준다."""

    def __init__(self, win):
        super().__init__()
        self.win, self.gone = win, None
        self.setCursor(Qt.PointingHandCursor)
        self.timer = QTimer(self, singleShot=True, interval=8000, timeout=self.forget)

    def forget(self):
        self.gone = None
        self.update()

    def paintEvent(self, _):
        p, t, w, h = QPainter(self), self.win.t, self.width(), self.height()
        draw_icon(p, "box", QRect(px(13), 0, px(16), h), t["box"], px(15))
        p.setPen(QColor(t["on_soft"]))
        p.setFont(font(12))
        text = f"보관함 {len(self.win.archive.items)}"
        p.drawText(QRect(px(36), 0, w, h), Qt.AlignVCenter, text)
        left = px(36) + p.fontMetrics().horizontalAdvance(text) + px(14)
        room = w - left - px(14)
        if self.gone is not None:
            p.setFont(font(12, 700))
            tail = "  되돌리기"
            n = p.fontMetrics().horizontalAdvance(tail)
            name = "" if self.win.hide_titles else f"'{p.fontMetrics().elidedText(self.gone, Qt.ElideRight, max(0, room - n - px(60)))}' "
            p.drawText(QRect(left, 0, room, h), Qt.AlignVCenter | Qt.AlignRight, f"{name}지움{tail}")
        elif self.win.archive_open:
            p.drawText(QRect(left, 0, room, h), Qt.AlignVCenter | Qt.AlignRight, "접기")

    def mousePressEvent(self, e):
        if e.button() != Qt.LeftButton:
            return
        if self.gone is not None and e.position().x() > self.width() / 2:
            self.win.undo()
        else:
            self.win.archive_open = not self.win.archive_open
            self.win.lay_out()


def scroller(child):
    s = QScrollArea()
    s.setWidgetResizable(True)
    s.setFrameShape(QFrame.NoFrame)
    s.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
    s.setFocusPolicy(Qt.NoFocus)
    if child:
        s.setWidget(child)
    return s


class Window(QWidget):
    def __init__(self, store):
        super().__init__(None, Qt.Window | Qt.FramelessWindowHint)
        self.store, self.t, self.left, self.ready, self.archive_open = store, {}, 0, False, False
        self.pinned, self.mini, self.office = store.get("pinned", False), store.get("mini", False), store.get("office", False)
        self.settings, self.day, self.actions_ = None, dt.date.today(), {}
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.setMouseTracking(True)
        self.setAcceptDrops(True)
        self.pad = 0
        self.prepare_look()
        self.box = box = QVBoxLayout(self)
        box.setContentsMargins(1, 1, 1, 1)
        box.setSpacing(0)
        self.title, self.header, self.minirow, self.input = TitleBar(self), Header(self), MiniRow(self), InputRow(self)
        self.scroll = scroller(None)
        self.list = TodoList(self, self.scroll)
        self.scroll.setWidget(self.list)
        self.archive = Archive(self)
        self.archive_scroll = scroller(self.archive)
        self.bottom = Bottom(self)
        for w, k in ((self.title, 0), (self.header, 0), (self.minirow, 0), (self.input, 0), (self.scroll, 1),
                     (self.archive_scroll, 0), (self.bottom, 0)):
            box.addWidget(w, k)
        self.stickers = Stickers(self)
        QShortcut(QKeySequence.Undo, self, self.undo)
        self.saver = QTimer(self, singleShot=True, interval=500, timeout=self.save_place)
        self.shown_at = time.monotonic()
        if winapi.WINDOWS:
            self.cover_check = QTimer(self, interval=300, timeout=self.check_covered)
            self.cover_check.start()
        self.clock = QTimer(self, interval=60000, timeout=self.minute)
        self.clock.start()
        self.store.archive_old()
        self.apply_look()
        self.bring_place()
        self.ready = True

    # ── 창 본체(여백을 뺀 부분) ──
    @property
    def bw(self):
        return self.width() - 2 * self.pad

    @property
    def bh(self):
        return self.height() - 2 * self.pad

    def body(self):
        return self.geometry().adjusted(self.pad, self.pad, -self.pad, -self.pad)

    def set_body(self, r):
        self.setGeometry(r.adjusted(-self.pad, -self.pad, self.pad, self.pad))

    def fit_pad(self):
        """스티커가 보일 때만 둘레 여백을 둔다. 본체는 화면에서 움직이지 않는다."""
        pad = px(PAD) if self.stickers.shown else 0
        if pad == self.pad:
            return
        was, ready, self.ready = self.body(), self.ready, False
        self.setMinimumSize(1, 1)
        self.setMaximumSize(16777215, 16777215)
        self.pad = pad
        self.box.setContentsMargins(pad + 1, pad + 1, pad + 1, pad + 1)
        self.set_body(was)
        self.ready = ready

    # ── 모양 ──
    def name(self):
        return "업무 목록" if self.office else "에그투두"

    @property
    def hide_titles(self):
        return self.office and self.store.get("office_titles", False)

    def plain_css(self):
        return style(plain(self.t["dark"]))

    def prepare_look(self):
        s = self.store
        SCALE[0] = s.get("scale", 100) / 100
        TEXT[0] = s.get("text", 100) / 100
        set_family(s.get("font", ""))
        self.t = theme.make(s.get("theme", "pink"), s.get("dark", False), s.get("custom"))  # 일코 모드여도 테마 색은 그대로
        self.alpha = s.get("alpha", 100) / 100

    def apply_look(self):
        """테마, 크기, 글꼴, 일코 모드가 바뀌었을 때 전체를 다시 맞춘다."""
        self.prepare_look()
        t = self.t
        self.setWindowTitle(self.name())
        self.setWindowIcon(self.icon())
        bar = (f"QScrollArea {{ background: transparent; border: 0; }} QScrollBar:vertical {{ width: {px(5)}px; background: transparent; margin: 0; }}"
               f"QScrollBar::handle:vertical {{ background: {t['line']}; min-height: {px(24)}px; border-radius: {px(5) // 2}px; }}"
               "QScrollBar::add-line, QScrollBar::sub-line { height: 0; } QScrollBar::add-page, QScrollBar::sub-page { background: transparent; }")
        for s, child in ((self.scroll, self.list), (self.archive_scroll, self.archive)):
            s.setStyleSheet(bar)
            s.viewport().setAutoFillBackground(False)
            child.setAutoFillBackground(False)
        QApplication.instance().setStyleSheet(
            f"QMenu {{ background: {plain(t['dark'])['paper']}; color: {plain(t['dark'])['ink']}; border: 1px solid {plain(t['dark'])['edge']}; padding: 4px 0; "
            f"font-family: '{font(13).family()}'; font-size: {font(13).pixelSize()}px; }} QMenu::item {{ padding: {px(6)}px {px(22)}px; }} "
            f"QMenu::item:selected {{ background: {t['soft']}; color: {t['on_soft']}; }} "
            f"QMenu::separator {{ height: 1px; background: {plain(t['dark'])['line']}; margin: 4px 0; }}"
            "QToolTip { color: #35313A; background: #FFFFFF; border: 1px solid #C9C5CD; padding: 3px; }")
        for w in (self.title, self.minirow, self.input):
            w.fit()
        self.bottom.setFixedHeight(px(34))
        self.list.drop_panel()
        self.reload()
        self.lay_out()
        if "icon" in self.actions_:
            self.actions_["icon"]()

    def icon(self):
        work = self.office and self.store.get("office_icon", True)
        return QIcon(str(HERE / "data" / "office.ico")) if work else ownicon.get(self.store.folder, HERE / "data" / "icon.ico")

    def lay_out(self):
        m = self.mini
        for w, on in ((self.title, not m), (self.minirow, m), (self.scroll, not m), (self.bottom, not m),
                      (self.archive_scroll, not m and self.archive_open), (self.header, bool(self.header.slides.items) and not self.office)):
            w.setVisible(on)
        self.fit_pad()
        self.fit_height()
        self.stickers.arrange()
        self.update()

    def fit_height(self):
        """그림은 가로:세로 3:1, 창이 낮으면 목록 자리를 남긴다. 미니모드는 내용 높이에 딱 맞춘다."""
        w, edge = self.bw - 2, 2 * self.pad
        h = round(w * .28) if self.mini else min(round(w / 3), max(px(40), round(self.bh * .4)))
        if self.header.height() != h:
            self.header.setFixedHeight(h)
        if self.archive_open:
            self.archive_scroll.setFixedHeight(min(self.archive.height(), max(px(60), round(self.bh * .3))))
        if self.mini:
            self.setMinimumSize(px(220) + edge, 1)
            total = 2 + self.minirow.height() + self.input.height() + (h if self.header.isVisibleTo(self) else 0)
            self.setMaximumSize(px(700) + edge, total + edge)
            self.setMinimumHeight(total + edge)
        else:
            self.setMaximumSize(16777215, 16777215)
            self.setMinimumSize(px(300) + edge, px(260) + edge)

    def resizeEvent(self, _):
        self.fit_height()
        self.stickers.arrange()
        if self.ready:  # 직접 끌어서 바꾼 크기. 화면 크기 100%일 때의 값으로 기억한다
            self.store.set("size_mini" if self.mini else "size", [self.bw / SCALE[0], self.bh / SCALE[0]])
            self.saver.start()

    def moveEvent(self, _):
        if self.ready:
            self.saver.start()

    def paintEvent(self, _):
        p, t = QPainter(self), self.t
        whole = self.rect().adjusted(self.pad, self.pad, -self.pad, -self.pad)
        p.setCompositionMode(QPainter.CompositionMode_Source)
        p.fillRect(whole, QColor(t["body"]))
        if not self.mini and self.alpha < 1:
            c = QColor(t["body"])
            c.setAlphaF(max(.02, self.alpha))
            p.fillRect(self.scroll.geometry(), c)
        if self.mini:
            p.fillRect(self.input.geometry(), QColor(t["soft"]))
        else:
            p.fillRect(self.bottom.geometry(), QColor(t["soft"]))
        p.setCompositionMode(QPainter.CompositionMode_SourceOver)
        p.setPen(QColor(t["border"]))
        p.drawRect(whole.adjusted(0, 0, -1, -1))

    # ── 내용 ──
    def reload(self):
        tree = [x for x in self.store.tree() if not x[0]["done"]]
        self.left = len(tree)
        self.minirow.first = tree[0][0] if tree else None
        self.list.rebuild()
        self.archive.rebuild()
        if self.archive_open:
            self.fit_height()
        for w in (self.title, self.minirow, self.bottom):
            w.update()

    def minute(self):
        moved = self.store.archive_old()
        if moved or self.day != dt.date.today():
            self.day = dt.date.today()
            self.store.backup()
            self.reload()

    def offer_undo(self, title):
        self.bottom.gone = title
        self.bottom.timer.start()
        self.bottom.update()

    def undo(self):
        self.list.drop_panel()
        self.store.undo()
        self.bottom.timer.stop()
        self.bottom.forget()
        self.reload()

    # ── 모드 ──
    def set_pinned(self, on):
        self.pinned = on
        self.store.set("pinned", on)
        self.title.pin.lit = on
        self.title.pin.update()
        winapi.set_top(self, on or self.mini_top())
        self.tell()

    def tell(self):
        if self.settings and self.settings.isVisible():
            self.settings.sync_switches()

    def toggle_office(self):
        self.office = not self.office
        self.store.set("office", self.office)
        self.stickers.select(None)
        self.apply_look()
        if self.settings and self.settings.isVisible():
            self.settings.later()

    def set_mini(self, on):
        if on == self.mini:
            return
        self.save_place()
        self.ready = False
        self.list.drop_panel()
        self.mini = on
        self.store.set("mini", on)
        self.input.fit()
        self.setMinimumSize(1, 1)
        self.setMaximumSize(16777215, 16777215)
        self.stickers.select(None)
        self.lay_out()
        self.bring_place()
        self.reload()
        self.ready = True
        winapi.set_top(self, self.pinned or (on and self.store.get("mini_top", True)))
        if not self.store.get("hide_taskbar", False):
            self.update_taskbar()
        if self.settings and self.settings.isVisible():
            self.settings.later()

    # ── 자리 ──
    def bring_place(self):
        spot = self.store.get("place_mini" if self.mini else "place")
        size = self.store.get("size_mini" if self.mini else "size") or ((MINI, 160) if self.mini else FULL)
        w, h = px(size[0]), px(size[1])
        if spot:
            r = QRect(spot[0], spot[1], w, h)
        elif self.isVisible():
            g = self.body()
            r = QRect(g.right() - w + 1, g.top(), w, h)
        else:
            a = QGuiApplication.primaryScreen().availableGeometry()
            r = QRect(a.right() - w - 60, a.top() + 80, w, h)
        screen = QGuiApplication.screenAt(r.center()) or QGuiApplication.screenAt(r.topLeft()) or QGuiApplication.primaryScreen()
        a = screen.availableGeometry()  # 모니터 구성이 바뀌어도 화면 밖에 있지 않게
        if not self.mini:
            r.setSize(r.size().boundedTo(a.size()))
        r.moveTo(max(a.left(), min(r.left(), a.right() - r.width() + 1)), max(a.top(), min(r.top(), a.bottom() - min(r.height(), a.height()) + 1)))
        self.set_body(r)
        self.fit_height()
        if self.mini:
            r.setHeight(self.minimumHeight() - 2 * self.pad)
        self.set_body(r)

    def save_place(self):
        self.store.set("place_mini" if self.mini else "place", [self.x() + self.pad, self.y() + self.pad])

    def set_scale(self, percent):
        """화면 크기. 창과 미니모드 창도 같은 비율로 커지고 작아진다."""
        if percent == self.store.get("scale", 100):
            return
        self.save_place()
        self.store.set("scale", percent)
        self.ready = False
        self.setMinimumSize(1, 1)
        self.setMaximumSize(16777215, 16777215)
        self.apply_look()
        self.bring_place()
        self.ready = True

    # ── 보이기 ──
    def on_taskbar(self):
        """미니모드이거나 '작업 표시줄에 안 보이기'를 켰으면 작업 표시줄에 안 나온다."""
        return not (self.mini or self.store.get("hide_taskbar", False))

    def update_taskbar(self):
        if self.isVisible() and not self.isMinimized():
            self.hide()  # 보이는 창은 다시 띄워야 작업 표시줄에 반영된다
            self.show()

    def mini_top(self):
        """미니모드일 때 항상 위에 (설정, 기본 켬)."""
        return self.mini and self.store.get("mini_top", True)

    def check_covered(self):
        """Win+D(바탕화면 보기)로 바탕화면에 덮였으면 트레이로 숨긴다.
        작업 표시줄에 안 보이는 창은 최소화되지 않고 덮이기만 해서, 다른 창을 꺼낼 때 같이 드러나던 문제."""
        if self.isVisible() and not self.isMinimized() and time.monotonic() > self.shown_at + 1.5 and winapi.covered_by_desktop(self):
            self.hide()

    def minimize(self):
        """작업 표시줄에 안 나오는 창은 내려놓을 곳이 없어서 트레이로 숨긴다."""
        self.showMinimized() if self.on_taskbar() else self.hide()

    def showEvent(self, _):
        winapi.set_taskbar(self, self.on_taskbar())
        winapi.allow_minimize(self)
        winapi.set_top(self, self.pinned or self.mini_top())
        self.header.slides.preload()

    def come(self):
        self.shown_at = time.monotonic()
        self.show()
        if self.isMinimized():
            self.showNormal()
        self.raise_()
        self.activateWindow()
        winapi.to_front(self)

    def toggle_shown(self):
        self.come() if not self.isVisible() or self.isMinimized() else self.hide()

    def changeEvent(self, e):
        super().changeEvent(e)
        if e.type() == e.Type.WindowStateChange and self.isMaximized():
            QTimer.singleShot(0, self.showNormal)  # 여백이 있는 창이라 최대화하지 않는다

    def mousePressEvent(self, e):
        """고정한 스티커가 여백에 나가 있을 때: 그 부분을 끌면 창이 움직인다."""
        self.setFocus()
        if self.pad and e.button() == Qt.LeftButton:
            self.windowHandle().startSystemMove()

    # 그림 파일을 창에 끌어다 놓으면 스티커로 붙는다
    def dragEnterEvent(self, e):
        if any(u.isLocalFile() for u in e.mimeData().urls()) and not self.office:
            e.acceptProposedAction()

    def dropEvent(self, e):
        spot = e.position() - QPointF(self.pad, self.pad)
        for u in e.mimeData().urls():
            if u.isLocalFile():
                self.stickers.add_file(u.toLocalFile(), spot)
        self.tell()

    def closeEvent(self, e):
        e.ignore()
        self.hide()

    def hideEvent(self, _):
        if self.list.panel:
            self.list.panel.finish()

    def open_settings(self):
        from .settings import Settings
        if not self.settings:
            self.settings = Settings(self)
        self.settings.open()

    # ── 윈도우 메시지 ──
    def edge(self, pos):
        k, w, h = 6, self.bw, self.bh
        pos -= QPoint(self.pad, self.pad)
        if not (0 <= pos.x() < w and 0 <= pos.y() < h):
            return ""
        v = "" if self.mini else "t" if pos.y() < k else "b" if pos.y() >= h - k else ""
        return v + ("l" if pos.x() < k else "r" if pos.x() >= w - k else "")

    def nativeEvent(self, kind, pointer):
        if winapi.WINDOWS and bytes(kind) == b"windows_generic_MSG" and self.__dict__.get("ready") is not None:
            try:
                msg, wp, lp = winapi.message(pointer)
                if msg == winapi.WM_NCHITTEST:
                    pos = self.mapFromGlobal(QCursor.pos())
                    side = self.edge(pos)
                    if side and self.childAt(pos) is not self.stickers.touch:
                        return True, winapi.EDGES[side]
                elif msg == winapi.WM_SETCURSOR and lp & 0xFFFF == 1:
                    child = self.childAt(self.mapFromGlobal(QCursor.pos())) or self
                    if winapi.show_cursor(child.cursor().shape().name):
                        return True, 1
                elif msg == winapi.WM_MOVING:  # 끌고 있는 동안 화면 끝(작업 표시줄 위 포함)에 가까우면 붙인다
                    dpr = self.devicePixelRatioF()
                    winapi.snap(lp, round(self.pad * dpr), round(14 * dpr))
                    return True, 1
                elif msg == winapi.WM_HOTKEY:
                    self.toggle_office()
                    return True, 0
                elif msg == winapi.WAKE:
                    QTimer.singleShot(0, self.come)
                    return True, 0
            except Exception:
                pass
        return False, 0
