"""Regression checks for browser extension tab ownership and Spotify controls."""

import shutil
import subprocess
from pathlib import Path

import pytest


def test_extension_ownership_and_non_latin_labels() -> None:
    node = shutil.which("node")
    if not node:
        pytest.skip("Node.js is not installed")
    source = Path(__file__).resolve().parents[1] / "browser_extension" / "background.js"
    script = r"""
const assert = require("node:assert/strict");
const vm = require("node:vm");
const fs = require("node:fs");
let stack = [10], removed = [], acks = [], label = "", clicks = 0, failRemove = false;
let failGet = false, tabs = [];
const button = {getAttribute: () => label, click: () => clicks++};
const api = {
  storage: {
    session: {get: async () => ({handMprisOpenedTabStack: stack}),
              set: async value => {stack = value.handMprisOpenedTabStack}},
    local: {get: async () => ({handMprisInstanceId: "chrome"}), set: async () => {}}
  },
  tabs: {
    onRemoved: {addListener: () => {}},
    get: async () => {if (failGet) throw Error("lookup failed"); return {}},
    remove: async id => {if (failRemove) throw Error("denied"); removed.push(id)},
    query: async () => tabs
  },
  runtime: {onStartup: {addListener: () => {}}, onInstalled: {addListener: () => {}}}
};
const context = {chrome: api, navigator: {userAgent: "Chrome"}, crypto: {},
  document: {querySelector: selector => selector.includes("playpause") ? button : null},
  fetch: async (url, opts) => {
    if (url.endsWith("/ack")) {acks.push(JSON.parse(opts.body)); return {}}
    return new Promise(() => {});
  }};
vm.createContext(context);
vm.runInContext(fs.readFileSync(process.argv[1], "utf8"), context);
(async () => {
  await context.handleCommand({id: 1, action: "close", tabId: 99});
  assert.deepEqual(removed, []);
  assert.deepEqual(stack, [10]);
  failRemove = true;
  await context.handleCommand({id: 2, action: "close", tabId: 10});
  assert.equal(acks.at(-1).status, "error");
  assert.deepEqual(stack, [10]);
  failRemove = false;
  failGet = true; tabs = [{id: 10}];
  await context.handleCommand({id: 4, action: "close", tabId: 10});
  assert.equal(acks.at(-1).status, "error");
  assert.deepEqual(stack, [10]);
  tabs = [];
  await context.handleCommand({id: 5, action: "close", tabId: 10});
  assert.equal(acks.at(-1).status, "already_closed");
  assert.equal(stack.length, 0);
  stack = [10];
  failGet = false;
  await context.handleCommand({id: 3, action: "close", tabId: 10});
  assert.deepEqual(removed, [10]);
  assert.equal(acks.at(-1).status, "closed");
  for (const [value, action] of [["暂停", "play"], ["一時停止", "play"],
    ["пауза", "play"], ["再生", "pause"], ["播放", "pause"],
    ["воспроизвести", "pause"]]) {
    label = value; clicks = 0;
    assert.equal(context.executeSpotifyWebControl(action).ok, true);
    assert.equal(clicks, 0, value);
  }
})().catch(err => {console.error(err); process.exitCode = 1});
"""
    subprocess.run([node, "-e", script, str(source)], check=True, timeout=10)
