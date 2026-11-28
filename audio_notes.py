"""Turn a short meeting recording into timestamped notes on the local machine."""
import importlib.util
import io
import threading
from pathlib import Path

MODEL_PATH = Path(__file__).resolve().parent / 'data' / 'models' / 'whisper-small'
MAX_UPLOAD = 24 * 1024 * 1024
MAX_SECONDS = 600
SAMPLE_RATE = 16000
engine = None
lock = threading.Lock()


def available():
    return ((MODEL_PATH / 'model.bin').is_file() and
            importlib.util.find_spec('faster_whisper') is not None)


def decode(raw):
    import av
    import numpy as np

    count = 0
    output = []
    with av.open(io.BytesIO(raw), mode='r') as container:
        if not container.streams.audio:
            raise ValueError('В файле нет аудиодорожки')
        if container.duration and container.duration > (MAX_SECONDS+1) * 1_000_000:
            raise ValueError('Выберите фрагмент до 10 минут')
        sampler = av.AudioResampler(format='s16', layout='mono', rate=SAMPLE_RATE)

        def append(frame):
            nonlocal count
            count += frame.samples
            if count > MAX_SECONDS*SAMPLE_RATE:
                raise ValueError('Выберите фрагмент до 10 минут')
            output.append(frame.to_ndarray().reshape(-1))

        for frame in container.decode(audio=0):
            for new_frame in sampler.resample(frame):
                append(new_frame)
        for new_frame in sampler.resample(None):
            append(new_frame)
    if not count:
        raise ValueError('Аудиодорожка пуста')
    return np.concatenate(output).astype(np.float32) / 32768


def timestamp(seconds):
    n = int(seconds)
    return f'{n//3600:02}:{n//60%60:02}:{n%60:02}'


def transcribe(raw):
    global engine
    if not available():
        raise ValueError('Локальное распознавание речи не установлено')
    import av
    from faster_whisper import WhisperModel
    try:
        sample = decode(raw)
    except (av.error.FFmpegError, OSError) as exc:
        raise ValueError('Не удалось прочитать звуковую дорожку') from exc
    with lock:
        if engine is None:
            engine = WhisperModel(str(MODEL_PATH), device='cpu', compute_type='int8',
                                  local_files_only=True, cpu_threads=6)
        segments, info = engine.transcribe(sample, language='ru', beam_size=3, vad_filter=True,
                                           condition_on_previous_text=False)
        lines = [f'[{timestamp(segment.start)}] {segment.text.strip()}' for segment in segments
                 if segment.text.strip()]
    if not lines:
        raise ValueError('Речь в записи не обнаружена')
    return dict(transcript='\n'.join(lines), duration=round(info.duration, 2), segments=len(lines))
