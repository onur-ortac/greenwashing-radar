# Deploying the demo

The Streamlit demo and the FastAPI service both run **without an API key**: if
`ANTHROPIC_API_KEY` is not set, the pipeline is fully rule-based. The demo also
ships its own sample reports (sidebar "try a generated sample", or the deep link
`?sample=3`), so visitors can try it without uploading anything.

| Option | Good for | Cost |
|---|---|---|
| Streamlit Community Cloud | Public demo link for the README / LinkedIn | Free |
| Hugging Face Spaces (Docker) | Second public mirror, never sleeps for long | Free (CPU basic) |
| Docker anywhere | Local run, Render / Fly.io / Cloud Run, the API | Depends on host |

## 1. Streamlit Community Cloud

1. Push this repo to GitHub (public).
2. Go to <https://share.streamlit.io>, **Create app → Deploy a public app from GitHub**.
3. Repository: `onur-ortac/greenwashing-radar`, branch `main`,
   main file path: `app/streamlit_app.py`.
4. Advanced settings → Python version **3.12**.
   Optional: under *Secrets* add
   ```toml
   ANTHROPIC_API_KEY = "sk-ant-..."
   ```
   (top-level secrets are exposed as environment variables, which is what the app reads).
5. Deploy. Dependencies come from `requirements.txt` (`-e .[demo,llm]`, i.e. this
   package plus Streamlit) and settings from `.streamlit/config.toml`.

Handy links once it's live:
- `https://<app>.streamlit.app/?sample=3` opens straight into an analysed sample.
- `https://<app>.streamlit.app/?lang=en` starts in English.

Free apps go to sleep after a period without traffic; the first visitor then
waits ~30 s for a wake-up. Mention that in the LinkedIn post or link the
Hugging Face mirror as well.

## 2. Hugging Face Spaces (Docker)

1. Create a new Space → SDK **Docker** → *Blank*, public.
2. Push the repo contents to the Space, but use `deploy/huggingface/README.md`
   as the Space's `README.md` (HF reads its YAML header for `sdk: docker` and
   `app_port: 8501`):
   ```bash
   git clone https://huggingface.co/spaces/<user>/greenwashing-radar hf-space
   cp -r Dockerfile .dockerignore .streamlit pyproject.toml LICENSE src app hf-space/
   cp deploy/huggingface/README.md hf-space/README.md
   cd hf-space && git add . && git commit -m "Deploy demo" && git push
   ```
3. Optional: Settings → *Variables and secrets* → add secret `ANTHROPIC_API_KEY`.

## 3. Docker

```bash
# Streamlit demo on http://localhost:8501
docker build -t greenradar .
docker run --rm -p 8501:8501 greenradar

# FastAPI on http://localhost:8000 (docs at /docs)
docker build -t greenradar-api --target api .
docker run --rm -p 8000:8000 greenradar-api
curl -F file=@report.pdf -F use_llm=false http://localhost:8000/analyze

# With Claude enabled
docker run --rm -p 8501:8501 -e ANTHROPIC_API_KEY=sk-ant-... greenradar
```

Both targets honour `$PORT`, so they run unchanged on Render, Fly.io, Railway
or Google Cloud Run. Each image has a `HEALTHCHECK`
(`/_stcore/health` for Streamlit, `/health` for the API) and runs as a
non-root user.

## Environment variables

| Variable | Default | Effect |
|---|---|---|
| `ANTHROPIC_API_KEY` | unset | Enables the Claude provider; unset means rule-based |
| `GREENRADAR_LLM` | auto | Force a provider: `anthropic`, `mock` or `none` |
| `GREENRADAR_MODEL` | provider default | Claude model id |
| `PORT` | 8501 / 8000 | Listen port inside the container |

Never commit keys: `.streamlit/secrets.toml` and `.env` are git-ignored and
excluded from the Docker build context.
