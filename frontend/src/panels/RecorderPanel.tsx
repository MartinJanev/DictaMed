// OWNER: Member 1 (Lamp)
import { useEffect, useState } from "react";
import type { Sample } from "../api";

interface Props {
  transcript: string;
  onTranscript: (t: string) => void;
}

export default function RecorderPanel({ transcript, onTranscript }: Props) {
  const [samples, setSamples] = useState<Sample[]>([]);

  useEffect(() => {
    fetch("/samples").then((r) => r.json()).then(setSamples);
  }, []);

  // TODO(Member 1): "Сними" button with MediaRecorder -> POST /transcribe (multipart field "audio").
  // TODO(Member 1): sample buttons should send samples/audio/DM_00x.wav through /transcribe.
  return (
    <section>
      <h2>Транскрипт</h2>
      <button disabled>Сними</button>
      {samples.map((s) => (
        <button key={s.id} onClick={() => onTranscript(s.reference_transcript)}>
          Пробај: {s.specialty}
        </button>
      ))}
      <p>{transcript}</p>
    </section>
  );
}
