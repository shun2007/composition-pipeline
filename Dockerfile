FROM python:3.12-slim

WORKDIR /app

COPY pyproject.toml README.md ./
COPY composition_pipeline ./composition_pipeline

RUN pip install --no-cache-dir .

ENTRYPOINT ["composition-pipeline"]
CMD ["--help"]
