FROM python:3.13-slim AS base
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 PIP_NO_CACHE_DIR=1 PIP_DISABLE_PIP_VERSION_CHECK=1 PIP_ROOT_USER_ACTION=ignore
WORKDIR /srv
COPY app/requirements.txt app/requirements.txt
RUN pip install -r app/requirements.txt

FROM base AS test
COPY app/requirements-dev.txt app/requirements-dev.txt
RUN pip install -r app/requirements-dev.txt
COPY . .
CMD ["pytest", "-q"]

FROM base AS runtime
RUN useradd --system --uid 10001 --no-create-home alfandega
COPY api api
COPY db db
COPY app/alfandega app/alfandega
ENV PYTHONPATH=/srv/app
ARG VERSION=dev
ENV DD_VERSION=$VERSION
USER 10001
EXPOSE 8000
HEALTHCHECK NONE
CMD ["python", "-m", "alfandega.api"]
