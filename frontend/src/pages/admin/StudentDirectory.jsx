import React, { useEffect, useState } from 'react';
import { API } from '../../api/endpoints';
import { Icon } from '../../components/Icons';
import { PageHeader } from '../../components/Layout';
import { ConfirmModal, Modal } from '../../components/Modal';
import { useToast } from '../../components/Toast';

export function StudentDirectory() {
  const [students, setStudents] = useState([]);
  const [loading, setLoading] = useState(true);
  const [search, setSearch] = useState('');
  const [semFilter, setSemFilter] = useState('ALL');
  const [sectionFilter, setSectionFilter] = useState('ALL');

  // Modal states
  const [addModalOpen, setAddModalOpen] = useState(false);
  const [addForm, setAddForm] = useState({
    name: '',
    usn: '',
    aadhaar_number: '',
    sem: 5,
    section: 'A',
    department: 'Computer Science & Engineering',
  });
  const [addError, setAddError] = useState('');
  const [addSaving, setAddSaving] = useState(false);

  const [editTarget, setEditTarget] = useState(null);
  const [editForm, setEditForm] = useState({
    name: '',
    usn: '',
    aadhaar_number: '',
    sem: 5,
    section: 'A',
    department: '',
  });
  const [editError, setEditError] = useState('');
  const [editSaving, setEditSaving] = useState(false);

  const [delTarget, setDelTarget] = useState(null);
  const toast = useToast();

  const loadStudents = async () => {
    try {
      const data = await API.users({ role: 'STUDENT' });
      setStudents(data || []);
    } catch (err) {
      toast(err.message, 'err');
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    loadStudents();
  }, []);

  const handleOpenAdd = () => {
    setAddForm({
      name: '',
      usn: '',
      aadhaar_number: '',
      sem: 5,
      section: 'A',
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
        role: 'STUDENT',
        name: addForm.name.trim(),
        usn: addForm.usn.trim().toUpperCase(),
        aadhaar_number: addForm.aadhaar_number.trim(),
        sem: Number(addForm.sem),
        section: addForm.section,
        department: addForm.department.trim() || 'Computer Science & Engineering',
      });
      toast('Student added successfully.');
      setAddModalOpen(false);
      await loadStudents();
    } catch (err) {
      setAddError(err.message);
    } finally {
      setAddSaving(false);
    }
  };

  const handleOpenEdit = (s) => {
    setEditTarget(s);
    setEditForm({
      name: s.name || s.first_name || '',
      usn: s.username || s.usn || '',
      aadhaar_number: '',
      sem: s.sem || 5,
      section: s.section || '',
      department: s.department || 'Computer Science & Engineering',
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
        usn: editForm.usn.trim().toUpperCase(),
        sem: Number(editForm.sem),
        section: editForm.section,
        department: editForm.department.trim() || 'Computer Science & Engineering',
      };
      if (editForm.aadhaar_number.trim()) {
        payload.aadhaar_number = editForm.aadhaar_number.trim();
      }
      await API.updateUser(editTarget.id, payload);
      toast('Student updated successfully.');
      setEditTarget(null);
      await loadStudents();
    } catch (err) {
      setEditError(err.message);
    } finally {
      setEditSaving(false);
    }
  };

  const handleDelete = async () => {
    if (!delTarget) return;
    try {
      await API.deleteUser(delTarget.id);
      toast('Student removed.');
      setDelTarget(null);
      await loadStudents();
    } catch (err) {
      toast(err.message, 'err');
    }
  };

  const q = search.trim().toLowerCase();
  const base = students.filter((s) => {
    const matchQ =
      !q ||
      `${s.name || s.first_name} ${s.username} ${s.usn || ''}`
        .toLowerCase()
        .includes(q);
    const matchSem = semFilter === 'ALL' || String(s.sem) === semFilter;
    const matchSection = sectionFilter === 'ALL' || (s.section || '') === sectionFilter;
    return matchQ && matchSem && matchSection;
  });

  const sems = ['ALL', '1', '2', '3', '4', '5', '6', '7', '8'];
  const countSem = (sem) =>
    sem === 'ALL'
      ? students.length
      : students.filter((s) => String(s.sem) === sem).length;

  return (
    <>
      <PageHeader
        title="Student directory"
        lead="Manage enrolled students, USN login credentials, Aadhaar passwords, and semesters."
      />

      <div className="toolbar">
        <div className="search">
          <Icon name="search" />
          <input
            className="input"
            type="search"
            placeholder="Search by student name or USN"
            aria-label="Search students"
            value={search}
            onChange={(e) => setSearch(e.target.value)}
          />
        </div>

        <div className="filters">
          {sems.map((sem) => (
            <button
              key={sem}
              className="pill"
              aria-pressed={semFilter === sem}
              onClick={() => setSemFilter(sem)}
            >
              {sem === 'ALL' ? 'All' : `Sem ${sem}`} <b>{countSem(sem)}</b>
            </button>
          ))}
        </div>

        <div className="filters" role="group" aria-label="Filter by section">
          {['ALL', 'A', 'B', 'C'].map((section) => (
            <button
              key={section}
              className="pill"
              aria-pressed={sectionFilter === section}
              onClick={() => setSectionFilter(section)}
            >
              {section === 'ALL' ? 'All Sections' : `Section ${section}`}
              <b>{section === 'ALL' ? students.length : students.filter((x) => (x.section || '') === section).length}</b>
            </button>
          ))}
        </div>

        <button
          className="btn primary"
          onClick={handleOpenAdd}
          style={{ marginLeft: 'auto', display: 'inline-flex', alignItems: 'center', gap: 6 }}
        >
          <Icon name="plus" size={16} /> Add Student
        </button>
      </div>

      {loading ? (
        <div className="skeleton" style={{ height: 320 }} />
      ) : base.length ? (
        <div className="table-wrap">
          <table>
            <thead>
              <tr>
                <th>Student Name</th>
                <th>USN (Login ID)</th>
                <th>Aadhaar Number (Password)</th>
                <th>Semester</th>
                <th>Section</th>
                <th>Department</th>
                <th>Actions</th>
              </tr>
            </thead>
            <tbody>
              {base.map((s) => {
                const aadhaarFmt = s.aadhaar_number
                  ? s.aadhaar_number.replace(/(\d{4})(\d{4})(\d{4})/, '$1 $2 $3')
                  : 'Not set';

                return (
                  <tr key={s.id}>
                    <td>
                      <b>{s.name || s.first_name}</b>
                    </td>
                    <td>
                      <code>{s.username || s.usn}</code>
                    </td>
                    <td>
                      <code>{aadhaarFmt}</code>
                    </td>
                    <td>
                      <span className="chip ap-approved">Semester {s.sem || '5'}</span>
                    </td>
                    <td>
                      <span className="chip">{s.section ? `Section ${s.section}` : 'Not assigned'}</span>
                    </td>
                    <td>{s.department || 'Computer Science & Engineering'}</td>
                    <td>
                      <div className="row-acts" style={{ display: 'flex', gap: 6 }}>
                        <button
                          className="btn sm"
                          onClick={() => handleOpenEdit(s)}
                          title="Edit student"
                        >
                          <Icon name="pencil" size={14} /> Edit
                        </button>
                        <button
                          className="btn sm no"
                          onClick={() => setDelTarget(s)}
                          title="Delete student"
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
          <h3>No students match</h3>
          <p>Clear the search, pick another semester, or add a student.</p>
        </div>
      )}

      {/* Add Student Modal */}
      <Modal
        open={addModalOpen}
        onClose={() => setAddModalOpen(false)}
        title="Add Student"
      >
        <p className="muted small">
          New students can immediately sign in using their USN and Aadhaar number.
        </p>
        <form onSubmit={handleSaveAdd} style={{ marginTop: 14 }}>
          {addError && <div className="form-error">{addError}</div>}

          <div className="field">
            <label htmlFor="s-name">Full Name</label>
            <input
              className="input"
              id="s-name"
              placeholder="e.g. Rahul Sharma"
              value={addForm.name}
              onChange={(e) => setAddForm({ ...addForm, name: e.target.value })}
              required
            />
          </div>

          <div className="field">
            <label htmlFor="s-usn">USN (Login ID)</label>
            <input
              className="input"
              id="s-usn"
              placeholder="e.g. 4CB24CS099"
              value={addForm.usn}
              onChange={(e) => setAddForm({ ...addForm, usn: e.target.value })}
              required
            />
          </div>

          <div className="field">
            <label htmlFor="s-aadhaar">12-digit Aadhaar Number (Login Password)</label>
            <input
              className="input"
              id="s-aadhaar"
              placeholder="e.g. 015881399869"
              maxLength={14}
              value={addForm.aadhaar_number}
              onChange={(e) => setAddForm({ ...addForm, aadhaar_number: e.target.value })}
              required
            />
          </div>

          <div className="field">
            <label htmlFor="s-sem">Semester</label>
            <select
              className="input"
              id="s-sem"
              value={addForm.sem}
              onChange={(e) => setAddForm({ ...addForm, sem: Number(e.target.value) })}
              required
            >
              {[1, 2, 3, 4, 5, 6, 7, 8].map((n) => (
                <option key={n} value={n}>
                  Semester {n}
                </option>
              ))}
            </select>
          </div>
          <div className="field">
            <label htmlFor="s-section">Section</label>
            <select id="s-section" className="input" value={addForm.section} onChange={(e) => setAddForm({ ...addForm, section: e.target.value })}>
              <option value="">Not assigned</option><option value="A">A</option><option value="B">B</option><option value="C">C</option>
            </select>
          </div>

          <div className="field">
            <label htmlFor="s-dept">Department</label>
            <input
              className="input"
              id="s-dept"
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
              {addSaving ? 'Saving...' : 'Save Student'}
            </button>
          </div>
        </form>
      </Modal>

      {/* Edit Student Modal */}
      <Modal
        open={!!editTarget}
        onClose={() => setEditTarget(null)}
        title="Edit Student"
      >
        <p className="muted small">
          Update details or change Aadhaar number to reset login password.
        </p>
        <form onSubmit={handleSaveEdit} style={{ marginTop: 14 }}>
          {editError && <div className="form-error">{editError}</div>}

          <div className="field">
            <label htmlFor="se-name">Full Name</label>
            <input
              className="input"
              id="se-name"
              value={editForm.name}
              onChange={(e) => setEditForm({ ...editForm, name: e.target.value })}
              required
            />
          </div>

          <div className="field">
            <label htmlFor="se-usn">USN (Login ID)</label>
            <input
              className="input"
              id="se-usn"
              value={editForm.usn}
              onChange={(e) => setEditForm({ ...editForm, usn: e.target.value })}
              required
            />
          </div>

          <div className="field">
            <label htmlFor="se-aadhaar">
              12-digit Aadhaar Number (Leave blank to keep password unchanged)
            </label>
            <input
              className="input"
              id="se-aadhaar"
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
            <label htmlFor="se-sem">Semester</label>
            <select
              className="input"
              id="se-sem"
              value={editForm.sem}
              onChange={(e) => setEditForm({ ...editForm, sem: Number(e.target.value) })}
              required
            >
              {[1, 2, 3, 4, 5, 6, 7, 8].map((n) => (
                <option key={n} value={n}>
                  Semester {n}
                </option>
              ))}
            </select>
          </div>
          <div className="field">
            <label htmlFor="se-section">Section</label>
            <select id="se-section" className="input" value={editForm.section} onChange={(e) => setEditForm({ ...editForm, section: e.target.value })}>
              <option value="">Not assigned</option><option value="A">A</option><option value="B">B</option><option value="C">C</option>
            </select>
          </div>

          <div className="field">
            <label htmlFor="se-dept">Department</label>
            <input
              className="input"
              id="se-dept"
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

      {/* Confirm Delete Modal */}
      <ConfirmModal
        open={!!delTarget}
        title="Remove Student?"
        message={`Delete ${delTarget?.name || delTarget?.first_name} (${delTarget?.username || delTarget?.usn})? This will cancel their active appointments.`}
        confirmText="Delete"
        danger
        onConfirm={handleDelete}
        onClose={() => setDelTarget(null)}
      />
    </>
  );
}
