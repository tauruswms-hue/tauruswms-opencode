FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1

WORKDIR /app

COPY requirements.txt .
RUN pip install -r requirements.txt

COPY . .

EXPOSE 5000 5001

# Servidor WSGI (waitress). El panel admin se sirve con admin:app en el 5001.
CMD ["waitress-serve", "--listen=0.0.0.0:5000", "--threads=8", "app:app"]
