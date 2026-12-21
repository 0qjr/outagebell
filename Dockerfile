FROM python:3.14-slim

WORKDIR /app
COPY pyproject.toml README.md LICENSE ./
COPY src ./src
RUN pip install --no-cache-dir .

CMD ["gunicorn", "outagebell.wsgi:application", "--workers", "1", "--threads", "8", "--graceful-timeout", "15"]
