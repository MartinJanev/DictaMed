import assert from "node:assert/strict";
import test from "node:test";
import { approvalLine, assignment, doctors } from "../src/doctors.ts";

test("three distinct demo doctors and licences", () => {
  assert.equal(doctors.length, 3);
  for (const key of ["id", "license", "specialty"]) {
    assert.equal(new Set(doctors.map(d => d[key])).size, 3);
  }
});

for (const doctor of doctors) {
  test(doctor.id + " exports only a valid site and department", () => {
    assert.match(doctor.license, /^DEMO-/);
    for (const site of doctor.institutions) {
      const value = assignment(doctor, site);
      assert.equal(value.department, site.departments[0]);
      for (const department of site.departments) {
        const line = approvalLine({ ...value, department });
        assert.deepEqual(line.split("\n"), [
          [doctor.name, doctor.id, doctor.license].join(" · "),
          [department, site.name, doctor.city].join(" · "),
        ]);
      }
      assert.equal(approvalLine({ ...value, department: "invalid" }), "");
      assert.equal(approvalLine({ ...value, institution: "invalid" }), "");
      assert.equal(approvalLine({ ...value, doctorId: "invalid" }), "");
    }
  });
}
