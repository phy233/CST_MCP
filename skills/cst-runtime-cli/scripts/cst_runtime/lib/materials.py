"""CST material management.

Usage:
    from cst_runtime.lib.materials import define, define_from_mtd, list_materials

    # Define a material
    define("C:\\path\\to\\model.cst",
           name="FR4",
           epsilon=4.3,
           mue=1.0,
           tan_d=0.02)

    # Load material from .mtd file
    define_from_mtd("C:\\path\\to\\model.cst",
                    "Copper (pure)")

    # List available materials
    materials = list_materials("C:\\path\\to\\model.cst")
"""
from __future__ import annotations

from typing import Any, Mapping, Sequence

from ..core.compatibility.materials import material_vba as _material_vba
from ..core.errors import CSTRuntimeError
from ..core.modeling import define_material_from_mtd as _define_material_from_mtd
from ..core.modeling import change_material as _change_material
from ..core.modeling import add_to_history as _add_to_history
from ..core.project import list_materials as _list_materials
from ._facade import call_core
from .contracts import OperationResult, as_result, success_result


def define(
    project_path: str,
    name: str,
    epsilon: float = 1.0,
    mue: float = 1.0,
    tan_d: float = 0.0,
    tan_d_freq: float = 0.0,
    transparency: float = 0.0,
    *,
    tan_d_given: bool | None = None,
    tan_d_model: str | None = None,
    const_tan_d_strategy_eps: str | None = None,
    const_tan_d_model_order_eps: int | None = None,
    djordjevic_sarkar_upper_freq_eps: float | None = None,
    sigma: float | None = None,
    material_units: Mapping[str, str] | None = None,
    frq_type: str | None = None,
    material_type: str | None = None,
    folder: str | None = None,
    colour: Sequence[float] | None = None,
    wireframe: bool | None = None,
    reflection: bool | None = None,
    allow_outline: bool | None = None,
    transparent_outline: bool | None = None,
) -> OperationResult:
    """Create a material with inline dielectric, broadband loss, unit, and display properties.

    保留原有位置/关键字签名兼容。新增宽带损耗拟合、电导率、材料单位、适用频率范围
    与显示属性均为可选关键字参数，未传入时不改变原有调用行为。

    Args:
        project_path: Path to .cst file
        name: Material name
        epsilon: Relative permittivity
        mue: Relative permeability (emits ``.Mu``)
        tan_d: Dielectric loss tangent
        tan_d_freq: Reference frequency for loss tangent (in material/project frequency unit)
        transparency: Transparency (0 opaque to 100 transparent)
        tan_d_given: Explicit ``.TanDGiven`` override; when omitted, defaults to True unless
            only a positive ``sigma`` is provided without tan(delta) settings
        tan_d_model: Loss tangent model (``"ConstSigma"`` or ``"ConstTanD"``)
        const_tan_d_strategy_eps: Wideband ConstTanD fitting strategy
            (``"AutomaticOrder"``, ``"UserDefinedOrder"``, or ``"DjordjevicSarkar"``)
        const_tan_d_model_order_eps: Pole order (>= 1) for ``ConstTanDModelOrderEps``
        djordjevic_sarkar_upper_freq_eps: Upper corner frequency for ``DjordjevicSarkar``
        sigma: Electric conductivity in S/m (``.Sigma``)
        material_units: Optional unit mapping for ``.MaterialUnit`` with keys in
            ``{"Frequency", "Geometry", "Time", "Temperature"}``
        frq_type: Applicable frequency range (``"all"``, ``"hf"``, or ``"static"``)
        material_type: Material type (e.g. ``"Normal"``, ``"PEC"``, ``"Lossy Metal"``)
        folder: Optional material folder name
        colour: Optional (r, g, b) colour tuple with values in [0, 1]
        wireframe: Optional wireframe display toggle
        reflection: Optional reflective surface display toggle
        allow_outline: Optional outline drawing toggle (``.Allowoutline``)
        transparent_outline: Optional outline drawing when transparent (``.Transparentoutline``)
    """
    try:
        generated = _material_vba(
            name=name,
            epsilon=epsilon,
            mue=mue,
            tan_d=tan_d,
            tan_d_freq=tan_d_freq,
            transparency=transparency,
            tan_d_given=tan_d_given,
            tan_d_model=tan_d_model,
            const_tan_d_strategy_eps=const_tan_d_strategy_eps,
            const_tan_d_model_order_eps=const_tan_d_model_order_eps,
            djordjevic_sarkar_upper_freq_eps=djordjevic_sarkar_upper_freq_eps,
            sigma=sigma,
            material_units=material_units,
            frq_type=frq_type,
            material_type=material_type,
            folder=folder,
            colour=colour,
            wireframe=wireframe,
            reflection=reflection,
            allow_outline=allow_outline,
            transparent_outline=transparent_outline,
        )
    except CSTRuntimeError as exc:
        return as_result(exc.to_response(project_path=_abs_project_path(project_path)))
    vba = "\n".join(generated.lines)
    return call_core(_add_to_history, project_path, vba, f"Define Material: {name}")


def define_from_mtd(project_path: str, material_name: str) -> OperationResult:
    """Load material from .mtd file.

    Args:
        project_path: Path to .cst file
        material_name: Material name (without .mtd extension)

    Raises:
        RuntimeError: If material cannot be loaded
    """
    return call_core(_define_material_from_mtd, project_path, material_name)


def list_materials(project_path: str) -> OperationResult:
    """List available materials.

    Args:
        project_path: Path to .cst file

    Returns:
        List of material names
    """
    return call_core(_list_materials, project_path)


def exists(project_path: str, name: str) -> OperationResult:
    """Check if material exists.

    Args:
        project_path: Path to .cst file
        name: Material name

    Returns:
        True if material exists
    """
    # NOTE: CST 2026 feature - Material.Exists() may not be available in CST 2022
    # Fallback: check if material is in the list
    result = list_materials(project_path)
    if result.get("status") == "error":
        return result
    return success_result(
        project_path=project_path,
        material=name,
        exists=name in result.get("items", []),
    )


def set_material(project_path: str, entity: str, material: str) -> OperationResult:
    """Modify entity material.

    Args:
        project_path: Path to .cst file
        entity: Entity name (component:name)
        material: Material name

    Raises:
        RuntimeError: If material cannot be set
    """
    return call_core(_change_material, project_path, entity, material)


def _abs_project_path(project_path: str) -> str:
    """Normalize project path to absolute path."""
    from pathlib import Path
    return str(Path(project_path).expanduser().resolve())
