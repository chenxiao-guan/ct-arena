# syntax=docker/dockerfile:1

# The ct-engine wheel is not on PyPI yet. Pass a pip-installable spec that the build
# container can reach, e.g. a release-asset URL:
#   docker build -f deploy/Dockerfile --build-arg CT_ENGINE_SPEC=<url-or-wheel> .
# Once published, the default pin below works unchanged.
FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1

WORKDIR /app

ARG CT_ENGINE_SPEC=ct-engine==0.2.1
RUN pip install --no-cache-dir "$CT_ENGINE_SPEC"

COPY pyproject.toml README.md LICENSE ./
COPY server ./server
COPY contracts ./contracts

RUN pip install --no-cache-dir --no-deps . \
    && useradd --create-home --uid 10001 arena

USER arena
EXPOSE 8000

HEALTHCHECK --interval=30s --timeout=5s --start-period=10s --retries=3 \
    CMD python -c "import urllib.request,sys; sys.exit(0 if urllib.request.urlopen('http://127.0.0.1:8000/healthz', timeout=3).status == 200 else 1)"

CMD ["python", "-m", "ct_arena", "--host", "0.0.0.0", "--port", "8000"]
