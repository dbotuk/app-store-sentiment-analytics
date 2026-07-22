FROM python:3.11-slim

ENV PYTHONDONTWRITEBYTECODE=1
ENV PYTHONUNBUFFERED=1
ENV PIP_DISABLE_PIP_VERSION_CHECK=1

WORKDIR /app

RUN python -m pip install --upgrade pip

COPY pyproject.toml README.md ./
COPY app ./app

RUN pip install --no-cache-dir --index-url https://download.pytorch.org/whl/cpu "torch>=2.3.0,<3"
RUN pip install --no-cache-dir -e .

COPY .env.example ./
COPY docs ./docs
COPY scripts ./scripts

EXPOSE 8000

CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]
