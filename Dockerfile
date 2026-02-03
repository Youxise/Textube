# Multi-stage build for smaller image
FROM python:3.10-slim AS builder

# Install system dependencies
RUN apt-get update && apt-get install -y \
    ffmpeg \
    git \
    && rm -rf /var/lib/apt/lists/*

# Set working directory
WORKDIR /app

# Copy requirements first for better caching
COPY requirements.txt .

# Install Python dependencies with optimizations
# Use pre-built wheels and skip unnecessary dependencies
RUN pip install --no-cache-dir --upgrade pip wheel && \
    pip install --no-cache-dir \
    --only-binary=:all: \
    --index-url https://download.pytorch.org/whl/cpu \
    torch torchaudio && \
    pip install --no-cache-dir -r requirements.txt

# Pre-download Whisper model to avoid download on every container start
# This significantly reduces startup time!
RUN python -c "import whisper; whisper.load_model('base')"

# Final stage
FROM python:3.10-slim

# Install runtime dependencies only
RUN apt-get update && apt-get install -y \
    ffmpeg \
    && rm -rf /var/lib/apt/lists/*

# Create app user
RUN useradd -m -u 1000 appuser

WORKDIR /app

# Copy installed packages from builder
COPY --from=builder /usr/local/lib/python3.10/site-packages /usr/local/lib/python3.10/site-packages
COPY --from=builder /usr/local/bin /usr/local/bin

# Copy pre-downloaded Whisper models from builder
COPY --from=builder /root/.cache/whisper /home/appuser/.cache/whisper

# Copy application code
COPY . .

# Create necessary directories
RUN mkdir -p uploads cache && \
    chown -R appuser:appuser /app /home/appuser/.cache

# Switch to non-root user
USER appuser

# Expose port
EXPOSE 5000

# Health check
HEALTHCHECK --interval=30s --timeout=10s --start-period=40s --retries=3 \
    CMD python -c "import requests; requests.get('http://localhost:5000/', timeout=5)"

# Run application
CMD ["python", "app.py"]
