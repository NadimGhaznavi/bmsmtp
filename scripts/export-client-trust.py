#!/usr/bin/python3
"""Export public client trust on an IPA-enrolled admin machine, not in the relay."""
import argparse
import base64
from pathlib import Path
import ssl
import subprocess
import sys


def trust_bundle(issuer, certs):
    def openssl(args, pem):
        return subprocess.run(["openssl", *args], input=pem, capture_output=True, check=True).stdout

    ca = issuer.read_bytes()
    # OpenSSL needs explicit trust to terminate the chain at a non-root issuer.
    # stunnel also needs ordinary PEM to advertise that issuer in CertificateRequest.
    trusted = openssl(["x509", "-addtrust", "clientAuth", "-trustout"], ca)
    bundle = [trusted, openssl(["x509"], ca)]
    for pem in certs:
        openssl(["verify", "-partial_chain", "-trusted", str(issuer), "-purpose", "sslclient"], pem)
        bundle.append(pem)
    return b"".join(bundle)


def main():
    from ipalib import api  # supplied by FreeIPA on the admin machine
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("issuer", type=Path, help="PEM for the dedicated client issuing sub-CA")
    parser.add_argument("--ca", default="bmsmtp-clients", help="FreeIPA sub-CA name")
    args = parser.parse_args()
    api.bootstrap(context="cli")
    api.finalize()
    api.Backend.rpcclient.connect()
    response = api.Command.cert_find(cacn=args.ca, status="VALID", sizelimit=0, all=True)
    if response["truncated"]:
        sys.exit("Incomplete IPA result; trust was not exported")
    certificates = []
    for cert in response["result"]:
        if cert["cacn"] != args.ca or cert["revoked"]:
            continue
        der = base64.b64decode(cert["certificate"])
        certificates.append(ssl.DER_cert_to_PEM_cert(der).encode("ascii"))
    sys.stdout.buffer.write(trust_bundle(args.issuer, certificates))


if __name__ == "__main__":
    main()
