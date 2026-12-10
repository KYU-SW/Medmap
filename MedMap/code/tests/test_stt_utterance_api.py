"""/v1/stt/utterance — 진료 대화 PC판 한 발화 받아쓰기(가짜 transcriber, 실제 Whisper 없음).

실행: python -m unittest tests.test_stt_utterance_api
"""
import sys
import unittest
import warnings
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
warnings.filterwarnings("ignore")

from fastapi.testclient import TestClient  # noqa: E402

from medmap import api as api_module  # noqa: E402
from medmap import api_stt_stream as st  # noqa: E402

CLIENT = TestClient(api_module.app)
SEEN = []


def fake(audio):
    SEEN.append((audio.dtype, audio.size, float(np.abs(audio).max())))
    return "가슴이 답답해요"


def setUpModule():
    CLIENT.__enter__()
    st.set_transcribe_for_tests(fake)


def tearDownModule():
    st.set_transcribe_for_tests(None)
    CLIENT.__exit__(None, None, None)


class UtteranceTest(unittest.TestCase):
    def test_one_utterance_float_audio_and_text(self):
        SEEN.clear()
        pcm = (np.sin(np.linspace(0, 3000, 24000)) * 16000).astype("<i2").tobytes()     # 1.5 s
        r = CLIENT.post("/v1/stt/utterance", content=pcm)
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r.json()["text"], "가슴이 답답해요")
        self.assertEqual(r.json()["audio_ms"], 1500)
        dtype, size, peak = SEEN[0]
        self.assertEqual((str(dtype), size), ("float32", 24000))
        self.assertLessEqual(peak, 1.0)

    def test_rejects_empty_odd_and_too_long(self):
        self.assertEqual(CLIENT.post("/v1/stt/utterance", content=b"").status_code, 400)
        self.assertEqual(CLIENT.post("/v1/stt/utterance", content=b"\x00\x01\x02").status_code, 400)
        too_long = np.zeros(int(16000 * 31), dtype="<i2").tobytes()
        self.assertEqual(CLIENT.post("/v1/stt/utterance", content=too_long).status_code, 413)

    def test_other_origin_rejected(self):
        pcm = np.zeros(16000, dtype="<i2").tobytes()
        r = CLIENT.post("/v1/stt/utterance", content=pcm, headers={"origin": "http://evil.example"})
        self.assertEqual(r.status_code, 403)

    def test_transcriber_failure_is_503_without_content(self):
        def boom(audio):
            raise RuntimeError("secret detail")
        st.set_transcribe_for_tests(boom)
        try:
            r = CLIENT.post("/v1/stt/utterance", content=np.zeros(16000, dtype="<i2").tobytes())
            self.assertEqual(r.status_code, 503)
            self.assertNotIn("secret", r.text)
        finally:
            st.set_transcribe_for_tests(fake)


if __name__ == "__main__":
    unittest.main()
