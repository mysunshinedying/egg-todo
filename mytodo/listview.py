"""할일 목록. 줄을 직접 그려서 할일이 많아도 가볍다."""
import datetime as dt
import re

from PySide6.QtCore import QRect, QRectF, Qt, QTimer, QUrl
from PySide6.QtGui import QColor, QDesktopServices, QFontMetrics, QPainter, QPen, QSyntaxHighlighter, QTextCharFormat
from PySide6.QtWidgets import QFrame, QLineEdit, QMenu, QTextEdit, QToolTip, QWidget

from .common import draw_icon, font, px

LINK = re.compile(r"https?://[^\s<>\"']+")
WRAP = Qt.AlignLeft | Qt.AlignTop | Qt.TextWrapAnywhere | Qt.TextWordWrap
TIPS = {"sub": "하위 할일 추가", "memo": "메모", "date": "마감일", "del": "지우기", "fold": "접기 / 펼치기", "check": "완료", "title": "더블클릭하면 고칩니다. 끌면 순서를 바꿉니다", "pinned": "고정됨 (누르면 풀기)"}


def day_text(due):
    """'2026-12-23' → ('D-2', 급한지)"""
    if not due:
        return "", False
    n = (dt.date.fromisoformat(due) - dt.date.today()).days
    return ("오늘" if n == 0 else f"D-{n}" if n > 0 else f"D+{-n}"), n <= 2


class Links(QSyntaxHighlighter):
    def highlightBlock(self, text):
        f = QTextCharFormat()
        f.setFontUnderline(True)
        for m in LINK.finditer(text):
            # 글자 위치는 UTF-16 기준이라 이모지가 있으면 맞춰준다
            self.setFormat(len(text[:m.start()].encode("utf-16-le")) // 2, len(m[0]), f)


class Memo(QTextEdit):
    """할일 하나의 메모. 쓰는 대로 저장되고, 링크를 누르면 브라우저로 연다."""

    def __init__(self, view, row):
        super().__init__(view)
        self.view, self.todo_id = view, row["id"]
        self.setAcceptRichText(False)
        self.setPlainText(row["memo"])
        self.setPlaceholderText("메모")
        self.setFont(font(13))
        self.links = Links(self.document())
        self.soon = QTimer(self, singleShot=True, interval=500, timeout=self.save)
        self.textChanged.connect(lambda: self.soon.start())
        t = view.win.t
        self.setFrameShape(QFrame.NoFrame)
        self.setStyleSheet(f"QTextEdit {{ background: {t['body']}; color: {t['ink']}; border: 1px solid {t['line']}; padding: {px(5)}px; }}")
        self.viewport().setMouseTracking(True)
        self.setToolTip("Esc: 닫기")

    def height_wanted(self):
        return px(90)

    def link_at(self, pos):
        c = self.cursorForPosition(pos)
        text = c.block().text()
        spot = len(text.encode("utf-16-le")[:c.positionInBlock() * 2].decode("utf-16-le", "ignore"))
        r = self.cursorRect(c)
        if abs(r.center().y() - pos.y()) > r.height() or abs(r.x() - pos.x()) > px(14):
            return None
        return next((m[0] for m in LINK.finditer(text) if m.start() <= spot <= m.end()), None)

    def mouseMoveEvent(self, e):
        super().mouseMoveEvent(e)
        self.viewport().setCursor(Qt.PointingHandCursor if self.link_at(e.position().toPoint()) else Qt.IBeamCursor)

    def mouseReleaseEvent(self, e):
        super().mouseReleaseEvent(e)
        url = e.button() == Qt.LeftButton and not self.textCursor().hasSelection() and self.link_at(e.position().toPoint())
        if url:
            QDesktopServices.openUrl(QUrl(url))

    def save(self):
        self.soon.stop()
        self.view.store.edit(self.todo_id, memo=self.toPlainText().rstrip())

    def finish(self):
        self.save()

    def keyPressEvent(self, e):
        if e.key() == Qt.Key_Escape:
            self.view.close_panel()
        else:
            super().keyPressEvent(e)


class SubInput(QLineEdit):
    """하위 할일 입력. 이어서 여러 개 넣을 수 있게 Enter 뒤에도 열려 있다."""

    def __init__(self, view, row):
        super().__init__(view)
        self.view, self.todo_id = view, row["id"]
        self.setPlaceholderText("하위 할일을 쓰고 Enter")
        self.setFont(font(13))
        t = view.win.t
        self.setStyleSheet(f"QLineEdit {{ background: transparent; color: {t['ink']}; border: 0; border-bottom: {px(1.5)}px solid {t['accent']}; }}")
        self.returnPressed.connect(self.add)

    def height_wanted(self):
        return px(30)

    def add(self):
        if self.text().strip():
            text = " ".join(self.text().split())
            self.clear()
            self.view.store.add(text, self.todo_id)
            self.view.win.reload()
        else:
            self.view.close_panel()

    def finish(self):
        pass

    def keyPressEvent(self, e):
        if e.key() == Qt.Key_Escape:
            self.view.close_panel()
        else:
            super().keyPressEvent(e)


class DatePick(QWidget):
    """마감일 고르기: 자주 쓰는 날 4개 + 달력."""

    def __init__(self, view, row):
        super().__init__(view)
        self.view, self.todo_id, self.now = view, row["id"], row["due"]
        d = dt.date.fromisoformat(self.now) if self.now else dt.date.today()
        self.month, self.hits, self.over = d.replace(day=1), [], None
        self.setMouseTracking(True)
        self.setFocusPolicy(Qt.StrongFocus)

    def height_wanted(self):
        return px(232)

    def finish(self):
        pass

    def pick(self, due):
        self.view.store.edit(self.todo_id, due=due)
        self.view.close_panel()

    def move_month(self, step):
        n = self.month.year * 12 + self.month.month - 1 + step
        if 12 <= n < 9999 * 12:
            self.month = dt.date(n // 12, n % 12 + 1, 1)
            self.update()

    def paintEvent(self, _):
        p, t, w = QPainter(self), self.view.win.t, self.width()
        p.fillRect(self.rect(), QColor(t["body"]))
        p.setPen(QColor(t["line"]))
        p.drawRect(self.rect().adjusted(0, 0, -1, -1))
        self.hits, today, pad, gap = [], dt.date.today(), px(9), px(5)
        quick = (("오늘", today), ("내일", today + dt.timedelta(1)), ("일주일 뒤", today + dt.timedelta(7)), ("없애기", None))
        size = (w - pad * 2 - gap * 3) / 4
        p.setFont(font(12))
        for i, (name, d) in enumerate(quick):
            r = QRect(round(pad + i * (size + gap)), pad, round(size), px(27))
            p.fillRect(r, QColor(t["accent"] if r == self.over else t["soft"]))
            p.setPen(QColor(t["on_accent"] if r == self.over else t["on_soft"]))
            p.drawText(r, Qt.AlignCenter, name)
            self.hits.append((r, lambda d=d: self.pick(d.isoformat() if d else "")))
        y = pad + px(33)
        p.setPen(QColor(t["ink"]))
        p.setFont(font(13, 700))
        p.drawText(QRect(0, y, w, px(26)), Qt.AlignCenter, f"{self.month.year}년 {self.month.month}월")
        for icon, step, x in (("left", -1, pad), ("chev", 1, w - pad - px(26))):
            r = QRect(x, y, px(26), px(26))
            if r == self.over:
                p.fillRect(r, QColor(t["soft"]))
            draw_icon(p, icon, r, t["icon"], px(14), 1.7)
            self.hits.append((r, lambda s=step: self.move_month(s)))
        y += px(28)
        cw, ch = (w - pad * 2) / 7, px(22)
        p.setFont(font(12))
        first = self.month - dt.timedelta((self.month.weekday() + 1) % 7)
        for i, name in enumerate("일월화수목금토"):
            p.setPen(QColor(t["red"] if i == 0 else t["ink"]))
            p.drawText(QRect(round(pad + i * cw), y, round(cw), ch), Qt.AlignCenter, name)
        for i in range(42):
            d = first + dt.timedelta(i)
            if d.month != self.month.month:
                continue
            r = QRect(round(pad + i % 7 * cw), y + ch * (1 + i // 7), round(cw), ch)
            on = d.isoformat() == self.now
            if on or d == today or r == self.over:
                p.fillRect(r, QColor(t["accent"] if on else t["soft"]))
            p.setPen(QColor(t["on_accent"] if on else t["red"] if i % 7 == 0 else t["on_soft"] if d == today or r == self.over else t["ink"]))
            p.drawText(r, Qt.AlignCenter, str(d.day))
            self.hits.append((r, lambda d=d: self.pick(d.isoformat())))

    def at(self, pos):
        return next(((r, act) for r, act in self.hits if r.contains(pos)), (None, None))

    def mouseMoveEvent(self, e):
        r, _ = self.at(e.position().toPoint())
        if r != self.over:
            self.over = r
            self.setCursor(Qt.PointingHandCursor if r else Qt.ArrowCursor)
            self.update()

    def leaveEvent(self, _):
        self.over = None
        self.update()

    def mousePressEvent(self, e):
        r, act = self.at(e.position().toPoint())
        if act and e.button() == Qt.LeftButton:
            act()

    def wheelEvent(self, e):
        self.move_month(-1 if e.angleDelta().y() > 0 else 1)

    def keyPressEvent(self, e):
        if e.key() == Qt.Key_Escape:
            self.view.close_panel()


PANELS = {"memo": Memo, "sub": SubInput, "date": DatePick}


class Row:
    __slots__ = ("todo", "kids", "y", "h", "hits", "text", "due", "urgent", "count", "child", "end")


class TodoList(QWidget):
    def __init__(self, win, scroll):
        super().__init__()
        self.win, self.store, self.scroll = win, win.store, scroll
        self.rows, self.done_y, self.done_n, self.hover, self.hot = [], None, 0, None, None
        self.open, self.panel, self.editor, self.pressed = None, None, None, None
        self.drag = None  # 끌고 있는 할일: {"row", "start", "on", "at"(놓일 자리 y), "to"(놓일 순서)}
        self.setMouseTracking(True)
        self.setFocusPolicy(Qt.ClickFocus)

    # ── 배치 ──
    def rebuild(self):
        w = self.width()
        tree = self.store.tree()
        todo, done = [x for x in tree if not x[0]["done"]], [x for x in tree if x[0]["done"]]
        self.rows, self.done_y, self.done_n = [], None, len(done)
        y = px(6)
        for group in (todo, done):
            if group is done and done:
                self.done_y = y + px(8)
                y += px(34)
            for top, kids in group:
                y = self.place(top, kids, y, w)
                if not top["folded"]:
                    for k in kids:
                        y = self.place(k, None, y, w)
        if self.panel and not any(r.todo["id"] == self.open[0] for r in self.rows):
            self.drop_panel()
        self.setMinimumHeight(y + px(6))
        self.update()

    def place(self, todo, kids, y, w):
        r = Row()
        r.todo, r.kids, r.child, r.y = todo, kids, kids is None, y
        size, box, x = (14, 15, px(54)) if r.child else (15, 17, px(26))
        one = QFontMetrics(font(size)).lineSpacing()
        line = max(px(31 if r.child else 38), one + px(8))
        r.due, r.urgent = ("", False) if todo["done"] else day_text(todo["due"])
        r.count = f"{sum(k['done'] for k in kids)}/{len(kids)}" if kids else ""
        r.hits = {"check": QRect(x, y + (line - px(box)) // 2, px(box), px(box))}
        if kids:
            r.hits["fold"] = QRect(px(5), y + (line - px(24)) // 2, px(20), px(24))
        right, small = w - px(14), QFontMetrics(font(12, 700))
        for name, text in (("due", r.due), ("count", r.count)):
            if text:
                n = small.horizontalAdvance(text) + 2
                r.hits[name] = QRect(right - n, y, n, line)
                right -= n + px(9)
        if todo["pin"] and not r.child:
            r.hits["pinned"] = QRect(right - px(14), y, px(14), line)
            right -= px(23)
        if todo["memo"]:
            r.hits["note"] = QRect(right - px(14), y, px(14), line)
            right -= px(23)
        left = x + px(box) + px(9)
        area = QFontMetrics(font(size)).boundingRect(QRect(0, 0, max(px(60), right - left), 10000), WRAP, todo["title"])
        r.h = max(line, area.height() + line - one)
        r.text = QRect(left, y + (r.h - area.height()) // 2, max(px(60), right - left), area.height() + 2)
        bx = right
        for name in ("del", "date", "memo") + (() if r.child else ("sub",)):
            bx -= px(26)
            r.hits[name] = QRect(bx, y + (line - px(26)) // 2, px(26), px(26))
        r.hits["title"] = r.text
        y += r.h
        r.end = y
        self.rows.append(r)
        if self.panel and self.open[0] == todo["id"]:
            h = self.panel.height_wanted()
            self.panel.setGeometry(px(54), y + px(2), max(px(120), w - px(68)), h)
            y += h + px(10)
        return y

    # ── 그리기 ──
    def paintEvent(self, e):
        p, t = QPainter(self), self.win.t
        p.setRenderHint(QPainter.Antialiasing)
        if not self.rows:
            p.setPen(QColor(t["done"]))
            p.setFont(font(13))
            p.drawText(self.rect().adjusted(0, px(24), 0, 0), Qt.AlignHCenter | Qt.AlignTop, "할일이 없습니다")
        if self.done_y is not None:
            p.setPen(QPen(QColor(t["line"]), 1))
            p.drawLine(px(14), self.done_y, self.width() - px(14), self.done_y)
            p.setPen(QColor(t["ink"]))
            p.setFont(font(12))
            p.drawText(QRect(px(14), self.done_y + px(6), px(200), px(18)), Qt.AlignLeft | Qt.AlignVCenter, f"완료 {self.done_n}")
        for r in self.rows:
            if r.y + r.h >= e.rect().top() and r.y <= e.rect().bottom():
                self.paint_row(p, r, t)
        d = self.drag
        if d and d["on"]:
            p.setOpacity(.35)
            p.fillRect(QRect(0, d["row"].y, self.width(), d["row"].h), QColor(t["accent"]))
            p.setOpacity(1)
            if d["at"] is not None:
                p.setPen(Qt.NoPen)
                p.setBrush(QColor(t["accent"]))
                p.drawRoundedRect(QRectF(px(10), d["at"] - px(1.5), self.width() - px(20), px(3)), px(1.5), px(1.5))

    def paint_row(self, p, r, t):
        todo, on = r.todo, r is self.hover or (self.open and self.open[0] == r.todo["id"])
        if on:
            p.fillRect(QRect(0, r.y, self.width(), r.h), QColor(t["hover"]))
        ink = t["on_hover"] if on else t["done"] if todo["done"] else t["ink"]
        icon = t["icon"]
        if "fold" in r.hits:
            draw_icon(p, "chev", r.hits["fold"], icon, px(13), 1.8, 0 if todo["folded"] else 90)
        box = QRectF(r.hits["check"]).adjusted(.75, .75, -.75, -.75)
        p.setPen(QPen(QColor(t["accent"] if todo["done"] else icon), 1.5 * max(1, px(10) / 10)))
        p.setBrush(QColor(t["accent"]) if todo["done"] else Qt.NoBrush)
        p.drawRoundedRect(box, px(3), px(3))
        if todo["done"]:
            draw_icon(p, "check", r.hits["check"], t["on_accent"], px(12), 2.2)
        if self.win.hide_titles and not on:
            p.setPen(Qt.NoPen)
            p.setBrush(QColor(t["line"]))
            wide = min(r.text.width(), px(60) + len(todo["title"]) * px(7))
            p.drawRoundedRect(QRectF(r.text.x(), r.y + r.h / 2 - px(4), wide, px(8)), px(4), px(4))
        elif not (self.editor and self.editor.todo_id == todo["id"]):
            f = font(14 if r.child else 15)
            f.setStrikeOut(bool(todo["done"]))
            p.setFont(f)
            p.setPen(QColor(ink))
            p.drawText(r.text, WRAP, todo["title"])
        p.setFont(font(12, 700))
        if r.due:
            p.setPen(QColor((t["hover_red"] if on else t["red"]) if r.urgent else ink))
            p.drawText(r.hits["due"], Qt.AlignVCenter | Qt.AlignRight, r.due)
        if r.count:
            p.setFont(font(12))
            p.setPen(QColor(ink))
            p.drawText(r.hits["count"], Qt.AlignVCenter | Qt.AlignRight, r.count)
        if "note" in r.hits:
            draw_icon(p, "note", r.hits["note"], icon, px(13))
        if "pinned" in r.hits:
            draw_icon(p, "pin", r.hits["pinned"], t["accent"] if not on else icon, px(13), 1.8)
        if on:
            names = [n for n in ("sub", "memo", "date", "del") if n in r.hits]
            first, last = r.hits[names[0]], r.hits[names[-1]]
            p.fillRect(QRect(first.x() - px(4), r.y, last.right() - first.x() + px(4) + 1, r.h if r.h < px(50) else first.height() + px(8)), QColor(t["hover"]))
            for n in names:
                if self.hot == n and r is self.hover:
                    p.fillRect(r.hits[n], QColor(t["accent"]))
                color = t["on_accent"] if self.hot == n and r is self.hover else t["hover_red"] if n == "del" else icon
                draw_icon(p, {"sub": "plus", "memo": "note", "date": "cal", "del": "trash"}[n], r.hits[n], color, px(15))

    # ── 마우스 ──
    def at(self, pos):
        for r in self.rows:
            if r.y <= pos.y() < r.y + r.h:
                order = ("sub", "memo", "date", "del", "check", "fold", "due", "note", "pinned", "title")
                for n in order:
                    if n in r.hits and r.hits[n].adjusted(*((-px(6),) * 2 + (px(5),) * 2 if n == "check" else (0,) * 4)).contains(pos):
                        return r, n
                return r, None
        return None, None

    def mouseMoveEvent(self, e):
        if self.drag and e.buttons() & Qt.LeftButton:
            return self.drag_to(e.position().toPoint())
        self.look(e.position().toPoint())

    # ── 끌어서 순서 바꾸기 ──
    def group_of(self, row):
        """같이 순서를 바꿀 수 있는 위쪽 할일 줄들."""
        same = self.store.same_group
        return [r for r in self.rows if not r.child and same(r.todo, row.todo)]

    def drag_to(self, pos):
        d = self.drag
        if not d["on"]:
            if (pos - d["start"]).manhattanLength() < px(8):
                return
            d["on"] = True
            self.close_panel()
            self.setCursor(Qt.ClosedHandCursor)
        group = self.group_of(d["row"])
        n = sum(1 for r in group if pos.y() > (r.y + r.end) / 2)  # 놓일 순서: 그 위에 있는 줄 수
        d["to"] = n
        d["at"] = group[n - 1].end if n else group[0].y
        if n and n < len(group) and group[n].y > group[n - 1].end:  # 하위 할일이 펼쳐져 있으면 그 아래
            d["at"] = group[n].y
        self.scroll.ensureVisible(pos.x(), pos.y(), 0, px(30))
        self.update()

    def drop(self):
        d, self.drag = self.drag, None
        self.setCursor(Qt.ArrowCursor)
        if not d or not d["on"] or d["to"] is None:
            return self.update()
        group = [r.todo["id"] for r in self.group_of(d["row"])]
        me = d["row"].todo["id"]
        at = d["to"] - (group.index(me) < d["to"])
        group.remove(me)
        group.insert(at, me)
        self.store.reorder(group)
        self.win.reload()

    def mouseReleaseEvent(self, e):
        if self.drag:
            self.drop()

    def look(self, pos):
        r, n = self.at(pos)
        if r is not self.hover or n != self.hot:
            self.hover, self.hot = r, n
            self.setCursor(Qt.ArrowCursor if n in (None, "title") else Qt.PointingHandCursor)
            self.update()

    def leaveEvent(self, _):
        self.hover = self.hot = None
        self.update()

    def event(self, e):
        if e.type() == e.Type.ToolTip:
            r, n = self.at(e.pos())
            text = ""
            if r and n == "note" and not self.win.hide_titles:
                text = r.todo["memo"][:400]
            elif r and n == "due":
                d = dt.date.fromisoformat(r.todo["due"])
                text = f"{d.month}월 {d.day}일 ({'월화수목금토일'[d.weekday()]})"
            elif r and n in TIPS:
                text = TIPS[n]
            QToolTip.showText(e.globalPos(), text, self)
            return True
        return super().event(e)

    def mousePressEvent(self, e):
        self.commit_title()
        r, n = self.at(e.position().toPoint())
        if e.button() != Qt.LeftButton or not r:
            if self.panel and not r:
                self.close_panel()
            return
        self.pressed = r.todo["id"]
        if n in (None, "title") and not r.child and len(self.group_of(r)) > 1:
            self.drag = {"row": r, "start": e.position().toPoint(), "on": False, "at": None, "to": None}
        if n != "title":  # 제목은 더블클릭해야 고친다
            self.act(r.todo, n)

    def mouseDoubleClickEvent(self, e):
        r, n = self.at(e.position().toPoint())
        if n == "title" and r.todo["id"] == self.pressed and e.button() == Qt.LeftButton:
            self.edit_title(r.todo)
        elif r and r.todo["id"] == self.pressed:  # 체크해서 줄이 옮겨간 자리의 다른 할일은 건드리지 않는다
            self.mousePressEvent(e)

    def act(self, todo, n):
        i = todo["id"]
        if n == "check":
            self.store.toggle(i)
            self.win.reload()
        elif n == "fold":
            self.store.fold(i, not todo["folded"])
            self.win.reload()
        elif n == "del":
            self.store.delete(i)
            self.win.reload()
            self.win.offer_undo(todo["title"])
        elif n in ("sub", "memo", "date", "due", "note"):
            self.open_panel(todo, {"due": "date", "note": "memo"}.get(n, n))
        elif n == "title":
            self.edit_title(todo)
        elif n == "pinned":
            self.pin(todo, False)

    def pin(self, todo, on):
        self.store.edit(todo["id"], pin=int(on), rank=0.0)
        self.win.reload()

    def contextMenuEvent(self, e):
        r, _ = self.at(e.pos())
        if not r:
            return
        m, todo = QMenu(self), r.todo
        m.addAction("완료 취소" if todo["done"] else "완료", lambda: self.act(todo, "check"))
        m.addAction("제목 고치기", lambda: self.edit_title(todo))
        m.addSeparator()
        if not r.child:
            m.addAction("하위 할일 추가", lambda: self.open_panel(todo, "sub"))
        m.addAction("마감일", lambda: self.open_panel(todo, "date"))
        if not r.child:
            m.addAction("고정 풀기" if todo["pin"] else "맨 위에 고정", lambda: self.pin(todo, not todo["pin"]))
        m.addAction("메모", lambda: self.open_panel(todo, "memo"))
        if not r.child and todo["done"]:
            m.addAction("지금 보관함으로", lambda: (self.store.edit(todo["id"], archived=1), self.win.reload()))
        m.addSeparator()
        m.addAction("지우기", lambda: self.act(todo, "del"))
        m.exec(e.globalPos())

    # ── 줄 아래에 펼치는 것 ──
    def open_panel(self, todo, kind):
        if self.open == (todo["id"], kind):
            return self.close_panel()
        self.drop_panel()
        todo = self.store.row(todo["id"])
        if kind == "sub":
            self.store.fold(todo["id"], False)
        self.panel = PANELS[kind](self, todo)
        self.open = (todo["id"], kind)
        self.rebuild()
        self.panel.show()
        self.panel.setFocus()
        QTimer.singleShot(0, lambda: self.panel and self.scroll.ensureWidgetVisible(self.panel, 0, px(10)))

    def drop_panel(self):
        if self.panel:
            panel, self.panel, self.open = self.panel, None, None
            panel.finish()
            self.setFocus()  # 초점이 위쪽 버튼으로 넘어가지 않게
            panel.hide()
            panel.deleteLater()

    def close_panel(self):
        self.drop_panel()
        self.win.reload()

    # ── 제목 고치기 ──
    def edit_title(self, todo):
        r = next((r for r in self.rows if r.todo["id"] == todo["id"]), None)
        if not r:
            return
        t = self.win.t
        box = QLineEdit(todo["title"], self)
        box.todo_id = todo["id"]
        box.setFont(font(14 if r.child else 15))
        tall = max(px(28), box.fontMetrics().lineSpacing() + px(6))
        box.setStyleSheet(f"QLineEdit {{ background: {t['body']}; color: {t['ink']}; border: 0; border-bottom: {px(1.5)}px solid {t['accent']}; }}")
        box.setGeometry(r.text.x() - 2, r.y + (r.h - tall) // 2, self.width() - r.text.x() - px(12), tall)
        box.editingFinished.connect(self.commit_title)
        box.keyPressEvent = lambda e, old=box.keyPressEvent: self.commit_title(False) if e.key() == Qt.Key_Escape else old(e)
        self.editor = box
        box.show()
        box.setFocus()
        box.setCursorPosition(len(todo["title"]))

    def commit_title(self, save=True):
        box, self.editor = self.editor, None
        if not box:
            return
        text = " ".join(box.text().split())
        self.setFocus()
        box.hide()
        box.deleteLater()
        if save and text:
            self.store.edit(box.todo_id, title=text)
        self.win.reload()

    def resizeEvent(self, e):
        if e.size().width() != e.oldSize().width():
            self.commit_title()
            self.rebuild()


class Archive(QWidget):
    """보관함. 되돌리거나 완전히 지울 수 있다."""

    def __init__(self, win):
        super().__init__()
        self.win, self.items, self.over = win, [], None
        self.setMouseTracking(True)

    def rebuild(self):
        self.items = [top for top, _ in self.win.store.tree(archived=True)]
        self.setFixedHeight(max(1, len(self.items)) * px(29) + px(10))
        self.update()

    def hits(self, i):
        y, w = px(4) + i * px(29), self.width()
        return {"del": QRect(w - px(36), y + px(2), px(26), px(25)), "back": QRect(w - px(62), y + px(2), px(26), px(25))}

    def at(self, pos):
        i = (pos.y() - px(4)) // px(29)
        if 0 <= i < len(self.items):
            return i, next((n for n, r in self.hits(i).items() if r.contains(pos)), None)
        return None

    def paintEvent(self, e):
        p, t, w = QPainter(self), self.win.t, self.width()
        small = QFontMetrics(font(12))
        if not self.items:
            p.setPen(QColor(t["done"]))
            p.setFont(font(12))
            p.drawText(self.rect(), Qt.AlignCenter, "보관한 할일이 없습니다")
        for i in range(max(0, (e.rect().top() - px(4)) // px(29)), min(len(self.items), e.rect().bottom() // px(29) + 1)):
            row, y = self.items[i], px(4) + i * px(29)
            on = self.over and self.over[0] == i
            if on:
                p.fillRect(QRect(0, y, w, px(29)), QColor(t["hover"]))
            d = dt.date.fromtimestamp(row["done_at"]) if row["done_at"] else None
            when = "" if not d else f"{d.month}.{d.day}" if d.year == dt.date.today().year else f"{d.year}.{d.month}.{d.day}"
            n = small.horizontalAdvance(when)
            p.setPen(QColor(t["on_hover"] if on else t["done"]))
            p.setFont(font(12))
            p.drawText(QRect(w - px(70) - n, y, n + 2, px(29)), Qt.AlignVCenter, when)
            f = font(13)
            f.setStrikeOut(True)
            p.setFont(f)
            room = w - px(94) - n
            if not self.win.hide_titles or on:
                p.drawText(QRect(px(14), y, room, px(29)), Qt.AlignVCenter, QFontMetrics(f).elidedText(row["title"], Qt.ElideRight, room))
            for name, r in self.hits(i).items():
                hot = on and self.over[1] == name
                if hot:
                    p.fillRect(r, QColor(t["accent"]))
                draw_icon(p, "back" if name == "back" else "trash", r, t["on_accent"] if hot else t["icon"], px(14))

    def mouseMoveEvent(self, e):
        now = self.at(e.position().toPoint())
        if now != self.over:
            self.over = now
            self.setCursor(Qt.PointingHandCursor if now and now[1] else Qt.ArrowCursor)
            self.setToolTip({"back": "되돌리기", "del": "완전히 지우기"}.get(now[1], "") if now else "")
            self.update()

    def leaveEvent(self, _):
        self.over = None
        self.update()

    def mousePressEvent(self, e):
        now = self.at(e.position().toPoint())
        if e.button() == Qt.LeftButton and now and now[1]:
            row = self.items[now[0]]
            self.over = None
            if now[1] == "back":
                self.win.store.restore(row["id"])
            else:
                self.win.store.delete(row["id"])
            self.win.reload()
            if now[1] == "del":
                self.win.offer_undo(row["title"])
