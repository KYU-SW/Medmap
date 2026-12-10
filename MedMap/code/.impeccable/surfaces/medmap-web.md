---
version: 1
slug: "medmap-web"
primary_target: "medmap-web"
related_targets: []
---

## Direction contract

THESIS: 이 화면은 "AI가 병명을 맞히는 결과판"을 거부하고, **확인이 한 칸씩 쌓이는 관측 기록지**가 된다. 질문 하나에 답할 때마다 기록 칸이 하나 채워지고 진단 후보가 그 격자 안에서 자리를 바꾼다. 카테고리 기본형(문진표 앱 카드 나열, 챗봇 말풍선 스크롤)은 쓰지 않는다.

OWN-WORLD: 옅은 청회색 눈금 바탕(#F2F4F5) 위 흰 기록면, 1px 괘선(#D8DEE2), 잉크 글자(#101619), 단 하나의 액센트 딥 틸블루(#0B5661). 벽돌 적색(#A32B1E)은 오류에만. 서체는 Pretendard 한 가족, 숫자는 tabular. 요소는 카드가 아니라 **칸과 괘선**으로 구분한다. 라운드 2/6px, 그라데이션·그림자·AI 아이콘 없음.

STORY: 사용자는 "내가 답한 것 때문에 후보가 움직였다"를 스스로 읽는다. 시작 → 주 증상 1개 + 고정 3문항 → 후보 3개와 첫 질문 → 답변 → 후보 재배치 → 3문항 완료 → 진료에 가져갈 정리 화면.

FIRST VIEWPORT: 상단 56px 헤더(좌 MedMap, 우 진행 ●─●─○ 2/3, 하단 괘선). 본문 최대 1180px. 좌 62%가 질문 영역 — 질문문이 화면에서 가장 큰 타이포(22px semibold), 그 아래 48px 높이 선택 버튼 격자, 하단 좌측에 [다음]. 우 38%는 sticky 후보 패널 — "현재 확인이 필요한 진단 후보" 아래 3행, 각 행은 병명 + 확률 숫자 + 같은 색 얇은 막대 + ↑↓– 기호. 후보 패널은 질문보다 한 단계 작은 위계.

FORM: 근거 방향 7개 중 7번(임상 관측 기록지). 사용자 승인으로 확정. seed key a55ae69a (--scope direction --mode operate). 챌린저 rw-manual-acetate-tab-board(competitive)에서 "새 정보는 위에 얹히고 이전 것은 비쳐 남는다"는 레이어링 규율을, signals-instruments-split-flap-concourse(declined)에서 "변화는 같은 격자 안에서만 일어나고 행 구조는 흔들리지 않는다"는 격자 불변 규율을 이식했다.

FINISH: unreviewed and undocumented is unfinished; this build ends with the finish review, the verdict, DESIGN.md, and every shipping raster carrying its provenance
