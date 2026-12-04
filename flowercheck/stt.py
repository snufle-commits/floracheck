"""Распознавание речи локальной моделью Whisper (faster-whisper).

Работает без API-ключей. При первом запуске модель скачивается
(small — около 500 МБ) и дальше берётся из кэша.

Ограничения Whisper, которые здесь учтены:
- фильтр тишины (VAD) иногда целиком вырезает тихую или короткую запись —
  тогда распознаём ещё раз без него;
- на тишине и шуме Whisper «галлюцинирует»: выдаёт фразы из обучающих
  субтитров («Продолжение следует…», «Субтитры сделал…»). Такие сегменты
  отбрасываем по уверенности модели и по списку типовых фраз.
"""

import logging
from functools import lru_cache
from pathlib import Path

log = logging.getLogger("flowercheck")

SAMPLE_RATE = 16000

# Фразы, которые Whisper выдумывает на тишине (взяты из субтитров, на которых он обучался)
HALLUCINATIONS = (
    "продолжение следует", "субтитры", "спасибо за просмотр", "подписывайтесь",
    "редактор субтитров", "корректор", "благодарю за внимание",
)


class SpeechUnavailable(Exception):
    pass


@lru_cache(maxsize=1)
def _load_model(size: str, device: str):
    try:
        from faster_whisper import WhisperModel
    except ImportError as e:
        raise SpeechUnavailable("Не установлен пакет faster-whisper (pip install faster-whisper)") from e
    compute_type = "int8" if device == "cpu" else "float16"
    return WhisperModel(size, device=device, compute_type=compute_type)


def decode_audio(audio_path: Path, sampling_rate: int = SAMPLE_RATE):
    """Декодирует файл (ogg/opus из Telegram, mp3, wav) в моно float32 16 кГц.

    Свой декодер вместо faster_whisper.audio.decode_audio: тот вызывает
    av.open(..., metadata_errors=...), а в PyAV >= 15 этого аргумента нет.
    """
    import av
    import numpy as np

    resampler = av.AudioResampler(format="s16", layout="mono", rate=sampling_rate)
    chunks = []
    with av.open(str(audio_path), mode="r") as container:
        for frame in container.decode(audio=0):
            for out in resampler.resample(frame):
                chunks.append(out.to_ndarray().reshape(-1))
        for out in resampler.resample(None):  # сбросить остаток буфера
            chunks.append(out.to_ndarray().reshape(-1))
    if not chunks:
        return np.zeros(0, dtype=np.float32)
    return np.concatenate(chunks).astype(np.float32) / 32768.0


def is_hallucination(text: str, no_speech_prob: float, avg_logprob: float) -> bool:
    """Сегмент похож на выдумку модели, а не на речь."""
    low = text.lower().strip()
    if not low:
        return True
    if any(phrase in low for phrase in HALLUCINATIONS):
        return True
    # Тот же порог, что в оригинальном Whisper: модель сама считает, что речи нет, и не уверена в тексте
    return no_speech_prob > 0.6 and avg_logprob < -1.0


def _run(model, audio, vocabulary_hint: str | None, vad: bool) -> str:
    segments, _ = model.transcribe(
        audio,
        language="ru",
        beam_size=5,
        vad_filter=vad,  # отрезаем тишину и шум магазина
        initial_prompt=vocabulary_hint,  # подсказываем названия цветов из прайса
        condition_on_previous_text=False,  # меньше «зацикливаний» на длинных записях
    )
    texts = [s.text.strip() for s in segments
             if not is_hallucination(s.text, s.no_speech_prob, s.avg_logprob)]
    return " ".join(texts).strip()


def transcribe(audio_path: Path, model_size: str = "small", device: str = "cpu",
               vocabulary_hint: str | None = None) -> str:
    """Переводит голосовое сообщение в текст."""
    model = _load_model(model_size, device)
    audio = decode_audio(audio_path)
    if len(audio) < SAMPLE_RATE * 0.3:  # меньше 0,3 с — распознавать нечего
        return ""
    text = _run(model, audio, vocabulary_hint, vad=True)
    if not text:
        # VAD мог принять тихую речь за тишину — пробуем без него
        log.info("VAD не нашёл речи, распознаю запись целиком")
        text = _run(model, audio, vocabulary_hint, vad=False)
    return text
