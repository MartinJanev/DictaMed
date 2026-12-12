// Synthetic identities only. A selection is scoped to the current browser page.
export interface Doctor {
  id: string;
  name: string;
  specialty: string;
  license: string;
  city: string;
  institutions: { name: string; departments: string[] }[];
}

export const doctors: Doctor[] = [
  {
    id: "DOC-0001", name: "д-р Ива Мирчевска", specialty: "Пулмологија",
    license: "DEMO-10001", city: "Скопје",
    institutions: [
      { name: "Демо клинички центар", departments: ["Пулмологија", "Респираторна амбуланта"] },
      { name: "Демо поликлиника Север", departments: ["Белодробни заболувања"] },
    ],
  },
  {
    id: "DOC-0002", name: "д-р Ана Петровска", specialty: "Кардиологија",
    license: "DEMO-10002", city: "Скопје",
    institutions: [
      { name: "Демо клинички центар", departments: ["Кардиологија", "Кардиолошка амбуланта"] },
      { name: "Демо болница Исток", departments: ["Неинвазивна кардиологија"] },
    ],
  },
  {
    id: "DOC-0003", name: "д-р Бојан Димов", specialty: "Општа медицина",
    license: "DEMO-10003", city: "Скопје",
    institutions: [
      { name: "Демо здравствен дом", departments: ["Општа медицина", "Дежурна амбуланта"] },
      { name: "Демо поликлиника Север", departments: ["Семејна медицина"] },
    ],
  },
];

export interface Assignment {
  doctorId: string;
  institution: string;
  department: string;
}

export function assignment(doctor: Doctor, institution = doctor.institutions[0]): Assignment {
  return { doctorId: doctor.id, institution: institution.name, department: institution.departments[0] };
}

// Keep the existing /export contract. Refuse stale combinations after a profile change.
export function approvalLine(value: Assignment): string {
  const doctor = doctors.find(d => d.id === value.doctorId);
  const site = doctor?.institutions.find(s => s.name === value.institution);
  if (!doctor || !site?.departments.includes(value.department)) return "";
  return [doctor.name, doctor.id, doctor.license].join(" · ") + "\n"
    + [value.department, site.name, doctor.city].join(" · ");
}
