# Флорачек: Telegram-бот и веб-панель. Один образ, разные команды запуска (см. docker-compose.yml).
FROM python:3.13-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1

WORKDIR /app

# зависимости отдельным слоем: при правке кода они не переустанавливаются
COPY requirements.txt .
RUN pip install -r requirements.txt

COPY flowercheck ./flowercheck
COPY assets ./assets
COPY data/price_list.csv data/shop.json ./data/
COPY cli.py .

# не root: процесс в контейнере не может менять систему образа
# кэш моделей Whisper заранее принадлежит app — иначе том whisper-models создастся от root
RUN useradd --create-home --uid 1000 app \
    && mkdir -p /app/out /home/app/.cache/huggingface \
    && chown -R app:app /app /home/app/.cache
USER app

EXPOSE 8080
CMD ["python", "-m", "flowercheck.web"]
