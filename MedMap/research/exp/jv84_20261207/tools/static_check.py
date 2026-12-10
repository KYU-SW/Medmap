"""정적 점검(린터 미설치 — ast): 구문 오류 · 미사용 import · 함수 안 미사용 지역 import. 출력: 표준출력."""
import ast
from pathlib import Path

H = Path(__file__).resolve().parents[1]
bad = 0
for p in sorted(list((H / "vcore").glob("*.py")) + list((H / "jv").glob("*.py")) + list((H / "tools").rglob("*.py")) + list((H / "tests").glob("*.py"))):
    src = p.read_text()
    try:
        tree = ast.parse(src)
    except SyntaxError as e:
        print("SYNTAX", p.relative_to(H), e)
        bad += 1
        continue
    imported = {}
    for n in ast.walk(tree):
        if isinstance(n, (ast.Import, ast.ImportFrom)):
            for a in n.names:
                nm = (a.asname or a.name).split(".")[0]
                if nm != "*":
                    imported[nm] = n.lineno
    used = {n.id for n in ast.walk(tree) if isinstance(n, ast.Name)} | {n.value.id for n in ast.walk(tree) if isinstance(n, ast.Attribute) and isinstance(n.value, ast.Name)}
    allx = set()
    for n in ast.walk(tree):
        if isinstance(n, ast.Assign) and any(isinstance(t, ast.Name) and t.id == "__all__" for t in n.targets):
            allx |= {e.value for e in n.value.elts if isinstance(e, ast.Constant)}
    lines = src.splitlines()
    for nm, ln in imported.items():
        if nm not in used and nm not in allx and "noqa" not in lines[ln - 1] and nm != "annotations":
            print("UNUSED_IMPORT", p.relative_to(H), ln, nm)
            bad += 1
print("issues", bad)
