# Containerize & Deploy with CI/CD

Atlas's first image weighed 1.7 GB, ran as root and carried an OpenAI key. Anyone who could pull it could
read the key, and nothing stopped a prompt that broke citations from reaching users.

## The big picture

```mermaid
flowchart TD
    P["Push to main"] --> T["CI: tests, then the eval gate"]
    T -->|"fail"| X["Nothing ships"]
    T -->|"pass"| B["Build the image"]
    B --> I["Image: small, non-root, no secrets"]
    I -->|"deploy this tag"| D["Platform runs a container"]
    S["Platform's secret store"] -->|"key and settings, at start"| D
```

A **container image** is a sealed package: your code, its Python and its exact libraries. A **container** is
one running copy of it. The same image goes to staging and to prod, so secrets can't live inside it: they
arrive when the container starts. **CI/CD** (continuous integration and delivery) tests every push and
deploys it, but only after the eval gate passes.

> **Coming from Software Engineering?** An image is a build artifact, like a JAR. You build it once,
> promote the same bytes from staging to prod, and pass config at deploy time.

## How it works

The [Docker & compose primer](../../Appendix_Primers/A08_docker_compose.md) covers the basic commands. The
app is R5's FastAPI service from [Day 77](../../Phase_9_Production/Day_077_fastapi_serving/fastapi_serving.md),
with Redis from [Day 78](../../Phase_9_Production/Day_078_async_jobs/async_jobs.md).

### 1. Write a first Dockerfile

A **Dockerfile** is the recipe for an image: a base image, then steps that each add a layer. Here is the
first one most teams write for Atlas:

```dockerfile
FROM python:3.12
WORKDIR /app
COPY . .
RUN pip install .
ENV OPENAI_API_KEY=sk-...
CMD ["uvicorn", "atlas.api.app:create_app", "--factory", "--host", "0.0.0.0"]
```

It builds without an error, though the app can't start until step 3 copies in the Orbit data. The
`--host 0.0.0.0` matters: inside a container, `127.0.0.1` is the container itself, so nothing outside could
reach the app.

### 2. See what goes wrong

We built that file for R5 and checked the result (one build in 2026-12; your sizes will differ):

| Check | What we found | Why it hurts |
|---|---|---|
| Size | 1.66 GB | The full `python:3.12` base is about 1.1 GB of it, compilers included. Every deploy moves it all |
| User | `whoami` prints `root` | A bug in any tool runs with full power inside the container |
| `docker history` | shows `ENV OPENAI_API_KEY=sk-…` | Anyone who can pull the image can read the key, forever |
| Files | `/app/.env` is inside | `COPY . .` took your local secrets file too |

Docker warned about the third row during the build (`SecretsUsedInArgOrEnv`). The fix for the last row is
a `.dockerignore` file that lists `.env`, `.venv`, `.git`, `.atlas` and `tests`.

> **Watch out:** Deleting `.env` in a later step doesn't remove it. Each layer is kept, and the earlier one
> still holds the key. Keep secrets out of the build, and pass them in when the container starts.

### 3. Build in two stages, run as a normal user

A **multi-stage build** uses one stage to build and a second, clean one to run. Only what you copy across
ships.

```mermaid
flowchart TD
    subgraph builder["Builder stage (thrown away)"]
        L["pyproject.toml + uv.lock"] -->|"uv sync, cached"| V[".venv with the libraries"]
        C["Atlas code"] --> V
    end
    subgraph runtime["Runtime stage (shipped)"]
        R["python:3.12-slim, user app (uid 999)"]
    end
    V -->|"copy /app"| R
    O["Orbit docs and issues"] -->|"copy"| R
```

The runtime stage gets no uv and no download cache. The code stays owned by root, so the app can write
only its `.atlas` state folder. Our build came out at 561 MB, and `id` inside it printed `uid=999(app)`.

### 4. Take config and secrets from the environment

R5's `Settings.from_env()` reads every `ATLAS_*` setting once, at boot. It refuses to start and names
every problem. Started as prod with nothing set, the image stops at once:

```text
ConfigError: ATLAS_ENV=prod: missing ATLAS_REDIS_URL; ATLAS_BACKEND='stub' is not allowed in prod
```

`ATLAS_RELEASE` isn't missing: the build baked it in, since a commit id isn't a secret. On one machine,
compose passes the rest in at start:

```yaml
services:
  redis:
    image: redis:8
    healthcheck: {test: ["CMD", "redis-cli", "ping"], interval: 5s}
  api:
    image: atlas:3f2c1ab
    env_file: .env                # the key stays on the host
    environment: {ATLAS_ENV: staging, ATLAS_REDIS_URL: "redis://redis:6379/0"}
    depends_on: {redis: {condition: service_healthy}}
    ports: ["127.0.0.1:8000:8000"]
```

`depends_on` waits for Redis's healthcheck, so the API never boots into "connection refused".

### 5. Deploy only after the eval gate

Unit tests from [Day 19](../../Phase_2_Building_with_LLM_APIs/Day_019_testing_llm_code/testing_llm_code.md)
prove the code works. The gate from
[Day 47](../../Phase_5_Evaluation_and_Observability/Day_047_evals_in_ci/evals_in_ci.md) proves the
answers still do. Put both before the deploy:

```yaml
on: {push: {branches: [main]}}
jobs:
  ship:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v7
      - uses: astral-sh/setup-uv@v10.3.3
      - run: uv run pytest && uv run python gate.py --event push
        env: {OPENAI_API_KEY: "${{ secrets.OPENAI_API_KEY }}"}
      - run: ./deploy.sh "$GITHUB_SHA"   # runs only if every step passed
```

A failing step stops the job, so a regression never reaches the last line. `deploy.sh` stands for your
platform's deploy: build the image, tag it with the commit SHA, push it and point the platform at that
tag. A rollback is then a redeploy of the last good tag;
[Day 87](../../Phase_9_Production/Day_087_shipping_changes_safely/shipping_changes_safely.md) makes that
fast and safe.

## When to use it

Every platform needs the same things from you: the image tag, port 8000, a health path (`/healthz`) and
the settings. What differs is what it runs and what it costs (as of 2026-11; check before you plan on it):

| Option | Fits Atlas? | Free path |
|---|---|---|
| Compose on your own machine or VM | Everything: API, worker, UI, Redis | $0 on hardware you have; you patch the OS |
| [Google Cloud Run](https://cloud.google.com/run/pricing) | API and UI as request-driven services; the always-on worker needs another home (⚠ verify) | 180,000 vCPU-seconds, 360,000 GiB-seconds and 2M requests a month; needs a billing account |
| Fly.io | Long-running machines, so every process | No free tier: a $1 trial credit for 7 days, and trial machines stop after 5 minutes |
| Render, Railway | Web services and workers (⚠ verify) | Not checked: read each one's pricing page (⚠ verify) |

Start with compose on a spare machine for staging. Kubernetes pays off only with many services and a team
to run it, so it's past this course.

## The code

R5's Dockerfile goes at the project root, next to the `.dockerignore` from step 2. R5 ships no `uv.lock`
and the build needs one, so run `uv lock` there first. The Orbit data comes in as a named build context, `orbit`:
an extra folder the build may copy from.

```dockerfile
# Dockerfile: at the root of the R5 project (releases/r5/solution/)
# Build: docker build --build-context orbit=../../../datasets/orbit \
#   --build-arg ATLAS_RELEASE=$(git rev-parse --short HEAD) -t atlas .

# Stage 1, builder: has uv and its cache; thrown away after the build
FROM python:3.12-slim AS builder
COPY --from=ghcr.io/astral-sh/uv:0.13.7 /uv /bin/
ENV UV_NO_DEV=1 UV_COMPILE_BYTECODE=1 UV_LINK_MODE=copy \
    UV_PYTHON_DOWNLOADS=0 TIKTOKEN_CACHE_DIR=/app/.tiktoken
WORKDIR /app
# Dependencies first: this layer is reused until uv.lock changes
RUN --mount=type=cache,target=/root/.cache/uv \
    --mount=type=bind,source=uv.lock,target=uv.lock \
    --mount=type=bind,source=pyproject.toml,target=pyproject.toml \
    uv sync --locked --no-install-project
COPY . /app
RUN --mount=type=cache,target=/root/.cache/uv uv sync --locked
# tiktoken downloads its token table on first use: fetch it now
RUN .venv/bin/python -c "import tiktoken; tiktoken.get_encoding('o200k_base')"

# Stage 2, runtime: the venv, the code and the docs; no uv, no cache
FROM python:3.12-slim
RUN useradd --system --uid 999 --create-home app
WORKDIR /app
COPY --from=builder /app /app
COPY --from=orbit docs /app/orbit/docs
COPY --from=orbit issues /app/orbit/issues
# Code stays owned by root; the app may write only its state folder
RUN mkdir /app/.atlas && chown app /app/.atlas
# The release id is not a secret: /healthz reports it
ARG ATLAS_RELEASE=dev
ENV PATH="/app/.venv/bin:$PATH" PYTHONUNBUFFERED=1 \
    ORBIT_DATA=/app/orbit TIKTOKEN_CACHE_DIR=/app/.tiktoken \
    ATLAS_RELEASE=$ATLAS_RELEASE
USER app
EXPOSE 8000
# slim has no curl, so the check is a line of Python
HEALTHCHECK --start-period=20s --timeout=5s CMD ["python", "-c", \
  "import urllib.request as u; u.urlopen('http://localhost:8000/healthz')"]
CMD ["uvicorn", "atlas.api.app:create_app", "--factory", \
     "--host", "0.0.0.0", "--port", "8000"]
```

```text
Output pending: filled from a recorded run.
```

Run it with `docker run -p 8000:8000 -e ATLAS_ENV=staging -e ATLAS_REDIS_URL=fake:// atlas`. Then
`/healthz` should return the release you built, `docker ps` should show the container as healthy, and
`docker exec <container> id` should print uid 999.

Cost: $0 to build and run locally.

## Quick check

```toy quiz
{"questions": [
  {"q": "A Dockerfile copies the whole project, then deletes .env in the next step. Is the API key in .env gone from the image?",
   "options": ["Yes: the file is deleted", "No: the earlier layer still holds it", "Only if the image runs as a non-root user"],
   "answer": 1, "why": "Every layer is kept in the image. Keep secrets out with .dockerignore and pass them in at run time."},
  {"q": "Every unit test passed, and the deploy shipped a prompt change that broke citations. What should the pipeline have had?",
   "options": ["A smaller image", "An eval gate that must pass before the deploy step", "A deploy that runs as root"],
   "answer": 1, "why": "Unit tests prove the code works; evals prove the answers still do. The deploy runs only after both pass."},
  {"q": "Staging and prod need different Redis URLs. Where should that difference live?",
   "options": ["In two images, built with different files", "In each environment's settings, passed to the same image at start", "In the Dockerfile, as two ENV lines"],
   "answer": 1, "why": "One image is built once and promoted. Only the environment it starts in changes."}
]}
```

<details><summary>Go deeper: why the image is still 561 MB</summary>

The slim base is 145 MB, and nearly all of the other 415 MB is the virtual environment. Two of its biggest
packages are Gradio and pandas, about 80 MB each (Gradio pulls pandas in). They serve the chat UI, a
separate process the API never imports.

Split them out:

1. Move `gradio` into a dependency group of its own in `pyproject.toml`, say `ui`.
2. In the API image's builder, run `uv sync --locked --no-group ui` (uv 0.13.7 has this flag).
3. Give the UI its own small image that installs that group.

Each image then carries only what its process runs. Check each layer's size with `docker history <image>`
after every change.

</details>

## Next

The image now runs anywhere, but anyone who can reach its URL can spend your tokens;
[Day 83: Auth, Multi-Tenancy & Usage Quotas](../../Phase_9_Production/Day_083_auth_multitenancy_quotas/auth_multitenancy_quotas.md)
decides who gets in and how much each tenant may use.
