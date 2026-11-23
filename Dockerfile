# Clinic-mail end-user image: the built wheel already contains the SPA, the
# knowledge base, the corpus and the migrations (T22, S69).
FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    CLINIC_HOME=/data

WORKDIR /app

COPY wheel/ /wheel/
RUN set -e; \
    wheel="$(ls /wheel/*.whl | head -n 1)"; \
    pip install --no-cache-dir "${wheel}[openai]"; \
    rm -rf /wheel

RUN useradd --create-home --uid 10001 clinic \
    && mkdir -p /data \
    && chown -R clinic:clinic /data

USER clinic

VOLUME ["/data"]
EXPOSE 23000

CMD ["clinic-mail", "serve", "--host", "0.0.0.0"]
