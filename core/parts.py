"""零件货架与重组：每个选项是一整组参数，选中即写入参数并重建机体。

其中 geometry=True 的组（机架构型）只改变三维碳板几何，不写入任何气动/结构参数，
也不切换整机外形类别，与 web/index.html 的 PART_GROUPS 逐键同构。
"""

from .config import PARAMS

PART_GROUPS = {
    "frame": {
        "name": "机架构型（板型）",
        "geometry": True,
        "opts": {
            "plate": {"name": "平板碳板", "params": {}},
            "xframe": {"name": "X型交叉碳板", "params": {}},
            "hex": {"name": "六边形碳板", "params": {}},
        },
    },
    "motor": {
        "name": "电机型号",
        "opts": {
            "std": {"name": "标准 2400KV", "params": {"kv": 2400}},
            "power": {"name": "暴力 2600KV", "params": {"kv": 2600}},
            "cruise": {"name": "巡航 1000KV", "params": {"kv": 1000}},
            "heavy": {"name": "重载 800KV", "params": {"kv": 800}},
        },
    },
    "prop": {
        "name": "螺旋桨",
        "opts": {
            "tri": {"name": "三叶 5in", "params": {"blades": 3, "prop_d": 5.0, "prop_pitch": 4.3}},
            "duo": {"name": "双叶 8in", "params": {"blades": 2, "prop_d": 8.0, "prop_pitch": 4.5}},
            "quad": {"name": "四叶 10in", "params": {"blades": 4, "prop_d": 10.0, "prop_pitch": 5.0}},
        },
    },
    "battery": {
        "name": "电池包",
        "opts": {
            "s4": {"name": "4S 1300", "params": {"voltage": 14.8, "capacity": 1300}},
            "s6": {"name": "6S 5000", "params": {"voltage": 22.2, "capacity": 5000}},
            "s6p": {"name": "6S 10000", "params": {"voltage": 22.2, "capacity": 10000}},
        },
    },
    "payload": {
        "name": "任务载荷",
        "opts": {
            "none": {"name": "空载", "params": {"payload": 0}},
            "cam": {"name": "云台相机", "params": {"payload": 400}},
            "cargo": {"name": "货运舱", "params": {"payload": 1200}},
        },
    },
}


def default_frame_style(params):
    """按当前参数给出默认碳板板型（与前端 defaultFrameStyle 同构）。"""
    if params.get("n_motors") == 6 or params.get("wheelbase", 0) >= 500:
        return "hex"
    if params.get("wheelbase", 0) >= 300:
        return "xframe"
    return "plate"


def apply_variant(params, group, key):
    """换零件：返回写入该零件参数后的新参数字典（不修改入参）。

    纯几何组（如机架构型）不写入参数，只改变三维碳板形态。
    """
    if group not in PART_GROUPS:
        raise KeyError(f"未知零件组: {group}")
    cfg = PART_GROUPS[group]
    opts = cfg["opts"]
    if key not in opts:
        raise KeyError(f"未知零件型号: {group}/{key}")
    out = dict(params)
    if not cfg.get("geometry"):
        out.update(opts[key]["params"])
    return out


def infer_parts(params, frame_style=None):
    """由当前参数反推各零件型号；对不上的组返回 None（即自定义重组）。

    frame_style 显式指定时优先，否则按参数给出默认板型。
    """
    out = {}
    for group, cfg in PART_GROUPS.items():
        if cfg.get("geometry"):
            out[group] = frame_style or default_frame_style(params)
            continue
        out[group] = next(
            (
                key
                for key, opt in cfg["opts"].items()
                if all(abs(float(params.get(k, 0)) - float(v)) < 1e-6 for k, v in opt["params"].items())
            ),
            None,
        )
    return out


def validate_catalog():
    """零件目录自检：所有选项的参数键必须在主参数表内，且落在合法区间。"""
    problems = []
    for group, cfg in PART_GROUPS.items():
        for key, opt in cfg["opts"].items():
            for k, v in opt["params"].items():
                if k not in PARAMS:
                    problems.append(f"{group}/{key}: 未注册参数 {k}")
                    continue
                _, _, lo, hi, _ = PARAMS[k]
                if v < lo or v > hi:
                    problems.append(f"{group}/{key}: {k}={v} 超出 [{lo},{hi}]")
    return problems
