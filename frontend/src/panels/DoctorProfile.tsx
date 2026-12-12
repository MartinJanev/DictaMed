import { doctors, assignment, ROLE, ROLE_NEEDS, type Assignment } from "../doctors";
import "./DoctorProfile.css";

interface Props {
  value: Assignment | null; // null: no doctor chosen; the export then asks for a typed name
  onChange: (next: Assignment | null) => void;
}

export default function DoctorProfile({ value, onChange }: Props) {
  const doctor = value ? doctors.find(d => d.id === value.doctorId) : undefined;
  const site = value ? doctor?.institutions.find(s => s.name === value.institution) : undefined;
  return (
    <section className="dm-profile" aria-label="Демо профил на лекар">
      <div className="dm-profile-top">
        <span className="dm-profile-mark" aria-hidden="true">
          <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8">
            <circle cx="12" cy="7" r="4" /><path d="M4 21v-2a8 7 0 0 1 16 0v2" />
          </svg>
        </span>
        <div>
          {doctor
            ? <><strong>{doctor.name}</strong>
                <small>{ROLE[doctor.role]} · {doctor.specialty} · {doctor.license} · {doctor.city}</small>
                <small>За извоз: {ROLE_NEEDS[doctor.role]}.</small></>
            : <><strong>Не е избран лекар</strong><small>Изберете демо профил или внесете име при извоз.</small></>}
        </div>
        <span className="dm-profile-demo">Демо профил, не автентикација</span>
      </div>
      <div className="dm-profile-fields">
        <label>Лекар
          <select value={doctor?.id ?? ""} onChange={e => {
            const d = doctors.find(x => x.id === e.target.value);
            onChange(d ? assignment(d) : null);
          }}>
            <option value="">— изберете —</option>
            {doctors.map(d => <option key={d.id} value={d.id}>{d.name}</option>)}
          </select>
        </label>
        <label>Установа
          <select disabled={!doctor} value={site?.name ?? ""}
            onChange={e => doctor && onChange(assignment(doctor, doctor.institutions[e.target.selectedIndex]))}>
            {!doctor && <option value="">—</option>}
            {doctor?.institutions.map(s => <option key={s.name}>{s.name}</option>)}
          </select>
        </label>
        <label>Одделение
          <select disabled={!value} value={value?.department ?? ""}
            onChange={e => value && onChange({ ...value, department: e.target.value })}>
            {!value && <option value="">—</option>}
            {site?.departments.map(d => <option key={d}>{d}</option>)}
          </select>
        </label>
      </div>
    </section>
  );
}
