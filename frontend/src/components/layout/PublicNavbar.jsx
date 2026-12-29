import { roleHome } from '../../utils/roleHome';
import React, { useState } from 'react';
import { Link, useLocation } from 'react-router-dom';
import { Menu, X } from 'lucide-react';
import BrandLogo from '../ui/BrandLogo';
import LanguageSwitcher from '../ui/LanguageSwitcher';
import ThemeSwitcher from '../ui/ThemeSwitcher';
import { useI18n } from '../../i18n';
import { useAuth } from '../../context/AuthContext';

export default function PublicNavbar() {
  const { t } = useI18n();
  const { user } = useAuth();
  const location = useLocation();
  const [menuOpen, setMenuOpen] = useState(false);

  const isLanding = location.pathname === '/';
  const portalPath = roleHome(user);

  return (
    <header
      style={{
        position: 'sticky',
        top: 0,
        zIndex: 40,
        background: 'var(--bg-secondary)',
        backdropFilter: 'blur(12px)',
        borderBottom: '1px solid var(--border-default)',
      }}
    >
      <div
        style={{
          maxWidth: 1280,
          margin: '0 auto',
          padding: '12px 24px',
          display: 'flex',
          alignItems: 'center',
          justifyContent: 'space-between',
          gap: 16,
          flexWrap: 'wrap',
        }}
      >
        <BrandLogo to="/" />

        <nav
          aria-label={t('common.publicNavigation')}
          style={{
            display: 'flex',
            alignItems: 'center',
            gap: 20,
            flexWrap: 'wrap',
          }}
          className="cp-public-links"
        >
          <Link to="/" style={{ color: isLanding ? 'var(--accent-cyan)' : 'var(--text-secondary)', fontWeight: 600 }}>
            {t('nav.home')}
          </Link>
          <a href="/#how-it-works" style={{ color: 'var(--text-secondary)', fontWeight: 500 }}>
            {t('nav.howItWorks')}
          </a>
          <a href="/#categories" style={{ color: 'var(--text-secondary)', fontWeight: 500 }}>
            {t('nav.categories')}
          </a>
          <a href="/#about" style={{ color: 'var(--text-secondary)', fontWeight: 500 }}>
            {t('nav.about')}
          </a>
        </nav>

        <div style={{ display: 'flex', alignItems: 'center', gap: 10 }}>
          <Link to="/anonymous-report">{t('privacy.anonymous')}</Link>
          <Link to="/track">{t('privacy.track')}</Link>
          <ThemeSwitcher />
            <LanguageSwitcher />
          {user ? (
            <Link to={portalPath} className="cp-btn cp-btn-primary cp-btn-sm" style={{ textDecoration: 'none' }}>
              {user.role === 'state_admin' ? t('governance.statePortal') : user.role === 'officer' ? t('landing.ctaOfficer') : t('nav.residentDashboard')}
            </Link>
          ) : (
            <>
              <Link to="/login" className="cp-btn cp-btn-secondary cp-btn-sm" style={{ textDecoration: 'none' }}>
                {t('nav.login')}
              </Link>
              <Link to="/register" className="cp-btn cp-btn-primary cp-btn-sm" style={{ textDecoration: 'none' }}>
                {t('nav.reportIssue')}
              </Link>
            </>
          )}
          <button
            type="button"
            className="cp-btn cp-btn-ghost cp-btn-sm cp-mobile-menu-btn"
            onClick={() => setMenuOpen((o) => !o)}
            aria-label={t('common.toggleMenu')}
          >
            {menuOpen ? <X size={18} /> : <Menu size={18} />}
          </button>
        </div>
      </div>

      {menuOpen && (
        <div
          style={{
            padding: '12px 24px 16px',
            borderTop: '1px solid var(--border-subtle)',
            display: 'flex',
            flexDirection: 'column',
            gap: 10,
            background: 'var(--bg-secondary)',
          }}
        >
          <Link to="/" onClick={() => setMenuOpen(false)} style={{ color: 'var(--text-primary)' }}>
            {t('nav.home')}
          </Link>
          <a href="/#how-it-works" onClick={() => setMenuOpen(false)} style={{ color: 'var(--text-secondary)' }}>
            {t('nav.howItWorks')}
          </a>
          <a href="/#categories" onClick={() => setMenuOpen(false)} style={{ color: 'var(--text-secondary)' }}>
            {t('nav.categories')}
          </a>
          <a href="/#about" onClick={() => setMenuOpen(false)} style={{ color: 'var(--text-secondary)' }}>
            {t('nav.about')}
          </a>
        </div>
      )}
    </header>
  );
}
