
import React, { useEffect, useState } from 'react';
import { Star, MessageSquareText, Clock } from 'lucide-react';
import { fetchOfficerFeedback } from '../../api';

export default function OfficerResidentFeedback({ complaintId }) {
  const [feedback, setFeedback] = useState(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');

  useEffect(() => {
    const controller = new AbortController();

    async function loadFeedback() {
      setLoading(true);
      setError('');

      try {
        const result = await fetchOfficerFeedback(
          complaintId,
          controller.signal
        );

        if (!controller.signal.aborted) {
          setFeedback(result);
        }
      } catch (err) {
        if (!controller.signal.aborted) {
          setError(err.message || 'Unable to load resident feedback.');
        }
      } finally {
        if (!controller.signal.aborted) {
          setLoading(false);
        }
      }
    }

    if (complaintId) {
      loadFeedback();
    }

    return () => controller.abort();
  }, [complaintId]);

  const formatDate = (value) => {
    if (!value) return 'Date unavailable';

    const date = new Date(value);

    if (Number.isNaN(date.getTime())) return 'Date unavailable';

    return date.toLocaleString();
  };

  return (
    <section
      style={{
        background: 'var(--card-bg, #ffffff)',
        border: '1px solid var(--border-color, #e5e7eb)',
        borderRadius: '14px',
        padding: '22px',
        marginTop: '20px',
      }}
    >
      <div
        style={{
          display: 'flex',
          alignItems: 'center',
          gap: '10px',
          marginBottom: '18px',
        }}
      >
        <MessageSquareText size={20} />
        <div>
          <h3 style={{ margin: 0, fontSize: '17px' }}>
            Resident Satisfaction Feedback
          </h3>
          <p style={{ margin: '4px 0 0', fontSize: '13px', opacity: 0.7 }}>
            Feedback submitted by the resident
          </p>
        </div>
      </div>

      {loading && (
        <p style={{ fontSize: '14px', opacity: 0.7 }}>
          Loading resident feedback...
        </p>
      )}

      {!loading && error && (
        <p role="alert" style={{ color: '#dc2626', fontSize: '14px' }}>
          {error}
        </p>
      )}

      {!loading && !error && !feedback && (
        <div
          style={{
            padding: '16px',
            borderRadius: '10px',
            background: 'var(--surface-bg, #f8fafc)',
          }}
        >
          <p style={{ margin: 0, fontWeight: 600 }}>
            No feedback submitted yet
          </p>
          <p style={{ margin: '6px 0 0', fontSize: '13px', opacity: 0.7 }}>
            The resident has not submitted a satisfaction rating for this
            complaint.
          </p>
        </div>
      )}

      {!loading && !error && feedback && (
        <div>
          <div
            style={{
              display: 'flex',
              alignItems: 'center',
              gap: '5px',
              marginBottom: '12px',
            }}
            aria-label={`${feedback.rating} out of 5 stars`}
          >
            {Array.from({ length: 5 }, (_, index) => (
              <Star
                key={index}
                size={22}
                fill={index < feedback.rating ? '#f59e0b' : 'none'}
                color={index < feedback.rating ? '#f59e0b' : '#9ca3af'}
              />
            ))}
            <strong style={{ marginLeft: '8px' }}>
              {feedback.rating}/5
            </strong>
          </div>

          <div
            style={{
              padding: '16px',
              borderRadius: '10px',
              background: 'var(--surface-bg, #f8fafc)',
            }}
          >
            <p
              style={{
                margin: '0 0 8px',
                fontSize: '12px',
                fontWeight: 700,
                textTransform: 'uppercase',
                opacity: 0.65,
              }}
            >
              Resident comments
            </p>

            <p
              style={{
                margin: 0,
                fontSize: '14px',
                lineHeight: 1.6,
                whiteSpace: 'pre-wrap',
              }}
            >
              {feedback.feedback_text || 'No written comments provided.'}
            </p>
          </div>

          <div
            style={{
              display: 'flex',
              alignItems: 'center',
              gap: '7px',
              marginTop: '14px',
              fontSize: '12px',
              opacity: 0.7,
            }}
          >
            <Clock size={14} />
            Submitted: {formatDate(feedback.submitted_at)}
          </div>
        </div>
      )}
    </section>
  );
}
