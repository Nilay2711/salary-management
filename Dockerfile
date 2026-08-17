# Two stages: build the React app with Node, then run FastAPI with the built
# assets copied in. The result is a single image serving both the API and the UI
# from one origin, so there is one thing to deploy and the two can never drift
# out of version with each other.

FROM node:22-alpine AS frontend

WORKDIR /build

# Copy manifests first so the dependency layer is cached until they change.
COPY frontend/package.json frontend/package-lock.json ./
RUN npm ci

COPY frontend/ ./
RUN npm run build


FROM python:3.11-slim

WORKDIR /app/backend

ENV PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    STATIC_DIR=/app/frontend/dist \
    DATABASE_URL=sqlite:///./salary.db

COPY backend/requirements.txt ./
RUN pip install --no-cache-dir -r requirements.txt

COPY backend/ ./
COPY --from=frontend /build/dist /app/frontend/dist

EXPOSE 8000

# Seed only when the database is absent, so a restart with a persistent volume
# keeps whatever the user recorded. Without a volume the filesystem is
# ephemeral, the database is gone on restart, and the seed runs again - which
# for demo data is the desired behaviour.
CMD ["sh", "-c", "\
if [ ! -f salary.db ]; then python seed.py --employees \"${SEED_EMPLOYEES:-10000}\"; fi && \
exec uvicorn app.main:app --host 0.0.0.0 --port \"${PORT:-8000}\""]
