# Base fixa: mesma patch do pinning do resto de Infra/ (tag exata, nunca latest).
FROM python:3.13.5-slim-bookworm

RUN useradd --system --uid 10001 apps
WORKDIR /opt/apps
COPY app.py ./
COPY static ./static
USER apps
ENTRYPOINT ["python3", "-I", "/opt/apps/app.py"]
CMD ["--host", "127.0.0.1", "--port", "8700", "--data", "/data"]
