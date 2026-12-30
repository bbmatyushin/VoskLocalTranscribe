import argparse
import json
import sys
from pathlib import Path
from queue import Empty, SimpleQueue
from time import monotonic

import sounddevice as sd
from vosk import Model, KaldiRecognizer

from windows_hotkey import HOTKEY_LABEL, WindowsHotkey
from windows_text_output import WindowsTextOutput

# --- Настройки ---
MODEL_PATH = Path(__file__).resolve().parent / "models" / "vosk-model-middle-ru"  # Укажите путь к распакованной модели
SAMPLE_RATE = 16000  # Vosk ожидает 16 кГц
BLOCK_SIZE = 8000    # Размер блока аудио (0.5 сек при 16 кГц)
CAPTURE_LIMIT = 20   # Ограничение одной попытки диктовки в секундах


def format_result(result_json):
    text = json.loads(result_json).get("text", "").strip()
    for index, char in enumerate(text):
        if char.isalpha():
            return text[:index] + char.upper() + text[index + 1:]
    return text


def recognize_phrase(model, device):
    recognizer = KaldiRecognizer(model, SAMPLE_RATE)
    audio_queue = SimpleQueue()

    def callback(indata, _frames, _time, status):
        audio_queue.put((bytes(indata), status))

    with sd.RawInputStream(
        device=device,
        samplerate=SAMPLE_RATE,
        blocksize=BLOCK_SIZE,
        dtype="int16",
        channels=1,
        callback=callback,
    ):
        print("🎤 Говорите…", file=sys.stderr, flush=True)
        deadline = monotonic() + CAPTURE_LIMIT
        while monotonic() < deadline:
            try:
                audio, status = audio_queue.get(timeout=0.1)
            except Empty:
                continue
            if status:
                print(status, file=sys.stderr)
            if recognizer.AcceptWaveform(audio):
                text = format_result(recognizer.Result())
                if text:
                    return text

    return format_result(recognizer.FinalResult())


def main():
    parser = argparse.ArgumentParser(description="Распознавание речи с микрофона")
    parser.add_argument("--device", type=int, default=1, help="Индекс микрофона из python -m sounddevice (по умолчанию: %(default)s)")
    output_mode = parser.add_mutually_exclusive_group()
    output_mode.add_argument("--console", action="store_true", help="Выводить текст в консоль вместо активного окна")
    output_mode.add_argument("--no-terminal", action="store_true", help="Не вводить текст в терминальные окна")
    output_mode.add_argument("--allow-terminal", action="store_false", dest="no_terminal", help=argparse.SUPPRESS)
    args = parser.parse_args()
    if sys.platform != "win32":
        parser.error("Глобальное сочетание для диктовки доступно только в Windows.")
    text_output = None if args.console else WindowsTextOutput(allow_terminal=not args.no_terminal)

    def output_result(text):
        if not text:
            return
        if text_output is None:
            print(text, flush=True)
            return
        try:
            if text_output.write(text):
                return
            print("Ввод в текущее окно пропущен. Фрагмент выведен в консоль:", file=sys.stderr)
        except OSError as e:
            print(f"Не удалось полностью ввести текст: {e}. Фрагмент сохранён в консоли:", file=sys.stderr)
        print(text, flush=True)

    try:
        sd.check_input_settings(device=args.device, channels=1, dtype="int16", samplerate=SAMPLE_RATE)
    except (sd.PortAudioError, ValueError) as e:
        print(f"Микрофон недоступен или не поддерживает {SAMPLE_RATE} Гц: {e}", file=sys.stderr)
        print("Проверьте входные устройства: python -m sounddevice. Выбор: --device ИНДЕКС.", file=sys.stderr)
        sys.exit(1)

    # 1. Загружаем модель
    try:
        model = Model(str(MODEL_PATH))
    except Exception as e:
        print(f"Ошибка загрузки модели: {e}")
        sys.exit(1)

    try:
        with WindowsHotkey() as hotkey:
            print("Для выхода нажмите Ctrl+C в консоли запуска.", file=sys.stderr, flush=True)
            while True:
                print(f"Нажмите {HOTKEY_LABEL}, чтобы начать захват речи.", file=sys.stderr, flush=True)
                hotkey.wait()
                text = recognize_phrase(model, args.device)
                if text:
                    output_result(text)
                else:
                    print("Речь не распознана.", file=sys.stderr, flush=True)
                # Нажатия во время записи не запускают следующую фразу.
                hotkey.discard_pending()
    except KeyboardInterrupt:
        print("\n⏹ Остановлено пользователем.", file=sys.stderr)
    except (OSError, sd.PortAudioError) as e:
        print(f"Не удалось запустить или продолжить диктовку: {e}", file=sys.stderr)
        sys.exit(1)

if __name__ == "__main__":
    main()