# Transparent capture on Android (no app change)

Read this when the app is Flutter, targets API 24+ without a debug
`network_security_config`, or is a release-config build you cannot rebuild. The
plain `network attach` sets the device's **global HTTP proxy** and trusts the CA
in the **user** store. That captures nothing from a Flutter app: `dart:io`
ignores the Android global proxy, and apps targeting API 24+ do not trust user
CAs. Transparent capture routes the whole emulator through the proxy at launch
and puts the CA in the **system** store, with zero changes to the app.

## Order matters

`-http-proxy` is a **launch-time** emulator flag, so pick the proxy port up front
and pass the *same* port to the boot and to `network start`. The emulator
tolerates the proxy being down at boot and connects once `network start` brings
it up on that fixed port. This is the order verified live on a rooted API 37
emulator:

```bash
# 1. Boot a dedicated, rootable AVD ROUTED through a chosen port (here 18091).
#    `-http-proxy` cannot be injected into an already-running emulator.
python3 <autonom-root>/scripts/autonom.py devices boot --avd Autonom_Mitm_API37 --http-proxy 127.0.0.1:18091
# -> note the serial it reports (e.g. emulator-5554); use it as <serial> below

# 2. Own a session on that emulator
python3 <autonom-root>/scripts/autonom.py session start --serial <serial> --app-id com.example.app

# 3. Start the proxy on the SAME port the emulator was routed to
python3 <autonom-root>/scripts/autonom.py network start --port 18091 --i-understand-mitm

# 4. Install the MITM CA into the SYSTEM trust store (reversible; needs root)
python3 <autonom-root>/scripts/autonom.py network attach --system-ca --i-understand-mitm --serial <serial>

# 5. Launch/drive the app, then look — Flutter/Dio requests now decrypt
python3 <autonom-root>/scripts/autonom.py session launch com.example.app
python3 <autonom-root>/scripts/autonom.py network requests list
```

`network start` is session-bound, which is why the session is owned first
(step 2) and the port is fixed by hand rather than auto-chosen. `network attach
--system-ca` verifies the install from a zygote mount namespace and reports
`system_ca.verified`; a failed verify is a `system_ca_unverified` warning, not a
hard failure (HTTP is still captured, and the change is reversible).

## The image must be rootable (hard limit)

Use a `google_apis` system image (userdebug: `adb root` succeeds or adbd already
runs as uid 0), **not** a `google_apis_playstore` image and not a production
build: those block root, and `network attach --system-ca` then refuses with
`unsupported_capability` (`capability: network.system_ca`). Use a **dedicated
test AVD**. The change is a tmpfs plus a bind into the zygote mount namespaces,
and a **reboot clears all of it**. Never do this to the host or to a real device:
a change to what a device trusts is a security exposure on anything that is not a disposable test target.

Verified live on API >= 34 (the APEX conscrypt store, `apex_conscrypt`). The
API < 34 path uses the `/system/etc/security/cacerts` remount instead and is
**not yet verified on a device**.

If the emulator was not booted routed to this session's proxy, `network attach
--system-ca` refuses with `unsupported_capability` (`capability:
network.transparent_capture`) and tells you to reboot with `devices boot --avd X
--http-proxy <session proxy>`: you cannot inject `-http-proxy` into a running
emulator. It also refuses (`reason: app_proxy_attached`) while an app-proxy
`network attach` is active. Run `network detach` first, so the device's previous
global proxy is restored.

## What the status says in this mode

In transparent mode every flow on the proxy is **counted as the device's**, so
`network status` answers `attached: true` with `evidence: "transparent_proxy"`,
`target_flow_count == recent_flow_count`, and `unattributed_flow_count: 0`. The
flows all arrive from `127.0.0.1` by design, and any host process can reach the
proxy on loopback too, so a `curl` through its port would be counted as well.
That is a reasonable default on a **dedicated test host**, where nothing else
uses the port. Keep it that way while you gather evidence, or the count will
include traffic that is not the app's.

The count holds only while the process registry still shows this emulator booted
routed through the proxy. After `devices shutdown`, or a reboot without
`--http-proxy`, `network status` answers `attached: false` with `evidence:
"transparent_route_gone"` and a `reason` (unless a guest-network `10.0.2.x` flow
still proves attachment), and loopback flows are unattributed again. `network
requests` lists **all** captured flows. `network status` also reports
`capture_mode` and the installed `system_ca` (`verified`, `checked_via`). A fresh
`adb shell ls /apex/com.android.conscrypt/cacerts` will **not** show the cert (a
different mount namespace); Autonom verifies from a zygote namespace with
`nsenter`.

The emulator's `-http-proxy` opens every tunnel as `CONNECT <ip>:443`, so the
connection target is an IP. Each flow's `host` is still the **name** the app
asked for (the Host header), and the IP is kept in `server_ip`. So `network
requests list --host backend.example.com` and `network mock add --host
backend.example.com` work as usual in transparent mode.
