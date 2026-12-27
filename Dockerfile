
FROM python:3.13-slim

# Install Git (required to clone GitHub repositories)
RUN apt-get update && apt-get install -y --no-install-recommends \
    git curl ca-certificates \
    && rm -rf /var/lib/apt/lists/*

# Install uv
COPY --from=ghcr.io/astral-sh/uv:latest /uv /uvx /bin/

WORKDIR /app

# Python and uv configuration
ENV PATH="/app/.venv/bin:$PATH" \
    PYTHONPATH=/app \
    PYTHONUNBUFFERED=1 \
    UV_COMPILE_BYTECODE=1 \
    UV_LINK_MODE=copy

# Copy workspace dependency metadata
COPY pyproject.toml uv.lock ./
COPY pipline/pyproject.toml ./pipline/pyproject.toml
COPY backend/pyproject.toml ./backend/pyproject.toml

# Install dependencies for both workspace members.
# Local workspace packages are imported directly from /app.
RUN uv sync --frozen --no-dev --all-packages --no-install-workspace

# Copy application source code
COPY pipline ./pipline
COPY backend ./backend
COPY scripts ./scripts

# Download Chroma's default embedding model during image build
# Download Chroma ONNX model with retries
RUN set -eux; \
    MODEL_DIR=/root/.cache/chroma/onnx_models/all-MiniLM-L6-v2; \
    mkdir -p "$MODEL_DIR"; \
    curl --fail --location --show-error \
        --retry 5 \
        --retry-all-errors \
        --retry-delay 5 \
        --connect-timeout 30 \
        --max-time 900 \
        "https://chroma-onnx-models.s3.amazonaws.com/all-MiniLM-L6-v2/onnx.tar.gz" \
        -o "$MODEL_DIR/onnx.tar.gz.part"; \
    echo "913d7300ceae3b2dbc2c50d1de4baacab4be7b9380491c27fab7418616a16ec3  $MODEL_DIR/onnx.tar.gz.part" \
        | sha256sum -c -; \
    mv "$MODEL_DIR/onnx.tar.gz.part" "$MODEL_DIR/onnx.tar.gz"

# Verify and extract the cached model using Chroma
RUN python -c "from chromadb.utils import embedding_functions as e; e.DefaultEmbeddingFunction()(['warm up'])"

# Build the pre-indexed demo repository into the Docker image
RUN GOOGLE_API_KEY=build-placeholder \
    GROQ_API_KEY=build-placeholder \
    CHROMA_PATH=/app/seed_vectors \
    python scripts/build_seed.py

# Runtime vector storage is temporary.
# Seed vectors will be copied here during application startup.
ENV SEED_VECTORS=/app/seed_vectors \
    CHROMA_PATH=/tmp/vector_store

WORKDIR /app/backend

EXPOSE 8000

CMD ["sh", "-c", "uvicorn main:app --host 0.0.0.0 --port ${PORT:-8000}"]
