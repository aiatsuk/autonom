# Live checks

Scripts that check Autonom against a real device, browser or proxy. You run them
by hand; `make check` only checks their syntax, and a few unit tests load their
helpers or run a `--self-test`.

- Use a test device only. A script works on the device you name on the command
  line or on one it creates and deletes itself; there is no default device.
- `canvas_ios_live.mjs` and `canvas_tools_live.mjs` accept only the devices named
  in a constant near the top of the file. The Simulator UDID there is a
  placeholder: put the UDID of your own test Simulator in its place.
- Most scripts use a temporary `AUTONOM_HOME`, so they do not touch your sessions.
- The scripts that open a page in a browser need Playwright with Chromium. It is
  not a dependency of this repository; each file's header says where the script
  looks for it.
- The Python scripts need Python 3.11 or newer, the `.mjs` scripts Node 22 or
  newer. The header of each file has the full usage and the checks.

| Script | What it checks | What it needs |
| --- | --- | --- |
| `agent_loop_live.py` | The agent loop (observe, settle, `ui do`, one-line JSON) in Settings | A booted Simulator with idb and AXe, or a booted emulator |
| `android_helper_live.py` | The on-device Android helper through the CLI, with the `uiautomator` fallback | An emulator and its AVD name (`--avd`), a JDK and the Android SDK |
| `android_helper_smoke.py` | The helper's own socket protocol, without the CLI | The same as `android_helper_live.py` |
| `canvas_ios_live.mjs` | The iOS Canvas over idb: video, input, controls | A Simulator named `Autonom-Fast-Test`, idb, Playwright |
| `canvas_shortcuts_live.mjs` | Canvas shortcuts, the Display menu, the Setup checklist | The Android SDK or Xcode (it creates and deletes its own device), Playwright |
| `canvas_scrcpy_live.mjs` | Frame rate and input latency of the scrcpy Canvas | An emulator, scrcpy-server 4.1, Playwright |
| `canvas_tools_live.mjs` | Every panel of the Canvas Tools drawer, read back from the device | `emulator-5580` or a Simulator named `Autonom-Fast-Test`; Playwright for `--ui` |
| `ios_canvas_unify_live.mjs` | The iOS Canvas on the device daemon: frames, capture, shutdown, cleanup | Xcode with an iOS 27.0 runtime (it creates and deletes its own Simulator), idb, Playwright |
| `ios_companion_live.py` | That Autonom stops only the `idb_companion` of its own Simulator | A Simulator and idb |
| `ios_daemon_live.py` | The iOS device daemon from the CLI and from the Canvas | Xcode with an iOS 27.0 runtime (it creates and deletes its own Simulator), idb |
| `ios_ui_recovery_live.py` | The optional XCUITest UI backend and the fallback to it | A Simulator, Xcode 27 (or `--expect-xcode-major`) and idb |
| `mock_rewrite_live.py` | Mock request conditions and response rewrite through the real proxy | `mitmdump` and `curl`; no device |
| `pretest_live.py` | `autonom pretest` from start to a verified pack | An emulator or Simulator, an app and a folder of flows for it |
| `pretest_view_check.mjs` | The layout of a pre-test pack's page, light and dark, wide and narrow | A pack and Playwright; no device |

`live-report.mjs` is a helper of `canvas_ios_live.mjs`, not a script.
`canvas_tools_live.mjs`, `pretest_live.py` and `pretest_view_check.mjs` have a
`--self-test` that needs no device.
