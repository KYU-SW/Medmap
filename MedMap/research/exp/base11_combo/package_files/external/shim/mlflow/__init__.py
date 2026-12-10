# BASE-11 환경 보정: mlflow(실험 기록 도구) 호출을 기록 없이 통과시키는 대체 — 학습·추론 계산에는 영향 없음(지표는 공식 코드의 Metrics.json·로그로 남음).
import contextlib


def __getattr__(name):
    def _noop(*a, **k):
        return contextlib.nullcontext()
    return _noop
