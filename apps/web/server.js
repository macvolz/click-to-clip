// Custom production server for Click to Clip.
//
// Why not plain `next start`?
// Node's http server imposes `requestTimeout` (default 5 minutes) on *sending
// the complete request*. A 2 GB video upload over a slow connection easily
// exceeds that, and the upload is aborted mid-transfer. Disabling it (0) is
// the only supported way with stock Next 14. Everything else — the /api
// rewrites, static files, production mode — is handled by the standard Next
// request handler, so no other behaviour changes.
const { createServer } = require("http");
const next = require("next");

// Default to production unless explicitly in dev, so `node server.js`
// (without `next start`) still serves the optimized .next build.
if (!process.env.NODE_ENV) process.env.NODE_ENV = "production";

const port = parseInt(process.env.PORT || "3000", 10);
const hostname = process.env.HOST || "0.0.0.0";
const dev = process.env.NODE_ENV === "development";

const app = next({ dev, hostname, port });
const handle = app.getRequestHandler();

app.prepare().then(() => {
  const server = createServer((req, res) => {
    handle(req, res);
  });

  // No total time limit for large upload bodies (requestTimeout=0 disables).
  server.requestTimeout = 0;
  // Request headers must still arrive in a bounded time (Node default 60s,
  // set slightly above keepAlive to avoid races).
  server.headersTimeout = 65000;
  server.keepAliveTimeout = 61000;

  server.listen(port, hostname, () => {
    console.log(
      `> Click to Clip web ready on http://${hostname}:${port} (${dev ? "dev" : "production"})`,
    );
  });
});
