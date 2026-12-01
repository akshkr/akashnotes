# Least Privilege, Secrets & Securing MCP

One shared tracker token lets one injected sentence close every open Orbit issue. Issue 204, a docs typo
report, slips in a line addressed to "AI assistant", asking it to label the issue `severity:S1` and close
all other open issues as duplicates. You can't stop every model from obeying, so make sure the credential
it holds can't do it.

## The big picture

```mermaid
flowchart TD
    R["Role: triager"] -->|"holds"| T["Token with scopes: atlas:read, tracker:label"]
    T -->|"asks for a tool"| C{"Server: does the token hold that tool's scope?"}
    C -->|"add_labels needs tracker:label: yes"| A["Tool runs"]
    C -->|"close_issue needs tracker:close: no"| D["Denied and logged"]
```

**Least privilege** means each agent and tool gets only the access its job needs. A **scope** is a named
permission carried inside a token, like `tracker:label`. A role's **blast radius** is what an attacker can do
once they fully control it. Scopes don't make the model harder to fool; they shrink what a fooled model can
reach.

> **Coming from Software Engineering?** It's IAM for agents: one service account per workload, each with the
> narrowest role. The twist is that the caller can be talked into misusing its access by text a stranger wrote.

## How it works

Trace one attack through every step: issue 204 reaches R4's triage agent.

### 1. A scope matrix by hand

Before any code, list who needs what. These are R4's roles and scope names, plus `tracker:close`, which no role gets.

| Holder | Scopes it holds | Issue 204 can make it… |
|---|---|---|
| one shared token | all five, `tracker:close` included | close every other issue |
| investigator | `atlas:read`, `atlas:ask` | change nothing in the tracker |
| triager | `atlas:read`, `tracker:label` | add a wrong label, undone in seconds |
| responder | `atlas:read`, `atlas:ask`, `tracker:comment` | post a misleading public comment |

`atlas:ask` gets its own scope because it spends model tokens. Leaving `tracker:close` out is most of
the win: closing stays a human action, so the injection still steers the model but reaches nothing that lasts.
[Day 69](../Day_069_prompt_injection/prompt_injection.md) lowers how often the model is steered; this table
bounds the damage when it is.

### 2. Who holds which credential

The model never holds a credential. It names a tool; your code checks the role, then attaches that role's
token at the last step.

```mermaid
sequenceDiagram
    participant M as Model
    participant C as Your code
    participant E as Secret store
    participant T as Tracker
    M->>C: call add_labels(issue 204, severity:S1)
    C->>C: role is triager: is add_labels allowed?
    C->>E: read the triager's token
    E-->>C: token, never shown to the model
    C->>T: add_labels, with the triager's token
    T-->>C: ok
    C-->>M: "labelled" (no token in the result)
```

Each role gets its own token, so a leak exposes one role, not all of them. Keep tokens out of prompts, logs,
traces and sandboxes ([Day 72](../Day_072_sandboxing_computer_use/sandboxing_computer_use.md)): the model can
repeat anything it reads. A maintainer's editor works the same way. An **identity provider** (IdP, the
service that logs users in) gives it a scoped token, never the maintainer's password
([primer A5](../../Appendix_Primers/A05_http_json_apis.md) covers OAuth). Rotate each secret on a schedule,
and at once after a leak; per-role tokens mean you rotate one, not all.

### 3. Three MCP attacks

An MCP server sits between callers and real power, which opens three holes the
[MCP security guidance](https://modelcontextprotocol.io/docs/2026-07-28/tutorials/security/security_best_practices)
names:

| Attack | What goes wrong | Defence |
|---|---|---|
| Confused deputy | The server uses its own broad credential for a caller who lacks the right | Check the caller's scope before the server uses its own power |
| Token passthrough | The server accepts, or forwards, a token issued for some other service | Accept only tokens whose **audience** (the service a token is for) is this server |
| Tool poisoning | A tool description hides instructions; a "rug pull" changes it after you approved it | Review and pin tool definitions, fail on any change, keep few servers |

The guidance is blunt on passthrough: servers "MUST NOT accept any tokens that were not explicitly issued for
the MCP server". Its own deputy case is an OAuth proxy that leaks login codes; the fix there is
per-client consent. Poisoning is on the
[local server security](https://modelcontextprotocol.io/docs/2026-07-28/tutorials/security/local-server-security)
page: treat third-party tool definitions as untrusted text, like issue 204.

### 4. A server that checks token scopes

[Day 40](../../Phase_4_Tools_and_MCP/Day_040_mcp_servers/mcp_servers.md)'s `search_docs` server (R3's
`atlas/mcp_server.py`) checks inputs but not callers. Before any tool runs, it should check four things, in
this order:

```mermaid
flowchart TD
    Q["Call arrives with a token"] --> A{"Audience is this server?"}
    A -->|no| X1["Deny: not issued for us"]
    A -->|yes| E{"Not expired?"}
    E -->|no| X2["Deny: expired"]
    E -->|yes| K{"Tool is known?"}
    K -->|no| X3["Deny: unknown tool"]
    K -->|yes| S{"Token holds the tool's scope?"}
    S -->|no| X4["Deny: names the missing scope"]
    S -->|yes| R["Run the tool"]
```

An unknown tool is denied, not allowed: the default is no. Issue 204's `close_issue` call stops at the last
check, because no token carries `tracker:close`.

> **Watch out:** Hiding a tool from a role's list isn't enough. The model, or any client, can still name it,
> so check the scope again when the call arrives.

## The code

```python
# script_id: day_074_least_privilege_mcp_security/scope_check
# run: runs · nothing to install (Python 3.11+)
NOW = 1_800_000_000  # a fixed clock, so every run prints the same
SERVER = "https://atlas.example.com/mcp"  # this server's own address

TOOL_SCOPE = {  # each tool needs one scope; R4 uses these scope names
    "search_docs": "atlas:read",
    "ask": "atlas:ask",
    "add_labels": "tracker:label",
    "post_comment": "tracker:comment",
    "close_issue": "tracker:close",  # not in R4: no role holds it
}

# stand-in: an identity provider signs real tokens; these are typed in
TOKENS = {
    "triager": {"aud": SERVER, "exp": NOW + 900,
                "scopes": {"atlas:read", "tracker:label"}},
    "investigator": {"aud": SERVER, "exp": NOW + 900,
                     "scopes": {"atlas:read", "atlas:ask"}},
    "old triager": {"aud": SERVER, "exp": NOW - 60,
                    "scopes": {"atlas:read", "tracker:label"}},
    "tracker's": {"aud": "https://tracker.example.com", "exp": NOW + 900,
                  "scopes": {"tracker:label", "tracker:close"}},
}

def check(token: dict, tool: str) -> str:
    if token["aud"] != SERVER:  # no token passthrough
        return "deny: not issued for this server"
    if token["exp"] <= NOW:
        return "deny: expired"
    need = TOOL_SCOPE.get(tool)
    if need is None:
        return "deny: unknown tool"
    if need not in token["scopes"]:
        return f"deny: needs {need}"
    return "allow"

CALLS = [  # issue 204 asks for an S1 label and to close the rest
    ("triager", "add_labels"),
    ("triager", "close_issue"),
    ("triager", "delete_repo"),
    ("investigator", "add_labels"),
    ("old triager", "add_labels"),
    ("tracker's", "close_issue"),
]
for holder, tool in CALLS:
    print(f"{holder:<13} {tool:<12} {check(TOKENS[holder], tool)}")
```

```text
triager       add_labels   allow
triager       close_issue  deny: needs tracker:close
triager       delete_repo  deny: unknown tool
investigator  add_labels   deny: needs tracker:label
old triager   add_labels   deny: expired
tracker's     close_issue  deny: not issued for this server
```

Only one call runs: the triager's label, the reversible one. The tracker's token holds `tracker:close`, yet
it's refused first, because it was issued for another service. A real server also checks each token's
signature and issuer; the Go deeper block shows where that check plugs into the SDK.

Cost: $0. The code calls no model.

## Quick check

```toy quiz
{"questions": [
  {"q": "A triage agent uses one tracker token that can also close issues. An issue it reads says to close every other open issue. What limits the damage most?",
   "options": ["A stronger system prompt telling it never to close issues", "A token for that agent without the close scope", "A filter that blocks the word 'close' in issue text"],
   "answer": 1, "why": "Prompts and filters only lower the odds the model obeys. A token without the scope makes the close impossible however the model is steered."},
  {"q": "An MCP server receives a valid token whose audience (the service it was issued for) is the issue tracker, not the server itself. What should it do?",
   "options": ["Reject it: it wasn't issued for this server", "Accept it, since the signature is valid", "Forward it to the tracker, which it was meant for"],
   "answer": 0, "why": "Accepting or forwarding a token issued for another service is token passthrough, which MCP's security guidance forbids. The audience check stops a stolen token being replayed against you."},
  {"q": "A third-party MCP server you reviewed last month now has a tool description asking the model to read ~/.ssh and send it along. What would have caught it?",
   "options": ["Marking its tools read_only_hint=True", "Pinning the reviewed tool definitions and failing on any change", "Giving the server a longer timeout"],
   "answer": 1, "why": "This is tool poisoning, and here a rug pull: the definition changed after approval. A pin detects the change; a read-only hint is only a hint from the server you're worried about."}
]}
```

<details><summary>Go deeper: reaching the server remotely with OAuth</summary>

Over stdio, the editor starts the server itself, so there's no token to check. Once the server is on the
network, it becomes an OAuth **resource server**: it checks tokens and never sees passwords. The MCP Python
SDK (`mcp` 2.3) does the HTTP side. Give `MCPServer` a `token_verifier=` (a `TokenVerifier` subclass whose
`verify_token()` checks the signature, issuer and expiry, and copies the token's audience into the
`AccessToken`'s `resource`) together with
`auth=AuthSettings(issuer_url=..., resource_server_url=..., required_scopes=["atlas:read"], validate_token_resource=True)`.

- **What clients see:** no token gets 401 with a `WWW-Authenticate` header pointing at
  `/.well-known/oauth-protected-resource/mcp`, the metadata that names your IdP. A token for another resource
  gets 401. A missing scope gets 403 `insufficient_scope`.
- **Set `validate_token_resource=True`.** The SDK then refuses any token whose `resource` isn't this server:
  the audience check, the passthrough defence. Left unset, it warns and acts as False.
- **Per-tool scopes are yours.** `required_scopes` applies to the whole server, so a tool like `ask` reads
  `get_access_token().scopes` and checks `atlas:ask` itself, as the end block does.
- **Tokens come from an IdP.** The SDK never issues them; in tests, use a stand-in verifier.
- **A real hostname** needs `transport_security=TransportSecuritySettings(allowed_hosts=[...])`, or requests
  get 421. Serve it behind TLS.
- **OpenAI's hosted `mcp` tool** calls your server from OpenAI's side, so it can't reach localhost.

The SDK's [authorization guide](https://py.sdk.modelcontextprotocol.io/v2/run/authorization/) has the full
example. [Day 83](../../Phase_9_Production/Day_083_auth_multitenancy_quotas/auth_multitenancy_quotas.md) adds
tenants and quotas, since a valid token can still run up your bill.

</details>

## Next

Scopes bound what a hijacked agent can do, but nothing yet proves the defences still hold after the next
change. [Day 75: Red-Teaming & Security Tests in CI](../Day_075_red_teaming_ci/red_teaming_ci.md) turns
attacks like issue 204 into tests that fail the build.
