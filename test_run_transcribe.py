import io
import unittest
from contextlib import redirect_stderr
from unittest.mock import patch

from run_transcribe import format_result, main, recognize_phrase


class DictationTests(unittest.TestCase):
    def test_format_result_uppercases_first_letter_only(self):
        self.assertEqual(format_result('{"text": "  «проверь API»  "}'), "«Проверь API»")
        self.assertEqual(format_result('{"text": "  "}'), "")

    @patch("run_transcribe.sd.RawInputStream")
    @patch("run_transcribe.KaldiRecognizer")
    def test_capture_stops_after_first_nonempty_phrase(self, recognizer_factory, stream_factory):
        recognizer = recognizer_factory.return_value
        recognizer.AcceptWaveform.return_value = True
        recognizer.Result.side_effect = ['{"text": ""}', '{"text": " привет "}']
        stream = stream_factory.return_value

        def feed_audio():
            callback = stream_factory.call_args.kwargs["callback"]
            for block in (b"silence", b"phrase", b"next"):
                callback(block, None, None, None)

        stream.__enter__.side_effect = feed_audio
        with redirect_stderr(io.StringIO()):
            self.assertEqual(recognize_phrase(object(), 1), "Привет")
        self.assertEqual(recognizer.AcceptWaveform.call_count, 2)
        recognizer.FinalResult.assert_not_called()
        stream.__exit__.assert_called_once()

    @patch("run_transcribe.sys.platform", "win32")
    @patch("run_transcribe.sys.argv", ["run_transcribe.py", "--console"])
    @patch("run_transcribe.sd.check_input_settings")
    @patch("run_transcribe.Model")
    @patch("run_transcribe.recognize_phrase")
    @patch("run_transcribe.WindowsHotkey")
    def test_waits_before_each_capture(self, hotkey_factory, capture, _model, _check):
        hotkey = hotkey_factory.return_value.__enter__.return_value
        hotkey.wait.side_effect = [None, KeyboardInterrupt]
        capture.return_value = "Привет"
        with patch("sys.stdout", new_callable=io.StringIO) as stdout, redirect_stderr(io.StringIO()) as log:
            main()
        capture.assert_called_once()
        hotkey.discard_pending.assert_called_once()
        self.assertEqual(stdout.getvalue(), "Привет\n")
        self.assertEqual(log.getvalue().count("Нажмите Ctrl+Shift+F9"), 2)
