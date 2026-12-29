import copy
import unittest

from canvas_format import validate_labels


class ValidateLabels(unittest.TestCase):
    def assertInvalid(self, value):
        with self.assertRaises(ValueError):
            validate_labels(value)

    def test_accepts_valid_settings_and_boundaries(self):
        self.assertIsNone(validate_labels({}))
        validate_labels({
            "title": {
                "text": "A",
                "size": 6,
                "bold": True,
                "color": "#aBc123",
                "rotation": -90,
            },
            "0:x": {"text": "轴标题", "size": 32, "bold": False, "rotation": 90},
            "12:y": {"text": "x" * 100},
            "3:heading": {"color": "#000000"},
            "4:left": {"rotation": 0},
            "5:right": {"size": 18},
            "sig": {"size": 9, "color": "#FFFFFF"},
            "标签 with spaces": {},
        })

    def test_accepts_100_entries_and_200_character_key(self):
        value = {f"{index}:x": {"rotation": 0} for index in range(99)}
        value["k" * 200] = {"bold": True}
        validate_labels(value)

    def test_rejects_non_dictionary_root(self):
        for value in (None, [], "labels", 1, True, ()):
            with self.subTest(value=value):
                self.assertInvalid(value)

    def test_rejects_more_than_100_entries(self):
        self.assertInvalid({f"{index}:x": {} for index in range(101)})

    def test_rejects_invalid_keys(self):
        for key in ("", "\n", "\t", "line\nbreak", "x" * 201, 1, None, ("x",)):
            with self.subTest(key=key):
                self.assertInvalid({key: {}})

    def test_rejects_non_dictionary_field_settings(self):
        for fields in (None, [], "size", 1, True):
            with self.subTest(fields=fields):
                self.assertInvalid({"title": fields})

    def test_rejects_extra_fields(self):
        for field in ("font", "stroke", "alpha", "width", 1, None):
            with self.subTest(field=field):
                self.assertInvalid({"title": {field: "value"}})

    def test_text_requires_an_allowed_key(self):
        for key in (
            "sig",
            "result",
            "title ",
            ":x",
            "-1:x",
            "1:foo",
            "1:X",
            "1:x:",
            "1:x\n",
            "x",
        ):
            with self.subTest(key=key):
                self.assertInvalid({key: {"text": "value"}})

    def test_rejects_invalid_text_values(self):
        for text in (
            "",
            "x" * 101,
            "line\nbreak",
            "\t",
            None,
            1,
            True,
            b"bytes",
            ["x"],
        ):
            with self.subTest(text=text):
                self.assertInvalid({"title": {"text": text}})

    def test_rejects_invalid_size_values(self):
        for size in (5, 33, 6.0, 18.0, "18", True, False, None, 10**100):
            with self.subTest(size=size):
                self.assertInvalid({"title": {"size": size}})

    def test_rejects_invalid_bold_values(self):
        for bold in (0, 1, "true", None, [], {}):
            with self.subTest(bold=bold):
                self.assertInvalid({"title": {"bold": bold}})

    def test_rejects_invalid_color_values(self):
        for color in (
            "#12345",
            "#1234567",
            "#12gg56",
            "123456",
            "#abcdef\n",
            "#abcdef ",
            "red",
            None,
            123456,
        ):
            with self.subTest(color=color):
                self.assertInvalid({"title": {"color": color}})

    def test_rejects_invalid_rotation_values(self):
        for rotation in (
            -91,
            91,
            -0.5,
            0.0,
            45.0,
            "-90",
            True,
            False,
            None,
            10**100,
        ):
            with self.subTest(rotation=rotation):
                self.assertInvalid({"title": {"rotation": rotation}})

    def test_does_not_mutate_input(self):
        value = {
            "title": {
                "text": "标题",
                "size": 16,
                "bold": True,
                "color": "#112233",
                "rotation": -15,
            },
            "0:y": {"size": 12},
            "sig": {"bold": False},
        }
        original = copy.deepcopy(value)
        validate_labels(value)
        self.assertEqual(value, original)


if __name__ == "__main__":
    unittest.main()
