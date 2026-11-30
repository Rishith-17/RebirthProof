# RebirthProof isolated Java worker: OpenJDK 17 + trusted harness, no network at runtime.
# Dependencies and the harness are built at image-build time, before any untrusted code runs.
FROM debian:bookworm-slim
RUN apt-get update \
 && apt-get install -y --no-install-recommends openjdk-17-jdk-headless python3 \
 && rm -rf /var/lib/apt/lists/*
COPY driver.py /opt/rp/driver.py
COPY Harness.java /opt/rp/harness/Harness.java
RUN javac -d /opt/rp/harness /opt/rp/harness/Harness.java && rm /opt/rp/harness/Harness.java
USER 65534:65534
WORKDIR /work
ENTRYPOINT ["python3", "-I", "/opt/rp/driver.py"]
