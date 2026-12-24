FROM node:24-slim AS web
WORKDIR /app
COPY package.json package-lock.json ./
RUN npm ci
COPY tsconfig.json vite.config.ts ./
COPY static static
COPY src src
RUN npm run build

FROM python:3.12-slim
WORKDIR /app/backend
ENV PYTHONUNBUFFERED=1
RUN pip install --no-cache-dir uv
COPY backend/pyproject.toml backend/uv.lock ./
RUN uv sync --locked --no-dev --no-cache
COPY backend .
COPY --from=web /app/build /app/build

EXPOSE 29130
CMD [".venv/bin/uvicorn", "app:app", "--host", "0.0.0.0", "--port", "29130"]
