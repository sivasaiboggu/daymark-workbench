FROM python:3.12-slim
WORKDIR /app
# Seed the named volume with a private directory owned by the runtime UID/GID.
RUN useradd --create-home --uid 10001 --user-group daymark \
    && install -d -o daymark -g daymark -m 0700 /data /jobs \
    && install -o daymark -g daymark -m 0600 /dev/null /data/.daymark-volume \
    && install -o daymark -g daymark -m 0600 /dev/null /jobs/.daymark-volume
COPY server.py /app/server.py
COPY web /app/web
COPY typed_runner /app/typed_runner
USER daymark
EXPOSE 4867
CMD ["python", "-B", "server.py", "--data", "/data"]
