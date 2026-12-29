import { roleHome } from '../../utils/roleHome';
import React, { useState, useEffect } from 'react';
import { useNavigate, Link } from 'react-router-dom';
import { ShieldAlert, LogIn, UserPlus } from 'lucide-react';
import PublicNavbar from '../../components/layout/PublicNavbar';
import { Alert } from '../../components/ui/Card';
import { useAuth } from '../../context/AuthContext';
import { useI18n } from '../../i18n';
import { useToast } from '../../context/ToastContext';

export default function AuthPage({ defaultMode = 'login' }) {
  const { user, login, register } = useAuth();
  const { t } = useI18n();
  const { notify } = useToast();
  const navigate = useNavigate();

  const [mode, setMode] = useState(defaultMode);
  const [form, setForm] = useState({ full_name: '', email: '', password: '' });
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState('');

  useEffect(() => {
    setMode(defaultMode);
    setError('');
  }, [defaultMode]);

  useEffect(() => {
    if (user) {
      navigate(roleHome(user), { replace: true });
    }
  }, [user, navigate]);

  async function handleSubmit(e) {
    e.preventDefault();
    setError('');

    const email = form.email.trim().toLowerCase();
    if (mode === 'register' && form.full_name.trim().length < 2) {
      setError(t('auth.validationName'));
      return;
    }
    if (!/^[^@\s]+@[^@\s]+\.[^@\s]+$/.test(email)) {
      setError(t('auth.validationEmail'));
      return;
    }
    if (mode === 'register' && form.password.length < 12) {
      setError(t('auth.validationPassword'));
      return;
    }

    setSubmitting(true);
    try {
      const authed =
        mode === 'register'
          ? await register(form.full_name.trim(), email, form.password)
          : await login(email, form.password);

      notify(`${t('auth.welcomeBack')}, ${authed.full_name}`, 'success');
      navigate(roleHome(authed), { replace: true });
    } catch (err) {
      setError(err.message || 'Authentication failed.');
    } finally {
      setSubmitting(false);
    }
  }

  return (
    <div style={{ minHeight: '100vh', background: 'var(--bg-main)', display: 'flex', flexDirection: 'column' }}>
      <PublicNavbar />

      <div style={{ flex: 1, display: 'grid', placeItems: 'center', padding: '40px 16px' }}>
        <div className="cp-card" style={{ width: '100%', maxWidth: 460, padding: 28 }}>
          <div style={{ marginBottom: 20 }}>
            <span className="cp-badge cp-badge-cyan" style={{ marginBottom: 10 }}>
              {mode === 'login' ? t('auth.welcomeBack') : t('auth.joinCommunity')}
            </span>
            <h1 style={{ fontSize: 24, marginBottom: 6 }}>
              {mode === 'login' ? t('auth.signInTitle') : t('auth.registerTitle')}
            </h1>
            <p style={{ fontSize: 13.5, color: 'var(--text-secondary)' }}>
              {mode === 'login' ? t('auth.signInSubtitle') : t('auth.registerSubtitle')}
            </p>
          </div>

          <div
            style={{
              display: 'grid',
              gridTemplateColumns: '1fr 1fr',
              gap: 8,
              padding: 4,
              background: 'var(--bg-secondary)',
              borderRadius: 'var(--radius-md)',
              border: '1px solid var(--border-default)',
              marginBottom: 20,
            }}
          >
            <Link
              to="/login"
              className={`cp-btn cp-btn-sm ${mode === 'login' ? 'cp-btn-primary' : 'cp-btn-ghost'}`}
              style={{ textDecoration: 'none' }}
            >
              <LogIn size={14} />
              <span>{t('nav.login')}</span>
            </Link>
            <Link
              to="/register"
              className={`cp-btn cp-btn-sm ${mode === 'register' ? 'cp-btn-primary' : 'cp-btn-ghost'}`}
              style={{ textDecoration: 'none' }}
            >
              <UserPlus size={14} />
              <span>{t('nav.register')}</span>
            </Link>
          </div>

          {error && (
            <Alert variant="error" style={{ marginBottom: 16 }}>
              {error}
            </Alert>
          )}

          <form className="cp-form" onSubmit={handleSubmit}>
            {mode === 'register' && (
              <div className="cp-field">
                <label className="cp-label" htmlFor="auth-full-name">
                  {t('auth.fullName')}
                </label>
                <input
                  id="auth-full-name"
                  className="cp-input"
                  type="text"
                  placeholder={t('auth.fullNamePlaceholder')}
                  value={form.full_name}
                  onChange={(e) => setForm({ ...form, full_name: e.target.value })}
                  minLength={2}
                  maxLength={150}
                  required
                />
              </div>
            )}

            <div className="cp-field">
              <label className="cp-label" htmlFor="auth-email">
                {t('auth.email')}
              </label>
              <input
                id="auth-email"
                className="cp-input"
                type="email"
                placeholder={t('auth.emailPlaceholder')}
                value={form.email}
                onChange={(e) => setForm({ ...form, email: e.target.value })}
                maxLength={255}
                required
              />
            </div>

            <div className="cp-field">
              <label className="cp-label" htmlFor="auth-password">
                {t('auth.password')}
              </label>
              <input
                id="auth-password"
                className="cp-input"
                type="password"
                placeholder={t('auth.passwordPlaceholder')}
                value={form.password}
                onChange={(e) => setForm({ ...form, password: e.target.value })}
                minLength={mode === 'register' ? 12 : 1}
                maxLength={128}
                required
              />
              {mode === 'register' && <span className="cp-help">{t('auth.passwordHint')}</span>}
            </div>

            <button type="submit" className="cp-btn cp-btn-primary cp-btn-lg" disabled={submitting}>
              {submitting
                ? mode === 'login'
                  ? t('auth.signingIn')
                  : t('auth.creatingAccount')
                : mode === 'login'
                  ? t('auth.signInBtn')
                  : t('auth.registerBtn')}
            </button>
          </form>

          <div
            style={{
              marginTop: 18,
              paddingTop: 14,
              borderTop: '1px solid var(--border-subtle)',
              display: 'flex',
              alignItems: 'flex-start',
              gap: 8,
              fontSize: 12,
              color: 'var(--text-muted)',
            }}
          >
            <ShieldAlert size={15} style={{ flexShrink: 0, marginTop: 1 }} />
            <span>{t('auth.officerNotice')}</span>
          </div>
        </div>
      </div>
    </div>
  );
}
