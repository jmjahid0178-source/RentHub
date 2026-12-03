FROM python:3.12-slim

# ─── System dependencies ───────────────────────────────────────────────────
RUN apt-get update && apt-get install -y \
    build-essential \
    curl \
    libpq-dev \
    tesseract-ocr \
    tesseract-ocr-eng \
    tesseract-ocr-ben \
    libglib2.0-0 \
    libgl1 \
    && rm -rf /var/lib/apt/lists/*

# ─── Working directory ─────────────────────────────────────────────────────
WORKDIR /app

# ─── Install Python dependencies ───────────────────────────────────────────
COPY requirements.txt .
RUN pip install --no-cache-dir --upgrade pip \
    && pip install --no-cache-dir -r requirements.txt

# ─── Copy application code ─────────────────────────────────────────────────
COPY . .

# ─── Create uploads and private identity storage directories ───────────────
RUN mkdir -p /app/uploads /app/private_storage/identity_verification

# Prevent Tesseract OpenMP thread contention on low-CPU containers (Render 0.1 vCPU / 512MB)
ENV OMP_THREAD_LIMIT=1

# ─── Non-root user for security ────────────────────────────────────────────
RUN addgroup --system appgroup && adduser --system --ingroup appgroup appuser
RUN chown -R appuser:appgroup /app
USER appuser

# ─── Expose port ───────────────────────────────────────────────────────────
EXPOSE 8000

# ─── Health check ──────────────────────────────────────────────────────────
HEALTHCHECK --interval=30s --timeout=10s --start-period=40s --retries=3 \
    CMD curl -f http://localhost:8000/api/v1/health || exit 1

# ─── Entry point (supports Render dynamic $PORT; default 1 worker for 512MB RAM) ─
CMD ["sh", "-c", "uvicorn app.main:app --host 0.0.0.0 --port ${PORT:-8000} --workers ${WEB_CONCURRENCY:-1}"]
