"""Глобальная клавиша диктовки Windows без сторонних зависимостей."""

import ctypes
from ctypes import wintypes
from time import sleep


HOTKEY_LABEL = "Ctrl+Shift+F9"
HOTKEY_ID = 1
HOTKEY_MODIFIERS = 0x0002 | 0x0004 | 0x4000  # MOD_CONTROL | MOD_SHIFT | MOD_NOREPEAT
VK_F9 = 0x78
WM_HOTKEY = 0x0312
PM_REMOVE = 0x0001


class Message(ctypes.Structure):
    _fields_ = wintypes.MSG._fields_ + [("lPrivate", wintypes.DWORD)]


class WindowsHotkey:
    """Регистрирует сочетание и читает сообщения в том же потоке."""

    def __init__(self):
        user32 = ctypes.WinDLL("user32", use_last_error=True)
        self.register = user32.RegisterHotKey
        self.register.argtypes = [wintypes.HWND, ctypes.c_int, wintypes.UINT, wintypes.UINT]
        self.register.restype = wintypes.BOOL
        self.unregister = user32.UnregisterHotKey
        self.unregister.argtypes = [wintypes.HWND, ctypes.c_int]
        self.unregister.restype = wintypes.BOOL
        self.peek = user32.PeekMessageW
        self.peek.argtypes = [ctypes.POINTER(Message), wintypes.HWND, wintypes.UINT, wintypes.UINT, wintypes.UINT]
        self.peek.restype = wintypes.BOOL
        self.message = Message()

    def __enter__(self):
        if not self.register(None, HOTKEY_ID, HOTKEY_MODIFIERS, VK_F9):
            error = ctypes.get_last_error()
            if error == 1409:  # ERROR_HOTKEY_ALREADY_REGISTERED
                raise OSError(error, f"Сочетание {HOTKEY_LABEL} уже занято другой программой или копией скрипта.")
            raise OSError(error, f"Не удалось зарегистрировать сочетание {HOTKEY_LABEL}.")
        return self

    def __exit__(self, *_exc):
        self.unregister(None, HOTKEY_ID)

    def _pop_message(self):
        return self.peek(ctypes.byref(self.message), None, WM_HOTKEY, WM_HOTKEY, PM_REMOVE)

    def wait(self):
        # Неблокирующий PeekMessage позволяет остановить ожидание через Ctrl+C.
        while True:
            if self._pop_message() and self.message.wParam == HOTKEY_ID:
                return
            sleep(0.05)

    def discard_pending(self):
        while self._pop_message():
            pass
