import { test } from "node:test"
import assert from "node:assert/strict"
import { provider, search, start, requestScope, approvedHistory } from "../src/clinical/workspace.ts"
import patients from "../src/clinical/patients.json" with {type:"json"}
import documents from "../src/clinical/documents.json" with {type:"json"}
import { doctors, assignment } from "../src/doctors.ts"

test("summaries and dated measurements never use drafts", () => {
  const first = documents[0]
  const {history,measurements} = approvedHistory([first,{...first,status:"DRAFT",id:"new"}])
  assert.deepEqual(history,[first])
  assert.ok(measurements.length)
  assert.ok(measurements.every(({o,d}) => o.unit && d.date && d.source && d.id===first.id))
})

test("search by name and id, isolate history including conflicting encounter links", () => {
  assert.equal(search(patients,"мила")[0],patients[0])
  assert.equal(search(patients," demo-02 ")[0],patients[1])
  const a = documents[0], b = {...a, patient_id:"DEMO-02"}
  assert.deepEqual(provider(patients,[a,b]).documents(a.patient_id),[])
  assert.ok(provider(patients,documents).documents(a.patient_id).every(d => d.patient_id===a.patient_id))
})
test("new encounters carry no previous draft or approval", () => {
  const create = p => start(p,doctors[0],assignment(doctors[0]))
  const a = create(patients[0]), b = create(patients[1])
  assert.notEqual(a.encounter_id,create(patients[0]).encounter_id)
  assert.notEqual(a.patient_id,b.patient_id)
  assert.equal(b.status,"NEW")
  assert.equal(b.report_reference,null)
})
test("late results and errors cannot escape a closed encounter", async () => {
  const scope = requestScope(), received = []
  for(const promise of [Promise.resolve("old"), Promise.reject(Error())]) {
    const pending = scope.run(()=>promise,x=>received.push(x),()=>received.push("error"))
    scope.cancel()
    await pending
  }
  assert.deepEqual(received,[])
})
