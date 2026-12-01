# RebirthProof isolated Java worker: OpenJDK 17 + trusted harness, no network at runtime.
# Dependencies, the harness and a class-data-sharing archive are built at image-build time,
# before any untrusted code runs. The archive is read-only at runtime.
FROM debian:bookworm-slim
RUN apt-get update \
 && apt-get install -y --no-install-recommends openjdk-17-jdk-headless python3 \
 && rm -rf /var/lib/apt/lists/*
COPY driver.py /opt/rp/driver.py
COPY Harness.java Warm.java /opt/rp/build/
RUN mkdir -p /opt/rp/hc /tmp/warm \
 && javac -d /opt/rp/hc /opt/rp/build/Harness.java \
 && jar cf /opt/rp/harness.jar -C /opt/rp/hc . && rm -rf /opt/rp/hc \
 && javac -d /tmp/warm /opt/rp/build/Warm.java \
 && printf 'w1\n1\nx' > /tmp/warm/cases.bin \
 && java -Drp.cds=true -XX:ArchiveClassesAtExit=/opt/rp/rp.jsa -Xmx256m -XX:+UseSerialGC -XX:TieredStopAtLevel=1 \
      -cp /opt/rp/harness.jar Harness Warm /tmp/warm/cases.bin 0 2000 65536 /tmp/warm 1 \
 && rm -rf /opt/rp/build /tmp/warm && chmod 444 /opt/rp/rp.jsa
USER 65534:65534
WORKDIR /work
ENTRYPOINT ["python3", "-I", "/opt/rp/driver.py"]
