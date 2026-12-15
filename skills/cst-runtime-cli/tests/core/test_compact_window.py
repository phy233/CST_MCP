"""静默小窗策略的离线测试，不连接 CST 或操作本机桌面。"""
from __future__ import annotations

from types import SimpleNamespace
from unittest.mock import Mock

import pytest

from cst_runtime.core import session
from cst_runtime.core.compatibility import window


def test_compact_create_enables_quiet_before_showing_once(monkeypatch, tmp_path):
    events = []
    project = SimpleNamespace(save=lambda path: None)
    de = SimpleNamespace(
        pid=42, new_mws=lambda: project,
        set_quiet_mode=lambda enabled: events.append(("quiet", enabled)),
    )
    monkeypatch.setenv("CST_LAUNCH_MODE", "compact")
    monkeypatch.setattr(session, "_OPENED_PROJECTS", {})
    monkeypatch.setattr(session, "_OPENED_DESIGN_ENVIRONMENTS", {})
    monkeypatch.setattr(session, "running_design_environment_pids", lambda: [41])
    monkeypatch.setattr(session, "create_design_environment", lambda mode: de)
    monkeypatch.setattr(session, "watch_compact_window", lambda pid: events.append(("watch", pid)))
    monkeypatch.setattr(session, "inspect", lambda path: {})
    path = tmp_path / "new.cst"
    assert session.create_blank_project(str(path))["launch_mode"] == "compact"
    path.touch()
    assert session.open_project(str(path))["attachment_source"] == "runtime_cache"
    assert events == [("quiet", True), ("watch", 42)]


@pytest.mark.parametrize("pid, mode", [(41, "compact"), (None, "compact"), (42, "gui")])
def test_no_window_management_for_existing_unknown_or_gui(monkeypatch, pid, mode):
    watch = Mock()
    monkeypatch.setattr(session, "watch_compact_window", watch)
    de = SimpleNamespace(pid=pid, set_quiet_mode=Mock())
    session._configure_owned_environment(de, mode, {41})
    watch.assert_not_called()
    if mode == "gui":
        de.set_quiet_mode.assert_not_called()


@pytest.fixture
def desktop():
    user = Mock()
    user.GetWindowThreadProcessId.side_effect = lambda hwnd, ptr: setattr(ptr._obj, "value", 42)
    user.GetWindowLongW.side_effect = lambda hwnd, index: 0x10000 if index == -16 else 0
    user.IsWindowVisible.return_value = True
    user.IsIconic.return_value = True
    user.IsZoomed.return_value = False
    user.GetWindow.return_value = None
    user.GetForegroundWindow.return_value = 77
    user.MonitorFromWindow.return_value = 10

    def info(monitor, ptr):
        work = ptr._obj.rcWork
        # 左侧大屏，顶部任务栏占用 60 像素。
        work.left, work.top, work.right, work.bottom = -3840, 60, 0, 2160
        return True

    user.GetMonitorInfoW.side_effect = info
    return user


def test_minimized_start_shows_without_activation_on_original_monitor(desktop):
    window._correct_window(desktop, 99, 42, moved=False)
    assert desktop.ShowWindowAsync.call_args.args[1] == 4  # SW_SHOWNOACTIVATE
    hwnd, after, x, y, width, height, flags = desktop.SetWindowPos.call_args.args
    assert (hwnd.value, after.value) == (99, 77)
    assert (x, y, width, height) == (-1920, 1110, 1920, 1050)
    assert flags & 0x10  # SWP_NOACTIVATE
    desktop.SetForegroundWindow.assert_not_called()


def test_repeated_foreground_and_maximize_events_do_not_loop(desktop):
    desktop.IsIconic.return_value = False
    desktop.GetForegroundWindow.return_value = 99
    for _ in range(2):
        window._correct_window(desktop, 99, 42, moved=False)
    assert [call.args[1] for call in desktop.ShowWindowAsync.call_args_list] == [6, 4, 6, 4]
    assert desktop.SetWindowPos.call_args.args[1].value == 1  # HWND_BOTTOM
    desktop.GetForegroundWindow.return_value = 77
    desktop.IsZoomed.return_value = True
    window._correct_window(desktop, 99, 42, moved=True)
    desktop.IsZoomed.return_value = False
    window._correct_window(desktop, 99, 42, moved=True)
    assert desktop.SetWindowPos.call_count == 3


@pytest.mark.parametrize("case", ["other_pid", "hidden", "owned", "tool", "dialog", "child"])
def test_excludes_other_windows(desktop, case):
    if case == "hidden":
        desktop.IsWindowVisible.return_value = False
    elif case == "owned":
        desktop.GetWindow.return_value = 123
    elif case == "tool":
        desktop.GetWindowLongW.side_effect = lambda h, index: 0x10000 if index == -16 else 0x80
    elif case == "dialog":
        def dialog(hwnd, buffer, size):
            buffer.value = "#32770"
            return 6
        desktop.GetClassNameW.side_effect = dialog
    elif case == "child":
        desktop.GetWindowLongW.side_effect = lambda h, index: 0x40010000 if index == -16 else 0
    window._correct_window(desktop, 99, 41 if case == "other_pid" else 42, moved=False)
    desktop.ShowWindowAsync.assert_not_called()
    desktop.SetWindowPos.assert_not_called()


def test_monitor_handles_initial_and_later_windows_then_releases_hooks(monkeypatch, desktop):
    """在无桌面环境模拟 WinEvent 通知，验证进程过滤及退出时的资源释放。"""
    import ctypes

    kernel = Mock()
    kernel.WaitForSingleObject.return_value = 258
    hooks = {}

    def install(event, end, module, callback, pid, thread, flags):
        assert event == end and pid == 42 and flags == 0
        hooks[event] = callback
        return event

    def deliver(*args):
        hooks[3](3, 3, 99, 0, 0, 0, 0)
        hooks[0x800B](0x800B, 0x800B, 99, 0, 0, 0, 0)
        hooks[0x8002](0x8002, 0x8002, 100, 0, 1, 0, 0)
        return False

    monkeypatch.setattr(ctypes, "WinDLL", lambda *args, **kwargs: desktop, raising=False)
    monkeypatch.setattr(ctypes, "WINFUNCTYPE", ctypes.CFUNCTYPE, raising=False)
    desktop.SetWinEventHook.side_effect = install
    desktop.EnumWindows.side_effect = lambda callback, data: callback(99, data)
    desktop.MsgWaitForMultipleObjects.side_effect = [1, 0]
    desktop.PeekMessageW.side_effect = deliver
    window._watch(42, kernel, 123)
    assert [call.args[0].value for call in desktop.SetWindowPos.call_args_list] == [99, 99]
    assert {call.args[0].value for call in desktop.UnhookWinEvent.call_args_list} == {3, 0x8002, 0x800B}
    assert kernel.CloseHandle.call_args.args[0].value == 123


@pytest.mark.parametrize("image, accepted", [("CST DESIGN ENVIRONMENT_AMD64.exe", True), ("other.exe", False)])
def test_monitor_checks_process_image_and_handle_ownership(monkeypatch, image, accepted):
    kernel = Mock()
    kernel.OpenProcess.return_value = 123

    def query(handle, flags, path, length):
        path.value = "C:\\Programs\\" + image
        return True

    kernel.QueryFullProcessImageNameW.side_effect = query
    thread = Mock()
    monkeypatch.setattr(window, "sys", SimpleNamespace(platform="win32"))
    monkeypatch.setattr(window.ct, "WinDLL", lambda *a, **kw: kernel, raising=False)
    monkeypatch.setattr(window, "threading", SimpleNamespace(Thread=thread))
    window.watch_compact_window(42)
    if accepted:
        thread.return_value.start.assert_called_once()
        assert thread.call_args.kwargs["args"] == (42, kernel, 123)
        kernel.CloseHandle.assert_not_called()
    else:
        thread.assert_not_called()
        assert kernel.CloseHandle.call_args.args[0].value == 123
