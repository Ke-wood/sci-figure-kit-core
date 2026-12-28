import math
import unittest
from copy import deepcopy

from layout_model import add_panel, grid_panels, new_layout, validate_layout


class LayoutTestCase(unittest.TestCase):
    def assertChineseValueError(self, function, *args):
        with self.assertRaises(ValueError) as caught:
            function(*args)
        self.assertRegex(str(caught.exception), r"[\u4e00-\u9fff]")

    def layout_with(self, panels):
        item = new_layout()
        item["panels"] = deepcopy(panels)
        return item


class NewLayoutTests(LayoutTestCase):
    def test_defaults_and_fresh_containers(self):
        first = new_layout()
        second = new_layout()
        self.assertEqual(first, {
            "width": 180.0,
            "height": 150.0,
            "dpi": 300,
            "labels": True,
            "panels": [],
            "uniform": {},
        })
        self.assertIsNot(first["panels"], second["panels"])
        self.assertIsNot(first["uniform"], second["uniform"])


class ValidateLayoutTests(LayoutTestCase):
    def test_accepts_default_and_metadata_and_repeated_graphs(self):
        ids = {"g1": "graph", "g2": "graph", "t1": "table"}
        validate_layout(new_layout(), ids)
        item = self.layout_with([
            {"graph": "g1", "x": 0, "y": 0, "w": 30, "h": 25},
            {"graph": "g1", "x": 150, "y": 125, "w": 30, "h": 25},
            {"graph": "g2", "x": 45.5, "y": 40.25, "w": 89.5, "h": 59.75},
        ])
        item.update(id="layout-1", kind="layout", name="Figure 1")
        item["uniform"] = {
            "family": "Arial",
            "font_pt": 8.5,
            "stroke_pt": 0.75,
        }
        validate_layout(item, ids)

    def test_rejects_invalid_root_and_fields(self):
        ids = {"g1": "graph"}
        for item in (None, [], "layout", 1):
            with self.subTest(item=item):
                self.assertChineseValueError(validate_layout, item, ids)

        missing = self.layout_with([])
        missing.pop("panels")
        self.assertChineseValueError(validate_layout, missing, ids)

        extra = self.layout_with([])
        extra["unknown"] = True
        self.assertChineseValueError(validate_layout, extra, ids)
        self.assertChineseValueError(validate_layout, new_layout(), [])

    def test_rejects_invalid_dimensions_dpi_and_pixel_limit(self):
        invalid = (
            {"width": 49.9},
            {"width": 300.1},
            {"height": 39.9},
            {"height": 360.1},
            {"width": True},
            {"height": "150"},
            {"width": math.nan},
            {"height": math.inf},
            {"dpi": 200},
            {"dpi": 300.0},
            {"dpi": True},
        )
        for changes in invalid:
            item = new_layout()
            item.update(changes)
            with self.subTest(changes=changes):
                self.assertChineseValueError(validate_layout, item, {})

        too_large = new_layout()
        too_large.update(width=300.0, height=360.0, dpi=600)
        self.assertChineseValueError(validate_layout, too_large, {})

    def test_rejects_invalid_labels_and_uniform(self):
        for value in (None, 0, 1, "True"):
            item = new_layout()
            item["labels"] = value
            with self.subTest(labels=value):
                self.assertChineseValueError(validate_layout, item, {})

        for value in (None, [], "Arial"):
            item = new_layout()
            item["uniform"] = value
            with self.subTest(uniform=value):
                self.assertChineseValueError(validate_layout, item, {})

        invalid_uniform = (
            {"dpi": 300},
            {"family": "Arial", "extra": 1},
            {"family": "Unknown"},
            {"font_pt": 4},
            {"stroke_pt": math.nan},
        )
        for value in invalid_uniform:
            item = new_layout()
            item["uniform"] = value
            with self.subTest(uniform=value):
                self.assertChineseValueError(validate_layout, item, {})

    def test_rejects_invalid_panel_container_and_count(self):
        item = new_layout()
        item["panels"] = None
        self.assertChineseValueError(validate_layout, item, {})

        panel = {"graph": "g1", "x": 0, "y": 0, "w": 30, "h": 25}
        item["panels"] = [dict(panel) for _ in range(25)]
        self.assertChineseValueError(validate_layout, item, {"g1": "graph"})

    def test_rejects_invalid_panel_shape_and_reference(self):
        ids = {"g1": "graph", "table": "table", "analysis": "analysis"}
        valid = {"graph": "g1", "x": 0, "y": 0, "w": 30, "h": 25}
        invalid_panels = (
            None,
            [],
            {"graph": "g1"},
            {**valid, "extra": 1},
            {key: value for key, value in valid.items() if key != "x"},
            {**valid, "graph": "missing"},
            {**valid, "graph": "table"},
            {**valid, "graph": "analysis"},
            {**valid, "graph": None},
            {**valid, "graph": []},
            {**valid, "graph": 1},
        )
        for panel in invalid_panels:
            item = self.layout_with([panel])
            with self.subTest(panel=panel):
                self.assertChineseValueError(validate_layout, item, ids)

    def test_rejects_invalid_panel_numbers_sizes_and_bounds(self):
        ids = {"g1": "graph"}
        valid = {"graph": "g1", "x": 0, "y": 0, "w": 30, "h": 25}
        invalid_numbers = (
            True,
            False,
            None,
            "0",
            math.nan,
            math.inf,
            -math.inf,
        )
        for key in ("x", "y", "w", "h"):
            for value in invalid_numbers:
                panel = {**valid, key: value}
                with self.subTest(key=key, value=value):
                    self.assertChineseValueError(
                        validate_layout,
                        self.layout_with([panel]),
                        ids,
                    )

        invalid_geometry = (
            {**valid, "w": 29.999},
            {**valid, "h": 24.999},
            {**valid, "x": -0.001},
            {**valid, "y": -0.001},
            {**valid, "x": 150.001, "w": 30},
            {**valid, "y": 125.001, "h": 25},
        )
        for panel in invalid_geometry:
            with self.subTest(panel=panel):
                self.assertChineseValueError(
                    validate_layout,
                    self.layout_with([panel]),
                    ids,
                )


class AddPanelTests(LayoutTestCase):
    def test_starts_from_empty_cells_in_two_by_two_grid(self):
        item = new_layout()
        panels = []
        for _ in range(4):
            panels = add_panel(item, "g1")
            item["panels"] = [dict(panel) for panel in panels]
        self.assertEqual(
            [(p["x"], p["y"], p["w"], p["h"]) for p in panels],
            [
                (0.0, 0.0, 90.0, 75.0),
                (90.0, 0.0, 90.0, 75.0),
                (0.0, 75.0, 90.0, 75.0),
                (90.0, 75.0, 90.0, 75.0),
            ],
        )
        self.assertChineseValueError(add_panel, item, "g1")

    def test_reuses_first_vacant_cell_without_mutating_input(self):
        original = [
            {"graph": "g1", "x": 0, "y": 0, "w": 90, "h": 75},
            {"graph": "g2", "x": 0, "y": 75, "w": 90, "h": 75},
        ]
        item = self.layout_with(original)
        before = deepcopy(item)
        panels = add_panel(item, "g3")
        self.assertEqual(item, before)
        self.assertIsNot(panels, item["panels"])
        self.assertIsNot(panels[0], item["panels"][0])
        self.assertEqual(panels[-1], {
            "graph": "g3",
            "x": 90.0,
            "y": 0.0,
            "w": 90.0,
            "h": 75.0,
        })

    def test_manual_center_is_converted_and_clamped(self):
        item = new_layout()
        panel = add_panel(item, "g1", 100, 80)[0]
        self.assertEqual((panel["x"], panel["y"]), (55.0, 42.5))

        for center, expected in (
            ((-100, -100), (0.0, 0.0)),
            ((1000, 1000), (90.0, 75.0)),
            ((45, 37.5), (0.0, 0.0)),
            ((135, 112.5), (90.0, 75.0)),
        ):
            panel = add_panel(item, "g1", *center)[0]
            with self.subTest(center=center):
                self.assertEqual((panel["x"], panel["y"]), expected)

    def test_rejects_partial_or_invalid_coordinates_and_graph(self):
        item = new_layout()
        for graph in (None, "", 1, []):
            with self.subTest(graph=graph):
                self.assertChineseValueError(add_panel, item, graph)
        for x, y in ((10, None), (None, 10), (True, 10), (10, math.nan)):
            with self.subTest(x=x, y=y):
                self.assertChineseValueError(add_panel, item, "g1", x, y)

    def test_enforces_panel_limit_and_small_page_hint(self):
        item = new_layout()
        item["panels"] = [
            {"graph": "g1", "x": 0, "y": 0, "w": 90, "h": 75}
            for _ in range(24)
        ]
        self.assertChineseValueError(add_panel, item, "g2", 90, 75)

        small = new_layout()
        small.update(width=59.0, height=50.0)
        self.assertChineseValueError(add_panel, small, "g1")


class GridPanelsTests(LayoutTestCase):
    def test_arranges_evenly_and_preserves_graph_order(self):
        panels = [
            {"graph": graph, "x": index * 11, "y": index * 7, "w": 30, "h": 25}
            for index, graph in enumerate(("g3", "g1", "g2", "g1", "g4"))
        ]
        item = self.layout_with(panels)
        before = deepcopy(item)
        result = grid_panels(item, 3)
        self.assertEqual(item, before)
        self.assertEqual([p["graph"] for p in result], ["g3", "g1", "g2", "g1", "g4"])
        for index, panel in enumerate(result):
            row, column = divmod(index, 3)
            self.assertAlmostEqual(panel["x"], column * 60.0)
            self.assertAlmostEqual(panel["y"], row * 75.0)
            self.assertAlmostEqual(panel["w"], 60.0)
            self.assertAlmostEqual(panel["h"], 75.0)

    def test_supports_maximum_twenty_four_at_minimum_size(self):
        panels = [
            {"graph": "g1", "x": 0, "y": 0, "w": 90, "h": 75}
            for _ in range(24)
        ]
        result = grid_panels(self.layout_with(panels), 4)
        self.assertEqual(len(result), 24)
        self.assertTrue(all(p["w"] == 45.0 for p in result))
        self.assertTrue(all(p["h"] == 25.0 for p in result))
        self.assertTrue(all(
            p["x"] + p["w"] <= 180.0 and p["y"] + p["h"] <= 150.0
            for p in result
        ))

    def test_empty_grid_invalid_columns_and_size_hint(self):
        self.assertEqual(grid_panels(new_layout(), 2), [])
        for columns in (True, False, 0, -1, 2.0, "2", None):
            with self.subTest(columns=columns):
                self.assertChineseValueError(grid_panels, new_layout(), columns)

        narrow = new_layout()
        narrow.update(width=100.0)
        panels = [
            {"graph": "g1", "x": 0, "y": 0, "w": 30, "h": 25}
            for _ in range(4)
        ]
        narrow["panels"] = deepcopy(panels)
        self.assertChineseValueError(grid_panels, narrow, 4)

        short = new_layout()
        short["panels"] = [
            {"graph": "g1", "x": 0, "y": 0, "w": 30, "h": 25}
            for _ in range(13)
        ]
        self.assertChineseValueError(grid_panels, short, 2)

    def test_grid_result_validates_with_graph_ids(self):
        item = self.layout_with([
            {"graph": "g1", "x": 0, "y": 0, "w": 30, "h": 25},
            {"graph": "g2", "x": 150, "y": 125, "w": 30, "h": 25},
            {"graph": "g1", "x": 20, "y": 30, "w": 50, "h": 40},
        ])
        item["panels"] = grid_panels(item, 3)
        validate_layout(item, {"g1": "graph", "g2": "graph"})


if __name__ == "__main__":
    unittest.main()
