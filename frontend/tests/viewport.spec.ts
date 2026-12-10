import {test,expect} from "@playwright/test";
test("canvas wheel zoom does not scroll the document; outside scroll still works",async({page})=>{
  await page.goto("/studio/");
  await expect(page.getByRole("heading",{name:"network-concept-24",exact:true})).toBeVisible();
  const canvas=page.locator('svg[aria-label="Metric deck editor"]');
  await canvas.scrollIntoViewIfNeeded();
  await canvas.hover({position:{x:180,y:150}});
  const width=()=>canvas.evaluate(el=>Number(el.getAttribute("viewBox")!.split(" ")[2]));
  const scroll=()=>page.evaluate(()=>window.scrollY);
  const start=await width(),y=await scroll();
  await page.mouse.wheel(0,240);
  await expect.poll(width).toBeGreaterThan(start);
  await page.waitForTimeout(200);
  expect(await scroll()).toBe(y);
  const expanded=await width();
  await page.mouse.wheel(0,-240);
  await expect.poll(width).toBeLessThan(expanded);
  await page.waitForTimeout(200);
  expect(await scroll()).toBe(y);
  // Pointer outside drawing: the document remains normally scrollable.
  await page.mouse.move(8,Math.min(500,page.viewportSize()!.height-10));
  await page.mouse.wheel(0,450);
  await expect.poll(scroll).toBeGreaterThan(y);
  expect(await width()).toBeLessThan(expanded);
});
