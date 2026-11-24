import { useEffect } from 'react'
import { Navigate, Route, Routes, useLocation } from 'react-router-dom'
import Layout from './components/Layout'
import ProtectedRoute from './components/ProtectedRoute'
import AboutPage from './pages/AboutPage'
import AdminPage from './pages/AdminPage'
import AuthPage from './pages/AuthPage'
import BookmarksPage from './pages/BookmarksPage'
import ContactsPage from './pages/ContactsPage'
import ForbiddenPage from './pages/ForbiddenPage'
import HistoryPage from './pages/HistoryPage'
import HomePage from './pages/HomePage'
import LegalPage from './pages/LegalPage'
import ManifestPage from './pages/ManifestPage'
import NewsDetailPage from './pages/NewsDetailPage'
import NotFoundPage from './pages/NotFoundPage'
import PremiumPage from './pages/PremiumPage'
import ProfilePage from './pages/ProfilePage'

function ScrollToTop() {
  const { pathname, hash } = useLocation()
  useEffect(() => {
    if (hash) {
      let id = hash.slice(1)
      try { id = decodeURIComponent(id) } catch { /* Оставляем некорректный fragment как есть. */ }
      const target = document.getElementById(id)
      if (target) {
        target.scrollIntoView({ block: 'start', behavior: 'instant' })
        return
      }
    }
    window.scrollTo({ top: 0, behavior: 'instant' })
  }, [pathname, hash])
  return null
}

export default function App() {
  return (
    <>
      <ScrollToTop />
      <Routes>
        <Route element={<Layout />}>
          <Route index element={<HomePage />} />
          <Route path="news/:id" element={<NewsDetailPage />} />
          <Route path="auth" element={<AuthPage />} />
          <Route path="about" element={<AboutPage />} />
          <Route path="manifest" element={<ManifestPage />} />
          <Route path="contacts" element={<ContactsPage />} />
          <Route path="privacy" element={<LegalPage type="privacy" />} />
          <Route path="premium" element={<PremiumPage />} />
          <Route path="subscription" element={<PremiumPage />} />
          <Route path="data-policy" element={<LegalPage type="data" />} />
          <Route path="legal" element={<LegalPage type="legal" />} />
          <Route path="terms" element={<LegalPage type="terms" />} />
          <Route
            path="bookmarks"
            element={
              <ProtectedRoute>
                <BookmarksPage />
              </ProtectedRoute>
            }
          />
          <Route
            path="history"
            element={
              <ProtectedRoute>
                <HistoryPage />
              </ProtectedRoute>
            }
          />
          <Route
            path="profile"
            element={
              <ProtectedRoute>
                <ProfilePage />
              </ProtectedRoute>
            }
          />
          <Route
            path="admin"
            element={
              <ProtectedRoute roles={['admin']}>
                <AdminPage />
              </ProtectedRoute>
            }
          />
          <Route path="403" element={<ForbiddenPage />} />
          <Route path="404" element={<NotFoundPage />} />
          <Route path="*" element={<NotFoundPage />} />
          <Route path="login" element={<Navigate to="/auth" replace />} />
        </Route>
      </Routes>
    </>
  )
}
