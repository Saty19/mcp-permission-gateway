# Build from the repository root:
#   docker build -t mcp-permission-gateway .
#   docker run --rm mcp-permission-gateway                 # runs: mcp-gateway demo
#   docker run --rm -p 127.0.0.1:8765:8765 mcp-permission-gateway mcp-gateway serve --host 0.0.0.0 --port 8765
FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1

WORKDIR /app
COPY . .
RUN pip install --no-cache-dir -e ".[dev]"

# Run as an unprivileged user.
RUN useradd --create-home appuser && chown -R appuser /app
USER appuser

EXPOSE 8765
CMD ["mcp-gateway", "demo"]
