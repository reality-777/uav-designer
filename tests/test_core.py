"""核心物理模型单元测试。"""
import unittest
import sys
sys.path.insert(0, ".")

from core.config import PRESETS, DEFAULT_PARAMS, PARAMS
from core.physics import solve, mass_breakdown, score_of, prop_clearance
from core.parts import PART_GROUPS, apply_variant, infer_parts, validate_catalog
from core.designer import design, parse_needs, normalize, repair


class TestPhysics(unittest.TestCase):

    def test_presets_all_flyable(self):
        for name, preset in PRESETS.items():
            r = solve(preset["params"])
            self.assertTrue(r["ok"], f"{name} 应当可起飞: {r['warnings']}")
            self.assertGreater(r["twr"], 1.0)
            self.assertGreater(r["endurance"], 0)

    def test_param_keys_match_registry(self):
        for name, preset in PRESETS.items():
            self.assertEqual(set(preset["params"]), set(PARAMS), f"{name} 参数键不全")

    def test_mass_increases_with_battery(self):
        p = dict(DEFAULT_PARAMS)
        base = mass_breakdown(p)["total"]
        p["capacity"] = 12000
        self.assertGreater(mass_breakdown(p)["total"], base)

    def test_bigger_prop_more_thrust(self):
        p = dict(DEFAULT_PARAMS)
        t1 = solve(p)["t_max"]
        p["prop_d"] = 7.0
        self.assertGreater(solve(p)["t_max"], t1)

    def test_overload_fails_honestly(self):
        p = dict(DEFAULT_PARAMS)
        p["payload"] = 2000
        p["capacity"] = 1000
        r = solve(p)
        self.assertFalse(r["ok"])
        self.assertTrue(any("推重比" in w for w in r["warnings"]))

    def test_racer_more_agile_than_camera(self):
        racer = solve(PRESETS["racer"]["params"])
        camera = solve(PRESETS["camera"]["params"])
        self.assertGreater(racer["agility"], camera["agility"])

    def test_score_range(self):
        self.assertGreaterEqual(score_of(3, 10, 80, 70), 0)
        self.assertLessEqual(score_of(3, 10, 80, 70), 100)

    def test_prop_overlap_rejected(self):
        """11 寸桨配 220mm 轴距 -> 桨盘干涉, 必须拒绝起飞。"""
        p = dict(DEFAULT_PARAMS)
        p["prop_d"] = 11.0
        gap, dia, overlap = prop_clearance(p)
        self.assertLess(gap, dia)
        r = solve(p)
        self.assertFalse(r["ok"])
        self.assertTrue(any("桨盘干涉" in w for w in r["warnings"]))

    def test_presets_no_prop_overlap(self):
        """三个预设都必须桨盘不干涉。"""
        for name, preset in PRESETS.items():
            _, _, overlap = prop_clearance(preset["params"])
            self.assertFalse(overlap, f"{name} 预设桨盘干涉")

    def test_motor_count_only_four_or_six(self):
        """电机数参数只允许 4/6, 与三维布局一致。"""
        _, _, lo, hi, step = PARAMS["n_motors"]
        allowed = list(range(lo, hi + 1, step))
        self.assertEqual(allowed, [4, 6])

    def test_arm_len_is_half_wheelbase(self):
        """支臂长默认等于轴距一半, 保证机臂几何一致。"""
        self.assertAlmostEqual(DEFAULT_PARAMS["arm_len"], DEFAULT_PARAMS["wheelbase"] / 2)
        for name, preset in PRESETS.items():
            p = preset["params"]
            self.assertAlmostEqual(p["arm_len"], p["wheelbase"] / 2, msg=name)


class TestPartRecombination(unittest.TestCase):

    def test_catalog_valid(self):
        self.assertEqual(validate_catalog(), [])

    def test_variant_writes_params(self):
        p = apply_variant(DEFAULT_PARAMS, "prop", "quad")
        self.assertEqual((p["blades"], p["prop_d"]), (4, 10.0))
        self.assertEqual(DEFAULT_PARAMS["blades"], 3, "不应修改入参")

    def test_infer_presets(self):
        self.assertEqual(infer_parts(PRESETS["racer"]["params"])["frame"], "plate")
        self.assertEqual(infer_parts(PRESETS["camera"]["params"])["battery"], "s6")
        self.assertEqual(infer_parts(PRESETS["cargo"]["params"])["frame"], "hex")

    def test_unmatched_group_is_custom(self):
        p = dict(DEFAULT_PARAMS)
        p["prop_pitch"] = 6.6
        self.assertIsNone(infer_parts(p)["prop"])

    def test_swapped_parts_change_performance(self):
        light = apply_variant(DEFAULT_PARAMS, "prop", "tri")
        heavy = apply_variant(DEFAULT_PARAMS, "prop", "quad")
        self.assertGreater(solve(heavy)["t_max"], solve(light)["t_max"])

    def test_frame_style_is_pure_geometry(self):
        """机架构型只换碳板几何，不改轴距/电机数，也不改变气动指标。"""
        p = apply_variant(DEFAULT_PARAMS, "frame", "hex")
        self.assertEqual(p, DEFAULT_PARAMS)
        self.assertEqual(infer_parts(p, "hex")["frame"], "hex")
        self.assertEqual(infer_parts(p)["frame"], "plate")
        self.assertEqual(solve(p)["t_max"], solve(DEFAULT_PARAMS)["t_max"])


class TestDesigner(unittest.TestCase):

    def test_needs_recognized(self):
        goals = [g for g, _, _ in parse_needs("轻量化，以飞行拍摄功能为主")]
        self.assertIn("light", goals)
        self.assertIn("camera", goals)

    def test_emphasis_boost(self):
        plain = dict((g, w) for g, w, _ in parse_needs("航拍和竞速"))
        focus = dict((g, w) for g, w, _ in parse_needs("航拍为主，也要竞速"))
        self.assertGreater(focus["camera"], plain["camera"])

    def test_negation_skipped(self):
        self.assertEqual([g for g, _, _ in parse_needs("不需要载重，只要轻量化")], ["light"])

    def test_light_camera_combo(self):
        r = design("轻量化，以飞行拍摄功能为主")
        self.assertTrue(r["flyable"], r["metrics"]["warnings"])
        self.assertGreater(r["params"]["payload"], 0)   # 拍摄需要带相机
        self.assertLess(r["params"]["capacity"], 5000)  # 轻量化压电池

    def test_all_goals_produce_flyable_designs(self):
        texts = ["轻量化", "航拍拍摄", "长续航", "载重1kg运输", "竞速穿越",
                 "稳定抗风", "低成本便宜", "静音低噪", "随便什么都可以",
                 "稳定抗风还要能拍视频", "安静但也要载重500g"]
        for t in texts:
            with self.subTest(text=t):
                r = design(t)
                self.assertTrue(r["flyable"], (t, r["metrics"]["warnings"], r["params"]))
                self.assertTrue(0 <= r["metrics"]["score"] <= 100)
                self.assertTrue(r["summary"] and r["tactics"] and r["pros"] and r["cons"])

    def test_numeric_override_payload(self):
        r = design("我要载重1kg运输货物")
        self.assertEqual(r["params"]["payload"], 1000)
        self.assertEqual(r["params"]["n_motors"], 6)

    def test_conflict_is_explained(self):
        r = design("又要轻量化又要重载运输")
        self.assertTrue(any("冲突" in c for c in r["cons"]))

    def test_repair_enforces_invariants(self):
        p = repair(dict(wheelbase=150, arm_len=75, prop_d=11, n_motors=4,
                        prop_pitch=4, kv=2600, voltage=25.2, capacity=12000,
                        payload=2000, blades=4))
        self.assertEqual(p["arm_len"], p["wheelbase"] / 2)
        self.assertIn(p["n_motors"], (4, 6))
        self.assertTrue(solve(p)["ok"])


if __name__ == "__main__":
    unittest.main(verbosity=2)
