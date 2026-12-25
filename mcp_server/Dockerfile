FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_DEFAULT_TIMEOUT=120 \
    PIP_RETRIES=5 \
    PYTHONPATH=/srv

WORKDIR /srv

COPY requirements.txt /srv/mcp_server/requirements.txt
RUN --mount=type=cache,target=/root/.cache/pip pip install -r /srv/mcp_server/requirements.txt

COPY . /srv/mcp_server

# Code stays root-owned, so the non-root app user cannot modify it.
RUN useradd --create-home --uid 10001 appuser
USER appuser

WORKDIR /srv/mcp_server
EXPOSE 9000
CMD ["python", "-m", "mcp_server"]
