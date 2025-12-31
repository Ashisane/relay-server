# Multi-stage build for smaller final image
FROM python:3.11-slim as builder

# Install Poetry
RUN pip install poetry==1.7.1

WORKDIR /app

# Copy dependency files
COPY pyproject.toml poetry.lock* ./

# Configure Poetry
RUN poetry config virtualenvs.create false

# Install dependencies (no dev dependencies for production)
RUN poetry install --no-dev --no-interaction --no-ansi

# Copy source code
COPY src/ ./src/

# Final stage
FROM python:3.11-slim

WORKDIR /app

# Copy installed packages and application
COPY --from=builder /usr/local/lib/python3.11/site-packages /usr/local/lib/python3.11/site-packages
COPY --from=builder /app/src ./src

# Create non-root user for security
RUN useradd -m -u 1000 appuser
USER appuser

# Expose ports
EXPOSE 9000 9001 8080

# Health check
HEALTHCHECK --interval=30s --timeout=3s --start-period=5s --retries=3 \
    CMD python -c "import urllib.request; urllib.request.urlopen('http://localhost:8080/health')" || exit 1

# Environment variables
ENV PYTHONPATH=/app/src
ENV TCP_PORT=9000
ENV UDP_PORT=9001
ENV HTTP_PORT=8080

# Run the server
CMD ["python", "-m", "relay_server.main"]
