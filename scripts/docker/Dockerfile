FROM python:3.15-slim

# Set environment variables
ENV PYTHONUNBUFFERED=1
ENV DEBIAN_FRONTEND=noninteractive
ENV UV_COMPILE_BYTECODE=1
ENV UV_LINK_MODE=copy
ENV UV_PROJECT_ENVIRONMENT=/opt/venv
ENV PATH="/opt/venv/bin:$PATH"

# Set work directory
WORKDIR /app

# Install system dependencies and uv
RUN apt-get update \
    && apt-get install -y --no-install-recommends \
    build-essential \
    libpq-dev \
    postgresql-client \
    netcat-openbsd \
    curl \
    && rm -rf /var/lib/apt/lists/* \
    && curl -LsSf https://astral.sh/uv/install.sh | sh \
    && mv /root/.local/bin/uv /usr/local/bin/uv \
    && adduser --disabled-password --gecos '' appuser \
    && mkdir -p /opt/venv \
    && chown -R appuser:appuser /app /opt/venv

# Install Python dependencies as appuser (avoids a multi-GB chown of site-packages).
USER appuser
COPY --chown=appuser:appuser pyproject.toml uv.lock /app/
RUN uv sync --frozen --all-groups

# Copy project
COPY --chown=appuser:appuser . /app/

# Make entrypoint script executable and fix line endings (CRLF to LF)
RUN sed -i 's/\r$//' /app/scripts/docker/entrypoint.sh && \
    chmod +x /app/scripts/docker/entrypoint.sh

USER root
# So 'pyright -v /opt' with pyproject 'venv = ".venv"' resolves to the Linux image env.
RUN ln -sfn /opt/venv /opt/.venv
# Create wrapper script that fixes line endings at runtime (cross-platform compatibility)
RUN echo '#!/bin/bash' > /usr/local/bin/entrypoint-wrapper.sh && \
    echo 'set -e' >> /usr/local/bin/entrypoint-wrapper.sh && \
    echo '# Convert CRLF to LF if needed (works on both Windows and Mac/Linux)' >> /usr/local/bin/entrypoint-wrapper.sh && \
    echo 'sed "s/\r$//" /app/scripts/docker/entrypoint.sh > /tmp/entrypoint.sh && chmod +x /tmp/entrypoint.sh' >> /usr/local/bin/entrypoint-wrapper.sh && \
    echo 'exec /tmp/entrypoint.sh "$@"' >> /usr/local/bin/entrypoint-wrapper.sh && \
    chmod +x /usr/local/bin/entrypoint-wrapper.sh
USER appuser

# Expose port
EXPOSE 8000

# Set entrypoint to wrapper (enabling launch on Windows or Mac/Linux)
ENTRYPOINT ["/usr/local/bin/entrypoint-wrapper.sh"]

# Default command
CMD ["python", "manage.py", "runserver", "0.0.0.0:8000"]
