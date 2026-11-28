FROM python:3.11-slim
WORKDIR /app
# scikit-learn surumu, modeli egittigimiz surumle ayni olmali (pickle uyumlulugu)
RUN pip install --no-cache-dir fastapi "uvicorn[standard]" "scikit-learn==1.9.1" pandas joblib
COPY src/ src/
COPY models/ models/
EXPOSE 8000
CMD ["uvicorn", "src.serve:app", "--host", "0.0.0.0", "--port", "8000"]
