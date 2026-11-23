import React, { useEffect, useState } from 'react';
import { API } from '../../api/endpoints';
import { Realtime } from '../../api/realtime';
import { Icon } from '../../components/Icons';
import { PageHeader } from '../../components/Layout';
import { ConfirmModal, Modal } from '../../components/Modal';
import {
  ApptChip,
  fmtDateTime,
  isActive,
  Lamp,
  STATUS,
  STATUS_ORDER,
  statusMeta,
} from '../../components/StatusLamp';
import { useToast } from '../../components/Toast';

const countBy = (arr, fn) =>
  arr.reduce((m, x) => {
    const k = fn(x);
    m[k] = (m[k] || 0) + 1;
    return m;
  }, {});

export function FacultyDirectory() {
  const [facList, setFacList] = useState([]);
  const [av, setAv] = useState([]);
  const [appts, setAppts] = useState([]);
  const [loading, setLoading] = useState(true);
  const [search, setSearch] = useState('');
  const [statusFilter, setStatusFilter] = useState('ALL');

  // Modal states
  const [addModalOpen, setAddModalOpen] = useState(false);
  const [addForm, setAddForm] = useState({
    name: '',
    vtu_id: '',
    aadhaar_number: '',
    designation: 'Assistant Professor',
    cabin_number: '',
    department: 'Computer Science & Engineering',
  });
  const [addError, setAddError] = useState('');
  const [addSaving, setAddSaving] = useState(false);

  const [editTarget, setEditTarget] = useState(null);
  const [editForm, setEditForm] = useState({
    name: '',
    vtu_id: '',
    aadhaar_number: '',
    designation: '',
    cabin_number: '',
    department: '',
  });
  const [editError, setEditError] = useState('');
  const [editSaving, setEditSaving] = useState(false);

  const [queueModalFaculty, setQueueModalFaculty] = useState(null);
  const [queueData, setQueueData] = useState(null);
  const [queueLoading, setQueueLoading] = useState(false);

  const [delTarget, setDelTarget] = useState(null);
  const toast = useToast();

  const loadData = async () => {
    try {
      const [users, avail, allAppts] = await Promise.all([
        API.users({ role: 'FACULTY' }),
        API.availability(),
        API.appointments(),
      ]);
      setFacList(users || []);
      setAv(avail || []);
      setAppts(allAppts || []);
    } catch (err) {
      toast(err.message, 'err');
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    loadData();

    const unsubAvail = Realtime.on('availability_updated', (c) => {
      setAv((prev) => {
        const idx = prev.findIndex((x) => x.faculty === c.faculty);
        if (idx >= 0) {
          const next = [...prev];
          next[idx] = c;
          return next;
        }
        return [...prev, c];
      });
    });

    const unsubCreated = Realtime.on('appointment_created', (a) => {
      setAppts((prev) => [a, ...prev.filter((x) => x.id !== a.id)]);
    });

    const unsubUpdated = Realtime.on('appointment_updated', (a) => {
      setAppts((prev) => prev.map((x) => (x.id === a.id ? a : x)));
    });

    const unsubDeleted = Realtime.on('appointment_deleted', (info) => {
      setAppts((prev) => prev.filter((x) => x.id !== info.id));
    });

    const unsubQueue = Realtime.on('queue_updated', async () => {
      try {
        const fresh = await API.appointments();
        setAppts(fresh || []);
      } catch {}
    });

    return () => {
      unsubAvail();
      unsubCreated();
      unsubUpdated();
      unsubDeleted();
      unsubQueue();
    };
  }, []);

  const handleOpenAdd = () => {
    setAddForm({
      name: '',
      vtu_id: '',
      aadhaar_number: '',
      designation: 'Assistant Professor',
      cabin_number: '',
      department: 'Computer Science & Engineering',
    });
    setAddError('');
    setAddModalOpen(true);
  };

  const handleSaveAdd = async (e) => {
    e.preventDefault();
    setAddSaving(true);
    setAddError('');
    try {
      await API.createUser({
        role: 'FACULTY',
        name: addForm.name.trim(),
        vtu_id: addForm.vtu_id.trim().toUpperCase(),
        aadhaar_number: addForm.aadhaar_number.trim(),
        designation: addForm.designation.trim(),
        cabin_number: addForm.cabin_number.trim(),
        department: addForm.department.trim() || 'Computer Science & Engineering',
      });
      toast('Faculty added successfully.');
      setAddModalOpen(false);
      await loadData();
    } catch (err) {
      setAddError(err.message);
    } finally {
      setAddSaving(false);
    }
  };

  const handleOpenEdit = (f) => {
    setEditTarget(f);
    setEditForm({
      name: f.name || f.first_name || '',
      vtu_id: f.vtu_id || f.username || '',
      aadhaar_number: '',
      designation: f.designation || '',
      cabin_number: f.cabin_number || '',
      department: f.department || 'Computer Science & Engineering',
    });
    setEditError('');
  };

  const handleSaveEdit = async (e) => {
    e.preventDefault();
    if (!editTarget) return;
    setEditSaving(true);
    setEditError('');
    try {
      const payload = {
        name: editForm.name.trim(),
        vtu_id: editForm.vtu_id.trim().toUpperCase(),
        designation: editForm.designation.trim(),
        cabin_number: editForm.cabin_number.trim(),
        department: editForm.department.trim() || 'Computer Science & Engineering',
      };
      if (editForm.aadhaar_number.trim()) {
        payload.aadhaar_number = editForm.aadhaar_number.trim();
      }
      await API.updateUser(editTarget.id, payload);
      toast('Faculty updated successfully.');
      setEditTarget(null);
      await loadData();
    } catch (err) {
      setEditError(err.message);
    } finally {
      setEditSaving(false);
    }
  };

  const handleOpenQueue = async (f) => {
    setQueueModalFaculty(f);
    setQueueLoading(true);
    setQueueData(null);
    try {
      const data = await API.queue(f.id);
      setQueueData(data);
    } catch (err) {
      toast(err.message, 'err');
    } finally {
      setQueueLoading(false);
    }
  };

  const handleDelete = async () => {
    if (!delTarget) return;
    try {
      await API.deleteUser(delTarget.id);
      toast('Faculty removed.');
      setDelTarget(null);
      await loadData();
    } catch (err) {
      toast(err.message, 'err');
    }
  };

  const q = search.trim().toLowerCase();
  const avMap = new Map(av.map((x) => [x.faculty, x]));
  const queued = countBy(appts.filter(isActive), (a) => a.faculty);

  const base = facList.filter((f) => {
    const matchQ =
      !q ||
      `${f.name || f.first_name} ${f.cabin_number || ''} ${f.vtu_id || f.username}`
        .toLowerCase()
        .includes(q);
    const st = avMap.get(f.id)?.status || f.availability_status || 'OFFLINE';
    const matchSt = statusFilter === 'ALL' || st === statusFilter;
    return matchQ && matchSt;
  });

  const countStatus = (s) =>
    facList.filter((f) => {
      const st = avMap.get(f.id)?.status || f.availability_status || 'OFFLINE';
      return s === 'ALL' || st === s;
    }).length;

  return (
    <>
      <PageHeader
        title="Faculty directory"
        lead="Manage faculty members, VTU login IDs, Aadhaar credentials, and live queues."
      />

      <div className="toolbar">
        <div className="search">
          <Icon name="search" />
          <input
            className="input"
            type="search"
            placeholder="Search name, VTU ID, or cabin"
            aria-label="Search faculty"
            value={search}
            onChange={(e) => setSearch(e.target.value)}
          />
        </div>

        <div className="filters">
          <button
            className="pill"
            aria-pressed={statusFilter === 'ALL'}
            onClick={() => setStatusFilter('ALL')}
          >
            All <b>{facList.length}</b>
          </button>
          {STATUS_ORDER.map((s) => (
            <button
              key={s}
              className="pill"
              aria-pressed={statusFilter === s}
              onClick={() => setStatusFilter(s)}
            >
              <Lamp status={s} />
              {STATUS[s].label} <b>{countStatus(s)}</b>
            </button>
          ))}
        </div>

        <button
          className="btn primary"
          onClick={handleOpenAdd}
          style={{ marginLeft: 'auto', display: 'inline-flex', alignItems: 'center', gap: 6 }}
        >
          <Icon name="plus" size={16} /> Add Faculty
        </button>
      </div>

      {loading ? (
        <div className="skeleton" style={{ height: 320 }} />
      ) : base.length ? (
        <div className="table-wrap">
          <table>
            <thead>
              <tr>
                <th>Faculty Name</th>
                <th>VTU ID</th>
                <th>Aadhaar Number</th>
                <th>Cabin</th>
                <th>Status</th>
                <th>In queue</th>
                <th>Actions</th>
              </tr>
            </thead>
            <tbody>
              {base.map((f) => {
                const st = avMap.get(f.id)?.status || f.availability_status || 'OFFLINE';
                const msg = avMap.get(f.id)?.message;
                const aadhaarFmt = f.aadhaar_number
                  ? f.aadhaar_number.replace(/(\d{4})(\d{4})(\d{4})/, '$1 $2 $3')
                  : 'Not set';

                return (
                  <tr key={f.id}>
                    <td>
                      <b>{f.name || f.first_name}</b>
                      <span className="sub">{f.designation || 'Faculty'}</span>
                    </td>
                    <td>
                      <code>{f.vtu_id || f.username}</code>
                    </td>
                    <td>
                      <code>{aadhaarFmt}</code>
                    </td>
                    <td className="nowrap">{f.cabin_number || 'Not set'}</td>
                    <td>
                      <span className="st-inline">
                        <Lamp status={st} />
                        {statusMeta(st).label}
                      </span>
                      {msg && <span className="sub">{msg}</span>}
                    </td>
                    <td>{queued[f.id] || 0}</td>
                    <td>
                      <div className="row-acts" style={{ display: 'flex', gap: 6 }}>
                        <button
                          className="btn sm"
                          onClick={() => handleOpenQueue(f)}
                          title="View queue"
                        >
                          Queue
                        </button>
                        <button
                          className="btn sm"
                          onClick={() => handleOpenEdit(f)}
                          title="Edit faculty"
                        >
                          <Icon name="pencil" size={14} /> Edit
                        </button>
                        <button
                          className="btn sm no"
                          onClick={() => setDelTarget(f)}
                          title="Delete faculty"
                        >
                          <Icon name="trash" size={14} />
                        </button>
                      </div>
                    </td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>
      ) : (
        <div className="empty">
          <h3>No faculty match</h3>
          <p>Clear the search or pick another filter.</p>
        </div>
      )}

      {/* Add Faculty Modal */}
      <Modal
        open={addModalOpen}
        onClose={() => setAddModalOpen(false)}
        title="Add Faculty"
      >
        <p className="muted small">
          New faculty can immediately sign in using their VTU ID and Aadhaar number.
        </p>
        <form onSubmit={handleSaveAdd} style={{ marginTop: 14 }}>
          {addError && <div className="form-error">{addError}</div>}

          <div className="field">
            <label htmlFor="f-name">Teacher Name</label>
            <input
              className="input"
              id="f-name"
              placeholder="e.g. Dr. Demian A. D’Mello"
              value={addForm.name}
              onChange={(e) => setAddForm({ ...addForm, name: e.target.value })}
              required
            />
          </div>

          <div className="field">
            <label htmlFor="f-vtu">VTU ID (Login ID)</label>
            <input
              className="input"
              id="f-vtu"
              placeholder="e.g. 4CBCS0003227"
              value={addForm.vtu_id}
              onChange={(e) => setAddForm({ ...addForm, vtu_id: e.target.value })}
              required
            />
          </div>

          <div className="field">
            <label htmlFor="f-aadhaar">12-digit Aadhaar Number (Login Password)</label>
            <input
              className="input"
              id="f-aadhaar"
              placeholder="e.g. 160278660114"
              maxLength={14}
              value={addForm.aadhaar_number}
              onChange={(e) => setAddForm({ ...addForm, aadhaar_number: e.target.value })}
              required
            />
          </div>

          <div className="field">
            <label htmlFor="f-desig">Designation</label>
            <input
              className="input"
              id="f-desig"
              placeholder="e.g. Professor, Assistant Professor"
              value={addForm.designation}
              onChange={(e) => setAddForm({ ...addForm, designation: e.target.value })}
            />
          </div>

          <div className="field">
            <label htmlFor="f-cabin">Cabin Number</label>
            <input
              className="input"
              id="f-cabin"
              placeholder="e.g. CSE-105"
              value={addForm.cabin_number}
              onChange={(e) => setAddForm({ ...addForm, cabin_number: e.target.value })}
            />
          </div>

          <div className="field">
            <label htmlFor="f-dept">Department</label>
            <input
              className="input"
              id="f-dept"
              value={addForm.department}
              onChange={(e) => setAddForm({ ...addForm, department: e.target.value })}
            />
          </div>

          <div className="modal-actions">
            <button
              type="button"
              className="btn"
              onClick={() => setAddModalOpen(false)}
            >
              Cancel
            </button>
            <button className="btn primary" type="submit" disabled={addSaving}>
              {addSaving ? 'Saving...' : 'Save Faculty'}
            </button>
          </div>
        </form>
      </Modal>

      {/* Edit Faculty Modal */}
      <Modal
        open={!!editTarget}
        onClose={() => setEditTarget(null)}
        title="Edit Faculty"
      >
        <p className="muted small">
          Update details or change Aadhaar number to reset login password.
        </p>
        <form onSubmit={handleSaveEdit} style={{ marginTop: 14 }}>
          {editError && <div className="form-error">{editError}</div>}

          <div className="field">
            <label htmlFor="fe-name">Teacher Name</label>
            <input
              className="input"
              id="fe-name"
              value={editForm.name}
              onChange={(e) => setEditForm({ ...editForm, name: e.target.value })}
              required
            />
          </div>

          <div className="field">
            <label htmlFor="fe-vtu">VTU ID (Login ID)</label>
            <input
              className="input"
              id="fe-vtu"
              value={editForm.vtu_id}
              onChange={(e) => setEditForm({ ...editForm, vtu_id: e.target.value })}
              required
            />
          </div>

          <div className="field">
            <label htmlFor="fe-aadhaar">
              12-digit Aadhaar Number (Leave blank to keep password unchanged)
            </label>
            <input
              className="input"
              id="fe-aadhaar"
              placeholder={
                editTarget?.aadhaar_number
                  ? `Current: ${editTarget.aadhaar_number}`
                  : 'Enter 12 digits to set password'
              }
              maxLength={14}
              value={editForm.aadhaar_number}
              onChange={(e) => setEditForm({ ...editForm, aadhaar_number: e.target.value })}
            />
          </div>

          <div className="field">
            <label htmlFor="fe-desig">Designation</label>
            <input
              className="input"
              id="fe-desig"
              value={editForm.designation}
              onChange={(e) => setEditForm({ ...editForm, designation: e.target.value })}
            />
          </div>

          <div className="field">
            <label htmlFor="fe-cabin">Cabin Number</label>
            <input
              className="input"
              id="fe-cabin"
              value={editForm.cabin_number}
              onChange={(e) => setEditForm({ ...editForm, cabin_number: e.target.value })}
            />
          </div>

          <div className="field">
            <label htmlFor="fe-dept">Department</label>
            <input
              className="input"
              id="fe-dept"
              value={editForm.department}
              onChange={(e) => setEditForm({ ...editForm, department: e.target.value })}
            />
          </div>

          <div className="modal-actions">
            <button
              type="button"
              className="btn"
              onClick={() => setEditTarget(null)}
            >
              Cancel
            </button>
            <button className="btn primary" type="submit" disabled={editSaving}>
              {editSaving ? 'Saving...' : 'Save Changes'}
            </button>
          </div>
        </form>
      </Modal>

      {/* Live Queue Modal */}
      <Modal
        open={!!queueModalFaculty}
        onClose={() => setQueueModalFaculty(null)}
        title={queueModalFaculty?.name || queueModalFaculty?.first_name || 'Faculty Queue'}
        wide
      >
        <p className="muted small">
          {queueData?.queue_length || 0} in queue, first come first served.
        </p>
        {queueLoading ? (
          <div className="skeleton" style={{ height: 160, marginTop: 16 }} />
        ) : (
          <ol className="queue-list" style={{ marginTop: 16 }}>
            {queueData?.queue && queueData.queue.length ? (
              queueData.queue.map((a) => (
                <li
                  key={a.id}
                  className="q-row"
                  style={{ gridTemplateColumns: '44px 1fr auto' }}
                >
                  <div className="q-num">{a.queue_position}</div>
                  <div className="q-who">
                    <b>{a.student_name || a.student_username}</b>
                    <span>
                      {a.student_username}, {fmtDateTime(a.requested_time)}
                    </span>
                  </div>
                  <ApptChip status={a.status} />
                </li>
              ))
            ) : (
              <li>
                <div className="empty">
                  <h3>Queue is empty</h3>
                  <p>Nobody is waiting for this faculty member.</p>
                </div>
              </li>
            )}
          </ol>
        )}
        <div className="modal-actions">
          <button
            type="button"
            className="btn"
            onClick={() => setQueueModalFaculty(null)}
          >
            Close
          </button>
        </div>
      </Modal>

      {/* Confirm Delete Modal */}
      <ConfirmModal
        open={!!delTarget}
        title="Remove Faculty?"
        message={`Delete ${delTarget?.name || delTarget?.first_name} (${delTarget?.vtu_id || delTarget?.username})? This will delete their account and availability record.`}
        confirmText="Delete"
        danger
        onConfirm={handleDelete}
        onClose={() => setDelTarget(null)}
      />
    </>
  );
}
