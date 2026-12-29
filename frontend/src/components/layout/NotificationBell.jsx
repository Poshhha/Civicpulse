
import React, { useCallback, useEffect, useState } from 'react';
import {
  Bell,
  CheckCheck,
  ExternalLink,
  MessageSquare,
  AlertCircle,
} from 'lucide-react';
import { useNavigate } from 'react-router-dom';
import { useAuth } from '../../context/AuthContext';
import { useToast } from '../../context/ToastContext';
import {
  fetchNotifications,
  markNotificationRead,
  markAllNotificationsRead,
} from '../../api';
import './NotificationBell.css';

function formatNotificationDate(value) {
  if (!value) return '';

  const date = new Date(value);

  if (Number.isNaN(date.getTime())) return '';

  return new Intl.DateTimeFormat(undefined, {
    dateStyle: 'medium',
    timeStyle: 'short',
  }).format(date);
}

export default function NotificationBell() {
  const { user } = useAuth();
  const { notify } = useToast();
  const navigate = useNavigate();

  const [isOpen, setIsOpen] = useState(false);
  const [notifications, setNotifications] = useState([]);
  const [unreadCount, setUnreadCount] = useState(0);
  const [loading, setLoading] = useState(false);
  const [actionLoading, setActionLoading] = useState(false);
  const [error, setError] = useState('');

  const loadNotifications = useCallback(async (signal) => {
    try {
      setLoading(true);
      const result = await fetchNotifications(50, signal);

      setNotifications(
        Array.isArray(result.notifications) ? result.notifications : []
      );
      setUnreadCount(Number(result.unread_count) || 0);
      setError('');
    } catch (err) {
      if (err.name !== 'AbortError') {
        setError(err.message || 'Unable to load notifications.');
      }
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    const controller = new AbortController();

    loadNotifications(controller.signal);

    const interval = window.setInterval(() => {
      loadNotifications();
    }, 30000);

    return () => {
      controller.abort();
      window.clearInterval(interval);
    };
  }, [loadNotifications]);

  async function handleMarkAllRead() {
    if (unreadCount === 0 || actionLoading) return;

    try {
      setActionLoading(true);
      await markAllNotificationsRead();

      setNotifications((current) =>
        current.map((item) => ({
          ...item,
          is_read: true,
        }))
      );

      setUnreadCount(0);
      notify('All notifications marked as read.', 'success');
    } catch (err) {
      notify(err.message || 'Unable to update notifications.', 'error');
    } finally {
      setActionLoading(false);
    }
  }

  async function handleNotificationClick(notification) {
    if (actionLoading) return;

    setIsOpen(false);

    if (!notification.is_read) {
      try {
        await markNotificationRead(notification.notification_id);

        setNotifications((current) =>
          current.map((item) =>
            item.notification_id === notification.notification_id
              ? { ...item, is_read: true }
              : item
          )
        );

        setUnreadCount((count) => Math.max(0, count - 1));
      } catch (err) {
        notify(err.message || 'Unable to mark notification as read.', 'error');
      }
    }

    if (notification.complaint_id) {
      const basePath =
        user?.role === 'officer' ? '/officer/complaints' : '/resident/complaints';

      navigate(`${basePath}/${notification.complaint_id}`);
      return;
    }

    navigate(
      user?.role === 'officer' ? '/officer/overview' : '/resident/dashboard'
    );
  }

  const displayedCount = unreadCount > 99 ? '99+' : unreadCount;

  return (
    <div className="cp-notification-wrapper">
      <button
        type="button"
        className={`cp-notification-trigger ${isOpen ? 'active' : ''}`}
        onClick={() => {
          setIsOpen((current) => !current);
          if (!isOpen) loadNotifications();
        }}
        aria-label={
          unreadCount > 0
            ? `Notifications, ${unreadCount} unread`
            : 'Notifications'
        }
        aria-expanded={isOpen}
        aria-haspopup="true"
      >
        <Bell size={19} />
        {unreadCount > 0 && (
          <span className="cp-notification-count">{displayedCount}</span>
        )}
      </button>

      {isOpen && (
        <>
          <button
            type="button"
            className="cp-notification-dismiss"
            aria-label="Close notifications"
            onClick={() => setIsOpen(false)}
          />

          <section
            className="cp-notification-panel"
            aria-label="Notifications"
          >
            <div className="cp-notification-header">
              <div>
                <h2>Notifications</h2>
                <p>
                  {unreadCount === 0
                    ? 'You are all caught up.'
                    : `${unreadCount} unread notification${unreadCount === 1 ? '' : 's'}`}
                </p>
              </div>

              <button
                type="button"
                className="cp-notification-mark-all"
                onClick={handleMarkAllRead}
                disabled={unreadCount === 0 || actionLoading}
                title="Mark all as read"
              >
                <CheckCheck size={15} />
                <span>Mark all read</span>
              </button>
            </div>

            <div className="cp-notification-list">
              {loading && notifications.length === 0 && (
                <div className="cp-notification-state">
                  <span className="cp-notification-spinner" />
                  <span>Loading notifications...</span>
                </div>
              )}

              {!loading && error && notifications.length === 0 && (
                <div className="cp-notification-state cp-notification-error">
                  <AlertCircle size={20} />
                  <span>{error}</span>
                  <button type="button" onClick={() => loadNotifications()}>
                    Try again
                  </button>
                </div>
              )}

              {!loading && !error && notifications.length === 0 && (
                <div className="cp-notification-state">
                  <Bell size={25} />
                  <strong>No notifications yet</strong>
                  <span>Updates about your complaints will appear here.</span>
                </div>
              )}

              {notifications.map((notification) => (
                <button
                  type="button"
                  key={notification.notification_id}
                  className={`cp-notification-item ${notification.is_read ? 'read' : 'unread'}`}
                  onClick={() => handleNotificationClick(notification)}
                >
                  <span className="cp-notification-item-icon">
                    <MessageSquare size={17} />
                  </span>

                  <span className="cp-notification-item-content">
                    <span className="cp-notification-item-title">
                      {notification.title}
                      {!notification.is_read && (
                        <span className="cp-notification-unread-dot" />
                      )}
                    </span>

                    <span className="cp-notification-item-message">
                      {notification.message}
                    </span>

                    <span className="cp-notification-item-date">
                      {formatNotificationDate(notification.created_at)}
                    </span>
                  </span>

                  {notification.complaint_id && (
                    <ExternalLink
                      className="cp-notification-open-icon"
                      size={14}
                    />
                  )}
                </button>
              ))}
            </div>

            <div className="cp-notification-footer">
              <span>Showing your latest {notifications.length} notifications</span>
              <button
                type="button"
                onClick={() => loadNotifications()}
                disabled={loading}
              >
                Refresh
              </button>
            </div>
          </section>
        </>
      )}
    </div>
  );
}
