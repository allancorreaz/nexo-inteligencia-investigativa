// Uso: (npm run build && npx vite preview --port 5173) e depois: node tests/consent.e2e.cjs
const { chromium } = require("playwright");
const assert = require("assert");
(async () => {
  const browser = await chromium.launch();
  const page = await browser.newPage();
  const hosts = new Set();
  page.on("request", (r) => hosts.add(new URL(r.url()).host));
  await page.goto("http://localhost:5173/");
  await page.waitForSelector('[role=dialog][aria-label="Preferências de cookies"]');
  const external = [...hosts].filter((h) => h !== "localhost:5173");
  assert.deepStrictEqual(external, [], "requisição externa antes do aceite: " + external);
  assert.strictEqual(await page.evaluate(() => localStorage.getItem("nexo_cookie_prefs")), null);
  const btns = await page.locator('[aria-label="Preferências de cookies"] button').allTextContents();
  assert.deepStrictEqual(btns, ["Recusar não essenciais", "Aceitar não essenciais"]);
  assert.strictEqual(await page.evaluate(() => document.cookie), "");
  await page.click("text=Recusar não essenciais");
  const prefs = JSON.parse(await page.evaluate(() => localStorage.getItem("nexo_cookie_prefs")));
  assert.strictEqual(prefs.nonEssential, false);
  await page.click("footer >> text=Preferências de cookies");
  await page.waitForSelector('[aria-label="Preferências de cookies"]');
  await page.click("text=Aceitar não essenciais");
  assert.strictEqual(JSON.parse(await page.evaluate(() => localStorage.getItem("nexo_cookie_prefs"))).nonEssential, true);
  for (const h of ["#/privacidade", "#/cookies", "#/termos"]) {
    await page.goto("http://localhost:5173/" + h); await page.reload();
    await page.waitForSelector("text=RASCUNHO");
  }
  await page.goto("http://localhost:5173/"); await page.click("header >> text=Entrar");
  const box = page.locator('form input[type=checkbox]');
  assert.strictEqual(await box.isChecked(), false);
  await page.fill('input[placeholder="Usuário"]', "x"); await page.fill('input[placeholder="Senha"]', "x");
  await page.click("text=Entrar para ver os dados reais >> nth=-1");
  await page.waitForSelector("text=Marque a leitura");
  console.log("OK consentimento/terceiros; hosts:", [...hosts]);
  await browser.close();
})().catch((e) => { console.error("FALHOU:", e.message); process.exit(1); });
