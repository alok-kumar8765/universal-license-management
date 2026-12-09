FROM python:3.11-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1

WORKDIR /app

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY sdk/python_license_sdk /tmp/python_license_sdk
RUN pip install --no-cache-dir --no-build-isolation --no-deps /tmp/python_license_sdk && rm -rf /tmp/python_license_sdk

COPY . .

EXPOSE 8000

CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]