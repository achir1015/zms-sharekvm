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


# ==================================================================== macOS：code ↔ 虛擬鍵碼（實體按鍵位置）
MAC = {"KeyA": 0, "KeyS": 1, "KeyD": 2, "KeyF": 3, "KeyH": 4, "KeyG": 5, "KeyZ": 6, "KeyX": 7, "KeyC": 8, "KeyV": 9, "IntlBackslash": 10,
       "KeyB": 11, "KeyQ": 12, "KeyW": 13, "KeyE": 14, "KeyR": 15, "KeyY": 16, "KeyT": 17, "Digit1": 18, "Digit2": 19, "Digit3": 20,
       "Digit4": 21, "Digit6": 22, "Digit5": 23, "Equal": 24, "Digit9": 25, "Digit7": 26, "Minus": 27, "Digit8": 28, "Digit0": 29,
       "BracketRight": 30, "KeyO": 31, "KeyU": 32, "BracketLeft": 33, "KeyI": 34, "KeyP": 35, "Enter": 36, "KeyL": 37, "KeyJ": 38,
       "Quote": 39, "KeyK": 40, "Semicolon": 41, "Backslash": 42, "Comma": 43, "Slash": 44, "KeyN": 45, "KeyM": 46, "Period": 47,
       "Tab": 48, "Space": 49, "Backquote": 50, "Backspace": 51, "Escape": 53, "MetaRight": 54, "MetaLeft": 55, "ShiftLeft": 56,
       "CapsLock": 57, "AltLeft": 58, "ControlLeft": 59, "ShiftRight": 60, "AltRight": 61, "ControlRight": 62,
       "NumpadDecimal": 65, "NumpadMultiply": 67, "NumpadAdd": 69, "NumLock": 71, "NumpadDivide": 75, "NumpadEnter": 76,
       "NumpadSubtract": 78, "Numpad0": 82, "Numpad1": 83, "Numpad2": 84, "Numpad3": 85, "Numpad4": 86, "Numpad5": 87, "Numpad6": 88,
       "Numpad7": 89, "Numpad8": 91, "Numpad9": 92, "F5": 96, "F6": 97, "F7": 98, "F3": 99, "F8": 100, "F9": 101, "F11": 103,
       "PrintScreen": 105, "ScrollLock": 107, "F10": 109, "ContextMenu": 110, "F12": 111, "Pause": 113, "Insert": 114, "Home": 115,
       "PageUp": 116, "Delete": 117, "F4": 118, "End": 119, "F2": 120, "PageDown": 121, "F1": 122, "ArrowLeft": 123, "ArrowRight": 124,
       "ArrowDown": 125, "ArrowUp": 126}
BY_MAC = {v: k for k, v in MAC.items()}
# 輔助鍵：code → (一般旗標, 左右各自的旗標)
MAC_MODS = {"ControlLeft": (0x40000, 0x1), "ShiftLeft": (0x20000, 0x2), "ShiftRight": (0x20000, 0x4), "MetaLeft": (0x100000, 0x8),
            "MetaRight": (0x100000, 0x10), "AltLeft": (0x80000, 0x20), "AltRight": (0x80000, 0x40), "ControlRight": (0x40000, 0x2000)}
# 音量、播放鍵在 macOS 是系統事件，不是一般按鍵
MAC_MEDIA = {"AudioVolumeUp": 0, "AudioVolumeDown": 1, "AudioVolumeMute": 7, "MediaPlayPause": 16, "MediaTrackNext": 17, "MediaTrackPrevious": 18}
