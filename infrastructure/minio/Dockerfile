FROM alpine:3.21

RUN apk add --no-cache curl ca-certificates

# Official Docker Hub image minio/minio is no longer published.
# The binary is the last community release, pinned by SHA-256.
# Place it next to this Dockerfile (scripts/fetch-minio.sh downloads it).
COPY minio /usr/local/bin/minio
RUN chmod 0755 /usr/local/bin/minio \
    && echo "7c5bd8512c6e966455b1d198209358b2d191c77a83ab377c4073281065fb855f  /usr/local/bin/minio" | sha256sum -c -

EXPOSE 9000 9001
VOLUME ["/data"]
ENTRYPOINT ["minio"]
CMD ["server", "/data", "--console-address", ":9001"]
