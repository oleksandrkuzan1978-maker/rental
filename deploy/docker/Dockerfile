FROM python:3.13-slim-bookworm

ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 PIP_NO_CACHE_DIR=1
RUN apt-get update && apt-get install -y --no-install-recommends \
    default-libmysqlclient-dev pkg-config build-essential gosu \
    && rm -rf /var/lib/apt/lists/* \
    && groupadd --gid 10001 rental \
    && useradd --uid 10001 --gid rental --create-home rental

WORKDIR /rental
COPY requirements.txt ./
COPY deploy/docker/requirements-docker.txt ./
RUN pip install -r requirements-docker.txt
COPY --chown=rental:rental . .
USER rental

CMD ["gunicorn", "--bind", "0.0.0.0:8000", "config.wsgi:application"]
