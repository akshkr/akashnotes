# Voice & Realtime Agents

Ask Atlas a question out loud, and it can stay silent for over 3 seconds before it speaks. An on-call maintainer asks what ORB-1202 means while driving to work. On a call, that much silence sounds like a dropped line.

## The big picture

```mermaid
flowchart TD
    Q["Spoken question"] -->|"chained"| S1["Transcribe: speech to text"]
    S1 -->|"transcript"| S2["Text model writes the answer"]
    S2 -->|"answer text"| S3["Speak: text to speech"]
    S3 --> E["Atlas starts talking"]
    Q -->|"speech-to-speech"| R["Realtime model hears and replies"]
    R -->|"audio chunks"| E
```

A **chained pipeline** runs three models in a row, and each one waits for the last. **Speech-to-speech** is one model that hears audio and answers in audio, so two hops disappear. The number users feel is **time to first audio**: from the moment they stop talking to Atlas's first word. Chained is slower but every hop is text you can log and test; speech-to-speech is faster but harder to see into.

> **Coming from Software Engineering?** A chained pipeline is three services called in series, so latencies add hop by hop. Speech-to-speech is one long-lived WebSocket session that streams events both ways, closer to a game server than to REST.

## How it works

### 1. Where the seconds go

```mermaid
---
config:
  gantt:
    useWidth: 580
    leftPadding: 130
---
gantt
    title Until Atlas starts talking (illustrative)
    dateFormat x
    axisFormat %-S s
    tickInterval 1second
    section Chained, wait
    Transcribe            :a1, 0, 700
    Write the full answer :a2, 700, 3200
    First audio           :a3, 3200, 3500
    section Chained, stream
    Transcribe            :b1, 0, 700
    First sentence        :b2, 700, 2000
    First audio           :b3, 2000, 2300
    section Speech-to-speech
    Hear and reply        :c1, 0, 700
```

Waiting for each stage, Atlas is silent for 3.5 s. Streaming the answer, the way [Day 77](../Day_077_fastapi_serving/fastapi_serving.md)'s endpoint streams tokens, lets speech start on the first sentence: 2.3 s. The hops still add up; only removing them gets under a second.

### 2. A chained turn

The maintainer's question goes through all three hops (times illustrative):

| Stage | Model | Output | Time |
|---|---|---|---|
| Transcribe | `gpt-transcribe` | "What does ORB-1202 mean and how should I fix it?" | 0.7 s |
| Answer | `gpt-6-luna` | "ORB-1202 means the job's arguments are over max_payload_kb, 512 KB by default. Store the data elsewhere and pass a reference." | 2.5 s |
| Speak | `gpt-realtime-2.1-mini` | audio of that answer | 0.3 s to first audio |

Transcription is the [Day 14](../../Phase_2_Building_with_LLM_APIs/Day_014_multimodal_inputs/multimodal_inputs.md) call; pass `keywords=["ORB-1202"]`, or the code may come back as "orb twelve oh two". The answer step asks for two short spoken sentences with no lists or code, and turns reasoning off, because every reasoning token is silence. The speak step runs in a short Realtime session, since the old speech models (`tts-1`, `tts-1-hd`, `gpt-4o-mini-tts`) shut down on 2027-01-06.

### 3. Speech-to-speech with the Realtime API

```mermaid
sequenceDiagram
    participant A as Atlas client
    participant R as Realtime session
    A->>R: connect, model gpt-realtime-2.1
    A->>R: session.update with instructions, voice, tools
    loop every 100 ms of question audio
        A->>R: input_audio_buffer.append
    end
    A->>R: commit the audio, then response.create
    R-->>A: response.output_audio.delta, many
    R-->>A: response.output_audio_transcript.delta
    R-->>A: response.done
```

One WebSocket session stays open for the whole call. You send audio in small chunks; the model answers in audio chunks plus a text transcript of what it said. A session outputs audio or text, not both, so the transcript is your text record.

> **Watch out:** Realtime errors arrive as `error` events, not Python exceptions. A loop that waits only for `response.done` hangs forever after a bad request.

### 4. Turn-taking and interruption

```mermaid
stateDiagram-v2
    state "Listening" as L
    state "User speaking" as U
    state "Atlas thinking" as T
    state "Atlas speaking" as S
    [*] --> L
    L --> U: speech starts
    U --> T: the turn ends
    T --> S: first audio chunk
    S --> L: response.done
    S --> U: barge-in, cancel and truncate
```

On a live call nobody presses "send". **Turn detection** decides when the user has finished. `server_vad` waits for a pause; `semantic_vad` also judges whether the sentence sounds done, so "my workers are, um" doesn't end the turn. **Barge-in** is the user talking over Atlas. Stop playback and send `response.cancel`, then cut Atlas's answer at the point playback stopped (`conversation.item.truncate`), so the model doesn't think the user heard the rest.

### 5. Tools in a voice agent

Tools work like the [Day 35 tool loop](../../Phase_4_Tools_and_MCP/Day_035_function_calling/function_calling.md), over events: the model emits a function call, and you send back a `function_call_output` item. Voice adds three rules:

| Rule | Why, on a call |
|---|---|
| Keep tools fast, or say a short line first | A tool call is silence too |
| Say sources as page names: "see the error codes page" | A URL or "[3]" makes no sense aloud |
| Run only read-only tools on a spoken request | Speech gets misheard; an action waits for a spoken "yes" and [Day 55](../../Phase_6_Agents/Day_055_human_in_the_loop/human_in_the_loop.md)'s approval |

## When to use it

| | Chained | Speech-to-speech |
|---|---|---|
| Time to first audio | adds up per hop: 2.3–3.5 s above | one hop: under a second above |
| What you can log and test | text at every hop; your evals run on it | audio and events; transcripts are a side log |
| Which model answers | any text model, with your whole RAG pipeline | Realtime models only |
| Interruptions and tone | harder; turn by turn | built in: turn detection, barge-in |

Start chained when correctness and evals matter more than feel, such as voicemail-style questions. Move to speech-to-speech for live, hands-free calls; the same read-only tools can serve both.

## The code

One chained turn on an audio file, timing each stage. Make `question.wav` first. On macOS, run `say -o question.wav --data-format=LEI16@24000 "What does ORB-1202 mean and how should I fix it?"`. On Linux, use `espeak-ng -w question.wav "…"`, or record the question on your phone.

```python
# script_id: day_081_voice_realtime/chained_turn
# run: needs key · uv add "openai[realtime]"
import base64, os, time, wave
from openai import OpenAI

MODEL = os.environ.get("ATLAS_MODEL", "gpt-6-luna")
VOICE_MODEL = "gpt-realtime-2.1-mini"  # speaks text in a Realtime session
PCM = {"type": "audio/pcm", "rate": 24000}  # 24 kHz, 16-bit, mono
DOC = ("ORB-1202 PayloadTooLarge. Cause: the arguments, or a Flow step "
       "result, are over [limits] max_payload_kb (default 512). "
       "Fix: store large data elsewhere and pass a reference.")
# stand-in: one Orbit doc section typed in; Day 28 retrieves the real one
client = OpenAI()

def transcribe(path):
    with open(path, "rb") as f:
        return client.audio.transcriptions.create(
            model="gpt-transcribe", file=f, keywords=["Orbit", "ORB-1202"]).text

def answer(question):
    return client.responses.create(
        model=MODEL, reasoning={"effort": "none"},  # reasoning is silence
        instructions="Answer in 2 short spoken sentences, from the doc "
                     "only. No lists, code or markdown.",
        input=f"Doc: {DOC}\n\nQuestion: {question}").output_text

def speak(text):  # reads text aloud into answer.wav; returns s to first audio
    start, first, audio = time.perf_counter(), None, bytearray()
    with client.realtime.connect(model=VOICE_MODEL) as conn:
        conn.session.update(session={
            "type": "realtime", "output_modalities": ["audio"],
            "audio": {"output": {"voice": "marin", "format": PCM}}})
        conn.response.create(response={
            "conversation": "none",  # keep it out of the session history
            "instructions": "Read the user's text aloud, word for word.",
            "input": [{"type": "message", "role": "user",
                       "content": [{"type": "input_text", "text": text}]}]})
        for event in conn:
            if event.type == "response.output_audio.delta":
                first = first or time.perf_counter() - start
                audio += base64.b64decode(event.delta)
            elif event.type == "error":  # errors arrive as events
                raise RuntimeError(event.error.message)
            elif event.type == "response.done":
                break
    with wave.open("answer.wav", "wb") as out:
        out.setparams((1, 2, 24000, 0, "NONE", "none"))  # mono, 16-bit
        out.writeframes(bytes(audio))
    return first

t0 = time.perf_counter()
heard = transcribe("question.wav")
t1 = time.perf_counter()
reply = answer(heard)
t2 = time.perf_counter()
first_audio = speak(reply)
print(f"heard:  {heard}\nanswer: {reply}")
print(f"transcribe {t1 - t0:.1f} s | answer {t2 - t1:.1f} s | "
      f"speak {first_audio:.1f} s to first audio")
print(f"silence before Atlas speaks: {t2 - t0 + first_audio:.1f} s")
```

```text
Output pending: filled from a recorded run.
```

What to look for: the last line is the number users feel, and transcribe plus answer usually make most of it. The speak time includes opening the WebSocket, which a real voice agent does once per call, not once per turn.

Cost: about a cent or less per turn (illustrative): `gpt-transcribe` is $0.0045 a minute, and `gpt-realtime-2.1-mini` audio out is $20 per 1M tokens (prices as of 2026-11; verify at [the pricing page](https://developers.openai.com/api/docs/pricing)).

## Quick check

```toy quiz
{"questions": [
  {"q": "A chained voice agent stays silent for 3.5 s before it speaks, and most of that is the model writing its full answer. What helps most?",
   "options": ["A faster transcription model", "Stream the answer and start speaking at the first full sentence", "A bigger text model"],
   "answer": 1, "why": "Speech can start once one sentence exists, so the wait for the rest of the answer drops out of the silence."},
  {"q": "A user talks over a voice agent mid-answer. On the next turn, the agent refers to advice the user never heard. What's the likely cause?",
   "options": ["The agent's answer wasn't cut at the point playback stopped", "Turn detection was set too eager", "The transcription model misheard the user"],
   "answer": 0, "why": "The server generated more audio than the user heard; truncating the answer at the played point keeps the model's record honest."},
  {"q": "A team needs every voice turn logged as text, scored by its existing evals, and answered by its own RAG pipeline. About 2 s of silence is fine. Which design fits?",
   "options": ["Speech-to-speech", "Chained: transcribe, answer, speak", "Either; they are the same"],
   "answer": 1, "why": "Chained keeps text at every hop and lets any text model answer; speech-to-speech trades that control for speed."}
]}
```

<details><summary>Go deeper: voice in a browser</summary>

A browser can't hold your API key, and relaying every audio frame through your server adds a hop. Instead, your server mints a short-lived key with `client.realtime.client_secrets.create(session=...)`, with the session config baked in. The browser uses it to connect over WebRTC (the browser standard for live calls) to `/v1/realtime/calls`, so audio flows between the browser and OpenAI directly. Your server can join the same call (`client.realtime.connect(call_id=...)`) to receive tool calls and run them.

Two limits shape the design. A session lasts at most 60 minutes, so plan to reconnect and send the session config again. And a recording is personal data: ask for consent, keep audio only as long as you need it, and treat transcripts like any other PII ([Day 73](../../Phase_8_Safety_and_Security/Day_073_privacy_pii/privacy_pii.md)).

</details>

## Next

Atlas can now talk, but only on your laptop; [Day 82: Containerize & Deploy with CI/CD](../Day_082_containerize_deploy/containerize_deploy.md) packages it and ships it through a pipeline.
