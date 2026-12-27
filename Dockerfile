FROM ghcr.io/astral-sh/uv:0.11.21-python3.12-trixie AS build
ENV UV_COMPILE_BYTECODE=1 UV_LINK_MODE=copy UV_PYTHON_DOWNLOADS=never
WORKDIR /app
COPY pyproject.toml uv.lock README.md ./
RUN uv sync --frozen --no-default-groups

FROM python:3.12-slim-trixie
WORKDIR /app
ENV PATH=/app/.venv/bin:$PATH PYTHONUNBUFFERED=1
COPY --from=build /app/.venv .venv
COPY agent agent
COPY web web
COPY config.toml .
RUN useradd --create-home app && mkdir -p logs data/rag_cache && chown -R app logs data
USER app
EXPOSE 8000
CMD ["python", "-m", "agent.server", "--host", "0.0.0.0"]
