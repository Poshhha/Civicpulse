import { roleHome } from '../../utils/roleHome';
import React, { useState } from 'react';
import { NavLink, useNavigate } from 'react-router-dom';
import {
  Menu,
  X,
  LogOut,
  ChevronLeft,
  ChevronRight,
  RefreshCw,
  Shield,
  User,
} from 'lucide-react';
import BrandLogo from '../ui/BrandLogo';
import LanguageSwitcher from '../ui/LanguageSwitcher';
import NotificationBell from './NotificationBell';
import ThemeSwitcher from '../ui/ThemeSwitcher';
import { useAuth } from '../../context/AuthContext';
import { useI18n } from '../../i18n';
import { useToast } from '../../context/ToastContext';

export default function PortalShell({
  navItems,
  pageTitle,
  portalLabel,
  onRefresh,
  refreshing = false,
  topActions,
  children,
}) {
  const { user, logout } = useAuth();
  const { t } = useI18n();
  const { notify } = useToast();
  const navigate = useNavigate();

  const [collapsed, setCollapsed] = useState(false);
  const [mobileOpen, setMobileOpen] = useState(false);

  function handleLogout() {
    logout();
    notify(t('auth.loggedOut'), 'info');
    navigate('/login');
  }

  return (
    <div className="cp-shell">
      <div
        className={`cp-backdrop ${mobileOpen ? 'open' : ''}`}
        onClick={() => setMobileOpen(false)}
        aria-hidden="true"
      />

      <aside className={`cp-sidebar ${collapsed ? 'collapsed' : ''} ${mobileOpen ? 'open' : ''}`}>
        <div className="cp-sidebar-brand">
          <BrandLogo to={roleHome(user)} compact={collapsed} />
          <button
            type="button"
            className="cp-btn cp-btn-ghost cp-btn-sm"
            style={{ padding: 6 }}
            onClick={() => setCollapsed((c) => !c)}
            aria-label={collapsed ? t('common.expandSidebar') : t('common.collapseSidebar')}
            title={collapsed ? t('common.expandSidebar') : t('common.collapseSidebar')}
          >
            {collapsed ? <ChevronRight size={16} /> : <ChevronLeft size={16} />}
          </button>
        </div>

        {!collapsed && (
          <div style={{ padding: '10px 18px 2px' }}>
            <span className="cp-badge cp-badge-cyan" style={{ fontSize: 10.5 }}>
              {portalLabel}
            </span>
          </div>
        )}

        <nav className="cp-sidebar-nav" aria-label={portalLabel}>
          {navItems.map((item) => {
            const Icon = item.icon;
            return (
              <NavLink
                key={item.to}
                to={item.to}
                end={item.end}
                onClick={() => setMobileOpen(false)}
                className={({ isActive }) => `cp-nav-item ${isActive ? 'active' : ''}`}
                title={collapsed ? item.label : undefined}
              >
                <Icon size={18} style={{ flexShrink: 0 }} />
                {!collapsed && <span>{item.label}</span>}
              </NavLink>
            );
          })}
        </nav>

        <div className="cp-sidebar-footer">
          {!collapsed && user && (
            <div
              style={{
                padding: '10px 12px',
                borderRadius: 'var(--radius-md)',
                background: 'var(--bg-card)',
                border: '1px solid var(--border-subtle)',
                display: 'flex',
                alignItems: 'center',
                gap: 10,
              }}
            >
              <div
                style={{
                  width: 32,
                  height: 32,
                  borderRadius: 8,
                  background: 'var(--accent-teal-dim)',
                  color: 'var(--accent-teal)',
                  display: 'grid',
                  placeItems: 'center',
                  flexShrink: 0,
                }}
              >
                {user.role !== 'resident' ? <Shield size={16} /> : <User size={16} />}
              </div>
              <div style={{ minWidth: 0 }}>
                <div style={{ fontWeight: 600, fontSize: 13, overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap' }}>
                  {user.full_name}
                </div>
                <div style={{ fontSize: 11, color: 'var(--text-muted)', overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap' }}>
                  {user.email}
                </div>
              </div>
            </div>
          )}

          <button
            type="button"
            className="cp-nav-item"
            onClick={handleLogout}
            style={{ color: 'var(--color-critical)' }}
            title={collapsed ? t('nav.logout') : undefined}
          >
            <LogOut size={18} style={{ flexShrink: 0 }} />
            {!collapsed && <span>{t('nav.logout')}</span>}
          </button>
        </div>
      </aside>

      <div className="cp-main-area">
        <header className="cp-topbar">
          <div className="cp-topbar-left">
            <button
              type="button"
              className="cp-btn cp-btn-secondary cp-btn-sm cp-mobile-menu-btn"
              onClick={() => setMobileOpen((o) => !o)}
              aria-label={t('common.toggleSidebar')}
            >
              {mobileOpen ? <X size={17} /> : <Menu size={17} />}
            </button>
            <h1 className="cp-topbar-title">{pageTitle}</h1>
          </div>

          <div className="cp-topbar-right">
            {topActions}
            {onRefresh && (
              <button
                type="button"
                className="cp-btn cp-btn-secondary cp-btn-sm"
                onClick={onRefresh}
                disabled={refreshing}
              >
                <RefreshCw size={14} className={refreshing ? 'cp-spin' : ''} />
                <span>{refreshing ? t('common.refreshing') : t('common.refresh')}</span>
              </button>
            )}
            {['resident', 'officer'].includes(user?.role) && <NotificationBell key={user.user_id} />}
            <ThemeSwitcher />
            <LanguageSwitcher />
          </div>
        </header>

        <main className="cp-content">{children}</main>

        <footer
          style={{
            padding: '14px 24px',
            borderTop: '1px solid var(--border-subtle)',
            fontSize: 12,
            color: 'var(--text-muted)',
            display: 'flex',
            justifyContent: 'space-between',
            flexWrap: 'wrap',
            gap: 8,
          }}
        >
          <span>{t('brand.name')} · {t('brand.prototypeTag')}</span>
          <span>{t('common.disclaimerAcademic')}</span>
        </footer>
      </div>
    </div>
  );
}
