from cst_runtime.core.modeling import _material_mtd_path, _material_vba_lines


def test_material_mtd_path_points_to_skill_reference_library() -> None:
    mtd_path = _material_mtd_path("FR-4 (loss free)")

    assert mtd_path.name == "FR-4 (loss free).mtd"
    assert mtd_path.parent.name == "Materials"
    assert mtd_path.parent.parent.name == "references"
    assert mtd_path.is_file()


def test_material_vba_uses_only_definition_section() -> None:
    mtd_content = _material_mtd_path("FR-4 (loss free)").read_text(encoding="utf-8")

    lines = _material_vba_lines("FR-4 (loss free)", mtd_content)

    assert lines[:3] == [
        "With Material",
        "    .Reset",
        '    .Name "FR-4 (loss free)"',
    ]
    assert "    .FrqType \"all\"" in lines
    assert "    .Create" in lines
    assert lines[-1] == "End With"
    assert "FrqType: all" not in lines
    assert "EM(HF) properties measured @ 10GHz" not in lines


def test_define_uses_documented_mu_method(monkeypatch):
    """手册 Material 对象方法为 .Mu（GetMu 查询），不得出现未文档化的 .Mue。"""
    from cst_runtime.lib import materials
    from cst_runtime.lib.contracts import success_result

    captured = {}

    def fake_add_to_history(project_path, vba, history_name):
        captured["vba"] = vba
        return success_result()

    monkeypatch.setattr(materials, "_add_to_history", fake_add_to_history)

    result = materials.define(
        "C:/work/working.cst",
        name="FR4",
        epsilon=4.3,
        mue=1.2,
        tan_d=0.02,
    )

    assert result["status"] == "success"
    vba = captured["vba"]
    assert ".Mu 1.2" in vba
    assert ".Mue" not in vba
    assert ".Epsilon 4.3" in vba


def test_define_supports_broadband_loss_units_frq_type_and_display(monkeypatch):
    from cst_runtime.lib import materials
    from cst_runtime.lib.contracts import success_result

    captured = {}

    def fake_add_to_history(project_path, vba, history_name):
        captured["vba"] = vba
        captured["history_name"] = history_name
        return success_result()

    monkeypatch.setattr(materials, "_add_to_history", fake_add_to_history)

    result = materials.define(
        "C:/work/working.cst",
        name="RO4350B",
        epsilon=3.48,
        mue=1.0,
        tan_d=0.0037,
        tan_d_freq=10.0,
        transparency=15,
        tan_d_model="ConstTanD",
        const_tan_d_strategy_eps="AutomaticOrder",
        const_tan_d_model_order_eps=1,
        sigma=0.0,
        material_units={
            "Frequency": "GHz",
            "Geometry": "mm",
            "Time": "ns",
            "Temperature": "Kelvin",
        },
        frq_type="all",
        material_type="Normal",
        folder="Substrates",
        colour=(0.94, 0.82, 0.76),
        wireframe=False,
        reflection=False,
        allow_outline=True,
        transparent_outline=False,
    )

    assert result["status"] == "success"
    vba = captured["vba"]
    for expected in (
        '.Name "RO4350B"',
        '.Folder "Substrates"',
        '.FrqType "all"',
        '.Type "Normal"',
        '.MaterialUnit "Frequency", "GHz"',
        '.MaterialUnit "Geometry", "mm"',
        '.MaterialUnit "Time", "ns"',
        '.MaterialUnit "Temperature", "Kelvin"',
        ".Epsilon 3.48",
        ".Mu 1.0",
        ".Sigma 0.0",
        ".TanD 0.0037",
        ".TanDFreq 10.0",
        '.TanDGiven "True"',
        '.TanDModel "ConstTanD"',
        '.SetConstTanDStrategyEps "AutomaticOrder"',
        '.ConstTanDModelOrderEps "1"',
        '.Colour "0.94", "0.82", "0.76"',
        '.Wireframe "False"',
        '.Reflection "False"',
        '.Allowoutline "True"',
        '.Transparentoutline "False"',
        ".Transparency 15",
    ):
        assert expected in vba


def test_define_conductivity_only_sets_tan_d_given_false(monkeypatch):
    from cst_runtime.lib import materials
    from cst_runtime.lib.contracts import success_result

    captured = {}

    def fake_add_to_history(project_path, vba, history_name):
        captured["vba"] = vba
        return success_result()

    monkeypatch.setattr(materials, "_add_to_history", fake_add_to_history)

    result = materials.define(
        "C:/work/working.cst",
        name="ConductiveDielectric",
        epsilon=4.0,
        sigma=0.25,
    )

    assert result["status"] == "success"
    assert ".Sigma 0.25" in captured["vba"]
    assert '.TanDGiven "False"' in captured["vba"]


def test_define_supports_djordjevic_sarkar_and_rejects_conflicts(monkeypatch):
    from cst_runtime.lib import materials
    from cst_runtime.lib.contracts import success_result

    captured = {}

    def fake_add_to_history(project_path, vba, history_name):
        captured["vba"] = vba
        return success_result()

    monkeypatch.setattr(materials, "_add_to_history", fake_add_to_history)

    ok = materials.define(
        "C:/work/working.cst",
        name="DS_Sub",
        epsilon=3.6,
        tan_d=0.004,
        tan_d_freq=10.0,
        const_tan_d_strategy_eps="DjordjevicSarkar",
        djordjevic_sarkar_upper_freq_eps=100.0,
    )
    assert ok["status"] == "success"
    assert '.TanDModel "ConstTanD"' in captured["vba"]
    assert '.SetConstTanDStrategyEps "DjordjevicSarkar"' in captured["vba"]
    assert '.DjordjevicSarkarUpperFreqEps "100.0"' in captured["vba"]

    # Positive sigma conflicting with tan_d without explicit tan_d_given
    conflict = materials.define(
        "C:/work/working.cst",
        name="ConflictMat",
        epsilon=4.0,
        tan_d=0.02,
        sigma=0.5,
    )
    assert conflict["status"] == "error"
    assert conflict["error_type"] == "validation_error"

    # ConstSigma with ConstTanD strategy rejected
    bad_model = materials.define(
        "C:/work/working.cst",
        name="BadModel",
        epsilon=4.0,
        tan_d=0.02,
        tan_d_freq=10.0,
        tan_d_model="ConstSigma",
        const_tan_d_strategy_eps="AutomaticOrder",
    )
    assert bad_model["status"] == "error"
    assert bad_model["error_type"] == "validation_error"

    # Invalid colour channel rejected
    bad_colour = materials.define(
        "C:/work/working.cst",
        name="BadColour",
        colour=(1.5, 0.0, 0.0),
    )
    assert bad_colour["status"] == "error"
    assert bad_colour["error_type"] == "validation_error"
