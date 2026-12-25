FROM python:3.12-slim

# tesseract (English + Hindi) powers the "upload a screenshot" feature
RUN apt-get update && apt-get install -y --no-install-recommends tesseract-ocr tesseract-ocr-hin \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY . .
# build the dataset and train the production model into the image (~10s)
RUN python data/generate_india.py --n 7000 --out data/processed/india.csv \
    && PYTHONPATH=src python -c "from scamshield.train import train_and_save; train_and_save()"

ENV PYTHONPATH=src PORT=7860
EXPOSE 7860
HEALTHCHECK CMD python -c "import urllib.request; urllib.request.urlopen('http://localhost:${PORT}/health')"
CMD ["sh", "-c", "uvicorn scamshield.api:app --host 0.0.0.0 --port ${PORT}"]
