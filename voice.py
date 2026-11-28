"""Generate a local Russian WAV when libespeak-ng is available."""
import atexit
import ctypes as c
import io
import json
import shutil
import subprocess
import tempfile
import time
from pathlib import Path
import threading
import wave

lock = threading.Lock()
model_path = Path(__file__).resolve().parent / "data" / "voice" / "ru_RU-dmitri-medium.onnx"
piper_voice = None
piper_available = model_path.is_file()


def speech(text):
    global piper_voice, piper_available
    with lock:
        if piper_available:
            try:
                from piper import PiperVoice
                if piper_voice is None:
                    piper_voice = PiperVoice.load(model_path)
                output = io.BytesIO()
                with wave.open(output, 'wb') as wav:
                    piper_voice.synthesize_wav(text, wav)
                return output.getvalue()
            except Exception:
                piper_available = False
        library = c.CDLL('libespeak-ng.so.1')
        hz = library.espeak_Initialize(2, 0, None, 0)  # synchronous retrieval
        if hz <= 0 or library.espeak_SetVoiceByName(b'ru') != 0:
            raise RuntimeError('Русский голос недоступен')
        library.espeak_SetParameter(1, 163, 0)
        library.espeak_SetParameter(3, 39, 0)
        chunks = []
        callback_type = c.CFUNCTYPE(c.c_int, c.POINTER(c.c_short), c.c_int, c.c_void_p)

        @callback_type
        def receive(samples, count, _events):
            if samples and count:
                chunks.append(c.string_at(samples, count * 2))
            return 0

        library.espeak_SetSynthCallback(receive)
        library.espeak_Synth.argtypes = [c.c_char_p, c.c_size_t, c.c_uint, c.c_int,
                                         c.c_uint, c.c_uint, c.c_void_p, c.c_void_p]
        raw = text.encode()
        status = library.espeak_Synth(raw, len(raw) + 1, 0, 1, 0, 1, None, None)
        library.espeak_Synchronize()
        if status or not chunks:
            raise RuntimeError('Не удалось создать звук')
        output = io.BytesIO()
        with wave.open(output, 'wb') as wav:
            wav.setparams((1, 2, hz, 0, 'NONE', 'not compressed'))
            wav.writeframes(b''.join(chunks))
        return output.getvalue()

# PipeWire's loopback exposes an isolated sink/source pair for the Zoom microphone.


VOICE_SINK = 'orbit_voice_bus'
VOICE_MIC = 'orbit_voice_microphone'
relay_lock = threading.RLock()
relay_process = None
playing = None


def microphone_available():
    return all(shutil.which(x) for x in ('pw-loopback','pw-play','pw-dump'))


def microphone_ready():
    if not microphone_available():
        return False
    try:
        audio = subprocess.run(['pw-dump'], capture_output=True, check=True, timeout=2)
        nodes = {item.get('info', {}).get('props', {}).get('node.name') for item in json.loads(audio.stdout)}
        return {VOICE_SINK, VOICE_MIC} <= nodes
    except (OSError, subprocess.SubprocessError, ValueError):
        return False


def start_microphone():
    global relay_process
    with relay_lock:
        if microphone_ready():
            return
        if not microphone_available():
            raise ValueError('Микрофон ORBIT требует PipeWire')
        if not relay_process or relay_process.poll() is not None:
            capture = '{ node.name=orbit_voice_bus node.description="ORBIT Voice Bus" media.class=Audio/Sink priority.session=1 node.virtual=true }'
            playback = '{ node.name=orbit_voice_microphone node.description="ORBIT Microphone" media.class=Audio/Source priority.session=1 node.virtual=true }'
            relay_process = subprocess.Popen(
                ['pw-loopback', '-n', 'orbit-voice', '-c', '1', '-m', 'MONO', '-l', '40',
                 '-i', capture, '-o', playback], stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL)
        for _ in range(15):
            if microphone_ready():
                return
            if relay_process.poll() is not None:
                break
            time.sleep(.1)
        stop_microphone()
        raise ValueError('Не удалось открыть виртуальный микрофон PipeWire')


def terminate(process):
    if process and process.poll() is None:
        process.terminate()
        try:
            process.wait(timeout=1)
        except subprocess.TimeoutExpired:
            process.kill()


def stop_microphone():
    global relay_process, playing
    with relay_lock:
        terminate(playing)
        terminate(relay_process)
        playing = relay_process = None


atexit.register(stop_microphone)


def relay_to_microphone(wav):
    global playing
    with relay_lock:
        if not microphone_ready():
            raise ValueError('Сначала включите микрофон ORBIT')
        terminate(playing)
        with tempfile.NamedTemporaryFile(prefix='orbit-',suffix='.wav',delete=False) as f:
            path = Path(f.name)
            f.write(wav)
        try:
            process = subprocess.Popen(
                ['pw-play', '--target', VOICE_SINK, '-P',
                 '{ node.dont-reconnect=true node.dont-fallback=true }', str(path)],
                stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        except OSError:
            path.unlink(missing_ok=True)
            raise
        playing = process

        def reap():
            try:
                process.wait(timeout=100)
            except subprocess.TimeoutExpired:
                terminate(process)
            finally:
                path.unlink(missing_ok=True)

        threading.Thread(target=reap, daemon=True).start()
