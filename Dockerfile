FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1
ENV PYTHONUNBUFFERED=1

WORKDIR /app

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY sandai_bot ./sandai_bot
COPY README.md .

RUN mkdir -p /data && useradd --create-home --shell /bin/bash sandai && chown -R sandai:sandai /app /data
USER sandai

CMD ["python", "-m", "sandai_bot"]
