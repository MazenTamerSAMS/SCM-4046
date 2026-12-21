# Service B - copy availability (gRPC). Build from the repository root:
#   docker build -f availability-service/Dockerfile -t scm-4046-availability-service:1.0.0 .

# Stage 1: generate the typed gRPC stubs from the shared .proto contract
FROM python:3.12-slim AS stubs
RUN pip install --no-cache-dir grpcio-tools==1.86.1 protobuf==7.36.2
WORKDIR /src
COPY proto ./proto
RUN mkdir /out && python -m grpc_tools.protoc -I proto --python_out=/out --grpc_python_out=/out \
      proto/availability/availability.proto \
 && touch /out/availability/__init__.py

# Stage 2: runtime image
FROM python:3.12-slim
ENV PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1
RUN useradd --system --uid 10001 --no-create-home app
WORKDIR /app
COPY availability-service/requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY --from=stubs /out/availability ./availability
COPY availability-service/availability_service ./availability_service
COPY assignment-config.json ./assignment-config.json
ENV CONFIG_PATH=/app/assignment-config.json GRPC_LISTEN=[::]:50051
USER app
EXPOSE 50051
CMD ["python", "-m", "availability_service.server"]
