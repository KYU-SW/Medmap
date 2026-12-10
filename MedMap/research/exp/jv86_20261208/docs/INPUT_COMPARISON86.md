# 합성 입력 A/B 비교 검토안

동일 실행에서 `cases84.full_cases()` 18건을 B(구조화된 합성 정답 입력), A(`eval_input_mode85.to_text` 변환 텍스트) 순으로 각각 `P.verify_full(..., policy="T2")`에 넣는다. 과거 출력은 읽지 않는다. 합성 정답과 알고리즘이 같은 개발 맥락이므로 실제 독립 검증이 아니다.

`eval84.score_case`는 일부 기능 진단 지표이며 전체 임상 성공률이 아니다. 기존 별도 UPDATE 검사는 수행하지 않는다. C/D는 구현되지 않았고 의료 지식의 충분성은 검증되지 않았다. 케이스별 입력 관측·기록, 엔진 관측 및 usable 개수를 남긴다. 오류 건은 전체 18건 분모에 포함하고 항목별 평가 건수와 오류 미평가 건수를 별도로 기록한다. 항목별로 정의되지 않은 gold는 평가하지 않는다.

출력은 `outputs/input_comparison86_<tag>/` 아래 manifest, 케이스별 JSON, summary JSON이다. 케이스별 엄격 부분 평가 및 공용 출력 SHA256을 기록하고, legacy 항목 분모는 fixture 정답으로 정한다. 태그는 필수이며 신규 디렉터리만 생성한다. 중단 후 `--resume`은 코드·지식·합성 fixture·자산 해시와 backend가 일치할 때만 허용한다. 기존 형식 결과는 재개할 수 없다. 완료된 결과와 기존 case 파일은 덮어쓰지 않는다.

필수 로컬 자산은 `~/medmap_ext_data/cache/` 아래 `b19_kb/kb.sqlite`, `b19_kb/lexicon_v6.pkl`, `b19_stats/prior.sqlite`다. 세 파일 중 하나라도 없으면 엔진을 불러오기 전에 중단하며 어휘 캐시를 생성하지 않는다. 실행 시작과 끝에 파일 SHA256을 계산하고, 다르면 결과를 invalid로 표시하고 실패한다. 실행 중 바뀌었다가 원복된 경우는 검출하지 못한다. 환경 패키지와 외부 원문은 해시 범위 밖이므로 완전한 재현성 보장은 아니다. `MEDMAP_EXHAUSTIVE_BACKEND` 미설정 시 `reference`를 기록한다.

실행 전 ChatGPT 검토 및 사용자 승인 필요. CPU 스레드 환경변수는 1로 설정한다. 실행 예(자원 점검 및 백그라운드 래퍼 사용):

```bash
~/scripts/wait_for_resources.sh --check --no-gpu
nohup ~/scripts/wait_for_resources.sh --no-gpu --log logs/wait_input86_TAG.log --job-log logs/run_input86_TAG.log -- python -I exp/jv86_20261208/eval85/compare_inputs86.py --tag TAG > /dev/null 2>&1 &
```

작업 위치는 프로젝트 루트. TAG는 새 고유 값으로 교체한다. 예상 시간·메모리·디스크 사용량은 실측 전 확인 필요. GPU는 요청하지 않으며 로컬 CPU 작업이다. 외부 API 호출 계획은 없으나 실행 환경의 과금 여부는 확인 필요. 실패 원인 확인 전 기존 결과를 삭제하거나 덮어쓰지 않는다.

후속 v3는 실제 P.public_view 전체를 해시하고 의미에 관여하는 주요 환경 토글 및 Python hash probe를 resume 조건에 포함한다. 완료된 r2(v2)의 public_output_sha256은 run의 공개 부분만 해시한 값이다. 별도 compare_backends86 실험은 처음부터 전체 공용 출력을 비교했다. v3와 v2 결과/재개를 섞지 않는다.
