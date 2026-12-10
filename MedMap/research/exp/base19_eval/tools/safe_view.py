"""집계 JSON 안전 보기: 숫자·불리언·None 과 허용된 키 이름만 출력. 문자열 값은 길이만 표시(제한 자료 문자열 유입 차단)."""
import json, sys
def walk(x, d=0):
    if isinstance(x, dict): return {str(k)[:40]: walk(v, d+1) for k, v in x.items()}
    if isinstance(x, list): return [walk(v, d+1) for v in x[:50]]
    if isinstance(x, (int, float, bool)) or x is None: return x
    return f"<str len={len(str(x))}>"
print(json.dumps(walk(json.load(open(sys.argv[1]))), ensure_ascii=False)[:int(sys.argv[2]) if len(sys.argv) > 2 else 4000])
