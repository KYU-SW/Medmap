"""최소 RTF → 텍스트 변환기(외부 패키지 없음). 무시 대상 그룹({\\* ...}, 글꼴·색·스타일 표 등)은 버리고
\\par·\\line → 줄바꿈, \\tab → 탭, \\'hh(cp1252)·\\uN 을 문자로 바꾼다. RTF 원문 줄바꿈(CR/LF)은 의미가 없으므로 버린다.
다운로드 자료(신뢰하지 않는 데이터)를 '데이터로만' 읽는다 — 실행·평가 없음."""
from __future__ import annotations

import re

_DESTS = frozenset({"fonttbl", "colortbl", "stylesheet", "info", "pict", "header", "footer", "headerl", "headerr", "footerl", "footerr",
                    "listtable", "listoverridetable", "rsidtbl", "generator", "xmlnsdecl", "themedata", "colorschememapping",
                    "latentstyles", "datastore", "filetbl", "revtbl", "pgdsctbl", "object", "fldinst", "footnote"})
_WORD = re.compile(r"\\([a-zA-Z]+)(-?\d+)? ?")


def rtf_to_text(s: str) -> str:
    out: list[str] = []
    stack: list[bool] = []
    skip = False
    i, n = 0, len(s)
    while i < n:
        c = s[i]
        if c == "{":
            stack.append(skip)
            i += 1
            if s.startswith("\\*", i):
                skip = True
            else:
                m = _WORD.match(s, i)
                if m and m.group(1) in _DESTS:
                    skip = True
            continue
        if c == "}":
            skip = stack.pop() if stack else False
            i += 1
            continue
        if c == "\\":
            nx = s[i + 1] if i + 1 < n else ""
            if nx in "\\{}":
                if not skip:
                    out.append(nx)
                i += 2
                continue
            if nx == "'":
                if not skip:
                    out.append(bytes.fromhex(s[i + 2:i + 4]).decode("cp1252", "replace"))
                i += 4
                continue
            m = _WORD.match(s, i)
            if m:
                w, arg = m.group(1), m.group(2)
                i = m.end()
                if not skip:
                    if w in ("par", "line", "sect", "page"):
                        out.append("\n")
                    elif w == "tab":
                        out.append("\t")
                    elif w == "u" and arg is not None:
                        v = int(arg)
                        out.append(chr(v + 65536 if v < 0 else v))
                if w == "u" and i < n and s[i] not in "\\{}":
                    i += 1                                   # \uc1 대체 문자 건너뜀
                continue
            if not skip and nx == "~":
                out.append(" ")
            i += 2
            continue
        if c in "\r\n":
            i += 1
            continue
        if not skip:
            out.append(c)
        i += 1
    return "".join(out)
