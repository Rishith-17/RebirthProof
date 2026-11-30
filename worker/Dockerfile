# RebirthProof isolated execution worker: GnuCOBOL + Python, no network at runtime.
FROM debian:bookworm-slim
RUN apt-get update \
 && apt-get install -y --no-install-recommends gnucobol3 python3 \
 && rm -rf /var/lib/apt/lists/*
COPY driver.py /opt/rp/driver.py
USER 65534:65534
WORKDIR /work
ENTRYPOINT ["python3", "-I", "/opt/rp/driver.py"]
