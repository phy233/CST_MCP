"""CST 求解器控制操作。

用法：
    from cst_runtime.lib.solver import start, is_running, stop, rebuild

    # 同步启动并等待仿真结束
    start("C:\\path\\to\\model.cst")

    # 检查是否正在运行
    running = is_running("C:\\path\\to\\model.cst")

    # 停止仿真
    stop("C:\\path\\to\\model.cst")

    # 在修改参数后重建结构
    rebuild("C:\\path\\to\\model.cst")
"""
from __future__ import annotations

import time
from typing import Any

from ..core.simulation import start_simulation as _start_simulation
from ..core.simulation import start_simulation_async as _start_simulation_async
from ..core.simulation import is_simulation_running as _is_simulation_running
from ..core.simulation import stop_simulation as _stop_simulation
from ..core.simulation import set_frequency_range as _set_frequency_range
from ..core.simulation import rebuild_structure as _rebuild_structure
from ..core.simulation import delete_results as _delete_results
from ..core.simulation import get_solver_type as _get_solver_type
from ..core.simulation import get_stimulation_port as _get_stimulation_port
from ..core.simulation import set_hardware_acceleration as _set_hardware_acceleration
from ..core.solver_diagnostics import (
    capture_solver_log_baseline as _capture_solver_log_baseline,
    load_solver_log_baseline as _load_solver_log_baseline,
    read_appended_solver_logs as _read_appended_solver_logs,
)
from ._facade import call_core
from .contracts import OperationResult, error_result, success_result


def set_frequency_range(project_path: str, fmin: float, fmax: float) -> OperationResult:
    """设置求解器的频率范围。

    Args:
        project_path: .cst 文件的绝对路径
        fmin: 最小频率 (GHz)
        fmax: 最大频率 (GHz)

    Raises:
        RuntimeError: 如果无法设置频率范围时抛出
    """
    return call_core(_set_frequency_range, project_path, fmin, fmax)


def start(project_path: str) -> OperationResult:
    """同步启动仿真，阻塞到结束，并检查 CST 返回的成功标志。

    Args:
        project_path: .cst 文件的绝对路径

    Raises:
        RuntimeError: 如果无法启动仿真时抛出
    """
    return call_core(_start_simulation, project_path)


def start_async(project_path: str) -> OperationResult:
    """异步启动仿真，发送指令后立即返回，不代表求解成功。

    Args:
        project_path: .cst 文件的绝对路径

    Raises:
        RuntimeError: 如果无法启动仿真时抛出
    """
    return call_core(_start_simulation_async, project_path)


def capture_log_baseline(project_path: str) -> OperationResult:
    """捕获求解日志基线（各文件字节大小），供 wait 后做增量错误检测。"""
    try:
        return success_result(baseline=_capture_solver_log_baseline(project_path))
    except Exception as exc:
        return error_result("solver_log_baseline_failed", str(exc), project_path=project_path)


def load_log_baseline(project_path: str) -> OperationResult:
    """读取 start-simulation-async 落盘的启动时日志基线；无 marker 返回空。"""
    try:
        baseline = _load_solver_log_baseline(project_path)
        return success_result(baseline=baseline or {})
    except Exception as exc:
        return error_result(
            "solver_log_baseline_load_failed",
            str(exc),
            project_path=project_path,
        )


def read_solver_errors(
    project_path: str,
    baseline: dict[str, int] | None = None,
    since: float | None = None,
) -> OperationResult:
    """读取本次求解新增的日志内容并提取 *** Error *** 块。"""
    try:
        return success_result(
            **_read_appended_solver_logs(
                project_path,
                baseline=baseline,
                since=since,
            )
        )
    except Exception as exc:
        return error_result("solver_log_read_failed", str(exc), project_path=project_path)


def wait(project_path: str, timeout: int = 3600, interval: int = 10) -> OperationResult:
    """轮询等待异步仿真停止，并检测等待期间新增的 CST 原始报错。

    ``running=False`` 只表示求解器已不再运行，不能像同步 ``start()`` 的
    ``run_solver=True`` 那样证明求解成功；本函数会检查等待期间新增的
    Result 日志内容，发现 *** Error *** 块时返回 solver_stopped_with_error。

    Args:
        project_path: .cst 文件的绝对路径
        timeout: 最大等待时间 (秒)，默认 3600 秒 (1小时)
        interval: 轮询状态的间隔 (秒)，默认 10 秒
    """
    started_wall = time.time()
    # 优先使用 start_simulation_async 落盘的启动时基线（跨进程可靠）；
    # 没有 marker 时回退为在本函数内现取基线。
    baseline = _load_solver_log_baseline(project_path)
    if baseline is None:
        baseline_result = capture_log_baseline(project_path)
        baseline = (
            dict(baseline_result.get("baseline", {}))
            if baseline_result.get("status") == "success"
            else {}
        )
    start_time = time.time()
    effective_interval = max(float(interval), 0.1)
    while time.time() - start_time < timeout:
        running_result = is_running(project_path)
        if running_result.get("status") == "error":
            return running_result
        if not running_result.get("running", False):
            diagnostics = read_solver_errors(
                project_path,
                baseline=baseline,
                since=started_wall,
            )
            errors = (
                list(diagnostics.get("errors", []))
                if diagnostics.get("status") == "success"
                else []
            )
            if errors:
                return error_result(
                    "solver_stopped_with_error",
                    "求解器已停止并报告错误",
                    project_path=project_path,
                    running=False,
                    cst_errors=errors,
                    cst_error_lines=diagnostics.get("error_lines", []),
                    log_files=diagnostics.get("log_files", []),
                )
            return success_result(
                project_path=project_path,
                running=False,
                completed=None,
                solver_completed="unknown",
                cst_errors=[],
            )
        time.sleep(effective_interval)
    return error_result(
        "simulation_wait_timeout",
        "等待仿真完成超时",
        project_path=project_path,
        running=True,
        timeout_seconds=timeout,
    )


def is_running(project_path: str) -> OperationResult:
    """检查仿真当前是否正在运行。

    Args:
        project_path: .cst 文件的绝对路径

    Returns:
        如果正在运行返回 True，否则返回 False
    """
    return call_core(_is_simulation_running, project_path)


def stop(project_path: str) -> OperationResult:
    """手动停止正在运行的仿真。

    Args:
        project_path: .cst 文件的绝对路径

    Raises:
        RuntimeError: 如果无法停止仿真时抛出
    """
    return call_core(_stop_simulation, project_path)


def rebuild(project_path: str, *, full_rebuild: bool = True) -> OperationResult:
    """根据最新参数重建几何结构；完整重建会删除全部结果。

    Args:
        project_path: .cst 文件的绝对路径

    Raises:
        RuntimeError: 如果重建失败时抛出
    """
    return call_core(_rebuild_structure, project_path, full_rebuild=full_rebuild)


def delete_results(project_path: str) -> OperationResult:
    """删除当前工程的所有仿真结果。

    Args:
        project_path: .cst 文件的绝对路径

    Raises:
        RuntimeError: 如果无法删除结果时抛出
    """
    return call_core(_delete_results, project_path)


def get_solver_type(project_path: str) -> OperationResult:
    """获取当前求解器的类型。

    Args:
        project_path: .cst 文件的绝对路径

    Returns:
        求解器类型的字符串 (例如 "Frequency", "Time", "Eigenmode")

    Raises:
        RuntimeError: 如果无法获取求解器类型时抛出
    """
    return call_core(_get_solver_type, project_path)


def get_stimulation_port(project_path: str) -> OperationResult:
    """只读读取时域求解器当前激励端口（``Solver.GetStimulationPort``），不新增 History 条目。

    返回值 ``stimulation_port`` 含义（依据 CST 2022 Solver Object 官方手册）：
        - ``-2``：平面波激励（``meaning="plane_wave"``）
        - ``-1``：全部端口（``meaning="all"``）
        - ``0``：选定端口列表（``meaning="selected"``）
        - ``> 0``：单个指定端口编号（``meaning="port"``，如 ``1`` 表示 Port 1）

    Args:
        project_path: .cst 文件的路径

    Returns:
        OperationResult，成功时包含 ``stimulation_port`` (int) 与 ``meaning`` (str) 字段。
    """
    return call_core(_get_stimulation_port, project_path)


def set_hardware_acceleration(project_path: str, enable: bool) -> OperationResult:
    """独立切换 ``Solver.HardwareAcceleration``，保持线程数、分布式计算和 MPI 原设置不变。

    Args:
        project_path: .cst 文件的路径
        enable: True 开启硬件加速，False 关闭硬件加速
    """
    return call_core(_set_hardware_acceleration, project_path, enable=enable)


def _abs_project_path(project_path: str) -> str:
    """将相对路径转化为绝对路径。"""
    from pathlib import Path
    return str(Path(project_path).expanduser().resolve())
