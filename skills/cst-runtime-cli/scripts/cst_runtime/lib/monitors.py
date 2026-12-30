"""CST monitor management operations.

Usage:
    from cst_runtime.lib.monitors import define_farfield, set_efield, set_probe, delete_monitor

    # Set farfield monitor
    define_farfield("C:\\path\\to\\model.cst", "ff", [8, 10, 12])

    # Set E-field monitor
    set_efield("C:\\path\\to\\model.cst",
               start_freq=10, end_freq=10, step=1)

    # Set a probe
    set_probe("C:\\path\\to\\model.cst",
              field_type="E",
              position=(0, 0, 5))

    # Delete monitor
    delete_monitor("C:\\path\\to\\model.cst", "farfield (f=10)")
"""
from __future__ import annotations

from typing import Any

from ..core.modeling import define_farfield_monitor as _define_farfield_monitor
from ..core.modeling import set_efield_monitor as _set_efield_monitor
from ..core.modeling import set_field_monitor as _set_field_monitor
from ..core.modeling import set_probe as _set_probe
from ..core.modeling import delete_probe_by_id as _delete_probe_by_id
from ..core.modeling import delete_monitor as _delete_monitor
from ._facade import wrap_public
from .contracts import raise_result_error


def define_farfield(
    project_path: str,
    name: str,
    frequencies: list[float],
    subvolume: tuple[float, float, float, float, float, float] | None = None,
    enable_nearfield: bool = True,
) -> None:
    """为每个频率创建独立远场监视器；VBA 提交且未报错即视为已实施。

    Args:
        project_path: Path to .cst file
        name: 单频监视器的基础名称
        frequencies: 一个或多个监视频率
        subvolume: Optional (xmin, xmax, ymin, ymax, zmin, zmax) subvolume
        enable_nearfield: Whether to enable nearfield calculation

    Raises:
        RuntimeError: If monitor cannot be set
    """
    result = _define_farfield_monitor(
        project_path,
        name=name,
        frequencies=frequencies,
        subvolume=list(subvolume) if subvolume else None,
        enable_nearfield=enable_nearfield,
    )
    if result.get("status") == "error":
        raise_result_error(result, "Failed to set farfield monitor")


def set_efield(
    project_path: str,
    start_freq: float,
    end_freq: float,
    step: float = 1,
    dimension: str = "Volume",
    subvolume: tuple[float, float, float, float, float, float] | None = None,
    name: str | None = None,
) -> dict[str, Any]:
    """Set E-field monitor.

    CST 2022 的 E-field 监视器只支持单频，因此该版本下
    ``start_freq`` 与 ``end_freq`` 必须相同。显式传入 ``subvolume`` 时
    启用子体积并按 ``(xmin, xmax, ymin, ymax, zmin, zmax)`` 写入；省略时
    保持全域监视。

    Args:
        project_path: Path to .cst file
        start_freq: Start frequency in GHz
        end_freq: End frequency in GHz
        step: Frequency step in GHz
        dimension: Dimension type ("Volume", "Plane", etc.)
        subvolume: Optional (xmin, xmax, ymin, ymax, zmin, zmax) subvolume
        name: Optional monitor name; auto-generated when omitted

    Raises:
        RuntimeError: If monitor cannot be set
    """
    kwargs: dict[str, Any] = {
        "start_freq": start_freq,
        "end_freq": end_freq,
        "step": step,
        "dimension": dimension,
    }
    if subvolume is not None:
        kwargs["subvolume"] = subvolume
    if name is not None:
        kwargs["name"] = name
    result = _set_efield_monitor(project_path, **kwargs)
    if result.get("status") == "error":
        raise_result_error(result, "Failed to set E-field monitor")
    return result


def set_field(
    project_path: str,
    field_type: str,
    start_freq: str,
    end_freq: str,
    num_samples: str,
) -> None:
    """Set generic field monitor.

    Args:
        project_path: Path to .cst file
        field_type: 场类型，只允许 "E" 或 "H"
        start_freq: 起始频率；CST 2022 将其作为单一监视频率
        end_freq: 结束频率；CST 2022 要求它与 ``start_freq`` 相同
        num_samples: 样本数；CST 2022 要求为 1

    Raises:
        RuntimeError: If monitor cannot be set
    """
    result = _set_field_monitor(project_path, field_type, start_freq, end_freq, num_samples)
    if result.get("status") == "error":
        raise_result_error(result, "Failed to set field monitor")


def set_probe(
    project_path: str,
    field_type: str,
    position: tuple[float, float, float],
) -> None:
    """Set a probe.

    Args:
        project_path: Path to .cst file
        field_type: 场类型，只允许 "E" 或 "H"
        position: (x, y, z) probe position

    Raises:
        RuntimeError: If probe cannot be set
    """
    result = _set_probe(
        project_path, field_type,
        str(position[0]), str(position[1]), str(position[2])
    )
    if result.get("status") == "error":
        raise_result_error(result, "Failed to set probe")


def delete_probe(project_path: str, probe_id: str) -> None:
    """Delete a probe.

    Args:
        project_path: Path to .cst file
        probe_id: Probe ID to delete

    Raises:
        RuntimeError: If probe cannot be deleted
    """
    result = _delete_probe_by_id(project_path, probe_id)
    if result.get("status") == "error":
        raise_result_error(result, "Failed to delete probe")


def delete_monitor(project_path: str, monitor_name: str) -> None:
    """Delete a monitor.

    Args:
        project_path: Path to .cst file
        monitor_name: Monitor name to delete

    Raises:
        RuntimeError: If monitor cannot be deleted
    """
    result = _delete_monitor(project_path, monitor_name)
    if result.get("status") == "error":
        raise_result_error(result, "Failed to delete monitor")


for _public_name in (
    "define_farfield", "set_efield", "set_field", "set_probe",
    "delete_probe", "delete_monitor",
):
    globals()[_public_name] = wrap_public(globals()[_public_name])
