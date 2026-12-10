# MedMap 제품 V9 실행 안내 (2026-12-04)

연구용 시연 · 합성 환자 전용 · 의사 로그인 없음.

## 1. 한 번에 켜기(로컬, Docker 없이)
```bash
bash integration/tools/run_demo.sh           # 의사 웹 8768 + 친구 환자 앱 5173, 시연 전용 DB
bash integration/tools/run_demo.sh --reset   # 시연 DB 만 백업 후 비우고 켜기
```
시연 DB = `~/medmap_product_runtime/demo/medmap_demo.sqlite3`(이름에 demo). 비우기는 이름에 demo 가 있는 DB 만, 비우기 전에 자동 백업. 개발·시험 저장소는 건드리지 않음.

## 2. Docker
`integration/docker/DOCKER.md`.

## 3. 저장 방식 바꾸기·되돌리기
| 환경변수 | 기본 | 뜻 |
|---|---|---|
| `MEDMAP_STORE_BACKEND` | `sqlite` | `json` = V8 방식(환자별 JSON 파일, 중계 메시지는 메모리) |
| `MEDMAP_DB_PATH` | `$MEDMAP_VISIT_STORE/medmap.sqlite3` | SQLite 파일 |
| `MEDMAP_VISIT_STORE` | `integration/.demo_visit_store` | 저장 폴더(JSON 방식의 파일 위치) |
| `MEDMAP_TRACK_A_CDSS` | 연구 worktree base11_combo | 엔진 위치(다른 로컬 엔진으로 바꿀 수 있음) |
| `MEDMAP_CORS_ORIGINS` | localhost 5173·capacitor | 환자 앱 주소 |

- V8 JSON → SQLite 이전: `PYTHONPATH=integration:. python -m medmap_integration.dbtools migrate-json --src <JSON 폴더> --db <sqlite>`
  - 먼저 원본 폴더를 tar.gz + SHA-256 으로 백업, 원본은 바꾸지 않음(이전 전후 해시 비교), 여러 번 실행해도 중복 없음(같은 판 번호의 내용이 다르면 중단).
- SQLite → JSON 되돌리기: `... dbtools export-json --out <새 폴더>` 후 `MEDMAP_STORE_BACKEND=json MEDMAP_VISIT_STORE=<새 폴더>` 로 서버 실행.
- 점검: `... dbtools check --db <sqlite>`(무결성·외래키·행 수).

## 4. 환자 앱(친구 앱) 서버 주소
연결 화면의 '병원 서버 주소'(기본 `http://127.0.0.1:8768`). 실제 휴대폰은 의사 PC 의 와이파이 주소로 바꾼다 — **이번 V9 에서 실제 휴대폰 시험은 하지 않음(사용자 결정), 미검증**.
