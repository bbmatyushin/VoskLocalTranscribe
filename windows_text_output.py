"""Ввод Unicode в активное окно Windows без буфера обмена."""

import ctypes
import unicodedata
from ctypes import wintypes


class KeyboardInput(ctypes.Structure):
    _fields_ = [
        ("vk", wintypes.WORD),
        ("scan", wintypes.WORD),
        ("flags", wintypes.DWORD),
        ("time", wintypes.DWORD),
        ("extra_info", ctypes.c_size_t),
    ]


class MouseInput(ctypes.Structure):
    _fields_ = [
        ("dx", wintypes.LONG),
        ("dy", wintypes.LONG),
        ("mouse_data", wintypes.DWORD),
        ("flags", wintypes.DWORD),
        ("time", wintypes.DWORD),
        ("extra_info", ctypes.c_size_t),
    ]


class InputData(ctypes.Union):
    # MOUSEINPUT задаёт размер и выравнивание Win32 INPUT.
    _fields_ = [("keyboard", KeyboardInput), ("mouse", MouseInput)]


class Input(ctypes.Structure):
    _fields_ = [("kind", wintypes.DWORD), ("data", InputData)]


class WindowsTextOutput:
    TERMINAL_CLASSES = {"ConsoleWindowClass", "CASCADIA_HOSTING_WINDOW_CLASS", "mintty"}

    def __init__(self, *, allow_terminal=True):
        self.allow_terminal = allow_terminal
        user32 = ctypes.WinDLL("user32", use_last_error=True)
        self.foreground = user32.GetForegroundWindow
        self.foreground.argtypes = []
        self.foreground.restype = wintypes.HWND
        self.class_name = user32.GetClassNameW
        self.class_name.argtypes = [wintypes.HWND, wintypes.LPWSTR, ctypes.c_int]
        self.class_name.restype = ctypes.c_int
        self.send = user32.SendInput
        self.send.argtypes = [wintypes.UINT, ctypes.POINTER(Input), ctypes.c_int]
        self.send.restype = wintypes.UINT

    def write(self, text):
        window = self.foreground()
        name = ctypes.create_unicode_buffer(256)
        if not window or not self.class_name(window, name, len(name)):
            return False
        if name.value in self.TERMINAL_CLASSES:
            if not self.allow_terminal:
                return False
            # В терминал отправляем только одну строку: без Enter, Esc и других управляющих символов.
            text = " ".join("".join(
                " " if unicodedata.category(char) in {"Cc", "Zl", "Zp"} else char
                for char in text
            ).split())
            if not text:
                return False

        # KEYEVENTF_UNICODE принимает единицы UTF-16, включая суррогатные пары.
        utf16 = (text + " ").encode("utf-16-le")
        events = (Input * len(utf16))()
        for i in range(0, len(utf16), 2):
            code = int.from_bytes(utf16[i:i + 2], "little")
            for offset, flags in enumerate((0x0004, 0x0004 | 0x0002)):
                event = events[i + offset]
                event.kind = 1  # INPUT_KEYBOARD
                event.data.keyboard = KeyboardInput(0, code, flags, 0, 0)

        if self.foreground() != window:
            return False
        sent = self.send(len(events), events, ctypes.sizeof(Input))
        if sent != len(events):
            raise OSError(f"Windows приняла {sent} из {len(events)} событий ввода")
        return True
