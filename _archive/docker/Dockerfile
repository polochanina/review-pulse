# One image, four services (selected by the compose `command`). Multi-stage: wheels are built once,
# the runtime layer has no compilers. Same image is what ECS/App Runner will run in step 2.
FROM python:3.12-slim AS build
WORKDIR /src
COPY pyproject.toml ./
COPY src ./src
RUN pip install --no-cache-dir --upgrade pip && pip wheel --no-cache-dir --wheel-dir /wheels .

FROM python:3.12-slim
ENV PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1
WORKDIR /app
COPY --from=build /wheels /wheels
RUN pip install --no-cache-dir /wheels/* && rm -rf /wheels \
    && useradd --create-home --uid 1000 app
COPY config ./config
COPY data/fixtures ./data/fixtures
COPY ops ./ops
COPY src/reviewpulse/services/ui/app.py ./ui_app.py
ENV PLACES_FILE=/app/config/places.yaml DATA_DIR=/app/data
USER app
EXPOSE 8001 8002 8501
CMD ["uvicorn", "reviewpulse.services.agent.app:app", "--host", "0.0.0.0", "--port", "8002"]
