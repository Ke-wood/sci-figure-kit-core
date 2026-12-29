"""Dynamic form for extension parameters."""
from decimal import Decimal

from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QDoubleSpinBox,
    QFormLayout,
    QWidget,
)


def _decimal_places(*values):
    places = 2
    for value in values:
        exponent = Decimal(str(float(value))).as_tuple().exponent
        if isinstance(exponent, int):
            places = max(places, -exponent)
    return min(places, 323)


class ExtensionFields(QWidget):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.form = QFormLayout(self)
        self.form.setContentsMargins(0, 0, 0, 0)
        self.widgets = {}
        self.set_fields({})

    def set_fields(self, fields):
        while self.form.rowCount():
            self.form.removeRow(0)
        self.widgets.clear()

        for name, spec in fields.items():
            kind = spec["type"]
            if kind == "choice":
                widget = QComboBox()
                widget.addItems(spec["choices"])
                index = widget.findText(spec["default"])
                if index >= 0:
                    widget.setCurrentIndex(index)
            elif kind == "bool":
                widget = QCheckBox()
                widget.setChecked(spec["default"])
            elif kind == "number":
                widget = QDoubleSpinBox()
                widget.setDecimals(
                    _decimal_places(spec["min"], spec["max"], spec["default"])
                )
                widget.setRange(spec["min"], spec["max"])
                widget.setValue(spec["default"])
            else:
                raise ValueError(f"Unsupported field type: {kind}")

            self.form.addRow(spec["label"], widget)
            self.widgets[name] = widget

    def values(self):
        result = {}
        for name, widget in self.widgets.items():
            if isinstance(widget, QComboBox):
                result[name] = widget.currentText()
            elif isinstance(widget, QCheckBox):
                result[name] = widget.isChecked()
            else:
                result[name] = widget.value()
        return result
