import { test } from "node:test";
import assert from "node:assert/strict";
import { needs, target } from "../src/need.ts";

const f = (field, status, reason = null) => ({ field, status, reason, value: null, unit: null, evidence: null, span: null });

test("a fact points at the report field the doctor edits", () => {
  assert.equal(target("symptoms[0]"), "symptoms");
  assert.equal(target("medications[0].frequency"), "medications[0].frequency");
  assert.equal(target("spo2"), "spo2");
  assert.equal(target("measurements"), "measurements");
});

test("what each field needs: fill (minimum), fix (contradiction / omission), check (doubt); worst wins", () => {
  const n = needs([
    f("temperature_c", "MISSING", "задолжително за извештај: температура"),
    f("spo2", "CONTRADICTED"),
    f("symptoms[0]", "REVIEW_REQUIRED"),
    f("symptoms", "MISSING", "симптом во транскриптот, а не во извештајот"),
    f("diagnosis", "SUPPORTED"),
    f("follow_up_days", "UNSUPPORTED"),
  ]);
  assert.equal(n.get("temperature_c"), "fill");
  assert.equal(n.get("spo2"), "fix");
  assert.equal(n.get("symptoms"), "fix"); // MISSING beats the doubt on the same field
  assert.equal(n.get("follow_up_days"), "check");
  assert.equal(n.has("diagnosis"), false);
});
