import React, { useEffect } from 'react';
import { Icon } from './Icons';

export function Modal({ isOpen: isOpenProp, open, onClose, title, subtitle, wide = false, children, footer }) {
  // Pages use both `isOpen` and `open`; accept either so no dialog is left stuck closed.
  const isOpen = Boolean(isOpenProp ?? open);

  useEffect(() => {
    function handleKeyDown(e) {
      if (e.key === 'Escape' && isOpen && onClose) {
        onClose();
      }
    }
    if (isOpen) {
      document.body.style.overflow = 'hidden';
      window.addEventListener('keydown', handleKeyDown);
    } else {
      document.body.style.overflow = '';
    }
    return () => {
      document.body.style.overflow = '';
      window.removeEventListener('keydown', handleKeyDown);
    };
  }, [isOpen, onClose]);

  if (!isOpen) return null;

  return (
    <div
      className="modal-overlay"
      style={{
        position: 'fixed',
        inset: 0,
        backgroundColor: 'rgba(16, 26, 64, 0.55)',
        display: 'flex',
        alignItems: 'center',
        justifyContent: 'center',
        zIndex: 1000,
        padding: '14px',
      }}
      onClick={(e) => {
        if (e.target === e.currentTarget && onClose) onClose();
      }}
    >
      <div
        className={`modal-dialog ${wide ? 'wide' : ''}`}
        style={{
          background: '#fff',
          borderRadius: '12px',
          width: wide ? 'min(720px, calc(100vw - 28px))' : 'min(480px, calc(100vw - 28px))',
          maxHeight: '88vh',
          display: 'flex',
          flexDirection: 'column',
          boxShadow: '0 24px 60px rgba(16, 26, 64, 0.35)',
          overflow: 'hidden',
          animation: 'fadeIn 0.15s ease-out',
        }}
      >
        <div
          className="modal-body"
          style={{
            overflowY: 'auto',
            flex: 1,
          }}
        >
          {title && (
            <div style={{ marginBottom: subtitle ? '4px' : '16px' }}>
              <h2 style={{ fontSize: '24px', fontWeight: 800 }}>{title}</h2>
              {subtitle && <p className="muted small" style={{ marginTop: '4px' }}>{subtitle}</p>}
            </div>
          )}
          {children}
          {footer && <div className="modal-actions" style={{ marginTop: '20px' }}>{footer}</div>}
        </div>
      </div>
    </div>
  );
}

export function ConfirmModal({
  isOpen,
  open,
  onClose,
  onConfirm,
  title,
  text,
  message,
  action,
  confirmText,
  danger = false,
}) {
  const body = text ?? message;
  const label = action ?? confirmText ?? 'Confirm';
  return (
    <Modal isOpen={isOpen} open={open} onClose={onClose} title={title}>
      <p style={{ margin: '14px 0 20px', color: 'var(--ink)' }}>{body}</p>
      <div className="modal-actions">
        <button type="button" className="btn" onClick={onClose}>
          Cancel
        </button>
        <button
          type="button"
          className={`btn ${danger ? 'no' : 'primary'}`}
          onClick={() => {
            onConfirm();
            onClose();
          }}
        >
          {label}
        </button>
      </div>
    </Modal>
  );
}
