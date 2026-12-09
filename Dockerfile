FROM node:20-slim AS frontend
WORKDIR /build
COPY package.json package-lock.json .npmrc ./
RUN npm ci --no-audit --no-fund
COPY index.html tsconfig.json vite.config.ts tailwind.config.js postcss.config.js ./
COPY src ./src
COPY public ./public
RUN npm run build

FROM python:3.12-slim
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
WORKDIR /app
COPY backend/requirements.txt ./backend/requirements.txt
RUN pip install --no-cache-dir -r backend/requirements.txt
COPY backend ./backend
COPY scripts/start-production.sh scripts/start-production.py ./scripts/
COPY docs/examples ./docs/examples
COPY --from=frontend /build/dist ./dist
# Static collection needs settings, but no real deployment secrets or database.
RUN DJANGO_DEBUG=1 python backend/manage.py collectstatic --noinput \
    && useradd --create-home app \
    && chown -R app:app /app
USER app
ENV DJANGO_DEBUG=0
CMD ["sh", "scripts/start-production.sh"]
