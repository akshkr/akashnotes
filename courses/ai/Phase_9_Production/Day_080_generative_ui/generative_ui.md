# Generative UI

A maintainer can't click, filter or act on a paragraph, yet prose is all Atlas sends back. Asked why
`orbit doctor` rejects a heartbeat of 120 seconds, Atlas finds issue 113 and describes it in a sentence: its
title, that it's closed, its four labels. The model had every one of those as a field before it wrote the
sentence.

## The big picture

```mermaid
flowchart LR
    R["Registry: the menu"] -->|"one tool per component"| M["Model: the kitchen"]
    M -->|"tool call with props"| V["Registry check"]
    V -->|"props fit"| T["Fixed template"]
    T -->|"escaped HTML"| U["Maintainer sees a card"]
    V -->|"props don't fit"| F["Plain text"]
    F --> U
```

**Generative UI** means the model picks a UI component and fills in its data, and your app draws it. The
**component registry** is the menu: the only components the model may send. Each one has typed **props**,
the fields it needs to draw itself, written as a Pydantic model. The model is the kitchen: it cooks only
what's on the menu, and your app checks every dish before it reaches the table.

> **Coming from Software Engineering?** This is server-driven UI, where the backend says "draw a card with
> these fields" and the client knows how. Here the server is a model, and the registry is your component
> catalog.

## How it works

### 1. Each component is a tool

The registry turns each props model into a strict tool with the SDK helper from
[Day 36](../../Phase_4_Tools_and_MCP/Day_036_tool_design/tool_design.md).
`IssueCard` becomes `show_issue_card`:

| `IssueCard` field | What the model sees in the tool schema |
|---|---|
| `issue_id: int` | `"type": "integer"` |
| `state: Literal["open", "closed"]` | `"enum": ["open", "closed"]` |
| `labels: list[str]` | an array of strings |
| the class docstring | the tool's description |

The description is how the model decides a card fits the answer. Because the tool and the check below come
from one props model, they can't drift apart.

### 2. The tool call carries the props

For issue 113, the model replies with a function call to `show_issue_card`, as in
[Day 35](../../Phase_4_Tools_and_MCP/Day_035_function_calling/function_calling.md). Its `arguments`, a JSON
string, are the props:

```json
{"issue_id": 113,
 "title": "orbit doctor fails: heartbeat_seconds (120) <= lease_seconds (300) / 3",
 "state": "closed",
 "labels": ["type:question", "comp:core", "comp:cli", "version:3.0"],
 "url": "https://issues.orbit.example/113"}
```

Your app sends back a `function_call_output` such as `"shown"`, and the model goes on writing text around
the card.

### 3. The registry checks them

```mermaid
flowchart TD
    A["Tool call: name + arguments"] --> K{"Name in the registry?"}
    K -->|"no"| X["Plain text, miss logged"]
    K -->|"yes"| P{"Props validate?"}
    P -->|"no"| X
    P -->|"yes"| C["Component, ready to draw"]
```

Strict mode, as in [Day 16](../../Phase_2_Building_with_LLM_APIs/Day_016_structured_outputs/structured_outputs.md),
makes the shape right on the way out. Check anyway: strict can be off, another model may ignore it, and a
replayed event may be old. A call with `"state": "resolved"` or `"labels": "type:question"` fails here, and
the maintainer gets plain text through
[Day 79](../../Phase_9_Production/Day_079_chat_uis_streaming/chat_uis_streaming.md)'s safe text path. Count
the misses per component: a rise after a prompt change means the model and the registry disagree.

### 4. A fixed template draws it

The model fills slots in a template you wrote. It never chooses tags or attributes.

| Prop | Value from the model | In the HTML |
|---|---|---|
| `title` | `(120) <= lease_seconds` | `(120) &lt;= lease_seconds`, shown as text |
| `url` | `https://issues.orbit.example/113` | a link |
| `url` | `javascript:alert(1)` | no link: the title stays plain text |

Every string is escaped. A URL becomes a link only if
[Day 71](../../Phase_8_Safety_and_Security/Day_071_safe_output_handling/safe_output_handling.md)'s
`allowed()` passes it: `https`, a host on the allowlist, and no `user@` part.

> **Watch out:** Validation checks shape, not safety. A title of `<img src=x onerror=alert(1)>` is a valid
> string; only escaping it in the template stops it running in the maintainer's browser.

### 5. Components stream with the text

```mermaid
sequenceDiagram
    participant M as Model
    participant A as Atlas API
    participant B as Browser
    M-->>A: text deltas
    A-->>B: token events
    M-->>A: call show_issue_card
    A->>A: registry check
    A-->>B: component event (IssueCard)
    A->>M: function_call_output "shown"
    M-->>A: more text
    A-->>B: token events
```

The card rides on [Day 77](../../Phase_9_Production/Day_077_fastapi_serving/fastapi_serving.md)'s SSE stream
as one more event type, so text and cards arrive in order:

```text
event: component
data: {"name": "IssueCard", "version": 1, "props": {"issue_id": 113, "state": "closed"}}
```

The props are trimmed here. `version` changes when a props model changes shape, so an old client can refuse
a card it can't draw. The client checks the props again before drawing: never trust the wire.

## When to use it

Use a card when the answer has a shape the maintainer acts on: an issue, a list of duplicates, an approval.
Keep prose for explanations. Then decide who owns the markup:

| Who decides the markup | Example | Use it? |
|---|---|---|
| You own fixed components; the model picks one and fills props | today's registry | yes: the safe default |
| The model arranges your components into a layout | a dashboard of cards | later, once fixed cards work |
| The model writes HTML or JavaScript | "build a page for this answer" | no: that's cross-site scripting waiting to happen |

Ready-made options exist too: [MCP Apps](https://modelcontextprotocol.io/docs/extensions/overview), a stable MCP
extension, shows interactive UI inline in hosts that support it. OpenAI's
[ChatKit](https://developers.openai.com/api/docs/guides/chatkit) is a ready-made chat UI you connect to your
own server.

## The code

```python
# script_id: day_080_generative_ui/issue_card
# run: runs · uv add openai pydantic
import html
from typing import Literal
from urllib.parse import urlsplit

from openai import pydantic_responses_function_tool
from pydantic import BaseModel, ValidationError

class IssueCard(BaseModel):
    """One Orbit issue: number, title, state, labels and link."""
    issue_id: int
    title: str
    state: Literal["open", "closed"]
    labels: list[str]
    url: str

COMPONENTS = {"show_issue_card": IssueCard}  # registry: tool -> props model
# the strict tool you send the model (Day 36), built with no key
TOOL = pydantic_responses_function_tool(IssueCard, name="show_issue_card")
ALLOWED_HOSTS = {"issues.orbit.example"}  # placeholder for Orbit's tracker

def allowed(url: str) -> bool:  # Day 71's rule
    try:
        parts = urlsplit(url)
    except ValueError:  # a malformed URL, such as "https://[x"
        return False
    if parts.username is not None:  # browsers read "a\b@host" differently
        return False
    return parts.scheme == "https" and parts.hostname in ALLOWED_HOSTS

def esc(value: object) -> str:
    return html.escape(str(value), quote=True)

def render(card: IssueCard) -> str:  # a fixed template; the model fills slots
    title = esc(card.title)
    if allowed(card.url):
        title = f'<a href="{esc(card.url)}">{title}</a>'
    labels = " ".join(f"<span>{esc(x)}</span>" for x in card.labels)
    state = esc(card.state)
    return f"<h3>#{card.issue_id} {title}</h3>\n<p>{state} {labels}</p>"

def to_ui(name: str, arguments: str) -> str:
    model = COMPONENTS.get(name)
    if model is None:
        return f"[plain text] unknown component {name!r}"
    try:
        props = model.model_validate_json(arguments)
    except ValidationError as exc:
        bad = ", ".join(str(e["loc"][0]) for e in exc.errors())
        return f"[plain text] {name} rejected; log the bad fields: {bad}"
    return render(props)

# typed-in tool-call arguments, as the model would send them
good = ('{"issue_id": 113, "title": "orbit doctor fails: heartbeat_seconds'
        ' (120) <= lease_seconds (300) / 3", "state": "closed",'
        ' "labels": ["type:question", "comp:core", "comp:cli", "version:3.0"],'
        ' "url": "https://issues.orbit.example/113"}')
bad = ('{"issue_id": 113, "title": "orbit doctor fails", "state": "resolved",'
       ' "labels": "type:question", "url": "https://issues.orbit.example/113"}')

print("tool:", TOOL["name"], "strict:", TOOL["strict"])
for arguments in (good, bad):
    print(to_ui("show_issue_card", arguments))
```

```text
tool: show_issue_card strict: True
<h3>#113 <a href="https://issues.orbit.example/113">orbit doctor fails: heartbeat_seconds (120) &lt;= lease_seconds (300) / 3</a></h3>
<p>closed <span>type:question</span> <span>comp:core</span> <span>comp:cli</span> <span>version:3.0</span></p>
[plain text] show_issue_card rejected; log the bad fields: state, labels
```

The first line is the strict tool the model is offered, built from the same class that checks its arguments.
The valid call became a card whose `<=` is escaped, so the browser shows it instead of reading a tag. The
invalid call never reached the template: the registry named the two bad fields to log, and the maintainer
gets text. [The R5 folder](../../releases/r5/) holds the full registry in `solution/atlas/ui/components.py`: five
components, the strict tools generated from them, and size caps.

## Quick check

```toy quiz
{"questions": [
  {"q": "A generative-UI app validates the model's IssueCard props with Pydantic, and they pass. A user reports that a card ran a script in their browser. What's the likely cause?",
   "options": ["Strict mode was off, so the props had the wrong shape", "The template put a string from the props into the HTML without escaping it", "The model called a component that isn't in the registry"],
   "answer": 1, "why": "Validation checks shape, not safety: `<img src=x onerror=...>` is a valid string. Escaping every value at the template is what makes it show as text."},
  {"q": "In a generative-UI app, the model calls the `show_issue_card` tool with `\"labels\": \"type:bug\"`, a string where the card needs a list. What should the user see?",
   "options": ["An empty card with the labels missing", "Plain text instead of the card, with the miss logged", "An error page until the model is retried"],
   "answer": 1, "why": "A failed check falls back to readable text, so a broken card never becomes a broken page, and the logged miss tells you the model and the registry disagree."},
  {"q": "An engineer suggests letting the model write the card's HTML itself, to save maintaining templates. What's the main problem?",
   "options": ["Models can't write valid HTML", "Anything the model was shown, such as a stranger's issue text, could inject tags and scripts into your page", "HTML costs more output tokens than JSON props"],
   "answer": 1, "why": "With fixed templates the model only fills slots. Letting it choose tags and attributes hands that choice to whoever can influence its input."}
]}
```

## Next

Cards and text still need a screen, and some users want to talk instead; that's
[Day 81: Voice & Realtime Agents](../../Phase_9_Production/Day_081_voice_realtime/voice_realtime.md).
