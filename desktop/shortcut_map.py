from PySide6.QtCore import Qt
from PySide6.QtGui import QKeySequence

_PORTABLE = QKeySequence.SequenceFormat.PortableText
_CTRL_OR_ALT = (
    Qt.KeyboardModifier.ControlModifier | Qt.KeyboardModifier.AltModifier
)
_F_KEYS = {getattr(Qt.Key, f"Key_F{number}") for number in range(1, 13)}


def _portable(value):
    if not isinstance(value, str):
        raise ValueError("shortcut must be a string")
    sequence = QKeySequence(value, _PORTABLE)
    if not sequence.count():
        raise ValueError("shortcut cannot be empty")
    if sequence.count() != 1:
        raise ValueError("shortcut cannot contain multiple segments")
    text = sequence.toString(_PORTABLE)
    if not text:
        raise ValueError("shortcut is not a valid key sequence")
    return sequence, text


def _normalize(value):
    sequence, text = _portable(value)
    combination = sequence[0]
    if (combination.key() not in _F_KEYS
            and not combination.keyboardModifiers() & _CTRL_OR_ALT):
        raise ValueError("shortcut requires Ctrl/Alt or an F1-F12 key")
    return text


def validate(defaults, overrides, reserved=()):
    if not isinstance(defaults, dict) or not isinstance(overrides, dict):
        raise ValueError("defaults and overrides must be dictionaries")
    if set(overrides) - set(defaults):
        raise ValueError("override contains an unknown command")
    if isinstance(reserved, str):
        reserved = (reserved,)
    blocked = {_portable(value)[1] for value in reserved}
    merged = dict(defaults)
    merged.update(overrides)
    result = {}
    for command, shortcut in merged.items():
        normalized = _normalize(shortcut)
        if normalized in blocked:
            raise ValueError(f"shortcut is reserved: {normalized}")
        if normalized in result.values():
            raise ValueError(f"duplicate shortcut: {normalized}")
        result[command] = normalized
    return result
