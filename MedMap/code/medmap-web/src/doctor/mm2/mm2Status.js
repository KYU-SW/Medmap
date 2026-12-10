// MM2 변환 결과의 표시 규칙(문구는 MM2_COPY 한 곳). 서버 변환 보고(symptom_report·history_report)를 그대로 나눠 보여 줄 뿐,
// 새 매핑을 만들지 않는다. 미지원 증상은 원래 이름과 환자가 말한 상태 그대로 보존하고 음성으로 바꾸지 않는다.

export const MM2_COPY = {
  title: '구조화 인계(MM2) 열기',
  body: '환자 앱의 "구조화 인계" QR을 읽은 글(MM2.로 시작) 또는 인계 파일 내용(MM2F.)을 붙여 넣고, 환자가 불러 주는 12자리 번호를 입력하세요. 번호는 이 브라우저 안에서만 쓰이고 서버로 보내지 않습니다.',
  textLabel: 'QR 글 또는 인계 파일 내용',
  numberLabel: '환자가 불러 주는 12자리 번호',
  submit: '인계 열기',
  opening: '인계를 여는 중입니다.',
  usedTitle: '모델이 사용한 정보',
  unusedTitle: '모델이 사용하지 못한 정보',
  unusedNote: '아래 항목은 환자 기록 그대로 보존했으며 감별 후보 계산에 들어가지 않았습니다. 모델은 학습한 49개 질환과 그 질문 범위 안에서만 계산합니다.',
  historyTitle: '과거력',
  medsTitle: '말한 약(현재 복용 여부 모름)',
  allergyTitle: '알레르기',
  sourceNote: '환자가 직접 입력하고 확인한 기록입니다. 의료진이 확인한 정보가 아닙니다.',
  duplicate: '같은 인계 자료를 이미 열었습니다. 다시 열지 않았습니다.',
  age: (hours) => `인계 자료 생성 후 약 ${hours}시간 지남(구조화 인계에는 만료 규칙이 없습니다)`,
  futureCreated: '인계 자료의 생성 시각이 이 컴퓨터 시각보다 늦습니다. 기기 시각을 확인하세요.',
  blocked: {
    PROFILE_AGE_MISSING: '환자 나이가 인계 자료에 없어 감별 후보를 계산할 수 없습니다. 환자에게 앱에서 나이를 입력하게 한 뒤 다시 인계받으세요.',
    PROFILE_SEX_MISSING: '환자 성별이 인계 자료에 없어 감별 후보를 계산할 수 없습니다.',
    NO_RECORDS_AS_OF: '사용할 기록이 없습니다.',
  },
  errors: {
    EMPTY: 'QR 글을 붙여 넣으세요.',
    MM1_NOT_STRUCTURED: '진료 전 요약(MM1) QR입니다. 읽기용 요약 글이라 감별 후보 계산에는 쓸 수 없습니다. 환자 앱에서 "구조화 인계" QR을 만들어 달라고 하세요.',
    UNSUPPORTED_VERSION: '이 화면이 모르는 버전의 MedMap 자료입니다.',
    NEWER_VERSION: '더 새로운 버전의 인계 자료입니다. 화면을 업데이트한 뒤 열어 주세요.',
    NOT_MEDMAP: 'MedMap 구조화 인계 자료가 아닙니다.',
    KEY_NUMBER_LENGTH: '번호는 숫자 12자리여야 합니다.',
    CORRUPT: 'QR 내용이 깨졌습니다. 다시 읽어 주세요.',
    WRONG_NUMBER_OR_TAMPERED: '번호가 맞지 않거나 QR 내용이 바뀌었습니다.',
    CORRUPT_PAYLOAD: '자료 내용이 깨졌습니다. 다시 받아 주세요.',
    FORMAT: '인계 자료 형식이 맞지 않아 열지 않았습니다.',
    SERVER_INVALID: '인계 자료 검사(개수·내용 확인값·필수 항목)를 통과하지 못해 열지 않았습니다.',
    SERVER_ERROR: '서버에 연결하지 못했습니다. 잠시 후 다시 시도해 주세요.',
  },
  status: {
    MAPPED: '모델 입력에 반영',
    SYNONYM_MAPPABLE: '비슷한 모델 항목 후보 있음 — 확인 전 미반영',
    MODEL_UNSUPPORTED: '현재 모델이 다루지 않는 증상',
    UNCERTAIN: '환자가 확실하지 않다고 함 — 모름으로 기록',
    EXPLICIT_NEGATIVE: '환자가 없다고 함',
    FORMAT_ERROR: '기록 형식 문제로 미반영',
  },
  negativeNotUsed: '없다고 했지만 넓은 모델 항목의 음성으로 쓰지 않음',
  reported: { present: '있음', absent: '없음', uncertain: '확실하지 않음' },
  questionCounter: (asked, max, imported) => `실제 질문 ${asked} / ${max} · 인계된 관측 ${imported}개`,
  importedFillBudget: '인계된 관측 수가 모델의 시작 기준을 넘어 추가 질문을 제안하지 않습니다(질문 한도 규칙은 그대로). 실제로 물어본 질문은 없습니다.',
}

/** 서버 symptom_report 를 '사용함/사용 못 함'으로 나눈다. 미확인(모름)은 특징을 켜지 않으므로 '사용 못 함'에 둔다. */
export function splitReport(conversion) {
  const used = []
  const unused = []
  for (const item of conversion?.symptom_report ?? []) (item.used_by_model ? used : unused).push(item)
  const history = conversion?.history_report ?? []
  return {
    used, unused,
    historyUsed: history.filter((h) => h.used_by_model),
    historyUnused: history.filter((h) => !h.used_by_model),
  }
}

/** 질문 예산 정책은 그대로 두고 표시만 나눈다(서버 question_accounting 과 같은 계산). */
export function questionAccounting(view, importedIds) {
  const info = view?.next_information
  if (!info || info.status === 'LOCKED' || !view?.session?.patient_state) return null
  const state = view.session.patient_state
  const initial = state.initial_evidence
  const imported = new Set([...(importedIds ?? []), ...(initial ? [initial] : [])])
  const asked = state.asked_question_ids ?? []
  const engineAsked = asked.filter((q) => !imported.has(q)).length
  const importedCount = asked.filter((q) => imported.has(q) && q !== initial).length
  return {
    engineAsked, importedCount, max: info.max_questions,
    displayStatus: info.status === 'BUDGET_REACHED' && engineAsked === 0 ? 'IMPORTED_OBSERVATIONS_FILL_BUDGET' : info.status,
  }
}
