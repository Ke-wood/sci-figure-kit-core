import unittest

from PySide6.QtWidgets import QApplication, QCheckBox, QComboBox, QDoubleSpinBox

from extension_fields import ExtensionFields


class ExtensionFieldsTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def test_defaults_and_edited_values(self):
        panel = ExtensionFields()
        panel.set_fields({
            "palette": {
                "label": "Palette",
                "type": "choice",
                "default": "Ocean",
                "choices": ["Forest", "Ocean"],
            },
            "outline": {
                "label": "Outline",
                "type": "bool",
                "default": True,
            },
            "width": {
                "label": "Width",
                "type": "number",
                "default": 0.125,
                "min": 0.0,
                "max": 2.5,
            },
        })

        self.assertEqual(
            panel.values(),
            {"palette": "Ocean", "outline": True, "width": 0.125},
        )

        panel.findChildren(QComboBox)[0].setCurrentText("Forest")
        panel.findChildren(QCheckBox)[0].setChecked(False)
        panel.findChildren(QDoubleSpinBox)[0].setValue(1.75)

        self.assertEqual(
            panel.values(),
            {"palette": "Forest", "outline": False, "width": 1.75},
        )

    def test_number_range_and_precision(self):
        panel = ExtensionFields()
        panel.set_fields({
            "threshold": {
                "label": "Threshold",
                "type": "number",
                "default": 0.000125,
                "min": -1.5,
                "max": 2.25,
            },
        })

        spin = panel.findChildren(QDoubleSpinBox)[0]
        self.assertEqual((spin.minimum(), spin.maximum()), (-1.5, 2.25))
        self.assertEqual(panel.values(), {"threshold": 0.000125})

        spin.setValue(99)
        self.assertEqual(panel.values(), {"threshold": 2.25})

    def test_repeated_switching_removes_old_parameters(self):
        panel = ExtensionFields()
        panel.set_fields({
            "mode": {
                "label": "Mode",
                "type": "choice",
                "default": "A",
                "choices": ["A", "B"],
            },
            "enabled": {
                "label": "Enabled",
                "type": "bool",
                "default": False,
            },
            "level": {
                "label": "Level",
                "type": "number",
                "default": 1.0,
                "min": 0.0,
                "max": 2.0,
            },
        })

        panel.set_fields({
            "new_mode": {
                "label": "New mode",
                "type": "choice",
                "default": "Second",
                "choices": ["First", "Second"],
            },
        })

        self.assertEqual(panel.values(), {"new_mode": "Second"})
        self.assertEqual(panel.form.rowCount(), 1)
        self.assertEqual(len(panel.findChildren(QComboBox)), 1)
        self.assertEqual(len(panel.findChildren(QCheckBox)), 0)
        self.assertEqual(len(panel.findChildren(QDoubleSpinBox)), 0)

        panel.set_fields({})
        self.assertEqual(panel.values(), {})
        self.assertEqual(panel.form.rowCount(), 0)
        self.assertEqual(panel.findChildren(QComboBox), [])

        panel.set_fields({
            "again": {
                "label": "Again",
                "type": "bool",
                "default": True,
            },
        })
        self.assertEqual(panel.values(), {"again": True})


if __name__ == "__main__":
    unittest.main()
