"""스티커. 창 둘레의 투명한 여백까지 나갈 수 있고, 가까운 모서리에 붙어서 창 크기가 바뀌어도 제자리를 지킨다."""
import datetime as dt
import math
import shutil
from pathlib import Path

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QBitmap, QColor, QImage, QImageReader, QPainter, QPen, QPixmap, QRegion, QTransform
from PySide6.QtWidgets import QMenu, QWidget

from .common import SCALE

HANDLE = 22  # 돌리는 손잡이가 스티커 위로 떨어진 거리


class Stickers:
    """스티커 목록과 저장. 보통 모드와 미니모드는 창 모양이 달라서 따로 붙인다."""

    def __init__(self, win):
        self.win, self.store = win, win.store
        self.images, self.scaled, self.thumbs = {}, {}, {}
        self.lists = {m: [s for s in self.store.get(k, []) if Path(s["src"]).is_file()] for m, k in ((False, "stickers"), (True, "stickers_mini"))}
        self.history = [h for h in self.store.get("sticker_history", []) if Path(h).is_file()]
        self.selected = None
        self.paper, self.touch = Paper(win, self), Touch(win, self)

    @property
    def items(self):
        return self.lists[self.win.mini]

    @property
    def shown(self):
        return bool(self.items) and not self.win.office

    @property
    def locked(self):
        return self.store.get("sticker_lock", False)

    def set_locked(self, on):
        self.store.set("sticker_lock", on)
        self.select(None)
        self.arrange()

    def save(self):
        self.store.set("stickers_mini" if self.win.mini else "stickers", self.items)

    def arrange(self):
        """창 크기나 목록이 바뀐 뒤: 두 겹을 창 전체에 다시 깔고, 눌리는 자리를 다시 잡는다."""
        for layer, on in ((self.paper, self.shown), (self.touch, self.shown and not self.locked)):
            layer.setGeometry(self.win.rect())
            layer.setVisible(on)
            layer.raise_()
        if self.touch.isVisibleTo(self.win):
            self.touch.reshape()
        self.paper.update()

    # ── 넣고 빼기 ──
    def bring(self, path):
        """그림을 앱 폴더에 복사한다. 똑같은 그림이 있으면 그것을 쓴다."""
        reader = QImageReader(str(path))
        reader.setDecideFormatFromContent(True)
        reader.setAutoTransform(True)
        size = reader.size()
        if size.isValid() and max(size.width(), size.height()) > 1400:
            reader.setScaledSize(size.scaled(1400, 1400, Qt.KeepAspectRatio))
        image = reader.read()
        folder = self.store.folder / "stickers"
        folder.mkdir(exist_ok=True)
        new = folder / f"{dt.datetime.now():%Y%m%d%H%M%S%f}.png"
        if image.isNull() or not image.save(str(new)):
            return None
        data = new.read_bytes()
        for old in folder.glob("*.png"):
            if old != new and old.stat().st_size == len(data) and old.read_bytes() == data:
                new.unlink()
                return str(old)
        return str(new)

    def add_file(self, path, pos=None):
        src = self.bring(path)
        if src:
            self.add(src, pos)
        return bool(src)

    def add(self, src, pos=None):
        """pos는 창 본체 왼쪽 위 기준. 없으면 화면에 자리가 있는 쪽 옆면에 걸쳐 붙인다."""
        s = {"src": src, "size": 90 if self.win.mini else 130, "angle": 0, "flip": False, "ax": 1, "ay": 0, "dx": 0, "dy": 0}
        n = len(self.items) % 5 * 24
        self.items.append(s)
        self.remember(src)
        self.win.lay_out()  # 첫 스티커면 여기서 둘레 여백이 생긴다
        self.put(s, pos or self.first_spot(n))
        self.save()
        self.arrange()

    def first_spot(self, n):
        w, out, y = self.win, 30 * SCALE[0], min(self.win.bh / 2, 130 * SCALE[0]) + n
        right = w.body().right() + 100 * SCALE[0] < w.screen().availableGeometry().right()
        return QPointF(w.bw + out if right else -out, y)

    def remember(self, src):
        self.history = ([src] + [h for h in self.history if h != src])[:60]
        self.store.set("sticker_history", self.history)

    def forget(self, src):
        self.history = [h for h in self.history if h != src]
        self.store.set("sticker_history", self.history)

    def toggle(self, src):
        left = [s for s in self.items if s["src"] != src]
        if len(left) == len(self.items):
            self.add(src)
        else:
            self.remove(*[s for s in self.items if s["src"] == src])

    def remove(self, *gone):
        self.items[:] = [s for s in self.items if not any(s is g for g in gone)]
        self.select(None)
        self.save()
        self.win.lay_out()

    def copy(self, s):
        new = dict(s)
        self.items.append(new)
        self.put(new, self.center(s) + QPointF(26, 26) * SCALE[0])
        self.save()
        self.select(new)
        self.arrange()

    def restack(self, s, front):
        self.items[:] = [x for x in self.items if x is not s]
        self.items.insert(len(self.items) if front else 0, s)
        self.save()
        self.paper.update()

    def from_calendar(self, folder):
        """캘린더에서 쓰던 스티커를 최근 목록에 넣는다. 캘린더 쪽 파일은 그대로 둔다."""
        mine = self.store.folder / "stickers"
        mine.mkdir(exist_ok=True)
        for f in sorted(folder.glob("*.png")):
            to = mine / f"cal-{f.name}"
            if not to.exists():
                shutil.copyfile(f, to)
            self.remember(str(to))

    # ── 자리: 가까운 모서리(또는 가운데) + 거기서 떨어진 거리 ──
    def center(self, s):
        """본체 왼쪽 위 기준 중심."""
        w = self.win
        return QPointF(s["ax"] * w.bw + s["dx"] * SCALE[0], s["ay"] * w.bh + s["dy"] * SCALE[0])

    def put(self, s, c):
        w = self.win
        half = min(self.size(s)) / 2
        room = max(0, w.pad - half)  # 여백 밖으로 나가 잘리지 않게
        x, y = max(-room, min(w.bw + room, c.x())), max(-room, min(w.bh + room, c.y()))
        near = lambda v, size: 0 if v < size * .34 else 1 if v > size * .66 else .5
        s["ax"], s["ay"] = near(x, w.bw), near(y, w.bh)
        s["dx"], s["dy"] = (x - s["ax"] * w.bw) / SCALE[0], (y - s["ay"] * w.bh) / SCALE[0]

    def size(self, s):
        i = self.image(s["src"])
        k = s["size"] * SCALE[0] / max(1, i.width(), i.height())
        return max(1, i.width() * k), max(1, i.height() * k)

    def local(self, s, pos):
        """창 좌표 → 스티커 중심 기준(회전을 푼) 좌표."""
        d = pos - self.center(s) - QPointF(self.win.pad, self.win.pad)
        a = -math.radians(s["angle"])
        return QPointF(d.x() * math.cos(a) - d.y() * math.sin(a), d.x() * math.sin(a) + d.y() * math.cos(a))

    def at(self, pos):
        """불투명한 부분을 누른 스티커."""
        for s in reversed(self.items):
            (w, h), q, i = self.size(s), self.local(s, pos), self.image(s["src"])
            fx, fy = q.x() / w + .5, q.y() / h + .5
            if 0 <= fx < 1 and 0 <= fy < 1:
                fx = 1 - fx if s["flip"] else fx
                if s is self.selected or i.pixelColor(min(i.width() - 1, int(fx * i.width())), min(i.height() - 1, int(fy * i.height()))).alpha() > 24:
                    return s
        return None

    def handle(self, pos):
        s = self.selected
        if s is None:
            return None
        (w, h), q = self.size(s), self.local(s, pos)
        if math.hypot(q.x(), q.y() + h / 2 + HANDLE) <= 12:
            return "turn"
        return "size" if any(math.hypot(q.x() - x * w / 2, q.y() - y * h / 2) <= 11 for x in (-1, 1) for y in (-1, 1)) else None

    def select(self, s):
        if s is not self.selected:
            self.selected = s
            if self.touch.isVisibleTo(self.win):
                self.touch.reshape()
            self.paper.update()

    # ── 그림 ──
    def image(self, src):
        if src not in self.images:
            self.images[src] = QImage(src).convertToFormat(QImage.Format_ARGB32_Premultiplied)
        return self.images[src]

    def pixmap(self, s):
        """화면에 찍힐 크기로 미리 곱게 줄여둔다."""
        (w, h), dpr = self.size(s), self.win.devicePixelRatioF()
        key = s["src"], max(1, round(w * dpr)), max(1, round(h * dpr)), s["flip"]
        if key not in self.scaled:
            if len(self.scaled) > 40:
                self.scaled.clear()
            small = self.image(s["src"]).scaled(key[1], key[2], Qt.IgnoreAspectRatio, Qt.SmoothTransformation)
            self.scaled[key] = QPixmap.fromImage(small.transformed(QTransform().scale(-1, 1)) if s["flip"] else small)
        return self.scaled[key]

    def thumb(self, src):
        if src not in self.thumbs:
            self.thumbs[src] = QPixmap.fromImage(self.image(src).scaled(72, 72, Qt.KeepAspectRatio, Qt.SmoothTransformation))
        return self.thumbs[src]

    def place(self, s):
        """그 스티커의 중심으로 옮기고 돌리는 변환."""
        c = self.center(s)
        return QTransform().translate(c.x() + self.win.pad, c.y() + self.win.pad).rotate(s["angle"])


class Paper(QWidget):
    """보이는 겹. 마우스는 그대로 아래로 통과한다."""

    def __init__(self, win, stickers):
        super().__init__(win)
        self.k = stickers
        self.setAttribute(Qt.WA_TransparentForMouseEvents)
        self.hide()

    def paintEvent(self, e):
        p, k = QPainter(self), self.k
        p.setRenderHints(QPainter.Antialiasing | QPainter.SmoothPixmapTransform)
        for s in k.items:
            w, h = k.size(s)
            box, m = QRectF(-w / 2, -h / 2, w, h), k.place(s)
            if not m.mapRect(box.adjusted(-14, -HANDLE - 14, 14, 14)).intersects(QRectF(e.rect())):
                continue
            pix = k.pixmap(s)
            if s["angle"]:
                p.setTransform(m)
                p.drawPixmap(box, pix, QRectF(pix.rect()))
            else:  # 화면 픽셀에 딱 맞춰 그대로 찍는다. 반 픽셀에 걸치면 다시 늘려 그려져 흐려진다
                p.resetTransform()
                c, dpr = m.map(QPointF(0, 0)), self.devicePixelRatioF()
                pix.setDevicePixelRatio(dpr)
                p.drawPixmap(QPointF(round((c.x() - pix.width() / dpr / 2) * dpr) / dpr, round((c.y() - pix.height() / dpr / 2) * dpr) / dpr), pix)
                p.setTransform(m)
            if s is k.selected:
                p.setBrush(Qt.NoBrush)
                for color, line in (("#FFFFFF", Qt.SolidLine), ("#35313A", Qt.DashLine)):
                    p.setPen(QPen(QColor(color), 1.5, line))
                    p.drawRect(box)
                    p.drawLine(QPointF(0, -h / 2), QPointF(0, -h / 2 - HANDLE + 8))
                p.setPen(QPen(QColor("#35313A"), 1.5))
                p.setBrush(QColor(k.win.t["accent"]))
                p.drawEllipse(QPointF(0, -h / 2 - HANDLE), 8, 8)
                p.setBrush(QColor("#FFFFFF"))
                for x in (-1, 1):
                    for y in (-1, 1):
                        p.drawRect(QRectF(x * w / 2 - 6, y * h / 2 - 6, 12, 12))


class Touch(QWidget):
    """눌리는 겹. 스티커의 불투명한 부분에서만 마우스를 받고, 나머지는 아래의 할일로 넘긴다."""

    def __init__(self, win, stickers):
        super().__init__(win)
        self.k, self.drag = stickers, None
        self.setMouseTracking(True)
        self.setFocusPolicy(Qt.ClickFocus)
        self.hide()

    def reshape(self):
        k, area = self.k, QRegion()
        for s in k.items:
            w, h = k.size(s)
            m = k.place(s)
            if s is k.selected:
                area += QRegion(m.mapToPolygon(QRectF(-w / 2 - 11, -h / 2 - 11, w + 22, h + 22).toAlignedRect()))
                area += QRegion(m.mapToPolygon(QRectF(-14, -h / 2 - HANDLE - 14, 28, HANDLE + 14).toAlignedRect()))
                continue
            image = k.image(s["src"]).scaled(max(1, round(w)), max(1, round(h)))
            image = image.transformed(QTransform().rotate(s["angle"]).scale(-1 if s["flip"] else 1, 1))
            c = m.map(QPointF(0, 0))
            mask = QRegion(QBitmap.fromImage(image.createAlphaMask(Qt.AvoidDither)))
            area += mask.translated(round(c.x() - image.width() / 2), round(c.y() - image.height() / 2))
        self.setMask(area if not area.isEmpty() else QRegion(-5, -5, 1, 1))

    def mousePressEvent(self, e):
        k, pos = self.k, e.position()
        what = k.handle(pos)
        s = k.selected if what else k.at(pos)
        k.select(s)
        if s is None:
            return
        if e.button() == Qt.LeftButton:
            q = k.local(s, pos)
            self.drag = what or "move", pos, k.center(s), s["size"], math.hypot(q.x(), q.y())

    def mouseMoveEvent(self, e):
        k, pos = self.k, e.position()
        if not self.drag:
            what = k.handle(pos)
            self.setCursor(Qt.PointingHandCursor if what == "turn" else Qt.SizeFDiagCursor if what else Qt.OpenHandCursor)
            return
        what, start, was, size, far = self.drag
        s = k.selected
        if what == "move":
            k.put(s, was + pos - start)
        else:
            d = pos - was - QPointF(k.win.pad, k.win.pad)
            if what == "size":
                s["size"] = max(24, min(420, size * math.hypot(d.x(), d.y()) / max(1, far)))
            else:
                a = round(math.degrees(math.atan2(d.x(), -d.y())))
                s["angle"] = round(a / 15) * 15 if e.modifiers() & Qt.ShiftModifier else 0 if abs(a) < 4 else a
        k.paper.update()

    def mouseReleaseEvent(self, _):
        if self.drag:
            self.drag = None
            self.k.save()
            self.reshape()

    def contextMenuEvent(self, e):
        k = self.k
        s = k.at(QPointF(e.pos())) or k.selected
        if s is None:
            return
        k.select(s)
        m = QMenu(self)

        def flip():
            s["flip"] = not s["flip"]
            k.save()
            k.arrange()

        def straight():
            s["angle"] = 0
            k.save()
            k.arrange()

        m.addAction("좌우 반전", flip)
        m.addAction("똑바로 세우기", straight)
        m.addAction("하나 더 붙이기", lambda: k.copy(s))
        m.addSeparator()
        m.addAction("맨 앞으로", lambda: k.restack(s, True))
        m.addAction("맨 뒤로", lambda: k.restack(s, False))
        m.addSeparator()
        m.addAction("떼기", lambda: k.remove(s))
        m.exec(e.globalPos())

    def keyPressEvent(self, e):
        s, step = self.k.selected, {Qt.Key_Left: (-1, 0), Qt.Key_Right: (1, 0), Qt.Key_Up: (0, -1), Qt.Key_Down: (0, 1)}.get(e.key())
        if s and e.key() in (Qt.Key_Delete, Qt.Key_Backspace):
            self.k.remove(s)
        elif s and step:
            self.k.put(s, self.k.center(s) + QPointF(*step) * (10 if e.modifiers() & Qt.ShiftModifier else 1))
            self.k.save()
            self.k.arrange()
        elif e.key() == Qt.Key_Escape:
            self.k.select(None)
        else:
            super().keyPressEvent(e)

    def focusOutEvent(self, e):
        if e.reason() != Qt.PopupFocusReason and not self.drag:
            self.k.select(None)
