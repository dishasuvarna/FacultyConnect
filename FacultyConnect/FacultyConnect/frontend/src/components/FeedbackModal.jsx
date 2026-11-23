import React, { useState } from 'react';
import { API } from '../api/endpoints';
import { Modal } from './Modal';
import { useToast } from './Toast';

const DESC_MAP = {
  1: '1 - Poor experience',
  2: '2 - Fair',
  3: '3 - Satisfactory',
  4: '4 - Good discussion',
  5: '5 - Excellent consultation',
};

export function FeedbackModal({ isOpen, onClose, appointment, onSubmitted }) {
  const [rating, setRating] = useState(5);
  const [comments, setComments] = useState('');
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState('');
  const toast = useToast();

  if (!appointment) return null;

  const handleSubmit = async (e) => {
    e.preventDefault();
    setLoading(true);
    setError('');
    try {
      await API.submitFeedback(appointment.id, { rating, comments: comments.trim() });
      toast('Thank you for your feedback!');
      onClose();
      if (onSubmitted) onSubmitted();
    } catch (err) {
      setError(err.message);
    } finally {
      setLoading(false);
    }
  };

  return (
    <Modal
      isOpen={isOpen}
      onClose={onClose}
      title="Consultation Feedback"
      subtitle={`How was your visit with ${appointment.faculty_name || appointment.faculty_username}?`}
    >
      <form onSubmit={handleSubmit} style={{ marginTop: '14px' }}>
        {error && <div className="form-error" style={{ marginBottom: '12px' }}>{error}</div>}
        <div className="field" style={{ textAlign: 'center' }}>
          <label>Your Rating</label>
          <div style={{ display: 'flex', justifyContent: 'center', gap: '8px', margin: '10px 0', fontSize: '30px' }}>
            {[1, 2, 3, 4, 5].map((n) => (
              <button
                key={n}
                type="button"
                onClick={() => setRating(n)}
                style={{
                  background: 'none',
                  border: 'none',
                  cursor: 'pointer',
                  color: '#f59e0b',
                  padding: '4px',
                  opacity: n <= rating ? 1 : 0.25,
                  transition: 'opacity 0.15s',
                }}
              >
                ★
              </button>
            ))}
          </div>
          <div style={{ fontSize: '13px', fontWeight: 600, color: 'var(--ink-2)' }}>
            {DESC_MAP[rating]}
          </div>
        </div>
        <div className="field">
          <label htmlFor="fb-comments">Comments (optional)</label>
          <textarea
            className="input"
            id="fb-comments"
            rows="3"
            placeholder="Was your doubt clarified? Any feedback on the visit?"
            value={comments}
            onChange={(e) => setComments(e.target.value)}
          />
        </div>
        <div className="modal-actions">
          <button type="button" className="btn" onClick={onClose} disabled={loading}>
            Cancel
          </button>
          <button type="submit" className="btn primary" disabled={loading}>
            {loading ? 'Submitting...' : 'Submit Feedback'}
          </button>
        </div>
      </form>
    </Modal>
  );
}
