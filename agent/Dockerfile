FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1

WORKDIR /app

COPY requirements.txt ./
RUN pip install --no-cache-dir -i https://pypi.tuna.tsinghua.edu.cn/simple -r requirements.txt

COPY . .

EXPOSE 8001
# 单进程：多轮方案上下文是进程内内存态，禁止 --workers > 1 或多副本
CMD ["uvicorn", "main:app", "--host", "0.0.0.0", "--port", "8001"]
