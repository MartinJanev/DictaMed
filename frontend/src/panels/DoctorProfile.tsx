import { doctors, assignment, type Assignment } from "../doctors";
import "./DoctorProfile.css";

interface Props {
  value: Assignment;
  onChange: (next: Assignment) => void;
}

export default function DoctorProfile({ value, onChange }: Props) {
  const doctor = doctors.find(d => d.id === value.doctorId)!;
  const site = doctor.institutions.find(s => s.name === value.institution)!;
  return (
    <section className="dm-profile" aria-label="Демо профил на лекар">
      <div className="dm-profile-top">
        <span className="dm-profile-mark" aria-hidden="true">
          <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8">
            <circle cx="12" cy="7" r="4" /><path d="M4 21v-2a8 7 0 0 1 16 0v2" />
          </svg>
        </span>
        <div><strong>{doctor.name}</strong>
          <small>{doctor.specialty} · {doctor.license} · {doctor.city}</small>
        </div>
        <span className="dm-profile-demo">Демо профил, не автентикација</span>
      </div>
      <div className="dm-profile-fields">
        <label>Лекар
          <select value={doctor.id} onChange={e => onChange(assignment(doctors[e.target.selectedIndex]))}>
            {doctors.map(d => <option key={d.id} value={d.id}>{d.name}</option>)}
          </select>
        </label>
        <label>Установа
          <select value={site.name} onChange={e => onChange(assignment(doctor, doctor.institutions[e.target.selectedIndex]))}>
            {doctor.institutions.map(s => <option key={s.name}>{s.name}</option>)}
          </select>
        </label>
        <label>Одделение
          <select value={value.department} onChange={e => onChange({ ...value, department: e.target.value })}>
            {site.departments.map(d => <option key={d}>{d}</option>)}
          </select>
        </label>
      </div>
    </section>
  );
}
