"""工程级命令与查询的跨版本适配。"""
from __future__ import annotations

from typing import Any

from ..errors import VerificationError
from .base import compatibility_metadata
from .execution import execute_immediate_vba, execute_text_query


def delete_project_results(project: Any) -> dict[str, Any]:
    """删除结果，不要求 CST 2022 提供 model3d。"""
    for candidate in (getattr(project, "model3d", None), getattr(project, "modeler", None), project):
        method = getattr(candidate, "DeleteResults", None)
        if callable(method):
            method()
            return compatibility_metadata(project, path="common", transport="python_api")
    execute_immediate_vba(project, ["DeleteResults"])
    return compatibility_metadata(project, transport="immediate_vba")


def get_project_solver_type(project: Any) -> tuple[str, dict[str, Any]]:
    """读取求解器类型，不要求 CST 2022 提供 model3d。"""
    for candidate in (getattr(project, "model3d", None), getattr(project, "modeler", None), project):
        method = getattr(candidate, "GetSolverType", None)
        if callable(method):
            return str(method()), compatibility_metadata(project, path="common", transport="python_api")
    output = execute_text_query(project, ["Print #cstRtQueryFile, CStr(GetSolverType())"])
    return (output[0].strip() if output else ""), compatibility_metadata(
        project,
        transport="immediate_vba",
    )


def get_project_stimulation_port(project: Any) -> tuple[int, dict[str, Any]]:
    """只读读取时域求解器激励端口编码（Solver.GetStimulationPort），不写入 History。"""
    model3d = getattr(project, "model3d", None)
    solver = getattr(model3d, "Solver", None) if model3d is not None else None
    method = getattr(solver, "GetStimulationPort", None)
    if callable(method):
        return int(method()), compatibility_metadata(
            project,
            path="common",
            transport="python_api",
        )
    output = execute_text_query(
        project,
        ["Print #cstRtQueryFile, CStr(Solver.GetStimulationPort)"],
    )
    raw = output[0].strip() if output else ""
    if not raw:
        raise VerificationError("Solver.GetStimulationPort 未返回激励端口编码")
    try:
        return int(raw), compatibility_metadata(project, transport="immediate_vba")
    except ValueError as exc:
        raise VerificationError(
            f"Solver.GetStimulationPort 返回了非整数结果：{raw!r}"
        ) from exc


__all__ = [
    "delete_project_results",
    "get_project_solver_type",
    "get_project_stimulation_port",
]
