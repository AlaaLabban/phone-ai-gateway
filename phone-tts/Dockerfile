FROM python:3.12-slim
RUN apt-get update && apt-get install -y --no-install-recommends git ffmpeg libsndfile1 && rm -rf /var/lib/apt/lists/*
RUN pip install --no-cache-dir torch torchaudio --index-url https://download.pytorch.org/whl/cpu
RUN pip install --no-cache-dir "transformers>=5.3.0" soundfile scipy numpy \
 && pip install --no-cache-dir git+https://github.com/Oddadmix/Lahgtna-OmniVoice.git@c23421594e2d11c8b48a055619651412f18f7f35
WORKDIR /app
COPY tts_service.py .
ENV PYTHONUNBUFFERED=1 HF_HOME=/models/hf-lahgtna HF_HUB_OFFLINE=1 TRANSFORMERS_OFFLINE=1
CMD ["python", "-u", "tts_service.py"]
