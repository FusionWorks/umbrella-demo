#!/usr/bin/env node
// umbrella-api — a tiny web service (lab scratch repo, not real).
// Pure Node stdlib so it runs with no npm install.
"use strict";

const http = require("http");

const SERVICE = process.env.SERVICE_NAME || "umbrella-api";

function handler(req, res) {
  const url = new URL(req.url, "http://localhost");

  if (req.method === "GET" && url.pathname === "/health") {
    res.writeHead(200, { "Content-Type": "application/json" });
    res.end(JSON.stringify({ status: "ok", service: SERVICE }));
    return;
  }

  if (req.method === "GET" && url.pathname === "/version") {
    res.writeHead(200, { "Content-Type": "application/json" });
    res.end(JSON.stringify({ service: SERVICE, version: "1.0.0" }));
    return;
  }

  if (req.method === "GET" && url.pathname === "/sum") {
    const nums = (url.searchParams.get("n") || "")
      .split(",")
      .map(Number)
      .filter((x) => !Number.isNaN(x));
    const total = nums.reduce((a, b) => a + b, 0);
    res.writeHead(200, { "Content-Type": "application/json" });
    res.end(JSON.stringify({ input: nums, sum: total }));
    return;
  }

  res.writeHead(404, { "Content-Type": "application/json" });
  res.end(JSON.stringify({ error: "not found" }));
}

function createServer() {
  return http.createServer(handler);
}

if (require.main === module) {
  const port = process.env.PORT || 3000;
  createServer().listen(port, () => {
    console.log(`${SERVICE} listening on http://localhost:${port}`);
  });
}

module.exports = { createServer, handler };
