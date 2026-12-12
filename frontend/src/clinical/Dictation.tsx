import { useRef, useState } from "react"
import type { Transcript } from "../api"
import RecorderPanel from "../panels/RecorderPanel"

// Keep patient navigation inert while the shared recorder owns the microphone.
// The recorder has no lifecycle callback for a pending microphone permission.
export default function Dictation({accept}:{accept:(t:Transcript)=>void}) {
  const dialog = useRef<HTMLDialogElement>(null)
  const session = useRef(0)
  const current = session.current
  const [open,setOpen] = useState(false)
  const [started,setStarted] = useState(false)
  function close() {
    const el = dialog.current
    if (!el || (started && !el.querySelector('[role="alert"],.dm-busy'))) return
    session.current++
    el.close()
    setOpen(false)
    setStarted(false)
  }
  return <>
    <button className="dm-btn" onClick={() => {
      setOpen(true)
      dialog.current?.showModal()
    }}>Отвори микрофон</button>
    <dialog ref={dialog} aria-label="Снимање диктат" onCancel={e => {e.preventDefault();close()}}>
      <div onClickCapture={e => {
        const button = (e.target as Element).closest("button")
        if (!button) return
        if (started && !button.classList.contains("dm-btn-danger")) {
          e.stopPropagation()
          return
        }
        setStarted(true)
      }}>
        {open && <RecorderPanel transcript="" onTranscript={(transcript,source) => {
          if (current !== session.current || !dialog.current?.open) return
          dialog.current?.close()
          setOpen(false)
          setStarted(false)
          accept({transcript,source:source ?? "live"})
        }}/>}
      </div>
      {started && <p>Завршете го снимањето и почекајте го одговорот. При грешка затворете го прозорецот.</p>}
      <button className="dm-btn" onClick={close}>Затвори микрофон</button>
    </dialog>
  </>
}
