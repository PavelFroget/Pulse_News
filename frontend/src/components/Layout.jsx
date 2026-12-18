import { useAuth } from '../context/AuthContext'
import AdSlot from './AdSlot'
import { Outlet, useLocation } from 'react-router-dom'
import Footer from './Footer'
import Navbar from './Navbar'

export default function Layout() {
  const { pathname } = useLocation()
  const { loading, hasRole } = useAuth()
  const showAds = !loading && !hasRole('premium', 'admin')
  const isPremium = pathname === '/premium' || pathname === '/subscription'

  return (
    <div className={`relative flex min-h-screen flex-col overflow-x-clip ${isPremium ? 'premium-layout' : ''}`}>
      {/* full-screen FX: CRT scanlines + grain + vignette */}
      <div className="fx-scanlines" aria-hidden="true" />
      <div className="fx-noise" aria-hidden="true" />
      <div className="fx-vignette" aria-hidden="true" />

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
      {showAds && <div className="container-page pt-5"><AdSlot position="top" /></div>}
      <div className={showAds
        ? 'mx-auto grid w-full max-w-[1920px] flex-1 grid-cols-1 min-[1600px]:grid-cols-[minmax(0,1fr)_332px]'
        : 'flex flex-1 flex-col'}>
        <main className="relative min-w-0 flex-1">
          <Outlet />
        </main>
        {showAds && (
          <div className="container-page pt-6 min-[1600px]:mx-0 min-[1600px]:max-w-none min-[1600px]:pl-0 min-[1600px]:pr-8">
            <div className="min-[1600px]:sticky min-[1600px]:top-24">
              <AdSlot position="side" />
            </div>
          </div>
        )}
      </div>
      {showAds && <div className="container-page pt-6"><AdSlot position="bottom" /></div>}
      <Footer />
    </div>
  )
}
