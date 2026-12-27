FROM python:3.12-slim
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 PIP_NO_CACHE_DIR=1
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
RUN groupadd --gid 10001 querymind && useradd --uid 10001 --gid 10001 --no-create-home querymind \
    && mkdir -p /app/.querymind_data && chown 10001:10001 /app/.querymind_data
COPY app ./app
COPY verify_db.py verify_container.py verify_security.py ./
USER 10001:10001
EXPOSE 8000
CMD ["python", "-m", "uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]
