# Service A - loans (REST, SOAP, WebSocket). Build from the repository root:
#   docker build -f loan-service/Dockerfile -t scm-4046-loan-service:1.0.0 .

FROM python:3.12-slim AS stubs
RUN pip install --no-cache-dir grpcio-tools==1.86.1 protobuf==7.36.2
WORKDIR /src
COPY proto ./proto
RUN mkdir /out && python -m grpc_tools.protoc -I proto --python_out=/out --grpc_python_out=/out \
      proto/availability/availability.proto \
 && touch /out/availability/__init__.py

FROM python:3.12-slim
ENV PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1
RUN useradd --system --uid 10001 --no-create-home app
WORKDIR /app
COPY loan-service/requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY --from=stubs /out/availability ./availability
COPY loan-service/loan_service ./loan_service
COPY assignment-config.json ./assignment-config.json
# JWT_SECRET is deliberately NOT set here: it is injected at runtime (docker -e / Kubernetes Secret).
ENV CONFIG_PATH=/app/assignment-config.json AVAILABILITY_ADDR=availability-service:50051
USER app
EXPOSE 8080
CMD ["uvicorn", "loan_service.main:create_app", "--factory", "--host", "0.0.0.0", "--port", "8080"]
