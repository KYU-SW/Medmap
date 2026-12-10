"""제한 자료 스크립트 디버그: 예외 메시지(자료 내용 포함 가능)는 숨기고 발생 위치(파일·줄)와 예외 종류만 출력."""
import runpy, sys, traceback
sys.argv = sys.argv[1:]
try:
    runpy.run_path(sys.argv[0], run_name="__main__")
except BaseException as e:
    tb = traceback.extract_tb(e.__traceback__)
    print("EXC", type(e).__name__, [(f.filename.split('/')[-1], f.lineno) for f in tb if 'jv_integrated' in f.filename or 'verify_core' in f.filename])
    msg = str(e)
    # 자료 내용 없는 일반 문구 일부만(첫 줄 앞 80자, 따옴표 안 내용 제거)
    import re
    print("MSG", re.sub(r"[\"'`].*?[\"'`]", "<v>", msg.splitlines()[0])[:80] if msg else "")
    sys.exit(1)
