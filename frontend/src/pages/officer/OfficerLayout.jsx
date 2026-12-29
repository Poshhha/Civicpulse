import React, { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import { Outlet, useLocation } from 'react-router-dom';
import {
  LayoutDashboard,
  ClipboardList,
  Flame,
  Send,
  Radar,
  BarChart3,
  Settings,
} from 'lucide-react';
import PortalShell from '../../components/layout/PortalShell';
import { fetchComplaints, fetchSnapshotSummaries } from '../../api';
import { useAuth } from '../../context/AuthContext';
import { useI18n } from '../../i18n';
import { isLiveComplaint } from '../../utils/formatters';

export default function OfficerLayout() {
  const { t } = useI18n();
  const { user } = useAuth();
  const location = useLocation();

  const [records, setRecords] = useState([]);
  const [snapshots, setSnapshots] = useState([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');

  const request = useRef(null);
  const refresh = useCallback(async (background = false) => {
    request.current?.abort();
    const controller = new AbortController();
    request.current = controller;
    if (background !== true) setLoading(true);
    setError('');
    try {
      const [complaintsRes, snapshotsRes] = await Promise.all([
        fetchComplaints(controller.signal),
        fetchSnapshotSummaries(controller.signal).catch((err) => {
          if (!controller.signal.aborted) setError(err.message);
          return [];
        }),
      ]);
      if (controller.signal.aborted) return;
      setRecords(Array.isArray(complaintsRes) ? complaintsRes.filter(isLiveComplaint) : []);
      setSnapshots(Array.isArray(snapshotsRes) ? snapshotsRes : []);
    } catch (err) {
      if (!controller.signal.aborted) {
        setRecords([]); setSnapshots([]);
        setError(err.message || 'Unable to load officer workspace data.');
      }
    } finally {
      if (!controller.signal.aborted) setLoading(false);
    }
  }, []);

  useEffect(() => {
    refresh();
    const update = () => {
      if (!document.hidden) refresh(true);
    };
    const timer = window.setInterval(update, 60000);
    document.addEventListener('visibilitychange', update);
    return () => {
      request.current?.abort();
      window.clearInterval(timer);
      document.removeEventListener('visibilitychange', update);
    };
  }, [refresh]);

  const snapshotMap = useMemo(() => {
    const map = {};
    snapshots.forEach((s) => {
      map[s.complaint_id] = s;
    });
    return map;
  }, [snapshots]);

  const complaintLookup = useMemo(() => {
    const map = {};
    records.forEach((r) => {
      map[r.complaint_id] = r;
    });
    return map;
  }, [records]);

  const navItems = [
    { to: '/officer/overview', label: t('nav.overview'), icon: LayoutDashboard },
    { to: '/officer/complaints', label: t('nav.complaintManagement'), icon: ClipboardList },
    { to: '/officer/priority-queue', label: t('nav.priorityQueue'), icon: Flame },
    { to: '/officer/referrals', label: t('nav.referrals'), icon: Send },
    { to: '/officer/radar', label: t('nav.civicRiskRadar'), icon: Radar },
    { to: '/officer/analytics', label: t('nav.analyticsReports'), icon: BarChart3 },
    { to: '/officer/settings', label: t('nav.settings'), icon: Settings },
  ];

  const pageTitle = location.pathname.includes('/complaints/')
    ? t('officer.detailTitle')
    : location.pathname.includes('/complaints')
      ? t('officer.managementTitle')
      : location.pathname.includes('/priority-queue')
        ? t('officer.priorityQueueTitle')
        : location.pathname.includes('/referrals')
          ? t('nav.referrals')
          : location.pathname.includes('/radar')
            ? t('officer.radarTitle')
            : location.pathname.includes('/analytics')
              ? t('officer.analyticsTitle')
              : location.pathname.includes('/settings')
                ? t('officer.settingsTitle')
                : t('officer.overviewTitle');

  return (
    <PortalShell
      navItems={navItems}
      pageTitle={user?.government_scope + ' · ' + pageTitle}
      portalLabel={user?.government_scope + ' · ' + t('officer.portalLabel')}
      onRefresh={refresh}
      refreshing={loading}
    >
      <Outlet
        context={{
          records,
          snapshots,
          snapshotMap,
          complaintLookup,
          loading,
          error,
          refresh,
        }}
      />
    </PortalShell>
  );
}
