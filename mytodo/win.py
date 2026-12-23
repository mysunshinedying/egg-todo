"""윈도우 전용: 항상 위에, 어디서든 쓰는 단축키, 가장자리로 크기 조절, 커서, 부팅 때 실행, 이미 켜진 창 부르기."""
import sys

WINDOWS = sys.platform == "win32"
RUN_KEY, RUN_NAME, APP = r"Software\Microsoft\Windows\CurrentVersion\Run", "MyTodo", "MyTodoApp.Todo"
WM_SETCURSOR, WM_NCHITTEST, WM_HOTKEY, WM_MOVING = 0x20, 0x84, 0x312, 0x216
EDGES = {"l": 10, "r": 11, "t": 12, "tl": 13, "tr": 14, "b": 15, "bl": 16, "br": 17}
CURSORS = {"PointingHandCursor": 32649, "ArrowCursor": 32512, "IBeamCursor": 32513}

if WINDOWS:
    import ctypes
    import winreg
    from ctypes import wintypes as w

    user32 = ctypes.WinDLL("user32", use_last_error=True)

    def _api(name, result, *args):
        f = getattr(user32, name)
        f.argtypes, f.restype = args, result
        return f

    SetWindowPos = _api("SetWindowPos", w.BOOL, w.HWND, w.HWND, *[ctypes.c_int] * 4, w.UINT)
    RegisterHotKey = _api("RegisterHotKey", w.BOOL, w.HWND, ctypes.c_int, w.UINT, w.UINT)
    UnregisterHotKey = _api("UnregisterHotKey", w.BOOL, w.HWND, ctypes.c_int)
    RegisterWindowMessage = _api("RegisterWindowMessageW", w.UINT, w.LPCWSTR)
    PostMessage = _api("PostMessageW", w.BOOL, w.HWND, w.UINT, w.WPARAM, w.LPARAM)
    AllowSetForegroundWindow = _api("AllowSetForegroundWindow", w.BOOL, w.DWORD)
    SetForegroundWindow = _api("SetForegroundWindow", w.BOOL, w.HWND)
    SetCursor = _api("SetCursor", w.HANDLE, w.HANDLE)
    LoadCursor = _api("LoadCursorW", w.HANDLE, w.HINSTANCE, ctypes.c_void_p)
    WAKE = RegisterWindowMessage("MyTodoWakeUp")
    MonitorFromRect = _api("MonitorFromRect", w.HANDLE, ctypes.POINTER(w.RECT), w.DWORD)

    class MONITORINFO(ctypes.Structure):
        _fields_ = [("cbSize", w.DWORD), ("rcMonitor", w.RECT), ("rcWork", w.RECT), ("dwFlags", w.DWORD)]

    GetMonitorInfo = _api("GetMonitorInfoW", w.BOOL, w.HANDLE, ctypes.POINTER(MONITORINFO))


    GetWindow = _api("GetWindow", w.HWND, w.HWND, w.UINT)
    GetShellWindow = _api("GetShellWindow", w.HWND)
    FindWindowEx = _api("FindWindowExW", w.HWND, w.HWND, w.HWND, w.LPCWSTR, w.LPCWSTR)


def desktop_window():
    """바탕화면 아이콘(SHELLDLL_DefView)이 들어 있는 창. Win+D를 누르면 이 창이 다른 창들 위로 올라온다."""
    shell = GetShellWindow()
    if shell and FindWindowEx(shell, None, "SHELLDLL_DefView", None):
        return shell
    x = FindWindowEx(None, None, "WorkerW", None)
    while x:
        if FindWindowEx(x, None, "SHELLDLL_DefView", None):
            return x
        x = FindWindowEx(None, x, "WorkerW", None)
    return None


def covered_by_desktop(widget):
    """이 창이 바탕화면 창보다 아래에 있는지(= Win+D로 덮였는지)."""
    if not WINDOWS:
        return False
    desk = desktop_window()
    if not desk:
        return False
    me, x, n = int(widget.winId()), GetWindow(desk, 2), 0  # GW_HWNDNEXT: 아래로
    while x and n < 5000:
        if x == me:
            return True
        x, n = GetWindow(x, 2), n + 1
    return False


def message(pointer):
    m = w.MSG.from_address(int(pointer))
    return m.message, m.wParam, m.lParam


def snap(pointer, pad, gap):
    """끌고 있는 창(RECT, 실제 픽셀)을 모니터의 작업 영역 끝에 붙인다. pad: 스티커용 투명 여백."""
    r = w.RECT.from_address(int(pointer))
    info = MONITORINFO(cbSize=ctypes.sizeof(MONITORINFO))
    if not GetMonitorInfo(MonitorFromRect(ctypes.byref(r), 2), ctypes.byref(info)):
        return
    area = info.rcWork
    dx = next((d for d in (area.left - (r.left + pad), area.right - (r.right - pad)) if abs(d) <= gap), 0)
    dy = next((d for d in (area.top - (r.top + pad), area.bottom - (r.bottom - pad)) if abs(d) <= gap), 0)
    r.left, r.right, r.top, r.bottom = r.left + dx, r.right + dx, r.top + dy, r.bottom + dy


def allow_minimize(widget):
    """테두리 없는 창도 작업 표시줄 단추를 누르면 내려가고 올라오게 한다."""
    if WINDOWS:
        user32.GetWindowLongW.restype = ctypes.c_long
        style = user32.GetWindowLongW(w.HWND(int(widget.winId())), -16)
        if not style & 0x20000:
            user32.SetWindowLongW(w.HWND(int(widget.winId())), -16, style | 0x20000)


def set_taskbar(widget, show):
    """작업 표시줄(과 Alt+Tab)에 보일지. 창이 화면에 뜨기 전에 불러야 바로 반영된다."""
    if WINDOWS:
        hwnd = w.HWND(int(widget.winId()))
        user32.GetWindowLongW.restype = ctypes.c_long
        ex = user32.GetWindowLongW(hwnd, -20)
        new = (ex & ~0x80 | 0x40000) if show else (ex | 0x80) & ~0x40000  # TOOLWINDOW / APPWINDOW
        if new != ex:
            user32.SetWindowLongW(hwnd, -20, new)


def name_app():
    """작업 표시줄에서 파이썬이 아니라 이 앱의 아이콘으로 묶이게 한다."""
    if WINDOWS:
        ctypes.WinDLL("shell32").SetCurrentProcessExplicitAppUserModelID(APP)


def set_top(widget, on):
    if WINDOWS:  # 창을 다시 만들지 않아서 깜빡이지 않는다
        SetWindowPos(int(widget.winId()), w.HWND(-1 if on else -2), 0, 0, 0, 0, 0x1 | 0x2 | 0x10)


def set_hotkey(widget, keys):
    """keys = 'Ctrl+Shift+H' 같은 글자. 다른 프로그램이 이미 쓰고 있으면 False."""
    if not WINDOWS:
        return True
    UnregisterHotKey(int(widget.winId()), 1)
    if not keys:
        return True
    *mods, key = keys.split("+")
    code = 0x6F + int(key[1:]) if len(key) > 1 and key[0] == "F" and key[1:].isdigit() else ord(key) if len(key) == 1 else 0
    flags = sum({"Alt": 1, "Ctrl": 2, "Shift": 4, "Meta": 8}.get(m, 0) for m in mods)
    return bool(code and RegisterHotKey(int(widget.winId()), 1, flags | 0x4000, code))


def show_cursor(name):
    if WINDOWS and name in CURSORS:
        SetCursor(LoadCursor(None, CURSORS[name]))
        return True
    return False


def wake_other():
    if WINDOWS:
        AllowSetForegroundWindow(0xFFFFFFFF)
        PostMessage(w.HWND(0xFFFF), WAKE, 0, 0)


def to_front(widget):
    if WINDOWS:
        SetForegroundWindow(int(widget.winId()))


def set_autostart(on, command):
    if not WINDOWS:
        return
    with winreg.CreateKey(winreg.HKEY_CURRENT_USER, RUN_KEY) as key:
        if on:
            winreg.SetValueEx(key, RUN_NAME, 0, winreg.REG_SZ, command)
        else:
            try:
                winreg.DeleteValue(key, RUN_NAME)
            except FileNotFoundError:
                pass
