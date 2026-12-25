#!/usr/bin/env node
/**
 * Live benchmark of the Mobile Canvas scrcpy transport.
 *
 * Not part of `node --test tests/*.test.mjs`: it pushes and runs scrcpy-server on the one
 * explicit --serial, injects input there and drives the page in Chromium through
 * Playwright (see below). Use a test emulator only. The one device setting it changes
 * (show_touches) is put back before it finishes.
 *
 * Every run gets its own temporary AUTONOM_HOME under the OS temp directory, handed to
 * the Canvas (and so to its journal bridge), so it can never read, stop or write the
 * user's own sessions. It is removed at the end unless --keep-home is given.
 *
 *   node tests/live/canvas_scrcpy_live.mjs --serial <adb-serial> --case bench \
 *     [--evidence-dir DIR] [--scrcpy-server <scrcpy-server-v4.1> [--scrcpy-version X.Y]] \
 *     [--adb PATH] [--python PATH] [--keep-home] [--max-size PX] \
 *     [--repeat 3] [--drags 20] [--seconds 10] [--playwright DIR] [--headless]
 *
 * Without --scrcpy-server the Canvas finds the server itself (AUTONOM_SCRCPY_SERVER,
 * SCRCPY_SERVER_PATH, then an installed scrcpy), and the report records which source
 * it used. --max-size is handed to every Canvas (0 is native size); without it the Canvas
 * picks the scrcpy size from the device's H.264 encoder, and the report records the size
 * and encoder it chose. bench is the only case. It writes <evidence-dir>/bench.json
 * (--out is another name for --evidence-dir), with what it measured so far also when it
 * fails midway, and exits non-zero when it fails or a frame rate is below its bar.
 *
 * bench: --repeat runs, each with a Canvas of its own on the scrcpy transport, asked for
 * 60 fps because the default for a software encoder is 30. In each
 * run a finger driven from a 16 ms timer (not tied to animation frames) drags the Settings
 * list up and down without pause, so the screen changes on (nearly) every frame, and for
 * --seconds the report takes, per whole second: the frames the device produced (scrcpy
 * packets counted by the Canvas server), received, decoded, dropped and presented by the
 * page, distinct frames (a presented frame whose picture differs from the one before),
 * the animation frame rate, finger moves, frame interval percentiles, and the host's CPU
 * load and load averages. Then --drags separate drags, each from a settled screen, give
 * input-to-picture latency (median and p95). The case passes when the presented median
 * is at least 55 fps while the distinct median is at least 45 fps (the screen really
 * changed); latency is reported against its 150 ms bar without failing the case.
 * Chromium runs headed by default, its window placed off screen, since headless Chromium
 * fires animation frames unevenly and cannot present 60 fps steadily; --headless runs it
 * headless anyway. Playwright comes from --playwright, AUTONOM_PLAYWRIGHT, then a
 * `playwright` package Node can resolve. Set PLAYWRIGHT_BROWSERS_PATH when the browsers
 * are not in Playwright's default folder.
 */
import { execFile, spawn } from "node:child_process";
import { randomBytes } from "node:crypto";
import { existsSync } from "node:fs";
import { mkdir, mkdtemp, rm, writeFile } from "node:fs/promises";
import { cpus, loadavg, tmpdir } from "node:os";
import { join, resolve } from "node:path";
import { pathToFileURL } from "node:url";
import { parseArgs as parseCliArgs } from "node:util";

const ROOT = resolve(import.meta.dirname, "../..");
const CANVAS = join(ROOT, "plugins/autonom/skills/android-emulator-browser/scripts/android-emulator-browser.mjs");
const CASES = ["bench"];
const SETTINGS_PACKAGE = "com.android.settings";
// The Settings search screen is a package of its own and can stay in front of Settings.
const SETTINGS_SEARCH_PACKAGE = "com.google.android.settings.intelligence";
const SETTINGS_FRONT_MS = 5000;
// Bench bars: the presented median while the screen changes on every frame, and the
// distinct-frame median that shows it really did. Latency is reported against its bar
// without failing the case.
const PRESENTED_BAR = 55;
const DISTINCT_BAR = 45;
const LATENCY_BAR_MS = 150;
// Input-to-picture latency: touch down to the first presented frame whose whole picture,
// drawn at 36x80, differs from the settled one by more than 1.5 per channel on average.
// A 48x48 patch at the finger missed 12 of 12 drags on sparse Settings rows.
const PROBE_SIZE = { width: 36, height: 80 };
const CHANGE_THRESHOLD = 1.5;
// Moves per bench stroke, one every BENCH_STEP_MS from a timer, not from animation frames:
// a drag from 75% to 30% of the screen height and back.
const BENCH_MOVES = 50;
const BENCH_STEP_MS = 16;
const BENCH_FROM = 0.75;
const BENCH_TO = 0.3;
// Distinct frames: the picture between 12% and 95% of its height (below the status bar,
// whose clock changes on its own), as 64x64 luma; a presented frame is distinct when at
// least 16 of its pixels differ from the frame before by more than 12 levels.
const DISTINCT_BAND = [0.12, 0.95];
const DISTINCT_SAMPLE = 64;
const DISTINCT_LEVEL = 12;
const DISTINCT_PIXELS = 16;
// Before a latency drag the previous fling settles for this long.
const LATENCY_SETTLE_MS = 700;
// A latency drag keeps watching for its first change this long after its last move.
const LATENCY_TAIL_MS = 300;
const OFF_SCREEN_WINDOW = "--window-position=3000,3000";

const { values: args } = parseCliArgs({
  options: {
    serial: { type: "string" },
    case: { type: "string" },
    "scrcpy-server": { type: "string" },
    "scrcpy-version": { type: "string" },
    adb: { type: "string" },
    python: { type: "string", default: "python3" },
    "evidence-dir": { type: "string" },
    out: { type: "string" },
    repeat: { type: "string", default: "3" },
    drags: { type: "string", default: "20" },
    seconds: { type: "string", default: "10" },
    playwright: { type: "string" },
    headless: { type: "boolean", default: false },
    "keep-home": { type: "boolean", default: false },
    "max-size": { type: "string" },
  },
});

function usage(message) {
  console.error(`canvas_scrcpy_live: ${message}`);
  console.error(`usage: canvas_scrcpy_live.mjs --serial SERIAL --case ${CASES.join("|")} ` +
    "[--evidence-dir DIR] [--scrcpy-server PATH [--scrcpy-version X.Y]] [--adb PATH] [--python PATH] " +
    "[--max-size PX] [--repeat N] [--drags N] [--seconds N] [--playwright DIR] [--headless] [--keep-home]");
  process.exit(2);
}

if (!args.serial) usage("--serial is required; the bench never picks a device by itself");
if (!CASES.includes(args.case)) usage(`--case must be one of ${CASES.join(", ")}`);
if (args["scrcpy-version"] && !args["scrcpy-server"]) {
  usage("--scrcpy-version names the version of --scrcpy-server; pass both");
}
for (const name of ["repeat", "drags", "seconds"]) {
  if (!/^[1-9]\d*$/.test(args[name])) usage(`--${name} must be a positive whole number`);
}
if (args["max-size"] !== undefined && !/^(0|[1-9]\d*)$/.test(args["max-size"])) {
  usage("--max-size must be 0 (native size) or a whole number of pixels");
}
if (args["evidence-dir"] && args.out && resolve(args["evidence-dir"]) !== resolve(args.out)) {
  usage("--out is another name for --evidence-dir; give one directory");
}
const serverPath = args["scrcpy-server"] ? resolve(args["scrcpy-server"]) : null;
const serial = args.serial;
const adbPath = args.adb ?? "adb";
const evidenceDir = args["evidence-dir"] ?? args.out;
const outDir = evidenceDir ? resolve(evidenceDir) : await mkdtemp(join(tmpdir(), "autonom-canvas-live-"));
await mkdir(outDir, { recursive: true });
// This run's own Autonom machine store: its journals and process registry.
const autonomHome = await mkdtemp(join(tmpdir(), "autonom-canvas-live-home-"));
const liveEnv = { ...process.env, AUTONOM_HOME: autonomHome };
// The scrcpy-server the Canvas chose, from its first scrcpy /status.
let discovery = null;

function sleep(milliseconds) {
  return new Promise((resolvePromise) => setTimeout(resolvePromise, milliseconds));
}

function run(file, argv, { timeout = 30_000 } = {}) {
  return new Promise((resolvePromise) => {
    execFile(file, argv, { timeout, encoding: "utf8", maxBuffer: 64 * 1024 * 1024 },
      (error, stdout, stderr) => {
        resolvePromise({ code: error ? (error.code ?? 1) : 0, stdout, stderr: String(stderr ?? "") });
      });
  });
}

async function adb(argv, options) {
  return await run(adbPath, ["-s", serial, ...argv], options);
}

async function shell(command) {
  return (await adb(["shell", command])).stdout.trim();
}

/** Put back a system setting read before the bench; "null" means it was never set. */
async function restoreSetting(name, value) {
  if (value === "null" || value === "") await shell(`settings delete system ${name}`);
  else await shell(`settings put system ${name} ${value}`);
}

/** The package of the activity in front, from `dumpsys activity activities`; null if unknown. */
async function frontPackage() {
  const dump = await shell("dumpsys activity activities");
  return dump.match(/topResumedActivity=ActivityRecord\{\S+ \S+ ([^/\s]+)\//)?.[1] ?? null;
}

/**
 * Settings opened afresh at its top: a list an earlier run left at the bottom cannot
 * scroll further. Its search screen is stopped too, or it can stay in front of the homepage.
 */
async function resetSettings() {
  await shell("input keyevent KEYCODE_HOME");
  // force-stop of a package that is not installed does nothing.
  for (const name of [SETTINGS_PACKAGE, SETTINGS_SEARCH_PACKAGE]) await shell(`am force-stop ${name}`);
  await shell("am start -W -a android.settings.SETTINGS");
  await waitFor(async () => (await frontPackage()) === SETTINGS_PACKAGE, SETTINGS_FRONT_MS,
    "the Settings homepage in front");
  // The list settles a moment after the activity resumes.
  await sleep(1000);
}

async function waitFor(predicate, timeoutMs, what) {
  const deadline = Date.now() + timeoutMs;
  let last;
  while (Date.now() < deadline) {
    last = await predicate();
    if (last) return last;
    await sleep(250);
  }
  throw new Error(`timed out waiting for ${what}`);
}

/** Start this checkout's Canvas on the serial over scrcpy; resolves once it prints its URL. */
async function startCanvas() {
  const token = randomBytes(18).toString("base64url");
  const argv = [CANVAS, "--serial", serial, "--adb", adbPath, "--port", "0", "--token", token,
    "--transport", "scrcpy", "--fps", "60", "--python", args.python];
  // Without --scrcpy-server the Canvas runs its own discovery, as `autonom canvas serve` does.
  if (serverPath) {
    argv.push("--scrcpy-server", serverPath);
    if (args["scrcpy-version"]) argv.push("--scrcpy-version", args["scrcpy-version"]);
  }
  if (args["max-size"] !== undefined) argv.push("--max-size", args["max-size"]);
  const child = spawn(process.execPath, argv, { cwd: ROOT, env: liveEnv, stdio: ["ignore", "pipe", "pipe"] });
  let output = "";
  child.stdout.on("data", (chunk) => { output += chunk.toString(); });
  child.stderr.on("data", (chunk) => { output += chunk.toString(); });
  const exited = new Promise((resolvePromise) => child.once("exit", (code) => resolvePromise(code)));
  const url = await new Promise((resolvePromise, reject) => {
    const timer = setTimeout(() => reject(new Error(`Canvas did not start: ${output}`)), 30_000);
    child.stdout.on("data", () => {
      const match = output.match(/Preview at (http:\/\/127\.0\.0\.1:\d+\/#token=\S+)/);
      if (!match) return;
      clearTimeout(timer);
      resolvePromise(match[1]);
    });
    exited.then((code) => {
      clearTimeout(timer);
      reject(new Error(`Canvas exited ${code}: ${output}`));
    });
  });
  const origin = new URL(url).origin;
  const canvas = {
    child, url, token,
    async status() {
      const response = await fetch(`${origin}/status`, { headers: { Authorization: `Bearer ${token}` } });
      return await response.json();
    },
    async stop() {
      if (child.exitCode !== null) return child.exitCode;
      child.kill("SIGTERM");
      return await exited;
    },
  };
  if (!discovery) {
    try {
      const { scrcpy } = await canvas.status();
      discovery = scrcpy && { source: scrcpy.source, server_path: scrcpy.server_path, version: scrcpy.version };
    } catch (error) {
      await canvas.stop();
      throw error;
    }
  }
  return canvas;
}

function median(values) {
  const sorted = [...values].filter(Number.isFinite).sort((a, b) => a - b);
  if (!sorted.length) return null;
  const middle = Math.floor(sorted.length / 2);
  return sorted.length % 2 ? sorted[middle] : (sorted[middle - 1] + sorted[middle]) / 2;
}

function percentile(values, fraction) {
  const sorted = [...values].filter(Number.isFinite).sort((a, b) => a - b);
  if (!sorted.length) return null;
  return sorted[Math.min(sorted.length - 1, Math.floor(sorted.length * fraction))];
}

/**
 * CPU seconds of the Canvas with every process below it (adb clients, ffmpeg), and
 * of the adb server, which carries both transports' device traffic but is no child.
 */
async function cpuSeconds(pid) {
  const { stdout } = await run("ps", ["-A", "-o", "pid=,ppid=,time=,command="]);
  const rows = stdout.trim().split("\n").map((line) => line.trim().split(/\s+/));
  const children = new Map();
  const time = new Map();
  const adbServers = [];
  for (const [child, parent, cpu, ...command] of rows) {
    if (!children.has(parent)) children.set(parent, []);
    children.get(parent).push(child);
    time.set(child, cpu);
    const line = command.join(" ");
    if (/(^|\/)adb\b/.test(command[0] ?? "") && line.includes("fork-server")) adbServers.push(child);
  }
  const parse = (text) => {
    const [days, clock] = text.includes("-") ? text.split("-") : ["0", text];
    return clock.split(":").reverse().reduce((sum, part, index) => sum + Number(part) * 60 ** index, 0) +
      Number(days) * 86_400;
  };
  let canvas = 0;
  const queue = [String(pid)];
  while (queue.length) {
    const current = queue.shift();
    if (time.has(current)) canvas += parse(time.get(current));
    queue.push(...(children.get(current) ?? []));
  }
  const adbServer = adbServers.reduce((sum, id) => sum + parse(time.get(id)), 0);
  return { canvas, adbServer, total: canvas + adbServer };
}

async function loadPlaywright() {
  const candidates = [args.playwright, process.env.AUTONOM_PLAYWRIGHT].filter(Boolean);
  for (const directory of candidates) {
    const entry = join(directory, "index.mjs");
    if (existsSync(entry)) return await import(pathToFileURL(entry).href);
  }
  try {
    return await import("playwright");
  } catch {
    throw new Error(`Playwright was not found (tried ${candidates.join(", ") || "nothing"} and the playwright package); ` +
      "pass --playwright <node_modules/playwright>");
  }
}

/** How the bench browser runs, for the report. */
const browserMode = {
  headless: args.headless,
  args: args.headless ? [] : [OFF_SCREEN_WINDOW, "--disable-backgrounding-occluded-windows",
    "--disable-renderer-backgrounding", "--disable-background-timer-throttling"],
};

/** Busy share of all host CPUs between two os.cpus() readings, in percent. */
function cpuBusy(before, after) {
  let busy = 0;
  let total = 0;
  after.forEach((cpu, index) => {
    const was = before[index]?.times;
    if (!was) return;
    const spent = Object.keys(cpu.times).reduce((sum, key) => sum + cpu.times[key] - was[key], 0);
    total += spent;
    busy += spent - (cpu.times.idle - was.idle);
  });
  return total ? Math.round((busy / total) * 1000) / 10 : null;
}

function hostLoad() {
  return loadavg().map((value) => Math.round(value * 100) / 100);
}

/** Open the Canvas in a Playwright page and wait for a streaming scrcpy session with control. */
async function openBenchPage(browser, canvas) {
  const page = await browser.newPage({ viewport: { width: 1280, height: 1000 } });
  await page.goto(canvas.url);
  await page.waitForFunction(() => {
    const value = window.autonomCanvas?.stats();
    return value && value.transport === "scrcpy" && value.decoder === "webcodecs" && value.session === "streaming" &&
      value.control === 1 && value.framesDecoded > 0;
  }, null, { timeout: 30_000, polling: 50 });
  return page;
}

/**
 * The fps window, measured in the page. A finger driven from a BENCH_STEP_MS timer drags
 * the list up and down without pause: each stroke is BENCH_MOVES moves, and the next one
 * goes down in the same tick as the last one goes up. Once the picture first moves (and
 * 300 ms more), the page's draw() is wrapped for `durationMs`: each presented frame is
 * timed and compared with the one before (distinct frames), animation frames are counted,
 * and the Canvas server's scrcpy packet count (the frames the device produced) is read
 * from /status once a second.
 */
async function measureFps(page, token, durationMs) {
  return await page.evaluate(async (o) => {
    const canvas = window.autonomCanvas;
    const video = document.getElementById("video");
    const copy = document.createElement("canvas");
    copy.width = o.sample;
    copy.height = o.sample;
    const context = copy.getContext("2d", { willReadFrequently: true });
    const take = () => {
      const top = Math.round(video.height * o.band[0]);
      context.drawImage(video, 0, top, video.width, Math.round(video.height * o.band[1]) - top, 0, 0, o.sample, o.sample);
      const data = context.getImageData(0, 0, o.sample, o.sample).data;
      const luma = new Uint8Array(o.sample * o.sample);
      for (let i = 0, p = 0; p < luma.length; i += 4, p += 1) {
        luma[p] = Math.round(0.299 * data[i] + 0.587 * data[i + 1] + 0.114 * data[i + 2]);
      }
      return luma;
    };
    const changed = (a, b) => {
      let moved = 0;
      for (let p = 0; p < a.length; p += 1) if (Math.abs(a[p] - b[p]) > o.level) moved += 1;
      return moved >= o.pixels;
    };
    const wait = (ms) => new Promise((resolvePromise) => setTimeout(resolvePromise, ms));
    const serverPackets = async () => {
      const asked = performance.now();
      const response = await fetch("/status", { headers: { Authorization: "Bearer " + o.token } });
      const body = await response.json();
      return { at: (asked + performance.now()) / 2, packets: body.scrcpy ? body.scrcpy.packets : null };
    };

    // The finger: never tied to animation frames.
    let measuring = false;
    let moves = 0;
    let strokes = 0;
    let stroke = null;
    let stopping = false;
    let finished;
    const done = new Promise((resolvePromise) => { finished = resolvePromise; });
    const begin = (from, to) => {
      stroke = { from, to, step: 0 };
      strokes += 1;
      canvas.send({ t: "touch", a: "down", id: 1, x: 0.5, y: from });
    };
    begin(o.from, o.to);
    const timer = setInterval(() => {
      stroke.step += 1;
      const y = stroke.from + (stroke.to - stroke.from) * stroke.step / o.moves;
      canvas.send({ t: "touch", a: "move", id: 1, x: 0.5, y });
      if (measuring) moves += 1;
      if (stroke.step < o.moves) return;
      canvas.send({ t: "touch", a: "up", id: 1, x: 0.5, y });
      if (stopping) {
        clearInterval(timer);
        finished();
        return;
      }
      begin(stroke.to, stroke.from);
    }, o.stepMs);

    // Until the list first moves (at most 3 s), then 300 ms more.
    const still = take();
    const waitedFrom = performance.now();
    while (performance.now() - waitedFrom < 3000 && !changed(take(), still)) await wait(16);
    await wait(300);

    const times = [];
    const distinct = [];
    let ticks = 0;
    let previous = take();
    // The page script's draw(), a global function scheduled by name, wrapped for the window.
    const pageDraw = window.draw;
    window.draw = () => {
      const rendered = canvas.stats().framesRendered;
      pageDraw();
      if (!measuring || canvas.stats().framesRendered === rendered) return;
      const now = performance.now();
      times.push(now);
      const current = take();
      if (changed(current, previous)) distinct.push(now);
      previous = current;
    };
    const device = [await serverPackets()];
    const before = canvas.stats();
    const started = performance.now();
    measuring = true;
    const polling = (async () => {
      for (let second = 1; second * 1000 <= o.durationMs; second += 1) {
        await wait(Math.max(0, started + second * 1000 - performance.now()));
        device.push(await serverPackets());
      }
    })();
    await new Promise((resolvePromise) => {
      const tick = () => {
        ticks += 1;
        if (performance.now() - started < o.durationMs) requestAnimationFrame(tick);
        else resolvePromise();
      };
      requestAnimationFrame(tick);
    });
    const ended = performance.now();
    measuring = false;
    const after = canvas.stats();
    window.draw = pageDraw;
    await polling;
    stopping = true;
    await done;
    return {
      times, distinct, ticks, started, ended, device, moves, strokes,
      decoded: after.framesDecoded - before.framesDecoded,
      dropped: after.framesDropped - before.framesDropped,
      rendered: after.framesRendered - before.framesRendered,
      received: after.packets - before.packets,
      size: { width: after.width, height: after.height },
    };
  }, { token, durationMs, sample: DISTINCT_SAMPLE, band: DISTINCT_BAND, level: DISTINCT_LEVEL,
    pixels: DISTINCT_PIXELS, from: BENCH_FROM, to: BENCH_TO, moves: BENCH_MOVES, stepMs: BENCH_STEP_MS });
}

/**
 * Input-to-picture latency, measured in the page: `drags` drags, each from a settled
 * screen, its moves sent from a BENCH_STEP_MS timer. A drag's latency is the time from its
 * touch down to the first presented frame whose picture differs from the settled one; null
 * when none did within LATENCY_TAIL_MS of its last move.
 */
async function measureLatency(page, drags) {
  return await page.evaluate(async (o) => {
    const canvas = window.autonomCanvas;
    const wait = (ms) => new Promise((resolvePromise) => setTimeout(resolvePromise, ms));
    const frame = () => new Promise((resolvePromise) => requestAnimationFrame(resolvePromise));
    const element = document.getElementById("video");
    const probe = document.createElement("canvas");
    probe.width = o.probe.width;
    probe.height = o.probe.height;
    const probeContext = probe.getContext("2d", { willReadFrequently: true });
    const grab = () => {
      probeContext.drawImage(element, 0, 0, probe.width, probe.height);
      return probeContext.getImageData(0, 0, probe.width, probe.height).data;
    };
    const difference = (a, b) => {
      let sum = 0;
      for (let i = 0; i < a.length; i += 4) sum += Math.abs(a[i] - b[i]) + Math.abs(a[i + 1] - b[i + 1]) + Math.abs(a[i + 2] - b[i + 2]);
      return sum / (a.length / 4) / 3;
    };
    const latencies = [];
    const pageDraw = window.draw;
    try {
      for (let i = 0; i < o.drags; i += 1) {
        const up = i % 2 === 0;
        const [from, to] = up ? [o.from, o.to] : [o.to, o.from];
        await wait(o.settleMs);
        for (let k = 0; k < 3; k += 1) await frame();
        const baseline = grab();
        let latency = null;
        let started = 0;
        window.draw = () => {
          const rendered = canvas.stats().framesRendered;
          pageDraw();
          if (latency !== null || !started || canvas.stats().framesRendered === rendered) return;
          if (difference(grab(), baseline) > o.threshold) latency = performance.now() - started;
        };
        started = performance.now();
        canvas.send({ t: "touch", a: "down", id: 1, x: 0.5, y: from });
        await new Promise((resolvePromise) => {
          let step = 0;
          const timer = setInterval(() => {
            step += 1;
            const y = from + (to - from) * step / o.moves;
            canvas.send({ t: "touch", a: "move", id: 1, x: 0.5, y });
            if (step < o.moves) return;
            clearInterval(timer);
            canvas.send({ t: "touch", a: "up", id: 1, x: 0.5, y });
            resolvePromise();
          }, o.stepMs);
        });
        await wait(o.tailMs);
        window.draw = pageDraw;
        latencies.push(latency === null ? null : Math.round(latency));
      }
    } finally {
      window.draw = pageDraw;
    }
    return { latencies };
  }, { drags, probe: PROBE_SIZE, threshold: CHANGE_THRESHOLD, moves: BENCH_MOVES, stepMs: BENCH_STEP_MS,
    from: BENCH_FROM, to: BENCH_TO, settleMs: LATENCY_SETTLE_MS, tailMs: LATENCY_TAIL_MS });
}

function round(value, digits = 1) {
  if (value === null || !Number.isFinite(value)) return null;
  const scale = 10 ** digits;
  return Math.round(value * scale) / scale;
}

/** Counts per whole second of the window, their median, the mean rate and interval percentiles. */
function frameReport(times, { started, ended }) {
  const perSecond = [];
  for (let second = 0; started + (second + 1) * 1000 <= ended; second += 1) {
    const from = started + second * 1000;
    perSecond.push(times.filter((time) => time >= from && time < from + 1000).length);
  }
  const intervals = times.slice(1).map((time, index) => time - times[index]);
  return {
    frames: times.length,
    fps_mean: round(times.length / ((ended - started) / 1000)),
    fps_per_second: perSecond,
    fps_median: median(perSecond),
    fps_min: perSecond.length ? Math.min(...perSecond) : null,
    interval_ms: {
      p50: round(percentile(intervals, 0.5), 2), p90: round(percentile(intervals, 0.9), 2),
      p95: round(percentile(intervals, 0.95), 2), p99: round(percentile(intervals, 0.99), 2),
      max: intervals.length ? round(Math.max(...intervals), 2) : null,
    },
  };
}

/** Frames the device produced per second, from the server's packet count read once a second. */
function deviceReport(samples) {
  const known = samples.filter((sample) => Number.isInteger(sample.packets));
  const perSecond = known.slice(1).map((sample, index) =>
    round((sample.packets - known[index].packets) / ((sample.at - known[index].at) / 1000)));
  const first = known[0];
  const last = known.at(-1);
  return {
    frames: known.length > 1 ? last.packets - first.packets : null,
    fps_mean: known.length > 1 ? round((last.packets - first.packets) / ((last.at - first.at) / 1000)) : null,
    fps_per_second: perSecond,
    fps_median: median(perSecond),
  };
}

/** The fps window measured by measureFps, with the host's CPU load over it. */
function fpsReport(measured, cpuBusyPct) {
  const seconds = (measured.ended - measured.started) / 1000;
  const rate = (count) => round(count / seconds);
  return {
    seconds: round(seconds, 2),
    video: measured.size,
    strokes: measured.strokes,
    moves_fps: rate(measured.moves),
    device: deviceReport(measured.device),
    received_fps: rate(measured.received),
    decoded_fps: rate(measured.decoded),
    dropped_fps: rate(measured.dropped),
    dropped: measured.dropped,
    presented: frameReport(measured.times, measured),
    distinct: frameReport(measured.distinct, measured),
    animation_frames_fps: rate(measured.ticks),
    host_cpu_busy_pct: cpuBusyPct,
  };
}

/**
 * The scrcpy stream size the Canvas chose (0 is native) and why, from its /status:
 * --max-size, the device's H.264 encoder, or the 1280 default when the encoders could not
 * be read; the video size it got is in each run's fps.video.
 */
function streamReport(body) {
  const scrcpy = body?.scrcpy ?? null;
  return {
    max_size_flag: args["max-size"] === undefined ? null : Number(args["max-size"]),
    max_size: scrcpy?.max_size ?? null,
    max_size_source: scrcpy?.max_size_source ?? null,
    encoder: scrcpy?.encoder ?? null,
    encoder_name: scrcpy?.encoder_name ?? null,
    width: scrcpy?.width ?? null,
    height: scrcpy?.height ?? null,
  };
}

/** Runs land in `into.runs` as they finish, so a failing run leaves the earlier ones in the report. */
async function benchScrcpy(browser, repeat, drags, seconds, into) {
  const runs = (into.runs = []);
  for (let attempt = 0; attempt < repeat; attempt += 1) {
    const canvas = await startCanvas();
    let page = null;
    try {
      page = await openBenchPage(browser, canvas);
      await resetSettings();
      const item = { loadavg_before: hostLoad() };
      runs.push(item);
      const cpuBefore = await cpuSeconds(canvas.child.pid);
      const framesBefore = (await page.evaluate(() => window.autonomCanvas.stats())).framesRendered;
      const hostBefore = cpus();
      const measured = await measureFps(page, canvas.token, seconds * 1000);
      item.fps = fpsReport(measured, cpuBusy(hostBefore, cpus()));
      item.loadavg_after_fps = hostLoad();
      // The list is back near its top between the two parts: Settings opened afresh.
      await resetSettings();
      const { latencies } = await measureLatency(page, drags);
      item.stream = streamReport(await canvas.status());
      const cpuAfter = await cpuSeconds(canvas.child.pid);
      const framesAfter = (await page.evaluate(() => window.autonomCanvas.stats())).framesRendered;
      const frames = Math.max(1, framesAfter - framesBefore);
      const perFrame = (key) => round(((cpuAfter[key] - cpuBefore[key]) * 1000) / frames, 2);
      Object.assign(item, {
        presented_fps_median: item.fps.presented.fps_median,
        distinct_fps_median: item.fps.distinct.fps_median,
        device_fps_median: item.fps.device.fps_median,
        decoded_fps: item.fps.decoded_fps,
        latency_median_ms: median(latencies),
        latency_p95_ms: percentile(latencies, 0.95),
        latency_missed: latencies.filter((value) => value === null).length,
        latencies,
        cpu_ms_per_frame: perFrame("total"),
        cpu_canvas_ms_per_frame: perFrame("canvas"),
        cpu_adb_server_ms_per_frame: perFrame("adbServer"),
        frames,
        loadavg_after: hostLoad(),
      });
    } finally {
      await page?.close().catch(() => {});
      await canvas.stop();
    }
  }
  const middle = (key) => median(runs.map((item) => item[key]));
  return Object.assign(into, {
    // What the first run streamed at; every run of a bench asks the same device.
    stream: runs[0]?.stream ?? null,
    presented_fps_median: middle("presented_fps_median"),
    distinct_fps_median: middle("distinct_fps_median"),
    device_fps_median: middle("device_fps_median"),
    decoded_fps_median: middle("decoded_fps"),
    latency_median_ms: middle("latency_median_ms"),
    latency_p95_ms: middle("latency_p95_ms"),
    cpu_ms_per_frame: middle("cpu_ms_per_frame"),
  });
}

// A case writes what it learns into `report` as it goes and sets report.ok last.
const cases = {
  async bench(report) {
    const repeat = (report.repeat = Number(args.repeat));
    const drags = (report.drags = Number(args.drags));
    const seconds = (report.seconds_per_window = Number(args.seconds));
    report.host = { cpus: cpus().length, loadavg_start: hostLoad() };
    report.browser = { ...browserMode };
    const touches = await shell("settings get system show_touches");
    await shell("settings put system show_touches 1");
    let browser = null;
    try {
      const { chromium } = await loadPlaywright();
      browser = await chromium.launch({ headless: browserMode.headless, args: browserMode.args });
      report.browser.version = browser.version();
      const scrcpy = await benchScrcpy(browser, repeat, drags, seconds, (report.scrcpy = {}));
      report.stream = scrcpy.stream;
      report.bars = {
        presented_median_at_least_55: scrcpy.presented_fps_median !== null && scrcpy.presented_fps_median >= PRESENTED_BAR,
        distinct_median_at_least_45: scrcpy.distinct_fps_median !== null && scrcpy.distinct_fps_median >= DISTINCT_BAR,
      };
      // Reported against its bar; it does not decide the case.
      report.latency = {
        median_ms: scrcpy.latency_median_ms,
        p95_ms: scrcpy.latency_p95_ms,
        at_most_150ms: scrcpy.latency_median_ms !== null && scrcpy.latency_median_ms <= LATENCY_BAR_MS,
      };
      report.ok = Object.values(report.bars).every(Boolean);
    } finally {
      await browser?.close().catch(() => {});
      await restoreSetting("show_touches", touches);
      report.show_touches_restored = (await shell("settings get system show_touches")) === touches;
      report.host.loadavg_end = hostLoad();
      if (!report.show_touches_restored) report.ok = false;
    }
  },
};

const started = Date.now();
const report = { case: args.case, serial, ok: false };
try {
  await cases[args.case](report);
} catch (error) {
  // What the case collected before it failed stays in the report.
  report.ok = false;
  report.error = error.stack ?? error.message;
}
report.seconds = (Date.now() - started) / 1000;
report.discovery = discovery;
report.autonom_home = { path: autonomHome, kept: args["keep-home"] };
const reportPath = join(outDir, `${args.case}.json`);
await writeFile(reportPath, `${JSON.stringify(report, null, 2)}\n`);
if (!args["keep-home"]) await rm(autonomHome, { recursive: true, force: true });
console.log(JSON.stringify({ case: args.case, ok: report.ok, report: reportPath }));
process.exit(report.ok ? 0 : 1);
