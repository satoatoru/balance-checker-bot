FROM python:3.12-slim

WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY bot.py .
COPY balance_bot ./balance_bot

# Balances are stored here; mount a volume to keep them between runs.
ENV BALANCE_DATA_FILE=/data/balances.json
VOLUME /data

CMD ["python", "bot.py"]
