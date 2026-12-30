FROM python:3.11-slim
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY app.py config.example.yaml ./
# OpenShift rastgele UID ile calistirir: dosyalar herkesce okunabilir olmali
RUN chmod -R a+rX /app
# root olmayan kullanici (OpenShift rastgele UID ile de calisir)
USER 10001
EXPOSE 8080
CMD ["uvicorn", "app:app", "--host", "0.0.0.0", "--port", "8080"]
