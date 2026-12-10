"""BASE-14 실험 2 전용: BASD 공식 추론 그대로, 단 환자 파일 적재 시 '질환-증상 허용 목록' 검사만 끔(복합 증상 합성 환자용).
추론·모델·지표 계산 무변경. 결과는 '검사 우회 실행'으로 표시. 사용법은 infer_basd_capture.py 와 같음."""
import os
import runpy
import sys

basd_dir = os.path.dirname(sys.argv[2])
sys.path.insert(0, basd_dir)
import env  # noqa: E402

for name in dir(env):
    cls = getattr(env, name)
    if isinstance(cls, type) and hasattr(cls, "_load_and_check_symptoms_with_pathos"):
        orig = cls._load_and_check_symptoms_with_pathos

        def patched(self, symptom_filepath, unique_symptoms, symptoms_with_multiple_answers, condition_filepath, unique_pathos,
                    patho_symptoms, _orig=orig):
            return _orig(self, symptom_filepath, unique_symptoms, symptoms_with_multiple_answers, condition_filepath, unique_pathos, {})
        cls._load_and_check_symptoms_with_pathos = patched
runpy.run_path(os.path.join(os.path.dirname(__file__), "infer_basd_capture.py"), run_name="__main__")
