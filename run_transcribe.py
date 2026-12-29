import argparse
import json
import sys
from pathlib import Path
from queue import Empty, SimpleQueue

import sounddevice as sd
from vosk import Model, KaldiRecognizer

from windows_text_output import WindowsTextOutput

# --- Настройки ---
MODEL_PATH = Path(__file__).resolve().parent / "models" / "vosk-model-ru-0.42"  # Укажите путь к распакованной модели
SAMPLE_RATE = 16000  # Vosk ожидает 16 кГц
BLOCK_SIZE = 8000    # Размер блока аудио (0.5 сек при 16 кГц)

def main():
    parser = argparse.ArgumentParser(description="Распознавание речи с микрофона")
    parser.add_argument("--device", type=int, default=1, help="Индекс микрофона из python -m sounddevice (по умолчанию: %(default)s)")
    output_mode = parser.add_mutually_exclusive_group()
    output_mode.add_argument("--console", action="store_true", help="Выводить текст в консоль вместо активного окна")
    output_mode.add_argument("--no-terminal", action="store_true", help="Не вводить текст в терминальные окна")
    output_mode.add_argument("--allow-terminal", action="store_false", dest="no_terminal", help=argparse.SUPPRESS)
    args = parser.parse_args()
    if not args.console and sys.platform != "win32":
        parser.error("Ввод в активное окно доступен только в Windows; используйте --console.")
    text_output = None if args.console else WindowsTextOutput(allow_terminal=not args.no_terminal)

    def output_result(result_json):
        text = json.loads(result_json).get("text", "").strip()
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

    recognizer = KaldiRecognizer(model, SAMPLE_RATE)
    recognizer.SetWords(True)  # Опционально: включает информацию о словах и времени

    # 2. Колбэк только копирует аудио в очередь.
    audio_queue = SimpleQueue()

    def callback(indata, _frames, _time, status):
        audio_queue.put((bytes(indata), status))

    def process_block(audio, status):
        if status:
            print(status, file=sys.stderr)
        if recognizer.AcceptWaveform(audio):
            output_result(recognizer.Result())

    # 3. Открываем поток и обрабатываем аудио в основном потоке.
    try:
        with sd.RawInputStream(
            device=args.device,
            samplerate=SAMPLE_RATE,
            blocksize=BLOCK_SIZE,
            dtype="int16",
            channels=1,
            callback=callback,
        ):
            if args.console:
                print("🎤 Говорите... (Ctrl+C для остановки)", flush=True)
            else:
                print("🎤 Поставьте курсор в поле ввода и говорите. Для остановки вернитесь в эту консоль и нажмите Ctrl+C.", flush=True)
            while True:
                try:
                    block = audio_queue.get(timeout=0.1)
                except Empty:
                    continue
                process_block(*block)
    except KeyboardInterrupt:
        if text_output is not None:
            # Пользователь мог вернуться в терминал запуска, чтобы нажать Ctrl+C.
            text_output.allow_terminal = False
        print("\n⏹ Остановлено пользователем.")
    except Exception as e:
        print(f"Ошибка захвата или распознавания аудио: {e}", file=sys.stderr)
        sys.exit(1)

    # Поток уже закрыт: обрабатываем оставшиеся блоки перед FinalResult().
    while True:
        try:
            block = audio_queue.get_nowait()
        except Empty:
            break
        process_block(*block)

    # 4. Выводим финальный результат (то, что осталось в буфере)
    output_result(recognizer.FinalResult())

if __name__ == "__main__":
    main()