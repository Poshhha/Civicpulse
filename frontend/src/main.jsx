import { roleHome } from './utils/roleHome';
import React, { lazy, Suspense } from 'react';
import { createRoot } from 'react-dom/client';
import { BrowserRouter, Navigate, Route, Routes } from 'react-router-dom';

import './styles/tokens.css';
import './styles/global.css';
import './styles/light-theme.css';
import { applyInitialTheme } from './components/ui/ThemeSwitcher';

applyInitialTheme();

import { I18nProvider, useI18n } from './i18n';
import { AuthProvider, useAuth } from './context/AuthContext';
import { ToastProvider } from './context/ToastContext';

import LandingPage from './pages/public/LandingPage';
import AuthPage from './pages/public/AuthPage';
const AnonymousReportPage = lazy(() => import('./pages/public/AnonymousReportPage'));
const AnonymousTrackPage = lazy(() => import('./pages/public/AnonymousTrackPage'));

const ResidentLayout = lazy(() => import('./pages/resident/ResidentLayout'));
const ResidentDashboard = lazy(() => import('./pages/resident/ResidentDashboard'));
const ReportIssuePage = lazy(() => import('./pages/resident/ReportIssuePage'));
const MyComplaintsPage = lazy(() => import('./pages/resident/MyComplaintsPage'));
const ResidentComplaintDetailPage = lazy(() => import('./pages/resident/ResidentComplaintDetailPage'));
const ResidentProfilePage = lazy(() => import('./pages/resident/ResidentProfilePage'));
const ResidentHelpPage = lazy(() => import('./pages/resident/ResidentHelpPage'));

const AdminPage = lazy(() => import('./pages/admin/AdminPage'));
const OfficerLayout = lazy(() => import('./pages/officer/OfficerLayout'));
const OfficerOverviewPage = lazy(() => import('./pages/officer/OfficerOverviewPage'));
const ComplaintManagementPage = lazy(() => import('./pages/officer/ComplaintManagementPage'));
const OfficerComplaintDetailPage = lazy(() => import('./pages/officer/OfficerComplaintDetailPage'));
const PriorityQueuePage = lazy(() => import('./pages/officer/PriorityQueuePage'));
const CouncilReferralsPage = lazy(() => import('./pages/officer/CouncilReferralsPage'));
const CivicRiskRadarPage = lazy(() => import('./pages/officer/CivicRiskRadarPage'));
const AnalyticsReportsPage = lazy(() => import('./pages/officer/AnalyticsReportsPage'));
const OfficerSettingsPage = lazy(() => import('./pages/officer/OfficerSettingsPage'));

function RequireRole({ allowedRole, children }) {
  const { user, checkingSession } = useAuth();
  const { t } = useI18n();

  if (checkingSession) {
    return (
      <div style={{ minHeight: '100vh', display: 'grid', placeItems: 'center', background: 'var(--bg-main)' }}>
        <div className="cp-card" style={{ padding: 28 }}>
          <h2 style={{ fontSize: 18 }}>{t('brand.name')}</h2>
          <p style={{ color: 'var(--text-secondary)', marginTop: 6 }}>{t('common.loading')}</p>
        </div>
      </div>
    );
  }

  if (!user) {
    return <Navigate to="/login" replace />;
  }

  if (user.role !== allowedRole) {
    return (
      <Navigate
        to={roleHome(user)}
        replace
      />
    );
  }

  return children;
}

function AppRoutes() {
  const { t } = useI18n();
  return (
    <Suspense fallback={<div className="cp-card" role="status">{t('common.loading')}</div>}>
    <Routes>
      {/* Public */}
      <Route path="/" element={<LandingPage />} />
      <Route path="/login" element={<AuthPage defaultMode="login" />} />
      <Route path="/register" element={<AuthPage defaultMode="register" />} />
      <Route path="/anonymous-report" element={<AnonymousReportPage />} />
      <Route path="/track" element={<AnonymousTrackPage />} />

      {/* Resident Portal */}
      <Route
        path="/resident"
        element={
          <RequireRole allowedRole="resident">
            <ResidentLayout />
          </RequireRole>
        }
      >
        <Route index element={<Navigate to="/resident/dashboard" replace />} />
        <Route path="dashboard" element={<ResidentDashboard />} />
        <Route path="report" element={<ReportIssuePage />} />
        <Route path="complaints" element={<MyComplaintsPage />} />
        <Route path="complaints/:complaintId" element={<ResidentComplaintDetailPage />} />
        <Route path="profile" element={<ResidentProfilePage />} />
        <Route path="help" element={<ResidentHelpPage />} />
      </Route>

      <Route path="/admin" element={<RequireRole allowedRole="state_admin"><AdminPage /></RequireRole>} />

      {/* Officer Portal */}
      <Route
        path="/officer"
        element={
          <RequireRole allowedRole="officer">
            <OfficerLayout />
          </RequireRole>
        }
      >
        <Route index element={<Navigate to="/officer/overview" replace />} />
        <Route path="overview" element={<OfficerOverviewPage />} />
        <Route path="complaints" element={<ComplaintManagementPage />} />
        <Route path="complaints/:complaintId" element={<OfficerComplaintDetailPage />} />
        <Route path="priority-queue" element={<PriorityQueuePage />} />
        <Route path="intelligence" element={<Navigate to="/officer/complaints" replace />} />
        <Route path="referrals" element={<CouncilReferralsPage />} />
        <Route path="radar" element={<CivicRiskRadarPage />} />
        <Route path="analytics" element={<AnalyticsReportsPage />} />
        <Route path="settings" element={<OfficerSettingsPage />} />
      </Route>

      <Route path="*" element={<Navigate to="/" replace />} />
    </Routes>
    </Suspense>
  );
}

createRoot(document.getElementById('root')).render(
  <React.StrictMode>
    <I18nProvider>
      <AuthProvider>
        <ToastProvider>
          <BrowserRouter>
            <AppRoutes />
            {import.meta.env.VITE_DEMO === '1' && <div className="demo-flag">DEMO / Data rekaan / Local mail only</div>}
          </BrowserRouter>
        </ToastProvider>
      </AuthProvider>
    </I18nProvider>
  </React.StrictMode>
);
