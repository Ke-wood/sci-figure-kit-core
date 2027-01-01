import unittest

from shortcut_map import validate


class ShortcutMapTests(unittest.TestCase):
    def assertInvalid(self, defaults, overrides=None, reserved=()):
        with self.assertRaises(ValueError):
            validate(defaults, {} if overrides is None else overrides, reserved)

    def test_returns_complete_dict_with_portable_text(self):
        defaults = {"open": "ctrl+o", "save": "Ctrl+S"}
        result = validate(defaults, {"save": "shift+ctrl+s"})
        self.assertEqual(result, {"open": "Ctrl+O", "save": "Ctrl+Shift+S"})
        self.assertEqual(defaults, {"open": "ctrl+o", "save": "Ctrl+S"})

    def test_accepts_f_keys_and_ctrl_or_alt_combinations(self):
        defaults = {f"f{number}": f"F{number}" for number in range(1, 13)}
        defaults.update(ctrl="Ctrl+Shift+A", alt="Alt+Left")
        result = validate(defaults, {})
        self.assertEqual(result["f12"], "F12")
        self.assertEqual(result["ctrl"], "Ctrl+Shift+A")
        self.assertEqual(result["alt"], "Alt+Left")

    def test_rejects_unknown_override_command(self):
        self.assertInvalid({"save": "Ctrl+S"}, {"missing": "Ctrl+M"})

    def test_rejects_empty_and_invalid_shortcuts(self):
        for value in ("", "   ", "Bogus", None):
            with self.subTest(value=value):
                self.assertInvalid({"save": value})

    def test_rejects_duplicate_shortcuts_after_normalization(self):
        self.assertInvalid({"save": "Ctrl+S", "save_as": "ctrl+s"})
        self.assertInvalid(
            {"save": "Ctrl+Shift+S", "save_as": "Ctrl+M"},
            {"save_as": "Shift+Ctrl+S"},
        )

    def test_rejects_reserved_shortcuts_after_normalization(self):
        self.assertInvalid({"quit": "Ctrl+Q"}, reserved=("ctrl+q",))
        self.assertInvalid({"help": "F1"}, reserved="F1")

    def test_rejects_multiple_segments(self):
        self.assertInvalid({"macro": "Ctrl+K, Ctrl+C"})

    def test_rejects_unmodified_letters_and_navigation_keys(self):
        for value in ("A", "z", "Left", "Escape", "Space", "Shift+A"):
            with self.subTest(value=value):
                self.assertInvalid({"command": value})


if __name__ == "__main__":
    unittest.main()
