import assert from "node:assert/strict";
import test from "node:test";
import { mentions, vocabulary } from "../src/terminology.ts";

test("exact local forms and Latin spelling", () => {
  for (const term of vocabulary) {
    for (const form of [...term.forms, term.scientific]) {
      const text = form.toUpperCase().replace(" ", "   ");
      const [found] = mentions(text);
      assert.equal(found.original, text);
      assert.equal(found.term.taxId, term.taxId);
    }
  }
});
test("negation and question stay in separate contexts", () => {
  const text = "Нема раст. Не е изолирана ешерихија коли. Дали е изолирана Escherichia coli?";
  const found = mentions(text);
  assert.equal(found.length, 2);
  assert.deepEqual(found.map(m => m.before + m.term.scientific + m.after),
    ["Не е изолирана Escherichia coli.", "Дали е изолирана Escherichia coli?"]);
  for (const m of found) assert.equal(text.slice(m.start, m.start + m.original.length), m.original);
});
test("reject partial names, symptom inferences and matches across lines", () => {
  for (const v of ["кашлица и температура", "Xешерихија коли", "ешерихија колон", "ешерихија\nколи",
    "псеудомонас", "Staphylococcus aureus2", "Pseudomonas aeruginoza"]) {
    assert.deepEqual(mentions(v), []);
  }
});
test("preserve source order and repeated mentions", () => {
  const found = mentions("Стафилококус ауреус, ешерихија коли. Повторно Ешерихија коли.");
  assert.deepEqual(found.map(m => m.term.taxId), [1280, 562, 562]);
});
