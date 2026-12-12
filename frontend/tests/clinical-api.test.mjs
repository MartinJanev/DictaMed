import { test } from "node:test"
import assert from "node:assert/strict"
import { blank, exportFile, generate, verify } from "../src/clinical/services.ts"

const signal = new AbortController().signal
const manual = { transcript:"Сатурација 98%.", report:{...blank, spo2:98}, role:"general" }

test("manual verification sends only this source, structured report and role to /verify", async t => {
  const facts = [{field:"spo2", value:98, status:"SUPPORTED", evidence:manual.transcript}]
  const fetch = t.mock.method(globalThis,"fetch",async (path,opts) => {
    assert.equal(path,"/verify")
    assert.equal(opts.signal,signal)
    assert.deepEqual(JSON.parse(opts.body),manual)
    return Response.json({facts})
  })
  assert.deepEqual(await verify(manual,signal),facts)
  assert.equal(fetch.mock.callCount(),1)
})
test("reject simulated responses in a patient encounter", async t => {
  t.mock.method(globalThis,"fetch",async () => Response.json({
    facts:[],source:"injected",report:blank,injected_error:true
  }))
  await assert.rejects(generate(manual.transcript,signal))
  await assert.rejects(verify(manual,signal))
})
test("409 and missing receipt do not return an exported report", async t => {
  const payload = {...manual, facts:[], acknowledged:[], patient:"Демо", doctor:"д-р Демо",
    source:"live", report_source:null, transcript_original:null}
  const responses = [
    Response.json({detail:"Поправете го нацртот."},{status:409}),
    new Response("no headers"),
    new Response("test docx",{headers:{"X-Report-Id":"DM-Test","X-SHA256":"f".repeat(64)}})
  ]
  t.mock.method(globalThis,"fetch",async path => {
    assert.equal(path,"/export")
    return responses.shift()
  })
  await assert.rejects(exportFile(payload,signal),/409/)
  await assert.rejects(exportFile(payload,signal),/Недостасува/)
  assert.equal((await exportFile(payload,signal)).id,"DM-Test")
})
