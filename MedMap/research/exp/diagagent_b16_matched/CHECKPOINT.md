# DEV10 checkpoint

## Completed numeric-format smoke (not a valid model ranking)

The first GPU run finished with return code 0. Ten unique DEV cases were recorded. Nine outputs passed the exact two-digit format rule; one output was `8` rather than `08` and failed the format check. The failure-inclusive stored exact diagnosis count is 0/10; the saved MedMap count on these selected trajectories is 9/10. These are engineering diagnostics, not fair comparative performance estimates. Do not publish this contrast or silently repair the parser to improve it.

The official DiagAgent instruction uses `Diagnosis:` / `Current diagnosis:` and a reason, rather than numeric multiple choice. The official instruction has now been inspected. A native-format adapter check on the same DEV10 is needed to distinguish interface effects from diagnostic performance. It must preserve the first run and use a separate output directory. No full DEV/EVAL run is approved at this checkpoint.

## Checks and resource evidence

- Syntax checked against Python 3.10 grammar; shell syntax checked.
- Independent source review confirmed q3 timing, 49-class alignment, binary initial evidence and no duplicate questions in these ten cases.
- A deterministic assertion confirmed that changing H, truth and the saved MedMap result does not change the DiagAgent prompt. The trajectory remains indirectly conditioned on a gold-informed simulated H.
- Actual launch: wait log `logs/wait_20261205_234811.log`, model PID 75916, RAM guard PID 75918. Two resource checks passed with system RAM 44%, GPU compute processes 0, GPU memory 10%, load about 4 on 12 CPUs.
- The RAM guard exited normally. No OOM was logged. GPU inference allocated peak recorded by PyTorch: 5.406 GiB; this is not total GPU process VRAM or loading peak. Ten inference records total 4.408 seconds; model shard loading reported about 17 seconds. These timings do not predict active multi-turn dialogue cost.
- Two earlier detached launch attempts stopped before inference; their logs are preserved. The completed attempt kept a parent command session alive while the model remained a nohup background job.

## Still unverified

Native-format robustness, strict diagnosis-name normalization, a valid comparable confidence score, BASD fixed-information replay, common active question environment, physician-hypothesis access controls, full DEV/EVAL runtime and performance. Existing BASD tables must not be relabeled as identical-information comparisons.

## Native-format check completed

The same ten DEV cases were run with the official instruction text and final-diagnosis tail, the same q3 observations and a common list of diagnosis names (without numeric choices). The original numeric run was preserved. Native run return code: 0; ten unique records; no truncated generations; all ten responses contained `Current diagnosis`, none contained a final `Diagnosis` field. The working diagnoses were descriptive sentences rather than an exact candidate label, so all ten received `unmatched` under the frozen strict name mapper. Nine requested Complete Blood Count; one requested HIV 1 Viral Load/Ultrasensitive. Do not interpret the stored 0 exact-label matches as ten clinically incorrect diagnoses.

Inference record time summed to 35.877 seconds. Recorded inference PyTorch allocation peak was 5.402 GiB. A sampled total GPU-memory reading during generation was 6659 MiB / 8188 MiB; this is a sample, not a measured peak. The RAM guard exited normally and the wait wrapper logged `END rc=0`. GPU returned to its pre-run background usage. Runtime package versions are recorded separately in `runtime_environment.json`; no package was installed or changed.

The interface check is **NOT READY for a full matched comparison**. A patient-environment adapter must define how DiagAgent selects from genuinely answerable common questions and how unsupported examination requests count. Never synthesize missing examination results, extract arbitrary disease substrings from explanatory prose, or ask an external LLM to turn the output into a favorable label. Preserve provisional and final diagnosis states separately. A native-format check is still adapted by the fixed candidate list, partial synthetic input and 512-token cap; it is not an official paper reproduction.

Next reviewable stage: design the common action/answer contract, diagnosis-label output contract and confidence-score contract, validate them on the same DEV10, then estimate runtime and request full-run approval. No EVAL inference or complete BASD/MedMap/DiagAgent matched run has been performed here.

An independent read-only reviewer checked the saved records and summaries: both contain unique indices 0–9 and matching counts. The reviewer also confirmed both wait logs ended with return code 0 and both RAM guards exited normally. This verifies execution/accounting, not comparative diagnostic validity.

## 2026-12-06 공통 환경 보완 후속 점검

- 한 일: 같은 DEV10에서 공통 질문 208개·실패 포함 3회 요청·진단 상태 분리 어댑터를 구현하고 단위검사 13개 및 실제 GPU 기능 점검을 수행했다.
- 결과: 최종 V5는 10건 완료, 30회 요청 중 답변 7·중복 21·무효 2. 답변·예산·해시·로그는 독립 검증으로 일치 확인. 최종 진단은 잠정/후보명 미연결 10건으로, 진단 성능 비교는 미검증이다.
- 중요한 제약: OOM 실패와 과도하게 엄격했던 액션 파서 결과를 전부 보존했다. 전체 평가·학습·기존 코드/작업 변경 없이 새 실험 폴더에서만 작업했다. 공식 대화 구조와 현재 JSON 관찰 구성의 차이는 아직 검증하지 않았다.
- 다음 단계: 공식 대화 이력 입력과 공통 진단 채점 규약을 같은 DEV10에서 검증. 전체 실행·판넬 우위 주장은 보류한다. 자세한 근거는 `RESULTS_COMMON_ADAPTER.md`.
