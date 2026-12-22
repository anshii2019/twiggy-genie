FROM node:24-bookworm-slim AS ui
WORKDIR /app
COPY package*.json ./
RUN npm ci
COPY app ./app
COPY public ./public
COPY tsconfig.json next.config.mjs postcss.config.mjs tailwind.config.js ./
RUN npm run build

FROM python:3.13-slim
WORKDIR /app
ENV PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt && useradd -m twiggy && chown twiggy /app
COPY *.py ./
COPY 1797832421911-twiggy_genie_v1 ./1797832421911-twiggy_genie_v1
COPY --from=ui /app/out ./out
USER twiggy
EXPOSE 8000
CMD ["sh","-c","exec python -m uvicorn main:app --host 0.0.0.0 --port ${PORT:-8000} --no-access-log"]
