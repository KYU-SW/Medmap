"""pytest 미설치 환경(전역 패키지 변경 금지)에서 test_b19fr.py 를 그대로 실행하는 최소 실행기.
지원: fixture(eng, monkeypatch, tmp_path) · pytest.raises · pytest.approx · pytest.skip. 결과를 표준출력·종료 코드(실패 수)로 반환."""
import inspect
import math
import sys
import tempfile
import traceback
import types
from pathlib import Path

stub = types.ModuleType("pytest")


class _Skip(Exception):
    pass


def _skip(msg=""):
    raise _Skip(msg)


class _Raises:
    def __init__(self, exc):
        self.exc = exc

    def __enter__(self):
        return self

    def __exit__(self, et, ev, tb):
        if et is None:
            raise AssertionError(f"{self.exc.__name__} 가 발생하지 않음")
        return issubclass(et, self.exc)


class _Approx:
    def __init__(self, v, rel=1e-6):
        self.v, self.rel = v, rel

    def __eq__(self, o):
        return math.isclose(o, self.v, rel_tol=self.rel, abs_tol=1e-12)


def _fixture(scope="function"):
    def deco(f):
        f._fixture_scope = scope
        return f
    return deco if not callable(scope) else (setattr(scope, "_fixture_scope", "function") or scope)


stub.skip, stub.raises, stub.approx, stub.fixture = _skip, _Raises, _Approx, _fixture
sys.modules["pytest"] = stub


class MonkeyPatch:
    def __init__(self):
        self._undo = []

    def setattr(self, obj, name, value):
        self._undo.append((obj, name, getattr(obj, name)))
        setattr(obj, name, value)

    def undo(self):
        for obj, name, v in reversed(self._undo):
            setattr(obj, name, v)


sys.path.insert(0, str(Path(__file__).resolve().parent))
import test_b19fr as T  # noqa: E402

mod_fix = {}
res = {"pass": 0, "fail": 0, "skip": 0}
for name, fn in sorted(inspect.getmembers(T, inspect.isfunction)):
    if not name.startswith("test_"):
        continue
    mp = MonkeyPatch()
    kwargs = {}
    try:
        for p in inspect.signature(fn).parameters:
            if p == "monkeypatch":
                kwargs[p] = mp
            elif p == "tmp_path":
                kwargs[p] = Path(tempfile.mkdtemp())
            else:
                if p not in mod_fix:
                    mod_fix[p] = getattr(T, p)()
                kwargs[p] = mod_fix[p]
        fn(**kwargs)
        res["pass"] += 1
        print("PASS", name)
    except _Skip as e:
        res["skip"] += 1
        print("SKIP", name, e)
    except Exception:  # noqa: BLE001
        res["fail"] += 1
        print("FAIL", name)
        traceback.print_exc(limit=3)
    finally:
        mp.undo()
print(res)
sys.exit(res["fail"])
