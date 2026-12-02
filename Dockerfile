FROM python:3.12-slim

# 讓 print() 立刻輸出，不被緩衝 → /ask 失敗時的錯誤才會即時出現在 Cloud Logging
ENV PYTHONUNBUFFERED=1

WORKDIR /app

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY data/chunks.jsonl ./data/chunks.jsonl
COPY src/ ./src/

# 程式用相對路徑讀 data/chunks.jsonl、用 from src import search，
# 所以一定要在 /app 底下啟動
CMD ["sh", "-c", "exec uvicorn src.api:app --host 0.0.0.0 --port ${PORT:-8080}"]