// 질환 상태(V8). 지난 질환을 지우지 않고 상태를 바꾸며, 바꾼 이유·시각을 남긴다. 현재 질환으로 이어지는 것은 ACTIVE_STATUSES 만.
export const CONDITION_STATUS_KO = {
  ACTIVE_TREATMENT: '현재 치료 중', CHRONIC: '지속되는 만성 질환', RECURRED: '재발', TREATMENT_DONE: '치료 완료', RECOVERED: '회복',
  HISTORY: '과거력', REVISED: '진단 수정', RULED_OUT: '배제', PENDING: '확인 대기',
}
export const ACTIVE_STATUSES = new Set(['ACTIVE_TREATMENT', 'CHRONIC', 'RECURRED'])
// 의사가 승인한 판단만(버튼 선택, 또는 말 추출 뒤 '맞음' 확인). 지난 기록에 verified 가 없으면 승인으로 보지 않는다.
export const approvedStatement = (s) => s.source === 'BUTTON' || s.verified === true

