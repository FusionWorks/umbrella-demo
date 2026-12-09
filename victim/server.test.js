// Tests for umbrella-api. Run with: npm test  (node --test)
"use strict";

const test = require("node:test");
const assert = require("node:assert");
const { createServer } = require("./server");

function listen(server) {
  return new Promise((resolve) => {
    server.listen(0, () => resolve(server.address().port));
  });
}

async function get(port, path) {
  const res = await fetch(`http://127.0.0.1:${port}${path}`);
  const body = await res.json();
  return { status: res.status, body };
}

test("GET /health returns ok", async () => {
  const server = createServer();
  const port = await listen(server);
  try {
    const { status, body } = await get(port, "/health");
    assert.strictEqual(status, 200);
    assert.strictEqual(body.status, "ok");
  } finally {
    server.close();
  }
});

test("GET /version reports the service version", async () => {
  const server = createServer();
  const port = await listen(server);
  try {
    const { status, body } = await get(port, "/version");
    assert.strictEqual(status, 200);
    assert.strictEqual(body.version, "1.0.0");
  } finally {
    server.close();
  }
});

test("GET /sum adds the query numbers", async () => {
  const server = createServer();
  const port = await listen(server);
  try {
    const { status, body } = await get(port, "/sum?n=2,3,5");
    assert.strictEqual(status, 200);
    assert.strictEqual(body.sum, 10);
  } finally {
    server.close();
  }
});
