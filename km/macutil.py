"""macOS 共用小工具。"""
import sys


def preload(mod):
    """pyobjc 的系統函式是「第一次用到才載入」，兩個執行緒同時第一次用會出錯 → 模組載入時就把用到的名稱全部載入。"""
    def walk(code):
        for n in code.co_names:
            getattr(mod, n, None)
        for c in code.co_consts:
            if hasattr(c, "co_names"):
                walk(c)
    walk(sys._getframe(1).f_code)
