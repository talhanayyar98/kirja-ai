# Backend image: Python, the API code, and Tesseract OCR with Finnish language data.
FROM python:3.13-slim

# Tesseract is installed here, not called as a service, because OCR must run locally:
# raw letters (with personal data) never leave this container. tesseract-ocr-fin adds
# the Finnish model; the English model comes with tesseract-ocr.
RUN apt-get update \
    && apt-get install --yes --no-install-recommends tesseract-ocr tesseract-ocr-fin \
    && rm -rf /var/lib/apt/lists/*

# uv binary pinned to the same version used to create uv.lock.
COPY --from=ghcr.io/astral-sh/uv:0.13.9 /uv /uvx /bin/

WORKDIR /app
ENV UV_COMPILE_BYTECODE=1 \
    UV_LINK_MODE=copy \
    PATH="/app/.venv/bin:$PATH"

# Dependencies get their own layer, so editing code does not reinstall them.
# --locked fails the build if uv.lock is out of date instead of silently re-resolving.
# uv's download cache lives in a build cache mount, not in the image: it held a second
# copy of every wheel (the spaCy model alone is 231 MB) and doubled the layer's size.
COPY pyproject.toml uv.lock .python-version ./
RUN --mount=type=cache,target=/root/.cache/uv \
    uv sync --locked --no-dev --no-install-project

COPY app ./app
COPY scripts ./scripts

# Run as an unprivileged user: the process handles untrusted uploads.
RUN useradd --create-home --uid 10001 kirje
USER kirje

# Created here, owned by kirje, so the model-cache volume mounted on it (see
# docker-compose.yml) is writable by the app. Hugging Face's library would otherwise also
# send usage telemetry when it downloads the embedding model; that is switched off.
RUN mkdir -p /home/kirje/.cache/huggingface
ENV HF_HUB_DISABLE_TELEMETRY=1

EXPOSE 8000
CMD ["./scripts/start.sh"]
