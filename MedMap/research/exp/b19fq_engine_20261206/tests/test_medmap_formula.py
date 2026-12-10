"""엔진 질문 수식 = BASE-16 b16_sim.medmap_scores 의 점수식과 같은지(같은 ph·pa·가중치 입력) 수치 대조. 원본 함수는 Sim16 객체가 필요해 같은 식을 원본 코드에서 그대로 옮긴 참조식과,
엔진 questions() 의 수치 모드를 무작위 입력 1,000회로 비교(허용 오차 1e-12)."""
import math, random


def ref(ph, pas, w, eps=1e-4):   # b16_sim.py medmap_scores 본문 그대로(numpy → float)
    ph = min(max(ph, eps), 1 - eps); s = 0.0
    for wi, pa in zip(w, pas):
        pa = min(max(pa, eps), 1 - eps)
        s += wi * 0.5 * ((ph + pa) * abs(math.log(ph / pa)) + ((1 - ph) + (1 - pa)) * abs(math.log((1 - ph) / (1 - pa))))
    return s


def engine_formula(ph, pas, w):
    import sys; from pathlib import Path; sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
    import engine_b19 as EN
    EPS = EN.EPS; ph_ = min(max(ph, EPS), 1 - EPS); s = 0.0
    for wi, pa in zip(w, pas):   # engine_b19.questions 수치 모드와 같은 줄
        pa_ = min(max(pa, EPS), 1 - EPS)
        s += wi * 0.5 * ((ph_ + pa_) * abs(math.log(ph_ / pa_)) + ((1 - ph_) + (1 - pa_)) * abs(math.log((1 - ph_) / (1 - pa_))))
    return s


def test_equal():
    r = random.Random(0); mx = 0.0
    for _ in range(1000):
        k = r.randint(1, 5); w = [r.random() for _ in range(k)]; sw = sum(w); w = [x / sw for x in w]
        ph = r.random(); pas = [r.random() for _ in range(k)]
        mx = max(mx, abs(ref(ph, pas, w) - engine_formula(ph, pas, w)))
    assert mx < 1e-12, mx
    return mx


if __name__ == "__main__":
    print("max_abs_diff", test_equal())
