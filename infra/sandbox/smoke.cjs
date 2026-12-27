const { chromium } = require("playwright");

async function smoke(url, expected, executablePath) {
  const browser = await chromium.launch({ executablePath });
  try {
    const page = await browser.newPage();
    const errors = [];
    page.on("pageerror", (e) => errors.push(e.message));
    const response = await page.goto(url, { timeout: 20000 });
    if (!response?.ok()) throw Error("HTTP " + response?.status());
    if (expected) await page.getByText(expected, { exact: true }).first().waitFor({ timeout: 5000 });
    if (!(await page.locator("body").innerText()).trim()) throw Error("empty page");
    if (errors.length) throw Error(errors.join("\n"));
    console.log("Browser smoke passed");
  } finally {
    await browser.close();
  }
}

module.exports = smoke;
if (require.main === module)
  smoke("http://127.0.0.1:3000/", process.argv[2]).catch((e) => {
    console.error(e.message);
    process.exitCode = 1;
  });
