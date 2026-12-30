from __future__ import annotations

import json
from types import SimpleNamespace

import pytest

from cst_runtime.core import modeling as core_modeling
from cst_runtime.core import session as core_session
from cst_runtime.core.compatibility.base import CompatibilityProfile
from cst_runtime.core.compatibility.modeling import (
    analytical_curve_vba,
    background_vba,
    change_solver_type_vba,
    cone_vba,
    cylinder_vba,
    extrude_curve_vba,
    loft_vba,
    mesh_vba,
    mesh_fpbavoid_nonreg_unite_vba,
    monitor_vba,
    plot_export_vba,
    polygon3d_vba,
    postprocess_activation_vba,
    port_vba,
    rectangle_vba,
    solver_acceleration_vba,
    solver_vba,
    transform_vba,
    units_vba,
)
from cst_runtime.core.errors import UnsupportedFeatureError, ValidationError


CST2022 = CompatibilityProfile(major=2022, version="2022", source="test")
CST2026 = CompatibilityProfile(major=2026, version="2026", source="test")


def _text(generated) -> str:
    return "\n".join(generated.lines)


def _unit_arguments(**overrides):
    values = {
        "length": "mm",
        "frequency": "GHz",
        "voltage": "V",
        "resistance": "Ohm",
        "inductance": "nH",
        "temperature": "Celsius",
        "time": "ns",
        "current": "A",
        "conductance": "S",
        "capacitance": "pF",
    }
    values.update(overrides)
    return values


def test_2022_units_use_legacy_methods_and_report_not_applied() -> None:
    generated = units_vba(profile=CST2022, **_unit_arguments())
    text = _text(generated)

    assert '.Geometry "mm"' in text
    assert '.TemperatureUnit "celsius"' in text
    assert "SetUnit" not in text
    assert generated.not_applied["voltage"] == "V"


def test_2022_units_reject_nondefault_electrical_unit() -> None:
    with pytest.raises(UnsupportedFeatureError) as caught:
        units_vba(profile=CST2022, **_unit_arguments(voltage="mV"))

    assert caught.value.context["unsupported_arguments"] == ["voltage"]


def test_2026_units_keep_set_unit_temperature_token() -> None:
    generated = units_vba(profile=CST2026, **_unit_arguments())

    assert '.SetUnit "Temperature", "degC"' in _text(generated)


@pytest.mark.parametrize(
    ("supplied", "expected"),
    [
        ("degC", "celsius"),
        ("K", "kelvin"),
        ("degF", "fahrenheit"),
    ],
)
def test_units_normalize_legacy_temperature_aliases(
    supplied: str,
    expected: str,
) -> None:
    generated = units_vba(
        profile=CST2022,
        **_unit_arguments(temperature=supplied),
    )

    assert f'.TemperatureUnit "{expected}"' in _text(generated)


def test_units_reject_unknown_temperature_unit() -> None:
    with pytest.raises(ValidationError, match="temperature"):
        units_vba(profile=CST2022, **_unit_arguments(temperature="Rankine"))


def test_background_reset_is_versioned() -> None:
    assert ".Reset\n" in _text(background_vba(background_type="Normal", profile=CST2022))
    assert "ResetBackground" not in _text(background_vba(background_type="Normal", profile=CST2022))
    assert ".ResetBackground" in _text(background_vba(background_type="Normal", profile=CST2026))


def test_2022_mesh_snapshot_excludes_modern_markers() -> None:
    generated = mesh_vba(
        steps_per_wave_near=5,
        steps_per_wave_far=5,
        steps_per_box_near=5,
        steps_per_box_far=1,
        edge_refinement_ratio=2,
        edge_refinement_buffer_lines=3,
        ratio_limit_geometry=10,
        equilibrate_value=1.5,
        use_gpu=True,
        profile=CST2022,
    )
    text = _text(generated)

    assert '.LinesPerWavelength "5"' in text
    assert '.MinimumStepNumber "5"' in text
    assert '.AutomeshRefineAtPecLines "True", "2"' in text
    assert ".MinimumLineNumber" not in text
    assert 'With MeshSettings\n    .SetMeshType "Hex"' in text
    assert '.Set "StepsPerWaveNear", "5"' in text
    assert '.Set "StepsPerWaveFar", "5"' in text
    assert '.Set "WavelengthRefinementSameAsNear", "1"' in text
    assert '.Set "StepsPerBoxNear", "5"' in text
    assert '.Set "StepsPerBoxFar", "1"' in text
    assert '.Set "GeometryRefinementSameAsNear", "0"' in text
    assert '.Set "EdgeRefinementOn", "1"' in text
    assert '.Set "EdgeRefinementRatio", "2"' in text
    assert '.Set "EdgeRefinementBufferLines", "3"' in text
    assert generated.not_applied == {"use_gpu": True}
    for marker in (
        "PBAVersion",
        "TSTVersion",
        "SetCADProcessingMethod",
        "SetGPUForMatrixCalculationDisabled",
    ):
        assert marker not in text


def test_2022_mesh_supports_pec_ratio_6_and_syncs_pba_with_hex() -> None:
    generated = mesh_vba(
        steps_per_wave_near=15,
        steps_per_wave_far=10,
        steps_per_box_near=20,
        steps_per_box_far=2,
        edge_refinement_ratio=6,
        edge_refinement_buffer_lines=4,
        ratio_limit_geometry=15,
        equilibrate_value=1.5,
        use_gpu=True,
        merge_thin_pec_layer_fixpoints=True,
        anisotropic_curvature_refinement=True,
        profile=CST2022,
    )
    text = _text(generated)

    assert '.LinesPerWavelength "15"' in text
    assert '.MinimumStepNumber "20"' in text
    assert '.AutomeshRefineAtPecLines "True", "6"' in text
    assert '.MergeThinPECLayerFixpoints "True"' in text
    assert '.AnisotropicCurvatureRefinement "True"' in text
    assert '.Set "StepsPerWaveNear", "15"' in text
    assert '.Set "StepsPerWaveFar", "10"' in text
    assert '.Set "WavelengthRefinementSameAsNear", "0"' in text
    assert '.Set "StepsPerBoxNear", "20"' in text
    assert '.Set "StepsPerBoxFar", "2"' in text
    assert '.Set "GeometryRefinementSameAsNear", "0"' in text
    assert '.Set "EdgeRefinementOn", "1"' in text
    assert '.Set "EdgeRefinementRatio", "6"' in text
    assert '.Set "EdgeRefinementBufferLines", "4"' in text
    assert '.Set "RatioLimitGeometry", "15"' in text
    assert '.Set "Equilibrate", "1.5"' in text


def test_2022_mesh_disables_pec_edge_refinement_when_ratio_is_1() -> None:
    text = _text(
        mesh_vba(
            steps_per_wave_near=10,
            steps_per_wave_far=10,
            steps_per_box_near=10,
            steps_per_box_far=10,
            edge_refinement_ratio=1,
            edge_refinement_buffer_lines=3,
            ratio_limit_geometry=10,
            equilibrate_value=1.5,
            use_gpu=True,
            profile=CST2022,
        )
    )

    assert '.AutomeshRefineAtPecLines "False", "1"' in text
    assert '.Set "EdgeRefinementOn", "0"' in text
    assert '.Set "EdgeRefinementRatio", "1"' in text


def test_2022_mesh_rejects_use_gpu_false() -> None:
    with pytest.raises(UnsupportedFeatureError) as caught:
        mesh_vba(
            steps_per_wave_near=5,
            steps_per_wave_far=5,
            steps_per_box_near=5,
            steps_per_box_far=1,
            edge_refinement_ratio=6,
            edge_refinement_buffer_lines=3,
            ratio_limit_geometry=10,
            equilibrate_value=1.5,
            use_gpu=False,
            profile=CST2022,
        )

    assert caught.value.context["unsupported_arguments"] == ["use_gpu"]


def test_2022_solver_omits_modern_options_and_rejects_enabled_request() -> None:
    values = {
        "stimulation_port": "All",
        "stimulation_mode": "All",
        "steady_state_limit": -40,
        "mesh_adaption": False,
        "auto_norm_impedance": True,
        "norming_impedance": 50,
        "calculate_modes_only": False,
        "s_para_symmetry": False,
        "store_td_results": False,
        "run_discretizer_only": False,
        "full_deembedding": False,
        "superimpose_plw": False,
        "use_sensitivity": False,
    }
    text = _text(solver_vba(profile=CST2022, **values))
    assert ".Method" not in text
    assert "RunDiscretizerOnly" not in text

    values["use_sensitivity"] = True
    with pytest.raises(UnsupportedFeatureError):
        solver_vba(profile=CST2022, **values)


def test_2022_acceleration_contains_only_legacy_controls() -> None:
    generated = solver_acceleration_vba(
        use_parallelization=True,
        max_threads=1024,
        max_cpu_devices=2,
        remote_calc=False,
        use_distributed=False,
        max_distributed_ports=64,
        distribute_matrix=True,
        mpi_parallel=False,
        auto_mpi=False,
        hardware_accel=True,
        max_gpus=4,
        profile=CST2022,
    )
    text = _text(generated)
    assert "MaximumNumberOfThreads" in text
    assert "AutomaticMPI" not in text
    assert "MaximumNumberOfGPUs" not in text


def test_2022_acceleration_hardware_accel_only_preserves_other_settings() -> None:
    generated = solver_acceleration_vba(
        hardware_accel=False,
        profile=CST2022,
    )

    assert generated.lines == (
        "With Solver",
        '    .HardwareAcceleration "False"',
        "End With",
    )
    assert generated.not_applied == {}


def test_2022_acceleration_partial_update_and_validation() -> None:
    generated = solver_acceleration_vba(
        max_threads=16,
        mpi_parallel=True,
        profile=CST2022,
    )
    assert generated.lines == (
        "With Solver",
        '    .MaximumNumberOfThreads "16"',
        '    .MPIParallelization "True"',
        "End With",
    )

    with pytest.raises(ValidationError, match="至少需要指定一项"):
        solver_acceleration_vba(profile=CST2022)

    with pytest.raises(UnsupportedFeatureError):
        solver_acceleration_vba(use_parallelization=False, profile=CST2022)

    with pytest.raises(UnsupportedFeatureError):
        solver_acceleration_vba(max_gpus=2, profile=CST2022)


def test_lib_hardware_acceleration_only_writes_hardware_flag(monkeypatch) -> None:
    from cst_runtime.core import simulation as core_simulation
    from cst_runtime.lib import mesh as lib_mesh
    from cst_runtime.lib import solver as lib_solver

    submitted: list[tuple[str, list[str]]] = []

    def fake_add_vba_history(_project_path, history_name, vba_lines):
        submitted.append((history_name, list(vba_lines)))
        return {"status": "success"}

    monkeypatch.setattr(core_modeling, "detect_compatibility_profile", lambda: CST2022)
    monkeypatch.setattr(core_modeling, "_add_vba_history", fake_add_vba_history)
    monkeypatch.setattr(core_simulation, "_submit_versioned_vba", core_modeling._submit_versioned_vba)

    r1 = lib_mesh.set_hardware_acceleration("D:/project.cst", False)
    r2 = lib_mesh.acceleration("D:/project.cst", hardware_accel=True)
    r3 = lib_solver.set_hardware_acceleration("D:/project.cst", False)

    assert r1["status"] == "success" and r1["hardware_accel"] is False
    assert r2["status"] == "success"
    assert r3["status"] == "success" and r3["hardware_accel"] is False
    assert submitted[0][1] == ["With Solver", '    .HardwareAcceleration "False"', "End With"]
    assert submitted[1][1] == ["With Solver", '    .HardwareAcceleration "True"', "End With"]
    assert submitted[2][1] == ["With Solver", '    .HardwareAcceleration "False"', "End With"]


def test_2022_port_removes_new_properties() -> None:
    text = _text(
        port_vba(
            port_number="1",
            ranges=(0, 1, 0, 1, 0, 0),
            orientation="zmax",
            profile=CST2022,
        )
    )
    assert ".Xrange 0, 1" in text
    assert ".Folder" not in text
    assert ".WaveguideMonitor" not in text


def test_2022_monitor_converts_step_to_sample_count() -> None:
    text = _text(
        monitor_vba(
            field_type="Farfield",
            start=1,
            end=3,
            step=0.5,
            name="farfield (f=1-3)",
            profile=CST2022,
        )
    )
    assert '.Name "farfield (f=1-3)"' in text
    assert '.FrequencySamples "5"' in text
    assert "CreateUsingLinearStep" not in text


def test_2022_efield_monitor_rejects_frequency_range() -> None:
    with pytest.raises(UnsupportedFeatureError, match="只支持单频"):
        monitor_vba(
            field_type="Efield",
            start=1,
            end=2,
            step=0.3,
            name="e-field (f=1-2)",
            profile=CST2022,
        )


def test_2022_efield_monitor_uses_single_frequency_method() -> None:
    generated = monitor_vba(
        field_type="Efield",
        start=8,
        end=8,
        step=1,
        name="e-field (f=8)",
        profile=CST2022,
    )
    text = _text(generated)

    assert '.Name "e-field (f=8)"' in text
    assert '.Frequency "8"' in text
    assert ".FrequencyRange" not in text
    assert ".FrequencySamples" not in text
    assert generated.not_applied["step"] == 1


def test_2022_hfield_monitor_rejects_multiple_samples() -> None:
    with pytest.raises(UnsupportedFeatureError, match="FrequencySamples"):
        monitor_vba(
            field_type="Hfield",
            start=8,
            end=8,
            samples=5,
            name="h-field (f=8)",
            profile=CST2022,
        )


def test_monitor_rejects_empty_name_before_generating_vba() -> None:
    with pytest.raises(ValidationError, match="监视器名称不能为空"):
        monitor_vba(
            field_type="Farfield",
            start=2.35,
            end=2.55,
            step=0.05,
            name="  ",
            profile=CST2022,
        )


def test_2022_farfield_monitor_generates_valid_name_and_five_samples() -> None:
    text = _text(
        monitor_vba(
            field_type="Farfield",
            start=2.35,
            end=2.55,
            step=0.05,
            name="farfield (f=2.35-2.55)",
            enable_nearfield=True,
            profile=CST2022,
        )
    )

    assert '.Name "farfield (f=2.35-2.55)"' in text
    assert '.FrequencyRange "2.35", "2.55"' in text
    assert '.FrequencySamples "5"' in text
    assert '.EnableNearfieldCalculation "True"' in text


def test_2022_broadband_farfield_omits_subvolume_methods_when_disabled() -> None:
    text = _text(
        monitor_vba(
            field_type="Farfield",
            start=2.35,
            end=2.55,
            step=0.05,
            name="farfield (f=2.35-2.55)",
            subvolume=(-105, 105, -105, 105, 0, 445),
            use_subvolume=False,
            profile=CST2022,
        )
    )

    assert ".UseSubvolume" not in text
    assert ".SetSubvolume" not in text


def test_2022_monitor_sets_coordinates_when_subvolume_is_enabled() -> None:
    text = _text(
        monitor_vba(
            field_type="Efield",
            start=8,
            end=8,
            name="e-field (f=8)",
            subvolume=(-1, 1, -2, 2, 0, 10),
            use_subvolume=True,
            profile=CST2022,
        )
    )

    assert '.UseSubvolume "True"' in text
    assert '.SetSubvolume "-1", "1", "-2", "2", "0", "10"' in text


def test_define_farfield_monitor_stops_after_successful_history_submission(monkeypatch) -> None:
    captured: list[dict[str, object]] = []

    def fake_submit(project_path, history_name, builder, **arguments):
        captured.append(arguments)
        return {
            "status": "success",
            "submission": "accepted",
            "execution": "reported_ok",
        }

    monkeypatch.setattr(core_modeling, "_submit_versioned_vba", fake_submit)

    result = core_modeling.define_farfield_monitor(
        "D:/project.cst",
        name="ff",
        frequencies=[8, 12],
    )

    assert result["status"] == "success"
    assert [item["name"] for item in captured] == ["ff (f=8)", "ff (f=12)"]
    assert all(item["start"] == item["end"] for item in captured)
    assert all(item["use_subvolume"] is False for item in captured)
    assert result["created_count"] == 2
    assert result["execution"] == "reported_ok"
    assert "verification" not in result


def test_other_monitor_entrypoints_pass_nonempty_generated_names(monkeypatch) -> None:
    captured: dict[str, object] = {}

    def fake_submit(project_path, history_name, builder, **arguments):
        captured.clear()
        captured.update(arguments)
        return {"status": "success"}

    monkeypatch.setattr(core_modeling, "_submit_versioned_vba", fake_submit)
    monkeypatch.setattr(core_modeling, "detect_compatibility_profile", lambda: CST2022)

    core_modeling.set_efield_monitor(
        "D:/project.cst",
        start_freq=2.35,
        end_freq=2.35,
        step=0.05,
    )
    assert captured["name"] == "e-field (f=2.35)"
    assert captured["use_subvolume"] is False
    assert captured["subvolume"] is None

    core_modeling.set_field_monitor(
        "D:/project.cst",
        field_type="H",
        start_frequency="2.35",
        end_frequency="2.35",
        num_samples="1",
    )
    assert captured["name"] == "h-field (f=2.35)"
    assert captured["field_type"] == "Hfield"


def test_2026_efield_entrypoint_keeps_range_name(monkeypatch) -> None:
    captured: dict[str, object] = {}

    def fake_submit(project_path, history_name, builder, **arguments):
        captured.update(arguments)
        return {"status": "success"}

    monkeypatch.setattr(core_modeling, "_submit_versioned_vba", fake_submit)
    monkeypatch.setattr(core_modeling, "detect_compatibility_profile", lambda: CST2026)

    core_modeling.set_efield_monitor("D:/project.cst", 2.35, 2.55, 0.05)

    assert captured["name"] == "e-field (f=2.35-2.55)"


def test_lib_set_efield_explicit_subvolume_and_optional_name(monkeypatch) -> None:
    from cst_runtime.lib import monitors as lib_monitors

    submitted: list[tuple[str, str]] = []

    def fake_add_vba_history(_project_path, history_name, vba_lines):
        submitted.append((history_name, "\n".join(vba_lines)))
        return {"status": "success"}

    monkeypatch.setattr(core_modeling, "detect_compatibility_profile", lambda: CST2022)
    monkeypatch.setattr(core_modeling, "_add_vba_history", fake_add_vba_history)

    res_sub = lib_monitors.set_efield(
        "D:/project.cst",
        start_freq=10,
        end_freq=10,
        dimension="Volume",
        subvolume=(-50, 50, -40, 40, 10, 20),
    )
    assert res_sub["status"] == "success"
    assert res_sub["monitor_name"] == "e-field (f=10)"
    assert res_sub["use_subvolume"] is True
    assert res_sub["subvolume"] == [-50, 50, -40, 40, 10, 20]
    assert submitted[0][0] == "Set Efield Monitor:e-field (f=10)"
    assert '.Name "e-field (f=10)"' in submitted[0][1]
    assert '.UseSubvolume "True"' in submitted[0][1]
    assert '.SetSubvolume "-50", "50", "-40", "40", "10", "20"' in submitted[0][1]

    res_full = lib_monitors.set_efield(
        "D:/project.cst",
        start_freq=10,
        end_freq=10,
        dimension="Volume",
    )
    assert res_full["status"] == "success"
    assert res_full["use_subvolume"] is False
    assert res_full["subvolume"] is None
    assert '.UseSubvolume "False"' in submitted[1][1]
    assert ".SetSubvolume" not in submitted[1][1]
    assert "-105" not in submitted[1][1]
    assert "443" not in submitted[1][1]

    res_named = lib_monitors.set_efield(
        "D:/project.cst",
        start_freq=10,
        end_freq=10,
        dimension="Volume",
        subvolume=(-50, 50, -40, 40, 10, 20),
        name="array_aperture_e10",
    )
    assert res_named["status"] == "success"
    assert res_named["monitor_name"] == "array_aperture_e10"
    assert submitted[2][0] == "Set Efield Monitor:array_aperture_e10"
    assert '.Name "array_aperture_e10"' in submitted[2][1]
    assert submitted[0][0] != submitted[2][0]

    # CST 2022 single-frequency restriction still enforced
    res_range = lib_monitors.set_efield(
        "D:/project.cst",
        start_freq=8,
        end_freq=12,
    )
    assert res_range["status"] == "error"
    assert res_range["error_type"] == "unsupported_feature"


def test_set_efield_monitor_legacy_axis_kwargs_and_validation(monkeypatch) -> None:
    submitted_vba: list[str] = []

    def fake_add_vba_history(_project_path, _history_name, vba_lines):
        submitted_vba.append("\n".join(vba_lines))
        return {"status": "success"}

    monkeypatch.setattr(core_modeling, "detect_compatibility_profile", lambda: CST2022)
    monkeypatch.setattr(core_modeling, "_add_vba_history", fake_add_vba_history)

    res_legacy = core_modeling.set_efield_monitor(
        "D:/project.cst",
        start_freq=10,
        end_freq=10,
        subvolume_x_min=-50,
        subvolume_x_max=50,
        subvolume_y_min=-40,
        subvolume_y_max=40,
        subvolume_z_min=10,
        subvolume_z_max=20,
    )
    assert res_legacy["status"] == "success"
    assert '.UseSubvolume "True"' in submitted_vba[0]
    assert '.SetSubvolume "-50", "50", "-40", "40", "10", "20"' in submitted_vba[0]

    # Partial axis kwargs rejected
    res_partial = core_modeling.set_efield_monitor(
        "D:/project.cst", start_freq=10, end_freq=10, subvolume_x_min=-10
    )
    assert res_partial["status"] == "error"
    assert res_partial["error_type"] == "invalid_subvolume"

    # Mixing tuple and axis kwargs rejected
    res_mix = core_modeling.set_efield_monitor(
        "D:/project.cst",
        start_freq=10,
        end_freq=10,
        subvolume=(-1, 1, -1, 1, 0, 2),
        subvolume_x_min=-1,
    )
    assert res_mix["status"] == "error"
    assert res_mix["error_type"] == "invalid_subvolume"

    # Inverted bounds rejected
    res_inv = core_modeling.set_efield_monitor(
        "D:/project.cst",
        start_freq=10,
        end_freq=10,
        subvolume=(50, -50, -40, 40, 10, 20),
    )
    assert res_inv["status"] == "error"
    assert res_inv["error_type"] == "invalid_subvolume"

    # Empty custom name rejected
    res_empty_name = core_modeling.set_efield_monitor(
        "D:/project.cst",
        start_freq=10,
        end_freq=10,
        name="   ",
    )
    assert res_empty_name["status"] == "error"
    assert res_empty_name["error_type"] == "invalid_monitor_name"


def test_2022_single_farfield_uses_frequency_and_optional_subvolume() -> None:
    generated = monitor_vba(
        field_type="Farfield",
        start=8,
        end=8,
        samples=1,
        name="ff",
        subvolume=(-1, 1, -2, 2, 0, 10),
        use_subvolume=True,
        profile=CST2022,
    )
    text = _text(generated)

    assert '.Frequency "8"' in text
    assert ".FrequencyRange" not in text
    assert '.UseSubvolume "True"' in text
    assert '.SetSubvolume "-1", "1", "-2", "2", "0", "10"' in text


def test_set_probe_normalizes_documented_eh_values(monkeypatch) -> None:
    captured: dict[str, str] = {}

    def fake_single(project_path, history_name, vba, project=None):
        captured["history_name"] = history_name
        captured["vba"] = vba
        return {"status": "success"}

    monkeypatch.setattr(core_modeling, "_single_vba", fake_single)

    result = core_modeling.set_probe("D:/project.cst", "H", "1", "2", "3")

    assert result["status"] == "success"
    assert 'Probe.Field "hfield"' in captured["vba"]
    assert "hfieldfield" not in captured["vba"]


def test_set_probe_rejects_non_eh_field_before_vba(monkeypatch) -> None:
    monkeypatch.setattr(
        core_modeling,
        "_single_vba",
        lambda *args, **kwargs: (_ for _ in ()).throw(AssertionError("不得提交 VBA")),
    )

    result = core_modeling.set_probe("D:/project.cst", "e-field", "1", "2", "3")

    assert result["status"] == "error"
    assert result["error_type"] == "validation_error"


def test_field_export_uses_exact_discovered_path_without_model_assumptions(monkeypatch) -> None:
    captured: list[str] = []

    def fake_export(project_path, tree_path, file_path, history_name, **sampling):
        captured.append(tree_path)
        return {"status": "success"}

    monkeypatch.setattr(core_modeling, "_ascii_export", fake_export)
    monkeypatch.setattr(
        core_modeling,
        "list_field_results",
        lambda _path: {
            "status": "success",
            "results": [
                {
                    "result_path": "2D/3D Results\\E-Field\\custom monitor (f=8) [Zmax (1)]",
                    "result_type": "Efield3D",
                }
            ],
        },
    )

    result = core_modeling.export_field_result(
        "D:/project.cst",
        "2D/3D Results\\E-Field\\custom monitor (f=8) [Zmax (1)]",
        "D:/exports/e.txt",
        "e_field",
    )

    assert result["status"] == "success"
    assert captured == ["2D/3D Results\\E-Field\\custom monitor (f=8) [Zmax (1)]"]


def test_field_export_rejects_wrong_official_result_type(monkeypatch) -> None:
    monkeypatch.setattr(
        core_modeling,
        "list_field_results",
        lambda _path: {
            "status": "success",
            "results": [{"result_path": "2D/3D Results\\H-Field\\h1", "result_type": "Hfield3D"}],
        },
    )

    result = core_modeling.export_field_result(
        "D:/project.cst",
        "2D/3D Results\\H-Field\\h1",
        "D:/exports/e.txt",
        "e_field",
    )

    assert result["error_type"] == "field_result_type_mismatch"


def test_ascii_export_checks_tree_selection_and_output_file(tmp_path, monkeypatch) -> None:
    captured: dict[str, str] = {}

    def fake_single(project_path, history_name, vba, project=None):
        captured["vba"] = vba
        export_line = next(line for line in vba.splitlines() if ".FileName" in line)
        output = core_modeling.Path(export_line.split('"', 2)[1].replace('""', '"'))
        output.write_text("x y z Ex Ey Ez\n", encoding="utf-8")
        return {"status": "success"}

    monkeypatch.setattr(core_modeling, "_single_vba", fake_single)

    result = core_modeling._ascii_export(
        "D:/project.cst",
        "2D/3D Results\\E-Field\\e-field (f=8) [1]",
        str(tmp_path / "e-field 8.txt"),
        "ExportEField",
    )

    assert result["status"] == "success"
    assert result["file_size"] > 0
    assert core_modeling.Path(result["output_file"]).name == "e-field 8.txt"
    assert "If Not SelectTreeItem" in captured["vba"]
    assert "ReportError" in captured["vba"]
    assert '.Mode "FixedNumber"' in captured["vba"]
    assert '.SetfileType "ascii"' in captured["vba"]
    assert ".e-field 8." in captured["vba"]


@pytest.mark.parametrize("requested,target", [
    ("Front", "Front"), ("Back", "Back"), ("Top", "Top"), ("Bottom", "Bottom"),
    ("Left", "Left"), ("Right", "Right"), ("Perspective", "Perspective"),
    ("Isometric", "Perspective"), ("custom", "Front"),
])
def test_plot_resets_model_sheet_using_two_distinct_pivots(requested, target):
    custom = requested == "custom"
    lines = plot_export_vba(
        view_type="custom" if custom else "preset", preset_name=None if custom else requested,
        output_path='D:/exports/model "view".png', profile=CST2022,
    ).lines
    pivots = [p for p in ("Front", "Back", "Left", "Top") if p != target][:2]
    assert len(set([*pivots, target])) == 3
    assert lines == (
        'SelectTreeItem "Components"',
        *(f'Plot.RestoreView "{name}"' for name in (*pivots, target)),
        "Plot.ZoomToStructure", "Plot.Update",
        'Plot.ExportImage "D:/exports/model ""view"".png", 1920, 1080',
    )


@pytest.mark.parametrize("horizontal,vertical,expected", [
    (45.0, -30.0, ("Plot.RotationAngle 45", 'Plot.Rotate "left"', "Plot.RotationAngle 30", 'Plot.Rotate "down"')),
    (-0.5, 12.3456789, ("Plot.RotationAngle 0.5", 'Plot.Rotate "right"', "Plot.RotationAngle 12.3456789", 'Plot.Rotate "up"')),
    (1e-5, 0, ("Plot.RotationAngle 0.00001", 'Plot.Rotate "left"')),
    (1e-15, -1e-13, ()),
])
def test_custom_plot_rotates_model_after_reset(horizontal, vertical, expected):
    lines = plot_export_vba(
        view_type="custom", horizontal_rotation_deg=horizontal, vertical_rotation_deg=vertical,
        output_path="custom.png", profile=CST2022,
    ).lines
    assert lines[3] == 'Plot.RestoreView "Front"'
    assert lines[4:-3] == expected


@pytest.mark.parametrize("kwargs", [
    {"horizontal_rotation_deg": True},
    {"vertical_rotation_deg": False},
])
def test_plot_export_vba_rejects_boolean_rotation_angles(kwargs):
    with pytest.raises(ValidationError, match="有限数值"):
        plot_export_vba(view_type="custom", output_path="custom.png", profile=CST2022, **kwargs)


@pytest.mark.parametrize("requested,axes", [
    ({}, (None, None, None, None)),
    ({"preset_name": "Isometric"}, (None, None, None, None)),
    ({"preset_name": "Top"}, ("+Y", "-Y", "+X", "-Z")),
    ({"preset_name": "Bottom"}, ("-Y", "+Y", "+X", "+Z")),
    ({"preset_name": "Left"}, ("-X", "+X", "+Z", "+Y")),
    ({"preset_name": "Right"}, ("+X", "-X", "-Z", "+Y")),
    ({"preset_name": "Back"}, ("-Z", "+Z", "-X", "+Y")),
    ({"view_type": "custom"}, ("+Z", "-Z", "+X", "+Y")),
    ({"view_type": "custom", "preset_name": "Front", "azimuth": 0, "elevation": -1}, ("+Z", "-Z", "+X", "+Y")),
])
def test_capture_immediate_in_batch_and_sidecar_metadata(tmp_path, monkeypatch, requested, axes):
    project_path = tmp_path / "model.cst"
    project_path.touch()
    macros = []

    def immediate(macro):
        macros.append(macro)
        export = next(line for line in macro.splitlines() if line.startswith("Plot.ExportImage"))
        core_modeling.Path(export.split('"')[1]).write_bytes(b"png")

    project = SimpleNamespace(schematic=SimpleNamespace(execute_vba_code=immediate))
    monkeypatch.setattr(core_session, "open_project", lambda path: {"status": "success", "already_open": True})
    monkeypatch.setattr(core_session, "get_attached_project", lambda path: project)
    monkeypatch.setattr(core_modeling, "detect_compatibility_profile", lambda: CST2022)
    monkeypatch.setattr(core_modeling, "_add_vba_history", lambda *a, **kw: pytest.fail("截图写入了 History"))
    key = str(project_path)
    core_modeling.buffer.begin_batch(key)
    try:
        core_modeling.buffer.append_to_batch(key, ["pending"])
        result = core_modeling.capture_3d_view(key, **requested)
        assert core_modeling.buffer.peek_batch(key)[1] == "pending\n"
    finally:
        core_modeling.buffer.discard_batch(key)

    assert result["status"] == "success", result
    assert len(macros) == 1
    params = result["view_params"]
    custom = requested.get("view_type") == "custom"
    preset = requested.get("preset_name", "Perspective")
    target = "Front" if custom else ("Perspective" if preset == "Isometric" else preset)
    assert params["preset_name"] == (None if custom else preset)
    assert params["base_preset_name"] == params["resolved_preset_name"] == target
    assert f'Plot.RestoreView "{target}"' == macros[0].splitlines()[4]
    assert params["rotation_target"] == ("model" if custom else None)
    assert params["horizontal_rotation_deg"] == (requested.get("azimuth", 45) if custom else None)
    assert params["vertical_rotation_deg"] == (requested.get("elevation", 30) if custom else None)
    axis = params["axis_convention"]
    assert axis["applies_to"] == ("base_preset" if custom else "preset")
    assert tuple(axis[k] for k in ("looking_from", "looking_toward", "screen_right", "screen_up")) == axes
    sidecar = json.loads(core_modeling.Path(result["metadata_path"]).read_text(encoding="utf-8"))
    assert sidecar["view_params"] == params


@pytest.mark.parametrize("arguments,error", [
    *[({key: 0}, "invalid_rotation") for key in ("horizontal_rotation_deg", "vertical_rotation_deg", "azimuth", "elevation")],
    ({"view_type": "custom", "preset_name": "Perspective"}, "invalid_preset_name"),
    ({"view_type": "custom", "azimuth": 5, "horizontal_rotation_deg": 6}, "invalid_rotation"),
    ({"view_type": "custom", "vertical_rotation_deg": float("inf")}, "invalid_rotation"),
    ({"view_type": "custom", "azimuth": "abc"}, "invalid_rotation"),
    ({"view_type": "custom", "elevation": float("nan")}, "invalid_rotation"),
    ({"preset_name": "XY"}, "invalid_preset_name"),
    ({"view_type": "XY"}, "invalid_view_type"),
])
def test_capture_invalid_parameters_before_cst(arguments, error):
    result = core_modeling.capture_3d_view("missing.cst", **arguments)
    assert result["error_type"] == error
    assert result["error"]["phase"] == "validation"


def test_capture_rejects_boolean_zoom_before_cst():
    result = core_modeling.capture_3d_view("missing.cst", zoom=True)
    assert result["error_type"] == "unsupported_zoom"
    assert result["error"]["phase"] == "compatibility"


def test_capture_immediate_failure_closes_temporarily_opened_project(tmp_path, monkeypatch):
    path = tmp_path / "model.cst"
    path.touch()
    closed = []
    monkeypatch.setattr(core_session, "open_project", lambda path: {"status": "success"})
    monkeypatch.setattr(core_session, "get_attached_project", lambda path: object())
    monkeypatch.setattr(core_session, "close_project", lambda path, **kwargs: closed.append(path) or {})
    monkeypatch.setattr(core_modeling, "detect_compatibility_profile", lambda: CST2022)
    result = core_modeling.capture_3d_view(str(path))
    assert result["error_type"] == "cst_submission_error"
    assert closed == [str(path)]


def test_separate_cleanup_failure_preserves_main_success(monkeypatch) -> None:
    result = {"status": "success", "execution": "completed"}
    monkeypatch.setattr(
        core_modeling,
        "_single_vba",
        lambda *args, **kwargs: {
            "status": "error",
            "error_type": "vba_runtime_error",
            "message": "cleanup failed",
        },
    )

    core_modeling._run_separate_cleanup(
        "D:/project.cst",
        result,
        "Cleanup temporary object",
        'WCS.Delete "temporary"',
        target="temporary",
    )

    assert result["status"] == "success"
    assert result["cleanup"]["status"] == "warning"
    assert result["cleanup"]["result"]["error_type"] == "vba_runtime_error"


def test_cylinder_uses_version_specific_radius_properties() -> None:
    arguments = {
        "name": "tube",
        "component": "component1",
        "material": "PEC",
        "outer_radius": 2,
        "inner_radius": 1,
        "axis": "z",
        "range_min": 0,
        "range_max": 5,
        "center1": 0,
        "center2": 0,
        "segments": 0,
    }
    legacy = _text(cylinder_vba(profile=CST2022, **arguments))
    modern = _text(cylinder_vba(profile=CST2026, **arguments))

    assert '.Outerradius "2"' in legacy
    assert '.Innerradius "1"' in legacy
    assert ".Xradius" not in legacy
    assert '.Xradius "2"' in modern
    assert '.Yradius "2"' in modern
    assert ".Innerradius" not in modern
    assert 'Solid.Subtract "component1:tube"' in modern


@pytest.mark.parametrize(
    ("axis", "range_name", "center_names"),
    [
        ("x", "Xrange", ("Ycenter", "Zcenter")),
        ("y", "Yrange", ("Xcenter", "Zcenter")),
        ("z", "Zrange", ("Xcenter", "Ycenter")),
    ],
)
def test_cylinder_maps_fields_to_axis_specific_vba(
    monkeypatch,
    axis: str,
    range_name: str,
    center_names: tuple[str, str],
) -> None:
    """公开旧字段必须按轴向生成 CST 2022 要求的 VBA 参数名（cylinder 覆盖三个轴）。"""
    captured: dict[str, str] = {}
    monkeypatch.setattr(core_modeling, "detect_compatibility_profile", lambda: CST2022)

    def fake_add_vba_history(_project_path, _history_name, vba_lines):
        captured["vba"] = "\n".join(vba_lines)
        return {"status": "success"}

    monkeypatch.setattr(core_modeling, "_add_vba_history", fake_add_vba_history)
    result = core_modeling.define_cylinder(
        outer_radius=4,
        inner_radius=0,
        project_path="D:/project.cst",
        name="cylinder",
        component="component1",
        material="PEC",
        axis=axis,
        axis_min=1,
        axis_max=9,
        x_center=2,
        y_center=3,
    )

    assert result["status"] == "success"
    assert f'.{range_name} "1", "9"' in captured["vba"]
    assert f'.{center_names[0]} "2"' in captured["vba"]
    assert f'.{center_names[1]} "3"' in captured["vba"]


def test_cone_maps_fields_to_axis_specific_vba(monkeypatch) -> None:
    """cone 与 cylinder 共用同一轴向映射，单例覆盖即可（半径字段另测）。"""
    captured: dict[str, str] = {}
    monkeypatch.setattr(core_modeling, "detect_compatibility_profile", lambda: CST2022)

    def fake_add_vba_history(_project_path, _history_name, vba_lines):
        captured["vba"] = "\n".join(vba_lines)
        return {"status": "success"}

    monkeypatch.setattr(core_modeling, "_add_vba_history", fake_add_vba_history)
    result = core_modeling.define_cone(
        bottom_radius=4,
        top_radius=1,
        project_path="D:/project.cst",
        name="cone",
        component="component1",
        material="PEC",
        axis="z",
        axis_min=1,
        axis_max=9,
        x_center=2,
        y_center=3,
    )

    assert result["status"] == "success"
    assert '.Zrange "1", "9"' in captured["vba"]
    assert '.Xcenter "2"' in captured["vba"]
    assert '.Ycenter "3"' in captured["vba"]


def test_solid_axis_is_validated_in_compatibility_layer() -> None:
    with pytest.raises(ValidationError, match="axis"):
        cylinder_vba(
            name="bad",
            component="component1",
            material="PEC",
            outer_radius=1,
            inner_radius=0,
            axis="q",
            range_min=0,
            range_max=1,
            center1=0,
            center2=0,
            segments=0,
            profile=CST2022,
        )


def test_cone_uses_version_specific_radius_properties() -> None:
    arguments = {
        "name": "cone",
        "component": "component1",
        "material": "PEC",
        "bottom_radius": 2,
        "top_radius": 0,
        "axis": "z",
        "range_min": 0,
        "range_max": 4,
        "center1": 0,
        "center2": 0,
        "segments": 0,
    }
    legacy = _text(cone_vba(profile=CST2022, **arguments))
    modern = _text(cone_vba(profile=CST2026, **arguments))

    assert '.Bottomradius "2"' in legacy
    assert '.Topradius "0"' in legacy
    assert ".XradiusTop" not in legacy
    assert '.Xradius "2"' in modern
    assert '.YradiusTop "0"' in modern
    assert ".Bottomradius" not in modern


def test_analytical_curve_uses_version_specific_properties() -> None:
    arguments = {
        "name": "curve1",
        "curve": "curves",
        "law_x": "cos(t)",
        "law_y": "sin(t)",
        "law_z": "0",
        "param_start": "0",
        "param_end": "2*pi",
    }
    legacy = _text(analytical_curve_vba(profile=CST2022, **arguments))
    modern = _text(analytical_curve_vba(profile=CST2026, **arguments))

    assert '.LawX "cos(t)"' in legacy
    assert '.ParameterRange "0", "2*pi"' in legacy
    assert ".CurveExpression" not in legacy
    assert '.CurveExpression "cos(t)", "sin(t)"' in modern
    assert '.ParameterName "t"' in modern
    assert '.Minvalue "0"' in modern
    assert ".LawZ" not in modern


def test_2026_analytical_curve_rejects_nonplanar_law() -> None:
    with pytest.raises(UnsupportedFeatureError) as caught:
        analytical_curve_vba(
            name="helix",
            curve="curves",
            law_x="cos(t)",
            law_y="sin(t)",
            law_z="t",
            param_start="0",
            param_end="2*pi",
            profile=CST2026,
        )

    assert caught.value.context["unsupported_arguments"] == ["law_z"]


def test_postprocess_activation_rejects_2022_without_target() -> None:
    with pytest.raises(UnsupportedFeatureError) as caught:
        postprocess_activation_vba(
            operation="renormalize",
            enable=True,
            profile=CST2022,
        )

    assert caught.value.context["unsupported_arguments"] == ["operation", "enable"]
    assert "ApplyTo" in str(caught.value.next_action)


def test_2026_postprocess_activation_rejects_undocumented_command() -> None:
    with pytest.raises(UnsupportedFeatureError) as caught:
        postprocess_activation_vba(
            operation="renormalize",
            enable=True,
            profile=CST2026,
        )

    assert "未记录 ActivateOperation" in str(caught.value.next_action)


def test_mesh_fpbavoid_nonreg_unite_is_version_guarded() -> None:
    with pytest.raises(UnsupportedFeatureError):
        mesh_fpbavoid_nonreg_unite_vba(enable=True, profile=CST2022)

    assert _text(
        mesh_fpbavoid_nonreg_unite_vba(enable=True, profile=CST2026)
    ) == "Mesh.FPBAAvoidNonRegUnite True"


def test_polygon3d_uses_version_specific_point_signatures() -> None:
    points = [(0, 0, 0), (1, 2, 0), (2, 0, 0)]
    legacy = _text(polygon3d_vba("p", "c", points, profile=CST2022))
    modern = _text(polygon3d_vba("p", "c", points, profile=CST2026))

    assert 'If Not SelectTreeItem("Curves\\c") Then' in legacy
    assert 'Curve.NewCurve "c"' in legacy
    assert '.Point "0", "0", "0"' in legacy
    assert legacy.count('.Point "0", "0", "0"') == 1
    assert '.Point "0:0:0", "1:2:0", "2:0:0"' in modern
    assert '.Closed "False"' in modern
    assert 'SelectTreeItem("Curves\\c\\p")' not in modern
    assert "ReportError" not in modern
    assert "Err.Raise" not in modern
    assert ".Version" not in modern


def test_polygon3d_preserves_explicit_closing_point() -> None:
    modern = _text(
        polygon3d_vba(
            "profile",
            "cut_profiles",
            [(0, 0, 0), (1, 0, 0), (0, 1, 0), (0, 0, 0)],
            profile=CST2026,
        )
    )

    assert '.Point "0:0:0", "1:0:0", "0:1:0", "0:0:0"' in modern
    assert '.Closed "False"' in modern


def test_polygon3d_rejects_fewer_than_three_points() -> None:
    with pytest.raises(ValidationError, match="至少需要三个"):
        polygon3d_vba("p", "c", [(0, 0, 0), (1, 0, 0)], profile=CST2022)


def test_analytical_curve_creates_container_without_post_execution_readback() -> None:
    text = _text(
        analytical_curve_vba(
            name="helix",
            curve="curves1",
            law_x="cos(t)",
            law_y="sin(t)",
            law_z="t",
            param_start="0",
            param_end="2*pi",
            profile=CST2022,
        )
    )

    assert 'If Not SelectTreeItem("Curves\\curves1") Then' in text
    assert 'Curve.NewCurve "curves1"' in text
    assert 'SelectTreeItem("Curves\\curves1\\helix")' not in text
    assert "ReportError" not in text
    assert "Err.Raise" not in text


def test_2022_polygon_extrude_and_transform_snapshots() -> None:
    polygon = _text(
        polygon3d_vba(
            "p",
            "c",
            [(0, 0, 0), (1, 0, 0), (0, 1, 0)],
            profile=CST2022,
        )
    )
    extrude = _text(
        extrude_curve_vba(
            name="solid",
            component="component1",
            material="PEC",
            curve="curve1:profile",
            thickness=1,
            twist_angle=0,
            taper_angle=0,
            delete_profile=True,
            profile=CST2022,
        )
    )
    transform = _text(
        transform_vba(
            target_kind="Shape",
            name="component1:solid",
            transform_type="Rotate",
            center=("0", "0", "0"),
            plane_normal=("0", "0", "1"),
            profile=CST2022,
        )
    )

    assert ".Version" not in polygon
    assert ".DeleteProfile" not in extrude
    assert '.Curve "curve1:profile"' in extrude
    assert "Curve.DeleteCurve" not in extrude
    assert "AutoDestination" not in transform
    assert ".Destination" not in transform


def test_2022_extrude_requires_full_curve_item_name() -> None:
    with pytest.raises(ValidationError, match="container:item"):
        extrude_curve_vba(
            name="solid",
            component="component1",
            material="PEC",
            curve="profile",
            thickness=1,
            twist_angle=0,
            taper_angle=0,
            delete_profile=True,
            profile=CST2022,
        )


def test_2022_extrude_relies_on_automatic_profile_consumption() -> None:
    generated = extrude_curve_vba(
        name="cut",
        component="antenna",
        material="PEC",
        curve="cut_profiles:cut_profile",
        thickness=1,
        twist_angle=0,
        taper_angle=0,
        delete_profile=True,
        profile=CST2022,
    )

    assert "Curve.DeleteCurve" not in _text(generated)
    assert generated.not_applied == {}


def test_2022_extrude_cannot_preserve_profile() -> None:
    generated = extrude_curve_vba(
        name="cut",
        component="antenna",
        material="PEC",
        curve="cut_profiles:cut_profile",
        thickness=1,
        twist_angle=0,
        taper_angle=0,
        delete_profile=False,
        profile=CST2022,
    )

    assert generated.not_applied == {"delete_profile": False}


def test_2022_rectangle_creates_container_without_post_execution_readback() -> None:
    text = _text(
        rectangle_vba(
            name="outline",
            curve="profiles",
            x_min="xmin",
            x_max="xmax",
            y_min=-1,
            y_max=1,
            profile=CST2022,
        )
    )

    assert 'Curve.NewCurve "profiles"' in text
    assert '.Xrange "xmin", "xmax"' in text
    assert 'SelectTreeItem("Curves\\profiles\\outline")' not in text
    assert "ReportError" not in text
    assert "Err.Raise" not in text


def test_2022_loft_omits_undocumented_minimize_twist() -> None:
    legacy = loft_vba(
        name="loft1",
        component="component1",
        material="PEC",
        tangency=0,
        minimize_twist=True,
        profile=CST2022,
    )
    modern = loft_vba(
        name="loft1",
        component="component1",
        material="PEC",
        tangency=0,
        minimize_twist=True,
        profile=CST2026,
    )

    assert ".Minimizetwist" not in _text(legacy)
    assert legacy.not_applied == {"minimize_twist": True}
    assert '.Minimizetwist "True"' in _text(modern)


def test_change_solver_type_uses_vba_sub_syntax_without_parentheses() -> None:
    text = _text(
        change_solver_type_vba(
            solver_type="HF Time Domain",
            profile=CST2022,
        )
    )

    assert text == 'ChangeSolverType "HF Time Domain"'
    assert "ChangeSolverType(" not in text


def test_change_solver_type_rejects_value_outside_2022_manual() -> None:
    with pytest.raises(ValidationError, match="ChangeSolverType 文档列出的合法值"):
        change_solver_type_vba(
            solver_type="HF Unknown Solver",
            profile=CST2022,
        )


def test_change_solver_type_returns_validation_error_before_history_submission(monkeypatch) -> None:
    monkeypatch.setattr(core_modeling, "detect_compatibility_profile", lambda: CST2022)
    monkeypatch.setattr(
        core_modeling,
        "_add_vba_history",
        lambda *_args, **_kwargs: (_ for _ in ()).throw(
            AssertionError("非法求解器类型不得提交 History")
        ),
    )

    result = core_modeling.change_solver_type("D:/project.cst", "HF Unknown Solver")

    assert result["status"] == "error"
    assert result["error_type"] == "validation_error"
    assert result["error"]["phase"] == "validation"


def test_2022_transform_rejects_destination() -> None:
    with pytest.raises(UnsupportedFeatureError):
        transform_vba(
            target_kind="Shape",
            name="component1:solid",
            transform_type="Rotate",
            center=("0", "0", "0"),
            plane_normal=("0", "0", "1"),
            destination="component2",
            profile=CST2022,
        )
