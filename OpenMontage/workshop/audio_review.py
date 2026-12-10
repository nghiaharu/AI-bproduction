"""Review actual dialogue in a take using the locally cached speech model."""
from difflib import SequenceMatcher
from functools import lru_cache
import logging
import re

from workshop.production_policy import normalize

logger = logging.getLogger(__name__)


@lru_cache(maxsize=1)
def speech_model():
    from faster_whisper import WhisperModel
    return WhisperModel("base", device="cpu", compute_type="int8", cpu_threads=4, local_files_only=True)


def review_speech(path, expected, *, audio=True):
    result = {"expected": expected, "status": "missing"}
    if not audio:
        return result
    try:
        segments, _ = speech_model().transcribe(str(path), language="vi", beam_size=3, vad_filter=True,
                                               condition_on_previous_text=False)
        spoken = list(segments)
    except Exception:
        logger.warning("Local Native Audio review unavailable", exc_info=True)
        return {**result, "status": "unavailable"}
    if not spoken:
        return result
    transcript = " ".join(segment.text.strip() for segment in spoken)
    expected_words = re.findall(r"\w+", normalize(expected))
    spoken_words = re.findall(r"\w+", normalize(transcript))
    score = SequenceMatcher(None, expected_words, spoken_words, autojunk=False).ratio()
    matches_end = expected_words[-2:] == spoken_words[-2:]
    return {**result, "status": "match" if score >= .85 and matches_end else "uncertain",
            "transcript": transcript, "score": round(score, 3),
            "start": spoken[0].start, "end": spoken[-1].end}
