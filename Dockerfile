FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    HOST=0.0.0.0 \
    PORT=7860 \
    WORKERS=1 \
    TIMEOUT=240

WORKDIR /app

RUN apt-get update \
    && apt-get install -y --no-install-recommends git build-essential curl \
    && rm -rf /var/lib/apt/lists/*

COPY Kronos/requirements.txt /app/Kronos/requirements.txt
COPY requirements-server.txt /app/requirements-server.txt
RUN pip install --upgrade pip "setuptools<82" wheel \
    && pip install -r /app/requirements-server.txt

COPY . /app

EXPOSE 7860

CMD ["gunicorn", "--bind", "0.0.0.0:7860", "--workers", "1", "--threads", "2", "--timeout", "240", "--access-logfile", "-", "--error-logfile", "-", "local_kronos_lab.app:app"]
