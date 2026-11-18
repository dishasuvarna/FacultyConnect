import React from 'react';
import { Modal } from './Modal';
import { fmtDateTime } from './StatusLamp';
import { useToast } from './Toast';

export function QRPassModal({ isOpen, onClose, appointment }) {
  const toast = useToast();
  if (!appointment) return null;

  const token = appointment.token || 'FC-TKN';

  let seed = 0;
  for (let i = 0; i < token.length; i++) {
    seed = (seed * 31 + token.charCodeAt(i)) & 0xffffffff;
  }

  const size = 17;
  const cells = [];
  for (let r = 0; r < size; r++) {
    for (let c = 0; c < size; c++) {
      const inTopLeft = r < 7 && c < 7;
      const inTopRight = r < 7 && c >= size - 7;
      const inBottomLeft = r >= size - 7 && c < 7;
      let filled = false;

      if (inTopLeft || inTopRight || inBottomLeft) {
        const lr = inBottomLeft ? r - (size - 7) : r;
        const lc = inTopRight ? c - (size - 7) : c;
        if (lr === 0 || lr === 6 || lc === 0 || lc === 6) filled = true;
        else if (lr >= 2 && lr <= 4 && lc >= 2 && lc <= 4) filled = true;
      } else {
        seed = (seed * 1664525 + 1013904223) & 0xffffffff;
        filled = seed % 3 === 0;
      }
      if (filled) {
        cells.push(
          <rect key={`${r}-${c}`} x={c * 10} y={r * 10} width="10" height="10" fill="#101a40" />
        );
      }
    }
  }

  const handleCopy = () => {
    navigator.clipboard?.writeText(token);
    toast(`Copied token ${token} to clipboard.`);
  };

  return (
    <Modal isOpen={isOpen} onClose={onClose} title="Appointment Pass" subtitle="Present this pass or 6-character token at the faculty cabin.">
      <div style={{ textAlign: 'center', marginTop: '12px' }}>
        <svg
          viewBox={`0 0 ${size * 10} ${size * 10}`}
          width="180"
          height="180"
          style={{
            background: '#fff',
            borderRadius: '8px',
            padding: '8px',
            boxShadow: '0 2px 8px rgba(0,0,0,0.08)',
            margin: '0 auto',
            display: 'block',
          }}
        >
          {cells}
        </svg>

        <div style={{ margin: '16px 0 10px' }}>
          <span style={{ fontSize: '12px', textTransform: 'uppercase', letterSpacing: '0.05em', color: 'var(--ink-2)' }}>
            Unique Queue Token
          </span>
          <div
            style={{
              fontSize: '32px',
              fontFamily: 'monospace',
              fontWeight: 800,
              letterSpacing: '0.15em',
              color: 'var(--brand)',
            }}
          >
            {token}
          </div>
        </div>

        <div className="modal-plate" style={{ textAlign: 'left', marginTop: '14px' }}>
          <div>
            <b>{appointment.faculty_name || appointment.faculty_username}</b>
            <small>{appointment.faculty_cabin ? `Cabin ${appointment.faculty_cabin}` : 'Cabin not specified'}</small>
          </div>
          <div>
            <b>{fmtDateTime(appointment.requested_time)}</b>
            <small>Status: {appointment.status}</small>
          </div>
        </div>

        <div className="modal-actions" style={{ justifyContent: 'center', marginTop: '18px' }}>
          <button type="button" className="btn" onClick={handleCopy}>
            Copy Token
          </button>
          <button type="button" className="btn primary" onClick={onClose}>
            Done
          </button>
        </div>
      </div>
    </Modal>
  );
}
