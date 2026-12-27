const http = require("node:http");
const assert = require("node:assert/strict");
const smoke = require("./smoke.cjs");

const server = http.createServer((req, res) => {
  res.setHeader("Content-Type", "text/html; charset=utf-8");
  if (req.url === "/missing") res.writeHead(404);
  res.end(req.url === "/error" ? "<main>Books</main><script>throw Error('broken')</script>" :
    "<main>Books</main><script>document.querySelector('main').textContent='Shelf'</script>");
});
server.listen(0, "127.0.0.1", async () => {
  const url = "http://127.0.0.1:" + server.address().port;
  const check = (path, text) => smoke(url + path, text, process.argv[2]);
  try {
    await check("/", "Shelf");
    await assert.rejects(check("/missing"), /HTTP 404/);
    await assert.rejects(check("/error"), /broken/);
  } finally {
    server.close();
  }
});
