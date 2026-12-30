import ctypes
import unittest
from unittest.mock import Mock, patch

from windows_text_output import Input, WindowsTextOutput


class WindowsTextOutputTests(unittest.TestCase):
    def setUp(self):
        with patch("windows_text_output.ctypes.WinDLL", create=True):
            self.output = WindowsTextOutput()
        self.output.foreground = Mock(return_value=123)
        self.output.class_name = Mock(side_effect=self.notepad_class)
        self.output.send = Mock(side_effect=lambda count, *_: count)

    @staticmethod
    def notepad_class(_window, name, _size):
        name.value = "Notepad"
        return len(name.value)

    def test_types_unicode_without_trailing_space_and_with_paired_events(self):
        self.assertTrue(self.output.write("я😀"))
        count, events, size = self.output.send.call_args.args
        self.assertEqual(count, 6)
        self.assertEqual(size, ctypes.sizeof(Input))
        self.assertEqual([event.kind for event in events], [1] * count)
        self.assertEqual([event.data.keyboard.scan for event in events[::2]],
                         [0x044F, 0xD83D, 0xDE00])
        self.assertEqual([event.data.keyboard.flags for event in events], [4, 6] * 3)

    @staticmethod
    def terminal_class(_window, name, _size):
        name.value = "CASCADIA_HOSTING_WINDOW_CLASS"
        return len(name.value)

    def test_does_not_type_into_terminal_when_disabled(self):
        self.output.allow_terminal = False
        self.output.class_name.side_effect = self.terminal_class
        self.assertFalse(self.output.write("текст"))
        self.output.send.assert_not_called()

    def test_terminal_default_types_text_without_enter_or_control_keys(self):
        self.output.class_name.side_effect = self.terminal_class
        self.assertTrue(self.output.write("да\r\nнет\x1b\t"))
        _, events, _ = self.output.send.call_args.args
        self.assertEqual("".join(chr(e.data.keyboard.scan) for e in events[::2]), "да нет")
        self.assertTrue(all(e.data.keyboard.vk == 0 for e in events))

    def test_does_not_type_if_foreground_changed(self):
        self.output.foreground.side_effect = [123, 456]
        self.assertFalse(self.output.write("текст"))
        self.output.send.assert_not_called()

    def test_reports_failed_input(self):
        self.output.send.side_effect = None
        self.output.send.return_value = 0
        with self.assertRaises(OSError):
            self.output.write("текст")


if __name__ == "__main__":
    unittest.main()
