import { roleHome } from '../../utils/roleHome';

import React from 'react';
import { Link } from 'react-router-dom';
import {
  Camera,
  MapPin,
  Send,
  CheckCircle2,
  Droplets,
  CloudRain,
  AlertTriangle,
  Trash2,
  LightbulbOff,
  Wind,
  ShieldCheck,
  BrainCircuit,
  Globe2,
  ArrowRight,
} from 'lucide-react';
import PublicNavbar from '../../components/layout/PublicNavbar';
import { useI18n } from '../../i18n';
import { useAuth } from '../../context/AuthContext';
import './LandingPage.css';

const CATEGORY_ICONS = {
  blocked_drain: Droplets,
  flooding: CloudRain,
  pothole: AlertTriangle,
  illegal_dumping: Trash2,
  streetlight_out: LightbulbOff,
  bad_odour: Wind,
};

const STEP_ICONS = [Camera, MapPin, Send, CheckCircle2];

export default function LandingPage() {
  const { t } = useI18n();
  const { user } = useAuth();

  const steps = t('landing.steps');
  const aboutCards = t('landing.aboutCards');

  return (
    <div
      className="cp-landing-page"
      style={{
        minHeight: '100vh',
        width: '100%',
        background: 'var(--bg-main)',
        color: 'var(--text-primary)',
      }}
    >
      <PublicNavbar />

      {/* Hero Section */}
      <section
        style={{
          borderBottom: '1px solid var(--border-subtle)',
          background:
            'radial-gradient(circle at 75% 20%, rgba(34,211,238,0.09), transparent 46%), radial-gradient(circle at 18% 80%, rgba(20,184,166,0.08), transparent 44%)',
        }}
      >
        <div
          className="cp-landing-hero-inner"
          style={{
            maxWidth: 1280,
            margin: '0 auto',
            padding: '64px 24px',
            display: 'grid',
            gridTemplateColumns: 'repeat(auto-fit, minmax(310px, 1fr))',
            gap: 40,
            alignItems: 'center',
          }}
        >
          <div className="cp-stack-md cp-landing-hero-copy">
            <span className="cp-badge cp-badge-cyan" style={{ width: 'fit-content' }}>
              {t('landing.heroEyebrow')}
            </span>

            <h1
              style={{
                fontSize: 'clamp(32px, 4.4vw, 48px)',
                fontWeight: 800,
                letterSpacing: '-0.025em',
                lineHeight: 1.12,
              }}
            >
              {t('landing.heroTitle')}
            </h1>

            <p
              style={{
                fontSize: 16.5,
                color: 'var(--text-secondary)',
                lineHeight: 1.65,
                maxWidth: 600,
              }}
            >
              {t('landing.heroSubtitle')}
            </p>

            <div
              className="cp-landing-hero-actions"
              style={{
                display: 'flex',
                gap: 12,
                flexWrap: 'wrap',
                marginTop: 6,
              }}
            >
              <Link
                to={user ? (user.role === 'resident' ? '/resident/report' : roleHome(user)) : '/register'}
                className="cp-btn cp-btn-primary cp-btn-lg"
                style={{ textDecoration: 'none' }}
              >
                <span>{t('landing.ctaPrimary')}</span>
                <ArrowRight size={17} />
              </Link>

              <a
                href="#how-it-works"
                className="cp-btn cp-btn-secondary cp-btn-lg"
                style={{ textDecoration: 'none' }}
              >
                {t('landing.ctaSecondary')}
              </a>

              {!user && (
                <Link
                  to="/login"
                  className="cp-btn cp-btn-ghost cp-btn-lg"
                  style={{
                    textDecoration: 'none',
                    border: '1px solid var(--border-default)',
                  }}
                >
                  {t('landing.ctaOfficer')}
                </Link>
              )}
            </div>

            <div
              className="cp-card cp-landing-coverage"
              style={{ marginTop: 12, padding: 16 }}
            >
              <div
                style={{
                  fontSize: 12,
                  fontWeight: 700,
                  color: 'var(--accent-teal)',
                  textTransform: 'uppercase',
                  letterSpacing: '0.06em',
                  marginBottom: 8,
                }}
              >
                {t('landing.coverageTitle')}
              </div>

              <div
                className="cp-stack-sm"
                style={{ fontSize: 13, color: 'var(--text-secondary)' }}
              >
                <div style={{ display: 'flex', alignItems: 'center', gap: 8 }}>
                  <MapPin
                    size={15}
                    style={{ color: 'var(--accent-cyan)', flexShrink: 0 }}
                  />
                  <span>{t('landing.coverageIsland')}</span>
                </div>

                <div style={{ display: 'flex', alignItems: 'center', gap: 8 }}>
                  <MapPin
                    size={15}
                    style={{ color: 'var(--accent-teal)', flexShrink: 0 }}
                  />
                  <span>{t('landing.coverageMainland')}</span>
                </div>
              </div>
            </div>
          </div>

          {/* Penang Smart-City Network Visual */}
          <div
            className="cp-card cp-landing-map"
            style={{
              padding: 24,
              background: 'linear-gradient(160deg, var(--bg-card), var(--bg-secondary))',
              borderColor: 'var(--border-strong)',
              minWidth: 0,
            }}
          >
            <svg
              viewBox="0 0 460 340"
              style={{ width: '100%', height: 'auto', display: 'block' }}
              role="img"
              aria-label={t('landing.coverageMap')}
            >
              <defs>
                <radialGradient id="penangGlow" cx="50%" cy="50%" r="55%">
                  <stop offset="0%" stopColor="rgba(34,211,238,0.18)" />
                  <stop offset="100%" stopColor="rgba(8,15,25,0)" />
                </radialGradient>
              </defs>

              <rect width="460" height="340" rx="12" fill="#091320" />
              <circle cx="230" cy="170" r="155" fill="url(#penangGlow)" />

              {[68, 136, 204, 272].map((y) => (
                <line
                  key={y}
                  x1="16"
                  y1={y}
                  x2="444"
                  y2={y}
                  stroke="#152438"
                  strokeWidth="1"
                />
              ))}

              {[92, 184, 276, 368].map((x) => (
                <line
                  key={x}
                  x1={x}
                  y1="16"
                  x2={x}
                  y2="324"
                  stroke="#152438"
                  strokeWidth="1"
                />
              ))}

              <path
                d="M115 95 C140 82, 178 96, 182 135 C185 170, 170 215, 148 242 C125 262, 96 244, 92 204 C88 158, 92 112, 115 95 Z"
                fill="rgba(34,211,238,0.10)"
                stroke="#22D3EE"
                strokeWidth="1.6"
              />

              <path
                d="M250 44 L410 44 L410 296 L278 296 C262 248, 245 202, 240 156 C238 118, 242 78, 250 44 Z"
                fill="rgba(20,184,166,0.09)"
                stroke="#14B8A6"
                strokeWidth="1.6"
              />

              <line
                x1="176"
                y1="158"
                x2="243"
                y2="150"
                stroke="#38BDF8"
                strokeWidth="2"
                strokeDasharray="4 3"
              />

              <line
                x1="152"
                y1="226"
                x2="262"
                y2="236"
                stroke="#38BDF8"
                strokeWidth="2"
                strokeDasharray="4 3"
              />

              <line
                x1="156"
                y1="120"
                x2="128"
                y2="164"
                stroke="rgba(34,211,238,0.45)"
                strokeWidth="1.2"
              />

              <line
                x1="128"
                y1="164"
                x2="136"
                y2="218"
                stroke="rgba(34,211,238,0.45)"
                strokeWidth="1.2"
              />

              <line
                x1="274"
                y1="112"
                x2="328"
                y2="168"
                stroke="rgba(20,184,166,0.45)"
                strokeWidth="1.2"
              />

              <line
                x1="328"
                y1="168"
                x2="314"
                y2="256"
                stroke="rgba(20,184,166,0.45)"
                strokeWidth="1.2"
              />

              {[
                { x: 156, y: 120, label: 'George Town', c: '#22D3EE' },
                { x: 128, y: 164, label: 'Air Itam', c: '#22D3EE' },
                { x: 136, y: 218, label: 'Bayan Lepas', c: '#22D3EE' },
                { x: 274, y: 112, label: 'Butterworth', c: '#14B8A6' },
                { x: 328, y: 168, label: 'Bukit Mertajam', c: '#14B8A6' },
                { x: 314, y: 256, label: 'Nibong Tebal', c: '#14B8A6' },
              ].map((n) => (
                <g key={n.label}>
                  <circle
                    cx={n.x}
                    cy={n.y}
                    r="10"
                    fill={n.c}
                    fillOpacity="0.18"
                  />
                  <circle cx={n.x} cy={n.y} r="4.5" fill={n.c} />
                  <text
                    x={n.x + 10}
                    y={n.y + 4}
                    fill="#CBD5E1"
                    fontSize="10.5"
                    fontWeight="600"
                    fontFamily="Inter, sans-serif"
                  >
                    {n.label}
                  </text>
                </g>
              ))}

              <text
                x="24"
                y="30"
                fill="#94A3B8"
                fontSize="11"
                fontWeight="700"
                fontFamily="Inter, sans-serif"
              >
                MBPP (ISLAND) · MBSP (MAINLAND) COVERAGE CONTEXT
              </text>
            </svg>

            <p
              style={{
                marginTop: 12,
                fontSize: 12,
                color: 'var(--text-muted)',
              }}
            >
              {t('common.disclaimerAcademic')}
            </p>
          </div>
        </div>
      </section>

      {/* How It Works */}
      <section
        id="how-it-works"
        className="cp-landing-section"
        style={{
          maxWidth: 1280,
          margin: '0 auto',
          padding: '64px 24px',
        }}
      >
        <div className="cp-landing-section-heading" style={{ marginBottom: 30 }}>
          <h2 style={{ fontSize: 28, marginBottom: 8 }}>
            {t('landing.howTitle')}
          </h2>
          <p style={{ color: 'var(--text-secondary)', maxWidth: 640 }}>
            {t('landing.howSubtitle')}
          </p>
        </div>

        <div
          style={{
            display: 'grid',
            gridTemplateColumns: 'repeat(auto-fit, minmax(240px, 1fr))',
            gap: 18,
          }}
        >
          {Array.isArray(steps) &&
            steps.map((step, idx) => {
              const Icon = STEP_ICONS[idx] || CheckCircle2;

              return (
                <div className="cp-card cp-landing-card" key={idx}>
                  <div
                    style={{
                      width: 40,
                      height: 40,
                      borderRadius: 10,
                      background: 'var(--accent-cyan-dim)',
                      color: 'var(--accent-cyan)',
                      display: 'grid',
                      placeItems: 'center',
                      marginBottom: 14,
                    }}
                  >
                    <Icon size={20} />
                  </div>

                  <h3 style={{ fontSize: 16, marginBottom: 8 }}>
                    {step.title}
                  </h3>

                  <p
                    style={{
                      fontSize: 13.5,
                      color: 'var(--text-secondary)',
                      lineHeight: 1.6,
                    }}
                  >
                    {step.desc}
                  </p>
                </div>
              );
            })}
        </div>
      </section>

      {/* Supported Categories */}
      <section
        id="categories"
        style={{
          background: 'var(--bg-secondary)',
          borderTop: '1px solid var(--border-subtle)',
          borderBottom: '1px solid var(--border-subtle)',
        }}
      >
        <div
          className="cp-landing-section-inner"
          style={{
            maxWidth: 1280,
            margin: '0 auto',
            padding: '64px 24px',
          }}
        >
          <div className="cp-landing-section-heading" style={{ marginBottom: 30 }}>
            <h2 style={{ fontSize: 28, marginBottom: 8 }}>
              {t('landing.categoriesTitle')}
            </h2>
            <p style={{ color: 'var(--text-secondary)', maxWidth: 640 }}>
              {t('landing.categoriesSubtitle')}
            </p>
          </div>

          <div className="cp-grid-3">
            {Object.entries(CATEGORY_ICONS).map(([key, Icon]) => (
              <div className="cp-card cp-landing-card" key={key}>
                <div
                  style={{
                    display: 'flex',
                    alignItems: 'center',
                    gap: 12,
                    marginBottom: 10,
                  }}
                >
                  <div
                    style={{
                      width: 38,
                      height: 38,
                      borderRadius: 10,
                      background: 'var(--accent-teal-dim)',
                      color: 'var(--accent-teal)',
                      display: 'grid',
                      placeItems: 'center',
                      flexShrink: 0,
                    }}
                  >
                    <Icon size={19} />
                  </div>

                  <h3 style={{ fontSize: 16 }}>
                    {t(`categories.${key}`)}
                  </h3>
                </div>

                <p
                  style={{
                    fontSize: 13.5,
                    color: 'var(--text-secondary)',
                    lineHeight: 1.6,
                  }}
                >
                  {t(`categoryDescriptions.${key}`)}
                </p>
              </div>
            ))}
          </div>
        </div>
      </section>

      {/* About / SDG 11 */}
      <section
        id="about"
        className="cp-landing-section"
        style={{
          maxWidth: 1280,
          margin: '0 auto',
          padding: '64px 24px',
        }}
      >
        <div className="cp-landing-section-heading" style={{ marginBottom: 30 }}>
          <h2 style={{ fontSize: 28, marginBottom: 8 }}>
            {t('landing.aboutTitle')}
          </h2>
        </div>

        <div className="cp-grid-3">
          {Array.isArray(aboutCards) &&
            aboutCards.map((card, i) => {
              const Icon =
                i === 0 ? Globe2 : i === 1 ? BrainCircuit : ShieldCheck;

              return (
                <div className="cp-card cp-landing-card" key={i}>
                  <div
                    style={{
                      width: 40,
                      height: 40,
                      borderRadius: 10,
                      background: 'var(--accent-cyan-dim)',
                      color: 'var(--accent-cyan)',
                      display: 'grid',
                      placeItems: 'center',
                      marginBottom: 14,
                    }}
                  >
                    <Icon size={20} />
                  </div>

                  <h3 style={{ fontSize: 16, marginBottom: 8 }}>
                    {card.title}
                  </h3>

                  <p
                    style={{
                      fontSize: 13.5,
                      color: 'var(--text-secondary)',
                      lineHeight: 1.6,
                    }}
                  >
                    {card.desc}
                  </p>
                </div>
              );
            })}
        </div>
      </section>

      {/* Footer */}
      <footer
        className="cp-landing-footer"
        style={{
          borderTop: '1px solid var(--border-default)',
          background: 'var(--bg-secondary)',
          padding: '28px 24px',
        }}
      >
        <div
          className="cp-landing-footer-inner"
          style={{
            maxWidth: 1280,
            margin: '0 auto',
            display: 'flex',
            justifyContent: 'space-between',
            flexWrap: 'wrap',
            gap: 16,
            fontSize: 12.5,
            color: 'var(--text-secondary)',
          }}
        >
          <div className="cp-stack-sm" style={{ gap: 4 }}>
            <strong style={{ color: 'var(--text-primary)' }}>
              {t('landing.footerProject')}
            </strong>
            <span>{t('landing.footerPrivacy')}</span>
            <span style={{ color: 'var(--text-muted)' }}>
              {t('common.disclaimerAcademic')}
            </span>
          </div>

          <div
            className="cp-landing-footer-links"
            style={{ display: 'flex', gap: 18, alignItems: 'center' }}
          >
            <Link to="/login">{t('nav.login')}</Link>
            <Link to="/register">{t('nav.register')}</Link>
            <a href="#how-it-works">{t('nav.howItWorks')}</a>
          </div>
        </div>
      </footer>
    </div>
  );
}