import os
import sys
import traceback
from pathlib import Path

from PySide6.QtCore import QLockFile, QTimer
from PySide6.QtWidgets import QApplication, QMenu, QSystemTrayIcon

from . import fontlist, win as winapi
from .common import HERE, load_fonts
from .store import Store
from .view import Window


def data_folder():
    if os.environ.get("MYTODO_DATA"):
        return Path(os.environ["MYTODO_DATA"])
    return Path(os.environ.get("APPDATA") or Path.home() / ".local" / "share") / "MyTodo"


def command():
    if getattr(sys, "frozen", False):
        return [sys.executable]
    exe = Path(sys.executable)
    quiet = exe.with_name("pythonw.exe")
    return [str(quiet if quiet.exists() else exe), str(HERE.parent / "app.pyw")]


def main():
    folder = data_folder()
    folder.mkdir(parents=True, exist_ok=True)

    def report(kind, value, tb):
        with open(folder / "error.log", "a", encoding="utf-8") as f:
            traceback.print_exception(kind, value, tb, file=f)

    sys.excepthook = report
    winapi.name_app()
    app = QApplication(sys.argv)
    app.setQuitOnLastWindowClosed(False)
    app.setApplicationName("에그투두")
    lock = QLockFile(str(folder / "running.lock"))
    lock.setStaleLockTime(0)
    if not lock.tryLock(100):
        winapi.wake_other()  # 이미 켜져 있으면 그 창을 앞으로 부른다
        return 0

    store = Store(folder)
    load_fonts()
    if store.get("started") and store.get("hotkey") is None:
        store.set("hotkey", "Ctrl+Shift+H")  # 예전 버전에서 쓰던 기본 단축키는 그대로 둔다
    store.backup()
    win = Window(store)
    store.set("started", True)

    def autostart(on):
        try:
            winapi.set_autostart(on, " ".join(f'"{c}"' for c in command()))
        except OSError:
            report(*sys.exc_info())
        store.set("autostart", on)

    if store.get("autostart"):
        autostart(True)  # 설치 위치가 바뀌었어도 지금 프로그램이 켜지게 다시 적는다

    links = []

    def link():
        if not links:  # 네트워크 부품은 창이 뜬 다음에 불러온다
            from .link import Link
            links.append(Link(win, store))
            links[0].changed.connect(told)
        return links[0]

    def told():
        s = win.settings
        if s and s.isVisible():
            s.link_text.setText(links[0].status())

    def open_link(parent):
        from .link import LinkDialog
        dialog = LinkDialog(link(), win.plain_css())
        dialog.setParent(parent, dialog.windowFlags())
        dialog.exec()

    def leave():
        win.list.drop_panel()
        win.save_place()
        for l in links:
            l.timer.stop()
            l.soon.stop()
            l.round += 1
        tray.hide()
        store.close()
        lock.unlock()
        app.quit()

    tray = QSystemTrayIcon(win.icon(), app)
    menu = QMenu()
    menu.addAction("열기", win.come)
    menu.addAction("미니모드 / 원래 크기", lambda: (win.set_mini(not win.mini), win.come()))
    menu.addAction("최소화", win.showMinimized)
    menu.addAction("일코 모드", win.toggle_office)
    menu.addAction("설정", win.open_settings)
    menu.addSeparator()
    menu.addAction("끄기", leave)
    tray.setContextMenu(menu)

    def icon():
        tray.setIcon(win.icon())
        tray.setToolTip(win.name())
        app.setWindowIcon(win.icon())

    icon()
    tray.activated.connect(lambda why: win.toggle_shown() if why in (QSystemTrayIcon.Trigger,) else None)
    tray.show()
    win.actions_ = {"link": link, "open_link": open_link, "autostart": autostart, "icon": icon, "quit": leave}
    from .updater import Updater
    update = Updater("에그투두", store, tray, win.plain_css, leave)
    win.actions_["update"] = update
    win.show()
    win.input.edit.setFocus()  # 켜자마자 바로 쓸 수 있게
    winapi.set_hotkey(win, store.get("hotkey", ""))
    fontlist.start()
    QTimer.singleShot(1200, link)
    return app.exec()
