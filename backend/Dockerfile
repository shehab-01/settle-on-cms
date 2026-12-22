FROM python:3.11-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1

WORKDIR /app

# libreoffice-calc-nogui: IEQAS uploads read .xls and files openpyxl rejects (대학알리미 exports) by converting
# them to csv (ieqas/tools/libreoffice.py).
RUN apt-get update && apt-get install -y --no-install-recommends \
    build-essential \
    libreoffice-calc-nogui \
    && rm -rf /var/lib/apt/lists/*

COPY requirements.txt .
RUN pip install --upgrade pip && pip install -r requirements.txt

COPY . .

EXPOSE 3030

CMD ["uvicorn", "main:app", "--host", "0.0.0.0", "--port", "3030", "--proxy-headers", "--forwarded-allow-ips", "*"]
