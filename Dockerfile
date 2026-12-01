# Sentiment Analysis Agent — production image (Render / any container host).
#
# Production (Render) uses the defaults below. The three build args exist only so the
# same Dockerfile can be verified in a network-restricted environment:
#   BASE_IMAGE       base image with Python 3.12 on PATH (default: official python:3.12-slim)
#   TORCH_INDEX_URL  where to get PyTorch (default: official CPU-only wheel index)
#   model_local      optional build context holding a pre-downloaded model directory;
#                    if empty (default), the model is downloaded from the Hugging Face Hub.
ARG BASE_IMAGE=python:3.12-slim

# Empty default for the optional pre-downloaded model (override with
# `docker build --build-context model_local=/path/to/model ...`).
FROM scratch AS model_local

FROM ${BASE_IMAGE}

ARG TORCH_INDEX_URL=https://download.pytorch.org/whl/cpu
ARG MODEL_NAME=cardiffnlp/twitter-roberta-base-sentiment-latest

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    HF_HOME=/opt/hf \
    HF_HUB_OFFLINE=1 \
    SA_MODE=public \
    SA_MODEL_PATH=/opt/model \
    PORT=8501

WORKDIR /app

# CPU-only PyTorch keeps the image ~1 GB smaller than the default CUDA build.
RUN pip install --index-url "${TORCH_INDEX_URL}" "torch>=2.6"
COPY requirements.txt .
RUN pip install -r requirements.txt

# Bake the pretrained model into the image at build time (no download at request time).
RUN --mount=type=bind,from=model_local,target=/tmp/model_local \
    if [ -f /tmp/model_local/config.json ]; then \
        echo "Using pre-downloaded model" && mkdir -p /opt/model && cp -r /tmp/model_local/. /opt/model/; \
    else \
        HF_HUB_OFFLINE=0 python -c "from transformers import AutoTokenizer, AutoModelForSequenceClassification as M; \
n='${MODEL_NAME}'; AutoTokenizer.from_pretrained(n).save_pretrained('/opt/model'); \
M.from_pretrained(n).save_pretrained('/opt/model')"; \
    fi && test -f /opt/model/config.json

# Application code + public-only artefacts (no raw data: see .dockerignore).
COPY config ./config
COPY src ./src
COPY app ./app
COPY app_data ./app_data
COPY .streamlit ./.streamlit

RUN useradd --create-home appuser && mkdir -p /var/data && chown -R appuser /var/data
USER appuser

EXPOSE 8501
HEALTHCHECK --interval=30s --timeout=5s --start-period=90s CMD python -c "import urllib.request,os; urllib.request.urlopen(f'http://localhost:{os.environ.get(\"PORT\",\"8501\")}/_stcore/health')"
CMD ["sh", "-c", "streamlit run app/streamlit_app.py --server.port=${PORT} --server.address=0.0.0.0 --server.headless=true"]
