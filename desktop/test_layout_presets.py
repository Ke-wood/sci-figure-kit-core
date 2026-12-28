import math
import re
import unittest
from copy import deepcopy

from layout_model import new_layout, validate_layout
from layout_presets import PRESETS, apply_preset


class LayoutPresetsTestCase(unittest.TestCase):
    def assertChineseValueError(self, function, *args):
        with self.assertRaises(ValueError) as caught:
            function(*args)
        self.assertRegex(str(caught.exception), r"[\u4e00-\u9fff]")

    def layout_with(self, graphs):
        item = new_layout()
        item.update(
            id="layout-1",
            kind="layout",
            name="Figure 1",
        )
        item["panels"] = [
            {
                "graph": graph,
                "x": 10 + index * 3,
                "y": 20 + index * 2,
                "w": 30,
                "h": 25,
            }
            for index, graph in enumerate(graphs)
        ]
        return item

    def validate_result(self, item, result):
        ids = {panel["graph"]: "graph" for panel in item["panels"]}
        merged = dict(item)
        merged.update(result)
        validate_layout(merged, ids)

    def assert_inside_with_margins(self, result, margin=4.0):
        width = result["width"]
        height = result["height"]
        for panel in result["panels"]:
            self.assertGreaterEqual(panel["x"], margin - 1e-9)
            self.assertGreaterEqual(panel["y"], margin - 1e-9)
            self.assertLessEqual(panel["x"] + panel["w"], width - margin + 1e-9)
            self.assertLessEqual(panel["y"] + panel["h"], height - margin + 1e-9)
            self.assertGreaterEqual(panel["w"], 30.0 - 1e-9)
            self.assertGreaterEqual(panel["h"], 25.0 - 1e-9)

    def assert_no_overlap(self, result):
        panels = result["panels"]
        for first_index, first in enumerate(panels):
            for second in panels[first_index + 1:]:
                overlap_x = (
                    min(first["x"] + first["w"], second["x"] + second["w"])
                    - max(first["x"], second["x"])
                )
                overlap_y = (
                    min(first["y"] + first["h"], second["y"] + second["h"])
                    - max(first["y"], second["y"])
                )
                self.assertFalse(overlap_x > 1e-9 and overlap_y > 1e-9)


class PresetTableTests(LayoutPresetsTestCase):
    def test_ordered_keys_and_chinese_names(self):
        self.assertEqual(
            list(PRESETS),
            ["single", "double", "hero", "quad", "six"],
        )
        for name in PRESETS.values():
            self.assertIsInstance(name, str)
            self.assertRegex(name, r"[\u4e00-\u9fff]")


class ApplyPresetContractTests(LayoutPresetsTestCase):
    def test_unknown_key_and_invalid_inputs_raise_chinese_value_error(self):
        item = self.layout_with([])
        for key in ("unknown", None, 1, []):
            with self.subTest(key=key):
                self.assertChineseValueError(apply_preset, item, key)

        for bad_item in (None, [], "layout", 1):
            with self.subTest(item=bad_item):
                self.assertChineseValueError(apply_preset, bad_item, "single")

        missing = new_layout()
        missing.pop("panels")
        self.assertChineseValueError(apply_preset, missing, "single")

        for panels in (None, (), "panels", {}):
            invalid = new_layout()
            invalid["panels"] = panels
            with self.subTest(panels=panels):
                self.assertChineseValueError(apply_preset, invalid, "single")

        for panel in (None, [], {}, {"x": 0, "y": 0, "w": 30, "h": 25}):
            invalid = new_layout()
            invalid["panels"] = [panel]
            with self.subTest(panel=panel):
                self.assertChineseValueError(apply_preset, invalid, "single")

    def test_invalid_gap_raises_chinese_value_error(self):
        item = self.layout_with(["g1", "g2"])
        for gap in (-1, -0.1, True, False, "4", None, math.nan, math.inf, -math.inf):
            with self.subTest(gap=gap):
                self.assertChineseValueError(
                    apply_preset,
                    item,
                    "double",
                    gap,
                )

    def test_returns_only_geometry_and_does_not_mutate_input(self):
        item = self.layout_with(["g3", "g1", "g3", "g2"])
        before = deepcopy(item)
        result = apply_preset(item, "quad")

        self.assertEqual(set(result), {"width", "height", "panels"})
        self.assertEqual(item, before)
        self.assertEqual(
            [panel["graph"] for panel in result["panels"]],
            ["g3", "g1", "g3", "g2"],
        )
        for panel in result["panels"]:
            self.assertEqual(set(panel), {"graph", "x", "y", "w", "h"})
        self.assertIsNot(result["panels"], item["panels"])
        for old, new in zip(item["panels"], result["panels"]):
            self.assertIsNot(old, new)

    def test_all_successful_results_validate_with_layout_model(self):
        cases = (
            ("single", 0),
            ("double", 0),
            ("single", 3),
            ("double", 5),
            ("hero", 3),
            ("quad", 4),
            ("six", 6),
        )
        for key, count in cases:
            graphs = [f"g{index % 3}" for index in range(count)]
            item = self.layout_with(graphs)
            with self.subTest(key=key, count=count):
                result = apply_preset(item, key)
                self.validate_result(item, result)
                self.assertEqual(
                    [panel["graph"] for panel in result["panels"]],
                    graphs,
                )


class AdaptivePresetTests(LayoutPresetsTestCase):
    def test_empty_single_and_double_set_valid_dimensions(self):
        for key, expected_width in (("single", 85.0), ("double", 180.0)):
            item = self.layout_with([])
            with self.subTest(key=key):
                result = apply_preset(item, key)
                self.assertEqual(result["width"], expected_width)
                self.assertEqual(result["panels"], [])
                self.assertGreaterEqual(result["height"], 40.0)
                self.assertLessEqual(result["height"], 360.0)
                self.validate_result(item, result)

    def test_single_is_one_column_with_margins_and_gaps(self):
        item = self.layout_with(["g1", "g2", "g3"])
        result = apply_preset(item, "single", gap=5)

        self.assertEqual(result["width"], 85.0)
        self.assertEqual(len(result["panels"]), 3)
        self.assert_inside_with_margins(result)
        self.assert_no_overlap(result)

        panels = result["panels"]
        self.assertTrue(all(panel["x"] == panels[0]["x"] for panel in panels))
        self.assertTrue(all(panel["w"] == panels[0]["w"] for panel in panels))
        for upper, lower in zip(panels, panels[1:]):
            self.assertAlmostEqual(
                lower["y"] - (upper["y"] + upper["h"]),
                5.0,
            )
        self.assertAlmostEqual(
            result["height"] - (panels[-1]["y"] + panels[-1]["h"]),
            4.0,
        )

    def test_double_adapts_rows_and_preserves_order(self):
        graphs = ["g2", "g1", "g2", "g3", "g1"]
        item = self.layout_with(graphs)
        result = apply_preset(item, "double", gap=4)

        self.assertEqual(result["width"], 180.0)
        self.assertEqual(
            [panel["graph"] for panel in result["panels"]],
            graphs,
        )
        self.assert_inside_with_margins(result)
        self.assert_no_overlap(result)

        panels = result["panels"]
        left_x = panels[0]["x"]
        right_x = panels[1]["x"]
        self.assertAlmostEqual(right_x - (left_x + panels[0]["w"]), 4.0)
        self.assertEqual(
            [panel["x"] for panel in panels],
            [left_x, right_x, left_x, right_x, left_x],
        )

        first_row_y = panels[0]["y"]
        second_row_y = panels[2]["y"]
        third_row_y = panels[4]["y"]
        self.assertAlmostEqual(
            second_row_y - (first_row_y + panels[0]["h"]),
            4.0,
        )
        self.assertAlmostEqual(
            third_row_y - (second_row_y + panels[0]["h"]),
            4.0,
        )

    def test_adaptive_presets_raise_instead_of_truncating(self):
        single = self.layout_with([f"g{index}" for index in range(6)])
        self.assertChineseValueError(apply_preset, single, "single")

        double = self.layout_with([f"g{index}" for index in range(11)])
        self.assertChineseValueError(apply_preset, double, "double")

    def test_large_gap_raises_when_cells_or_page_cannot_fit(self):
        double = self.layout_with(["g1", "g2"])
        self.assertChineseValueError(
            apply_preset,
            double,
            "double",
            120,
        )

        single = self.layout_with(["g1", "g2"])
        self.assertChineseValueError(
            apply_preset,
            single,
            "single",
            400,
        )


class FixedPresetTests(LayoutPresetsTestCase):
    def test_hero_has_one_wide_upper_panel_and_two_lower_panels(self):
        item = self.layout_with(["g3", "g1", "g2"])
        result = apply_preset(item, "hero", gap=6)

        self.assertEqual(result["width"], 180.0)
        self.assert_inside_with_margins(result)
        self.assert_no_overlap(result)
        upper, lower_left, lower_right = result["panels"]
        self.assertEqual(
            [panel["graph"] for panel in result["panels"]],
            ["g3", "g1", "g2"],
        )
        self.assertAlmostEqual(upper["w"], lower_left["w"] * 2 + 6.0)
        self.assertAlmostEqual(lower_left["h"], lower_right["h"])
        self.assertAlmostEqual(lower_left["y"], lower_right["y"])
        self.assertAlmostEqual(
            lower_left["y"] - (upper["y"] + upper["h"]),
            6.0,
        )
        self.assertAlmostEqual(
            lower_right["x"] - (lower_left["x"] + lower_left["w"]),
            6.0,
        )

    def test_quad_is_two_by_two_with_adjustable_gap(self):
        item = self.layout_with(["g4", "g1", "g3", "g2"])
        result = apply_preset(item, "quad", gap=8)

        self.assertEqual(result["width"], 180.0)
        self.assert_inside_with_margins(result)
        self.assert_no_overlap(result)
        panels = result["panels"]
        self.assertEqual(
            [panel["graph"] for panel in panels],
            ["g4", "g1", "g3", "g2"],
        )
        self.assertAlmostEqual(panels[1]["x"] - (panels[0]["x"] + panels[0]["w"]), 8.0)
        self.assertAlmostEqual(panels[2]["y"] - (panels[0]["y"] + panels[0]["h"]), 8.0)
        self.assertAlmostEqual(panels[0]["x"], panels[2]["x"])
        self.assertAlmostEqual(panels[1]["x"], panels[3]["x"])
        self.assertAlmostEqual(panels[0]["y"], panels[1]["y"])
        self.assertAlmostEqual(panels[2]["y"], panels[3]["y"])

    def test_six_is_two_columns_by_three_rows(self):
        item = self.layout_with([f"g{index}" for index in range(6)])
        result = apply_preset(item, "six")

        self.assertEqual(result["width"], 180.0)
        self.assertEqual(len(result["panels"]), 6)
        self.assert_inside_with_margins(result)
        self.assert_no_overlap(result)
        panels = result["panels"]
        self.assertEqual(
            [panel["graph"] for panel in panels],
            [f"g{index}" for index in range(6)],
        )
        self.assertAlmostEqual(panels[0]["x"], panels[2]["x"])
        self.assertAlmostEqual(panels[1]["x"], panels[3]["x"])
        for row in (1, 2):
            above = panels[(row - 1) * 2]
            below = panels[row * 2]
            self.assertAlmostEqual(below["y"] - (above["y"] + above["h"]), 4.0)

    def test_fixed_presets_reject_any_other_panel_count(self):
        cases = (
            ("hero", (0, 1, 2, 4)),
            ("quad", (0, 1, 3, 5)),
            ("six", (0, 1, 5, 7)),
        )
        for key, counts in cases:
            for count in counts:
                item = self.layout_with([f"g{index}" for index in range(count)])
                with self.subTest(key=key, count=count):
                    self.assertChineseValueError(apply_preset, item, key)


if __name__ == "__main__":
    unittest.main()
