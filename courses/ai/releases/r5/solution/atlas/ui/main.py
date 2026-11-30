# atlas/ui/main.py: Day 79's chat, connected to R5: per-session API key, Day 80 cards, Day 86 feedback.
# Install: uv add "gradio>=6.31" httpx2   Env: ATLAS_API_URL (http://api:8000 in compose)
# Run: uv run python -m atlas.ui.main   (Day 79's atlas/ui/app.py stays as is; this file adds the wiring)
from __future__ import annotations

import os
from collections.abc import Iterator

import gradio as gr
import httpx2

from atlas.ui.app import AgentEvent, _route, iter_sse, to_messages
from atlas.ui.components import render_html

API_URL = os.environ.get("ATLAS_API_URL", "http://localhost:8000")   # from env, never hard-coded


def chat_fn(message: str, history: list, api_key: str) -> Iterator[tuple[list[gr.ChatMessage], str]]:
    path, body = _route(message)                    # "#209" investigates; anything else asks
    events, cards, request_id = [], [], ""
    headers = {"Authorization": f"Bearer {api_key.strip()}"}
    try:
        with httpx2.stream("POST", API_URL + path, json=body, headers=headers,
                           timeout=httpx2.Timeout(10.0, read=130.0)) as r:   # > the 120 s agent deadline
            r.raise_for_status()
            for e in iter_sse(r.iter_lines()):
                if e.type == "component":           # validated again, then filled into a fixed template
                    cards.append(gr.ChatMessage(content=render_html(e.data["name"], e.data["props"])))
                    continue
                request_id = e.data.get("request_id", request_id)
                events.append(e)
                yield cards + to_messages(events), request_id
    except httpx2.HTTPStatusError as exc:            # 401 bad key, 429 slow down, 503 paused
        events.append(AgentEvent(type="error", data={"code": exc.response.status_code}))
    except httpx2.HTTPError as exc:
        events.append(AgentEvent(type="error", data={"code": type(exc).__name__}))
    yield cards + to_messages(events), request_id

def send_feedback(rating: str, api_key: str, request_id: str) -> str:
    if not request_id:
        return "Ask something first."
    r = httpx2.post(f"{API_URL}/v1/feedback", json={"request_id": request_id, "rating": rating},
                    headers={"Authorization": f"Bearer {api_key.strip()}"}, timeout=10.0)
    return "Thanks, recorded." if r.status_code == 204 else f"Feedback failed ({r.status_code})."


def build_ui() -> gr.Blocks:
    with gr.Blocks(title="Atlas") as demo:
        api_key = gr.Textbox(label="Atlas API key", type="password", placeholder="atk_...")
        last_id = gr.State("")                      # the latest answer's request_id, per session
        gr.ChatInterface(fn=chat_fn, additional_inputs=[api_key], additional_outputs=[last_id],
                         chatbot=gr.Chatbot(height=520, sanitize_html=True, render_markdown=True),
                         description="Ask about Orbit, or type #209 to investigate an issue.")
        with gr.Row():
            helpful, wrong = gr.Button("Helpful"), gr.Button("Wrong")
        note = gr.Markdown()
        helpful.click(lambda key, rid: send_feedback("up", key, rid), [api_key, last_id], note)
        wrong.click(lambda key, rid: send_feedback("down", key, rid), [api_key, last_id], note)
    return demo


if __name__ == "__main__":
    build_ui().launch(server_name=os.environ.get("ATLAS_UI_HOST", "127.0.0.1"), server_port=7860)
