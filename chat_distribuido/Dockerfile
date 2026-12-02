
FROM python:3.12-slim

WORKDIR /app

# Install uv
RUN pip install --no-cache-dir uv

# Copy dependency definitions from the project root
COPY pyproject.toml uv.lock ./

# Install locked dependencies without installing the project itself
RUN uv sync --frozen --no-dev --no-install-project

# Copy the Flask application
COPY chat_distribuido/ .

ENV PATH="/app/.venv/bin:$PATH"
ENV PYTHONUNBUFFERED=1
ENV PYTHONDONTWRITEBYTECODE=1

EXPOSE 5000

CMD ["gunicorn", "--bind", "0.0.0.0:5000", "--worker-class", "gthread", "--workers", "2", "--threads", "8", "--timeout", "0", "run:app"]
