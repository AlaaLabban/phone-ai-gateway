FROM python:3.12-slim
RUN pip install --no-cache-dir faster-whisper piper-tts
WORKDIR /app
COPY phone_ai.py .
ENV HF_HOME=/models PYTHONUNBUFFERED=1
CMD ["python", "-u", "phone_ai.py"]
