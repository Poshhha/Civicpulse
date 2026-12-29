import { roleHome } from '../../utils/roleHome';
import ThemeSwitcher from '../ui/ThemeSwitcher';

import React, { useState } from 'react';
import { Link, useLocation } from 'react-router-dom';
import { Menu, X, ArrowRight } from 'lucide-react';
import BrandLogo from '../ui/BrandLogo';
import LanguageSwitcher from '../ui/LanguageSwitcher';
import { useI18n } from '../../i18n';
import { useAuth } from '../../context/AuthContext';
import './PublicNavbar.css';

export default function PublicNavbar() {
  const { t } = useI18n();
  const { user } = useAuth();
  const location = useLocation();
  const [menuOpen, setMenuOpen] = useState(false);

  const isLanding = location.pathname === '/';
  const portalPath = roleHome(user);

  const closeMenu = () => setMenuOpen(false);

  return (
    <header className="cp-public-header">
      <div className="cp-public-container">
        <div className="cp-public-brand">
          <BrandLogo to="/" />
        </div>

        <nav
          aria-label={t('common.publicNavigation')}
          className="cp-public-links"
        >
          <Link
            to="/"
            className={isLanding ? 'active' : ''}
          >
            {t('nav.home')}
          </Link>
          <a href="/#how-it-works">{t('nav.howItWorks')}</a>
          <a href="/#categories">{t('nav.categories')}</a>
          <a href="/#about">{t('nav.about')}</a>
          <Link to="/anonymous-report">{t('privacy.anonymous')}</Link>
          <Link to="/track">{t('privacy.track')}</Link>
        </nav>

        <div className="cp-public-actions">
          <ThemeSwitcher />
          <LanguageSwitcher />

          <div className="cp-public-desktop-actions">
            {user ? (
              <Link
                to={portalPath}
                className="cp-btn cp-btn-primary cp-btn-sm"
                style={{ textDecoration: 'none' }}
              >
                {user.role === 'state_admin' ? t('governance.statePortal') : user.role === 'officer'
                  ? t('landing.ctaOfficer')
                  : t('nav.residentDashboard')}
              </Link>
            ) : (
              <>
                <Link
                  to="/login"
                  className="cp-btn cp-btn-secondary cp-btn-sm"
                  style={{ textDecoration: 'none' }}
                >
                  {t('nav.login')}
                </Link>
                <Link
                  to="/register"
                  className="cp-btn cp-btn-primary cp-btn-sm"
                  style={{ textDecoration: 'none' }}
                >
                  {t('nav.reportIssue')}
                </Link>
              </>
            )}
          </div>

          <button
            type="button"
            className="cp-public-menu-toggle"
            onClick={() => setMenuOpen((open) => !open)}
            aria-label={t('common.toggleMenu')}
            aria-expanded={menuOpen}
          >
            {menuOpen ? <X size={21} /> : <Menu size={21} />}
          </button>
        </div>
      </div>

      {menuOpen && (
        <div className="cp-public-mobile-panel">
          <nav
            className="cp-public-mobile-links"
            aria-label={t('common.publicNavigation')}
          >
            <Link to="/" onClick={closeMenu}>
              {t('nav.home')}
            </Link>
            <a href="/#how-it-works" onClick={closeMenu}>
              {t('nav.howItWorks')}
            </a>
            <a href="/#categories" onClick={closeMenu}>
              {t('nav.categories')}
            </a>
            <a href="/#about" onClick={closeMenu}>
              {t('nav.about')}
            </a>
          </nav>

          <div className="cp-public-mobile-actions">
            <Link to="/anonymous-report" onClick={closeMenu}>{t('privacy.anonymous')}</Link>
            <Link to="/track" onClick={closeMenu}>{t('privacy.track')}</Link>
            {user ? (
              <Link
                to={portalPath}
                className="cp-btn cp-btn-primary"
                onClick={closeMenu}
                style={{ textDecoration: 'none' }}
              >
                {user.role === 'state_admin' ? t('governance.statePortal') : user.role === 'officer'
                  ? t('landing.ctaOfficer')
                  : t('nav.residentDashboard')}
                <ArrowRight size={16} />
              </Link>
            ) : (
              <>
                <Link
                  to="/login"
                  className="cp-btn cp-btn-secondary"
                  onClick={closeMenu}
                  style={{ textDecoration: 'none' }}
                >
                  {t('nav.login')}
                </Link>
                <Link
                  to="/register"
                  className="cp-btn cp-btn-primary"
                  onClick={closeMenu}
                  style={{ textDecoration: 'none' }}
                >
                  {t('nav.reportIssue')}
                  <ArrowRight size={16} />
                </Link>
              </>
            )}
          </div>
        </div>
      )}
    </header>
  );
}
