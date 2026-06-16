FROM python:3.11-slim

WORKDIR /app

COPY pyproject.toml .
COPY src/ src/
COPY config/ config/

RUN pip install --no-cache-dir .

EXPOSE 8082

CMD ["prometheus", "serve", "--host", "0.0.0.0", "--port", "8082"]
