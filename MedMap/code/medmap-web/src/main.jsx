import './styles/plain.css'
import { StrictMode, useEffect, useState } from 'react'
import { createRoot } from 'react-dom/client'
import App from './App.jsx'
import DoctorApp from './doctor/DoctorApp.jsx'
import HandoffApp from './handoff/HandoffApp.jsx'
import ConsultApp from './consult/ConsultApp.jsx'
import PresentTour from './consult/PresentTour.jsx'
import ShareApp from './consult/ShareView.jsx'
import VerifyApp from './verify/VerifyApp.jsx'
import PatientApp from './app/PatientApp.jsx'

// 진입 분기: 해시 없음 = 기존 환자 앱(그대로), #/handoff = 의사 인계용 intake, #/doctor = 의사 화면.
// #/consult = 실시간 진료 지원 의사 화면(연구용 시연), #/share = 의사가 공유한 검사 설명(환자에게 보여 주는 창).
export function routeOf(hash) {
  if (hash === '#/doctor') return 'doctor'
  if (hash === '#/handoff') return 'handoff'
  if (hash === '#/consult') return 'consult'
  if (hash === '#/present') return 'present'   // 91회차 발표용 안내 시연(진료 화면 + 안내 카드)
  if (hash === '#/share') return 'share'
  if (hash === '#/verify') return 'verify'   // 85회차 의료진 판단 검증(연구용)
  if (hash === '#/app') return 'app'         // 88회차 환자 앱 웹판(팀원 휴대폰 앱 디자인 패턴)
  return 'patient'
}

export function Root() {
  const [route, setRoute] = useState(() => routeOf(window.location.hash))
  useEffect(() => {
    const onHash = () => setRoute(routeOf(window.location.hash))
    window.addEventListener('hashchange', onHash)
    return () => window.removeEventListener('hashchange', onHash)
  }, [])
  if (route === 'doctor') return <DoctorApp key="doctor" />
  if (route === 'handoff') return <HandoffApp key="handoff" />
  if (route === 'consult') return <ConsultApp key="consult" />
  if (route === 'present') return <><ConsultApp key="present" /><PresentTour /></>
  if (route === 'share') return <ShareApp key="share" />
  if (route === 'verify') return <VerifyApp key="verify" />
  if (route === 'app') return <PatientApp key="app" />
  return <App key="patient" />
}

const container = document.getElementById('root')
if (container) {
  createRoot(container).render(
    <StrictMode>
      <Root />
    </StrictMode>,
  )
}
