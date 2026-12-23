// node site/check.mjs _site (see harness.mjs)
import { readFileSync } from "node:fs";
import { check } from "./harness.mjs";

const out = process.argv[2] || "_site";
const { projects } = JSON.parse(readFileSync(`${out}/data/site.json`));

await check(out, async (page, name, assert) => {
  await page.waitForSelector("#specimen h4");
  for (const p of projects) {
    await page.locator(`#p-${p.id}`).click();
    assert.equal(await page.locator(".plate").count(), Object.keys(p.plates).length);
    assert.equal(await page.locator(".dots .ok").count(), Object.values(p.plates).reduce((n, r) => n + r.ok, 0));
    const [cid, plate] = Object.entries(p.plates).find(([, r]) => r.blockers.length);
    await page.locator(`.errs [data-c="${cid}"]`).first().click();
    assert.equal(await page.locator(".dots .lit").count(), plate.blockers[0].files);
    assert.match(await page.locator("#specimen").textContent(), /stops/);
  }
  await page.locator("#projects button").first().click();
  await page.locator(".errs button").first().click();
  await page.locator(".dots button").nth(5).click();
});
