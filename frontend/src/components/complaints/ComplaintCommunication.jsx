
import React, { useCallback, useEffect, useRef, useState } from 'react';
import {
  AlertCircle,
  Camera,
  FileImage,
  MessageCircle,
  RefreshCw,
  Send,
  ShieldCheck,
  UserRound,
  X,
} from 'lucide-react';
import {
  fetchComplaintMessages,
  fetchComplaintMessageAttachment,
  sendComplaintMessage,
} from '../../api';
import './ComplaintCommunication.css';

const MAX_ATTACHMENT_SIZE = 5 * 1024 * 1024;
const ALLOWED_TYPES = ['image/jpeg', 'image/png', 'image/webp'];

function getMessages(payload) {
  if (Array.isArray(payload)) return payload;
  if (Array.isArray(payload?.messages)) return payload.messages;
  if (Array.isArray(payload?.items)) return payload.items;
  return [];
}

function formatMessageDate(value) {
  if (!value) return 'Date unavailable';

  const date = new Date(value);
  if (Number.isNaN(date.getTime())) return 'Date unavailable';

  return new Intl.DateTimeFormat(undefined, {
    dateStyle: 'medium',
    timeStyle: 'short',
  }).format(date);
}

function getMessageTypeLabel(type) {
  if (type === 'clarification_request') return 'Information requested';
  if (type === 'resident_response') return 'Resident response';
  return 'Message';
}

export default function ComplaintCommunication({
  complaintId,
  role,
  onMessageSent,
}) {
  const isOfficer = role === 'officer';
  const fileInputRef = useRef(null);
  const bottomRef = useRef(null);

  const [messages, setMessages] = useState([]);
  const [messageText, setMessageText] = useState('');
  const [messageType, setMessageType] = useState(
    isOfficer ? 'general' : 'resident_response'
  );
  const [attachment, setAttachment] = useState(null);
  const [attachmentPreview, setAttachmentPreview] = useState('');
  const [loading, setLoading] = useState(true);
  const [refreshing, setRefreshing] = useState(false);
  const [sending, setSending] = useState(false);
  const [error, setError] = useState('');
  const [success, setSuccess] = useState('');

  const loadMessages = useCallback(async (signal) => {
    const payload = await fetchComplaintMessages(complaintId, signal);
    const loadedMessages = getMessages(payload);

    const withAttachments = await Promise.all(
      loadedMessages.map(async (message) => {
        if (!message.has_attachment && !message.attachment_path) {
          return { ...message, attachmentUrl: '' };
        }

        try {
          const blob = await fetchComplaintMessageAttachment(
            complaintId,
            message.message_id,
            signal
          );

          return {
            ...message,
            attachmentUrl: URL.createObjectURL(blob),
          };
        } catch (attachmentError) {
          if (signal?.aborted) return message;

          return {
            ...message,
            attachmentUrl: '',
            attachmentError: attachmentError.message,
          };
        }
      })
    );

    if (signal?.aborted) {
      withAttachments.forEach((message) => {
        if (message.attachmentUrl) URL.revokeObjectURL(message.attachmentUrl);
      });
      return;
    }

    setMessages((previous) => {
      previous.forEach((message) => {
        if (message.attachmentUrl) URL.revokeObjectURL(message.attachmentUrl);
      });

      return withAttachments;
    });
  }, [complaintId]);

  useEffect(() => {
    const controller = new AbortController();

    setLoading(true);
    setError('');

    loadMessages(controller.signal)
      .catch((loadError) => {
        if (!controller.signal.aborted) {
          setError(loadError.message || 'Unable to load messages.');
        }
      })
      .finally(() => {
        if (!controller.signal.aborted) setLoading(false);
      });

    return () => {
      controller.abort();
      setMessages((current) => {
        current.forEach((message) => {
          if (message.attachmentUrl) URL.revokeObjectURL(message.attachmentUrl);
        });
        return current;
      });
    };
  }, [loadMessages]);

  useEffect(() => {
    bottomRef.current?.scrollIntoView({ behavior: 'smooth', block: 'end' });
  }, [messages.length]);

  useEffect(() => {
    if (!attachment) {
      setAttachmentPreview('');
      return undefined;
    }

    const previewUrl = URL.createObjectURL(attachment);
    setAttachmentPreview(previewUrl);

    return () => URL.revokeObjectURL(previewUrl);
  }, [attachment]);

  async function handleRefresh() {
    setRefreshing(true);
    setError('');
    setSuccess('');

    try {
      const controller = new AbortController();
      await loadMessages(controller.signal);
    } catch (refreshError) {
      setError(refreshError.message || 'Unable to refresh messages.');
    } finally {
      setRefreshing(false);
    }
  }

  function handleAttachmentChange(event) {
    const selected = event.target.files?.[0];

    setError('');
    setSuccess('');

    if (!selected) {
      setAttachment(null);
      return;
    }

    if (!ALLOWED_TYPES.includes(selected.type)) {
      setAttachment(null);
      event.target.value = '';
      setError('Only JPG, PNG, and WEBP images are allowed.');
      return;
    }

    if (selected.size > MAX_ATTACHMENT_SIZE) {
      setAttachment(null);
      event.target.value = '';
      setError('The image must not exceed 5 MB.');
      return;
    }

    setAttachment(selected);
  }

  async function handleSubmit(event) {
    event.preventDefault();

    const trimmedText = messageText.trim();

    if (!trimmedText && !attachment) {
      setError('Write a message or attach an image before sending.');
      return;
    }

    setSending(true);
    setError('');
    setSuccess('');

    try {
      await sendComplaintMessage(complaintId, {
        messageText: trimmedText,
        messageType,
        attachment,
      });

      setMessageText('');
      setAttachment(null);

      if (fileInputRef.current) {
        fileInputRef.current.value = '';
      }

      await handleRefresh();
      setSuccess('Your message has been sent.');
      onMessageSent?.();
    } catch (sendError) {
      setError(sendError.message || 'Unable to send your message.');
    } finally {
      setSending(false);
    }
  }

  return (
    <section className="cp-communication">
      <div className="cp-communication-header">
        <div className="cp-communication-heading">
          <div className="cp-communication-icon">
            <MessageCircle size={19} />
          </div>

          <div>
            <h3>Conversation</h3>
            <p>Communication between the resident and CivicPulse officers</p>
          </div>
        </div>

        <button
          type="button"
          className="cp-communication-refresh"
          onClick={handleRefresh}
          disabled={refreshing || loading}
          aria-label="Refresh conversation"
          title="Refresh conversation"
        >
          <RefreshCw size={16} className={refreshing ? 'cp-communication-spin' : ''} />
        </button>
      </div>

      <div className="cp-communication-notice">
        <ShieldCheck size={16} />
        <span>
          Messages and supporting images are visible only to the resident who
          submitted this complaint and authorised officers.
        </span>
      </div>

      {error && (
        <div className="cp-communication-alert cp-communication-alert-error">
          <AlertCircle size={16} />
          <span>{error}</span>
        </div>
      )}

      {success && (
        <div className="cp-communication-alert cp-communication-alert-success">
          <ShieldCheck size={16} />
          <span>{success}</span>
        </div>
      )}

      <div className="cp-communication-thread">
        {loading ? (
          <div className="cp-communication-empty">
            <RefreshCw size={20} className="cp-communication-spin" />
            <span>Loading conversation...</span>
          </div>
        ) : messages.length === 0 ? (
          <div className="cp-communication-empty">
            <MessageCircle size={25} />
            <strong>No messages yet</strong>
            <span>
              {isOfficer
                ? 'Send a message or request additional information from the resident.'
                : 'Any updates or requests from the officer will appear here.'}
            </span>
          </div>
        ) : (
          messages.map((message) => {
            const fromOfficer = message.sender_role === 'officer';

            return (
              <article
                className={`cp-message ${fromOfficer ? 'cp-message-officer' : 'cp-message-resident'}`}
                key={message.message_id}
              >
                <div className="cp-message-avatar">
                  {fromOfficer ? <ShieldCheck size={16} /> : <UserRound size={16} />}
                </div>

                <div className="cp-message-content">
                  <div className="cp-message-meta">
                    <strong>
                      {message.sender_name ||
                        (fromOfficer ? 'CivicPulse Officer' : 'Resident')}
                    </strong>
                    <span>{formatMessageDate(message.created_at)}</span>
                  </div>

                  <div className="cp-message-type">
                    {getMessageTypeLabel(message.message_type)}
                  </div>

                  {message.message_text && (
                    <p className="cp-message-text">{message.message_text}</p>
                  )}

                  {message.attachmentUrl && (
                    <a
                      className="cp-message-attachment"
                      href={message.attachmentUrl}
                      target="_blank"
                      rel="noreferrer"
                    >
                      <img
                        src={message.attachmentUrl}
                        alt={message.attachment_name || 'Attached evidence'}
                        loading="lazy"
                      />
                      <span>
                        <FileImage size={14} />
                        {message.attachment_name || 'View attached image'}
                      </span>
                    </a>
                  )}

                  {message.attachmentError && (
                    <p className="cp-message-attachment-error">
                      Attachment could not be loaded.
                    </p>
                  )}
                </div>
              </article>
            );
          })
        )}

        <div ref={bottomRef} />
      </div>

      <form className="cp-communication-composer" onSubmit={handleSubmit}>
        {isOfficer && (
          <label className="cp-communication-field-label" htmlFor="cp-message-type">
            Message type
            <select
              id="cp-message-type"
              className="cp-communication-select"
              value={messageType}
              onChange={(event) => setMessageType(event.target.value)}
              disabled={sending}
            >
              <option value="general">General message</option>
              <option value="clarification_request">
                Request more information
              </option>
            </select>
          </label>
        )}

        {!isOfficer && (
          <div className="cp-communication-response-label">
            <UserRound size={15} />
            Reply to the officer
          </div>
        )}

        <label className="cp-communication-field-label" htmlFor="cp-message-text">
          Message
          <textarea
            id="cp-message-text"
            value={messageText}
            onChange={(event) => setMessageText(event.target.value)}
            placeholder={
              isOfficer
                ? 'Write an update or explain what information is needed...'
                : 'Write your response or provide additional details...'
            }
            rows={4}
            maxLength={5000}
            disabled={sending}
          />
        </label>

        {attachmentPreview && (
          <div className="cp-communication-preview">
            <img src={attachmentPreview} alt="Selected attachment preview" />
            <div className="cp-communication-preview-info">
              <strong>{attachment?.name}</strong>
              <span>{(attachment.size / (1024 * 1024)).toFixed(2)} MB</span>
            </div>
            <button
              type="button"
              onClick={() => {
                setAttachment(null);
                if (fileInputRef.current) fileInputRef.current.value = '';
              }}
              aria-label="Remove selected image"
              disabled={sending}
            >
              <X size={16} />
            </button>
          </div>
        )}

        <div className="cp-communication-composer-footer">
          <div className="cp-communication-upload">
            <input
              ref={fileInputRef}
              type="file"
              accept="image/jpeg,image/png,image/webp"
              onChange={handleAttachmentChange}
              disabled={sending}
              id="cp-message-attachment"
            />
            <label htmlFor="cp-message-attachment">
              <Camera size={16} />
              <span>Attach image</span>
            </label>
            <small>JPG, PNG or WEBP · Max 5 MB</small>
          </div>

          <button
            type="submit"
            className="cp-btn cp-btn-primary cp-communication-send"
            disabled={sending || (!messageText.trim() && !attachment)}
          >
            {sending ? (
              <RefreshCw size={15} className="cp-communication-spin" />
            ) : (
              <Send size={15} />
            )}
            <span>{sending ? 'Sending...' : 'Send message'}</span>
          </button>
        </div>
      </form>
    </section>
  );
}
