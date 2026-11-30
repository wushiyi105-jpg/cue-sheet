FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    CUE_SHEET_DB=/data/cue-sheet.db

WORKDIR /app
COPY pyproject.toml uv.lock README.md LICENSE ./
COPY cue_sheet ./cue_sheet
COPY templates ./templates
COPY static ./static
COPY prompts ./prompts
COPY migrations ./migrations
COPY alembic.ini ./

RUN pip install --no-cache-dir .

RUN useradd --create-home --uid 10001 cue && mkdir -p /data && chown -R cue:cue /data /app
USER cue
EXPOSE 8000
CMD ["python", "-m", "cue_sheet", "web", "--host", "0.0.0.0", "--port", "8000"]
