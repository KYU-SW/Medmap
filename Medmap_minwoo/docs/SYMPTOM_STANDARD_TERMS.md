# 증상 89종 표준 용어 연결표

MedMap 규칙이 읽는 증상 89종을 국제·국내 표준 의학 용어에 하나씩 연결한 표다.
증상 이름은 우리가 정했지만, 각 이름이 표준 용어의 어떤 개념에 해당하는지 확인해 두었다.

## 요약

- **SNOMED CT**(국제 임상 용어 체계): 89종 모두 '임상 소견(clinical finding)' 아래의 현재 쓰이는 개념에 연결된다.
  뜻이 같은 것(=) 84개, 가까운 것(≈) 5개.
- **KCD-9**(한국표준질병·사인분류 제9차, 국내 진단서·보험 청구에 쓰는 코드): 뜻이 같은 것(=) 63개, 가까운 것(≈) 24개, 알맞은 증상 코드가 없는 것 2개.
- **ICD-10-CM**(국제 질병 분류의 미국판, 비교용): 뜻이 같은 것(=) 66개, 가까운 것(≈) 20개, 알맞은 증상 코드가 없는 것 3개.
  KCD와 ICD는 질병 분류라 증상 코드가 SNOMED CT보다 거칠다.
- **부위 구조**: SNOMED CT는 증상을 '발견 부위(finding site) + 이상의 종류'로 정의하고, 89개 중 65개에 발견 부위가 붙어 있다.
  MedMap 규칙도 '부위 + 증상 낱말 → 증상 이름'으로 읽고, 28종에 기본 부위가 있다. 두 체계 모두 증상을 '어디 + 무엇'으로 나누는 같은 구조다.

## 무엇으로 확인했나

- SNOMED CT: SNOMED CT 국제판 2026-07-01 버전. 공개 FHIR 용어 서버 두 곳에서 조회했다(2026-12-11).
  - 개념 찾기: CSIRO Ontoserver(`r4.ontoserver.csiro.au`). '임상 소견'(`404684003`) 아래만 검색했다.
  - 코드·이름·발견 부위 확인: HL7 `tx.fhir.org`의 `$lookup`. 코드 89개 모두 조회됐고, 모두 현재 쓰이는 개념이다.
- KCD-9: 2025년 12월 1일 기준 제9차 개정판. 국가데이터처(구 통계청) 자료를 보여 주는 질병분류정보센터(KOICD, `koicd.kr`)에서
  코드마다 페이지를 열어 코드가 있는지와 한글 이름을 확인했다(2026-12-11). 통계청 분류 사이트(`kssc.kostat.go.kr`)는 인증서 문제로 열리지 않아 쓰지 못했다.
- ICD-10-CM: 미국 국립의학도서관(NLM) Clinical Tables 조회로 코드와 이름을 하나씩 확인했다.
- 앱 기본 부위: `apps/web/src/intake/extractor.ts`의 규칙 89개에서 기본 부위 값을 그대로 옮겼다.
  '말에서'는 기본 부위 없이 환자가 말한 부위를 쓰는 증상이다(저림·부종·떨림·마비·가려움·발진).

## 대응 표시

- `=`: 뜻이 같다.
- `≈`: 가장 가까운 개념이지만 범위가 조금 다르다(더 넓거나 좁다).
- 알맞은 증상 코드 없음: 이 증상만을 뜻하는 코드가 없다(KCD-9: 목 이물감·손발 차가움, ICD-10-CM: 식은땀·목 이물감·손발 차가움).

SNOMED CT에서 `≈`인 것:
- 가래: 가래가 나오는 기침으로 연결(가래만 따로 뜻하는 증상 개념은 검색되지 않음)
- 저림: 감각 이상(저림·찌릿함을 넓게 포함)
- 월경 이상: 불규칙한 월경(앱의 월경 이상이 더 넓음)
- 경련: 발작(앱은 전신 경련을 뜻함)
- 혼란: 이름은 Clouded consciousness, 같은 뜻 이름으로 Confusion

## 쓸 때 주의할 점

- **국내에서 쓸 코드는 KCD-9 칸이다.** ICD-10-CM은 미국판이라 넷째 자리부터 다르다(두통: KCD `R51`, 미국판 `R51.9`).
  KCD는 일부 코드를 다섯째 자리까지 더 나눈다(변비 `K59.0` 아래 `K59.00` 서행성 변비, 요통 `M54.5` 아래 부위별). 이 표는 뜻을 맞춘 것이라 넷째 자리까지만 적었다.
- **KCD-9 확인 출처는 민간 조회 사이트다.** 국가 고시 원문과 다시 대조하지는 않았다.
- **부위를 정하는 기준이 다르다.** 앱은 환자가 아프다고 느끼는 곳(생리통 → 아랫배, 속쓰림 → 복부)을 적고,
  SNOMED CT는 해부학적 기관(자궁, 식도)을 적는다. 그래서 몇 개는 부위 이름이 다르다.
- **진단이 아니다.** 이 표는 증상 이름의 뜻을 맞춘 것이고, 앱이 진단 코드를 붙인다는 뜻이 아니다.
- **SNOMED CT 사용권.** 개념 코드를 문서에 적어 참고하는 것과 달리, 제품에 넣어 쓰려면 SNOMED CT 사용 허가 조건을 따로 확인해야 한다.

## 연결표

| # | 증상(앱) | 앱 기본 부위 | SNOMED CT | SNOMED CT 이름 | SNOMED 발견 부위 | 대응 | KCD-9 | 대응 | ICD-10-CM | 대응 |
|---|---|---|---|---|---|---|---|---|---|---|
| 1 | 두통 | 머리 | `25064002` | Headache | 머리 | = | `R51` 두통 | = | `R51.9` Headache, unspecified | = |
| 2 | 발열 | — | `386661006` | Fever | — | = | `R50.9` 상세불명의 열 | = | `R50.9` Fever, unspecified | = |
| 3 | 기침 | — | `49727002` | Cough | 기도 | = | `R05` 기침 | = | `R05.9` Cough, unspecified | = |
| 4 | 호흡곤란 | — | `267036007` | Dyspnea | 호흡기계 | = | `R06.0` 호흡곤란 | = | `R06.00` Dyspnea, unspecified | = |
| 5 | 가슴 답답함 | 가슴 | `23924001` | Tight chest | 흉부 | = | `R07.3` 기타 흉통 | ≈ | `R07.89` Other chest pain | ≈ |
| 6 | 복통 | 복부 | `21522001` | Abdominal pain | 복부 | = | `R10.4` 기타 및 상세불명의 복통 | = | `R10.9` Unspecified abdominal pain | = |
| 7 | 구토 | — | `422400008` | Vomiting | 위장관 | = | `R11.2` 구토 | = | `R11.10` Vomiting, unspecified | = |
| 8 | 흉통 | 가슴 | `29857009` | Chest pain | 흉부 | = | `R07.4` 상세불명의 흉통 | = | `R07.9` Chest pain, unspecified | = |
| 9 | 인후통 | 목 | `267102003` | Sore throat | 인두·후두 | = | `R07.0` 목구멍의 통증 | = | `R07.0` Pain in throat | = |
| 10 | 콧물 | 코 | `64531003` | Nasal discharge | 코 | = | `J34.8` 코 및 비동의 기타 명시된 장애 | ≈ | `J34.89` Other specified disorders of nose and nasal sinuses | ≈ |
| 11 | 코막힘 | 코 | `68235000` | Nasal congestion | 비강 | = | `R09.8` 순환계통 및 호흡계통의 기타 명시된 증상 및 징후 | ≈ | `R09.81` Nasal congestion | = |
| 12 | 가래 | — | `28743005` | Productive cough | 기도 | ≈ | `R09.3` 이상가래 | ≈ | `R09.3` Abnormal sputum | ≈ |
| 13 | 오한 | — | `43724002` | Chill | — | = | `R68.8` 기타 명시된 전신 증상 및 징후 | ≈ | `R68.83` Chills (without fever) | = |
| 14 | 근육통 | — | `68962001` | Muscle pain | 골격근 | = | `M79.1` 근통 | = | `M79.10` Myalgia, unspecified site | = |
| 15 | 요통 | 허리 | `279039007` | Low back pain | 허리 | = | `M54.5` 요통 | = | `M54.50` Low back pain, unspecified | = |
| 16 | 어지러움 | — | `404640003` | Dizziness | — | = | `R42` 어지럼증 및 어지럼 | = | `R42` Dizziness and giddiness | = |
| 17 | 메스꺼움 | — | `422587007` | Nausea | 상부 위장관 | = | `R11.1` 구역 | = | `R11.0` Nausea | = |
| 18 | 설사 | — | `62315008` | Diarrhea | 소화계 | = | `K59.1` 기능성 설사 | ≈ | `R19.7` Diarrhea, unspecified | = |
| 19 | 변비 | — | `14760008` | Constipation | 장 | = | `K59.0` 변비 | = | `K59.00` Constipation, unspecified | = |
| 20 | 발진 | 피부 | `271807003` | Eruption | 피부 | = | `R21` 발진 및 기타 비특이성 피부발진 | = | `R21` Rash and other nonspecific skin eruption | = |
| 21 | 피로 | — | `84229001` | Fatigue | — | = | `R53` 병감 및 피로 | = | `R53.83` Other fatigue | = |
| 22 | 두근거림 | 가슴 | `80313002` | Palpitations | 심장 | = | `R00.2` 두근거림 | = | `R00.2` Palpitations | = |
| 23 | 저림 | 말에서 (예: 왼쪽 팔) | `91019004` | Paresthesia | 신경 | ≈ | `R20.2` 피부의 지각이상 | = | `R20.2` Paresthesia of skin | = |
| 24 | 소화불량 | 복부 | `162031009` | Indigestion | 상부 위장관 | = | `K30` 기능성 소화불량 | = | `R10.13` Epigastric pain | ≈ |
| 25 | 속쓰림 | 복부 | `16331000` | Heartburn | 식도 | = | `R12` 속쓰림 | = | `R12` Heartburn | = |
| 26 | 식욕부진 | — | `79890006` | Loss of appetite | — | = | `R63.0` 식욕부진 | = | `R63.0` Anorexia | = |
| 27 | 불면 | — | `193462001` | Insomnia | — | = | `G47.0` 수면 개시 및 유지 장애[불면증] | = | `G47.00` Insomnia, unspecified | = |
| 28 | 부종 | 말에서 (예: 왼쪽 팔) | `267038008` | Edema | — | = | `R60.9` 상세불명의 부종 | = | `R60.9` Edema, unspecified | = |
| 29 | 귀 통증 | 귀 | `301354004` | Pain of ear | 귀 | = | `H92.0` 귀통증 | = | `H92.09` Otalgia, unspecified ear | = |
| 30 | 눈 통증 | 눈 | `41652007` | Pain in eye | 눈 | = | `H57.1` 눈통증 | = | `H57.10` Ocular pain, unspecified eye | = |
| 31 | 치통 | 치아 | `27355003` | Toothache | 치아 | = | `K08.8` 치아 및 지지구조의 기타 명시된 장애 | ≈ | `K08.89` Other specified disorders of teeth and supporting structures | ≈ |
| 32 | 식은땀 | — | `83547004` | Cold sweat | 피부 | = | `R61.9` 상세불명의 다한증 | ≈ | 알맞은 증상 코드 없음 | — |
| 33 | 가려움 | 말에서 (예: 왼쪽 팔) | `418290006` | Itching | — | = | `L29.9` 상세불명의 가려움 | = | `L29.9` Pruritus, unspecified | = |
| 34 | 시야 이상 | 눈 | `63102001` | Visual disturbance | 시각계 | = | `H53.9` 상세불명의 시각장애 | = | `H53.9` Unspecified visual disturbance | = |
| 35 | 떨림 | 말에서 (예: 왼쪽 팔) | `26079004` | Tremor | — | = | `R25.1` 상세불명의 떨림 | = | `R25.1` Tremor, unspecified | = |
| 36 | 이명 | 귀 | `60862001` | Tinnitus | 청각계 | = | `H93.1` 이명 | = | `H93.19` Tinnitus, unspecified ear | = |
| 37 | 코피 | 코 | `249366005` | Bleeding from nose | 코 안 혈관 | = | `R04.0` 코피 | = | `R04.0` Epistaxis | = |
| 38 | 객혈 | — | `66857006` | Hemoptysis | 기도 | = | `R04.2` 객혈 | = | `R04.2` Hemoptysis | = |
| 39 | 토혈 | — | `8765009` | Hematemesis | 상부 위장관 | = | `K92.0` 토혈 | = | `K92.0` Hematemesis | = |
| 40 | 혈변 | — | `405729008` | Hematochezia | — | = | `K62.5` 항문 및 직장의 출혈 | ≈ | `K62.5` Hemorrhage of anus and rectum | ≈ |
| 41 | 혈뇨 | — | `34436003` | Blood in urine | — | = | `R31` 상세불명의 혈뇨 | = | `R31.9` Hematuria, unspecified | = |
| 42 | 배뇨통 | — | `49650001` | Dysuria | 하부 요로 | = | `R30.0` 배뇨통 | = | `R30.0` Dysuria | = |
| 43 | 빈뇨 | — | `162116003` | Increased frequency of urination | — | = | `R35.0` 빈번한 배뇨 | = | `R35.0` Frequency of micturition | = |
| 44 | 기절 | — | `271594007` | Syncope | 뇌 | = | `R55` 실신 및 허탈 | = | `R55` Syncope and collapse | = |
| 45 | 마비 | 말에서 (예: 왼쪽 팔) | `44695005` | Paralysis | 운동 신경계 | = | `G83.9` 상세불명의 마비증후군 | ≈ | `G83.9` Paralytic syndrome, unspecified | ≈ |
| 46 | 말 어눌함 | — | `8011004` | Dysarthria | — | = | `R47.1` 구음장애 및 무조음증 | = | `R47.1` Dysarthria and anarthria | = |
| 47 | 쉰 목소리 | 목 | `50219008` | Hoarse | — | = | `R49.0` 발성장애 | = | `R49.0` Dysphonia | = |
| 48 | 체중 감소 | — | `262285001` | Weight decreased | — | = | `R63.4` 이상체중감소 | = | `R63.4` Abnormal weight loss | = |
| 49 | 경련 | — | `91175000` | Seizure | 뇌 | ≈ | `R56.8` 기타 및 상세불명의 경련 | = | `R56.9` Unspecified convulsions | = |
| 50 | 관절 통증 | 관절 | `57676002` | Pain of joint | 관절 | = | `M25.5` 관절통 | = | `M25.50` Pain in unspecified joint | = |
| 51 | 입안 통증 | 입안 | `102616008` | Painful mouth | 입 부위 | = | `K13.7` 구강점막의 기타 및 상세불명의 병변 | ≈ | `K13.79` Other lesions of oral mucosa | ≈ |
| 52 | 재채기 | — | `76067001` | Sneezing | 비강 | = | `R06.7` 재채기 | = | `R06.7` Sneezing | = |
| 53 | 쌕쌕거림 | — | `56018004` | Wheezing | 호흡기계 | = | `R06.2` 쌕쌕거림 | = | `R06.2` Wheezing | = |
| 54 | 배뇨 곤란 | — | `102835006` | Difficulty passing urine | — | = | `R39.1` 기타 배뇨곤란 | ≈ | `R39.198` Other difficulties with micturition | ≈ |
| 55 | 눈 충혈 | 눈 | `703630003` | Red eye | 눈 | = | `H11.4` 기타 결막의 혈관장애 및 낭 | ≈ | `H11.439` Conjunctival hyperemia, unspecified eye | ≈ |
| 56 | 생리통 | 아랫배 | `266599000` | Dysmenorrhea | 자궁 | = | `N94.6` 상세불명의 월경통 | = | `N94.6` Dysmenorrhea, unspecified | = |
| 57 | 복부 팽만 | 복부 | `116289008` | Abdominal bloating | 복부 | = | `R14` 고창 및 연관된 병태 | = | `R14.0` Abdominal distension (gaseous) | = |
| 58 | 목 이물감 | 목 | `267103008` | Feeling of lump in throat | 인두 | = | 알맞은 증상 코드 없음 | — | 알맞은 증상 코드 없음 | — |
| 59 | 눈 분비물 | 눈 | `246679005` | Discharge from eye | 눈 부위 | = | `H57.8` 눈 및 눈부속기의 기타 명시된 장애 | ≈ | `H57.89` Other specified disorders of eye and adnexa | ≈ |
| 60 | 목 결림 | 뒷목 | `161882006` | Stiff neck | 목 | = | `M54.2` 경추통 | ≈ | `M54.2` Cervicalgia | ≈ |
| 61 | 손발 차가움 | — | `771542000` | Cold extremity | 팔다리 | = | 알맞은 증상 코드 없음 | — | 알맞은 증상 코드 없음 | — |
| 62 | 우울감 | — | `366979004` | Depressed mood | — | = | `R45.2` 불행감 | ≈ | `R45.89` Other symptoms and signs involving emotional state | ≈ |
| 63 | 불안감 | — | `48694002` | Anxiety | — | = | `R45.0` 신경질 | ≈ | `R45.0` Nervousness | ≈ |
| 64 | 청력 저하 | 귀 | `15188001` | Hearing loss | 청각계 | = | `H91.9` 상세불명의 청력소실 | = | `H91.90` Unspecified hearing loss, unspecified ear | = |
| 65 | 입마름 | — | `87715008` | Xerostomia | 침샘 | = | `R68.2` 상세불명의 건조입안 | = | `R68.2` Dry mouth, unspecified | = |
| 66 | 삼킴 곤란 | — | `40739000` | Dysphagia | 상부 소화관 | = | `R13` 삼킴곤란 | = | `R13.10` Dysphagia, unspecified | = |
| 67 | 혼란 | — | `40917007` | Clouded consciousness | — | ≈ | `R41.0` 상세불명의 지남력장애 | ≈ | `R41.0` Disorientation, unspecified | ≈ |
| 68 | 림프절 부음 | — | `30746006` | Lymphadenopathy | 림프계 | = | `R59.9` 상세불명의 림프절비대 | = | `R59.9` Enlarged lymph nodes, unspecified | = |
| 69 | 황달 | — | `18165001` | Jaundice | — | = | `R17` 황달을 동반하거나 동반하지 않은 달리 분류되지 않은 과빌리루빈혈증 | = | `R17` Unspecified jaundice | = |
| 70 | 체중 증가 | — | `262286000` | Weight increased | — | = | `R63.5` 이상체중증가 | = | `R63.5` Abnormal weight gain | = |
| 71 | 땀 과다 | — | `52613005` | Excessive sweating | 피부 | = | `R61.9` 상세불명의 다한증 | = | `R61` Generalized hyperhidrosis | = |
| 72 | 근육 경련 | — | `55300003` | Cramp | 골격근 | = | `R25.2` 경련 및 연축 | = | `R25.2` Cramp and spasm | = |
| 73 | 후각 상실 | — | `44169009` | Loss of sense of smell | 후각계 | = | `R43.0` 무후각증 | = | `R43.0` Anosmia | = |
| 74 | 미각 이상 | — | `271801002` | Taste sense altered | — | = | `R43.2` 이상미각 | = | `R43.2` Parageusia | = |
| 75 | 멍 | — | `302227002` | Ecchymosis | — | = | `R23.3` 자발반출혈 | = | `R23.3` Spontaneous ecchymoses | = |
| 76 | 잇몸 출혈 | — | `86276007` | Bleeding gums | 잇몸 | = | `K06.8` 잇몸 및 무치성 치조융기의 기타 명시된 장애 | ≈ | `K06.8` Other specified disorders of gingiva and edentulous alveolar ridge | ≈ |
| 77 | 코골이 | — | `72863001` | Snoring | 기도 | = | `R06.8` 기타 및 상세불명의 호흡이상 | ≈ | `R06.83` Snoring | = |
| 78 | 수면 무호흡 | — | `73430006` | Sleep apnea | 호흡기계 | = | `G47.3` 수면무호흡 | = | `G47.30` Sleep apnea, unspecified | = |
| 79 | 딸꾹질 | — | `65958008` | Hiccoughs | 횡격막 | = | `R06.6` 딸꾹질 | = | `R06.6` Hiccough | = |
| 80 | 입냄새 | — | `79879001` | Breath smells unpleasant | 입 안 | = | `R19.6` 구취증 | = | `R19.6` Halitosis | = |
| 81 | 탈모 | — | `56317004` | Alopecia | 털 | = | `L65.9` 상세불명의 비흉터성 모발손실 | = | `L65.9` Nonscarring hair loss, unspecified | = |
| 82 | 창백함 | — | `398979000` | Pale complexion | 피부 | = | `R23.1` 창백 | = | `R23.1` Pallor | = |
| 83 | 안면 홍조 | — | `238810007` | Flushing | 피부 혈관 | = | `R23.2` 홍조 | = | `R23.2` Flushing | = |
| 84 | 질 분비물 | — | `271939006` | Vaginal discharge | 질 | = | `N89.8` 질의 기타 명시된 비염증성 장애 | ≈ | `N89.8` Other specified noninflammatory disorders of vagina | ≈ |
| 85 | 월경 이상 | — | `80182007` | Irregular periods | 여성 생식관 | ≈ | `N92.6` 상세불명의 불규칙월경 | ≈ | `N92.6` Irregular menstruation, unspecified | ≈ |
| 86 | 기억력 저하 | — | `386807006` | Memory impairment | — | = | `R41.3` 기타 기억상실 | ≈ | `R41.3` Other amnesia | ≈ |
| 87 | 질 출혈 | — | `289530006` | Vaginal bleeding | 질 | = | `N93.9` 상세불명의 이상 자궁 및 질 출혈 | = | `N93.9` Abnormal uterine and vaginal bleeding, unspecified | = |
| 88 | 청색증 | — | `3415004` | Cyanosis | 피부·점막 | = | `R23.0` 청색증 | = | `R23.0` Cyanosis | = |
| 89 | 항문 통증 | — | `68653001` | Anal pain | 항문 | = | `K62.8` 항문 및 직장의 기타 명시된 질환 | ≈ | `K62.89` Other specified diseases of anus and rectum | ≈ |
