# Third-party notices

Autonom is MIT licensed (see `LICENSE`). Its source repository includes test
data copied from the following third-party work.

## scrcpy

- Project: scrcpy v4.1, https://github.com/Genymobile/scrcpy
- License: Apache License 2.0
- Copyright (C) 2018 Genymobile
- Copyright (C) 2018-2026 Romain Vimont
- Used in: `tests/scrcpy-lib.test.mjs`. The protocol byte vectors in this test
  are copied from scrcpy's own tests (`app/tests/test_control_msg_serialize.c`,
  `app/tests/test_device_msg_deserialize.c` and the server's
  `ControlMessageReaderTest.java`) and rewritten as JavaScript arrays.

The full license text is in `LICENSES/scrcpy-Apache-2.0.txt`. The test and that
copy are in the source repository only, not in the release bundle.
