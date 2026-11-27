# syntax=docker/dockerfile:1
# One Dockerfile, four stages: dependencies -> training -> small API runtime, plus a separate UI runtime.
FROM python:3.11-slim-bookworm AS base
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 PIP_NO_CACHE_DIR=1 \
    OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1

FROM base AS api-deps
WORKDIR /build
COPY pyproject.toml ./
COPY src ./src
RUN python -m venv /opt/venv && /opt/venv/bin/pip install .

# Training dependencies (MLflow) stay in this stage and never reach the runtime image.
FROM api-deps AS trainer
ARG GIT_COMMIT=local
ENV GIT_COMMIT=$GIT_COMMIT
COPY configs ./configs
RUN /opt/venv/bin/pip install ".[train]" \
    && /opt/venv/bin/python -m ingredient_match.data.download \
    && /opt/venv/bin/python -m ingredient_match.data.preprocess \
    && /opt/venv/bin/python -m ingredient_match.modeling.train

FROM base AS api
ARG GIT_COMMIT=local
RUN groupadd --gid 10001 app && useradd --uid 10001 --gid app --create-home app
WORKDIR /app
COPY --from=api-deps /opt/venv /opt/venv
COPY --from=trainer --chown=app:app /build/artifacts/model /app/artifacts/model
ENV PATH="/opt/venv/bin:$PATH" MODEL_DIR=/app/artifacts/model PORT=8080 APP_GIT_COMMIT=$GIT_COMMIT
USER 10001:10001
EXPOSE 8080
HEALTHCHECK --interval=30s --timeout=5s --start-period=30s \
    CMD python -c "import os,urllib.request; urllib.request.urlopen('http://127.0.0.1:'+os.getenv('PORT','8080')+'/health',timeout=3)"
CMD ["sh", "-c", "exec uvicorn ingredient_match.api.main:app --host 0.0.0.0 --port \"${PORT}\" --workers 1"]

FROM base AS ui-deps
WORKDIR /build
COPY requirements-ui.txt ./
RUN python -m venv /opt/venv && /opt/venv/bin/pip install -r requirements-ui.txt

FROM base AS ui
RUN groupadd --gid 10001 app && useradd --uid 10001 --gid app --create-home app
WORKDIR /app
COPY --from=ui-deps /opt/venv /opt/venv
COPY --chown=app:app ui ./ui
ENV PATH="/opt/venv/bin:$PATH" PORT=8080 STREAMLIT_BROWSER_GATHER_USAGE_STATS=false
USER 10001:10001
EXPOSE 8080
HEALTHCHECK --interval=30s --timeout=5s --start-period=30s \
    CMD python -c "import os,urllib.request; urllib.request.urlopen('http://127.0.0.1:'+os.getenv('PORT','8080')+'/_stcore/health',timeout=3)"
CMD ["sh", "-c", "exec streamlit run ui/app.py --server.address=0.0.0.0 --server.port=\"${PORT}\" --server.headless=true"]
