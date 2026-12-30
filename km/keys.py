"""鍵盤代碼對照：各平台傳輸時一律用 W3C 的 KeyboardEvent.code（例如 KeyA、ControlLeft），Windows 端再轉成掃描碼。

為什麼用掃描碼（實體按鍵位置）而不是字元：對方電腦用自己的輸入法（注音、倉頡、英文）解讀，中文輸入才會正常。
"""
SCAN = {}          # code → (掃描碼, 是否延伸鍵)
_row = [
    (0x01, "Escape"), *[(0x02 + i, "Digit%d" % ((i + 1) % 10)) for i in range(10)], (0x0C, "Minus"), (0x0D, "Equal"),
    (0x0E, "Backspace"), (0x0F, "Tab"), *[(0x10 + i, "Key" + c) for i, c in enumerate("QWERTYUIOP")],
    (0x1A, "BracketLeft"), (0x1B, "BracketRight"), (0x1C, "Enter"), (0x1D, "ControlLeft"),
    *[(0x1E + i, "Key" + c) for i, c in enumerate("ASDFGHJKL")], (0x27, "Semicolon"), (0x28, "Quote"), (0x29, "Backquote"),
    (0x2A, "ShiftLeft"), (0x2B, "Backslash"), *[(0x2C + i, "Key" + c) for i, c in enumerate("ZXCVBNM")],
    (0x33, "Comma"), (0x34, "Period"), (0x35, "Slash"), (0x36, "ShiftRight"), (0x37, "NumpadMultiply"), (0x38, "AltLeft"),
    (0x39, "Space"), (0x3A, "CapsLock"), *[(0x3B + i, "F%d" % (i + 1)) for i in range(10)], (0x46, "ScrollLock"),
    (0x47, "Numpad7"), (0x48, "Numpad8"), (0x49, "Numpad9"), (0x4A, "NumpadSubtract"), (0x4B, "Numpad4"), (0x4C, "Numpad5"),
    (0x4D, "Numpad6"), (0x4E, "NumpadAdd"), (0x4F, "Numpad1"), (0x50, "Numpad2"), (0x51, "Numpad3"), (0x52, "Numpad0"),
    (0x53, "NumpadDecimal"), (0x56, "IntlBackslash"), (0x57, "F11"), (0x58, "F12"),
]
_ext = [(0x1C, "NumpadEnter"), (0x1D, "ControlRight"), (0x35, "NumpadDivide"), (0x38, "AltRight"), (0x47, "Home"),
        (0x48, "ArrowUp"), (0x49, "PageUp"), (0x4B, "ArrowLeft"), (0x4D, "ArrowRight"), (0x4F, "End"), (0x50, "ArrowDown"),
        (0x51, "PageDown"), (0x52, "Insert"), (0x53, "Delete"), (0x5B, "MetaLeft"), (0x5C, "MetaRight"), (0x5D, "ContextMenu")]
for s, c in _row:
    SCAN[c] = (s, False)
for s, c in _ext:
    SCAN[c] = (s, True)
BY_SCAN = {v: k for k, v in SCAN.items()}

# 掃描碼會混淆或沒有掃描碼的鍵：直接用虛擬鍵碼
VK = {"Pause": 0x13, "PrintScreen": 0x2C, "NumLock": 0x90, "AudioVolumeMute": 0xAD, "AudioVolumeDown": 0xAE,
      "AudioVolumeUp": 0xAF, "MediaTrackNext": 0xB0, "MediaTrackPrevious": 0xB1, "MediaStop": 0xB2, "MediaPlayPause": 0xB3,
      "ShiftLeft": 0xA0, "ShiftRight": 0xA1}
BY_VK = {v: k for k, v in VK.items()}


def from_hook(vk, scan, ext):
    """掛勾看到的按鍵 → code；不認得的用 vk:數字（Windows 之間仍可用）。"""
    return BY_VK.get(vk) or BY_SCAN.get((scan & 0xFF, bool(ext))) or "vk:%d" % vk


def to_native(code):
    """code → (vk, scan, ext)；不認得回傳 None。"""
    if code in SCAN:
        s, e = SCAN[code]
        return 0, s, e
    if code in VK:
        return VK[code], 0, code.startswith(("Audio", "Media")) or code in ("PrintScreen", "NumLock")
    if code.startswith("vk:") and code[3:].isdigit() and 0 < int(code[3:]) < 255:
        return int(code[3:]), 0, False
    return None
