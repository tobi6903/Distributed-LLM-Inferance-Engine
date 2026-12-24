# One image for both roles: the server (worker) and the gateway. Runs on CPU only.
# The model is not baked in; mount it at /app/models.
FROM python:3.11-slim
ENV PYTHONUNBUFFERED=1 PIP_NO_CACHE_DIR=1
WORKDIR /app
COPY requirements.txt .
# On Intel/AMD, the default PyTorch download includes GPU libraries we cannot use.
RUN if [ "$(uname -m)" = "x86_64" ]; then \
      pip install torch==2.5.1 --index-url https://download.pytorch.org/whl/cpu; fi \
    && pip install -r requirements.txt
COPY engine engine
COPY server server
COPY gateway gateway
RUN useradd --create-home app
USER app
EXPOSE 8000
CMD ["python", "-m", "server", "--host", "0.0.0.0", "--prefix-cache"]
