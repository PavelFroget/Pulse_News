import { Outlet, useLocation } from 'react-router-dom'
import Footer from './Footer'
import Navbar from './Navbar'

export default function Layout() {
  const { pathname } = useLocation()
  const isPremium = pathname === '/premium' || pathname === '/subscription'

  return (
    <div className={`relative flex min-h-screen flex-col overflow-x-clip ${isPremium ? 'premium-layout' : ''}`}>
      {/* full-screen FX: CRT scanlines + grain + vignette */}
      {!isPremium && (
        <>
          <div className="fx-scanlines" aria-hidden="true" />
          <div className="fx-noise" aria-hidden="true" />
          <div className="fx-vignette" aria-hidden="true" />
        </>
      )}

      {/* decorative side rails */}
      <span
        className="vert-rail pointer-events-none fixed left-2 top-1/2 hidden -translate-y-1/2 select-none 2xl:block"
        aria-hidden="true"
      >
        SYS.PULSENEWS_v1.0 /// SIGNAL_LOCKED /// 55.75°N 37.61°E
      </span>
      <span
        className="vert-rail pointer-events-none fixed right-2 top-1/2 hidden -translate-y-1/2 rotate-180 select-none 2xl:block"
        aria-hidden="true"
      >
        ЦИФРОВОЙ ПУЛЬС /// NO NOISE — ONLY SIGNAL /// DATAMOSH.OK
      </span>

      <Navbar />
      <main className="relative flex-1">
        <Outlet />
      </main>
      <Footer />
    </div>
  )
}
