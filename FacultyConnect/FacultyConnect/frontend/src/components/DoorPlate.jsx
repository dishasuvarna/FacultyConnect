import React from 'react';
import { Icon } from './Icons';
import { ago, Lamp, statusMeta } from './StatusLamp';

export function DoorPlate({ faculty, flash = false, badge = null, actions = null }) {
  const st = statusMeta(faculty.status);
  const name = faculty.faculty_name || faculty.name || faculty.first_name || faculty.username;

  return (
    <article
      className={`plate ${faculty.status === 'OFFLINE' ? 'dim' : ''} ${flash ? 'flash' : ''}`}
      data-id={faculty.faculty || faculty.id}
    >
      <div className="plate-top">
        <span className="cabin">
          <Icon name="pin" size={14} />
          {faculty.cabin_number || 'Cabin not set'}
        </span>
        <span className="state">
          <Lamp status={faculty.status} />
          {st.label}
        </span>
      </div>
      <div className="plate-body">
        <h3>{name}</h3>
        <div className="role">{faculty.designation || faculty.department || 'Faculty'}</div>
        {faculty.message ? (
          <div className="plate-note">{faculty.message}</div>
        ) : (
          <div className="plate-note none">{st.hint}</div>
        )}
        {badge}
      </div>
      <div className="plate-foot">
        <small>Updated {ago(faculty.updated_at)}</small>
        {actions}
      </div>
    </article>
  );
}
