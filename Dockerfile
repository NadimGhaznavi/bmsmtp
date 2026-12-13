FROM docker.io/library/debian:trixie-slim AS runtime
RUN apt-get update \
    && DEBIAN_FRONTEND=noninteractive apt-get install -y --no-install-recommends \
        ca-certificates msmtp-mta stunnel4 \
    && rm -rf /var/lib/apt/lists/* \
    && ln -sf /run/bmsmtp/gmail/msmtprc /etc/msmtprc

FROM runtime AS package
RUN apt-get update && apt-get install -y --no-install-recommends python3
WORKDIR /build
COPY scripts/install.py scripts/check-cmdb.py scripts/install.sh scripts/
COPY bmsmtp/constants/DBMSMTP.py bmsmtp/constants/
COPY relay/session relay/stunnel.conf relay/
RUN scripts/install.sh

FROM runtime
WORKDIR /opt/prod/bmsmtp
COPY --from=package /opt/prod/bmsmtp/ ./
USER 65532:65532
EXPOSE 2465/tcp
ENTRYPOINT ["/usr/bin/stunnel4", "/opt/prod/bmsmtp/relay/stunnel.conf"]
