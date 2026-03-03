FROM python:3.12-slim

WORKDIR /app

COPY pyproject.toml README.md sample_metadata.json ./
COPY repo_ranker ./repo_ranker
COPY tests ./tests

RUN pip install --no-cache-dir -e .[test]

ENTRYPOINT ["python", "-m", "repo_ranker"]
