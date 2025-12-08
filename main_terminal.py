# main_terminal.py
import sys
import threading
import time
import requests

# Import your existing modules (assumed to be available in PYTHONPATH)
from RealtimeSTT import AudioToTextRecorder
from RealtimeTTS import TextToAudioStream, SystemEngine, AzureEngine, ElevenlabsEngine

# Cross-platform single-line "wait for Enter" / non-blocking Enter detection utilities
IS_WINDOWS = sys.platform.startswith("win")

if IS_WINDOWS:
    import msvcrt

    def wait_for_enter(prompt: str = None):
        """Block until user presses Enter (Windows)."""
        if prompt:
            print(prompt, end="", flush=True)
        # consume any previous keys in buffer first
        while msvcrt.kbhit():
            _ = msvcrt.getwch()
        while True:
            ch = msvcrt.getwch()
            # Enter in msvcrt.getwch is '\r'
            if ch == "\r":
                # consume following '\n' if present in some contexts
                return
            # ignore other keys, but allow user to press Enter only
else:
    import select
    import tty
    import termios

    def wait_for_enter(prompt: str = None):
        """Block until user presses Enter (Unix)."""
        if prompt:
            print(prompt, end="", flush=True)
        fd = sys.stdin.fileno()
        old_settings = termios.tcgetattr(fd)
        try:
            tty.setcbreak(fd)  # read key-by-key
            # flush pending stdin (non-blocking read)
            while True:
                r, _, _ = select.select([fd], [], [], 0)
                if not r:
                    break
                _ = sys.stdin.read(1)
            while True:
                r, _, _ = select.select([fd], [], [], None)
                if r:
                    ch = sys.stdin.read(1)
                    if ch == "\n":
                        return
        finally:
            termios.tcsetattr(fd, termios.TCSADRAIN, old_settings)


# Non-blocking check for Enter (used while streaming TTS so we can interrupt)
def enter_pressed_nonblocking(timeout: float = 0.1) -> bool:
    """Return True if Enter was pressed within timeout. Non-blocking check."""
    if IS_WINDOWS:
        start = time.time()
        buffer = ""
        while time.time() - start < timeout:
            while msvcrt.kbhit():
                ch = msvcrt.getwch()
                if ch == "\r":
                    return True
                # ignore other characters
            time.sleep(0.01)
        return False
    else:
        fd = sys.stdin.fileno()
        old_settings = termios.tcgetattr(fd)
        try:
            tty.setcbreak(fd)
            r, _, _ = select.select([fd], [], [], timeout)
            if r:
                ch = sys.stdin.read(1)
                return ch == "\n"
            return False
        finally:
            termios.tcsetattr(fd, termios.TCSADRAIN, old_settings)


def print_header():
    print("=== Terminal STT -> Ollama -> TTS loop ===")
    print("Workflow:")
    print("  Press Enter to start recording.")
    print("  Press Enter during recording to stop and send to LLM.")
    print("  After LLM reply, TTS plays. Press Enter while TTS plays to stop playback.")
    print("  After playback finishes (or stopped), press Enter to record again.\n")


def call_ollama_sync(prompt_text: str, model: str = "qwen3:8b"):
    payload = {
        "model": model,
        "messages": [
            {
                "role": "user",
                "content": prompt_text,
            }
        ],
        "stream": False,
    }
    try:
        resp = requests.post("http://localhost:11434/api/chat", json=payload, timeout=30)
        resp.raise_for_status()
        data = resp.json()
        # defensive access
        result = data.get("message", {}).get("content")
        if result is None:
            # sometimes Ollama returns a different structure; fallback to printing entire json
            return str(data)
        return result
    except Exception as e:
        return f"[Ollama request failed: {e}]"


def play_tts_and_allow_interrupt(stream: TextToAudioStream):
    """
    Play TTS and allow user to press Enter to stop it.
    This function returns only when playback has finished or was stopped.
    """
    # Try to detect library capabilities
    # Preferred: if TextToAudioStream provides play_async() and stop() and is_playing() => use those.
    # Fallback: if only a synchronous play() exists, run it in a thread and use stream.stop() if available.

    # If object has play_async and stop and is_playing -> use them
    play_async = getattr(stream, "play_async", None)
    stop_func = getattr(stream, "stop", None)
    is_playing_func = getattr(stream, "is_playing", None)

    # Case A: play_async exists and stream exposes is_playing() or .playing
    if callable(play_async):
        # Start playback
        try:
            play_async()
        except TypeError:
            # older API maybe play_async(block=False) etc - try best-effort
            try:
                play_async(block=False)
            except Exception:
                # fall back to trying play() in a thread
                play_async = None

    # If play_async succeeded, poll for Enter or playing state
    if callable(play_async):
        # Polling loop: if has is_playing we'll use it; otherwise we will assume playing
        while True:
            playing = True
            if callable(is_playing_func):
                try:
                    playing = is_playing_func()
                except Exception:
                    playing = True
            else:
                # try attribute 'playing'
                playing_attr = getattr(stream, "playing", None)
                if isinstance(playing_attr, bool):
                    playing = playing_attr
                else:
                    # No reliable indicator -> assume still playing for a short time and rely on try/except below
                    playing = True

            # if not playing anymore -> done
            if not playing:
                break

            # if user presses Enter, request stop (if supported)
            if enter_pressed_nonblocking(timeout=0.1):
                if callable(stop_func):
                    try:
                        stop_func()
                    except Exception:
                        pass
                else:
                    # No stop support: we can't do much except break and hope underlying playback respects some flag
                    print("\n[Stop requested but TTS engine has no stop() method. Waiting for playback to finish...]\n")
                # wait small bit to allow playback to halt
                time.sleep(0.1)
                # after asking stop, loop to observe playing flag turning False
                continue

            # small sleep to avoid busy-loop
            time.sleep(0.05)
        # done
        return

    # Fallback: if no play_async, but has play() (synchronous)
    play_func = getattr(stream, "play", None)
    if callable(play_func):
        play_thread = threading.Thread(target=lambda: play_func(), daemon=True)
        play_thread.start()

        # If stream has stop() we can request stop; otherwise we will just wait for play_thread
        while play_thread.is_alive():
            if enter_pressed_nonblocking(timeout=0.1):
                stop_func = getattr(stream, "stop", None)
                if callable(stop_func):
                    try:
                        stop_func()
                    except Exception:
                        pass
                else:
                    print("\n[Stop requested but TTS engine has no stop() method. Waiting for playback to finish...]\n")
            time.sleep(0.05)
        return

    # Last fallback: nothing we can do, just return
    print("[TTS engine has no play/play_async methods I recognize. Skipping playback monitoring.]")


def main_loop():
    print_header()
    recorder = AudioToTextRecorder()

    while True:
        # Idle -> wait for Enter to start recording
        wait_for_enter("Press Enter to START recording (Ctrl+C to quit): ")
        # start recording
        try:
            recorder.start()
        except Exception as e:
            print(f"[Recorder.start() failed: {e}]")
            # still allow loop to continue
            continue

        print("Recording... Press Enter to STOP recording.")
        # Wait until user presses Enter to stop recording
        wait_for_enter()
        # stop recording
        try:
            recorder.stop()
        except Exception as e:
            print(f"[Recorder.stop() failed: {e}]")

        # get transcription
        try:
            transcription = recorder.text()
        except Exception as e:
            transcription = f"[recorder.text() failed: {e}]"

        print(f"\nuser: {transcription}\n")

        # Call LLM (Ollama)
        llm_response = call_ollama_sync(transcription)
        print(f"llm: {llm_response}\n")

        # Prepare and play TTS
        # Choose your TTS engine here: SystemEngine() or AzureEngine(...) or ElevenlabsEngine(...)
        try:
            engine = SystemEngine()  # replace if you want other engines
            stream = TextToAudioStream(engine)
            stream.feed(llm_response)
        except Exception as e:
            print(f"[Failed to prepare TTS: {e}]")
            # Loop again; user can press Enter to start the next recording
            continue

        print("Playing TTS. Press Enter to STOP playback early.")
        # Play and allow interrupt. This function will only return when playback has stopped or finished.
        play_tts_and_allow_interrupt(stream)
        # After playback is finished (or stopped), loop returns to top -> single Enter to start recording again

if __name__ == "__main__":
    try:
        main_loop()
    except KeyboardInterrupt:
        print("\nExiting... Bye!")
        try:
            # If recorder exposes a close or cleanup, call it
            if hasattr(AudioToTextRecorder, "cleanup"):
                AudioToTextRecorder.cleanup()
        finally:
            sys.exit(0)

