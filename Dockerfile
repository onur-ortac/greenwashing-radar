# Greenwashing Radar: Streamlit demo (default) or FastAPI service.
#   docker build -t greenradar .                 # demo, port 8501
#   docker build -t greenradar-api --target api .  # API, port 8000
# No API key needed: without ANTHROPIC_API_KEY the pipeline runs rule-based.

FROM python:3.12-slim AS base
ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1
WORKDIR /app

# Install dependencies first so code edits don't bust the layer cache.
COPY pyproject.toml README.md LICENSE ./
COPY src ./src
RUN pip install -e ".[api,demo,llm]"

COPY app ./app
COPY .streamlit ./.streamlit

RUN useradd --create-home --uid 1000 radar && chown -R radar /app
USER radar

# ---- FastAPI service ----
FROM base AS api
EXPOSE 8000
HEALTHCHECK --interval=30s --timeout=5s --start-period=20s \
  CMD python -c "import urllib.request,sys; urllib.request.urlopen('http://127.0.0.1:8000/health'); sys.exit(0)" || exit 1
CMD ["sh", "-c", "uvicorn greenradar.api:app --host 0.0.0.0 --port ${PORT:-8000}"]

# ---- Streamlit demo (default target) ----
FROM base AS demo
EXPOSE 8501
HEALTHCHECK --interval=30s --timeout=5s --start-period=30s \
  CMD python -c "import urllib.request,sys,os; urllib.request.urlopen('http://127.0.0.1:%s/_stcore/health' % os.getenv('PORT','8501')); sys.exit(0)" || exit 1
CMD ["sh", "-c", "streamlit run app/streamlit_app.py --server.port=${PORT:-8501} --server.address=0.0.0.0"]
