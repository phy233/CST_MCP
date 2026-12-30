from __future__ import annotations

import math
from typing import Any, Mapping, Sequence

from ..errors import ValidationError
from .base import CompatibilityProfile, detect_compatibility_profile
from .execution import execute_text_query, vba_string
from .modeling import CompatibleVBA


_TAN_D_MODELS = {
    "constsigma": "ConstSigma",
    "consttand": "ConstTanD",
}

_CONST_TAN_D_STRATEGIES = {
    "automaticorder": "AutomaticOrder",
    "userdefinedorder": "UserDefinedOrder",
    "djordjevicsarkar": "DjordjevicSarkar",
}

_FRQ_TYPES = {
    "all": "all",
    "hf": "hf",
    "static": "static",
}

_MATERIAL_TYPES = {
    "pec": "PEC",
    "normal": "Normal",
    "anisotropic": "Anisotropic",
    "lossy metal": "Lossy Metal",
    "corrugated wall": "Corrugated wall",
    "ohmic sheet": "Ohmic sheet",
    "tensor formula": "Tensor formula",
    "nonlinear": "Nonlinear",
}

_MATERIAL_UNIT_ORDER = ("Frequency", "Geometry", "Time", "Temperature")

_MATERIAL_UNIT_KEY_ALIASES = {
    "frequency": "Frequency",
    "geometry": "Geometry",
    "length": "Geometry",
    "time": "Time",
    "temperature": "Temperature",
}

_MATERIAL_UNIT_VALUES: dict[str, dict[str, str]] = {
    "Frequency": {
        "hz": "Hz",
        "khz": "KHz",
        "mhz": "MHz",
        "ghz": "GHz",
        "thz": "THz",
        "phz": "PHz",
    },
    "Geometry": {
        "m": "m",
        "cm": "cm",
        "mm": "mm",
        "um": "um",
        "nm": "nm",
        "ft": "ft",
        "mil": "mil",
        "in": "in",
    },
    "Time": {
        "fs": "fs",
        "ps": "ps",
        "ns": "ns",
        "us": "us",
        "ms": "ms",
        "s": "s",
    },
    "Temperature": {
        "kelvin": "Kelvin",
        "k": "Kelvin",
        "celsius": "Celsius",
        "degc": "Celsius",
        "fahrenheit": "Fahrenheit",
        "degf": "Fahrenheit",
    },
}


def _bool(value: bool) -> str:
    return "True" if value else "False"


def _require_number(
    value: Any,
    name: str,
    *,
    minimum: float | None = None,
    maximum: float | None = None,
) -> int | float:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ValidationError(f"{name} 必须是有限数值")
    numeric = float(value)
    if not math.isfinite(numeric):
        raise ValidationError(f"{name} 必须是有限数值")
    if minimum is not None and numeric < minimum:
        raise ValidationError(f"{name} 不能小于 {minimum}")
    if maximum is not None and numeric > maximum:
        raise ValidationError(f"{name} 不能大于 {maximum}")
    return value


def _require_optional_bool(value: Any, name: str) -> bool | None:
    if value is None:
        return None
    if not isinstance(value, bool):
        raise ValidationError(f"{name} 必须是布尔值")
    return value


def _normalize_enum(value: Any, name: str, allowed: Mapping[str, str]) -> str:
    if not isinstance(value, str):
        raise ValidationError(f"{name} 必须是字符串枚举值")
    normalized = allowed.get(value.strip().casefold())
    if normalized is None:
        valid = ", ".join(allowed.values())
        raise ValidationError(f"{name} 仅允许：{valid}")
    return normalized


def _normalize_material_units(units: Mapping[str, str]) -> list[tuple[str, str]]:
    if not isinstance(units, Mapping):
        raise ValidationError("material_units 必须是字典，例如 {'Frequency': 'GHz', 'Geometry': 'mm'}")
    resolved: dict[str, str] = {}
    for raw_key, raw_unit in units.items():
        if not isinstance(raw_key, str) or not isinstance(raw_unit, str):
            raise ValidationError("material_units 的键和值都必须是字符串")
        canonical_key = _MATERIAL_UNIT_KEY_ALIASES.get(raw_key.strip().casefold())
        if canonical_key is None:
            raise ValidationError(
                "material_units 的键仅允许 Frequency、Geometry、Time、Temperature"
            )
        allowed_units = _MATERIAL_UNIT_VALUES[canonical_key]
        canonical_unit = allowed_units.get(raw_unit.strip().casefold())
        if canonical_unit is None:
            valid = ", ".join(dict.fromkeys(allowed_units.values()))
            raise ValidationError(
                f"material_units[{canonical_key!r}] 仅允许：{valid}"
            )
        if canonical_key in resolved and resolved[canonical_key] != canonical_unit:
            raise ValidationError(f"material_units 对 {canonical_key} 指定了冲突的单位")
        resolved[canonical_key] = canonical_unit
    return [(key, resolved[key]) for key in _MATERIAL_UNIT_ORDER if key in resolved]


def _normalize_colour(colour: Sequence[Any]) -> tuple[int | float, int | float, int | float]:
    if isinstance(colour, (str, bytes)) or len(colour) != 3:
        raise ValidationError("colour 必须是包含 3 个 [0, 1] 数值的 (r, g, b) 序列")
    rgb = tuple(
        _require_number(channel, f"colour[{index}]", minimum=0.0, maximum=1.0)
        for index, channel in enumerate(colour)
    )
    return rgb[0], rgb[1], rgb[2]


def material_vba(
    *,
    name: str,
    epsilon: float = 1.0,
    mue: float = 1.0,
    tan_d: float = 0.0,
    tan_d_freq: float = 0.0,
    transparency: float = 0.0,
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
    profile: CompatibilityProfile | None = None,
) -> CompatibleVBA:
    """生成 CST Material VBA 定义块，兼容 CST 2022/2026。"""
    normalized_name = str(name).strip() if isinstance(name, str) else ""
    if not normalized_name:
        raise ValidationError("材料名称 name 不能为空")

    epsilon = _require_number(epsilon, "epsilon")
    mue = _require_number(mue, "mue")
    tan_d = _require_number(tan_d, "tan_d", minimum=0.0)
    tan_d_freq = _require_number(tan_d_freq, "tan_d_freq", minimum=0.0)
    transparency = _require_number(transparency, "transparency", minimum=0.0, maximum=100.0)
    explicit_tan_d_given = _require_optional_bool(tan_d_given, "tan_d_given")
    normalized_sigma = (
        _require_number(sigma, "sigma", minimum=0.0) if sigma is not None else None
    )
    normalized_tan_d_model = (
        _normalize_enum(tan_d_model, "tan_d_model", _TAN_D_MODELS)
        if tan_d_model is not None
        else None
    )
    normalized_strategy = (
        _normalize_enum(
            const_tan_d_strategy_eps,
            "const_tan_d_strategy_eps",
            _CONST_TAN_D_STRATEGIES,
        )
        if const_tan_d_strategy_eps is not None
        else None
    )
    normalized_order: int | None = None
    if const_tan_d_model_order_eps is not None:
        if isinstance(const_tan_d_model_order_eps, bool) or not isinstance(
            const_tan_d_model_order_eps, int
        ):
            raise ValidationError("const_tan_d_model_order_eps 必须是正整数")
        if const_tan_d_model_order_eps < 1:
            raise ValidationError("const_tan_d_model_order_eps 必须大于等于 1")
        normalized_order = const_tan_d_model_order_eps
    normalized_ds_upper = (
        _require_number(
            djordjevic_sarkar_upper_freq_eps,
            "djordjevic_sarkar_upper_freq_eps",
            minimum=0.0,
        )
        if djordjevic_sarkar_upper_freq_eps is not None
        else None
    )
    normalized_units = (
        _normalize_material_units(material_units) if material_units is not None else []
    )
    normalized_frq_type = (
        _normalize_enum(frq_type, "frq_type", _FRQ_TYPES)
        if frq_type is not None
        else None
    )
    normalized_type = (
        _normalize_enum(material_type, "material_type", _MATERIAL_TYPES)
        if material_type is not None
        else None
    )
    normalized_folder: str | None = None
    if folder is not None:
        if not isinstance(folder, str):
            raise ValidationError("folder 必须是字符串")
        normalized_folder = folder.strip()
    normalized_colour = _normalize_colour(colour) if colour is not None else None
    normalized_wireframe = _require_optional_bool(wireframe, "wireframe")
    normalized_reflection = _require_optional_bool(reflection, "reflection")
    normalized_allow_outline = _require_optional_bool(allow_outline, "allow_outline")
    normalized_transparent_outline = _require_optional_bool(
        transparent_outline,
        "transparent_outline",
    )

    has_tan_d_loss_options = any(
        value is not None
        for value in (
            normalized_tan_d_model,
            normalized_strategy,
            normalized_order,
            normalized_ds_upper,
        )
    )
    if explicit_tan_d_given is not None:
        effective_tan_d_given = explicit_tan_d_given
    elif normalized_sigma is not None and float(normalized_sigma) > 0.0:
        if float(tan_d) > 0.0 or float(tan_d_freq) > 0.0 or has_tan_d_loss_options:
            raise ValidationError(
                "同时指定了非零电导率 sigma 与损耗角正切参数；"
                "CST 在 TanDGiven=True 时会忽略 Sigma，请显式指定 tan_d_given 或仅提供其中一种损耗模型"
            )
        effective_tan_d_given = False
    else:
        effective_tan_d_given = True

    if not effective_tan_d_given and has_tan_d_loss_options:
        raise ValidationError(
            "tan_d_given=False 时不适用 TanDModel / SetConstTanDStrategyEps / "
            "ConstTanDModelOrderEps / DjordjevicSarkarUpperFreqEps"
        )

    has_const_tan_d_options = any(
        value is not None
        for value in (normalized_strategy, normalized_order, normalized_ds_upper)
    )
    if normalized_tan_d_model == "ConstSigma" and has_const_tan_d_options:
        raise ValidationError(
            'TanDModel="ConstSigma" 时不适用 SetConstTanDStrategyEps / '
            "ConstTanDModelOrderEps / DjordjevicSarkarUpperFreqEps"
        )
    if (
        normalized_ds_upper is not None
        and normalized_strategy is not None
        and normalized_strategy != "DjordjevicSarkar"
    ):
        raise ValidationError(
            'djordjevic_sarkar_upper_freq_eps 仅适用于 const_tan_d_strategy_eps="DjordjevicSarkar"'
        )

    effective_tan_d_model = normalized_tan_d_model
    if effective_tan_d_model is None and has_const_tan_d_options:
        effective_tan_d_model = "ConstTanD"

    lines = [
        "With Material",
        "    .Reset",
        f'    .Name "{vba_string(normalized_name)}"',
    ]
    if normalized_folder is not None:
        lines.append(f'    .Folder "{vba_string(normalized_folder)}"')
    if normalized_frq_type is not None:
        lines.append(f'    .FrqType "{normalized_frq_type}"')
    if normalized_type is not None:
        lines.append(f'    .Type "{normalized_type}"')
    for unit_key, unit_value in normalized_units:
        lines.append(f'    .MaterialUnit "{unit_key}", "{unit_value}"')
    lines.extend(
        [
            f"    .Epsilon {epsilon}",
            f"    .Mu {mue}",
        ]
    )
    if normalized_sigma is not None:
        lines.append(f"    .Sigma {normalized_sigma}")
    lines.extend(
        [
            f"    .TanD {tan_d}",
            f"    .TanDFreq {tan_d_freq}",
            f'    .TanDGiven "{_bool(effective_tan_d_given)}"',
        ]
    )
    if effective_tan_d_model is not None:
        lines.append(f'    .TanDModel "{effective_tan_d_model}"')
    if normalized_strategy is not None:
        lines.append(f'    .SetConstTanDStrategyEps "{normalized_strategy}"')
    if normalized_order is not None:
        lines.append(f'    .ConstTanDModelOrderEps "{normalized_order}"')
    if normalized_ds_upper is not None:
        lines.append(f'    .DjordjevicSarkarUpperFreqEps "{normalized_ds_upper}"')
    if normalized_colour is not None:
        lines.append(
            f'    .Colour "{normalized_colour[0]}", "{normalized_colour[1]}", "{normalized_colour[2]}"'
        )
    if normalized_wireframe is not None:
        lines.append(f'    .Wireframe "{_bool(normalized_wireframe)}"')
    if normalized_reflection is not None:
        lines.append(f'    .Reflection "{_bool(normalized_reflection)}"')
    if normalized_allow_outline is not None:
        lines.append(f'    .Allowoutline "{_bool(normalized_allow_outline)}"')
    if normalized_transparent_outline is not None:
        lines.append(
            f'    .Transparentoutline "{_bool(normalized_transparent_outline)}"'
        )
    lines.extend(
        [
            f"    .Transparency {transparency}",
            "    .Create",
            "End With",
        ]
    )

    resolved_label = "common"
    if profile is not None:
        resolved_label = profile.label
    else:
        try:
            detected = detect_compatibility_profile()
            if detected.is_2022 or detected.is_2026_or_later:
                resolved_label = detected.label
        except Exception:
            pass
    return CompatibleVBA(tuple(lines), resolved_label)


def list_material_names(project: Any) -> list[str]:
    """使用 CST 2022 Material VBA 对象按零基索引枚举工程材料。"""
    output = execute_text_query(
        project,
        [
            "Dim cstRtMaterialCount As Long",
            "Dim cstRtMaterialIndex As Long",
            "cstRtMaterialCount = Material.GetNumberOfMaterials",
            "For cstRtMaterialIndex = 0 To cstRtMaterialCount - 1",
            "Print #cstRtQueryFile, Material.GetNameOfMaterialFromIndex(cstRtMaterialIndex)",
            "Next cstRtMaterialIndex",
        ],
    )
    names: list[str] = []
    seen: set[str] = set()
    for line in output:
        name = line.strip()
        if name and name not in seen:
            seen.add(name)
            names.append(name)
    return names


__all__ = ["list_material_names", "material_vba"]
