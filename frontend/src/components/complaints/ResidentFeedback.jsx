
import React, { useEffect, useState } from 'react';
import { CheckCircle2, Star, Send } from 'lucide-react';
import {
  fetchResidentFeedback,
  submitResidentFeedback,
} from '../../api';
import { Card, Alert, Skeleton } from '../ui/Card';

export default function ResidentFeedback({ complaintId }) {
  const [rating, setRating] = useState(0);
  const [feedbackText, setFeedbackText] = useState('');
  const [existingFeedback, setExistingFeedback] = useState(null);
  const [loading, setLoading] = useState(true);
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState('');
  const [success, setSuccess] = useState(false);

  useEffect(() => {
    const controller = new AbortController();

    async function loadFeedback() {
      try {
        setLoading(true);
        setError('');

        const data = await fetchResidentFeedback(
          complaintId,
          controller.signal
        );

        if (!controller.signal.aborted) {
          setExistingFeedback(data);

          if (data) {
            setRating(data.rating);
            setFeedbackText(data.feedback_text || '');
          }
        }
      } catch (err) {
        if (!controller.signal.aborted) {
          setError(err.message || 'Unable to load your feedback.');
        }
      } finally {
        if (!controller.signal.aborted) {
          setLoading(false);
        }
      }
    }

    loadFeedback();

    return () => controller.abort();
  }, [complaintId]);

  async function handleSubmit(event) {
    event.preventDefault();

    if (rating < 1 || rating > 5) {
      setError('Please select a satisfaction rating.');
      return;
    }

    try {
      setSubmitting(true);
      setError('');

      const result = await submitResidentFeedback(complaintId, {
        rating,
        feedbackText,
      });

      setExistingFeedback(result);
      setSuccess(true);
    } catch (err) {
      setError(err.message || 'Unable to submit your feedback.');
    } finally {
      setSubmitting(false);
    }
  }

  if (loading) {
    return (
      <Card title="Your feedback">
        <Skeleton height={90} />
      </Card>
    );
  }

  return (
    <Card title="Your feedback">
      <div className="cp-stack-md">
        <div>
          <h3 style={{ fontSize: 16, marginBottom: 6 }}>
            How satisfied are you with the resolution?
          </h3>
          <p className="cp-help">
            Your feedback helps us improve our community services.
          </p>
        </div>

        {existingFeedback ? (
          <Alert variant="success">
            <div style={{ display: 'flex', alignItems: 'center', gap: 8 }}>
              <CheckCircle2 size={17} />
              <strong>Thank you! Your feedback has been recorded.</strong>
            </div>
          </Alert>
        ) : null}

        {error && <Alert variant="error">{error}</Alert>}

        {success && (
          <Alert variant="success">
            Your satisfaction rating was submitted successfully.
          </Alert>
        )}

        <form onSubmit={handleSubmit} className="cp-stack-md">
          <div>
            <div
              role="group"
              aria-label="Satisfaction rating from 1 to 5 stars"
              style={{
                display: 'flex',
                gap: 10,
                flexWrap: 'wrap',
                marginTop: 10,
              }}
            >
              {[1, 2, 3, 4, 5].map((value) => (
                <button
                  key={value}
                  type="button"
                  disabled={Boolean(existingFeedback) || submitting}
                  onClick={() => {
                    setRating(value);
                    setError('');
                  }}
                  aria-label={`${value} ${value === 1 ? 'star' : 'stars'}`}
                  aria-pressed={rating === value}
                  style={{
                    border: '1px solid var(--border-subtle)',
                    borderRadius: 'var(--radius-md)',
                    background:
                      rating >= value
                        ? 'rgba(245,158,11,0.14)'
                        : 'var(--bg-secondary)',
                    color: rating >= value ? '#f59e0b' : 'var(--text-muted)',
                    padding: '10px 13px',
                    cursor: existingFeedback ? 'default' : 'pointer',
                    opacity: existingFeedback ? 0.9 : 1,
                  }}
                >
                  <Star
                    size={23}
                    fill={rating >= value ? 'currentColor' : 'none'}
                  />
                </button>
              ))}
            </div>

            <p className="cp-help" style={{ marginTop: 8 }}>
              {rating === 0
                ? 'Select a rating from 1 to 5 stars.'
                : `${rating} out of 5 stars`}
            </p>
          </div>

          <div>
            <label
              htmlFor={`resident-feedback-${complaintId}`}
              style={{
                display: 'block',
                fontSize: 13,
                fontWeight: 600,
                marginBottom: 8,
              }}
            >
              Additional comments (optional)
            </label>

            <textarea
              id={`resident-feedback-${complaintId}`}
              value={feedbackText}
              onChange={(event) => setFeedbackText(event.target.value)}
              disabled={Boolean(existingFeedback) || submitting}
              maxLength={2000}
              rows={4}
              placeholder="Tell us about your experience..."
              style={{
                width: '100%',
                resize: 'vertical',
                padding: 12,
                borderRadius: 'var(--radius-md)',
                border: '1px solid var(--border-subtle)',
                background: 'var(--bg-secondary)',
                color: 'var(--text-primary)',
                font: 'inherit',
                fontSize: 13.5,
              }}
            />

            <p className="cp-help" style={{ textAlign: 'right', marginTop: 5 }}>
              {feedbackText.length}/2000
            </p>
          </div>

          {!existingFeedback && (
            <button
              type="submit"
              className="cp-btn cp-btn-primary"
              disabled={submitting || rating === 0}
              style={{ width: 'fit-content' }}
            >
              <Send size={15} />
              <span>
                {submitting ? 'Submitting...' : 'Submit feedback'}
              </span>
            </button>
          )}
        </form>
      </div>
    </Card>
  );
}
