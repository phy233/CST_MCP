"""CST mesh settings operations.

Usage:
    from cst_runtime.lib.mesh import settings, acceleration

    # Configure mesh settings
    settings("C:\\path\\to\\model.cst",
             steps_per_wave_near=10,
             steps_per_wave_far=5)

    # Configure solver acceleration
    acceleration("C:\\path\\to\\model.cst",
                 use_parallelization=True,
                 max_threads=16)
"""
from __future__ import annotations

from typing import Any

from ..core.modeling import define_mesh as _define_mesh
from ..core.simulation import set_solver_acceleration as _set_solver_acceleration
from ..core.simulation import set_hardware_acceleration as _set_hardware_acceleration
from ..core.simulation import set_mesh_fpbavoid_nonreg_unite as _set_mesh_fpbavoid_nonreg_unite
from ..core.simulation import set_mesh_minimum_step_number as _set_mesh_minimum_step_number
from ._facade import wrap_public
from .contracts import raise_result_error


def settings(
    project_path: str,
    steps_per_wave_near: int = 5,
    steps_per_wave_far: int = 5,
    steps_per_box_near: int = 5,
    steps_per_box_far: int = 1,
    edge_refinement_ratio: int = 2,
    edge_refinement_buffer_lines: int = 3,
    ratio_limit_geometry: int = 10,
    equilibrate_value: float = 1.5,
    use_gpu: bool = True,
    merge_thin_pec_layer_fixpoints: bool | None = None,
    anisotropic_curvature_refinement: bool | None = None,
) -> dict[str, Any]:
    """Configure global hexahedral mesh settings (PBA + Hex synchronized).

    CST 2022 版本支持与限制说明：
        - ``steps_per_wave_near`` / ``steps_per_wave_far``、
          ``steps_per_box_near`` / ``steps_per_box_far``、
          ``edge_refinement_ratio``、``edge_refinement_buffer_lines``、
          ``ratio_limit_geometry``、``equilibrate_value`` 均在 CST 2022 中
          同步写入 ``Mesh`` (PBA) 与 ``MeshSettings`` (Hex)，确保重建后一致生效。
        - ``merge_thin_pec_layer_fixpoints`` 对应 ``Mesh.MergeThinPECLayerFixpoints``
          （六面体自动固定点合并）。
        - ``anisotropic_curvature_refinement`` 对应 ``Mesh.AnisotropicCurvatureRefinement``
          （作用于通用表面/四面体网格曲率加密，不影响六面体 PBA 网格）。
        - ``use_gpu`` 对应 CST 2026+ 的 ``Mesh.SetGPUForMatrixCalculationDisabled``；
          CST 2022 无此网格接口，传入 ``use_gpu=False`` 会返回 ``unsupported_feature``，
          默认值 ``True`` 会记录在 ``compatibility.not_applied`` 中。需要切换 GPU
          硬件加速请使用 ``set_hardware_acceleration()`` 或 ``acceleration(hardware_accel=...)``。

    Args:
        project_path: Path to .cst file
        steps_per_wave_near: Steps per wavelength near model
        steps_per_wave_far: Steps per wavelength far from model
        steps_per_box_near: Minimum steps per box near model
        steps_per_box_far: Minimum steps per box far from model
        edge_refinement_ratio: PEC edge refinement ratio (>= 1; 1 disables edge refinement)
        edge_refinement_buffer_lines: Edge refinement buffer lines (>= 0)
        ratio_limit_geometry: Geometry ratio limit (> 0)
        equilibrate_value: Equilibrate ratio (>= 1.0)
        use_gpu: CST 2026+ matrix GPU flag (rejected when False on CST 2022)
        merge_thin_pec_layer_fixpoints: Optional flag to merge fixpoints on thin PEC layers
        anisotropic_curvature_refinement: Optional flag for anisotropic curvature refinement (general surface/tet)

    Raises:
        RuntimeError: If mesh settings cannot be configured
    """
    result = _define_mesh(
        project_path,
        steps_per_wave_near=steps_per_wave_near,
        steps_per_wave_far=steps_per_wave_far,
        steps_per_box_near=steps_per_box_near,
        steps_per_box_far=steps_per_box_far,
        edge_refinement_ratio=edge_refinement_ratio,
        edge_refinement_buffer_lines=edge_refinement_buffer_lines,
        ratio_limit_geometry=ratio_limit_geometry,
        equilibrate_value=equilibrate_value,
        use_gpu=use_gpu,
        merge_thin_pec_layer_fixpoints=merge_thin_pec_layer_fixpoints,
        anisotropic_curvature_refinement=anisotropic_curvature_refinement,
    )
    if result.get("status") == "error":
        raise_result_error(result, "Failed to configure mesh settings")
    return result


def acceleration(
    project_path: str,
    use_parallelization: bool | None = None,
    max_threads: int | None = None,
    max_cpu_devices: int | None = None,
    use_distributed: bool | None = None,
    max_distributed_ports: int | None = None,
    hardware_accel: bool | None = None,
    max_gpus: int | None = None,
    *,
    remote_calc: bool | None = None,
    distribute_matrix: bool | None = None,
    mpi_parallel: bool | None = None,
    auto_mpi: bool | None = None,
) -> dict[str, Any]:
    """Configure solver acceleration settings (partial update; omitted fields stay unchanged).

    仅写入显式传入的字段，未传入字段不会覆盖工程现有的线程数、分布式计算或 MPI 设置。
    如果只需独立切换 GPU 硬件加速，也可直接调用 ``set_hardware_acceleration(project_path, enable)``。

    Args:
        project_path: Path to .cst file
        use_parallelization: CST 2026+ parallelization flag (not applied in CST 2022)
        max_threads: Maximum number of solver threads
        max_cpu_devices: CST 2026+ maximum CPU devices
        use_distributed: Whether to enable distributed computing
        max_distributed_ports: CST 2026+ maximum distributed computing ports
        hardware_accel: Whether to enable GPU hardware acceleration
        max_gpus: CST 2026+ maximum GPUs
        remote_calc: CST 2026+ remote calculation flag
        distribute_matrix: Whether to distribute matrix calculation
        mpi_parallel: Whether to enable MPI parallelization
        auto_mpi: CST 2026+ automatic MPI flag

    Raises:
        RuntimeError: If acceleration cannot be configured
    """
    result = _set_solver_acceleration(
        project_path,
        use_parallelization=use_parallelization,
        max_threads=max_threads,
        max_cpu_devices=max_cpu_devices,
        remote_calc=remote_calc,
        use_distributed=use_distributed,
        max_distributed_ports=max_distributed_ports,
        distribute_matrix=distribute_matrix,
        mpi_parallel=mpi_parallel,
        auto_mpi=auto_mpi,
        hardware_accel=hardware_accel,
        max_gpus=max_gpus,
    )
    if result.get("status") == "error":
        raise_result_error(result, "Failed to configure acceleration")
    return result


def set_hardware_acceleration(project_path: str, enable: bool) -> dict[str, Any]:
    """独立切换 Solver.HardwareAcceleration，不改动线程数、分布式计算和 MPI 配置。

    Args:
        project_path: Path to .cst file
        enable: True to enable hardware acceleration, False to disable

    Raises:
        RuntimeError: If hardware acceleration cannot be configured
    """
    result = _set_hardware_acceleration(project_path, enable=enable)
    if result.get("status") == "error":
        raise_result_error(result, "Failed to set hardware acceleration")
    return result


def set_fpbavoid_nonreg_unite(project_path: str, enable: bool = True) -> None:
    """Set FPBA avoid non-reg unite option.

    Args:
        project_path: Path to .cst file
        enable: Whether to enable

    Raises:
        RuntimeError: If option cannot be set
    """
    result = _set_mesh_fpbavoid_nonreg_unite(project_path, enable)
    if result.get("status") == "error":
        raise_result_error(result, "Failed to set FPBA option")


def set_minimum_step_number(project_path: str, num_steps: int = 5) -> None:
    """Set minimum step number.

    Args:
        project_path: Path to .cst file
        num_steps: Minimum number of steps

    Raises:
        RuntimeError: If option cannot be set
    """
    result = _set_mesh_minimum_step_number(project_path, num_steps)
    if result.get("status") == "error":
        raise_result_error(result, "Failed to set minimum step number")


settings = wrap_public(settings)
acceleration = wrap_public(acceleration)
set_hardware_acceleration = wrap_public(set_hardware_acceleration)
set_fpbavoid_nonreg_unite = wrap_public(set_fpbavoid_nonreg_unite)
set_minimum_step_number = wrap_public(set_minimum_step_number)
