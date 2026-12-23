"""설정 창. 색은 테마를 따라가지 않고 흰색(어둡게 쓰면 검정)으로 고정한다."""
from PySide6.QtCore import QRectF, QSize, Qt, QTimer
from PySide6.QtGui import QColor, QIcon, QKeySequence, QPainter, QPen
from PySide6.QtWidgets import (QAbstractButton, QColorDialog, QComboBox, QDialog, QFileDialog, QFrame, QGridLayout,
                               QHBoxLayout, QKeySequenceEdit, QLabel, QMenu, QMessageBox, QPushButton, QScrollArea, QSizePolicy, QSlider,
                               QVBoxLayout, QWidget)

from . import about, fontlist, ownicon, theme, win as winapi
from .common import IMAGES, SUIT, Switch, font, hand, plain, style


def push(text, act, kind=""):
    b = QPushButton(text, objectName=kind)
    b.setAutoDefault(False)
    b.clicked.connect(lambda: act())
    return b


class Chip(QAbstractButton):
    """색 한 칸. 고른 것은 테두리로 보여준다."""

    def __init__(self, c, color, tip, act, on=False, text=""):
        super().__init__()
        self.c, self.color, self.on = c, color, on
        self.setText(text)
        self.setToolTip(tip)
        self.setAccessibleName(tip)
        self.setFixedHeight(30)
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
        self.setAttribute(Qt.WA_Hover)
        self.clicked.connect(lambda: act())

    def sizeHint(self):
        return QSize(40, 30)

    def paintEvent(self, _):
        p = QPainter(self)
        r = QRectF(self.rect())
        if self.on or self.hasFocus():
            p.setPen(QPen(QColor(self.c["ink"]), 2))
            p.drawRect(r.adjusted(1, 1, -1, -1))
            r.adjust(4, 4, -4, -4)
        p.fillRect(r, QColor(self.color))
        if theme.contrast(self.color, self.c["paper"]) < 1.25:
            p.setPen(QColor(self.c["edge"]))
            p.drawRect(r.adjusted(0, 0, -1, -1))
        if self.text():
            p.setPen(QColor(theme.ink_on(self.color)))
            p.setFont(font(13, scaled=False))
            p.drawText(self.rect(), Qt.AlignCenter, self.text())


class FontBox(QComboBox):
    def __init__(self, now, chosen):
        super().__init__()
        self.filled = False
        self.setMaxVisibleItems(14)
        self.setSizeAdjustPolicy(QComboBox.AdjustToMinimumContentsLengthWithIcon)
        self.addItem("SUIT (기본)", "")
        if now:
            self.addItem(now, now)
            self.setCurrentIndex(1)
        self.activated.connect(lambda i: chosen(self.itemData(i) or ""))

    def showPopup(self):
        if not self.filled:
            self.filled = True
            now, (korean, rest) = self.currentData(), fontlist.get()
            self.clear()
            self.addItem("SUIT (기본)", "")
            for group in (korean, rest):
                for name in group:
                    if name not in SUIT.values():
                        self.addItem(name, name)
                self.insertSeparator(self.count())
            self.setCurrentIndex(max(0, self.findData(now)))
        super().showPopup()

    def wheelEvent(self, e):
        e.ignore()


class Slide(QSlider):
    def wheelEvent(self, e):
        e.ignore()


class Settings(QDialog):
    def __init__(self, win):
        super().__init__(None, Qt.Dialog | Qt.WindowStaysOnTopHint | Qt.WindowCloseButtonHint)
        self.win, self.store = win, win.store
        self.setWindowTitle("설정")
        box = QVBoxLayout(self)
        box.setContentsMargins(0, 0, 0, 0)
        self.scroll = QScrollArea()
        self.scroll.setWidgetResizable(True)
        self.scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        box.addWidget(self.scroll)
        self.setFixedWidth(452)

    def open(self):
        self.build()
        screen = self.win.screen().availableGeometry()
        self.resize(452, min(self.scroll.widget().sizeHint().height() + 4, screen.height() - 80))
        if not self.isVisible():
            g = self.win.body()
            x = g.left() - 452 - 16 if g.left() - 468 > screen.left() else min(g.right() + 16, screen.right() - 460)
            self.move(x, max(screen.top() + 34, min(g.top(), screen.bottom() - self.height() - 20)))
        self.show()
        self.raise_()
        self.activateWindow()

    def section(self, title):
        w = QWidget()
        v = QVBoxLayout(w)
        v.setContentsMargins(20, 14, 20, 12)
        v.setSpacing(6)
        if self.page.count():
            line = QFrame()
            line.setFixedHeight(1)
            line.setStyleSheet(f"background: {self.c['line']}; border: 0;")
            self.page.addWidget(line)
        v.addWidget(QLabel(title, objectName="head"))
        self.page.addWidget(w)
        return v

    def build(self):
        at = self.scroll.verticalScrollBar().value()
        s, w = self.store, self.win
        c = self.c = plain(w.t["dark"])
        self.setStyleSheet(style(c))
        page = QWidget(objectName="page")
        self.page = QVBoxLayout(page)
        self.page.setContentsMargins(0, 0, 0, 8)
        self.page.setSpacing(0)
        self.switches = {}

        def switch(box, key, text, get, act, sub=""):
            b = self.switches[key] = Switch(c, text, get(), act, sub)
            b.get = get
            box.addWidget(b)
            return b

        def keep(key, base, after=None):
            return (lambda: s.get(key, base)), (lambda on: (s.set(key, on), after and after()))

        def slider(box, name, key, low, high, step, act, live):
            row, now = QHBoxLayout(), s.get(key, 100)
            bar = Slide(Qt.Horizontal, minimum=low // step, maximum=high // step, value=round(now / step))
            text = QLabel(f"{now}%", alignment=Qt.AlignRight | Qt.AlignVCenter)
            text.setFixedWidth(44)
            label = QLabel(name)
            label.setFixedWidth(66)
            bar.setAccessibleName(name)
            for x in (label, bar, text):
                row.addWidget(x)
            bar.valueChanged.connect(lambda v: text.setText(f"{v * step}%"))
            wait = QTimer(bar, singleShot=True, interval=30 if live else 250, timeout=lambda: act(bar.value() * step))
            bar.valueChanged.connect(lambda _: wait.start())
            row.setContentsMargins(0, 4, 0, 4)
            box.addLayout(row)

        # 테마
        box, key = self.section("테마"), s.get("theme", "pink")
        row = QHBoxLayout()
        row.setSpacing(6)
        for k, v in theme.PRESETS.items():
            row.addWidget(Chip(c, "#4A4650" if k == "black" else v[1], v[0], lambda k=k: self.pick_theme(k), k == key))
        box.addLayout(row)
        own = s.get("custom") or theme.start_custom(w.t)
        box.addWidget(push("커스텀 테마 사용 중" if key == "custom" else "커스텀 테마 만들기" if not s.get("custom") else "내 커스텀 테마 쓰기",
                           lambda: self.pick_theme("custom")))
        if key == "custom":
            grid = QGridLayout()
            grid.setContentsMargins(0, 6, 0, 2)
            grid.setHorizontalSpacing(10)
            grid.setVerticalSpacing(5)
            for i, (part, name) in enumerate(theme.CUSTOM):
                grid.addWidget(QLabel(name), i, 0)
                grid.addWidget(Chip(c, own[part], f"{name} 색 고르기", lambda p=part, n=name: self.pick_color(p, n), text=own[part]), i, 1)
            grid.setColumnStretch(1, 1)
            box.addLayout(grid)
            row = QHBoxLayout()
            start = QComboBox()
            start.addItem("다른 테마 색에서 다시 시작...", "")
            for k, v in theme.PRESETS.items():
                start.addItem(v[0], (k, False))
                start.addItem(f"{v[0]} (어둡게)", (k, True))
            start.activated.connect(lambda i: i and self.restart_custom(*start.itemData(i)))
            row.addWidget(start, 1)
            box.addLayout(row)
        else:
            switch(box, "dark", "어둡게", *keep("dark", False, self.look))
        slider(box, "진하기", "alpha", 0, 100, 5, self.set_alpha, True)

        # 크기와 글꼴
        box = self.section("크기와 글꼴")
        slider(box, "화면 크기", "scale", 70, 250, 5, w.set_scale, False)
        slider(box, "글자 크기", "text", 80, 160, 5, lambda v: (s.set("text", v), w.apply_look()), True)
        box.addWidget(QLabel("화면 크기는 창과 아이콘까지, 글자 크기는 글자만 바꿉니다. 미니모드도 따라갑니다.", objectName="sub", wordWrap=True))
        box.addWidget(FontBox(s.get("font", ""), lambda name: (s.set("font", name), w.apply_look())))

        # 위쪽 그림
        box, row, head = self.section("위쪽 그림"), QHBoxLayout(), w.header
        row.setSpacing(6)
        row.addWidget(push("그림 넣기", self.add_picture))
        if head.slides.items:
            row.addWidget(push("자르기·회전", lambda: (head.edit_cover(), self.build())))
            row.addWidget(push("그림 관리", lambda: (head.manage(), self.build())))
            row.addWidget(push("모두 빼기", self.clear_pictures))
        row.addStretch(1)
        box.addLayout(row)
        switch(box, "slide", "여러 장 자동으로 넘기기", lambda: head.slides.auto, head.slides.set_auto)
        row, choices, every = QHBoxLayout(), [(5, "5초"), (10, "10초"), (30, "30초"), (60, "1분"), (300, "5분"), (600, "10분"), (3600, "1시간")], QComboBox()
        for n, name in choices:
            every.addItem(name, n)
        every.setCurrentIndex(max(0, every.findData(head.slides.seconds)))
        every.setFixedWidth(120)
        every.activated.connect(lambda i: head.slides.set_seconds(every.itemData(i)))
        every.wheelEvent = lambda e: e.ignore()
        row.addWidget(QLabel("넘기는 간격"), 1)
        row.addWidget(every)
        box.addLayout(row)

        # 스티커
        box, k = self.section("스티커"), w.stickers
        if w.office:
            box.addWidget(QLabel("일코 모드에서는 스티커를 숨깁니다.", objectName="sub"))
        else:
            grid = QGridLayout()
            grid.setSpacing(6)
            used, recent = {x["src"] for x in k.items}, k.history[:15]
            for i, src in enumerate(recent):
                b = QPushButton(objectName="sticker", checkable=True, checked=src in used, toolTip="누르면 붙이기 / 떼기, 우클릭하면 목록에서 지우기")
                b.setAutoDefault(False)
                b.setFixedSize(46, 46)
                b.setIcon(QIcon(k.thumb(src)))
                b.setIconSize(QSize(36, 36))
                b.clicked.connect(lambda _=False, x=src: (k.toggle(x), self.later()))
                b.setContextMenuPolicy(Qt.CustomContextMenu)
                b.customContextMenuRequested.connect(lambda pos, x=src, b=b: self.forget(x, b.mapToGlobal(pos)))
                grid.addWidget(b, i // 8, i % 8)
            plus = push("+", self.new_sticker, "sticker")
            plus.setToolTip("내 그림을 스티커로 붙이기")
            plus.setFixedSize(46, 46)
            grid.addWidget(plus, len(recent) // 8, len(recent) % 8)
            grid.setColumnStretch(8, 1)
            box.addLayout(grid)
            box.addWidget(QLabel("그림 파일을 할일 창에 끌어다 놓아도 붙습니다. 미니모드에는 따로 붙입니다.", objectName="sub", wordWrap=True))
            switch(box, "sticker_lock", "스티커 고정", lambda: k.locked, k.set_locked, "실수로 끌리지 않고, 클릭이 아래 할일로 통과합니다")
            from .link import calendar_key
            theirs = calendar_key().parent / "stickers"
            if theirs.is_dir() and any(theirs.glob("*.png")) and not any("cal-" in h for h in k.history):
                box.addWidget(push("캘린더에서 쓰던 스티커 가져오기", lambda: (k.from_calendar(theirs), self.later())))

        # 일코 모드
        box = self.section("일코 모드")
        switch(box, "office", "일코 모드 켜기", lambda: w.office, lambda on: on != w.office and w.toggle_office(), "그림을 숨기고 업무용 이름·아이콘으로 바꿉니다. 색은 그대로예요")
        switch(box, "office_icon", "아이콘도 업무용으로", *keep("office_icon", True, w.apply_look))
        switch(box, "office_titles", "할일 제목 가리기", *keep("office_titles", False, w.reload), "마우스를 올린 줄만 보입니다")
        row = QHBoxLayout()
        row.addWidget(QLabel("단축키"), 1)
        self.keys = QKeySequenceEdit(QKeySequence(s.get("hotkey", "")))
        self.keys.setMaximumSequenceLength(1)
        self.keys.setClearButtonEnabled(True)
        self.keys.setFixedWidth(170)
        self.keys.editingFinished.connect(self.set_hotkey)
        row.addWidget(self.keys)
        box.addLayout(row)
        self.key_note = QLabel("칸을 누르고 쓸 키를 누르세요. 다른 프로그램을 쓰는 중에도 먹힙니다.", objectName="sub", wordWrap=True)
        box.addWidget(self.key_note)

        # 완료
        box = self.section("완료한 할일")
        switch(box, "archive", "하루 지나면 보관함으로 옮기기", *keep("archive", True, lambda: (s.archive_old(), w.reload())), "끄면 목록 맨 아래에 계속 남습니다")

        box = self.section("알림")
        switch(box, "due_alert", "마감 전날과 당일에 알림", *keep("due_alert", True, lambda: w.actions_.get("due_alert", lambda: 0)()),
               "윈도우 알림으로 한 번씩 알려줍니다")

        box = self.section("백업과 옮기기")
        row = QHBoxLayout()
        row.setSpacing(6)
        row.addWidget(QLabel("할일 백업 (하루에 한 번, 14일치)"), 1)
        self.backup_button = push("되살리기", self.pick_backup)
        row.addWidget(self.backup_button)
        box.addLayout(row)
        row = QHBoxLayout()
        row.setSpacing(6)
        row.addWidget(QLabel("꾸밈 설정 옮기기"), 1)
        row.addWidget(push("내보내기", self.export_settings))
        row.addWidget(push("불러오기", self.import_settings))
        box.addLayout(row)
        box.addWidget(QLabel("테마·글꼴·스티커·그림·아이콘을 파일 하나로 옮깁니다. 할일과 연동 키는 넣지 않습니다.", objectName="sub", wordWrap=True))

        # 창
        box = self.section("창")
        switch(box, "pinned", "항상 위에", lambda: w.pinned, lambda on: on != w.pinned and w.set_pinned(on))
        switch(box, "hide_taskbar", "작업 표시줄에 안 보이기", *keep("hide_taskbar", False, w.update_taskbar),
               "트레이 아이콘이나 단축키로 엽니다. 미니모드일 때는 늘 안 보입니다")
        switch(box, "mini_top", "미니모드일 때 항상 위에", *keep("mini_top", True, lambda: winapi.set_top(w, w.pinned or w.mini_top())))
        row = QHBoxLayout()
        row.setSpacing(6)
        row.addWidget(QLabel("앱 아이콘"), 1)
        row.addWidget(push("내 그림으로", self.pick_icon))
        if ownicon.path(s.folder).exists():
            row.addWidget(push("기본으로", lambda: self.change_icon(None)))
        box.addLayout(row)
        if "autostart" in w.actions_:
            switch(box, "autostart", "부팅 때 실행", lambda: s.get("autostart", False), w.actions_["autostart"])

        box, row = self.section("다른 기기와 연동"), QHBoxLayout()
        link = w.actions_.get("link")
        self.link_text = QLabel(link().status() if link else "", wordWrap=True)
        row.addWidget(self.link_text, 1)
        row.addWidget(push("연동 관리", lambda: w.actions_["open_link"](self)))
        box.addLayout(row)
        update = w.actions_.get("update")
        if update:
            about.fill(self.section("프로그램 정보"), update.name, update, lambda text: QLabel(text, objectName="sub", wordWrap=True))
        self.page.addStretch(1)
        hand(page)
        self.scroll.setWidget(page)
        self.scroll.verticalScrollBar().setValue(at)
        QTimer.singleShot(0, lambda: self.scroll.verticalScrollBar().setValue(at))

    def sync_switches(self):
        """창에서 바꾼 것을 설정 화면에도 맞춘다."""
        if plain(self.win.t["dark"]) != self.c:
            return self.build()
        for b in self.switches.values():
            b.blockSignals(True)
            b.setChecked(bool(b.get()))
            b.blockSignals(False)
            b.update()

    def look(self):
        self.win.apply_look()
        QTimer.singleShot(0, self.build)

    # ── 색 ──
    def pick_theme(self, key):
        if key == "custom" and not self.store.get("custom"):
            self.store.set("custom", theme.start_custom(self.win.t))
        self.store.set("theme", key)
        self.look()

    def restart_custom(self, key, dark):
        self.store.set("custom", theme.start_custom(theme.make(key, dark)))
        self.look()

    def pick_color(self, part, name):
        """고르는 동안 앱에 바로 비춰준다. 취소하면 원래 색으로 돌아간다."""
        own = dict(self.store.get("custom"))
        before = own[part]
        d = QColorDialog(QColor(before), self)
        d.setWindowTitle(f"{name} 색")
        d.setOption(QColorDialog.DontUseNativeDialog)
        for b in d.findChildren(QPushButton):
            text = b.text().replace("&", "")
            b.setText({"OK": "적용", "Cancel": "취소", "Pick Screen Color": "화면에서 색 찍기", "Add to Custom Colors": "내 색에 추가"}.get(text, text))
        for l in d.findChildren(QLabel):
            text = l.text().replace("&", "")
            l.setText({"Basic colors": "기본 색", "Custom colors": "내 색", "Hue:": "색조", "Sat:": "채도", "Val:": "명도", "Red:": "빨강",
                       "Green:": "초록", "Blue:": "파랑", "HTML:": "코드"}.get(text, l.text()))

        def show(color):
            own[part] = color.name().upper()
            self.store.set("custom", own)
            self.win.apply_look()

        d.currentColorChanged.connect(show)
        show(d.selectedColor() if d.exec() else QColor(before))
        self.build()

    def set_alpha(self, v):
        self.store.set("alpha", v)
        self.win.alpha = v / 100
        self.win.update()

    # ── 그림 ──
    def add_picture(self):
        paths, _ = QFileDialog.getOpenFileNames(self, "위쪽에 넣을 그림 (여러 장 가능)", "", IMAGES)
        if paths:
            self.win.header.add_covers(paths)
            self.build()

    def clear_pictures(self):
        self.win.header.slides.items.clear()
        self.win.header.slides.save()
        self.build()

    # ── 아이콘 ──
    def pick_icon(self):
        path, _ = QFileDialog.getOpenFileName(self, "앱 아이콘으로 쓸 그림", "", ownicon.FILES)
        if path:
            self.change_icon(path)

    def change_icon(self, source):
        folder = self.store.folder
        if source is None:
            ownicon.reset(folder)
        elif not ownicon.choose(folder, source):
            return QMessageBox.information(self, "아이콘", "읽을 수 없는 그림입니다.")
        self.win.setWindowIcon(self.win.icon())
        if "icon" in self.win.actions_:
            self.win.actions_["icon"]()
        ownicon.dress_shortcuts(folder, "에그투두")
        self.later()

    # ── 스티커 ──
    def later(self):
        QTimer.singleShot(0, self.build)

    def new_sticker(self):
        paths, _ = QFileDialog.getOpenFileNames(self, "스티커로 붙일 그림", "", IMAGES)
        for p in paths:
            self.win.stickers.add_file(p)
        if paths:
            self.build()

    def forget(self, src, pos):
        m = QMenu(self)
        m.addAction("목록에서 지우기", lambda: (self.win.stickers.forget(src), self.later()))
        m.exec(pos)

    # ── 그 밖 ──
    def pick_backup(self):
        backups = self.store.backups()
        if not backups:
            return QMessageBox.information(self, "백업", "아직 백업이 없습니다. 하루에 한 번, 켤 때 만들어집니다.")
        m = QMenu(self)
        for day, f in backups:
            m.addAction(f"{day.month}월 {day.day}일 ({'월화수목금토일'[day.weekday()]}) 상태로", lambda d=day, f=f: self.restore_backup(d, f))
        m.exec(self.backup_button.mapToGlobal(self.backup_button.rect().bottomLeft()))

    def restore_backup(self, day, f):
        try:
            n = len(self.store.read_backup(f))
        except Exception:
            return QMessageBox.warning(self, "백업", "이 백업 파일을 읽지 못했습니다.")
        ask = QMessageBox(QMessageBox.Question, "백업에서 되살리기",
                          f"할일 목록을 {day.month}월 {day.day}일 상태(할일 {n}개)로 되돌릴까요?\n\n"
                          "그 뒤에 만든 할일은 지워지지만, 바로 Ctrl+Z를 누르면 원래대로 돌아옵니다. 연동 중이면 다른 기기에도 반영됩니다.", parent=self)
        go = ask.addButton("되돌리기", QMessageBox.AcceptRole)
        ask.addButton("취소", QMessageBox.RejectRole)
        ask.exec()
        if ask.clickedButton() is go:
            self.store.backup()  # 오늘 백업이 아직 없으면 지금 상태를 먼저 남긴다
            self.store.restore_backup(f)
            self.win.reload()

    def export_settings(self):
        from . import transfer
        path, _ = QFileDialog.getSaveFileName(self, "설정 내보내기", "에그투두 설정.eggtodo", "에그투두 설정 (*.eggtodo)")
        if path:
            try:
                transfer.export(self.store, path)
            except OSError:
                return QMessageBox.warning(self, "설정 옮기기", "파일을 저장하지 못했습니다.")
            QMessageBox.information(self, "설정 옮기기", "저장했습니다. 다른 PC의 에그투두 설정에서 '불러오기'로 여세요.")

    def import_settings(self):
        from . import transfer
        path, _ = QFileDialog.getOpenFileName(self, "설정 불러오기", "", "에그투두 설정 (*.eggtodo)")
        if not path:
            return
        try:
            transfer.load(self.store, path)
        except Exception:
            return QMessageBox.warning(self, "설정 옮기기", "에그투두 설정 파일이 아니거나 읽을 수 없습니다.")
        QMessageBox.information(self, "설정 옮기기", "불러왔습니다. 에그투두를 다시 켭니다.")
        self.win.actions_["restart"]()

    def set_hotkey(self):
        seq = self.keys.keySequence().toString(QKeySequence.PortableText)
        parts = seq.split("+")
        if seq and not (len(parts) > 1 and {"Ctrl", "Alt", "Meta"} & set(parts[:-1])):
            self.key_note.setText("Ctrl이나 Alt를 함께 눌러주세요.")
            return
        ok = winapi.set_hotkey(self.win, seq)
        if ok:
            self.store.set("hotkey", seq)
            self.key_note.setText("단축키를 바꿨습니다." if seq else "단축키를 쓰지 않습니다.")
        else:
            winapi.set_hotkey(self.win, self.store.get("hotkey", ""))
            self.key_note.setText("다른 프로그램이 이미 쓰는 단축키입니다. 다른 것을 골라주세요.")
