"""Optional word-timed cue splitting shared by web and API transcription."""
from dataclasses import dataclass
from math import isfinite
from typing import NamedTuple


def _duration_ms(start, end):
    # Compare the same millisecond boundaries that will appear in SRT and JSON.
    return round(end * 1000) - round(start * 1000)


class Cue(NamedTuple):
    start: float
    end: float
    text: str


@dataclass(frozen=True)
class SubtitleLimits:
    chars: int = 0
    seconds: int = 0
    gap_ms: int = 0

    @classmethod
    def from_settings(cls, settings, output):
        if output not in ("srt", "json"):
            return cls()

        def positive(key):
            value = settings.get(key)
            return value if type(value) is int and value > 0 else 0

        return cls(positive("max_subtitle_chars"), positive("max_subtitle_seconds"),
                   positive("subtitle_gap_ms"))

    def options(self):
        return {"word_timestamps": True} if self.chars or self.seconds or self.gap_ms else {}

    def cues(self, segments):
        if not self.options():
            yield from segments
            return
        for segment in segments:
            words = getattr(segment, "words", None)
            if not words or not self._aligned(segment, words):
                yield segment
                continue
            first = words[0].start
            end = first
            text = ""
            for word in words:
                candidate = text + word.word
                over = ((self.chars and len(candidate.strip()) > self.chars)
                        or (self.seconds and _duration_ms(first, word.end) > self.seconds * 1000)
                        or (self.gap_ms and _duration_ms(end, word.start) >= self.gap_ms))
                # Keep punctuation and zero-duration tokens with a voiced neighbour.
                if (over and end > first and word.end > word.start
                        and any(c.isalnum() for c in text)
                        and any(c.isalnum() for c in word.word)):
                    yield Cue(first, end, text.strip())
                    first, candidate = word.start, word.word
                end, text = word.end, candidate
            yield Cue(first, end, text.strip())

    @staticmethod
    def _aligned(segment, words):
        previous = 0
        for word in words:
            start = getattr(word, "start", None)
            end = getattr(word, "end", None)
            if (not isinstance(getattr(word, "word", None), str)
                    or not isinstance(start, (int, float)) or not isinstance(end, (int, float))
                    or not isfinite(start) or not isfinite(end) or not previous <= start <= end):
                return False
            previous = end
        return (words[-1].end > words[0].start
                and "".join(word.word for word in words).strip() == segment.text.strip())
