from concurrent.futures import Future
from dataclasses import dataclass
from io import BytesIO
import os
from pathlib import Path
from threading import Lock
from time import perf_counter
from typing import Protocol
import wave


@dataclass(frozen=True)
class Transcription:
    text: str
    language: str = "ko"
    duration_seconds: float | None = None
    processing_seconds: float | None = None


class SpeechToTextService(Protocol):
    def transcribe(self, audio: bytes, content_type: str, quick: bool = False) -> Transcription:
        """Convert audio to text without persisting the audio or transcript."""


class NoSpeechDetectedError(ValueError):
    """Raised when decoding succeeds but no speech is found."""


class SpeechModelUnavailableError(RuntimeError):
    """Raised when the local Whisper model cannot be loaded or executed."""


# Symptom and medicine words the intake rules look for. Passed to Whisper as hotwords
# only when MEDMAP_STT_HOTWORDS=medical; the effect is not measured yet, so it is off.
MEDICAL_HOTWORDS = (
    "두통 발열 기침 가래 콧물 코막힘 인후통 호흡곤란 흉통 복통 구토 설사 변비 메스꺼움 "
    "어지러움 오한 몸살 근육통 요통 두드러기 가려움 객혈 토혈 혈변 혈뇨 배뇨통 빈뇨 "
    "이명 마비 경련 저림 부종 명치 옆구리 타이레놀 아목시실린"
)


def resolve_hotwords(value: str | None) -> str | None:
    """"medical" picks MEDICAL_HOTWORDS, other text is used as-is, empty turns it off."""
    if not value or not value.strip():
        return None
    return MEDICAL_HOTWORDS if value.strip() == "medical" else value.strip()


class FasterWhisperService:
    """Lazy-loaded, local-only Korean speech recognition service."""

    def __init__(
        self,
        model_name: str = "turbo",
        device: str = "cpu",
        compute_type: str = "int8",
        hotwords: str | None = None,
        accurate_model: str | None = None,
    ) -> None:
        self.model_name = model_name
        self.device = device
        self.compute_type = compute_type
        self.hotwords = hotwords
        # A Qwen3-ASR model for the finished sentences (not quick), GPU only (2026-12-09). Korean fine-tune
        # TeamUNIVA/qwen3_asr_1.7b_ko on the 7 진료 대화: characters wrong 7.3% -> 6.0%, doctor's lines 4.9% -> 3.0%,
        # facts wrong 8 -> 4 of 45 ("여름 있었나요" -> "열은 있었나요"). About 0.6 s a sentence; captions stay on turbo.
        self.accurate_model = accurate_model
        self._accurate = None
        self._model = None
        self._model_lock = Lock()
        self._inference_lock = Lock()
        # Accurate requests waiting for the model, written together in one call (2026-12-09): the end of the PC
        # 진료 대화 sends the runs left at once, and 6 runs took 0.9 s in one call against 3.6 s one by one.
        self._waiting: list[tuple[object, Future]] = []
        self._waiting_lock = Lock()

    def _get_model(self):
        if self._model is not None:
            return self._model

        with self._model_lock:
            if self._model is None:
                try:
                    project_root = Path(__file__).resolve().parents[4]
                    cache_root = Path(
                        os.getenv("MEDMAP_CACHE_DIR", project_root / "local-cache")
                    ).resolve()
                    os.environ.setdefault("HF_HOME", str(cache_root / "huggingface"))
                    from faster_whisper import WhisperModel

                    self._model = WhisperModel(
                        self.model_name,
                        device=self.device,
                        compute_type=self.compute_type,
                    )
                except Exception as exc:
                    raise SpeechModelUnavailableError(
                        "Whisper 모델을 불러오지 못했습니다. 실행 환경을 확인해 주세요."
                    ) from exc
        return self._model

    def _get_accurate(self):
        if self._accurate is None:
            with self._model_lock:
                if self._accurate is None:
                    try:
                        self._get_model()  # sets HF_HOME
                        import torch
                        from qwen_asr import Qwen3ASRModel

                        self._accurate = Qwen3ASRModel.from_pretrained(
                            self.accurate_model, dtype=torch.bfloat16, device_map="cuda:0", max_new_tokens=256
                        )
                    except Exception as exc:
                        raise SpeechModelUnavailableError(
                            "정확 받아쓰기 모델을 불러오지 못했습니다. 실행 환경을 확인해 주세요."
                        ) from exc
        return self._accurate

    def _transcribe_accurate(self, audio: bytes) -> Transcription:
        from faster_whisper import decode_audio

        model = self._get_accurate()
        started_at = perf_counter()
        try:
            samples = decode_audio(BytesIO(audio), sampling_rate=16000)
            mine: Future = Future()
            with self._waiting_lock:
                self._waiting.append((samples, mine))
            with self._inference_lock:
                if not mine.done():  # else an earlier holder of the lock wrote it with its own
                    with self._waiting_lock:
                        batch, self._waiting = self._waiting, []
                    try:
                        results = model.transcribe(audio=[(one, 16000) for one, _ in batch], language=["Korean"] * len(batch))
                        for (_, waiting), result in zip(batch, results):
                            waiting.set_result(result.text.strip())
                    except Exception as exc:
                        for _, waiting in batch:
                            waiting.set_exception(exc)
            text = mine.result()
        except Exception as exc:
            raise SpeechModelUnavailableError("음성을 변환하지 못했습니다. 잠시 후 다시 시도해 주세요.") from exc
        if not text:
            raise NoSpeechDetectedError("말소리를 찾지 못했습니다. 다시 녹음해 주세요.")
        return Transcription(
            text=text,
            duration_seconds=len(samples) / 16000,
            processing_seconds=perf_counter() - started_at,
        )

    def transcribe(self, audio: bytes, content_type: str, quick: bool = False) -> Transcription:
        """quick: the caption of a sentence still being said (PC 진료 대화, 2026-12-09), greedy and without the
        VAD filter: about 0.12 s on the GPU for a sentence (local-cache/visit-scenarios, 864 tries)."""
        del content_type  # PyAV detects the container from the in-memory audio stream.
        if not audio:
            raise NoSpeechDetectedError("음성 데이터가 비어 있습니다.")
        if self.accurate_model and not quick:
            return self._transcribe_accurate(audio)

        model = self._get_model()
        started_at = perf_counter()
        try:
            with self._inference_lock:
                segments, info = model.transcribe(
                    BytesIO(audio),
                    language="ko",
                    task="transcribe",
                    beam_size=1 if quick else 5,
                    vad_filter=not quick,
                    without_timestamps=quick,
                    condition_on_previous_text=False,
                    hotwords=self.hotwords,
                )
                text = " ".join(
                    segment.text.strip() for segment in segments if segment.text.strip()
                ).strip()
        except NoSpeechDetectedError:
            raise
        except Exception as exc:
            raise SpeechModelUnavailableError(
                "음성을 변환하지 못했습니다. 잠시 후 다시 시도해 주세요."
            ) from exc

        if not text:
            raise NoSpeechDetectedError("말소리를 찾지 못했습니다. 다시 녹음해 주세요.")

        duration = getattr(info, "duration", None)
        elapsed_seconds = perf_counter() - started_at
        return Transcription(
            text=text,
            language=getattr(info, "language", "ko") or "ko",
            duration_seconds=float(duration) if duration is not None else None,
            processing_seconds=elapsed_seconds,
        )

    def warm_up(self) -> None:
        """Load the model and run one private, in-memory silent inference."""
        audio = BytesIO()
        with wave.open(audio, "wb") as wav:
            wav.setnchannels(1)
            wav.setsampwidth(2)
            wav.setframerate(16000)
            wav.writeframes(b"\x00\x00" * 16000)
        audio.seek(0)

        segments, _ = self._get_model().transcribe(
            audio,
            language="ko",
            task="transcribe",
            beam_size=1,
            vad_filter=False,
            condition_on_previous_text=False,
        )
        list(segments)
        if self.accurate_model:
            self._get_accurate()


_service: FasterWhisperService | None = None


def get_stt_service() -> FasterWhisperService:
    global _service
    if _service is None:
        device = os.getenv("MEDMAP_STT_DEVICE", "cpu")
        default_compute_type = "float16" if device == "cuda" else "int8"
        _service = FasterWhisperService(
            model_name=os.getenv("MEDMAP_STT_MODEL", "turbo"),
            device=device,
            compute_type=os.getenv("MEDMAP_STT_COMPUTE_TYPE", default_compute_type),
            hotwords=resolve_hotwords(os.getenv("MEDMAP_STT_HOTWORDS")),
            accurate_model=(os.getenv("MEDMAP_STT_ACCURATE_MODEL") or None) if device == "cuda" else None,
        )
    return _service
