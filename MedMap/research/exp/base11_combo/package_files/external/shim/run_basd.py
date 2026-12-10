"""BASD 공식 main.py 실행기(BASE-11). 공식 코드 무수정. Python 3.12 호환 보정 1개만:
random.sample(population=set) 이 3.11 부터 TypeError → 집합이면 sorted 목록으로 바꿔 넘김(원래도 집합 순회 순서는 해시 의존이라 결정적이지 않았음 — 정렬로 결정적이 됨)."""
import random
import runpy
import sys

_orig = random.Random.sample


def _sample(self, population, k, *a, **kw):
    if isinstance(population, (set, frozenset)):
        population = sorted(population)
    return _orig(self, population, k, *a, **kw)


random.Random.sample = _sample
random.sample = random._inst.sample
sys.argv = [sys.argv[1]] + sys.argv[2:]
sys.path.insert(0, __import__("os").path.dirname(sys.argv[0]))
runpy.run_path(sys.argv[0], run_name="__main__")
