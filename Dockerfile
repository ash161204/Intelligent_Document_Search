# The whole app in one image: the website and the API on one port.
FROM node:22-alpine AS website
WORKDIR /website
COPY frontend/package.json frontend/package-lock.json ./
RUN npm ci
COPY frontend/ ./
RUN npm run build

FROM python:3.12-slim
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 PIP_NO_CACHE_DIR=1 MODEL_CACHE_DIR=/opt/models WEBSITE_DIR=/website
WORKDIR /app
COPY backend/requirements.txt .
RUN pip install -r requirements.txt
COPY backend/app ./app
COPY backend/data/stopwords.txt ./data/
COPY backend/data/samples ./data/samples

# Bake the two small search models into the image, so the server never downloads anything at start.
RUN python -c "from app.search import models; models.warm_up()"
ENV HF_HUB_OFFLINE=1

COPY --from=website /website/dist /website
RUN useradd --system app && chown -R app /opt/models
USER app
EXPOSE 8000
CMD ["sh", "-c", "exec uvicorn app.web:site --factory --host 0.0.0.0 --port ${PORT:-8000}"]
