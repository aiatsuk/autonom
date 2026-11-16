import { themeStyles } from "../plugins/autonom/skills/android-emulator-browser/scripts/canvas-theme-page.mjs";
// Unit tests of the Canvas Tools drawer page module (contract section 3): markup, styles and
// the script run in node:vm against a small fake DOM built from the real markup, with stubs
// for the page globals and a fake fetch. No browser, Canvas, device or network is involved.
import assert from "node:assert/strict";
import test, { describe } from "node:test";
import { Script, createContext } from "node:vm";

import {
  TOOLS_TABS,
  toolsButton,
  toolsMarkup,
  toolsScript,
  toolsStyles,
} from "../plugins/autonom/skills/android-emulator-browser/scripts/canvas-tools-page.mjs";
import { LogFeed } from "../plugins/autonom/skills/android-emulator-browser/scripts/canvas-tools-server.mjs";

// --- a minimal DOM: enough of the API the drawer script uses ----------------------------------

const VOID = new Set(["input", "br", "hr", "img", "meta", "link"]);
const ENTITIES = { "&amp;": "&", "&lt;": "<", "&gt;": ">", "&quot;": '"', "&#39;": "'" };
const decode = (value) => value.replace(/&(amp|lt|gt|quot|#39);/g, (entity) => ENTITIES[entity]);

class FakeText {
  constructor(data) { this.nodeType = 3; this.data = data; this.parentNode = null; }
  get textContent() { return this.data; }
}

class FakeElement {
  constructor(document, tag) {
    this.nodeType = 1;
    this.ownerDocument = document;
    this.tagName = tag.toUpperCase();
    this.attributes = new Map();
    this.childNodes = [];
    this.parentNode = null;
    this.listeners = new Map();
    this.scrollTop = 0;
    this.clientHeight = 160;
    this.state = {};
  }
  click() { return click(this); }
  showModal() { this.setAttribute("open", ""); }
  close() { this.removeAttribute("open"); }
  get localName() { return this.tagName.toLowerCase(); }
  getAttribute(name) { return this.attributes.has(name) ? this.attributes.get(name) : null; }
  setAttribute(name, value) { this.attributes.set(name, String(value)); }
  removeAttribute(name) { this.attributes.delete(name); }
  hasAttribute(name) { return this.attributes.has(name); }
  reflectBoolean(name, value) { if (value) this.setAttribute(name, ""); else this.removeAttribute(name); }
  get id() { return this.getAttribute("id") || ""; }
  get className() { return this.getAttribute("class") || ""; }
  set className(value) { this.setAttribute("class", value); }
  get hidden() { return this.hasAttribute("hidden"); }
  set hidden(value) { this.reflectBoolean("hidden", value); }
  get disabled() { return this.hasAttribute("disabled"); }
  set disabled(value) { this.reflectBoolean("disabled", value); }
  get title() { return this.getAttribute("title") || ""; }
  set title(value) { this.setAttribute("title", value); }
  get placeholder() { return this.getAttribute("placeholder") || ""; }
  set placeholder(value) { this.setAttribute("placeholder", value); }
  get checked() { return "checked" in this.state ? this.state.checked : this.hasAttribute("checked"); }
  set checked(value) { this.state.checked = Boolean(value); }
  get value() {
    if ("value" in this.state) return this.state.value;
    if (this.localName === "textarea") return this.textContent;
    if (this.localName === "select") {
      const options = this.querySelectorAll("option");
      const chosen = options.find((option) => option.hasAttribute("selected")) || options[0];
      return chosen ? chosen.getAttribute("value") ?? chosen.textContent : "";
    }
    return this.getAttribute("value") || "";
  }
  set value(value) { this.state.value = String(value); }
  get classList() {
    const element = this;
    const read = () => element.className.split(/\s+/).filter(Boolean);
    const write = (names) => element.setAttribute("class", names.join(" "));
    return {
      contains: (name) => read().includes(name),
      add: (name) => { if (!read().includes(name)) write([...read(), name]); },
      remove: (name) => write(read().filter((item) => item !== name)),
      toggle: (name, force) => {
        const on = force === undefined ? !read().includes(name) : Boolean(force);
        if (on) { if (!read().includes(name)) write([...read(), name]); } else write(read().filter((item) => item !== name));
        return on;
      },
    };
  }
  get children() { return this.childNodes.filter((node) => node.nodeType === 1); }
  get firstChild() { return this.childNodes[0] || null; }
  get lastChild() { return this.childNodes[this.childNodes.length - 1] || null; }
  get scrollHeight() { return this.children.length * 16; }
  get textContent() { return this.childNodes.map((node) => node.textContent).join(""); }
  set textContent(value) {
    for (const node of this.childNodes) node.parentNode = null;
    this.childNodes = value === "" ? [] : [new FakeText(String(value))];
    this.childNodes.forEach((node) => { node.parentNode = this; });
  }
  appendChild(node) { return this.insertBefore(node, null); }
  insertBefore(node, reference) {
    if (node.parentNode) node.parentNode.removeChild(node);
    const index = reference ? this.childNodes.indexOf(reference) : -1;
    if (index < 0) this.childNodes.push(node); else this.childNodes.splice(index, 0, node);
    node.parentNode = this;
    return node;
  }
  removeChild(node) {
    const index = this.childNodes.indexOf(node);
    if (index < 0) throw new Error("not a child");
    this.childNodes.splice(index, 1);
    node.parentNode = null;
    return node;
  }
  replaceChildren(...nodes) {
    for (const node of this.childNodes) node.parentNode = null;
    this.childNodes = [];
    for (const node of nodes) this.appendChild(node);
  }
  remove() { if (this.parentNode) this.parentNode.removeChild(this); }
  descendants() {
    const out = [];
    const walk = (element) => { for (const child of element.children) { out.push(child); walk(child); } };
    walk(this);
    return out;
  }
  querySelectorAll(selector) { return this.descendants().filter((element) => element.matches(selector)); }
  querySelector(selector) { return this.querySelectorAll(selector)[0] || null; }
  matches(selector) { return selector.split(",").some((part) => matchesCompound(this, part.trim())); }
  closest(selector) {
    for (let node = this; node && node.nodeType === 1; node = node.parentNode) if (node.matches(selector)) return node;
    return null;
  }
  contains(node) { for (let item = node; item; item = item.parentNode) if (item === this) return true; return false; }
  addEventListener(type, listener) {
    if (!this.listeners.has(type)) this.listeners.set(type, []);
    this.listeners.get(type).push(listener);
  }
  focus() { this.ownerDocument.activeElement = this; }
  // innerHTML is deliberately absent: a script that relied on it would fail loudly here.
  set innerHTML(_) { throw new Error("innerHTML is not allowed in the Tools drawer"); }
}

function matchesCompound(element, selector) {
  const pattern = /^([a-z0-9]+)|#([\w-]+)|\.([\w-]+)|\[([\w-]+)(?:=(?:"([^"]*)"|([^\]]*)))?\]/gy;
  let match;
  let consumed = 0;
  pattern.lastIndex = 0;
  while (consumed < selector.length && (match = pattern.exec(selector))) {
    consumed = pattern.lastIndex;
    const [, tag, id, className, attribute, quoted, bare] = match;
    if (tag && element.localName !== tag) return false;
    if (id && element.id !== id) return false;
    if (className && !element.classList.contains(className)) return false;
    if (attribute) {
      if (!element.hasAttribute(attribute)) return false;
      const expected = quoted ?? bare;
      if (expected !== undefined && element.getAttribute(attribute) !== expected) return false;
    }
  }
  if (consumed !== selector.length) throw new Error(`unsupported selector ${selector}`);
  return true;
}

class FakeDocument {
  constructor() {
    this.activeElement = null;
    this.documentElement = new FakeElement(this, "html");
    this.body = null;
  }
  createElement(tag) { return new FakeElement(this, tag); }
  getElementById(id) { return this.documentElement.descendants().find((element) => element.id === id) || null; }
  querySelectorAll(selector) { return this.documentElement.querySelectorAll(selector); }
  querySelector(selector) { return this.documentElement.querySelector(selector); }
}

function parseInto(document, parent, html) {
  const token = /<\/([a-zA-Z0-9]+)\s*>|<([a-zA-Z0-9]+)((?:\s+[^\s=>/]+(?:="[^"]*")?)*)\s*(\/?)>|([^<]+)/g;
  const stack = [parent];
  let match;
  let consumed = 0;
  while ((match = token.exec(html))) {
    assert.equal(match.index, consumed, `unparsed markup near ${html.slice(consumed, consumed + 40)}`);
    consumed = token.lastIndex;
    const [, closing, tag, attributes, selfClosing, text] = match;
    const top = stack[stack.length - 1];
    if (closing) {
      assert.equal(top.localName, closing.toLowerCase(), `mismatched </${closing}>`);
      stack.pop();
    } else if (tag) {
      const element = document.createElement(tag.toLowerCase());
      for (const [, name, value] of attributes.matchAll(/([^\s=]+)(?:="([^"]*)")?/g)) element.setAttribute(name, decode(value ?? ""));
      top.appendChild(element);
      if (!selfClosing && !VOID.has(element.localName)) stack.push(element);
    } else if (text) {
      top.appendChild(new FakeText(decode(text)));
    }
  }
  assert.equal(consumed, html.length, "markup parsed to the end");
  assert.equal(stack.length, 1, "every element closed");
}

function parseMarkup(html) {
  const document = new FakeDocument();
  parseInto(document, document.documentElement, html);
  return document;
}

function fire(target, type, properties = {}) {
  let stopped = false;
  const event = {
    type, target, defaultPrevented: false, detail: 1, ...properties,
    preventDefault() { this.defaultPrevented = true; },
    stopPropagation() { stopped = true; },
  };
  for (let node = target; node && !stopped; node = node.parentNode) {
    for (const listener of node.listeners?.get(type) || []) {
      event.currentTarget = node;
      listener(event);
    }
  }
  return event;
}

function click(target) {
  assert.ok(target, "click target exists");
  if (target.disabled) return null;
  return fire(target, "click");
}

const flush = async () => { for (let i = 0; i < 20; i += 1) await new Promise((resolve) => setImmediate(resolve)); };

// --- fake timers and fetch ------------------------------------------------------------------

function fakeTimers() {
  const timers = new Map();
  let now = 0;
  let next = 1;
  const add = (fn, ms, every) => { const id = next++; timers.set(id, { fn, at: now + Math.max(0, ms || 0), every }); return id; };
  return {
    setInterval: (fn, ms) => add(fn, ms, Math.max(1, ms || 1)),
    setTimeout: (fn, ms) => add(fn, ms, 0),
    clear: (id) => { timers.delete(id); },
    count: () => timers.size,
    async tick(ms) {
      const end = now + ms;
      for (;;) {
        let due = null;
        for (const [id, timer] of timers) if (timer.at <= end && (!due || timer.at < due[1].at)) due = [id, timer];
        if (!due) break;
        const [id, timer] = due;
        now = timer.at;
        if (timer.every) timer.at += timer.every; else timers.delete(id);
        timer.fn();
        await flush();
      }
      now = end;
    },
  };
}

const ANDROID_CONTEXT = {
  platform: "android", target_id: "emulator-5580", emulator: true,
  session: { id: "s1", app_id: "com.example.app" }, app_id: "com.example.app",
  privacy_services: null, android_permission_aliases: { camera: ["android.permission.CAMERA"] },
  simulate: { push: ["send"], biometric: ["match", "nonmatch", "settings"], battery: ["set", "reset"], network: ["online", "offline"], appearance: ["light", "dark"], "text-size": ["0.85", "1.0", "1.3", "1.5", "2.0"], animations: ["pin", "reset"] },
  location_readable: true, location_clearable: false, network_available: true, permissions_readable: true,
};

const IOS_CONTEXT = {
  platform: "ios", target_id: "AAAAAAAA-1111-2222-3333-BBBBBBBBBBBB", emulator: true,
  session: null, app_id: "com.example.App", privacy_services: ["camera", "photos"], android_permission_aliases: null,
  simulate: { push: ["send"], biometric: ["enroll", "unenroll", "match", "nonmatch"], battery: ["set", "reset"], appearance: ["light", "dark"], "text-size": ["small", "large", "extra-extra-extra-large", "accessibility-extra-extra-extra-large"] },
  location_readable: false, location_clearable: true, network_available: false, permissions_readable: false,
};

function ok(result) { return { status: 200, body: { ok: true, result } }; }
function refused(status, error_code, error, hint = null) {
  return { status, body: { ok: false, error, error_code, hint, capability: null } };
}

function defaultReply(platform, op, payload) {
  switch (op) {
    case "context": return ok(platform === "ios" ? IOS_CONTEXT : ANDROID_CONTEXT);
    case "permissions.list":
      return platform === "ios"
        ? ok({ app_id: payload.app_id, readable: false, permissions: [{ name: "camera", alias: null, granted: null }, { name: "photos", alias: null, granted: null }] })
        : ok({ app_id: payload.app_id, readable: true, permissions: [
          { name: "android.permission.CAMERA", alias: "camera", granted: true },
          { name: "android.permission.RECORD_AUDIO", alias: "microphone", granted: false },
        ] });
    case "network.status": return ok({ proxy: { running: false, port: null }, attached: false, recent_flow_count: 0 });
    case "network.requests": return ok({ requests: [], count: 0, total_matched: 0, truncated: false });
    case "mocks.list": return ok({ mocks: [], registry: "/tmp/registry.json" });
    default: return ok({});
  }
}

function boot({ storage = { getItem: () => null, setItem: () => {} }, platform = "android", reply = () => null, clipboard = { writeText: async () => {} }, canSend = () => true, view = { owner: "shared", paused: false, status: {} } } = {}) {
  const html = `<body>${toolsButton()}<button type="button" class="icon" id="inspector-toggle" aria-pressed="true" aria-controls="inspector">I</button>` +
    `<aside class="side" id="inspector" aria-label="Inspector"></aside>${toolsMarkup({ platform })}</body>`;
  const document = parseMarkup(html);
  document.body = document.documentElement.children[0];
  const timers = fakeTimers();
  const calls = [];
  const fetch = async (path, init = {}) => {
    const body = init.body ? JSON.parse(init.body) : null;
    const entry = { path, method: init.method || "GET", headers: init.headers || {}, body, op: body && body.op };
    calls.push(entry);
    const answer = (await reply(entry)) || (path === "/tools/call" ? defaultReply(platform, body.op, body.payload) : { status: 200, body: { ok: true, running: true, lines: [], next: 0, dropped: 0, error: null } });
    return { ok: answer.status < 400, status: answer.status, statusText: "", json: async () => answer.body };
  };
  const sandbox = {
    document, fetch, view, localStorage: storage, navigator: { clipboard }, csrf: "csrf-123", TextEncoder, console,
    $: (id) => document.getElementById(id),
    url: (path) => path,
    note: () => {},
    canSendInput: () => canSend(),
    setInterval: timers.setInterval, clearInterval: timers.clear, setTimeout: timers.setTimeout, clearTimeout: timers.clear,
  };
  sandbox.window = sandbox;
  const context = createContext(sandbox);
  new Script(toolsScript(), { filename: "tools-script.js" }).runInContext(context);
  const $ = (id) => document.getElementById(id);
  const ops = (op) => calls.filter((call) => call.op === op);
  return { document, $, calls, ops, timers, sandbox };
}

// --- markup ---------------------------------------------------------------------------------

describe("toolsButton and toolsMarkup", () => {
  test("the toggle names the drawer it controls and starts unpressed", () => {
    const button = parseMarkup(toolsButton()).getElementById("tools-toggle");
    assert.equal(button.localName, "button");
    assert.equal(button.getAttribute("type"), "button");
    assert.equal(button.getAttribute("aria-controls"), "tools");
    assert.equal(button.getAttribute("aria-pressed"), "false");
    assert.equal(button.getAttribute("aria-label"), "Tools");
    assert.equal(button.querySelector("svg").getAttribute("aria-hidden"), "true");
  });

  for (const platform of ["android", "ios"]) {
    test(`${platform}: tablist, tabs and tabpanels carry their roles and links`, () => {
      const document = parseMarkup(toolsMarkup({ platform }));
      const aside = document.getElementById("tools");
      assert.equal(aside.localName, "aside");
      assert.ok(aside.hidden, "the drawer starts hidden");
      assert.equal(aside.getAttribute("aria-label"), "Tools");
      assert.equal(aside.getAttribute("data-platform"), platform);
      const tablist = document.querySelectorAll("[role=tablist]");
      assert.equal(tablist.length, 1);
      assert.ok(tablist[0].getAttribute("aria-label"));
      const tabs = document.querySelectorAll("[role=tab]");
      assert.deepEqual(tabs.map((tab) => tab.textContent), ["App", "Simulate", "Network", "Mocks", "Logs"]);
      assert.deepEqual(TOOLS_TABS.map(({ label }) => label), ["App", "Simulate", "Network", "Mocks", "Logs"]);
      const panels = document.querySelectorAll("[role=tabpanel]");
      assert.equal(panels.length, 5);
      tabs.forEach((tab, index) => {
        assert.equal(tab.parentNode, tablist[0]);
        const panel = document.getElementById(tab.getAttribute("aria-controls"));
        assert.ok(panel, `${tab.id} controls an existing panel`);
        assert.equal(panel.getAttribute("role"), "tabpanel");
        assert.equal(panel.getAttribute("aria-labelledby"), tab.id);
        assert.equal(tab.getAttribute("aria-selected"), String(index === 0));
        assert.equal(tab.getAttribute("tabindex"), index === 0 ? "0" : "-1");
        assert.equal(panel.hidden, index !== 0);
      });
    });

    test(`${platform}: every field has a label and every icon button a name`, () => {
      const document = parseMarkup(toolsMarkup({ platform }));
      const labelled = new Set(document.querySelectorAll("label").map((label) => label.getAttribute("for")).filter(Boolean));
      for (const field of document.querySelectorAll("input,select,textarea")) {
        const wrapped = field.closest("label");
        assert.ok(labelled.has(field.id) || wrapped || field.getAttribute("aria-label"), `${field.id} has a label`);
      }
      for (const button of document.querySelectorAll("button")) {
        assert.equal(button.getAttribute("type") === "button" || button.getAttribute("type") === "submit", true, `${button.id} has a type`);
        assert.ok(button.textContent.trim() || button.getAttribute("aria-label"), `${button.id || button.className} has a name`);
      }
      for (const dialog of document.querySelectorAll("[role=alertdialog]")) {
        assert.ok(document.getElementById(dialog.getAttribute("aria-labelledby")));
        assert.ok(document.getElementById(dialog.getAttribute("aria-describedby")));
      }
      assert.equal(document.querySelectorAll("[role=log]").length, 1);
    });
  }

  test("iOS shows the permissions note, push, Clear and no read-back or network simulation", () => {
    const document = parseMarkup(toolsMarkup({ platform: "ios" }));
    assert.match(document.getElementById("tools-perms-note").textContent, /cannot report whether a permission is granted/);
    assert.ok(document.querySelector("[data-sim-group=push]"));
    assert.ok(document.querySelector("[data-sim=push]"));
    assert.ok(document.getElementById("tools-push-subtitle"), "iOS has a Subtitle");
    assert.equal(document.getElementById("tools-push-delivery") === null, true, "delivery is Android only");
    assert.equal(document.getElementById("tools-push-stopped") === null, true);
    assert.ok(document.getElementById("tools-loc-clear"));
    assert.equal(document.getElementById("tools-loc-get"), null);
    assert.equal(document.querySelector("[data-sim-group=network]"), null);
    assert.ok(document.getElementById("tools-battery-state"));
    assert.deepEqual(document.querySelectorAll("[data-sim=biometric]").map((button) => button.getAttribute("data-action")),
      ["match", "nonmatch", "enroll", "unenroll"]);
    assert.match(document.getElementById("tools-loc-readout").title, /cannot report its location/);
  });

  test("Android shows push without Subtitle, hides Clear, and shows read-back and network simulation", () => {
    const document = parseMarkup(toolsMarkup({ platform: "android" }));
    assert.equal(document.getElementById("tools-perms-note"), null);
    // the row's Send and the form footer's
    assert.deepEqual(document.querySelectorAll("[data-sim=push]").map((button) => button.id), ["", "tools-push-send"]);
    assert.ok(document.getElementById("tools-push-payload"), "the JSON textarea keeps its id");
    assert.equal(document.getElementById("tools-push-subtitle") === null, true, "Subtitle is iOS only");
    assert.ok(document.getElementById("tools-push-delivery"));
    assert.ok(document.getElementById("tools-push-stopped"));
    assert.equal(document.getElementById("tools-loc-clear"), null);
    assert.ok(document.getElementById("tools-loc-get"));
    assert.ok(document.querySelector("[data-sim-group=network]"));
    assert.equal(document.getElementById("tools-battery-state"), null);
    assert.deepEqual(document.querySelectorAll("[data-sim=biometric]").map((button) => button.getAttribute("data-action")), ["match", "nonmatch", "settings"]);
  });

  test("the platform also comes from context.options and defaults to Android", () => {
    assert.match(toolsMarkup({ options: { platform: "ios" } }), /data-platform="ios"/);
    assert.match(toolsMarkup({}), /data-platform="android"/);
    assert.match(toolsMarkup(), /data-platform="android"/);
  });

  test("the mocks note and the network confirmation name their effect", () => {
    const document = parseMarkup(toolsMarkup({ platform: "android" }));
    assert.equal(document.getElementById("tools-mocks-note").textContent, "Mocks apply to every Autonom session on this Mac.");
    assert.match(document.getElementById("tools-net-confirm-text").textContent, /decrypts and records the device's HTTP\(S\) traffic/);
    assert.ok(document.getElementById("tools-net-confirm").hidden);
    assert.ok(document.getElementById("tools-mock-confirm").hidden);
  });

  test("the markup holds no script, event handler attribute or data from the context", () => {
    const markup = toolsMarkup({ platform: "android", app_id: "<img src=x onerror=alert(1)>", target_id: "evil\"" });
    assert.doesNotMatch(markup, /<script|\son[a-z]+=|onerror|evil/i);
  });
});

// --- script and styles as text ---------------------------------------------------------------

describe("toolsScript and toolsStyles as text", () => {
  const script = toolsScript();

  test("the script parses, has no backticks and never writes HTML", () => {
    assert.doesNotThrow(() => new Script(script));
    assert.equal(script.includes("`"), false);
    assert.doesNotMatch(script, /innerHTML|outerHTML|insertAdjacentHTML|document\.write/);
    assert.equal(/<\/script/i.test(script), false, "the script cannot end its own script element");
  });

  test("the script still parses inside a template literal the way renderPage inlines it", () => {
    const page = new Function("toolsScript", "return `<script>\n${toolsScript()}\n</script>`;")(toolsScript);
    const inner = page.match(/<script>([\s\S]*)<\/script>/)[1];
    assert.doesNotThrow(() => new Script(inner));
    assert.equal(inner.trim(), script.trim());
  });

  test("the styles use the page tokens, have dark-mode rules and a compact overlay from the page's 760 px breakpoint", () => {
    const css = themeStyles() + toolsStyles();
    assert.match(css, /--t-danger:var\(--danger\)/);
    assert.match(css, /\.act-tab\)\[aria-selected=true\].*background:var\(--fill-2\)/);
    // Overlay starts at the same breakpoint as the main page.
    const phone = css.lastIndexOf("@media (max-width:760px){");
    assert.ok(phone >= 0, "a 760 px phone block");
    const block = css.slice(phone, css.indexOf("\n}\n", phone));
    assert.match(css, /:is\(\.side,\.tools,\.act\)\{position:fixed;inset:60px 8px 8px auto;/, "drawers share one overlay geometry");
    assert.match(block, /\.actions \.icon\.tools-toggle\{display:grid/, "the toggle stays visible in the same block");
    assert.match(block, /body\.tools-open\{overflow:hidden\}/);
    assert.doesNotMatch(css, /max-width:7[0-5][0-9]px/, "no second, narrower sheet breakpoint");
    for (const token of ["--surface", "--raised", "--text", "--text-2", "--line", "--fill", "--accent", "--r-sm", "--mono"]) {
      assert.ok(css.includes(`var(${token})`), `uses ${token}`);
    }
    assert.match(css, /body\.tools-open aside\.side\{display:none\}/, "the inspector hides while the drawer is open");
    assert.match(css, /clamp\(440px,34vw,520px\)/, "desktop drawer width between 440 and 520 px");
    assert.match(css, /\.actions \.icon\.tools-toggle\{display:grid/, "the toggle stays visible at phone width");
    const opened = (css.match(/\{/g) || []).length;
    const closed = (css.match(/\}/g) || []).length;
    assert.equal(opened, closed, "braces balance");
    assert.doesNotMatch(css, /`/);
  });
});

// --- the script in a page context --------------------------------------------------------------

describe("toolsScript in the page context", () => {
  test("opening the drawer requests context once and fills the app id", async () => {
    const page = boot({ platform: "android" });
    const { $, ops } = page;
    assert.ok($("tools").hidden);
    assert.equal(page.calls.length, 0, "nothing is requested before the drawer opens");
    click($("tools-toggle"));
    await flush();
    assert.equal($("tools").hidden, false);
    assert.equal($("tools-toggle").getAttribute("aria-pressed"), "true");
    assert.ok(page.document.body.classList.contains("tools-open"));
    assert.equal($("inspector-toggle").getAttribute("aria-pressed"), "false");
    assert.equal(ops("context").length, 1);
    const [contextCall] = ops("context");
    assert.equal(contextCall.method, "POST");
    assert.equal(contextCall.path, "/tools/call");
    assert.deepEqual(contextCall.body, { op: "context", payload: {} });
    assert.equal(contextCall.headers["X-Autonom-CSRF"], "csrf-123");
    assert.equal(contextCall.headers["X-Autonom-Origin"], "human");
    assert.equal(contextCall.headers["Content-Type"], "application/json");
    assert.equal($("tools-app-id").value, "com.example.app");
    assert.match($("tools-app-source").textContent, /session/);
    assert.deepEqual(ops("permissions.list").map((call) => call.body.payload), [{ app_id: "com.example.app" }]);
    const rows = $("tools-perms").children;
    assert.equal(rows.length, 2);
    assert.match(rows[0].textContent, /camera/);
    assert.match(rows[0].textContent, /Granted/);
    assert.match(rows[1].textContent, /Denied/);

    click($("tools-close"));
    await flush();
    assert.ok($("tools").hidden);
    assert.equal($("tools-toggle").getAttribute("aria-pressed"), "false");
    assert.equal(page.document.activeElement, $("tools-toggle"), "focus returns to the toggle");
    click($("tools-toggle"));
    await flush();
    assert.equal(ops("context").length, 1, "the context is fetched only on the first open");
  });

  test("a control_refused reply renders its message, code and hint as text", async () => {
    const page = boot({
      platform: "android",
      reply: ({ op }) => op === "permissions.set"
        ? refused(403, "control_refused", "an agent controls the device", "Take control in the Canvas first.")
        : null,
    });
    const { $, ops } = page;
    click($("tools-toggle"));
    await flush();
    const revoke = $("tools-perms").querySelector("[data-perm-action=revoke]");
    assert.equal(revoke.getAttribute("data-perm"), "android.permission.CAMERA");
    click(revoke);
    await flush();
    assert.deepEqual(ops("permissions.set").map((call) => call.body.payload),
      [{ app_id: "com.example.app", service: "android.permission.CAMERA", action: "revoke" }]);
    const box = $("tools-msg-app");
    assert.equal(box.hidden, false);
    assert.equal(box.getAttribute("data-kind"), "error");
    assert.match(box.textContent, /an agent controls the device \(control_refused\)/);
    assert.match(box.textContent, /Take control in the Canvas first\./);
    assert.equal(revoke.disabled, false, "the control is usable again after the refusal");
  });

  test("a timed-out change says the outcome is unknown and re-reads the state it may have changed", async () => {
    const timeout = () => ({ status: 504, body: { ok: false, error: "the tools call took longer than 60 s", error_code: "timeout" } });
    let enabled = true;
    let mocksListFails = false;
    const page = boot({
      platform: "android",
      reply: ({ op }) => {
        if (op === "mocks.list") {
          if (mocksListFails) return refused(502, "tools_unavailable", "the tools process is gone", null);
          return ok({ mocks: [{ id: "1", match: { url_glob: "*/a*" }, response: { status: 200 }, enabled, hits: 0 }] });
        }
        if (op === "mocks.disable") { enabled = false; return timeout(); }
        if (op === "mocks.enable") return timeout();
        if (op === "permissions.set" || op === "network.capture" || op === "simulate") return timeout();
        return null;
      },
    });
    const { $, ops } = page;
    click($("tools-toggle"));
    await flush();

    // Mocks: the disable was applied before the timeout; the re-read shows it.
    click($("tools-tab-mocks"));
    await flush();
    const listsBefore = ops("mocks.list").length;
    click($("tools-mocks").querySelector("[data-mock-action=disable]"));
    await flush();
    assert.equal(ops("mocks.disable").length, 1, "the change is sent once and never retried");
    assert.equal(ops("mocks.list").length, listsBefore + 1, "mocks.list is read again");
    const mocksBox = $("tools-msg-mocks");
    assert.equal(mocksBox.getAttribute("data-kind"), "error");
    assert.match(mocksBox.textContent, /outcome is unknown/);
    assert.match(mocksBox.textContent, /\(timeout\)/);
    assert.match(mocksBox.textContent, /current state was re-read/);
    const toggle = $("tools-mocks").querySelector("[data-mock=\"1\"].tools-switch");
    assert.equal(toggle.textContent, "Off", "the switch follows the re-read state, not the stale one");
    assert.equal(toggle.disabled, false);

    // A re-read that fails too is named in the hint, and the outcome is still unknown.
    mocksListFails = true;
    click($("tools-mocks").querySelector("[data-mock-action=enable]"));
    await flush();
    assert.equal(ops("mocks.enable").length, 1);
    assert.match(mocksBox.textContent, /outcome is unknown/);
    assert.match(mocksBox.textContent, /Re-reading the current state also failed: the tools process is gone \(tools_unavailable\)/);

    // Permissions: permissions.list is read again for the loaded app.
    const permsBefore = ops("permissions.list").length;
    click($("tools-perms").querySelector("[data-perm-action=revoke]"));
    await flush();
    assert.equal(ops("permissions.set").length, 1);
    assert.deepEqual(ops("permissions.list").slice(permsBefore).map((call) => call.body.payload), [{ app_id: "com.example.app" }]);
    assert.match($("tools-msg-app").textContent, /outcome is unknown/);
    assert.equal($("tools-perms").children.length, 2);

    // Network: network.status is read again after a timed-out start.
    click($("tools-tab-network"));
    await flush();
    const statusBefore = ops("network.status").length;
    click($("tools-net-start"));
    click($("tools-net-confirm-go"));
    await flush();
    assert.equal(ops("network.capture").length, 1);
    assert.equal(ops("network.status").length, statusBefore + 1, "network.status is read again");
    assert.match($("tools-msg-network").textContent, /outcome is unknown/);

    // Simulate has nothing to re-read, so the hint says to check the device.
    click($("tools-tab-simulate"));
    await flush();
    click(page.document.querySelector("[data-sim=appearance][data-action=dark]"));
    await flush();
    assert.equal(ops("simulate").length, 1);
    assert.match($("tools-msg-simulate").textContent, /outcome is unknown/);
    assert.match($("tools-msg-simulate").textContent, /check the device before trying again/);
  });

  test("hostile names render as text, never as markup", async () => {
    const hostile = "<img src=x onerror=alert(1)>";
    const page = boot({
      platform: "android",
      reply: ({ op }) => op === "permissions.list"
        ? ok({ readable: true, permissions: [{ name: hostile, alias: null, granted: true }] })
        : op === "permissions.set" ? refused(404, "app_not_installed", hostile, hostile) : null,
    });
    const { $ } = page;
    click($("tools-toggle"));
    await flush();
    assert.match($("tools-perms").textContent, /<img src=x onerror=alert\(1\)>/);
    click($("tools-perms").querySelector("[data-perm-action=grant]"));
    await flush();
    assert.match($("tools-msg-app").textContent, /<img src=x/);
    assert.equal(page.document.querySelectorAll("img").length, 0);
  });

  test("device changes are disabled with the reason while the page cannot send input", async () => {
    let canSend = false;
    const view = { owner: "agent", paused: false, status: {} };
    const page = boot({ platform: "android", canSend: () => canSend, view });
    const { $ } = page;
    click($("tools-toggle"));
    await flush();
    assert.equal($("tools-lock").hidden, false);
    assert.match($("tools-lock").textContent, /An agent has control/);
    const mutating = page.document.querySelectorAll("[data-mutate]");
    assert.ok(mutating.length > 10);
    assert.ok(mutating.every((control) => control.disabled), "every mutating control is disabled");
    assert.equal($("tools-loc-get").disabled, false, "reads stay available");
    assert.equal($("tools-perms-load").disabled, false);
    click($("tools-perms").querySelector("[data-perm-action=revoke]"));
    await flush();
    assert.equal(page.ops("permissions.set").length, 0);

    view.paused = true;
    await page.timers.tick(500);
    assert.match($("tools-lock").textContent, /Input is paused/);
    canSend = true;
    view.paused = false;
    await page.timers.tick(500);
    assert.ok($("tools-lock").hidden);
    assert.ok(page.document.querySelectorAll("[data-mutate]").every((control) => !control.disabled));
  });

  test("tabs move with the arrow keys, Home and End; Escape closes the drawer", async () => {
    const page = boot({ platform: "ios" });
    const { $ } = page;
    click($("tools-toggle"));
    await flush();
    assert.equal(page.document.activeElement, $("tools-tab-app"), "opening focuses the selected tab");
    const key = (name) => fire(page.document.activeElement, "keydown", { key: name });
    const selected = () => page.document.querySelectorAll("[role=tab]").filter((tab) => tab.getAttribute("aria-selected") === "true").map((tab) => tab.id);
    assert.equal(key("ArrowRight").defaultPrevented, true);
    assert.deepEqual(selected(), ["tools-tab-simulate"]);
    assert.equal(page.document.activeElement, $("tools-tab-simulate"));
    assert.equal($("tools-panel-simulate").hidden, false);
    assert.equal($("tools-panel-app").hidden, true);
    assert.equal($("tools-tab-simulate").getAttribute("tabindex"), "0");
    assert.equal($("tools-tab-app").getAttribute("tabindex"), "-1");
    key("End");
    assert.deepEqual(selected(), ["tools-tab-logs"]);
    key("Home");
    assert.deepEqual(selected(), ["tools-tab-app"]);
    key("ArrowLeft");
    assert.deepEqual(selected(), ["tools-tab-logs"], "arrows wrap around");
    click($("tools-tab-mocks"));
    assert.deepEqual(selected(), ["tools-tab-mocks"]);
    fire($("tools-mock-glob"), "keydown", { key: "Escape" });
    await flush();
    assert.ok($("tools").hidden);
    assert.equal(page.document.activeElement, $("tools-toggle"));
  });

  test("the inspector toggle closes the drawer: they are mutually exclusive", async () => {
    const page = boot({ platform: "android" });
    const { $ } = page;
    page.document.body.classList.add("no-inspector");
    click($("tools-toggle"));
    await flush();
    click($("inspector-toggle"));
    assert.ok($("tools").hidden);
    assert.equal(page.document.body.classList.contains("tools-open"), false);
    assert.equal(page.document.body.classList.contains("no-inspector"), false);
    assert.equal($("inspector-toggle").getAttribute("aria-pressed"), "true");
  });

  test("Simulate shows only what context.simulate lists and sends the chosen action", async () => {
    const android = boot({ platform: "android", reply: ({ op }) => op === "simulate" ? ok({ control: "appearance", value: "dark", verified: true, verification: "read_back" }) : null });
    click(android.$("tools-toggle"));
    click(android.$("tools-tab-simulate"));
    await flush();
    const visible = (page) => page.document.querySelectorAll("[data-sim]").filter((button) => !button.hidden && !button.closest("[hidden]"))
      .map((button) => `${button.getAttribute("data-sim")}:${button.getAttribute("data-action")}`);
    assert.deepEqual(visible(android), ["push:send", "push:send", "biometric:match", "biometric:nonmatch", "biometric:settings", "battery:set", "battery:reset", "network:online", "network:offline", "appearance:light", "appearance:dark", "text-size:0.85", "text-size:1.0", "text-size:1.3", "text-size:1.5", "text-size:2.0", "animations:pin", "animations:reset"]);
    click(android.document.querySelector("[data-sim=appearance][data-action=dark]"));
    await flush();
    assert.deepEqual(android.ops("simulate").map((call) => call.body.payload), [{ control: "appearance", action: "dark", values: {} }]);
    assert.match(android.$("tools-msg-simulate").textContent, /confirmed on the device/);

    const ios = boot({ platform: "ios", reply: ({ op }) => op === "simulate" ? refused(409, "unsupported_capability", "push needs a booted Simulator", "Boot it first.") : null });
    click(ios.$("tools-toggle"));
    click(ios.$("tools-tab-simulate"));
    await flush();
    assert.deepEqual(visible(ios), ["push:send", "push:send", "biometric:match", "biometric:nonmatch", "biometric:enroll", "biometric:unenroll",
      "battery:set", "battery:reset", "appearance:light", "appearance:dark", "text-size:small", "text-size:large", "text-size:extra-extra-extra-large", "text-size:accessibility-extra-extra-extra-large"]);
    click(ios.document.querySelector("[data-sim=push]"));
    await flush();
    const [push] = ios.ops("simulate");
    assert.equal(push.body.payload.control, "push");
    assert.equal(push.body.payload.values.app_id, "com.example.App");
    assert.deepEqual(push.body.payload.values.message, { title: "Autonom", body: "Hello from the Canvas" });
    assert.match(ios.$("tools-msg-simulate").textContent, /push needs a booted Simulator \(unsupported_capability\)Boot it first\./);

    ios.$("tools-push-json-mode").checked = true;
    fire(ios.$("tools-push-json-mode"), "change");
    ios.$("tools-push-payload").value = "[1,2]";
    click(ios.document.querySelector("[data-sim=push]"));
    await flush();
    assert.equal(ios.ops("simulate").length, 1, "an invalid payload is refused in the page");
    assert.match(ios.$("tools-msg-simulate").textContent, /must be a JSON object/);
    ios.$("tools-push-payload").value = JSON.stringify({ aps: { alert: "x".repeat(5000) } });
    click(ios.document.querySelector("[data-sim=push]"));
    await flush();
    assert.equal(ios.ops("simulate").length, 1);
    assert.match(ios.$("tools-msg-simulate").textContent, /larger than 4 KB/);
  });

  test("Android location: validation in the page, set, and an honest requested-only read-back", async () => {
    const page = boot({
      platform: "android",
      reply: ({ op }) => op === "location.get"
        ? ok({ latitude: 37.422, longitude: -122.084, provider: "gps", requested: { latitude: 52.3702, longitude: 4.8952 }, delivered: false })
        : op === "location.set" ? ok({ latitude: 52.3702, longitude: 4.8952, via: "emulator_console" }) : null,
    });
    const { $, ops } = page;
    click($("tools-toggle"));
    await flush();
    assert.equal($("tools-loc-clear"), null, "Android has no Clear");
    assert.equal($("tools-loc-get").hidden, false);
    $("tools-lat").value = "91";
    $("tools-lon").value = "-181";
    click($("tools-loc-set"));
    await flush();
    assert.equal(ops("location.set").length, 0);
    assert.match($("tools-msg-app").textContent, /Latitude must be a number from -90 to 90\. \(invalid_coordinates\)/);
    click(page.document.querySelector("[data-loc-preset=Amsterdam]"));
    await flush();
    assert.deepEqual(ops("location.set").map((call) => call.body.payload), [{ latitude: 52.3702, longitude: 4.8952 }]);
    click($("tools-loc-get"));
    await flush();
    assert.equal(ops("location.get").length, 2, "initial location and explicit refresh");
    assert.match($("tools-loc-readout").textContent, /^Pending: 52\.3702, 4\.8952$/);
  });

  test("iOS location: Clear is offered, read-back is not, and the permission state is never shown", async () => {
    const page = boot({ platform: "ios", reply: ({ op }) => op === "location.clear" ? ok({ cleared: true }) : null });
    const { $, ops } = page;
    click($("tools-toggle"));
    await flush();
    assert.equal($("tools-loc-clear").hidden, false);
    assert.doesNotMatch($("tools-perms").textContent, /Granted|Denied|Unknown/);
    assert.equal($("tools-perms").querySelectorAll("[data-perm-action]").length, 6);
    $("tools-lat").value = "35.6764";
    $("tools-lon").value = "139.65";
    click($("tools-loc-set"));
    await flush();
    assert.match($("tools-loc-readout").textContent, /Last set here: 35\.6764, 139\.6500/);
    click($("tools-loc-clear"));
    await flush();
    assert.equal(ops("location.clear").length, 1);
    assert.equal($("tools-loc-readout").textContent, "No location set here.");
  });

  test("Network start asks first: cancel sends nothing, confirm sends acknowledged true", async () => {
    let running = false;
    const page = boot({
      platform: "android",
      reply: ({ op }) => {
        if (op === "network.capture") { running = true; return ok({ proxy: {running: true, port: 8080}, attached: true }); }
        if (op === "network.status") return ok({ proxy: { running, port: running ? 8080 : null }, attached: running, recent_flow_count: 0 });
        return null;
      },
    });
    const { $, ops } = page;
    click($("tools-toggle"));
    await flush();
    click($("tools-tab-network"));
    await flush();
    assert.equal(ops("network.status").length, 1);
    assert.equal($("tools-net-proxy").textContent, "Stopped");
    click($("tools-net-start"));
    assert.equal($("tools-net-confirm").hidden, false);
    assert.match($("tools-net-confirm-text").textContent, /decrypts and records the device's HTTP\(S\) traffic/);
    assert.equal(page.document.activeElement, $("tools-net-cancel"));
    click($("tools-net-cancel"));
    await flush();
    assert.ok($("tools-net-confirm").hidden);
    assert.equal(ops("network.capture").length, 0, "cancel sends nothing");
    click($("tools-net-start"));
    click($("tools-net-confirm-go"));
    await flush();
    assert.deepEqual(ops("network.capture").map((call) => call.body.payload), [{ acknowledged: true }]);
    assert.equal($("tools-net-proxy").textContent, "Running on port 8080");
    assert.ok($("tools-net-start").hidden);
    assert.equal($("tools-net-stop").hidden, false);
    assert.equal(ops("network.start").length, 0);
    assert.equal(ops("network.attach").length, 0);
    assert.match($("tools-msg-network").textContent, /Requests appear below as the app sends them/);
    assert.doesNotMatch($("tools-msg-network").textContent, /Capturing this device/);
    assert.equal($("tools-net-attach"), null);
    assert.equal($("tools-net-detach"), null);
  });

  test("Network without a session on this device shows the hint and never polls", async () => {
    const hint = "Start one with: autonom session start --platform android --serial emulator-5580";
    const page = boot({
      platform: "android",
      reply: ({ op }) => op === "network.status" ? refused(409, "no_active_session", "no Autonom session on this device", hint) : null,
    });
    const { $, ops } = page;
    click($("tools-toggle"));
    await flush();
    click($("tools-tab-network"));
    await flush();
    await page.timers.tick(5000);
    assert.equal($("tools-net-nosession").hidden, false);
    assert.equal($("tools-net-body").hidden, true);
    assert.equal($("tools-net-nosession-hint").textContent, hint);
    assert.equal(ops("network.requests").length, 0);
    assert.equal(ops("network.capture").length, 0);
  });

  test("requests poll with since_id every second only while the Network tab is visible, one at a time", async () => {
    const hostileUrl = "https://api.example.com/items?<img src=x onerror=alert(1)>";
    let batch = [
      { id: "f2", method: "POST", host: "api.example.com", path: "/items", url: "https://api.example.com/items", status: 201, duration_ms: 12 },
      { id: "f1", method: "GET", host: "api.example.com", path: "/<b>bold</b>", url: hostileUrl, status: 503, duration_ms: 40, mocked: true },
    ];
    let hold = null;
    const page = boot({
      platform: "android",
      reply: ({ op, body }) => {
        if (op === "network.requests") {
          if (hold) return hold;
          const result = ok({ requests: batch, count: batch.length, total_matched: batch.length, truncated: false });
          batch = [];
          return result;
        }
        if (op === "network.request") {
          // As autonom network requests show --id: the flow sits under "request".
          return ok({ request: { id: body.payload.id, method: "GET", url: hostileUrl, host: "api.example.com", status: 503, duration_ms: 40,
            request_headers_preview: { authorization: "[REDACTED]" }, response_headers_preview: { "content-type": "text/html" },
            request_body_preview: null, response_body_preview: "<script>alert(1)</script>" } });
        }
        return null;
      },
    });
    const { $, ops } = page;
    click($("tools-toggle"));
    await flush();
    click($("tools-tab-network"));
    await flush();
    assert.equal(ops("network.requests").length, 1);
    assert.deepEqual(ops("network.requests")[0].body.payload, { max: 100 });
    const rows = $("tools-req-list").querySelectorAll("[data-req]");
    assert.deepEqual(rows.map((row) => row.getAttribute("data-req")), ["f2", "f1"], "newest first");
    assert.match(rows[1].textContent, /<b>bold<\/b>/);
    await page.timers.tick(1000);
    assert.equal(ops("network.requests").length, 2);
    assert.equal(ops("network.requests")[1].body.payload.since_id, "f2");

    click(rows[1]);
    await flush();
    assert.deepEqual(ops("network.request").map((call) => call.body.payload), [{ id: "f1" }]);
    assert.equal($("tools-req-detail").hidden, false);
    assert.match($("tools-req-detail-body").textContent, /\[REDACTED\]/);
    assert.match($("tools-req-detail-body").textContent, /<script>alert\(1\)<\/script>/);
    assert.equal($("tools-req-detail-title").textContent, "GET 503", "the detail reads the flow inside result.request");
    assert.ok($("tools-req-detail-body").textContent.includes(hostileUrl), "the detail shows the flow's URL");
    assert.match($("tools-req-detail-body").textContent, /content-type/);
    assert.equal(page.document.querySelectorAll("img,script").length, 0, "no markup from network data");

    click($("tools-req-mock"));
    await flush();
    assert.equal($("tools-tab-mocks").getAttribute("aria-selected"), "true");
    assert.equal($("tools-mock-glob").value, "https://api.example.com/items");
    assert.equal($("tools-mock-ignore-query").checked, true);
    assert.equal($("tools-mock-method").value, "GET");
    assert.equal($("tools-mock-host").value, "api.example.com");
    assert.equal($("tools-mock-status").value, "503");
    assert.match($("tools-msg-mocks").textContent, /Filled from request f1\./);
    const before = ops("network.requests").length;
    await page.timers.tick(5000);
    assert.equal(ops("network.requests").length, before, "no polling while the Network tab is hidden");

    click($("tools-tab-network"));
    await flush();
    hold = new Promise(() => {});
    await page.timers.tick(3000);
    assert.equal(ops("network.requests").length, before + 2, "a pending request blocks further polls");
  });

  test("filters restart the list without a cursor", async () => {
    const page = boot({
      platform: "android",
      reply: ({ op }) => op === "network.requests" ? ok({ requests: [{ id: "f9", method: "GET", host: "a.test", path: "/", status: 200 }] }) : null,
    });
    const { $, ops } = page;
    click($("tools-toggle"));
    await flush();
    click($("tools-tab-network"));
    await flush();
    $("tools-req-host").value = "a.test";
    $("tools-req-method").value = "GET";
    $("tools-req-status").value = "200";
    $("tools-req-mocked").value = "false";
    fire($("tools-req-mocked"), "change");
    await flush();
    const last = ops("network.requests").at(-1).body.payload;
    assert.deepEqual(last, { max: 100, host: "a.test", method: "GET", status: 200, mocked: false });
  });

  test("Mocks: the machine-wide note, add with validation, toggle, edit and clear after confirmation", async () => {
    let mocks = [{ id: "1", match: { url_glob: "*/a*", method: "GET", host: "api.example.com", ignore_query: false }, response: { status: 200, headers: { "X-A": "1" } }, enabled: true, note: "slow path", hits: 3 }];
    const page = boot({
      platform: "android",
      reply: ({ op, body }) => {
        if (op === "mocks.list") return ok({ mocks, registry: "/tmp/r.json" });
        if (op === "mocks.add") { mocks = [...mocks, { id: "2", match: { url_glob: body.payload.url_glob }, response: { status: body.payload.status }, enabled: true, hits: 0 }]; return ok(mocks.at(-1)); }
        if (op === "mocks.clear") { const removed = mocks.length; mocks = []; return ok({ removed }); }
        if (op === "mocks.update" && body.payload.status === 600) return refused(400, "invalid_value", "status must be 100-599", "Use a real HTTP status.");
        return null;
      },
    });
    const { $, ops } = page;
    click($("tools-toggle"));
    await flush();
    click($("tools-tab-mocks"));
    await flush();
    assert.equal($("tools-mocks-note").textContent, "Mocks apply to every Autonom session on this Mac.");
    assert.match($("tools-mocks").textContent, /GET \*\/a\*/);
    assert.match($("tools-mocks").textContent, /3 hits/);

    fire($("tools-mock-form"), "submit");
    await flush();
    assert.equal(ops("mocks.add").length, 0);
    assert.match($("tools-msg-mocks").textContent, /selector_required/);
    $("tools-mock-glob").value = "*/autonom-tools-test*";
    $("tools-mock-status").value = "99";
    fire($("tools-mock-form"), "submit");
    await flush();
    assert.equal(ops("mocks.add").length, 0);
    assert.match($("tools-msg-mocks").textContent, /from 100 to 599/);
    $("tools-mock-status").value = "418";
    $("tools-mock-headers").value = "Content-Type: text/plain\nnot a header";
    fire($("tools-mock-form"), "submit");
    await flush();
    assert.equal(ops("mocks.add").length, 0);
    $("tools-mock-headers").value = "Content-Type: text/plain";
    $("tools-mock-body").value = "mocked";
    fire($("tools-mock-form"), "submit");
    await flush();
    assert.deepEqual(ops("mocks.add").map((call) => call.body.payload), [{
      url_glob: "*/autonom-tools-test*", status: 418, ignore_query: false, headers: { "Content-Type": "text/plain" }, body: "mocked",
    }]);
    assert.match($("tools-msg-mocks").textContent, /Mock 2 added/);
    assert.equal($("tools-mocks").children.length, 2);

    click($("tools-mocks").querySelector("[data-mock-action=disable]"));
    await flush();
    assert.deepEqual(ops("mocks.disable").map((call) => call.body.payload), [{ id: "1" }]);

    click($("tools-mocks").querySelector("[data-mock-action=edit]"));
    assert.equal($("tools-mock-form-title").textContent, "Edit mock 1");
    assert.equal($("tools-mock-headers").value, "X-A: 1");
    assert.equal($("tools-mock-cancel-edit").hidden, false, "editing offers a way back");
    $("tools-mock-status").value = "600";
    fire($("tools-mock-form"), "submit");
    await flush();
    assert.equal(ops("mocks.update").length, 0, "an out-of-range status is refused in the page");
    assert.equal($("tools-mock-method").value, "GET");
    assert.equal($("tools-mock-host").value, "api.example.com");
    assert.equal($("tools-mock-note").value, "slow path");
    $("tools-mock-status").value = "201";
    $("tools-mock-method").value = "";
    $("tools-mock-host").value = "";
    $("tools-mock-note").value = "";
    fire($("tools-mock-form"), "submit");
    await flush();
    const [update] = ops("mocks.update");
    assert.equal(update.body.payload.id, "1");
    assert.equal(update.body.payload.status, 201);
    assert.equal("body" in update.body.payload, false, "an empty body keeps the current one");
    assert.equal(update.body.payload.method, "", "an emptied method is sent so the tools process clears it");
    assert.equal(update.body.payload.host, "", "an emptied host is sent so it is cleared");
    assert.equal(update.body.payload.note, "", "an emptied note is sent so it is cleared");

    click($("tools-mock-clear"));
    assert.equal($("tools-mock-confirm").hidden, false);
    click($("tools-mock-cancel"));
    assert.equal(ops("mocks.clear").length, 0, "cancel sends nothing");
    click($("tools-mock-clear"));
    click($("tools-mock-clear-go"));
    await flush();
    assert.equal(ops("mocks.clear").length, 1);
    assert.match($("tools-msg-mocks").textContent, /Removed 2 mocks/);
  });

  // --- the Mocks form (MR-14): modes, rows, inline validation, round trip, list summary --------

  const openMocks = async (page) => {
    click(page.$("tools-toggle"));
    await flush();
    click(page.$("tools-tab-mocks"));
    await flush();
  };
  const choose = (page, id, value) => { page.$(id).value = value; fire(page.$(id), "change"); };
  const pickMode = (page, mode) => {
    const radio = page.$(mode === "rewrite" ? "tools-mock-mode-rewrite" : "tools-mock-mode-respond");
    radio.checked = true;
    fire(radio, "change");
  };
  const addButton = (page, kind) => page.document.querySelector(`[data-mock-add="${kind}"]`);
  const rowsOf = (page, container) => page.$(container).children;
  const rowFields = (row) => row.querySelectorAll("input");

  test("Mocks form: each mode shows its fields, and rows of every kind are added, labelled and removed", async () => {
    const page = boot({ platform: "android" });
    const { $, document } = page;
    await openMocks(page);
    assert.equal($("tools-mock-mode-respond").checked, true);
    assert.equal($("tools-mock-status").value, "200");
    for (const id of ["tools-mock-rewrite-headers", "tools-mock-body-choice", "tools-mock-body-edits", "tools-mock-delay-field"]) assert.equal($(id).hidden, true, id);
    assert.equal($("tools-mock-body-field").hidden, false);
    assert.equal($("tools-mock-timing-hang").hidden, false);
    assert.equal($("tools-mock-response-title").textContent, "Response");
    assert.match($("tools-mock-mode-hint").textContent, /server is not asked/);

    choose(page, "tools-mock-timing", "delay");
    assert.equal($("tools-mock-delay-field").hidden, false, "a delay asks for seconds");
    choose(page, "tools-mock-timing", "hang");
    assert.equal($("tools-mock-delay-field").hidden, true);

    pickMode(page, "rewrite");
    assert.equal($("tools-mock-mode-respond").checked, false);
    assert.equal($("tools-mock-status").value, "", "an edit keeps the real status unless one is typed");
    assert.equal($("tools-mock-status").placeholder, "Keep");
    assert.equal($("tools-mock-timing").value, "none", "an edited response cannot hang");
    assert.equal($("tools-mock-timing-hang").hidden, true);
    assert.equal($("tools-mock-timing-hang").disabled, true);
    assert.equal($("tools-mock-response-title").textContent, "Edit response");
    assert.equal($("tools-mock-headers-label").textContent, "Set headers");
    assert.equal($("tools-mock-rewrite-headers").hidden, false);
    assert.equal($("tools-mock-body-choice").hidden, false);
    assert.equal($("tools-mock-body-field").hidden, true, "Keep the real body needs no field");
    choose(page, "tools-mock-body-mode", "replace");
    assert.equal($("tools-mock-body-field").hidden, false);
    assert.equal($("tools-mock-body-label").textContent, "New body");
    choose(page, "tools-mock-body-mode", "edit");
    assert.equal($("tools-mock-body-field").hidden, true);
    assert.equal($("tools-mock-body-edits").hidden, false);

    const expected = {
      query: ["tools-mock-conditions", "Query", ["Query parameter name", "Query parameter value"]],
      request_headers: ["tools-mock-conditions", "Header", ["Request header name", "Request header value"]],
      body_contains: ["tools-mock-conditions", "Body", ["Text the request body contains"]],
      body_json: ["tools-mock-conditions", "JSON", ["Request body JSON path", "Request body JSON value"]],
      remove_headers: ["tools-mock-remove-headers", "Remove", ["Response header to remove"]],
      json_set: ["tools-mock-edits", "Set", ["JSON path to set", "Value to set"]],
      json_remove: ["tools-mock-edits", "Remove", ["JSON path to remove"]],
      replace: ["tools-mock-edits", "Replace", ["Text to find", "Replacement text"]],
    };
    for (const [kind, [container, tag, labels]] of Object.entries(expected)) {
      click(addButton(page, kind));
      const row = rowsOf(page, container).at(-1);
      assert.equal(row.getAttribute("data-kind"), kind);
      assert.equal(row.querySelector(".tools-mock-tag").textContent, tag);
      assert.equal(row.querySelector(".tools-mock-tag").getAttribute("aria-hidden"), "true");
      assert.deepEqual(rowFields(row).map((input) => input.getAttribute("aria-label")), labels, kind);
      assert.equal(document.activeElement, rowFields(row)[0], `${kind}: focus moves to the new row`);
      const remove = row.querySelector("button");
      assert.equal(remove.getAttribute("type"), "button");
      assert.match(remove.getAttribute("aria-label"), /^Remove /);
      assert.equal(remove.getAttribute("title"), remove.getAttribute("aria-label"));
    }
    assert.equal(rowsOf(page, "tools-mock-conditions").length, 4);
    assert.equal(rowsOf(page, "tools-mock-remove-headers").length, 1);
    assert.equal(rowsOf(page, "tools-mock-edits").length, 3);

    const headerRow = rowsOf(page, "tools-mock-conditions")[1];
    click(headerRow.querySelector("button"));
    assert.equal(rowsOf(page, "tools-mock-conditions").length, 3);
    assert.equal(headerRow.parentNode, null);
    assert.equal(document.activeElement, addButton(page, "request_headers"), "focus returns to the add button");

    pickMode(page, "respond");
    assert.equal($("tools-mock-status").value, "200", "the fake response keeps its own status");
    assert.equal($("tools-mock-rewrite-headers").hidden, true);
    assert.equal($("tools-mock-body-edits").hidden, true);
    assert.equal($("tools-mock-timing-hang").hidden, false);
  });

  test("Mocks form (MR-14-S01): an edit of the real response is added and listed with the Edit badge", async () => {
    let mocks = [];
    const page = boot({
      platform: "android",
      reply: ({ op, body }) => {
        if (op === "mocks.list") return ok({ mocks });
        if (op === "mocks.add") {
          const { payload } = body;
          mocks = [{ id: "m_1", mode: payload.mode, enabled: true, hits: 0, match: { url_glob: payload.url_glob, method: null, host: null, ignore_query: false },
            response: { status: null, headers: {}, body_path: null }, rewrite: { json_set: payload.json_set } }];
          return ok(mocks[0]);
        }
        return null;
      },
    });
    const { $, ops } = page;
    await openMocks(page);
    pickMode(page, "rewrite");
    $("tools-mock-glob").value = "*/profile";
    choose(page, "tools-mock-body-mode", "edit");
    click(addButton(page, "json_set"));
    const [path, value] = rowFields(rowsOf(page, "tools-mock-edits")[0]);
    path.value = "user.plan";
    value.value = '"pro"';
    fire($("tools-mock-form"), "submit");
    await flush();
    assert.deepEqual(ops("mocks.add").map((call) => call.body.payload), [{
      url_glob: "*/profile", mode: "rewrite", ignore_query: false, headers: {}, json_set: [{ path: "user.plan", value: "pro" }],
    }]);
    assert.match($("tools-msg-mocks").textContent, /Mock m_1 added/);
    const row = $("tools-mocks").children[0];
    const badge = row.querySelector(".tools-mock-badge");
    assert.equal(badge.textContent, "Edit");
    assert.equal(badge.title, "Edits the real response");
    assert.equal(row.querySelector("b").textContent, "*/profile");
    assert.equal(row.querySelector("small").textContent, "Real status · 1 edit · 0 hits");
    // The form is new again: a fake response with no rows.
    assert.equal($("tools-mock-mode-respond").checked, true);
    assert.equal($("tools-mock-status").value, "200");
    assert.equal(rowsOf(page, "tools-mock-edits").length, 0);
    assert.equal($("tools-mock-glob").value, "");
  });

  test("Mocks form: invalid values get a message beside the field, and nothing is sent", async () => {
    const page = boot({ platform: "android" });
    const { $, ops, document } = page;
    await openMocks(page);
    $("tools-mock-glob").value = "*/items*";
    $("tools-mock-status").value = "700";
    click(addButton(page, "request_headers"));
    const [headerName, headerValue] = rowFields(rowsOf(page, "tools-mock-conditions")[0]);
    headerName.value = "Bad Name";
    headerValue.value = "x";
    click(addButton(page, "body_json"));
    const [jsonPath, jsonValue] = rowFields(rowsOf(page, "tools-mock-conditions")[1]);
    jsonPath.value = "user..role";
    jsonValue.value = "admin";
    fire($("tools-mock-form"), "submit");
    await flush();
    assert.equal(ops("mocks.add").length, 0, "no call is made");

    const status = $("tools-mock-status"), statusError = $("tools-mock-response-error");
    assert.equal(statusError.hidden, false);
    assert.match(statusError.textContent, /from 100 to 599/);
    assert.equal(status.getAttribute("aria-invalid"), "true");
    assert.equal(status.getAttribute("aria-describedby"), "tools-mock-response-error");
    assert.equal(document.activeElement, status, "focus goes to the first problem");
    for (const [input, pattern] of [[headerName, /valid header name/], [jsonPath, /empty part/]]) {
      const slot = $(input.getAttribute("aria-describedby"));
      assert.equal(input.getAttribute("aria-invalid"), "true");
      assert.equal(slot.parentNode, input.parentNode, "the message sits in the row");
      assert.equal(slot.hidden, false);
      assert.match(slot.textContent, pattern);
    }
    assert.equal(headerValue.getAttribute("aria-invalid"), null);
    assert.equal($("tools-msg-mocks").getAttribute("data-kind"), "error");
    assert.match($("tools-msg-mocks").textContent, /from 100 to 599\. \(invalid_value\)/);

    // Typing clears that field's mark and message; the others stay.
    status.value = "201";
    fire(status, "input");
    assert.equal(status.getAttribute("aria-invalid"), null);
    assert.equal(statusError.hidden, true);
    assert.equal(headerName.getAttribute("aria-invalid"), "true");

    headerName.value = "X-Client";
    jsonPath.value = "user.role";
    fire($("tools-mock-form"), "submit");
    await flush();
    assert.deepEqual(ops("mocks.add").map((call) => call.body.payload), [{
      url_glob: "*/items*", status: 201, ignore_query: false, headers: {}, body: "",
      request_headers: [{ name: "X-Client", value: "x" }], body_json: [{ path: "user.role", value: "admin" }],
    }]);
    assert.equal(document.querySelectorAll("[aria-invalid]").length, 0);
  });

  test("Mocks form (MR-14-S02): Edit fills every field and row; Save without changes sends only the base fields", async () => {
    const rule = {
      id: "m_3", enabled: true, mode: "rewrite", note: "edit the profile", hits: 2, delay_s: 1.5,
      match: { url_glob: "*/profile*", method: "GET", host: "api.example.com", ignore_query: false,
        query: [{ name: "page", value: "2" }, { name: "debug", value: null }, { name: "token", value: "<redacted>" }],
        headers: [{ name: "X-Client", value: "ios*" }],
        body: { contains: ["needle"], json: [{ path: "items.0.qty", value: 2 }] } },
      response: { status: 503, headers: { "Retry-After": "5" }, body_path: null },
      rewrite: { remove_headers: ["ETag"], json_set: [{ path: "user.plan", value: "pro" }], json_remove: ["user.trial_ends"], replace: [{ find: "Free", with: "Pro" }] },
    };
    const page = boot({ platform: "android", reply: ({ op }) => (op === "mocks.list" ? ok({ mocks: [rule] }) : op === "mocks.update" ? ok(rule) : null) });
    const { $, ops } = page;
    await openMocks(page);
    assert.equal($("tools-mocks").querySelector("small").textContent, "503 · page=2 · debug · +1 query param · +1 header · +1 body text · +1 body field · 5 edits · 2 hits");
    click($("tools-mocks").querySelector("[data-mock-action=edit]"));
    assert.equal($("tools-mock-form-title").textContent, "Edit mock m_3");
    assert.equal($("tools-mock-save").textContent, "Save changes");
    assert.equal($("tools-mock-mode-rewrite").checked, true);
    assert.deepEqual(["glob", "method", "host", "status", "headers", "timing", "delay", "body-mode", "note"].map((name) => $(`tools-mock-${name}`).value),
      ["*/profile*", "GET", "api.example.com", "503", "Retry-After: 5", "delay", "1.5", "edit", "edit the profile"]);
    assert.equal($("tools-mock-ignore-query").checked, false);
    const values = (container) => rowsOf(page, container).map((row) => [row.getAttribute("data-kind"), ...rowFields(row).map((input) => input.value)]);
    assert.deepEqual(values("tools-mock-conditions"), [
      ["query", "page", "2"], ["query", "debug", ""], ["query", "token", "<redacted>"], ["request_headers", "X-Client", "ios*"],
      ["body_contains", "needle"], ["body_json", "items.0.qty", "2"],
    ]);
    assert.deepEqual(values("tools-mock-remove-headers"), [["remove_headers", "ETag"]]);
    assert.deepEqual(values("tools-mock-edits"), [["json_set", "user.plan", "pro"], ["json_remove", "user.trial_ends"], ["replace", "Free", "Pro"]]);
    assert.equal($("tools-mock-body-edits").hidden, false);
    assert.equal($("tools-mock-delay-field").hidden, false);

    fire($("tools-mock-form"), "submit");
    await flush();
    assert.deepEqual(ops("mocks.update").map((call) => call.body.payload), [{
      id: "m_3", url_glob: "*/profile*", status: 503, ignore_query: false, method: "GET", host: "api.example.com", note: "edit the profile", delay_s: 1.5,
    }]);
    assert.match($("tools-msg-mocks").textContent, /Mock m_3 saved/);
    assert.equal($("tools-mock-form-title").textContent, "New mock");

    // Edit again and turn it into a fake response: its edits are cleared, the status is kept.
    click($("tools-mocks").querySelector("[data-mock-action=edit]"));
    pickMode(page, "respond");
    assert.equal($("tools-mock-status").value, "503");
    rowFields(rowsOf(page, "tools-mock-conditions")[0])[1].value = "3";
    fire($("tools-mock-form"), "submit");
    await flush();
    const second = ops("mocks.update")[1].body.payload;
    assert.equal(second.mode, "respond");
    assert.deepEqual(second.query, [{ name: "page", value: "3" }, { name: "debug", value: null }, { name: "token", value: "<redacted>" }]);
    for (const key of ["remove_headers", "json_set", "json_remove", "replace"]) assert.deepEqual(second[key], [], key);
    assert.equal("request_headers" in second, false);
  });

  test("Mocks form: a method the picker does not list survives Edit and Save", async () => {
    const rule = { id: "9", match: { url_glob: "*/x", method: "TRACE" }, response: { status: 200, headers: {} }, enabled: true };
    const page = boot({ platform: "android", reply: ({ op }) => (op === "mocks.list" ? ok({ mocks: [rule] }) : op === "mocks.update" ? ok(rule) : null) });
    await openMocks(page);
    click(page.$("tools-mocks").querySelector("[data-mock-action=edit]"));
    assert.equal(page.$("tools-mock-method").value, "TRACE");
    assert.ok(page.$("tools-mock-method").querySelectorAll("option").some((option) => option.getAttribute("value") === "TRACE"));
    fire(page.$("tools-mock-form"), "submit");
    await flush();
    assert.equal(page.ops("mocks.update")[0].body.payload.method, "TRACE");
  });

  test("Logs follow while visible, cap the rows, filter, pause and stop when the drawer closes", async () => {
    let seq = 0;
    const lines = (count, level = "I") => Array.from({ length: count }, () => {
      seq += 1;
      return { seq, kind: "line", source: "device", ts: "t", text: `10-07 12:00:00.000 ${level}/Tag( 100): line ${seq}` };
    });
    let pending = lines(3).concat(lines(1, "E"));
    const page = boot({
      platform: "android",
      reply: ({ path, method }) => {
        if (path.startsWith("/tools/logs?") && method === "GET") {
          const out = pending;
          pending = [];
          return { status: 200, body: { ok: true, running: true, package: null, lines: out, next: out.length ? out.at(-1).seq : seq, dropped: 0, error: null } };
        }
        if (path === "/tools/logs") return { status: 200, body: { ok: true, running: true } };
        return null;
      },
    });
    const { $, calls } = page;
    const feedPosts = () => calls.filter((call) => call.path === "/tools/logs" && call.method === "POST");
    const reads = () => calls.filter((call) => call.path.startsWith("/tools/logs?"));
    click($("tools-toggle"));
    await flush();
    assert.equal(reads().length, 0, "no log polling outside the Logs tab");
    click($("tools-tab-logs"));
    await flush();
    assert.deepEqual(feedPosts().map((call) => call.body), [{ active: true, package: null }]);
    assert.equal(feedPosts()[0].headers["X-Autonom-CSRF"], "csrf-123");
    assert.equal(reads()[0].path, "/tools/logs?after=0&limit=500");
    assert.equal($("tools-log").children.length, 4);
    assert.equal($("tools-log").children[3].getAttribute("data-level"), "E");
    assert.equal($("tools-log-state").textContent, "Live");
    assert.match($("tools-log-state").title, /Following the device log/);

    pending = lines(2100);
    await page.timers.tick(700);
    assert.equal(reads().at(-1).path, "/tools/logs?after=4&limit=500");
    assert.equal($("tools-log").children.length, 2000, "at most 2000 rows in the DOM");
    assert.match($("tools-log").lastChild.textContent, /line 2104$/);

    $("tools-log-level").value = "4";
    fire($("tools-log-level"), "change");
    assert.equal($("tools-log").children.length, 0, "the error line fell out of the 2000-line buffer");
    pending = lines(1, "E").concat(lines(1, "W"));
    await page.timers.tick(700);
    assert.equal($("tools-log").children.length, 1);
    $("tools-log-level").value = "0";
    $("tools-log-filter").value = "line 2106";
    fire($("tools-log-filter"), "input");
    assert.equal($("tools-log").children.length, 1);
    $("tools-log-filter").value = "";
    fire($("tools-log-filter"), "input");

    click($("tools-log-pause"));
    assert.equal($("tools-log-pause").getAttribute("aria-pressed"), "true");
    const shown = $("tools-log").children.length;
    pending = lines(5);
    await page.timers.tick(700);
    assert.equal($("tools-log").children.length, shown, "paused: polling continues, rendering stops");
    assert.match($("tools-log-count").textContent, /5 new while paused/);
    click($("tools-log-pause"));
    assert.match($("tools-log").lastChild.textContent, /line 2111$/);
    click($("tools-log-clear"));
    assert.equal($("tools-log").children.length, 0);

    click($("tools-tab-app"));
    const before = reads().length;
    await page.timers.tick(3000);
    assert.equal(reads().length, before, "no log polling while the Logs tab is hidden");
    click($("tools-close"));
    await flush();
    assert.deepEqual(feedPosts().at(-1).body, { active: false });
    await page.timers.tick(3000);
    assert.equal(reads().length, before);
  });

  test("a slower, older permissions reply never replaces the list of the app now loaded", async () => {
    const releases = [];
    const page = boot({
      platform: "android",
      reply: ({ op, body }) => {
        if (op !== "permissions.list") return null;
        const app = body.payload.app_id;
        const answer = ok({ app_id: app, readable: true, permissions: [{ name: `android.permission.${app === "com.b" ? "READ_CONTACTS" : "CAMERA"}`, alias: null, granted: app !== "com.b" }] });
        return new Promise((resolve) => releases.push({ app, release: () => resolve(answer) }));
      },
    });
    const { $, ops } = page;
    click($("tools-toggle"));
    await flush();
    assert.deepEqual(releases.map((item) => item.app), ["com.example.app"], "context started the first load");
    $("tools-app-id").value = "com.b";
    fire($("tools-app-id"), "input");
    click($("tools-perms-load"));
    await flush();
    assert.deepEqual(releases.map((item) => item.app), ["com.example.app", "com.b"]);
    releases[1].release();
    await flush();
    releases[0].release();
    await flush();
    assert.match($("tools-perms").textContent, /READ_CONTACTS/);
    assert.doesNotMatch($("tools-perms").textContent, /CAMERA/, "the late reply for the old app is dropped");
    click($("tools-perms").querySelector("[data-perm-action=revoke]"));
    await flush();
    assert.deepEqual(ops("permissions.set").map((call) => call.body.payload),
      [{ app_id: "com.b", service: "android.permission.READ_CONTACTS", action: "revoke" }]);

    $("tools-app-id").value = "com.c";
    fire($("tools-app-id"), "input");
    assert.equal($("tools-perms").children.length, 0, "editing the app id clears the list of another app");
    assert.match($("tools-perms-empty").textContent, /Press Load/);
  });

  test("a package change drops log lines of the old feed that were still in flight", async () => {
    let held = null;
    const page = boot({
      platform: "android",
      reply: ({ path, method }) => {
        if (path.startsWith("/tools/logs?") && method === "GET") {
          if (held) return held.promise;
          return { status: 200, body: { ok: true, running: true, package: null, lines: [], next: 0, dropped: 0, error: null } };
        }
        if (path === "/tools/logs") return { status: 200, body: { ok: true, running: true } };
        return null;
      },
    });
    const { $, calls } = page;
    const reads = () => calls.filter((call) => call.path.startsWith("/tools/logs?"));
    click($("tools-toggle"));
    await flush();
    click($("tools-tab-logs"));
    await flush();
    let release;
    held = { promise: new Promise((resolve) => { release = resolve; }) };
    await page.timers.tick(700);
    const inFlight = reads().length;
    $("tools-log-package").value = "com.b";
    click($("tools-log-apply"));
    await flush();
    assert.deepEqual(calls.filter((call) => call.path === "/tools/logs" && call.method === "POST").at(-1).body, { active: true, package: "com.b" });
    held = null;
    release({ status: 200, body: { ok: true, running: true, package: null, lines: [{ seq: 41, kind: "line", text: "OLD-ALL-APPS line" }], next: 41, dropped: 0, error: null } });
    await flush();
    assert.equal($("tools-log").children.length, 0, "the old feed's lines are not shown under the new package");
    await page.timers.tick(700);
    assert.ok(reads().length > inFlight);
    assert.equal(reads().at(-1).path, "/tools/logs?after=0&limit=500", "the cursor of the old feed is not kept");
  });

  test("iOS log levels come from the ndjson messageType and the line reads as text", async () => {
    const record = (seq, messageType, eventMessage) => ({ seq, kind: "line", source: "device", ts: "t",
      text: JSON.stringify({ timestamp: "2026-10-07 12:00:00.000000+0000", processImagePath: "/Applications/Example.app/Example", messageType, subsystem: "com.example", eventMessage }) });
    let pending = [
      { seq: 1, kind: "line", source: "device", ts: "t", text: "Filtering the log data using \"subsystem == com.example\"" },
      record(2, "Debug", "autonom-tools-marker-debug"), record(3, "Info", "autonom-tools-marker-info"),
      record(4, "Default", "autonom-tools-marker-default"), record(5, "Error", "autonom-tools-marker-1"),
      record(6, "Fault", "autonom-tools-marker-fault"),
    ];
    const page = boot({
      platform: "ios",
      reply: ({ path, method }) => {
        if (path.startsWith("/tools/logs?") && method === "GET") {
          const out = pending;
          pending = [];
          return { status: 200, body: { ok: true, running: true, package: null, lines: out, next: out.length ? out.at(-1).seq : 6, dropped: 0, error: null } };
        }
        return null;
      },
    });
    const { $ } = page;
    click($("tools-toggle"));
    await flush();
    click($("tools-tab-logs"));
    await flush();
    const rows = () => $("tools-log").children;
    assert.equal(rows().length, 6, "all levels show everything");
    assert.equal(rows()[4].getAttribute("data-level"), "Error");
    assert.equal(rows()[4].textContent, "2026-10-07 12:00:00.000000+0000 Example Error com.example autonom-tools-marker-1");
    assert.doesNotMatch($("tools-log").textContent, /eventMessage|\{"/, "records render as a compact line, not raw JSON");
    $("tools-log-level").value = "3";
    fire($("tools-log-level"), "change");
    assert.deepEqual(rows().map((row) => row.getAttribute("data-level")), ["Error", "Fault"], "errors and faults");
    $("tools-log-level").value = "1";
    fire($("tools-log-level"), "change");
    assert.deepEqual(rows().map((row) => row.getAttribute("data-level")), ["Info", "Default", "Error", "Fault"], "info and above");
    $("tools-log-level").value = "2";
    fire($("tools-log-level"), "change");
    $("tools-log-filter").value = "marker-1";
    fire($("tools-log-filter"), "input");
    assert.equal(rows().length, 1);
    assert.match(rows()[0].textContent, /autonom-tools-marker-1$/);
  });

  test("an iOS log feed that cannot start shows the server's reason", async () => {
    const reason = "Start a session on this Simulator: autonom session start --platform ios --udid AAAAAAAA --log-stream";
    const page = boot({
      platform: "ios",
      reply: ({ path, method }) => path.startsWith("/tools/logs?") && method === "GET"
        ? { status: 200, body: { ok: true, running: false, package: null, lines: [], next: 0, dropped: 0, error: reason } }
        : null,
    });
    const { $ } = page;
    click($("tools-toggle"));
    await flush();
    click($("tools-tab-logs"));
    await flush();
    assert.equal($("tools-log-state").textContent, reason);
    assert.equal($("tools-log-state").getAttribute("data-kind"), "error");
  });

  test("an invalid log package is refused in the page", async () => {
    const page = boot({ platform: "android" });
    const { $, calls } = page;
    click($("tools-toggle"));
    await flush();
    click($("tools-tab-logs"));
    await flush();
    $("tools-log-package").value = "com.example; rm -rf /";
    click($("tools-log-apply"));
    await flush();
    assert.match($("tools-msg-logs").textContent, /letters, digits, dots and underscores/);
    assert.equal(calls.filter((call) => call.path === "/tools/logs" && call.method === "POST").length, 1);
    $("tools-log-package").value = "com.example.app";
    click($("tools-log-apply"));
    await flush();
    assert.deepEqual(calls.filter((call) => call.path === "/tools/logs" && call.method === "POST").at(-1).body, { active: true, package: "com.example.app" });
  });

  test("a failing context request shows its error and is retried on the next open", async () => {
    let fail = true;
    const page = boot({ platform: "android", reply: ({ op }) => op === "context" && fail ? { status: 502, body: { ok: false, error: "tools process is not running", error_code: "tools_unavailable", hint: null } } : null });
    const { $, ops } = page;
    click($("tools-toggle"));
    await flush();
    assert.match($("tools-msg-app").textContent, /tools process is not running \(tools_unavailable\)/);
    fail = false;
    click($("tools-toggle"));
    click($("tools-toggle"));
    await flush();
    assert.equal(ops("context").length, 2);
    assert.equal($("tools-app-id").value, "com.example.app");
  });

  // Regression: the server counts each lost seq once, in the read whose (after, next] range holds
  // it, so the page adds the reads up instead of keeping the last non-zero value.
  test("log lines dropped by the Canvas buffer are summed over the reads of one feed", async () => {
    const drops = [3, 0, 2];
    let seq = 0;
    const page = boot({
      platform: "android",
      reply: ({ path, method }) => {
        if (path.startsWith("/tools/logs?") && method === "GET") {
          seq += 1;
          const dropped = drops.length ? drops.shift() : 0;
          return { status: 200, body: { ok: true, running: true, package: null, lines: [{ seq, kind: "line", text: "line " + seq }], next: seq, dropped, error: null } };
        }
        if (path === "/tools/logs") return { status: 200, body: { ok: true, running: true } };
        return null;
      },
    });
    const { $ } = page;
    click($("tools-toggle"));
    await flush();
    click($("tools-tab-logs"));
    await flush();
    assert.match($("tools-log-count").textContent, /· 3 dropped by the Canvas buffer$/);
    await page.timers.tick(700);
    assert.match($("tools-log-count").textContent, /· 3 dropped by the Canvas buffer$/, "a read without drops keeps the total");
    await page.timers.tick(700);
    assert.match($("tools-log-count").textContent, /· 5 dropped by the Canvas buffer$/, "the next drops add to it");
    $("tools-log-package").value = "com.example.other";
    click($("tools-log-apply"));
    await flush();
    assert.doesNotMatch($("tools-log-count").textContent, /dropped/, "a new feed starts its own count");
  });

  // Regression: against the real LogFeed, a line lost past the first page of a backlog was
  // counted again on each page until the cursor passed it, so the page showed 2 for 1 drop.
  test("the drop count against the real log feed counts one lost line once over paged reads", async () => {
    const feed = new LogFeed({ spawnFollow: () => { throw new Error("not used"); } });
    const run = { ended: false, stopping: true };
    feed.run = run;
    for (let i = 1; i <= 1200; i += 1) {
      if (i === 900) feed.dropOne();
      else feed.onLine(run, Buffer.from(JSON.stringify({ kind: "line", ts: "2026-10-07T00:00:00Z", text: "line " + i })));
    }
    try {
      const page = boot({
        platform: "android",
        reply: ({ path, method }) => {
          if (path.startsWith("/tools/logs?") && method === "GET") {
            const query = new URL("http://canvas" + path).searchParams;
            return { status: 200, body: feed.read(Number(query.get("after")), Number(query.get("limit"))) };
          }
          if (path === "/tools/logs") return { status: 200, body: { ok: true, running: true } };
          return null;
        },
      });
      const { $ } = page;
      click($("tools-toggle"));
      await flush();
      click($("tools-tab-logs"));
      await flush();
      for (let i = 0; i < 4; i += 1) await page.timers.tick(700);
      assert.match($("tools-log-count").textContent, /· 1 dropped by the Canvas buffer$/);
    } finally {
      feed.run = null;
      clearTimeout(feed.idleTimer);
    }
  });

  // Regression: the verdict on the re-read comes from the re-read itself. A network.status that
  // fails with no_active_session writes nothing into the message box (it shows the no-session
  // callout), yet the re-read failed and the hint must say so.
  test("a timed-out change reports its own re-read failure even when that failure leaves the message box empty", async () => {
    let session = true;
    const page = boot({
      platform: "android",
      reply: ({ op }) => {
        if (op === "network.status") {
          return session
            ? ok({ proxy: { running: false, port: null }, attached: false, recent_flow_count: 0 })
            : refused(409, "no_active_session", "No Autonom session is on this device", "autonom session start --serial emulator-5580");
        }
        if (op === "network.capture") { session = false; return { status: 504, body: { ok: false, error: "the tools call took longer than 60 s", error_code: "timeout" } }; }
        return null;
      },
    });
    const { $, ops } = page;
    click($("tools-toggle"));
    await flush();
    click($("tools-tab-network"));
    await flush();
    click($("tools-net-start"));
    click($("tools-net-confirm-go"));
    await flush();
    assert.equal(ops("network.capture").length, 1);
    assert.equal(ops("network.status").length, 2, "network.status is read again once");
    const box = $("tools-msg-network");
    assert.match(box.textContent, /outcome is unknown/);
    assert.match(box.textContent, /Re-reading the current state also failed: No Autonom session is on this device \(no_active_session\)/);
    assert.doesNotMatch(box.textContent, /current state was re-read/);
  });

  // Regression: a timed-out location change re-reads the location where the device can report it
  // (location.get on Android), never the permission list, and says plainly when it cannot.
  test("a timed-out location change re-reads the location on Android and says it cannot on iOS", async () => {
    const timeout = { status: 504, body: { ok: false, error: "the tools call took longer than 60 s", error_code: "timeout" } };
    const android = boot({
      platform: "android",
      reply: ({ op }) => op === "location.set" ? timeout
        : op === "location.get" ? ok({ latitude: 52.3702, longitude: 4.8952, requested: { latitude: 52.3702, longitude: 4.8952 }, delivered: true })
          : null,
    });
    click(android.$("tools-toggle"));
    await flush();
    const permsBefore = android.ops("permissions.list").length;
    click(android.document.querySelector("[data-loc-preset=Amsterdam]"));
    await flush();
    assert.equal(android.ops("location.set").length, 1, "the change is sent once and never retried");
    assert.equal(android.ops("location.get").length, 2, "initial location plus timeout read-back");
    assert.equal(android.ops("permissions.list").length, permsBefore, "the permission list is not what a location change touches");
    assert.match(android.$("tools-loc-readout").textContent, /^Delivered: 52\.3702, 4\.8952$/);
    assert.match(android.$("tools-msg-app").textContent, /outcome is unknown/);
    assert.match(android.$("tools-msg-app").textContent, /The location was read back/);

    // The read-back fails too: its own error is named.
    const failing = boot({
      platform: "android",
      reply: ({ op }) => op === "location.set" ? timeout
        : op === "location.get" ? refused(502, "backend_failed", "the emulator console did not answer", null) : null,
    });
    click(failing.$("tools-toggle"));
    await flush();
    click(failing.document.querySelector("[data-loc-preset=Tokyo]"));
    await flush();
    assert.match(failing.$("tools-msg-app").textContent, /Re-reading the current state also failed: the emulator console did not answer \(backend_failed\)/);

    const ios = boot({ platform: "ios", reply: ({ op }) => op === "location.clear" || op === "location.set" ? timeout : null });
    click(ios.$("tools-toggle"));
    await flush();
    const iosPerms = ios.ops("permissions.list").length;
    click(ios.$("tools-loc-clear"));
    await flush();
    assert.equal(ios.ops("location.clear").length, 1);
    assert.equal(ios.ops("location.get").length, 0, "the Simulator cannot report its location");
    assert.equal(ios.ops("permissions.list").length, iosPerms);
    assert.match(ios.$("tools-msg-app").textContent, /outcome is unknown/);
    assert.match(ios.$("tools-msg-app").textContent, /cannot report its location, so it could not be re-read/);
    assert.doesNotMatch(ios.$("tools-msg-app").textContent, /current state was re-read/);
    assert.match(ios.$("tools-loc-readout").textContent, /^Unknown/);
  });
});

test("Network partial failure and unknown attachment never claim capture or blindly reattach", async () => {
  let status = {proxy:{running:true,port:8080},attached:"unknown"};
  const page = boot({reply:({op})=>op==="network.status"?ok(status):op==="network.capture"?refused(502,"backend_failed","connection failed"):null});
  const {$,ops}=page;
  click($("tools-toggle"));await flush();click($("tools-tab-network"));await flush();
  assert.equal($("tools-net-start").textContent,"Refresh connection");
  click($("tools-net-start"));await flush();
  assert.equal(ops("network.capture").length,0);
  assert.equal($("tools-net-confirm").hidden,true);
  status={proxy:{running:true,port:8080},attached:false};
  click($("tools-net-refresh"));await flush();
  assert.equal($("tools-net-start").textContent,"Connect and capture");
  click($("tools-net-start"));click($("tools-net-confirm-go"));await flush();
  assert.equal(ops("network.capture").length,1);
  assert.equal($("tools-net-attached").textContent,"No");
  assert.equal($("tools-net-start").hidden,false);
});

async function openNetworkFixture(options = {}) {
  const page = boot(options);
  click(page.$("tools-toggle"));
  await flush();
  click(page.$("tools-tab-network"));
  await flush();
  const row = page.$("tools-req-list").querySelector("[data-req]");
  click(row);
  await flush();
  return { ...page, row };
}

function fixtureReply(item) {
  return ({ op, body }) => {
    if (op === "network.requests") return ok({ requests: [{ id: "f1", method: "POST", status: 200, ...item }] });
    if (op !== "network.request") return null;
    if (body.payload.body) {
      const which = body.payload.body;
      const full = item[which + "_body_full"] ?? item[which + "_body_preview"];
      return ok(typeof full === "string" && !full.endsWith("…[truncated]")
        ? { complete: true, body: full } : { complete: false, reason: "not_captured" });
    }
    return ok({ request: { id: "f1", method: "POST", status: 200, ...item } });
  };
}

test("JSON defaults to Pretty, preserves tokens and Copy follows each body's visible view", async () => {
  const raw = '{"id":900719925474099312345,"text":"a \\\"quoted\\\" \\n line","empty":{},"items":[true,null,1e+100]}';
  const copied = [];
  const page = await openNetworkFixture({
    reply: fixtureReply({ request_body_preview: raw, response_body_preview: '{"secret":"[REDACTED]"}' }),
    clipboard: { writeText: async (value) => copied.push(value) },
  });
  const { $ } = page;
  const detail = $("tools-req-detail-body"), bodies = detail.querySelectorAll("pre");
  const pretty = detail.querySelector('[aria-label="Raw request body"]');
  const copyRequest = detail.querySelector('[aria-label="Copy request body"]');
  assert.equal(pretty.getAttribute("aria-pressed"), "true");
  assert.equal(pretty.textContent, "Raw");
  assert.ok(bodies[0].textContent.includes('\n  "id": 900719925474099312345,'));
  assert.ok(bodies[0].textContent.includes('"empty": {}'));
  assert.ok(bodies[0].textContent.includes('1e+100'));
  assert.deepEqual(JSON.parse(bodies[0].textContent), JSON.parse(raw));
  click(copyRequest);
  await flush();
  assert.equal(copied[0], bodies[0].textContent);
  assert.equal(detail.querySelectorAll('[role="status"]')[0].textContent, "Full body copied.");
  click(pretty);
  assert.equal(bodies[0].textContent, raw, "Raw restores exact bytes");
  click(copyRequest);
  await flush();
  assert.equal(copied[1], raw);
  assert.equal(detail.querySelector('[aria-label="Raw response body"]').getAttribute("aria-pressed"), "true");
  click(detail.querySelector('[aria-label="Copy response body"]'));
  await flush();
  assert.equal(copied[2], '{\n  "secret": "[REDACTED]"\n}');
  assert.equal(bodies[0].textContent, raw, "the body toggles are independent");
});

test("truncated JSON is pretty by default without completing missing data; Raw and Copy preserve the selected view", async () => {
  const marker = "…[truncated]";
  const fragments = [
    '{"items":[{"id":900719925474099312345,"text":"unfinished',
    '{"text":"escaped \\" quote, { [ and trailing ' + '\\',
    '{"items":[true,null,1e+',
    '{"next":',
    '[{"empty":{}},',
    '"root string fragment',
  ];
  for (const fragment of fragments) {
    const copied = [], raw = fragment + marker;
    const page = await openNetworkFixture({
      reply: fixtureReply({ response_body_preview: raw, response_headers_preview: { "Content-Type": "application/problem+json; charset=utf-8" } }),
      clipboard: { writeText: async value => copied.push(value) },
    });
    const detail = page.$("tools-req-detail-body"), body = detail.querySelector("pre");
    const toggle = detail.querySelector('[aria-label="Raw response body"]');
    assert.ok(toggle, fragment);
    assert.equal(toggle.disabled, false);
    assert.match(detail.textContent, /Response body · Incomplete/);
    const formatted = body.textContent;
    assert.ok(formatted.endsWith('\n' + marker));
    // Ignore only whitespace outside strings: formatting may not invent quotes,
    // closing brackets, values or round large numbers in the captured prefix.
    const tokens = value => value.match(/"(?:\\.|[^"\\])*(?:"|$)|[^\s]/g).join('');
    assert.equal(tokens(formatted.slice(0, -(marker.length + 1))), tokens(fragment));
    click(detail.querySelector('[aria-label="Copy response body"]')); await flush();
    assert.equal(copied.length, 0);
    assert.match(detail.textContent, /Full body was not saved/);
    click(toggle);
    assert.equal(body.textContent, raw);
    assert.match(detail.textContent, /Response body · Incomplete/);
    click(detail.querySelector('[aria-label="Copy response body"]')); await flush();
    assert.equal(copied.length, 0);
    click(toggle);
    assert.equal(body.textContent, formatted);
  }
  const page = await openNetworkFixture({ reply: fixtureReply({ response_body_preview: '<html>partial' + marker }) });
  const detail = page.$('tools-req-detail-body');
  assert.equal(detail.querySelector('[aria-label="Pretty response body"]').disabled, true);
  assert.match(detail.textContent, /Response body · Incomplete/);
});

test("Copy fetches the complete body on demand and honors Pretty/Raw independently of the preview", async () => {
  const full = JSON.stringify({items: Array.from({length: 300}, (_, id) => ({id, text: "test value"}))});
  const copied = [];
  const page = await openNetworkFixture({
    reply: fixtureReply({response_body_preview: full.slice(0, 2048) + "…[truncated]", response_body_full: full}),
    clipboard: {writeText: async value => copied.push(value)},
  });
  const detail = page.$("tools-req-detail-body");
  const copy = detail.querySelector('[aria-label="Copy response body"]');
  click(copy); await flush();
  assert.deepEqual(JSON.parse(copied[0]), JSON.parse(full));
  assert.ok(copied[0].includes("\n"));
  assert.equal(copied[0].includes("[truncated]"), false);
  click(detail.querySelector('[aria-label="Raw response body"]'));
  click(copy); await flush();
  assert.equal(copied[1], full);
  assert.ok(detail.querySelector("pre").textContent.endsWith("…[truncated]"));
  assert.match(detail.textContent, /Full body copied/);
});

test("unmarked invalid JSON and non-JSON previews remain raw; empty bodies and clipboard failure give usable feedback", async () => {
  const page = await openNetworkFixture({
    reply: fixtureReply({ request_body_preview: '{"cut":', response_body_preview: '<script>raw</script>' }),
    clipboard: { writeText: async () => { throw new Error("denied"); } },
  });
  const detail = page.$("tools-req-detail-body");
  assert.equal(detail.querySelector('[aria-label="Pretty request body"]').disabled, true);
  assert.equal(detail.querySelector('[aria-label="Pretty response body"]').disabled, true);
  assert.equal(detail.querySelectorAll("pre")[1].textContent, '<script>raw</script>');
  click(detail.querySelector('[aria-label="Copy response body"]'));
  await flush();
  assert.match(detail.querySelectorAll('[role="status"]')[1].textContent, /Could not copy/);
  assert.equal(detail.querySelector('[aria-label="Copy response body"]').disabled, false);
  assert.equal(detail.querySelectorAll("script").length, 0);
  const empty = await openNetworkFixture({ reply: fixtureReply({ request_body_preview: null, response_body_preview: "" }) });
  assert.equal(empty.$("tools-req-detail-body").querySelector('[aria-label="Copy request body"]').disabled, true);
});

test("request dialog closes with Escape/backdrop and ignores late detail responses", async () => {
  let resolveDetail;
  const page = await openNetworkFixture({ reply: ({ op }) => op === "network.requests"
    ? ok({ requests: [{ id: "f1", method: "POST", status: 200 }] })
    : op === "network.request" ? new Promise((resolve) => { resolveDetail = resolve; }) : null });
  const { $, row } = page, dialog = $("tools-req-detail");
  assert.equal(dialog.localName, "dialog");
  assert.equal(dialog.hasAttribute("open"), true);
  assert.match($("tools-req-detail-body").textContent, /Loading/);
  fire($("tools-req-close"), "keydown", { key: "Escape" });
  assert.equal(dialog.hidden, true);
  assert.equal($("tools").hidden, false, "Escape closes detail before the Tools drawer");
  assert.equal(page.document.activeElement, row);
  click(row);
  await flush();
  click(dialog);
  assert.equal(dialog.hidden, true);
  resolveDetail(ok({ request: { id: "f1", request_body_preview: "{}" } }));
  await flush();
  assert.equal(dialog.hidden, true, "late completion cannot reopen closed details");
  click(row);
  await flush();
  click($("tools-tab-logs"));
  assert.equal(dialog.hidden, true, "switching tabs closes details");
});


describe("App deeplinks", () => {
  const storage = () => { const values = new Map(); return { getItem: key => values.get(key) || null, setItem: (key, value) => values.set(key, value) }; };
  const open = async (page, link) => { page.$("tools-deeplink").value = link; click(page.$("tools-deeplink-open")); await flush(); };
  const selectApp = (page, id) => { page.$("tools-app-id").value = id; fire(page.$("tools-app-id"), "input"); };
  test("history is per app, bounded, deduplicated, persisted and replayable", async () => {
    const saved = storage();
    const reply = ({ op }) => op === "app.open_url" ? ok({ opened: true, handled_by: "com.example.app/Main" }) : null;
    const page = boot({ storage: saved, reply });
    click(page.$("tools-toggle")); await flush();
    for (let i = 0; i < 6; i++) await open(page, "myapp://screen/" + i);
    assert.equal(page.$("tools-deeplinks").children.length, 5);
    assert.deepEqual(page.ops("app.open_url")[0].body.payload, { url: "myapp://screen/0", app_id: "com.example.app" });
    await open(page, "myapp://screen/3");
    assert.equal(page.$("tools-deeplinks").children.length, 5);
    assert.equal(page.$("tools-deeplinks").children[0].textContent, "myapp://screen/3");
    selectApp(page, "com.other.app");
    assert.equal(page.$("tools-deeplinks").children.length, 0);
    await open(page, "other://home");
    selectApp(page, "com.example.app");
    assert.equal(page.$("tools-deeplinks").children.length, 5);
    click(page.$("tools-deeplinks").querySelector("button")); await flush();
    assert.equal(page.ops("app.open_url").at(-1).body.payload.url, "myapp://screen/3");
    const reload = boot({ storage: saved, reply });
    click(reload.$("tools-toggle")); await flush();
    assert.equal(reload.$("tools-deeplinks").children.length, 5);
    click(reload.$("tools-deeplinks-clear"));
    assert.equal(reload.$("tools-deeplinks").children.length, 0);
    selectApp(reload, "com.other.app");
    assert.equal(reload.$("tools-deeplinks").children[0].textContent, "other://home");
  });
  test("invalid links, failures and unresolved URLs do not enter recent history", async () => {
    let warn = false;
    const page = boot({ reply: ({ op }) => op === "app.open_url" ? warn ? ok({ opened: true, warnings: [{error:"No handler"}] }) : refused(502,"backend_failed","No handler") : null });
    click(page.$("tools-toggle")); await flush();
    await open(page, "not a url");
    assert.equal(page.ops("app.open_url").length, 0);
    await open(page, "myapp://missing");
    assert.equal(page.$("tools-deeplinks").children.length, 0);
    warn = true;
    await open(page, "myapp://missing");
    assert.equal(page.$("tools-deeplinks").children.length, 0);
    assert.match(page.$("tools-msg-app").textContent, /No handler/);
  });
  test("a pending open remains bound to the original app and cannot be duplicated", async () => {
    let finish;
    const page = boot({ reply: ({ op }) => op === "app.open_url" ? new Promise(resolve => { finish = () => resolve(ok({ opened:true })); }) : null });
    click(page.$("tools-toggle")); await flush();
    await open(page, "myapp://one");
    selectApp(page, "com.other.app");
    await open(page, "other://two");
    assert.equal(page.ops("app.open_url").length, 1);
    finish(); await flush();
    assert.equal(page.$("tools-deeplinks").children.length, 0);
    selectApp(page, "com.example.app");
    assert.equal(page.$("tools-deeplinks").children[0].textContent, "myapp://one");
  });
  test("blocked storage still allows opening and keeping in-page history; iOS uses OS routing", async () => {
    const page = boot({ platform:"ios", storage:{ getItem(){throw Error("blocked")}, setItem(){throw Error("blocked")} }, reply:({op})=>op==="app.open_url"?ok({opened:true}):null });
    click(page.$("tools-toggle")); await flush();
    await open(page,"myapp://home");
    assert.deepEqual(page.ops("app.open_url")[0].body.payload,{url:"myapp://home"});
    assert.equal(page.$("tools-deeplinks").children.length,1);
  });
});


describe("Named locations", () => {
  const storage = () => { const map = new Map(); return {getItem:key=>map.get(key)||null,setItem:(key,value)=>map.set(key,value)}; };
  test("current location loads on open and saved names persist without setting the device", async () => {
    const saved = storage();
    const reply = ({op}) => op === "location.get" ? ok({latitude:55.75,longitude:37.61,delivered:true}) : null;
    const page = boot({storage:saved,reply});
    click(page.$("tools-toggle")); await flush();
    assert.match(page.$("tools-loc-readout").textContent,/Current: 55.7500, 37.6100/);
    assert.equal(page.$("tools-location-form").hidden,true);
    click(page.$("tools-location-add"));
    assert.equal(page.$("tools-location-form").hidden,false);
    assert.equal(page.$("tools-location-add").getAttribute("aria-expanded"),"true");
    assert.equal(page.document.activeElement,page.$("tools-location-name"));
    assert.equal(page.$("tools-lat").value,"55.75");
    page.$("tools-location-name").value="Office";
    click(page.$("tools-location-save")); await flush();
    assert.equal(page.ops("location.set").length,0);
    assert.equal(page.$("tools-locations-custom").children.length,1);
    assert.match(page.$("tools-location-save-status").textContent,/Saved Office/);
    page.$("tools-lat").value="55.76";
    click(page.$("tools-location-save")); await flush();
    assert.equal(page.$("tools-locations-custom").children.length,1);
    const reload=boot({storage:saved,reply});
    click(reload.$("tools-toggle")); await flush();
    assert.match(reload.$("tools-locations-custom").textContent,/Office55.7600, 37.6100/);
    click(reload.$("tools-locations-custom").querySelector("button")); await flush();
    assert.deepEqual(reload.ops("location.set")[0].body.payload,{latitude:55.76,longitude:37.61});
    assert.equal(reload.$("tools-locations-custom").querySelector("button").getAttribute("aria-pressed"),"true");
  });
  test("invalid points are not saved and blocked storage is reported honestly", async () => {
    const page=boot({storage:{getItem(){throw Error("blocked")},setItem(){throw Error("blocked")}}});
    click(page.$("tools-toggle")); await flush();
    page.$("tools-location-name").value="Office";page.$("tools-lat").value="91";page.$("tools-lon").value="0";
    click(page.$("tools-location-save"));
    assert.equal(page.$("tools-locations-custom").children.length,0);
    page.$("tools-lat").value="0";click(page.$("tools-location-save"));
    assert.equal(page.$("tools-locations-custom").children.length,1);
    assert.match(page.$("tools-location-save-status").textContent,/this page only/);
    assert.equal(page.ops("location.set").length,0);
  });
  test("saved location menu edits in place, validates collisions, cancels and never applies to device", async () => {
    const saved=storage(), original=[{name:"Office",latitude:55,longitude:37},{name:"Home",latitude:1,longitude:2}];
    saved.setItem("autonom.canvas.locations.v1",JSON.stringify(original));
    const page=boot({storage:saved});click(page.$("tools-toggle"));await flush();
    const menu=()=>page.$("tools-locations-custom").querySelector(".tools-location-more");
    click(menu());assert.equal(menu().getAttribute("aria-expanded"),"true");
    const edit=page.document.querySelector("[data-location-edit]"),remove=page.document.querySelector("[data-location-delete]");
    assert.equal(page.document.activeElement,edit);
    fire(edit,"keydown",{key:"ArrowDown"});assert.equal(page.document.activeElement,remove);
    fire(remove,"keydown",{key:"Home"});assert.equal(page.document.activeElement,edit);
    fire(edit,"keydown",{key:"End"});assert.equal(page.document.activeElement,remove);
    fire(remove,"keydown",{key:"ArrowUp"});assert.equal(page.document.activeElement,edit);
    const tab=fire(edit,"keydown",{key:"Tab"});assert.equal(tab.defaultPrevented,false);assert.equal(menu().getAttribute("aria-expanded"),"false");
    fire(menu(),"keydown",{key:"ArrowUp"});assert.equal(page.document.activeElement,remove);

    fire(page.document.activeElement,"keydown",{key:"Escape"});assert.equal(menu().getAttribute("aria-expanded"),"false");assert.equal(page.document.activeElement,menu());assert.equal(page.$("tools").hidden,false,"Escape closes only the menu");
    click(menu());click(page.$("tools-location-add"));assert.equal(menu().getAttribute("aria-expanded"),"false");
    click(menu());click(page.document.querySelector("[data-location-edit]"));
    assert.equal(page.$("tools-location-edit-lat").value,"55");assert.equal(page.$("tools-location-edit-lon").value,"37");
    page.$("tools-location-name").value="Changed";click(page.$("tools-location-edit-cancel"));
    assert.deepEqual(JSON.parse(saved.getItem("autonom.canvas.locations.v1")),original);
    click(menu());click(page.document.querySelector("[data-location-edit]"));
    page.$("tools-location-name").value="home";click(page.$("tools-location-save"));assert.match(page.$("tools-location-save-status").textContent,/already uses/);
    page.$("tools-location-name").value="New office";page.$("tools-location-edit-lat").value="91";click(page.$("tools-location-save"));assert.match(page.$("tools-location-save-status").textContent,/Latitude/);
    page.$("tools-location-edit-lat").value="56.123456";page.$("tools-location-edit-lon").value="38.654321";
    const main=[page.$("tools-lat").value,page.$("tools-lon").value];click(page.$("tools-location-save"));
    assert.deepEqual(JSON.parse(saved.getItem("autonom.canvas.locations.v1")),[{name:"New office",latitude:56.123456,longitude:38.654321},original[1]]);
    assert.deepEqual([page.$("tools-lat").value,page.$("tools-lon").value],main);assert.equal(page.$("tools-location-form").hidden,true);assert.equal(page.ops("location.set").length,0);
    const reload=boot({storage:saved});click(reload.$("tools-toggle"));await flush();assert.match(reload.$("tools-locations-custom").textContent,/New office/);
  });
  test("delete persists, Undo restores original order and no device request is sent", async () => {
    const saved=storage(),original=[{name:"Office",latitude:55,longitude:37},{name:"Home",latitude:1,longitude:2}];saved.setItem("autonom.canvas.locations.v1",JSON.stringify(original));
    const page=boot({storage:saved});click(page.$("tools-toggle"));await flush();
    click(page.document.querySelector(".tools-location-more"));click(page.document.querySelector("[data-location-delete]"));
    assert.deepEqual(JSON.parse(saved.getItem("autonom.canvas.locations.v1")),[original[1]]);assert.equal(page.$("tools-locations-custom").children.length,1);
    click(page.$("tools-location-feedback").querySelector("button"));assert.deepEqual(JSON.parse(saved.getItem("autonom.canvas.locations.v1")),original);assert.equal(page.ops("location.set").length,0);
    click(page.document.querySelector(".tools-location-more"));click(page.document.querySelector("[data-location-delete]"));
    const reload=boot({storage:saved});click(reload.$("tools-toggle"));await flush();assert.equal(reload.$("tools-locations-custom").children.length,1);assert.doesNotMatch(reload.$("tools-locations-custom").textContent,/Office/);
  });
  test("equal coordinates highlight only one row and successful explicit selection wins", async () => {
    const saved=storage();saved.setItem("autonom.canvas.locations.v1",JSON.stringify([{name:"Current point",latitude:37.422,longitude:-122.084}]));
    let fail=false,latitude=37.422;
    const page=boot({storage:saved,reply:({op})=>op==="location.get"?ok({latitude,longitude:-122.084}):op==="location.set"&&fail?refused(502,"backend_failed","Failed"):null});
    click(page.$("tools-toggle"));await flush();
    const selected=()=>page.document.querySelectorAll('[data-lat][aria-pressed="true"]');
    assert.equal(selected().length,1);assert.equal(selected()[0].getAttribute("data-location-key"),"saved:Current point");
    click(page.document.querySelector('[data-loc-preset="Mountain View"]'));await flush();
    assert.equal(selected().length,1);assert.equal(selected()[0].getAttribute("data-location-key"),"preset:Mountain View");
    click(page.$("tools-loc-get"));await flush();assert.equal(selected()[0].getAttribute("data-location-key"),"preset:Mountain View");
    fail=true;click(page.document.querySelector('[data-location-key="saved:Current point"]'));await flush();assert.equal(selected()[0].getAttribute("data-location-key"),"preset:Mountain View");
    fail=false;click(page.document.querySelector('[data-location-key="saved:Current point"]'));await flush();assert.equal(selected().length,1);assert.equal(selected()[0].getAttribute("data-location-key"),"saved:Current point");
    latitude=50;click(page.$("tools-loc-get"));await flush();assert.equal(selected().length,0);
  });
  test("late read-back cannot replace a newer location set", async () => {
    let finish;
    const page=boot({reply:({op})=>op==="location.get"?new Promise(resolve=>{finish=()=>resolve(ok({latitude:1,longitude:2}))}):null});
    click(page.$("tools-toggle"));await flush();
    page.$("tools-lat").value="55";page.$("tools-lon").value="37";
    click(page.$("tools-loc-set"));await flush();
    finish();await flush();
    assert.match(page.$("tools-loc-readout").textContent,/Requested: 55.0000, 37.0000/);
  });
});

 test("biometric readiness, custom finger id and action feedback", async () => {
  const page=boot({platform:"android",reply:({op})=>op==="biometric.status"?ok({biometry:"fingerprint",enrolled:false,count:0,operation:"idle"}):op==="simulate"?ok({message:"Fingerprint touch sent. Check the app prompt."}):null});
  click(page.$("tools-toggle")); await flush(); click(page.$("tools-tab-simulate")); await flush();
  assert.match(page.$("tools-biometry-status").textContent,/Not enrolled.*No active prompt/);
  page.$("tools-finger-id").value="7";
  click(page.document.querySelector('[data-sim=biometric][data-action=match]')); await flush();
  assert.deepEqual(page.ops("simulate")[0].body.payload,{control:"biometric",action:"match",values:{finger_id:7}});
  assert.match(page.$("tools-msg-simulate").textContent,/Check the app prompt/);
  page.$("tools-finger-id").value="0";
  click(page.document.querySelector('[data-sim=biometric][data-action=match]')); await flush();
  assert.equal(page.ops("simulate").length,1);
 });
 test("iOS readiness labels Face ID and sends accessibility text size", async () => {
  const page=boot({platform:"ios",reply:({op})=>op==="biometric.status"?ok({biometry:"face",enrolled:true,operation:"unknown"}):op==="simulate"?ok({verified:true}):null});
  click(page.$("tools-toggle")); await flush(); click(page.$("tools-tab-simulate")); await flush();
  assert.equal(page.$("tools-biometry-title").textContent,"Face ID");
  assert.equal(page.document.querySelector('[data-sim=biometric][data-action=match]').textContent,"Success");
  click(page.document.querySelector('[data-sim=text-size][data-action=accessibility-extra-extra-extra-large]')); await flush();
  assert.equal(page.ops("simulate")[0].body.payload.action,"accessibility-extra-extra-extra-large");
 });

test("Android failure uses a distinct configurable fingerprint id", async () => {
 const page=boot({platform:"android",reply:({op})=>op==="simulate"?ok({verified:false}):null});
 click(page.$("tools-toggle"));await flush();click(page.$("tools-tab-simulate"));await flush();
 const fail=page.document.querySelector('[data-sim=biometric][data-action=nonmatch]');
 assert.equal(fail.textContent,"Failure");
 click(fail);await flush();
 assert.deepEqual(page.ops("simulate")[0].body.payload,{control:"biometric",action:"nonmatch",values:{finger_id:2147483647}});
 page.$("tools-finger-failure-id").value="1";click(fail);await flush();
 assert.equal(page.ops("simulate").length,1);
 assert.match(page.$("tools-msg-simulate").textContent,/different, unenrolled/);
});

// --- Push form (canvas-push-form.mjs): the Simulate tab's push row on both platforms ---------
// Assertions compare text and plain values only: a failed assert that has to print a fake DOM
// element takes minutes to format.

describe("Push form", () => {
  const memory = () => { const values = new Map(); return { getItem: (key) => values.get(key) ?? null, setItem: (key, value) => values.set(key, String(value)) }; };
  async function openSimulate(page) {
    click(page.$("tools-toggle"));
    await flush();
    click(page.$("tools-tab-simulate"));
    await flush();
  }
  function type(page, id, value) { page.$(id).value = value; fire(page.$(id), "input"); }
  function check(page, id, on) { page.$(id).checked = on; fire(page.$(id), "change"); }
  function choose(page, id, value) { page.$(id).value = value; fire(page.$(id), "change"); }
  const sendButton = (page) => page.document.querySelector("[data-sim=push]");
  async function send(page) { click(sendButton(page)); await flush(); }
  const sent = (page) => { const calls = page.ops("simulate"); return calls.length ? calls[calls.length - 1].body.payload.values : null; };
  const rows = (page) => page.$("tools-push-data").children;
  const status = (page) => page.$("tools-msg-simulate").textContent;
  const replies = (list) => ({ op }) => (op === "simulate" ? list.shift() : null);

  test("Android: Send builds the message, the delivery and Reach a stopped app; Enter in a field never sends", async () => {
    const page = boot({ platform: "android", reply: ({ op }) => op === "simulate" ? ok({ control: "push", delivery: "app", verified: true, verification: "read_back" }) : null });
    await openSimulate(page);
    assert.equal(sendButton(page).hidden, false);
    assert.equal(page.$("tools-push-summary").textContent, "Autonom — Hello from the Canvas");
    for (const id of ["tools-push-app", "tools-push-title", "tools-push-badge", "tools-push-sound"]) {
      assert.equal(fire(page.$(id), "keydown", { key: "Enter" }).defaultPrevented, true, id);
    }
    assert.equal(fire(page.$("tools-push-body"), "keydown", { key: "Enter" }).defaultPrevented, false, "Enter makes a new line in Body");
    assert.equal(page.ops("simulate").length, 0);

    await send(page);
    assert.deepEqual(sent(page), { app_id: "com.example.app", message: { title: "Autonom", body: "Hello from the Canvas" }, delivery: "app", include_stopped: false });
    assert.equal(page.ops("simulate")[0].body.payload.control, "push");
    assert.equal(page.ops("simulate")[0].body.payload.action, "send");
    assert.equal(status(page), "Push delivered. It is in the notification shade.");

    check(page, "tools-push-stopped", true);
    type(page, "tools-push-app", "com.other.app");
    await send(page);
    assert.deepEqual(sent(page), { app_id: "com.other.app", message: { title: "Autonom", body: "Hello from the Canvas" }, delivery: "app", include_stopped: true });

    assert.match(page.$("tools-push-delivery-note").textContent, /own push code\. Needs an emulator image without Play Store/);
    choose(page, "tools-push-delivery", "shade");
    assert.equal(page.$("tools-push-stopped-field").hidden, true, "Reach a stopped app is for To the app only");
    assert.match(page.$("tools-push-delivery-note").textContent, /plain notification from the system\. The app’s code does not run/);
    await send(page);
    assert.deepEqual(sent(page), { app_id: "com.other.app", message: { title: "Autonom", body: "Hello from the Canvas" }, delivery: "shade" });
  });

  test("no app id is refused before the device, except for shade delivery, which needs none", async () => {
    const page = boot({ platform: "android", reply: ({ op }) => op === "simulate" ? ok({ delivery: "shade", verified: true }) : null });
    await openSimulate(page);
    page.$("tools-app-id").value = "";
    await send(page);
    assert.equal(page.ops("simulate").length, 0);
    assert.match(status(page), /Enter a package here or on the App tab\. \(invalid_value\)/);
    assert.equal(page.$("tools-push-app").getAttribute("aria-invalid"), "true");
    assert.equal(page.$("tools-push-details").open, true, "the block opens to show the marked field");
    choose(page, "tools-push-delivery", "shade");
    await send(page);
    assert.deepEqual(sent(page), { message: { title: "Autonom", body: "Hello from the Canvas" }, delivery: "shade" });
    assert.equal(status(page), "Notification shown in the shade. The app’s code did not run.");
  });

  test("data rows: added and removed, an empty key is skipped, a duplicate or reserved key is refused in the page", async () => {
    const page = boot({ platform: "android", reply: ({ op }) => op === "simulate" ? ok({ verified: false, verification: "not_in_shade" }) : null });
    await openSimulate(page);
    assert.equal(page.$("tools-push-data-columns").hidden, true);
    click(page.$("tools-push-data-add"));
    assert.equal(rows(page).length, 1);
    assert.equal(page.$("tools-push-data-columns").hidden, false);
    const [first] = rows(page);
    assert.equal(page.document.activeElement === first.children[0], true, "focus moves to the new key");
    assert.equal(first.children[0].getAttribute("aria-label"), "Data key 1");
    assert.equal(first.children[2].getAttribute("aria-label"), "Remove data field 1");
    first.children[0].value = "url"; fire(first.children[0], "input");
    first.children[1].value = "myapp://orders/42"; fire(first.children[1], "input");
    click(page.$("tools-push-data-add"));
    rows(page)[1].children[1].value = "no key"; fire(rows(page)[1].children[1], "input");
    assert.equal(page.$("tools-push-summary").textContent, "Autonom — Hello from the Canvas · 1 data field");
    await send(page);
    assert.deepEqual(sent(page).message, { title: "Autonom", body: "Hello from the Canvas", data: { url: "myapp://orders/42" } });

    click(page.$("tools-push-data-add"));
    const third = rows(page)[2].children[0];
    third.value = "url"; fire(third, "input");
    await send(page);
    assert.equal(page.ops("simulate").length, 1, "a duplicate key never reaches the device");
    assert.match(status(page), /The data key “url” is used twice/);
    assert.equal(third.getAttribute("aria-invalid"), "true");
    for (const key of ["aps", "from", "message_type", "collapse_key", "google.c.a.e", "gcm.notification.title"]) {
      third.value = key; fire(third, "input");
      assert.equal(third.getAttribute("aria-invalid"), null, "typing clears the mark");
      await send(page);
      assert.equal(page.ops("simulate").length, 1, key);
      assert.match(status(page), new RegExp("The data key “" + key.replace(/\./g, "\\.") + "” is reserved"), key);
    }
    click(rows(page)[2].children[2]);
    assert.equal(rows(page).length, 2);
    assert.equal(page.document.activeElement === page.$("tools-push-data-add"), true, "focus returns to Add field");
    await send(page);
    assert.equal(page.ops("simulate").length, 2);
    assert.equal(status(page), "Push delivered to the app. Nothing in the shade: an app that is open handles it itself.");
  });

  test("Silent turns the alert fields off and sends data only; badge and sound are checked in the page", async () => {
    const page = boot({ platform: "ios", reply: ({ op }) => op === "simulate" ? ok({ verified: false, verification: "unavailable" }) : null });
    await openSimulate(page);
    type(page, "tools-push-subtitle", "Today");
    type(page, "tools-push-badge", "3");
    type(page, "tools-push-sound", "chime.caf");
    await send(page);
    assert.deepEqual(sent(page), { app_id: "com.example.App", message: { title: "Autonom", subtitle: "Today", body: "Hello from the Canvas", badge: 3, sound: "chime.caf" } });
    assert.equal(status(page), "Push sent (the device cannot confirm it).");
    for (const [text, expected] of [["", undefined], ["0", 0], ["-1", null], ["1.5", null], ["two", null]]) {
      type(page, "tools-push-badge", text);
      const before = page.ops("simulate").length;
      await send(page);
      if (expected === null) {
        assert.equal(page.ops("simulate").length, before, text);
        assert.match(status(page), /Badge must be a whole number, 0 or more/, text);
        assert.equal(page.$("tools-push-badge").getAttribute("aria-invalid"), "true");
      } else assert.equal(sent(page).message.badge, expected, text);
    }
    type(page, "tools-push-badge", "");
    check(page, "tools-push-silent", true);
    for (const id of ["tools-push-title", "tools-push-body", "tools-push-subtitle"]) assert.equal(page.$(id).disabled, true, id);
    assert.equal(page.$("tools-push-summary").textContent, "Silent push");
    click(page.$("tools-push-data-add"));
    const [row] = rows(page);
    row.children[0].value = "order_id"; fire(row.children[0], "input");
    row.children[1].value = "42"; fire(row.children[1], "input");
    assert.equal(page.$("tools-push-summary").textContent, "Silent push · 1 data field");
    await send(page);
    assert.deepEqual(sent(page).message, { sound: "chime.caf", silent: true, data: { order_id: "42" } });
    check(page, "tools-push-silent", false);
    assert.equal(page.$("tools-push-title").disabled, false);
    type(page, "tools-push-title", "  ");
    type(page, "tools-push-body", "");
    type(page, "tools-push-subtitle", "");
    row.children[0].value = ""; fire(row.children[0], "input");
    const before = page.ops("simulate").length;
    await send(page);
    assert.equal(page.ops("simulate").length, before);
    assert.match(status(page), /Add a title, a body or a data field, or tick Silent/);
    assert.equal(page.$("tools-push-summary").textContent, "Nothing to send yet");
  });

  test("Edit as JSON: filled from the fields, back to the fields only when the form can show everything", async () => {
    const page = boot({ platform: "android", reply: ({ op }) => op === "simulate" ? ok({ verified: false, verification: "receiver_accepted" }) : null });
    await openSimulate(page);
    type(page, "tools-push-badge", "2");
    check(page, "tools-push-json-mode", true);
    assert.equal(page.$("tools-push-fields").hidden, true);
    assert.equal(page.$("tools-push-json").hidden, false);
    assert.equal(page.$("tools-push-payload").value, JSON.stringify({ title: "Autonom", body: "Hello from the Canvas", badge: 2 }, null, 2));
    assert.equal(page.$("tools-push-summary").textContent, "Custom JSON");

    type(page, "tools-push-payload", JSON.stringify({ title: "Sale", category: "promo", data: { n: 1, url: "x" } }));
    check(page, "tools-push-json-mode", false);
    assert.equal(page.$("tools-push-json-mode").checked, true, "the switch stays on");
    assert.equal(page.$("tools-push-fields").hidden, true);
    assert.equal(page.$("tools-push-json-problem").hidden, false);
    assert.match(page.$("tools-push-json-problem").textContent, /The form cannot show category, data\.n\. Edit them here/);
    await send(page);
    assert.deepEqual(sent(page), { app_id: "com.example.app", message: { title: "Sale", category: "promo", data: { n: 1, url: "x" } }, delivery: "app", include_stopped: false });
    assert.equal(status(page), "Data push delivered to the app.");

    type(page, "tools-push-payload", JSON.stringify({ aps: { alert: "raw" } }));
    const before = page.ops("simulate").length;
    await send(page);
    assert.equal(page.ops("simulate").length, before, "a raw APNs payload is refused on Android");
    assert.match(status(page), /works on iOS only/);
    type(page, "tools-push-payload", "{not json");
    check(page, "tools-push-json-mode", false);
    assert.match(page.$("tools-push-json-problem").textContent, /The JSON is not valid\. Fix it to go back to the fields\./);

    type(page, "tools-push-payload", JSON.stringify({ schema: "autonom.push/v1", title: "Sale", badge: 1, silent: false, data: { url: "myapp://sale" } }));
    check(page, "tools-push-json-mode", false);
    assert.equal(page.$("tools-push-json-mode").checked, false);
    assert.equal(page.$("tools-push-fields").hidden, false);
    assert.equal(page.$("tools-push-title").value, "Sale");
    assert.equal(page.$("tools-push-body").value, "");
    assert.equal(page.$("tools-push-badge").value, "1");
    assert.equal(rows(page).length, 1);
    assert.equal(rows(page)[0].children[0].value, "url");
    assert.equal(rows(page)[0].children[1].value, "myapp://sale");
    assert.equal(page.$("tools-push-summary").textContent, "Sale · 1 data field");

    type(page, "tools-push-badge", "-1");
    check(page, "tools-push-json-mode", true);
    assert.equal(page.$("tools-push-json-mode").checked, false, "fields that cannot be built stay as fields");
    assert.match(status(page), /Badge must be a whole number/);
  });

  test("iOS: JSON with a top-level aps is sent as a raw payload; Preview shows it without a call", async () => {
    const page = boot({ platform: "ios", reply: ({ op }) => op === "simulate" ? ok({ verified: false, verification: "unavailable" }) : null });
    await openSimulate(page);
    check(page, "tools-push-json-mode", true);
    const raw = { aps: { alert: { title: "Raw", body: "As it is" }, sound: "default" }, deeplink: "myapp://x" };
    type(page, "tools-push-payload", JSON.stringify(raw));
    await send(page);
    assert.deepEqual(sent(page), { app_id: "com.example.App", payload: raw });
    click(page.$("tools-push-preview-run"));
    await flush();
    assert.equal(page.ops("push.compose").length, 0);
    assert.equal(page.$("tools-push-preview").hidden, false);
    assert.match(page.$("tools-push-preview-head").textContent, new RegExp("as it is \\(" + JSON.stringify(raw).length + " bytes\\)"));
    assert.equal(page.$("tools-push-preview-body").textContent, JSON.stringify(raw, null, 2));
  });

  test("the status line says what happened, every warning in plain words, and what to do when a push is not delivered", async () => {
    const notDelivered = (reason, hint) => ({ status: 409, body: { ok: false, error: "the push was not delivered", error_code: "push_not_delivered", hint, reason, capability: "simulator.push" } });
    const android = boot({ platform: "android", reply: replies([
      ok({ delivery: "app", verified: false, verification: "not_in_shade", warnings: [{ code: "push_notifications_denied", error: "not granted", hint: "autonom permissions grant notifications com.example.app" }] }),
      ok({ delivery: "shade", verified: true, verification: "read_back", warnings: [{ code: "push_shade_only", error: "the app's code did not run" }] }),
      ok({ delivery: "app", verified: true, verification: "read_back", warnings: [{ code: "brand_new_warning", error: "Something new happened." }] }),
      notDelivered("no_root", "use a google_apis emulator image (not google_apis_playstore); receiver=<package>/<class>"),
      notDelivered("not_received", "launch it once (autonom session launch) or pass include_stopped=true"),
      notDelivered("no_receiver", "Pass receiver=<package>/<class>"),
      notDelivered("rejected", "read its log with autonom logs tail"),
      refused(404, "app_not_installed", "com.example.app is not installed on the device", "Install it first."),
    ]) });
    await openSimulate(android);
    await send(android);
    assert.equal(status(android), "Push delivered to the app. Notifications are not allowed for this app, so nothing is shown: grant them on the App tab.");
    assert.equal(android.$("tools-msg-simulate").getAttribute("data-kind"), "ok");
    await send(android);
    assert.equal(status(android), "Notification shown in the shade. The app’s code did not run.");
    await send(android);
    assert.equal(status(android), "Push delivered. It is in the notification shade.Something new happened.");
    await send(android);
    assert.equal(android.$("tools-msg-simulate").getAttribute("data-kind"), "error");
    assert.equal(status(android), "the push was not delivered (push_not_delivered)This emulator image has no root, as Play Store images do not. " +
      "Use an emulator image without Play Store, or choose “Notification shade only” under Delivery.");
    await send(android);
    assert.match(status(android), /\(push_not_delivered\)The app is stopped or was never started\. Open the app once, or tick “Reach a stopped app”\.$/);
    await send(android);
    assert.match(status(android), /\(push_not_delivered\)The app has no push receiver .*Notification shade only/);
    await send(android);
    assert.match(status(android), /\(push_not_delivered\)read its log with autonom logs tail$/, "an unknown reason keeps the server hint");
    await send(android);
    assert.equal(status(android), "com.example.app is not installed on the device (app_not_installed)Install it first.");

    const ios = boot({ platform: "ios", reply: replies([
      ok({ verified: false, verification: "unavailable", warnings: [
        { code: "slim_push_off", error: "com.apple.apsd is switched off", hint: "Switch it back on with 'autonom simulator slim enable --value ids=com.apple.apsd'." },
        { code: "push_payload_large", error: "the APNs payload is 4200 bytes" }] }),
      refused(502, "backend_failed", "simctl push failed: Notification has no user visible content", "Add a title or a body."),
    ]) });
    await openSimulate(ios);
    await send(ios);
    assert.equal(status(ios), "Push sent (the device cannot confirm it).The push service is switched off on this Simulator (simulator slim): this push still arrives, but the app gets no device token. " +
      "Switch it back on with 'autonom simulator slim enable --value ids=com.apple.apsd'. The payload is larger than 4 KB: the Simulator may take it, a real APNs send would not.");
    await send(ios);
    assert.equal(status(ios), "simctl push failed: Notification has no user visible content (backend_failed)Add a title or a body.");
  });

  test("the text is at most 4 KB, counted as it is sent", async () => {
    const page = boot({ platform: "android" });
    await openSimulate(page);
    type(page, "tools-push-body", "é".repeat(2100));
    await send(page);
    assert.equal(page.ops("simulate").length, 0);
    assert.match(status(page), /The message is larger than 4 KB \(\d+ bytes, at most 4096\)/);
    assert.equal(page.$("tools-push-body").getAttribute("aria-invalid"), "true");
    type(page, "tools-push-body", "é".repeat(2000));
    await send(page);
    assert.equal(page.ops("simulate").length, 1);
  });

  test("the form, the delivery and the open block are remembered per platform; the app id is not", async () => {
    const saved = memory();
    const page = boot({ platform: "android", storage: saved });
    await openSimulate(page);
    assert.equal(page.$("tools-push-details").open, false);
    page.$("tools-push-details").open = true;
    fire(page.$("tools-push-details"), "toggle");
    type(page, "tools-push-app", "com.private.app");
    type(page, "tools-push-title", "Order shipped");
    click(page.$("tools-push-data-add"));
    rows(page)[0].children[0].value = "order_id"; fire(rows(page)[0].children[0], "input");
    rows(page)[0].children[1].value = "42"; fire(rows(page)[0].children[1], "input");
    choose(page, "tools-push-delivery", "shade");
    const stored = saved.getItem("autonom.canvas.push.v1:android");
    assert.ok(stored);
    assert.equal(stored.includes("com.private.app"), false, "the app id is never stored");
    assert.equal(saved.getItem("autonom.canvas.push.v1:ios"), null);

    const again = boot({ platform: "android", storage: saved });
    assert.equal(again.$("tools-push-title").value, "Order shipped");
    assert.equal(again.$("tools-push-app").value, "");
    assert.equal(rows(again).length, 1);
    assert.equal(rows(again)[0].children[0].value, "order_id");
    assert.equal(again.$("tools-push-delivery").value, "shade");
    assert.equal(again.$("tools-push-stopped-field").hidden, true);
    assert.equal(again.$("tools-push-details").open, true);
    assert.equal(again.$("tools-push-summary").textContent, "Order shipped — Hello from the Canvas · 1 data field");

    const ios = boot({ platform: "ios", storage: saved });
    assert.equal(ios.$("tools-push-title").value, "Autonom", "each platform keeps its own");

    for (const broken of ["{not json", "[]", JSON.stringify({ v: 1, form: { title: 5 } }), JSON.stringify({ v: 2, form: {} }),
      JSON.stringify({ v: 1, form: { title: "x", body: "", subtitle: "", badge: "", sound: "", silent: false, json: false, json_text: "", rows: [["a"]] }, delivery: "sky", open: "yes" })]) {
      const store = memory();
      store.setItem("autonom.canvas.push.v1:android", broken);
      const page2 = boot({ platform: "android", storage: store });
      assert.equal(page2.$("tools-push-title").value, "Autonom", broken);
      assert.equal(page2.$("tools-push-body").value, "Hello from the Canvas", broken);
      assert.equal(rows(page2).length, 0, broken);
      assert.equal(page2.$("tools-push-delivery").value, "app", broken);
      assert.equal(page2.$("tools-push-details").open, false, broken);
    }
    const blocked = boot({ platform: "android", storage: { getItem() { throw Error("blocked"); }, setItem() { throw Error("blocked"); } },
      reply: ({ op }) => op === "simulate" ? ok({ verified: true }) : null });
    await openSimulate(blocked);
    type(blocked, "tools-push-title", "Still works");
    await send(blocked);
    assert.equal(sent(blocked).message.title, "Still works");
  });

  test("Preview calls the read-only push.compose, never the leased simulate op, and works while device changes are off", async () => {
    const composed = { message: { schema: "autonom.push/v1", title: "Autonom", body: "Hello from the Canvas" }, message_id: "autonom-1-abc",
      ios: { payload: { aps: { alert: { title: "Autonom", body: "Hello from the Canvas" } }, "gcm.message_id": "autonom-1-abc" }, bytes: 97, over_limit: false },
      android: { extras: { "gcm.n.e": "1", "gcm.notification.title": "Autonom", "google.message_id": "autonom-1-abc" }, kind: "notification" },
      notes: ["ios: channel is not used (Android only)"], warnings: [] };
    const ios = boot({ platform: "ios", canSend: () => false, reply: ({ op }) => op === "push.compose" ? ok({ ...composed, android: undefined }) : null });
    await openSimulate(ios);
    assert.equal(sendButton(ios).disabled, true, "Send follows the control rule");
    assert.equal(ios.$("tools-push-preview-run").disabled, false, "Preview changes nothing on the device");
    click(ios.$("tools-push-preview-run"));
    await flush();
    assert.deepEqual(ios.ops("push.compose").map((call) => call.body.payload), [{ message: { title: "Autonom", body: "Hello from the Canvas" }, platform: "ios" }]);
    assert.equal(ios.ops("simulate").length, 0);
    assert.equal(ios.$("tools-push-preview").hidden, false);
    assert.equal(ios.$("tools-push-preview-head").textContent, "The Simulator gets this APNs payload (97 bytes):");
    assert.equal(ios.$("tools-push-preview-body").textContent, JSON.stringify(composed.ios.payload, null, 2));
    assert.equal(ios.$("tools-push-preview-notes").textContent, "channel is not used (Android only)");
    type(ios, "tools-push-title", "Changed");
    assert.equal(ios.$("tools-push-preview").hidden, true, "a changed form hides the old preview");

    let release;
    const android = boot({ platform: "android", reply: ({ op }) => op === "push.compose" ? new Promise((resolve) => { release = () => resolve(ok(composed)); }) : null });
    await openSimulate(android);
    choose(android, "tools-push-delivery", "shade");
    click(android.$("tools-push-preview-run"));
    await flush();
    assert.equal(android.$("tools-push-preview-run").getAttribute("aria-busy"), "true");
    release();
    await flush();
    assert.equal(android.$("tools-push-preview-run").getAttribute("aria-busy"), null);
    assert.deepEqual(android.ops("push.compose")[0].body.payload.platform, "android");
    assert.equal(android.$("tools-push-preview-head").textContent, "The app gets these FCM extras (a notification message):");
    assert.equal(android.$("tools-push-preview-body").textContent, "gcm.n.e = 1\ngcm.notification.title = Autonom\ngoogle.message_id = autonom-1-abc");
    assert.match(android.$("tools-push-preview-notes").textContent, /Notification shade only” the shade shows the title and body/);
    assert.equal(android.ops("simulate").length, 0);

    // A reply for a form changed while it was on its way is dropped.
    const late = boot({ platform: "android", reply: ({ op }) => op === "push.compose" ? new Promise((resolve) => { release = () => resolve(ok(composed)); }) : null });
    await openSimulate(late);
    click(late.$("tools-push-preview-run"));
    await flush();
    type(late, "tools-push-title", "Edited meanwhile");
    release();
    await flush();
    assert.equal(late.$("tools-push-preview").hidden, true);

    // A message the page refuses is never previewed.
    type(late, "tools-push-badge", "1.5");
    click(late.$("tools-push-preview-run"));
    await flush();
    assert.equal(late.ops("push.compose").length, 1);
    assert.match(status(late), /Badge must be a whole number/);
  });

  test("Reset brings back the default message and keeps the delivery choice", async () => {
    const saved = memory();
    const page = boot({ platform: "android", storage: saved });
    await openSimulate(page);
    type(page, "tools-push-title", "Other");
    check(page, "tools-push-silent", true);
    click(page.$("tools-push-data-add"));
    choose(page, "tools-push-delivery", "shade");
    check(page, "tools-push-json-mode", true);
    click(page.$("tools-push-reset"));
    assert.equal(page.$("tools-push-json-mode").checked, false);
    assert.equal(page.$("tools-push-fields").hidden, false);
    assert.equal(page.$("tools-push-title").value, "Autonom");
    assert.equal(page.$("tools-push-title").disabled, false);
    assert.equal(page.$("tools-push-body").value, "Hello from the Canvas");
    assert.equal(page.$("tools-push-silent").checked, false);
    assert.equal(rows(page).length, 0);
    assert.equal(page.$("tools-push-delivery").value, "shade");
    assert.equal(page.$("tools-push-summary").textContent, "Autonom — Hello from the Canvas");
    assert.equal(JSON.parse(saved.getItem("autonom.canvas.push.v1:android")).form.title, "Autonom");
  });

  // The open form is taller than the drawer: a second Send sits in its footer, and its result
  // shows under the footer, where it was pressed.
  const footerSend = (page) => page.$("tools-push-send");
  const footerStatus = (page) => page.$("tools-push-status");

  test("the footer Send sends what the row's Send sends and shows the result under the footer, errors and hints too", async () => {
    const page = boot({ platform: "android", reply: replies([
      ok({ delivery: "app", verified: true, verification: "read_back" }),
      ok({ delivery: "app", verified: true, verification: "read_back", warnings: [{ code: "push_payload_large", error: "x" }] }),
      { status: 409, body: { ok: false, error: "the push was not delivered", error_code: "push_not_delivered", hint: "launch it once", reason: "not_received", capability: "simulator.push" } },
      { status: 504, body: { ok: false, error: "no answer", error_code: "timeout" } },
      ok({ delivery: "app", verified: true, verification: "read_back" }),
      ok({ delivery: "app", verified: true, verification: "read_back" }),
    ]) });
    await openSimulate(page);
    type(page, "tools-push-title", "Order shipped");
    await send(page);
    const fromRow = sent(page);
    assert.equal(footerStatus(page).hidden, true, "the row's Send writes the panel line only");

    click(footerSend(page));
    await flush();
    assert.equal(page.ops("simulate").length, 2);
    assert.deepEqual(page.ops("simulate")[1].body.payload, { control: "push", action: "send", values: fromRow });
    assert.equal(footerStatus(page).getAttribute("role"), "status");
    assert.equal(footerStatus(page).hidden, false);
    assert.equal(footerStatus(page).getAttribute("data-kind"), "ok");
    assert.equal(footerStatus(page).textContent, "Push delivered. It is in the notification shade." +
      "The message is larger than 4 KB: the emulator takes it, a real FCM send would not.");
    assert.equal(footerStatus(page).textContent, status(page), "the same text as the panel line");

    click(footerSend(page));
    await flush();
    assert.equal(footerStatus(page).getAttribute("data-kind"), "error");
    assert.equal(footerStatus(page).textContent, "the push was not delivered (push_not_delivered)" +
      "The app is stopped or was never started. Open the app once, or tick “Reach a stopped app”.");
    assert.equal(footerStatus(page).textContent, status(page));

    click(footerSend(page));
    await flush();
    assert.match(footerStatus(page).textContent, /^No answer within 60 s, so the outcome is unknown/);
    assert.equal(footerStatus(page).textContent, status(page));

    type(page, "tools-push-body", "Edited");
    assert.equal(footerStatus(page).hidden, true, "editing the message clears the footer line");
    assert.equal(footerStatus(page).textContent, "");
    assert.match(status(page), /No answer within 60 s/, "the panel line stays");

    click(footerSend(page));
    await flush();
    assert.equal(footerStatus(page).hidden, false);
    await send(page);
    assert.equal(footerStatus(page).hidden, true, "a Send from the row leaves no older line under the footer");
    assert.equal(status(page), "Push delivered. It is in the notification shade.");
  });

  test("a refusal in the page is shown under the footer too, and Reset clears it", async () => {
    const page = boot({ platform: "android" });
    await openSimulate(page);
    page.$("tools-app-id").value = "";
    click(footerSend(page));
    await flush();
    assert.equal(page.ops("simulate").length, 0);
    assert.equal(footerStatus(page).getAttribute("data-kind"), "error");
    assert.match(footerStatus(page).textContent, /^Enter a package here or on the App tab\. \(invalid_value\)$/);
    assert.equal(page.$("tools-push-app").getAttribute("aria-invalid"), "true");
    click(page.$("tools-push-reset"));
    assert.equal(footerStatus(page).hidden, true);
  });

  test("both Sends are busy together while a push is on its way, and both follow the control rule", async () => {
    let release;
    const page = boot({ platform: "ios", reply: ({ op }) => op === "simulate" ? new Promise((resolve) => { release = () => resolve(ok({ verified: false, verification: "unavailable" })); }) : null });
    await openSimulate(page);
    click(footerSend(page));
    await flush();
    for (const button of [sendButton(page), footerSend(page)]) {
      assert.equal(button.disabled, true);
      assert.equal(button.getAttribute("aria-busy"), "true");
    }
    click(sendButton(page));
    click(footerSend(page));
    await flush();
    assert.equal(page.ops("simulate").length, 1, "no second push while one is on its way");
    release();
    await flush();
    for (const button of [sendButton(page), footerSend(page)]) {
      assert.equal(button.disabled, false);
      assert.equal(button.getAttribute("aria-busy"), null);
    }
    assert.equal(footerStatus(page).textContent, "Push sent (the device cannot confirm it).");

    const locked = boot({ platform: "ios", canSend: () => false });
    await openSimulate(locked);
    assert.equal(sendButton(locked).disabled, true);
    assert.equal(footerSend(locked).disabled, true);
    assert.equal(locked.$("tools-push-preview-run").disabled, false, "Preview changes nothing on the device");
  });
});
