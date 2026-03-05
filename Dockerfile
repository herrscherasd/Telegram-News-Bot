FROM python:3.11-slim

WORKDIR /app

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY ../../Downloads .

ENV DB_PATH=/data/news.db

VOLUME ["/data"]

CMD ["python", "bot.py"]
