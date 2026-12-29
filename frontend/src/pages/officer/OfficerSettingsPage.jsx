import React, { useEffect, useState } from 'react';
import { Card, Alert } from '../../components/ui/Card';
import MailSettings from '../../components/ui/MailSettings';
import LanguageSwitcher from '../../components/ui/LanguageSwitcher';
import { useAuth } from '../../context/AuthContext';
import { useI18n } from '../../i18n';
import { fetchHealth } from '../../api';

export default function OfficerSettingsPage() {
  const { user } = useAuth();
  const { t } = useI18n();
  const [health, setHealth] = useState(null);

  useEffect(() => {
    fetchHealth().then(setHealth).catch(() => setHealth(null));
  }, []);

  return (
    <div className="cp-stack-lg" style={{ maxWidth: 820 }}>
      <Card title={t('officer.settingsTitle')} subtitle={t('officer.settingsSubtitle')}>
        <div className="cp-stack-md">
          <div className="cp-card-elevated cp-flex-between">
            <span style={{ color: 'var(--text-secondary)' }}>{t('auth.fullName')}</span>
            <strong>{user?.full_name}</strong>
          </div>
          <div className="cp-card-elevated cp-flex-between">
            <span style={{ color: 'var(--text-secondary)' }}>{t('auth.email')}</span>
            <strong>{user?.email}</strong>
          </div>
          <div className="cp-card-elevated cp-flex-between">
            <span style={{ color: 'var(--text-secondary)' }}>{t('resident.accountRole')}</span>
            <span className="cp-badge cp-badge-cyan">{user?.government_scope} · {t('officer.portalLabel')}</span>
          </div>
          <div className="cp-card-elevated cp-flex-between">
            <span style={{ color: 'var(--text-secondary)' }}>{t('common.languageLabel')}</span>
            <LanguageSwitcher />
          </div>
          {health && (
            <div className="cp-card-elevated cp-flex-between">
              <span style={{ color: 'var(--text-secondary)' }}>{t('officer.backendStatus')}</span>
              <span className="cp-badge cp-badge-success">
                {health.database === 'connected' ? t('officer.connected') : t('common.notAvailable')}
              </span>
            </div>
          )}
        </div>
      </Card>

      <MailSettings />
      <Alert variant="info">{t('common.disclaimerAcademic')}</Alert>
    </div>
  );
}
