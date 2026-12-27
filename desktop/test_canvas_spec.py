import math
import unittest

from canvas_spec import SHAPES, symbol_style, validate_canvas


class CanvasValidation(unittest.TestCase):
    def assertChineseValueError(self, fine):
        with self.assertRaises(ValueError) as caught:
            validate_canvas(fine)
        self.assertRegex(str(caught.exception), r"[\u4e00-\u9fff]")

    def test_optional_fields_and_ignored_keys(self):
        validate_canvas({})
        validate_canvas({
            "font": object(),
            "colors": "ignored",
            "symbols": {},
            "moves": {},
            "unchecked": float("nan"),
        })

    def test_valid_symbols(self):
        style = {
            "shape": "diamond",
            "fill": "#00aBcD",
            "edge": "none",
            "width": 0,
            "alpha": 5,
        }
        symbols = {"": style, "A": {}, "B": {
            "shape": "cross",
            "fill": "none",
            "edge": "#ffffff",
            "width": 40,
            "alpha": 100,
        }}
        for shape in SHAPES:
            symbols["组-" + shape] = {"shape": shape}
        validate_canvas({"symbols": symbols})

    def test_valid_moves_and_bounds(self):
        validate_canvas({"moves": {
            "point": [-1, 1],
            "fraction": [0.5, -0.5],
            "zero": [0.0, -0.0],
            "space allowed": [1, -1.0],
        }})

    def test_invalid_root(self):
        for fine in (None, [], "symbols"):
            with self.subTest(fine=fine):
                self.assertChineseValueError(fine)

    def test_invalid_symbol_containers_and_group_names(self):
        for symbols in (None, [], "A", 1):
            with self.subTest(symbols=symbols):
                self.assertChineseValueError({"symbols": symbols})
        for symbols in ({1: {}}, {None: {}}, {("A",): {}}):
            with self.subTest(symbols=symbols):
                self.assertChineseValueError({"symbols": symbols})
        for style in (None, [], "circle", 1):
            with self.subTest(style=style):
                self.assertChineseValueError({"symbols": {"A": style}})

    def test_invalid_symbol_fields(self):
        invalid = (
            {"line": "solid"},
            {1: "value"},
            {"shape": "star"},
            {"shape": "Circle"},
            {"shape": None},
            {"shape": []},
            {"shape": {}},
            {"fill": "#12345"},
            {"fill": "#1234567"},
            {"fill": "#12gg56"},
            {"fill": "none "},
            {"fill": "NONE"},
            {"fill": "red"},
            {"fill": None},
            {"edge": "#123456\n"},
            {"edge": 123},
            {"width": -1},
            {"width": 41},
            {"width": 1.0},
            {"width": True},
            {"width": "1"},
            {"alpha": 4},
            {"alpha": 101},
            {"alpha": 10.0},
            {"alpha": False},
            {"alpha": "10"},
        )
        for style in invalid:
            with self.subTest(style=style):
                self.assertChineseValueError({"symbols": {"": style}})

    def test_invalid_move_containers_and_markers(self):
        for moves in (None, [], "point", 1):
            with self.subTest(moves=moves):
                self.assertChineseValueError({"moves": moves})
        for moves in ({1: [0, 0]}, {None: [0, 0]}, {"": [0, 0]}):
            with self.subTest(moves=moves):
                self.assertChineseValueError({"moves": moves})
        for offset in (None, (), (0, 0), [0], [0, 0, 0], "00", 0):
            with self.subTest(offset=offset):
                self.assertChineseValueError({"moves": {"point": offset}})

    def test_invalid_move_values(self):
        invalid = (
            [True, 0],
            [0, False],
            ["0", 0],
            [0, None],
            [math.nan, 0],
            [0, math.inf],
            [-math.inf, 0],
            [-1.0001, 0],
            [0, 1.0001],
            [-2, 0],
            [0, 2],
            [10**100, 0],
        )
        for offset in invalid:
            with self.subTest(offset=offset):
                self.assertChineseValueError({"moves": {"point": offset}})


class SymbolStyle(unittest.TestCase):
    def test_merges_global_and_group_with_group_precedence(self):
        symbols = {
            "": {"shape": "circle", "fill": "#112233", "width": 2},
            "A": {"shape": "square", "edge": "none"},
        }
        self.assertEqual(symbol_style({"symbols": symbols}, "A"), {
            "shape": "square",
            "fill": "#112233",
            "width": 2,
            "edge": "none",
        })

    def test_returns_copy_without_mutating_input(self):
        global_style = {"shape": "circle", "fill": "#112233"}
        symbols = {"": global_style, "A": {"width": 4}}
        result = symbol_style({"symbols": symbols}, "A")
        self.assertIsNot(result, global_style)
        self.assertIsNot(result, symbols["A"])
        result["shape"] = "cross"
        result["alpha"] = 50
        self.assertEqual(global_style, {"shape": "circle", "fill": "#112233"})
        self.assertEqual(symbols["A"], {"width": 4})

    def test_missing_symbols_group_and_empty_name(self):
        self.assertEqual(symbol_style({}, "A"), {})
        fine = {"symbols": {"A": {"shape": "triangle"}}}
        self.assertEqual(symbol_style(fine, "B"), {})
        self.assertEqual(symbol_style(fine, ""), {})
        self.assertEqual(symbol_style(fine, "A"), {"shape": "triangle"})

    def test_rejects_invalid_canvas_or_group_name(self):
        with self.assertRaises(ValueError) as caught:
            symbol_style({"symbols": None}, "A")
        self.assertRegex(str(caught.exception), r"[\u4e00-\u9fff]")
        for name in (None, 1, ("A",)):
            with self.subTest(name=name), self.assertRaises(ValueError) as caught:
                symbol_style({}, name)
            self.assertRegex(str(caught.exception), r"[\u4e00-\u9fff]")


if __name__ == "__main__":
    unittest.main()
