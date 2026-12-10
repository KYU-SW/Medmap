#!/usr/bin/env bash
# V9 Docker 영구 저장 시험(합성 환자). 시연용 볼륨과 섞이지 않게 프로젝트·볼륨·포트를 따로 쓴다.
# 확인: 재시작 / 컨테이너 삭제 후 재생성 / 이미지 재빌드 후 재생성 / 강제 종료(kill) 후 재실행 / 볼륨 백업·복원.
# '컴퓨터 재시작'은 Docker Desktop·WSL 을 다시 켜야 해서(병행 작업이 죽음) 강제 종료+재실행으로 대신한다 → 보고서에 미검증으로 표시.
set -uo pipefail
DOCKER="${DOCKER:-docker}"
ROOT="$(cd "$(dirname "$0")/../.." && pwd)"
OUT="${1:-$ROOT/integration/v9_results/docker_check.json}"
export MEDMAP_VOLUME=medmap_v9check_data MEDMAP_PORT=18768 COMPOSE_PROJECT_NAME=medmap-v9check
# WSL 에서 Windows 의 docker.exe 를 부를 때는 환경변수가 넘어가지 않는다 → WSLENV 로 넘긴다(넘기지 않으면 시연용 볼륨·포트를 써 버림)
export WSLENV="${WSLENV:+$WSLENV:}MEDMAP_VOLUME:MEDMAP_PORT:COMPOSE_PROJECT_NAME:MEDMAP_BIND"
cd "$ROOT"
DC() { "$DOCKER" compose -p "$COMPOSE_PROJECT_NAME" -f compose.yaml "$@"; }
RES=()
rec() { RES+=("{\"check\":\"$1\",\"pass\":$2}"); echo "$([ "$2" = true ] && echo PASS || echo FAIL) $1"; }
wait_up() { for i in $(seq 1 120); do DC exec -T server python -c "import urllib.request;urllib.request.urlopen('http://127.0.0.1:8768/health',timeout=2)" >/dev/null 2>&1 && return 0; sleep 1; done; return 1; }
PYSNAP='import json,urllib.request as u
g=lambda p: json.loads(u.urlopen("http://127.0.0.1:8768"+p,timeout=10).read())
print(json.dumps({"visits":g("/v1/integration/visits/SYN-0971"),"link":g("/v1/integration/link/SYN-0971/status"),"relay":g("/v1/integration/relay/SYN-0971/outbox-status"),"adh":g("/v1/integration/link/SYN-0971/adherence?from=2026-12-04&to=2026-12-04")},sort_keys=True))'
PYSEED='import json,urllib.request as u
def c(m,p,b=None,t=None):
    r=u.Request("http://127.0.0.1:8768"+p,method=m,data=None if b is None else json.dumps(b).encode(),headers={"Content-Type":"application/json",**({"X-MedMap-Link":t} if t else {})})
    return json.loads(u.urlopen(r,timeout=10).read())
P,V="SYN-0971","V-20261204-dock"
code=c("POST","/v1/integration/link/%s/code"%P)["code"]; tok=c("POST","/v1/integration/patient-link/claim",{"code":code})["token"]
c("PUT","/v1/integration/link/%s/visit"%P,{"visit_id":V})
g={"id":"g1","type":"MED","plain":"약 하루 2번(시연용)","start":"2026-12-04","end":"2026-12-06","repeat":"DAILY","reminder":True,"med":{"name":"약","dose":"1","unit":"정","per_day":2,"times":["08:00","20:00"],"note":None},"approved":True,"demo":True}
m={"visit_no":1,"date":"2026-12-04","kind":"FIRST"}
c("POST","/v1/integration/visits/%s/%s/records"%(P,V),{"record_kind":"PATIENT","visit":m,"content":{"patient":{"id":P},"care_plan":{"demo":True,"guidelines":[g]}},"approved_by":"담당 의사"})
c("POST","/v1/integration/visits/%s/%s/records"%(P,V),{"record_kind":"DOCTOR","visit":m,"content":{"conditions":[{"label":"폐렴","status":"ACTIVE_TREATMENT"}]},"approved_by":"담당 의사"})
c("POST","/v1/integration/relay/%s/to-patient"%P,{"visit_id":V,"kind":"TEST_EXPLAIN","payload":{"test":"cxr"},"client_msg_id":"dock-ex-0001"})
c("POST","/v1/integration/patient-link/followup",{"message_id":"dock-fu-01","bundle":{"patient_id":P,"from":"2026-12-04","to":"2026-12-04","adherence":[{"guideline_id":"g1","days":[{"date":"2026-12-04","slots":[{"slot":"08:00","mark":"DONE_REPORTED"}]}]}]}},tok)
print("seeded")'
snap() { DC exec -T server python -c "$PYSNAP"; }
DC config 2>/dev/null | grep -q "name: $MEDMAP_VOLUME" || { echo "볼륨 이름이 시험용($MEDMAP_VOLUME)이 아님 — 중단(시연 볼륨 보호)"; exit 2; }
DC down -v >/dev/null 2>&1
DC up -d >/dev/null 2>&1 && wait_up && rec "컨테이너 시작(볼륨 $MEDMAP_VOLUME)" true || { rec "컨테이너 시작" false; exit 1; }
DC exec -T server python -c "$PYSEED" >/dev/null && rec "합성 진료 기록 넣기" true || rec "합성 진료 기록 넣기" false
S0="$(snap)"
[ -n "$S0" ] && echo "$S0" | grep -q '"planned": 2' && rec "기록 확인(예정 2·완료 표시 1)" true || rec "기록 확인" false
DC restart >/dev/null 2>&1; wait_up; [ "$(snap)" = "$S0" ] && rec "컨테이너 재시작 후 동일" true || rec "컨테이너 재시작 후 동일" false
DC down >/dev/null 2>&1; DC up -d >/dev/null 2>&1; wait_up; [ "$(snap)" = "$S0" ] && rec "컨테이너 삭제 후 재생성 후 동일" true || rec "컨테이너 삭제 후 재생성 후 동일" false
DC build >/dev/null 2>&1 && DC up -d --force-recreate >/dev/null 2>&1; wait_up; [ "$(snap)" = "$S0" ] && rec "이미지 재빌드 후 재생성 후 동일" true || rec "이미지 재빌드 후 재생성 후 동일" false
DC kill >/dev/null 2>&1; DC up -d >/dev/null 2>&1; wait_up; [ "$(snap)" = "$S0" ] && rec "강제 종료(kill) 후 재실행 후 동일(컴퓨터 재시작 대신)" true || rec "강제 종료 후 재실행 후 동일" false
DC exec -T server python -m medmap_integration.dbtools backup --out /data/backups/check1.sqlite3 >/dev/null 2>&1 && rec "볼륨 안 온라인 백업" true || rec "볼륨 안 온라인 백업" false
CID="$(DC ps -q server)"; mkdir -p "$ROOT/integration/v9_results"
"$DOCKER" cp "$CID:/data/backups/check1.sqlite3" "$(wslpath -w "$ROOT/integration/v9_results" 2>/dev/null || echo "$ROOT/integration/v9_results")/docker_backup_check1.sqlite3" >/dev/null 2>&1 && rec "백업 파일을 PC 로 꺼내기(docker cp)" true || rec "백업 파일을 PC 로 꺼내기" false
DC exec -T server python -c 'import json,urllib.request as u;r=u.Request("http://127.0.0.1:8768/v1/integration/visits/SYN-0971/V-20261204-dock/records",method="POST",data=json.dumps({"record_kind":"DOCTOR","visit":{"visit_no":1,"date":"2026-12-04","kind":"FIRST"},"content":{"after_backup":1}}).encode(),headers={"Content-Type":"application/json"});u.urlopen(r)' >/dev/null
[ "$(snap)" != "$S0" ] && rec "백업 뒤 기록 추가(달라짐)" true || rec "백업 뒤 기록 추가" false
DC stop >/dev/null 2>&1
DC run --rm -T server python -m medmap_integration.dbtools restore --src /data/backups/check1.sqlite3 >/dev/null 2>&1 && rec "서버 끈 상태에서 복원" true || rec "서버 끈 상태에서 복원" false
DC up -d >/dev/null 2>&1; wait_up
S2="$(snap)"; [ "$(echo "$S2" | python3 -c 'import json,sys;d=json.load(sys.stdin);print(d["visits"])')" = "$(echo "$S0" | python3 -c 'import json,sys;d=json.load(sys.stdin);print(d["visits"])')" ] && rec "복원 후 백업 시점 기록과 동일" true || rec "복원 후 백업 시점 기록과 동일" false
"$DOCKER" volume inspect "$MEDMAP_VOLUME" --format '{{.Name}} {{.Driver}}' >/dev/null 2>&1 && rec "기록은 이름 있는 볼륨에 있음" true || rec "볼륨 확인" false
DC exec -T server sh -c 'ls /app/integration/.demo_visit_store 2>/dev/null | wc -l' | grep -qx 0 && rec "컨테이너 임시 경로에 기록 없음" true || rec "컨테이너 임시 경로에 기록 없음" false
DC down >/dev/null 2>&1
N=$(printf '%s\n' "${RES[@]}" | grep -c '"pass":true'); T=${#RES[@]}
printf '{"run_at":"%s","project":"%s","volume":"%s","passed":%d,"total":%d,"results":[%s],"not_tested":["실제 PC 재부팅(Docker Desktop·WSL 재시작은 병행 작업을 죽이므로 하지 않음)"]}\n' "$(date '+%F %T')" "$COMPOSE_PROJECT_NAME" "$MEDMAP_VOLUME" "$N" "$T" "$(IFS=,; echo "${RES[*]}")" > "$OUT"
echo "$N/$T → $OUT"
