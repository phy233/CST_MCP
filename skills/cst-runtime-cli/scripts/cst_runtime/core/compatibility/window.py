"""Windows 静默小窗模式。仅跟踪 Runtime 本次创建的 Design Environment。"""
from __future__ import annotations

import ctypes as ct
import logging
import sys
import threading
from ctypes import wintypes as wt
from pathlib import PureWindowsPath
from typing import Any

_LOG = logging.getLogger(__name__)
_EVENT_FOREGROUND = 0x0003
_EVENT_SHOW = 0x8002
_EVENT_LOCATIONCHANGE = 0x800B
_WS_MAXIMIZEBOX = 0x10000
_WS_CHILD = 0x40000000
_WS_EX_TOPMOST = 0x8
_WS_EX_TOOLWINDOW = 0x80
_SW_SHOWNOACTIVATE = 4
_SW_MINIMIZE = 6
_HWND_BOTTOM = 1
_SWP_NOACTIVATE = 0x10
_SWP_ASYNCWINDOWPOS = 0x4000
_WAIT_TIMEOUT = 258
_QS_ALLINPUT = 0x04FF


class _MonitorInfo(ct.Structure):
    _fields_ = [
        ("cbSize", wt.DWORD), ("rcMonitor", wt.RECT),
        ("rcWork", wt.RECT), ("dwFlags", wt.DWORD),
    ]


def _correct_window(user: Any, hwnd: int, pid: int, *, moved: bool) -> None:
    """不唤醒隐藏窗口，不操作子窗口、浮动工具栏和对话框。"""
    window = wt.HWND(hwnd)
    owner_pid = wt.DWORD()
    user.GetWindowThreadProcessId(window, ct.byref(owner_pid))
    if owner_pid.value != pid or not user.IsWindowVisible(window):
        return
    style = user.GetWindowLongW(window, -16)  # GWL_STYLE
    extended = user.GetWindowLongW(window, -20)  # GWL_EXSTYLE
    if (
        not style & _WS_MAXIMIZEBOX
        or style & _WS_CHILD
        or extended & _WS_EX_TOOLWINDOW
        or user.GetWindow(window, 4)  # GW_OWNER
    ):
        return
    name = ct.create_unicode_buffer(256)
    if not user.GetClassNameW(window, name, len(name)) or name.value == "#32770":
        return

    maximized = user.IsZoomed(window)
    # 自己移动窗口也会产生 LOCATIONCHANGE，普通移动无需再次纠正。
    if moved and not maximized and not extended & _WS_EX_TOPMOST:
        return
    monitor = user.MonitorFromWindow(window, 2)  # MONITOR_DEFAULTTONEAREST
    info = _MonitorInfo(cbSize=ct.sizeof(_MonitorInfo))
    if not monitor or not user.GetMonitorInfoW(wt.HANDLE(monitor), ct.byref(info)):
        return
    work = info.rcWork
    width = min(960, (work.right - work.left) // 2)
    height = min(640, (work.bottom - work.top) // 2)
    # 仅降低 Z 序不会释放键盘焦点。让 Windows 选择下一个前台窗口，
    # 然后以不激活方式还原。异步调用避免被忙于求解的 DE 阻塞。
    active = user.GetForegroundWindow()
    foreground = active == hwnd
    if foreground:
        user.ShowWindowAsync(window, _SW_MINIMIZE)
    if foreground or maximized or user.IsIconic(window):
        user.ShowWindowAsync(window, _SW_SHOWNOACTIVATE)
    # 紧跟当前前台窗口，但不能因为前台窗口置顶而让 CST 也进入置顶组。
    after = _HWND_BOTTOM
    if (
        active and not foreground
        and not user.GetWindowLongW(wt.HWND(active), -20) & _WS_EX_TOPMOST
    ):
        after = active
    user.SetWindowPos(
        window, wt.HWND(after), work.right - width, work.bottom - height,
        width, height, _SWP_NOACTIVATE | _SWP_ASYNCWINDOWPOS,
    )


def _watch(pid: int, kernel: Any, process: int) -> None:
    """DE 退出时解除监听。使用进程句柄，避免 PID 重用后继续管理新窗口。"""
    hooks = []
    try:
        user = ct.WinDLL("user32", use_last_error=True)
        # ctypes 默认返回 32 位 int，64 位句柄必须显式声明。
        for function in (
            user.SetWinEventHook, user.GetForegroundWindow, user.GetWindow, user.MonitorFromWindow,
        ):
            function.restype = wt.HANDLE
        # 每个 HWND 合并同一批通知。只有纯位置变化才可跳过普通移动。
        pending: dict[int, bool] = {}

        @ct.WINFUNCTYPE(None, wt.HANDLE, wt.DWORD, wt.HWND, wt.LONG, wt.LONG, wt.DWORD, wt.DWORD)
        def on_event(_hook, event, hwnd, object_id, child_id, _thread, _time):
            if hwnd and object_id == 0 and child_id == 0:
                pending[hwnd] = pending.get(hwnd, True) and event == _EVENT_LOCATIONCHANGE

        @ct.WINFUNCTYPE(wt.BOOL, wt.HWND, wt.LPARAM)
        def collect(hwnd, _):
            owner = wt.DWORD()
            user.GetWindowThreadProcessId(wt.HWND(hwnd), ct.byref(owner))
            if owner.value == pid:
                pending[hwnd] = False
            return True

        # WINEVENT_OUTOFCONTEXT，限定 PID。先订阅再枚举，覆盖注册前后出现的窗口。
        for event in (_EVENT_FOREGROUND, _EVENT_SHOW, _EVENT_LOCATIONCHANGE):
            hook = user.SetWinEventHook(event, event, None, on_event, pid, 0, 0)
            if not hook:
                raise ct.WinError(ct.get_last_error())
            hooks.append(hook)
        user.EnumWindows(collect, 0)
        message = wt.MSG()
        handles = (wt.HANDLE * 1)(process)
        while kernel.WaitForSingleObject(wt.HANDLE(process), 0) == _WAIT_TIMEOUT:
            batch, pending = pending, {}
            for hwnd, moved in batch.items():
                _correct_window(user, hwnd, pid, moved=moved)
            # 同时等待 DE 退出和窗口消息，空闲时无需轮询桌面。
            result = user.MsgWaitForMultipleObjects(1, handles, False, -1, _QS_ALLINPUT)
            if result == 0:  # 进程句柄已触发
                break
            if result != 1:
                raise ct.WinError(ct.get_last_error())
            while user.PeekMessageW(ct.byref(message), None, 0, 0, 1):
                user.DispatchMessageW(ct.byref(message))
    except Exception:
        _LOG.warning("无法监控 CST 小窗 (PID %s)", pid, exc_info=True)
    finally:
        for hook in hooks:
            user.UnhookWinEvent(wt.HANDLE(hook))
        kernel.CloseHandle(wt.HANDLE(process))


def watch_compact_window(pid: int) -> None:
    """仅供 Runtime 自建后台会话使用。桌面不可用时不影响仿真。"""
    if sys.platform != "win32" or pid <= 0:
        return
    try:
        kernel = ct.WinDLL("kernel32", use_last_error=True)
        kernel.OpenProcess.restype = wt.HANDLE
        # SYNCHRONIZE | PROCESS_QUERY_LIMITED_INFORMATION
        process = kernel.OpenProcess(0x00101000, False, pid)
        if not process:
            raise ct.WinError(ct.get_last_error())
        try:
            path = ct.create_unicode_buffer(32768)
            length = wt.DWORD(len(path))
            if not kernel.QueryFullProcessImageNameW(wt.HANDLE(process), 0, path, ct.byref(length)):
                raise ct.WinError(ct.get_last_error())
            if not PureWindowsPath(path.value).name.upper().startswith("CST DESIGN ENVIRONMENT"):
                kernel.CloseHandle(wt.HANDLE(process))
                return
            threading.Thread(
                target=_watch, args=(pid, kernel, process),
                name=f"cst-window-{pid}", daemon=True,
            ).start()
        except Exception:
            kernel.CloseHandle(wt.HANDLE(process))
            raise
    except Exception:
        _LOG.warning("无法启动 CST 小窗监控 (PID %s)", pid, exc_info=True)
