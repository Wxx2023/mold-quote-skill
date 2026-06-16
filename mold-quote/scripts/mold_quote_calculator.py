#!/usr/bin/env python3
"""Generate a factory-style mold quotation from JSON inputs."""

from __future__ import annotations

import argparse
import json
from datetime import date
from pathlib import Path
from typing import Any


REQUIRED_TOP_LEVEL = ("part", "mold", "hours", "extras")
REQUIRED_PART_FIELDS = ("name", "material", "size_mm", "weight_g")
REQUIRED_HOUR_FIELDS = (
    "design",
    "cam",
    "cnc_rough",
    "cnc_finish",
    "edm",
    "wire_cut",
    "grinding",
    "polishing",
    "fitting",
    "inspection",
)
VALID_MOLD_SIZES = {"small", "medium", "large"}


def money(value: float, currency: str) -> str:
    return f"{currency} {value:,.2f}"


def load_json(path: Path) -> dict[str, Any]:
    with path.open("r", encoding="utf-8") as f:
        return json.load(f)


def normalized_tonnage(value: Any) -> str:
    return str(value).strip().lower().replace(" ", "")


def require_mapping(value: Any, path: str) -> dict[str, Any]:
    if not isinstance(value, dict):
        raise ValueError(f"{path} must be an object.")
    return value


def require_fields(mapping: dict[str, Any], fields: tuple[str, ...], path: str) -> None:
    missing = [field for field in fields if field not in mapping]
    if missing:
        raise ValueError(f"{path} is missing required field(s): {', '.join(missing)}.")


def non_negative_number(mapping: dict[str, Any], key: str, path: str) -> float:
    if key not in mapping:
        raise ValueError(f"{path}.{key} is required.")
    value = mapping[key]
    if isinstance(value, bool):
        raise ValueError(f"{path}.{key} must be a number, not a boolean.")
    try:
        number = float(value)
    except (TypeError, ValueError) as exc:
        raise ValueError(f"{path}.{key} must be a number.") from exc
    if number < 0:
        raise ValueError(f"{path}.{key} must be non-negative.")
    return number


def validate_trial_machine(extras: dict[str, Any], pricing: dict[str, Any]) -> None:
    machine_rates = pricing["trial_machine_rates"]
    if extras.get("trial_hourly_rate_override") is not None:
        non_negative_number(extras, "trial_hourly_rate_override", "extras")
        return

    tonnage = normalized_tonnage(extras.get("trial_machine_tonnage") or machine_rates["default_tonnage"])
    if tonnage not in machine_rates:
        known = ", ".join(sorted(key for key in machine_rates if key.endswith("t")))
        raise ValueError(
            f"Unknown trial_machine_tonnage '{tonnage}'. Add it to trial_machine_rates "
            f"or set extras.trial_hourly_rate_override. Known tonnages: {known}."
        )


def validate_quote_input(data: dict[str, Any], pricing: dict[str, Any]) -> None:
    require_fields(data, REQUIRED_TOP_LEVEL, "input")
    part = require_mapping(data["part"], "part")
    mold = require_mapping(data["mold"], "mold")
    hours = require_mapping(data["hours"], "hours")
    extras = require_mapping(data["extras"], "extras")

    require_fields(part, REQUIRED_PART_FIELDS, "part")
    require_fields(hours, REQUIRED_HOUR_FIELDS, "hours")
    require_fields(mold, ("type", "mold_size", "cavities", "expected_life_shots", "complexity"), "mold")

    if str(mold["mold_size"]) not in VALID_MOLD_SIZES:
        raise ValueError(f"mold.mold_size must be one of: {', '.join(sorted(VALID_MOLD_SIZES))}.")
    if str(mold["complexity"]) not in pricing["complexity_multipliers"]:
        known = ", ".join(sorted(pricing["complexity_multipliers"]))
        raise ValueError(f"mold.complexity must be one of: {known}.")

    for key in ("weight_g",):
        non_negative_number(part, key, "part")
    for key in ("cavities", "expected_life_shots", "mold_base_weight_kg", "copper_weight_kg", "heat_treatment_weight_kg"):
        non_negative_number(mold, key, "mold")
    for key in REQUIRED_HOUR_FIELDS:
        non_negative_number(hours, key, "hours")
    non_negative_number(extras, "trial_hours", "extras")

    steel_items = mold.get("steel_items") or []
    if steel_items:
        if not isinstance(steel_items, list):
            raise ValueError("mold.steel_items must be a list.")
        for index, item in enumerate(steel_items):
            item = require_mapping(item, f"mold.steel_items[{index}]")
            require_fields(item, ("material", "weight_kg"), f"mold.steel_items[{index}]")
            material_rate_key(str(item["material"]), pricing)
            non_negative_number(item, "weight_kg", f"mold.steel_items[{index}]")
    else:
        require_fields(mold, ("steel", "core_cavity_weight_kg"), "mold")
        material_rate_key(str(mold["steel"]), pricing)
        non_negative_number(mold, "core_cavity_weight_kg", "mold")

    validate_trial_machine(extras, pricing)


def pick_standard_parts(mold: dict[str, Any], pricing: dict[str, Any]) -> float:
    parts = pricing["standard_parts"]
    mold_size = mold.get("mold_size", "medium")
    base_key = {
        "small": "basic_small",
        "medium": "basic_medium",
        "large": "basic_large",
    }.get(mold_size, "basic_medium")
    total = float(parts[base_key])
    total += float(parts["hot_runner_per_gate"]) * int(mold.get("hot_runner_gates", 0))
    total += float(parts["hydraulic_cylinder"]) * int(mold.get("hydraulic_cylinders", 0))
    total += float(parts["date_stamp"])
    total += float(parts["counter"])
    return total


def normalize_key(value: Any) -> str:
    return (
        str(value)
        .strip()
        .lower()
        .replace("（", "(")
        .replace("）", ")")
        .replace(" ", "")
        .replace("_", "")
        .replace("-", "")
    )


def material_rate_key(material: str, pricing: dict[str, Any]) -> str:
    material_rates = pricing["material_rates"]
    aliases = pricing.get("material_aliases", {})
    raw = str(material).strip()
    raw_lower = raw.lower()

    rate_lookup = {normalize_key(key): key for key in material_rates}
    alias_lookup = {normalize_key(key): value for key, value in aliases.items()}

    for candidate in (raw, raw_lower, f"{raw_lower}_per_kg"):
        if candidate in material_rates:
            return candidate
        normalized = normalize_key(candidate)
        if normalized in rate_lookup:
            return rate_lookup[normalized]

    normalized_raw = normalize_key(raw)
    if normalized_raw in alias_lookup:
        key = alias_lookup[normalized_raw]
        if key not in material_rates:
            raise ValueError(f"Material alias '{material}' points to missing rate key '{key}'.")
        return key

    raise ValueError(f"Unknown material '{material}'. Add it to material_rates or material_aliases.")


def steel_items_cost(mold: dict[str, Any], pricing: dict[str, Any]) -> float:
    items = mold.get("steel_items") or []
    if not items:
        materials = pricing["material_rates"]
        steel_key = material_rate_key(str(mold.get("steel", "718h")), pricing)
        return float(mold.get("core_cavity_weight_kg", 0)) * float(materials[steel_key])

    total = 0.0
    for item in items:
        key = material_rate_key(str(item["material"]), pricing)
        total += float(item.get("weight_kg", 0)) * float(pricing["material_rates"][key])
    return total


def steel_summary(mold: dict[str, Any]) -> str:
    items = mold.get("steel_items") or []
    if items:
        return "，".join(f"{item.get('name', '钢料')}：{item['material']}" for item in items)
    return str(mold.get("steel", "待确认"))


def wire_cut_cost(hours: dict[str, Any], data: dict[str, Any], pricing: dict[str, Any]) -> float:
    wire_cfg = pricing["wire_cut_rates"]
    wire_input = data.get("wire_cut", {})
    wire_type = wire_input.get("type") or wire_cfg.get("default_type", "middle")
    wire_type = str(wire_type).lower()
    rate_keys = {
        "fast": "fast_wire_hourly_rate",
        "middle": "middle_wire_hourly_rate",
        "slow": "slow_wire_hourly_rate",
    }
    if wire_type not in rate_keys:
        raise ValueError("wire_cut.type must be one of: fast, middle, slow.")
    rate_key = rate_keys[wire_type]
    difficulty = str(wire_input.get("difficulty", "normal")).lower()
    if difficulty not in wire_cfg["difficulty_multipliers"]:
        known = ", ".join(sorted(wire_cfg["difficulty_multipliers"]))
        raise ValueError(f"wire_cut.difficulty must be one of: {known}.")
    multiplier = float(wire_cfg["difficulty_multipliers"].get(difficulty, 1.0))
    return float(hours.get("wire_cut", 0)) * float(wire_cfg[rate_key]) * multiplier


def trial_cost(extras: dict[str, Any], pricing: dict[str, Any]) -> float:
    machine_rates = pricing["trial_machine_rates"]
    if extras.get("trial_hourly_rate_override") is not None:
        return float(extras.get("trial_hours", 0)) * float(extras["trial_hourly_rate_override"])
    tonnage = normalized_tonnage(extras.get("trial_machine_tonnage") or machine_rates["default_tonnage"])
    if tonnage not in machine_rates:
        known = ", ".join(sorted(key for key in machine_rates if key.endswith("t")))
        raise ValueError(
            f"Unknown trial_machine_tonnage '{tonnage}'. Add it to trial_machine_rates "
            f"or set extras.trial_hourly_rate_override. Known tonnages: {known}."
        )
    rate = float(machine_rates[tonnage])
    return float(extras.get("trial_hours", 0)) * rate


def pick_heat_treatment_cost(mold: dict[str, Any], pricing: dict[str, Any]) -> float:
    heat = pricing["heat_treatment"]
    treatment_type = str(mold.get("heat_treatment_type") or heat.get("default_type", "vacuum_quenching"))
    rate_key = {
        "vacuum_quenching": "vacuum_quenching_per_kg",
        "真空淬火": "vacuum_quenching_per_kg",
        "germany_vacuum": "germany_vacuum_heat_treatment_per_kg",
        "德国真空热处理": "germany_vacuum_heat_treatment_per_kg",
    }.get(treatment_type.lower(), "per_kg")
    return float(mold.get("heat_treatment_weight_kg", 0)) * float(heat[rate_key])


def surface_process_cost(extras: dict[str, Any], pricing: dict[str, Any]) -> float:
    pvd = extras.get("pvd") or {}
    if not pvd or pvd.get("enabled") is False:
        return 0.0

    process_key = {
        "regular": "pvd_regular",
        "常规": "pvd_regular",
        "high_precision": "pvd_high_precision",
        "高精": "pvd_high_precision",
    }.get(str(pvd.get("type", "regular")).lower(), "pvd_regular")
    process = pricing["surface_process_rates"][process_key]
    piece_cost = float(pvd.get("length_mm", 0)) * float(pvd.get("width_mm", 0)) * float(process["rate_by_length_width"])
    piece_cost = max(piece_cost, float(process["minimum_per_piece"]))
    return piece_cost * int(pvd.get("quantity", 1))


def calculate(data: dict[str, Any], pricing: dict[str, Any]) -> dict[str, Any]:
    validate_quote_input(data, pricing)
    mold = data["mold"]
    hours = data.get("hours", {})
    extras = data.get("extras", {})
    engineering = pricing["engineering_rates"]
    machining = pricing["machining_rates"]
    commercial = pricing["commercial"]

    materials = pricing["material_rates"]
    material_cost = (
        float(mold.get("mold_base_weight_kg", 0)) * float(materials["mold_base_per_kg"])
        + steel_items_cost(mold, pricing)
        + float(mold.get("copper_weight_kg", 0)) * float(materials["copper_per_kg"])
    )

    design_cost = float(hours.get("design", 0)) * float(engineering["design_hourly_rate"])
    cam_cost = float(hours.get("cam", 0)) * float(engineering["cam_hourly_rate"])
    inspection_cost = float(hours.get("inspection", 0)) * float(engineering["inspection_hourly_rate"])
    cnc_rough_cost = float(hours.get("cnc_rough", hours.get("cnc", 0))) * float(machining["cnc_rough_hourly_rate"])
    cnc_finish_cost = float(hours.get("cnc_finish", 0)) * float(machining["cnc_finish_hourly_rate"])
    edm_cost = float(hours.get("edm", 0)) * float(machining["edm_hourly_rate"])
    wire_cost = wire_cut_cost(hours, data, pricing)
    grinding_cost = float(hours.get("grinding", 0)) * float(machining["grinding_default_hourly_rate"])
    fitting_cost = float(hours.get("fitting", 0)) * float(machining["fitting_default_hourly_rate"])
    polishing_cost = float(hours.get("polishing", 0)) * float(machining["polishing_hourly_rate"])
    heat_treatment_cost = pick_heat_treatment_cost(mold, pricing)

    engineering_cost = design_cost + cam_cost + inspection_cost
    machining_cost = (
        cnc_rough_cost
        + cnc_finish_cost
        + edm_cost
        + wire_cost
        + grinding_cost
        + fitting_cost
        + polishing_cost
        + heat_treatment_cost
    )

    standard_parts_cost = pick_standard_parts(mold, pricing)
    machine_trial_cost = trial_cost(extras, pricing)
    texture_cost = float(machining["texture_base_fee"]) if extras.get("texture") else 0.0
    pvd_cost = surface_process_cost(extras, pricing)
    extra_cost = (
        float(extras.get("spare_parts_fee", 0))
        + float(extras.get("sample_fee", 0))
        + float(extras.get("packing_fee", 0))
        + float(extras.get("other_fee", 0))
    )

    direct_cost = (
        material_cost
        + engineering_cost
        + machining_cost
        + standard_parts_cost
        + machine_trial_cost
        + texture_cost
        + pvd_cost
        + extra_cost
    )
    complexity = str(mold.get("complexity", "normal"))
    multiplier = float(pricing["complexity_multipliers"].get(complexity, 1.12))
    if mold.get("export_mold"):
        multiplier *= float(pricing["complexity_multipliers"].get("export", 1.18))

    adjusted_cost = direct_cost * multiplier
    management = adjusted_cost * float(commercial["management_rate"])
    margin = (adjusted_cost + management) * float(commercial["profit_margin_rate"])
    subtotal = adjusted_cost + management + margin
    tax = subtotal * float(commercial["tax_rate"])
    total = subtotal + tax

    return {
        "material_cost": material_cost,
        "standard_parts_cost": standard_parts_cost,
        "design_cost": design_cost,
        "cam_cost": cam_cost,
        "inspection_cost": inspection_cost,
        "cnc_rough_cost": cnc_rough_cost,
        "cnc_finish_cost": cnc_finish_cost,
        "edm_cost": edm_cost,
        "wire_cut_cost": wire_cost,
        "grinding_cost": grinding_cost,
        "fitting_cost": fitting_cost,
        "polishing_cost": polishing_cost,
        "heat_treatment_cost": heat_treatment_cost,
        "engineering_cost": engineering_cost,
        "machining_cost": machining_cost,
        "trial_cost": machine_trial_cost,
        "texture_cost": texture_cost,
        "pvd_cost": pvd_cost,
        "extra_cost": extra_cost,
        "direct_cost": direct_cost,
        "complexity_multiplier": multiplier,
        "management": management,
        "margin": margin,
        "subtotal": subtotal,
        "tax": tax,
        "total": total,
    }


def assert_calibration(data: dict[str, Any], calc: dict[str, Any]) -> None:
    calibration = data.get("calibration")
    if not calibration:
        return

    basis = str(calibration.get("basis", "total"))
    field_by_basis = {
        "subtotal": "subtotal",
        "untaxed": "subtotal",
        "total": "total",
        "tax_included": "total",
    }
    if basis not in field_by_basis:
        raise ValueError("calibration.basis must be subtotal, untaxed, total, or tax_included.")

    target = float(calibration["target"])
    actual = float(calc[field_by_basis[basis]])
    tolerance_amount = float(calibration.get("tolerance_amount", 0))
    tolerance_rate = float(calibration.get("tolerance_rate", 0))
    tolerance = max(tolerance_amount, abs(target) * tolerance_rate)
    if abs(actual - target) > tolerance:
        raise ValueError(
            f"Calibration mismatch for {field_by_basis[basis]}: actual {actual:.2f}, "
            f"target {target:.2f}, tolerance {tolerance:.2f}."
        )


def lead_time(data: dict[str, Any], pricing: dict[str, Any]) -> str:
    mold = data["mold"]
    if mold.get("lead_time_text"):
        return str(mold["lead_time_text"])
    if mold.get("lead_time_days"):
        return f"{mold['lead_time_days']}天左右T0，最终以DFM确认及材料/标准件采购周期为准"
    table = pricing["lead_time_days"]
    if mold.get("export_mold") or mold.get("complexity") == "high_precision":
        days = table["export_or_high_precision"]
    elif mold.get("mold_size") == "large" or mold.get("complexity") == "complex":
        days = table["large_complex"]
    elif mold.get("mold_size") == "small" and mold.get("complexity") == "simple":
        days = table["small_simple"]
    else:
        days = table["medium_normal"]
    return f"{days}天左右T0，最终以DFM确认及材料/标准件采购周期为准"


def render_quote(data: dict[str, Any], pricing: dict[str, Any], calc: dict[str, Any]) -> str:
    quote = data.get("quote", {})
    part = data.get("part", {})
    mold = data.get("mold", {})
    extras = data.get("extras", {})
    commercial = pricing["commercial"]
    currency = pricing["factory"]["currency"]

    rows = [
        ("材料费", calc["material_cost"]),
        ("标准件/热流道/辅件", calc["standard_parts_cost"]),
        ("设计", calc["design_cost"]),
        ("CAM编程", calc["cam_cost"]),
        ("CNC粗加工", calc["cnc_rough_cost"]),
        ("CNC精加工", calc["cnc_finish_cost"]),
        ("EDM", calc["edm_cost"]),
        ("线切割", calc["wire_cut_cost"]),
        ("磨床", calc["grinding_cost"]),
        ("钳工/装配", calc["fitting_cost"]),
        ("抛光", calc["polishing_cost"]),
        ("热处理", calc["heat_treatment_cost"]),
        ("检验", calc["inspection_cost"]),
        ("试模机台", calc["trial_cost"]),
        ("晒纹/表面处理", calc["texture_cost"]),
        ("PVD/附加工艺", calc["pvd_cost"]),
        ("备件/样品/包装/其他", calc["extra_cost"]),
        ("直接成本", calc["direct_cost"]),
        ("复杂度调整后成本", calc["direct_cost"] * calc["complexity_multiplier"]),
        ("管理费", calc["management"]),
        ("利润", calc["margin"]),
        ("未税小计", calc["subtotal"]),
        ("税金", calc["tax"]),
        ("含税合计", calc["total"]),
    ]

    lines = [
        "# 模具报价单",
        "",
        f"- 客户：{quote.get('customer', '待填写')}",
        f"- 项目：{quote.get('project', part.get('name', '待填写'))}",
        f"- 报价编号：{quote.get('quote_no', '待填写')}",
        f"- 日期：{quote.get('date', date.today().isoformat())}",
        f"- 图纸版本：{part.get('drawing_revision', '待确认')}",
        "",
        "## 技术方案",
        "",
        f"- 产品：{part.get('name', '待确认')}，材料：{part.get('material', '待确认')}，尺寸：{part.get('size_mm', '待确认')} mm，重量：{part.get('weight_g', '待确认')} g",
        f"- 模具：{mold.get('type', 'mold')}，{mold.get('cavities', 1)}穴，钢料：{steel_summary(mold)}，寿命：{mold.get('expected_life_shots', '待确认')} shots",
        f"- 结构：滑块{mold.get('sliders', 0)}个，斜顶{mold.get('lifters', 0)}个，镶件{mold.get('inserts', 0)}个，流道：{mold.get('runner', '待确认')}",
        f"- 试模：{extras.get('trial_machine_tonnage', pricing['trial_machine_rates']['default_tonnage'])}，{extras.get('trial_hours', 0)}小时",
        f"- 表面：{part.get('surface', '待确认')}",
        f"- 交期：{lead_time(data, pricing)}",
        "",
        "## 价格明细",
        "",
        "| 项目 | 金额 |",
        "| --- | ---: |",
    ]
    lines.extend(f"| {name} | {money(value, currency)} |" for name, value in rows)
    lines.extend(
        [
            "",
            "## 报价包含",
            "",
            "- 模具设计、CAM编程、加工、装配、常规T0/T1试模及基础检测。",
            "- 常规标准件、模架、型芯型腔钢料、电极材料及报价中列明的表面处理。",
            "- 首次试模样件；样件数量、颜色和材料以双方确认为准。",
            "",
            "## 假设与不含项",
            "",
        ]
    )
    assumptions = data.get("assumptions") or []
    lines.extend(f"- {item}" for item in assumptions)
    lines.extend(
        [
            f"- 税率：{commercial['tax_rate']:.0%}；报价有效期：{pricing['factory']['quote_valid_days']}天。",
            f"- 付款方式：{commercial['payment_terms']}。",
            f"- 交付条款：{commercial['delivery_terms']}。",
            "",
            "## 待确认风险点",
            "",
            "- 客户最终3D/2D图纸、产品材料、外观面、纹理号、关键尺寸及验收标准。",
            "- CNC若需按面积/周长报价，需确认加工区域、余量、刀路和装夹次数。",
            "- 线切割需确认快丝/中丝/慢丝、周长、面积、圆孔、刀数和难度。",
            "- PVD需确认常规/高精、工件长宽、数量及是否按最低15元/件计费。",
            "- 若结构、钢料、热流道品牌、寿命、出口标准或交期要求变化，价格需重新评估。",
        ]
    )
    return "\n".join(lines) + "\n"


def main() -> None:
    parser = argparse.ArgumentParser(description="Generate a mold quotation markdown file.")
    parser.add_argument("--input", required=True, type=Path, help="Quotation input JSON.")
    parser.add_argument("--pricing", required=True, type=Path, help="Factory pricing config JSON.")
    parser.add_argument("--output", required=True, type=Path, help="Output markdown path.")
    args = parser.parse_args()

    data = load_json(args.input)
    pricing = load_json(args.pricing)
    calc = calculate(data, pricing)
    assert_calibration(data, calc)
    args.output.write_text(render_quote(data, pricing, calc), encoding="utf-8")
    print(f"Wrote {args.output}")


if __name__ == "__main__":
    main()
