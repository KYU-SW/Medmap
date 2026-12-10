"""EXP-02 PE 판독문 규칙 v3(별도 모듈 — v2 `mimic_adapter.sentence_category` 는 수정하지 않고 결과 위에 덧씌운다).

근거: MIMIC-IV-Ext-PE DEV 분할 공개 집계만(outputs/ext_pe_dev_v3_analysis_*, ext_pe_dev_terms_*). TEST 미사용.
창(8단어) 확장이 아니라 '구조' 규칙:
  NEG_INHERIT  같은 절 앞쪽 부정어 + 용어 바로 앞 연결 표현(to suggest / presence of / evidence of …)
               → 부정 범위가 용어까지 이어진 것으로 본다. 부정어와 연결 표현 사이에 새 긍정 절('and there is/are')이 있으면 적용 안 함.
               연결 표현만 있고 부정어가 없으면('findings to suggest PE') 바꾸지 않는다.
  NEG_STUDY    'negative (CT|CTA)? (exam|examination|study|scan|evaluation) for' 바로 뒤 용어 → 음성
  CHRONIC_POST 용어 뒤 같은 절에 unchanged/stable/similar to/again seen/previously seen/chronic → 지속·만성(급성 아님)
  ACUTE_MIX    만성·지속으로 분류된 문장에 부정되지 않은 'acute' → 급성 양성(Ext-PE 정의: 급성+만성 혼재 = 급성)
변형: v3a = NEG_INHERIT + NEG_STUDY · v3b = v3a + CHRONIC_POST + ACUTE_MIX
"""
from __future__ import annotations

import re

import mimic_adapter as A

NODE = "CONCEPT:ctpa_filling_defect"
VARIANTS = {"v2": set(), "v3a": {"NEG_INHERIT", "NEG_STUDY"}, "v3b": {"NEG_INHERIT", "NEG_STUDY", "CHRONIC_POST", "ACUTE_MIX"}}
POS_CATS = {"EXPLICIT_POSITIVE", "PERSISTENT_POSITIVE", "CHRONIC_POSITIVE"}
CONNECTOR = re.compile(
    r"\b(to suggest|to indicate|suggestive of|suggesting|indicative of|(?:for|of) (?:the )?presence of|presence of|"
    r"consistent with|compatible with|diagnostic of|evidence (?:of|for))\s+(?:an?\s+|the\s+|any\s+)?"
    r"(?:(?:acute|central|main|lobar|segmental|subsegmental|large|small|saddle|occlusive|nonocclusive|non-occlusive)\s+)*$", re.I)
AFFIRM_BREAK = re.compile(r"\band there (?:is|are)\b", re.I)
NEG_STUDY = re.compile(r"\bnegative\s+(?:ct\s+|cta\s+|ctpa\s+)?(?:exam|examination|study|scan|evaluation)\s+for\s+"
                       r"(?:an?\s+|the\s+|any\s+)?(?:acute\s+)?$", re.I)
CHRONIC_POST = re.compile(r"\b(unchanged|stable|similar (?:in appearance )?to|again (?:seen|noted|demonstrated)|"
                          r"previously (?:seen|noted|demonstrated|described)|chronic)\b", re.I)
ACUTE_UNNEG = re.compile(r"(?<!no )(?<!not )(?<!without )\bacute\b", re.I)
NEG_BEFORE_ACUTE = re.compile(r"\b(no|not|without|negative for)\s+(?:\w+\s+){0,2}acute\b", re.I)


def _clause_before(sent: str, m: re.Match) -> str:
    pre = sent[:m.start()]
    br = list(A.SCOPE_BREAK.finditer(pre))
    return pre[br[-1].end():] if br else pre


def _clause_after(sent: str, m: re.Match) -> str:
    post = sent[m.end():]
    br = A.SCOPE_BREAK.search(post)
    return post[:br.start()] if br else post


def sentence_category_v3(sent: str, m: re.Match, node: str = NODE, variant: str = "v3b") -> str:
    rules = VARIANTS[variant]
    cat = A.sentence_category(sent, m, node)
    if node != NODE or not rules:
        return cat
    clause = _clause_before(sent, m)
    if cat in POS_CATS and "NEG_STUDY" in rules and NEG_STUDY.search(clause):
        return "EXPLICIT_NEGATIVE"
    if cat in POS_CATS and "NEG_INHERIT" in rules:
        c = CONNECTOR.search(clause)
        if c:
            before = clause[:c.start()]
            negs = list(A.NEG_PRE.finditer(before))
            if negs and not AFFIRM_BREAK.search(before[negs[-1].end():]):
                return "EXPLICIT_NEGATIVE"
    if cat == "EXPLICIT_POSITIVE" and "CHRONIC_POST" in rules:
        cm = CHRONIC_POST.search(_clause_after(sent, m))
        if cm:
            cat = "CHRONIC_POSITIVE" if cm.group(1).lower() == "chronic" else "PERSISTENT_POSITIVE"
    if cat in ("CHRONIC_POSITIVE", "PERSISTENT_POSITIVE") and "ACUTE_MIX" in rules:
        if ACUTE_UNNEG.search(sent) and not NEG_BEFORE_ACUTE.search(sent):
            return "EXPLICIT_POSITIVE"
    return cat


def mention_categories(body: str, variant: str) -> tuple:
    out = []
    for sent in A.split_sentences(body):
        for m in re.finditer(A.RAD_TERMS[NODE][0], sent, re.I):
            out.append(sentence_category_v3(sent, m, NODE, variant))
    return tuple(dict.fromkeys(out))
