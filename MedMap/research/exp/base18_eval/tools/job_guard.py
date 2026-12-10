"""BASE-18 실행 관리 — 작업별 메모리 감시(전역 ram_guard.sh 는 그대로 두고 이번 실험에만 사용, 2026-12-04).

전역 ram_guard 는 '시스템 전체 RAM' 으로 판단해 메모리를 쓰지 않은 다른 작업(DiagAgent)까지 종료시킨 문제가 있었다.
이 감시기는 대상 프로세스 트리의 RSS 합만 본다:
  - 트리 RSS > limit_gb 이면 그 트리만 종료(SIGTERM → 10초 → SIGKILL).
  - 시스템 사용률 > hard_pct(안전망) 이면서 이 트리가 감시 중인 작업 중 가장 큰 경우에만 종료(가장 큰 작업부터 정리).
    '감시 중인 작업' 목록 = logs/job_guard_registry/<pid> 파일(각 감시기가 자기 트리 RSS 를 주기적으로 기록).
사용: python job_guard.py <root_pid> <limit_gb> <hard_pct> <interval_s> <log>
"""
from __future__ import annotations

import os
import signal
import sys
import time
from pathlib import Path

REG = Path(__file__).resolve().parents[1] / "logs" / "job_guard_registry"


def children(pid):
    out, stack = [], [pid]
    while stack:
        p = stack.pop()
        out.append(p)
        try:
            for c in Path(f"/proc/{p}/task/{p}/children").read_text().split():
                stack.append(int(c))
        except OSError:
            pass
    return out


def rss_kb(pid):
    try:
        for line in Path(f"/proc/{pid}/status").read_text().splitlines():
            if line.startswith("VmRSS:"):
                return int(line.split()[1])
    except OSError:
        return 0
    return 0


def sys_pct():
    m = {}
    for line in Path("/proc/meminfo").read_text().splitlines():
        k, v = line.split(":", 1)
        m[k] = int(v.split()[0])
    return 100.0 * (1 - m["MemAvailable"] / m["MemTotal"])


def kill_tree(pids, log):
    for p in reversed(pids):
        try:
            os.kill(p, signal.SIGTERM)
        except OSError:
            pass
    time.sleep(10)
    for p in reversed(pids):
        try:
            os.kill(p, signal.SIGKILL)
        except OSError:
            pass
    log(f"종료 완료 pids={pids}")


def main():
    root, limit_gb, hard, interval, logf = int(sys.argv[1]), float(sys.argv[2]), float(sys.argv[3]), float(sys.argv[4]), sys.argv[5]
    REG.mkdir(parents=True, exist_ok=True)
    me = REG / str(root)

    def log(msg):
        with open(logf, "a") as f:
            f.write(time.strftime("[%F %T] ") + msg + "\n")
    log(f"시작 root={root} limit={limit_gb}GB hard={hard}%")
    peak = 0.0
    try:
        while os.path.exists(f"/proc/{root}"):
            pids = children(root)
            gb = sum(rss_kb(p) for p in pids) / 1e6
            peak = max(peak, gb)
            me.write_text(f"{gb:.3f}")
            sp = sys_pct()
            if gb > limit_gb:
                log(f"트리 RSS {gb:.2f}GB > {limit_gb}GB → 이 작업만 종료")
                kill_tree(pids, log)
                break
            if sp > hard:
                others = {}
                for f in REG.iterdir():
                    try:
                        if f.name != str(root) and os.path.exists(f"/proc/{f.name}"):
                            others[f.name] = float(f.read_text() or 0)
                    except (OSError, ValueError):
                        pass
                if all(gb >= v for v in others.values()):
                    log(f"시스템 {sp:.1f}% > {hard}% 이고 이 작업이 가장 큼({gb:.2f}GB, 다른 감시 작업 {others}) → 이 작업만 종료")
                    kill_tree(pids, log)
                    break
                log(f"시스템 {sp:.1f}% > {hard}% 이지만 더 큰 감시 작업 있음 → 유지({gb:.2f}GB)")
            time.sleep(interval)
        else:
            pass
        log(f"대상 종료 감지 — 감시 종료, 최대 RSS {peak:.2f}GB")
    finally:
        try:
            me.unlink()
        except OSError:
            pass


if __name__ == "__main__":
    main()
