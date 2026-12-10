"""EXP-DO-01B 실행 증적 기록기. 실행마다 JSON 1개를 남긴다(새 실험용 — 과거 실행에 소급 적용하지 않는다).

기록 항목
  - 코드 파일 SHA-256(실행 전, 실행 후 — 실행 중 변경 검출)
  - 프로토콜·manifest·lock 파일 SHA-256
  - 환경: python 실행 파일·버전·플랫폼, 지정 패키지 버전(importlib.metadata, 미설치는 NOT_INSTALLED)
  - 명령(argv 목록), 작업 폴더, 시작·종료 시각, 종료 코드
  - 입력 파일: 크기·mtime(사전·사후), 선택적으로 SHA-256(크기 상한 이하만 — 대용량 원본은 크기·mtime 만)
  - 로그·테스트 로그 경로와 SHA-256(종료 후)
  - 출력 파일 SHA-256(종료 후)
무결성 판정: INTACT / CHANGED_DURING_RUN(코드·입력 변경) / MISSING
기록 파일은 O_EXCL 로 만든다(덮어쓰기 금지). 권한 600.
"""
from __future__ import annotations

import hashlib
import json
import os
import platform
import sys
from dataclasses import dataclass, field
from datetime import datetime, timezone
from importlib import metadata
from pathlib import Path

SHA_MAX_BYTES_DEFAULT = 64 * 1024 * 1024        # 이보다 큰 입력 파일은 SHA 생략(크기·mtime 만) — 대용량 원본 재해시 비용 방지


def sha256_file(p: Path, chunk: int = 1 << 20) -> str:
    h = hashlib.sha256()
    with open(p, "rb") as f:
        while True:
            b = f.read(chunk)
            if not b:
                break
            h.update(b)
    return h.hexdigest()


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


def file_state(p, with_sha: bool, sha_max: int = SHA_MAX_BYTES_DEFAULT) -> dict:
    p = Path(p)
    if not p.exists():
        return {"path": str(p), "exists": False}
    st = p.stat()
    d = {"path": str(p), "exists": True, "size": st.st_size, "mtime_ns": st.st_mtime_ns}
    if with_sha and st.st_size <= sha_max:
        d["sha256"] = sha256_file(p)
    elif with_sha:
        d["sha256"] = "SKIPPED_SIZE_OVER_LIMIT"
    return d


def env_info(packages=()) -> dict:
    vers = {}
    for name in packages:
        try:
            vers[name] = metadata.version(name)
        except metadata.PackageNotFoundError:
            vers[name] = "NOT_INSTALLED"
    return {"python_executable": sys.executable, "python_version": sys.version.split()[0], "platform": platform.platform(),
            "packages": vers}


@dataclass
class RunRecord:
    run_id: str
    record_path: Path
    code_files: list
    protocol_files: list
    input_files: list
    command: list
    log_path: str | None = None
    test_log_path: str | None = None
    packages: tuple = ("numpy", "pandas", "pyyaml", "scikit-learn")
    input_sha_max: int = SHA_MAX_BYTES_DEFAULT
    data: dict = field(default_factory=dict)

    def start(self) -> dict:
        if Path(self.record_path).exists():
            raise FileExistsError(f"증적 파일 이미 존재: {self.record_path}(덮어쓰기 금지)")
        self.data = {
            "schema": "do01b-provenance-v1", "run_id": self.run_id, "started_at": _now(), "cwd": os.getcwd(),
            "command": [str(x) for x in self.command], "env": env_info(self.packages),
            "code_before": [file_state(p, True) for p in self.code_files],
            "protocol": [file_state(p, True) for p in self.protocol_files],
            "inputs_before": [file_state(p, True, self.input_sha_max) for p in self.input_files],
            "log_path": self.log_path, "test_log_path": self.test_log_path, "status": "STARTED",
        }
        self._write(create=True)
        return self.data

    def finish(self, returncode: int, output_files=()) -> dict:
        if not self.data:
            raise RuntimeError("start() 먼저")
        self.data["finished_at"] = _now()
        self.data["returncode"] = int(returncode)
        self.data["code_after"] = [file_state(p, True) for p in self.code_files]
        self.data["inputs_after"] = [file_state(p, True, self.input_sha_max) for p in self.input_files]
        self.data["outputs"] = [file_state(p, True) for p in output_files]
        for k in ("log_path", "test_log_path"):
            v = self.data.get(k)
            self.data[f"{k}_state"] = file_state(v, True) if v else None
        self.data["integrity"] = integrity(self.data)
        self.data["status"] = "FINISHED"
        self._write(create=False)
        return self.data

    def _write(self, create: bool) -> None:
        p = Path(self.record_path)
        p.parent.mkdir(parents=True, exist_ok=True)
        txt = json.dumps(self.data, ensure_ascii=False, indent=1)
        if create:
            fd = os.open(p, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
            with os.fdopen(fd, "w", encoding="utf-8") as f:
                f.write(txt)
        else:
            tmp = p.with_suffix(p.suffix + ".tmp")
            fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
            with os.fdopen(fd, "w", encoding="utf-8") as f:
                f.write(txt)
            os.replace(tmp, p)
        os.chmod(p, 0o600)


def _same(a: dict, b: dict) -> bool:
    keys = ("exists", "size", "mtime_ns", "sha256")
    return all(a.get(k) == b.get(k) for k in keys)


def integrity(d: dict) -> dict:
    """사전·사후 비교. 코드·입력이 실행 중 바뀌었거나 사라졌으면 그 경로를 나열."""
    code_changed = [a["path"] for a, b in zip(d["code_before"], d["code_after"]) if not _same(a, b)]
    input_changed = [a["path"] for a, b in zip(d["inputs_before"], d["inputs_after"]) if not _same(a, b)]
    missing = [x["path"] for x in d["code_before"] + d["inputs_before"] + d["protocol"] if not x.get("exists")]
    status = "MISSING" if missing else "CHANGED_DURING_RUN" if (code_changed or input_changed) else "INTACT"
    return {"status": status, "code_changed": code_changed, "input_changed": input_changed, "missing": missing}
