import { test } from "node:test";
import assert from "node:assert/strict";
import { maskText, patientName, piiSpans } from "../src/pii.ts";

test("ЕМБГ (also split by Whisper) and phone are hidden; the name and clinical numbers stay", () => {
  const t = "Пациентот Марко Петровски, Ембик 0101980450012, има болка во градите три дена. Сатурација 98% Терапија 5 милиграми.";
  const m = maskText(t);
  assert.ok(m.includes("Марко Петровски") && !m.includes("0101980450012"));
  assert.ok(m.includes("Сатурација 98%") && m.includes("5 милиграми"));
  assert.ok(!maskText("ЕМБГ 0901958 453113, тел. 071 234 567").match(/\d{6}/));
});

test("spans keep the original offsets", () => {
  const t = "Пациентката Ана Стојанова, ЕМБГ 0101980450012, има главоболка.";
  const [[a, b]] = piiSpans(t);
  assert.equal(t.slice(a, b), "0101980450012");
});

test("patient name from the dictation, or null", () => {
  assert.equal(patientName("Пациентот Марко Петровски, Ембик 0101980450012, има болка."), "Марко Петровски");
  assert.equal(patientName("Пациентката Ана Стојанова има главоболка."), "Ана Стојанова");
  assert.equal(patientName("Пациентот има кашлица пет дена."), null);
});
