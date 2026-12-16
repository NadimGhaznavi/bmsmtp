FROM docker.io/library/debian:trixie-slim AS runtime
RUN apt-get update \
    && DEBIAN_FRONTEND=noninteractive apt-get install -y --no-install-recommends \
        ca-certificates msmtp-mta stunnel4 \
    && rm -rf /var/lib/apt/lists/* \
    && ln -sf /run/bmsmtp/gmail/msmtprc /etc/msmtprc

FROM runtime AS package
RUN apt-get update && apt-get install -y --no-install-recommends python3
WORKDIR /opt/prod/bmsmtp
COPY scripts/check-cmdb.py /build/check-cmdb.py
COPY --chmod=0644 bmsmtp/constants/DBMSMTP.py bmsmtp/constants/
COPY --chmod=0644 relay/stunnel.conf relay/
COPY --chmod=0755 relay/session relay/
RUN python3 -B /build/check-cmdb.py --name BMSMTP bmsmtp/constants/DBMSMTP.py \
    && test -x /usr/bin/stunnel4 && test -x /usr/bin/msmtpd && test -x /usr/bin/msmtp \
    && sh -n relay/session \
    && python3 -B -c 'from bmsmtp.constants.DBMSMTP import DBMSMTP; print(DBMSMTP.VERSION)' > .deployment-version

FROM runtime
WORKDIR /opt/prod/bmsmtp
COPY --from=package /opt/prod/bmsmtp/ ./
USER 65532:65532
EXPOSE 2465/tcp
ENTRYPOINT ["/usr/bin/stunnel4", "/opt/prod/bmsmtp/relay/stunnel.conf"]
