# UC-CONSTANTS · Keep the advertised relay listener reachable

[Project scenarios](../README.md) · [Authenticated submission](../UC-RELAY.md) · [Constants contract](../../../.agents/skills/bmforge-constants/references/specification.md)

## Use case

A maintainer changes the relay listener. Before publishing the image, they need to know that clients on **either** node will reach the endpoint declared in CMDB. A patch in one node's overlay must not silently change that endpoint.

## Design and artifacts

[DBMSMTP.CMDB_NETWORK](../../../bmsmtp/constants/DBMSMTP.py) owns the service name, bind address and port. The [stunnel configuration](../../../relay/stunnel.conf) binds that address and port; the [Dockerfile](../../../Dockerfile) exposes the TCP port. The [base DaemonSet](../../../k8s/base/relay.yaml) maps it from host to container and probes the named port. The test renders [Neuromancer](../../../k8s/neuromancer/kustomization.yaml) and [Wintermute](../../../k8s/wintermute/kustomization.yaml) separately, as the operator does.

## Acceptance

[ListenerContractTest](../../../tests/test_relay.py) compares the stunnel service and binding, the built image's exposed ports, and each rendered DaemonSet's named TCP port, host port, container port and readiness target against the declaration. The SMTP fixture substitutes an ephemeral loopback port only after matching the declared production binding exactly once.

**Evidence (2026-12-16):** all 16 tests passed with Podman and local kubectl rendering. In disposable copies, changing only the stunnel address, the image's exposed port, Neuromancer's host port, or Wintermute's container port failed the corresponding check. These are build-time checks; they do not establish live node reachability.
