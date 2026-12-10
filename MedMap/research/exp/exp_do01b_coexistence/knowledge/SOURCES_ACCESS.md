# 지식 출처 접근 기록 (재현 경로) — EXP-DO-01B

- 목적: `relations.yaml`·`KNOWLEDGE_AUDIT.md` 가 인용한 출처를 다시 찾을 수 있게 서지·URL·접근일·접근 경로만 남긴다.
- **원자료(PDF·초록 JSON·전문 XML)는 이 저장소에 복사하지 않는다(재배포 금지).**
  - 원자료는 작성 세션의 임시 폴더(scratchpad)에만 있고, 재부팅·정리 시 사라진다.
  - 아래 SHA-256 앞 16자는 같은 파일을 다시 받았을 때 대조하는 용도다. 파일을 공유한다는 뜻이 아니다.
- 접근일은 임시 폴더의 파일 수정 시각(KST)이다. 서지·URL·확인 수준은 `KNOWLEDGE_AUDIT.md` §1 표를 그대로 옮겼다.
- 재취득 경로
  - 초록: Europe PMC REST API `https://www.ebi.ac.uk/europepmc/webservices/rest/search?query=EXT_ID:<PMID>&resultType=core&format=json`
  - 전문 XML: `https://www.ebi.ac.uk/europepmc/webservices/rest/<PMCID>/fullTextXML`
  - GOLD: 아래 URL 의 PDF

## 1. 출처 목록(KNOWLEDGE_AUDIT §1 그대로)

| S-ID | 서지 | URL | 확인 수준 | 연구 유형 |
|---|---|---|---|---|
| S01 | GOLD. Pocket Guide to COPD Diagnosis, Management and Prevention, 2026 Edition v1.1 (20 Nov 2025) | https://goldcopd.org/wp-content/uploads/2025/11/GOLD-Pocket-Guide-2026-v1.1-20Nov2025_WMV.pdf | [원문] | 국제 전략 보고서(요약판) |
| S02 | Konstantinides SV et al. 2019 ESC Guidelines for the diagnosis and management of acute pulmonary embolism. Eur Heart J 2020;41:543-603. doi:10.1093/eurheartj/ehz405. PMID 31504429 | https://academic.oup.com/eurheartj/article/41/4/543/5556136 | [원문-발췌]. 권고 등급은 [기억] | 진료지침 |
| S03 | Aleva FE et al. Prevalence and localization of PE in unexplained AE-COPD: systematic review and meta-analysis. Chest 2017;151:544-554. doi:10.1016/j.chest.2016.07.034. PMID 27522956 | https://europepmc.org/article/MED/27522956 | [초록] | 체계적 문헌고찰·메타분석(7편, 880명) |
| S04 | Couturaud F et al. Prevalence of PE among patients with COPD hospitalized with acutely worsening respiratory symptoms (PEP). JAMA 2021;325:59-68. doi:10.1001/jama.2020.23567. PMID 33399840 | https://europepmc.org/article/MED/33399840 | [초록] | 다기관 단면 연구 + 전향 추적(740명) |
| S05 | Mismetti V et al. Predictors of PE in COPD patients admitted for worsening respiratory symptoms: an IPD meta-analysis. Eur J Intern Med 2025;131:65-70. doi:10.1016/j.ejim.2024.08.020. PMID 39256101 | https://europepmc.org/article/MED/39256101 | [초록] | 개별 환자 자료 메타분석(PEP + SLICE 중재군, 1110명) |
| S06 | Jiménez D et al. Effect of a PE diagnostic strategy on clinical outcomes in patients hospitalized for COPD exacerbation (SLICE). JAMA 2021;326:1277-1285. doi:10.1001/jama.2021.14846. PMID 34609451 | https://europepmc.org/article/MED/34609451 | [초록] | 무작위 임상시험(746명) |
| S07 | Rodríguez C et al. Adjusted D-dimer cutoff levels to rule out PE in patients hospitalized for COPD exacerbation: results from the SLICE trial. Thromb J 2022;20:10. doi:10.1186/s12959-022-00368-0. PMID 35241119 | https://europepmc.org/article/MED/35241119 (PMC8892792) | [초록] + [원문] 한계 절 | RCT 중재군 사후분석(368명) |
| S08 | Tillie-Leblond I et al. PE in patients with unexplained exacerbation of COPD: prevalence and risk factors. Ann Intern Med 2006;144:390-396. doi:10.7326/0003-4819-144-6-200603210-00005. PMID 16549851 | https://europepmc.org/article/MED/16549851 | [초록] | 단일기관 전향 코호트(211명) |
| S09 | Mai V et al. COPD exacerbation purulence status and its association with PE: systematic review with meta-analysis. ERJ Open Res 2025;11:00202-2025. doi:10.1183/23120541.00202-2025. PMID 41220828 | https://europepmc.org/article/MED/41220828 | [초록] | 체계적 문헌고찰·메타분석(14편, 5056명) |
| S10 | Le Gal G et al. Prediction of PE in the emergency department: the revised Geneva score. Ann Intern Med 2006;144:165-171. doi:10.7326/0003-4819-144-3-200602070-00004. PMID 16461960 | https://europepmc.org/article/MED/16461960 | [초록] | 도출·외부 검증 |
| S11 | Wells PS et al. Derivation of a simple clinical model to categorize patients' probability of PE. Thromb Haemost 2000;83:416-420. doi:10.1055/s-0037-1613830. PMID 10744147 | https://europepmc.org/article/MED/10744147 | [초록] | 도출(80%)·내부 검증(20%) |
| S12 | Wells PS et al. Excluding PE at the bedside without diagnostic imaging (ED). Ann Intern Med 2001;135:98-107. doi:10.7326/0003-4819-135-2-200107170-00010. PMID 11453709 | https://europepmc.org/article/MED/11453709 | [초록] | 전향 관리 연구(930명) |
| S13 | van der Hulle T et al. Simplified diagnostic management of suspected PE (YEARS). Lancet 2017;390:289-297. doi:10.1016/S0140-6736(17)30885-1. PMID 28549662 | https://europepmc.org/article/MED/28549662 | [초록] | 전향 다기관 코호트(3465명) |
| S14 | Righini M et al. Age-adjusted D-dimer cutoff levels to rule out PE: the ADJUST-PE study. JAMA 2014;311:1117-1124. doi:10.1001/jama.2014.2135. PMID 24643601 | https://europepmc.org/article/MED/24643601 | [초록] | 전향 관리 결과 연구(3346명) |
| S15 | Kline JA et al. Clinical criteria to prevent unnecessary diagnostic testing in ED patients with suspected PE (PERC 도출). J Thromb Haemost 2004;2:1247-1255. doi:10.1111/j.1538-7836.2004.00790.x. PMID 15304025 | https://europepmc.org/article/MED/15304025 | [초록] | 도출·검증 |
| S16 | Kline JA et al. Prospective multicenter evaluation of the PERC. J Thromb Haemost 2008;6:772-780. doi:10.1111/j.1538-7836.2008.02944.x. PMID 18318689 | https://europepmc.org/article/MED/18318689 | [초록] | 전향 다기관(8138명) |
| S17 | Freund Y et al. PROPER randomized clinical trial (PERC). JAMA 2018;319:559-566. doi:10.1001/jama.2017.21904. PMID 29450523 | https://europepmc.org/article/MED/29450523 | [초록] | 군집 무작위 교차 비열등성 시험 |
| S18 | Schouten HJ et al. Diagnostic accuracy of conventional or age adjusted D-dimer cut-off values in older patients with suspected VTE: SR and MA. BMJ 2013;346:f2492. doi:10.1136/bmj.f2492. PMID 23645857 | https://europepmc.org/article/MED/23645857 | [초록] | 체계적 문헌고찰·메타분석(13 코호트, 12,497명) |
| S19 | Raja AS et al. Evaluation of patients with suspected acute PE: Best practice advice from the ACP. Ann Intern Med 2015;163:701-711. doi:10.7326/M14-1772. PMID 26414967 | https://europepmc.org/article/MED/26414967 | [초록] | 실무 권고(형식적 SR 아님, 초록에 명시) |
| S20 | Stein PD et al. Clinical characteristics of patients with acute PE: data from PIOPED II. Am J Med 2007;120:871-879. doi:10.1016/j.amjmed.2007.03.024. PMID 17904458 | https://europepmc.org/article/MED/17904458 | [초록] | 전향 다기관 진단 연구 자료 분석 |
| S21 | Clarke SY et al. Prevalence and assessment of pain and dyspnoea in AECOPD: systematic review. Chron Respir Dis 2022;19:14799731221105518. doi:10.1177/14799731221105518. PMID 35698999 | https://europepmc.org/article/MED/35698999 | [초록] | 체계적 문헌고찰(4편) |
| S22 | Jiao X et al. The 3-level Wells score combined with D-dimer ... in hospitalized AECOPD: multicentre cohort. Int J Cardiol Heart Vasc 2024;55:101533. doi:10.1016/j.ijcha.2024.101533. PMID 39624152 | https://europepmc.org/article/MED/39624152 | [초록] | 다기관 단면(중국 13개 병원, 731명) |
| S23 | Sadeghi S et al. Diagnostic value of D-dimer in detecting PE in acute COPD exacerbation. Tanaffos 2020;19:371-379. PMID 33959175 | https://europepmc.org/article/MED/33959175 | [초록] | 단일 연구(112명) |
| S24 | Celli BR et al. An updated definition and severity classification of COPD exacerbations: the Rome proposal. Am J Respir Crit Care Med 2021;204:1251-1258. doi:10.1164/rccm.202108-1819PP. PMID 34570991 | https://europepmc.org/article/MED/34570991 | 서지만 확인(초록 없음). 수치는 S01 그림 4.2(원문)에서 확인 | 전문가 합의 제안 |
| S25 | ACEP Clinical Policies Subcommittee. Clinical policy: suspected acute VTE. Ann Emerg Med 2018;71:e59-e109. PMID 29681319 | https://europepmc.org/article/MED/29681319 | 서지만 확인. 내용 [기억] | 진료 정책 |

## 2. 작성 세션에서 받은 원자료 파일(복사하지 않음, 대조용 지문만)

| 임시 파일(상대 경로) | 크기(byte) | 접근 시각(KST) | SHA-256 앞 16자 | 비고 |
|---|---|---|---|---|
| `epmc/10744147.json` | 7023 | 2026-11-24 01:17 | `5c0476b2202acab8` | PMID 10744147 초록(Europe PMC) |
| `epmc/15304025.json` | 190 | 2026-11-24 01:17 | `b429e25e7813a9e2` | 오류 응답·빈 응답(접근 실패 기록 참조) |
| `epmc/16461960.json` | 6469 | 2026-11-24 01:17 | `14d18b47a4a4df6d` | PMID 16461960 초록(Europe PMC) |
| `epmc/16549854.json` | 3777 | 2026-11-24 01:19 | `4fb3d35194633df2` | PMID 16549854 초록(Europe PMC) |
| `epmc/18318689.json` | 6992 | 2026-11-24 01:17 | `5bb6161d48d1376e` | PMID 18318689 초록(Europe PMC) |
| `epmc/23645857.json` | 7307 | 2026-11-24 01:19 | `eef91cd4364a05f4` | PMID 23645857 초록(Europe PMC) |
| `epmc/24643601.json` | 190 | 2026-11-24 01:17 | `b429e25e7813a9e2` | 오류 응답·빈 응답(접근 실패 기록 참조) |
| `epmc/26414967.json` | 7930 | 2026-11-24 01:21 | `7d177fa068d387e7` | PMID 26414967 초록(Europe PMC) |
| `epmc/27522956.json` | 7792 | 2026-11-24 01:15 | `a90533f93b602679` | PMID 27522956 초록(Europe PMC) |
| `epmc/28549662.json` | 14703 | 2026-11-24 01:17 | `e0278683230ebd12` | PMID 28549662 초록(Europe PMC) |
| `epmc/29450523.json` | 12429 | 2026-11-24 01:18 | `9fa65931bd1031d8` | PMID 29450523 초록(Europe PMC) |
| `epmc/29681319.json` | 4208 | 2026-11-24 01:20 | `5b693421df7061c4` | PMID 29681319 초록(Europe PMC) |
| `epmc/31504429.json` | 20829 | 2026-11-24 01:19 | `8f25b264d1326478` | PMID 31504429 초록(Europe PMC) |
| `epmc/33399840.json` | 16959 | 2026-11-24 01:16 | `3d3b07d1266c9161` | PMID 33399840 초록(Europe PMC) |
| `epmc/34570644.json` | 8960 | 2026-11-24 01:19 | `9d29169fcbab73f8` | PMID 34570644 초록(Europe PMC) |
| `epmc/34609451.json` | 18196 | 2026-11-24 01:20 | `09f7bfb0c88d7b4b` | PMID 34609451 초록(Europe PMC) |
| `epmc2/ddimer_copd.json` | 21552 | 2026-11-24 01:22 | `dc3c6c84af402f2b` |  |
| `epmc2/mai.json` | 6669 | 2026-11-24 01:21 | `7f85989aa0037085` |  |
| `epmc2/rome.json` | 9689 | 2026-11-24 01:20 | `1d4ab48ef930a904` |  |
| `epmc2/tillie.json` | 190 | 2026-11-24 01:22 | `b429e25e7813a9e2` | 오류 응답·빈 응답(접근 실패 기록 참조) |
| `epmc2/wells2001.json` | 8273 | 2026-11-24 01:21 | `42a2b2e74afa07e5` |  |
| `epmc3/PMC7786241.xml` | 150 | 2026-11-24 01:23 | `2d18508e0c915d42` | 오류 응답·빈 응답(접근 실패 기록 참조) |
| `epmc3/PMC8892792.xml` | 73682 | 2026-11-24 01:23 | `ee760e2397489d1e` | 전문 XML |
| `epmc3/adjust.json` | 15292 | 2026-11-24 01:20 | `1627c1ebc494c6d5` |  |
| `epmc3/pep.xml` | 150 | 2026-11-24 01:21 | `74e93844e82fc782` | 오류 응답·빈 응답(접근 실패 기록 참조) |
| `epmc3/perc2004.json` | 6005 | 2026-11-24 01:20 | `45bf5f7ce4955d76` |  |
| `epmc3/slice.xml` | 150 | 2026-11-24 01:21 | `42683a6db2db4d95` | 오류 응답·빈 응답(접근 실패 기록 참조) |
| `epmc4/acep.json` | 4208 | 2026-11-24 01:24 | `5b693421df7061c4` |  |
| `epmc4/acp.json` | 7930 | 2026-11-24 01:24 | `7d177fa068d387e7` |  |
| `epmc4/pioped.json` | 9696 | 2026-11-24 01:24 | `a6bc01c301b4ace4` |  |
| `epmc4/tillie.json` | 7472 | 2026-11-24 01:24 | `545653805f69226c` |  |
| `gold/p45.png` | 129913 | 2026-11-24 01:18 | `1e7f3b32b53043fb` | GOLD Pocket Guide 그림 쪽 렌더링(원문 판독용) |
| `gold/p46.png` | 246939 | 2026-11-24 01:18 | `bfd7b3f71239426a` | GOLD Pocket Guide 그림 쪽 렌더링(원문 판독용) |
| `gold/p47.png` | 118927 | 2026-11-24 01:18 | `b36f907e039216b9` | GOLD Pocket Guide 그림 쪽 렌더링(원문 판독용) |
| `gold/p48.png` | 148481 | 2026-11-24 01:18 | `0274f0821c1c7bb4` | GOLD Pocket Guide 그림 쪽 렌더링(원문 판독용) |
| `gold/p49.png` | 227354 | 2026-11-24 01:18 | `81e5419c4627b60d` | GOLD Pocket Guide 그림 쪽 렌더링(원문 판독용) |
| `gold/p50.png` | 189117 | 2026-11-24 01:18 | `322d99a08c17d654` | GOLD Pocket Guide 그림 쪽 렌더링(원문 판독용) |
| `gold/pg2026.pdf` | 17094736 | 2026-11-24 01:18 | `eeae84de8077c7f6` | S01 GOLD 2026 Pocket Guide v1.1 원본 PDF — 재배포 금지 |
| `gold/pg2026.txt` | 42174 | 2026-11-24 01:18 | `8360210a79f90fc8` | S01 PDF 텍스트 추출본 |

## 3. 로컬 지식원(이 저장소 밖, 사용자 로컬 사본)

| 출처 | 경로 | 버전 |
|---|---|---|
| HPO | `~/medmap/data/hpo/hp.obo` | data-version hp/releases/2026-09-01 |
| DisMech | `~/medmap/data/dismech/raw/dismech/kb/disorders/` | commit eaa5fe99 |

## 4. 주의

- 이 목록은 작성 시점(2026-11-24)의 접근 기록이다. 재접근 시 출처 판본이 바뀌었을 수 있다. 지문(SHA)이 다르면 내용을 다시 대조해야 한다.
- 파일명이 PMID 가 아닌 항목(rome·tillie·mai·acep·acp·pioped·adjust·perc2004·ddimer_copd·wells2001)은 작성 세션이 붙인 이름이다. 대응 출처는 §1 서지로 찾는다.
