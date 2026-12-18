FROM golang:bookworm AS builder

ENV GOTOOLCHAIN=auto
WORKDIR /app
COPY go.mod go.sum ./
RUN go mod download
COPY cmd ./cmd
COPY internal ./internal
RUN CGO_ENABLED=0 GOOS=linux go build -ldflags="-s -w" -o /buyamia-go-fiber ./cmd/server

FROM gcr.io/distroless/static-debian12:nonroot AS runtime
COPY --from=builder /buyamia-go-fiber /buyamia-go-fiber
ENV BIND_HOST=0.0.0.0
EXPOSE 8003
ENTRYPOINT ["/buyamia-go-fiber"]
