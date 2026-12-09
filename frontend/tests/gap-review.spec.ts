import {test,expect} from "@playwright/test";
import {execFileSync} from "node:child_process";
import {mkdtempSync,readFileSync,rmSync} from "node:fs";
import {tmpdir} from "node:os";
import {join} from "node:path";
test("existing GAP review reconstructs source linework without mutating the concept draft",async({page})=>{
 await page.goto("/studio/");
 await expect(page.getByRole("heading",{name:"network-concept-24",exact:true})).toBeVisible();
 const dir=mkdtempSync(join(tmpdir(),"gap-review-")),file=join(dir,"gap.dxf");
 try{
 execFileSync("python",["-c",`import ezdxf,sys
d=ezdxf.new("R2010");d.units=4;m=d.modelspace()
p=[(0,0),(4000,0),(4000,3000),(0,3000),(0,0)]
for a,b in zip(p,p[1:]):m.add_line(a,b,dxfattribs={"layer":"WALL"})
m.add_text("CABIN",dxfattribs={"insert":(1000,1000)})
m.add_text("1-DECK",dxfattribs={"insert":(4500,0)})
m.add_text("1-DECK",dxfattribs={"insert":(4500,5000)})
m.add_line((5000,5000,1e-8),(6000,5000,1e-8),dxfattribs={"layer":"OTHER"})
d.saveas(sys.argv[1])`,file]);
 await page.getByRole("button",{name:"Existing GAP",exact:true}).click();
 const region=page.getByRole("region",{name:"Existing GAP review"});
 await region.getByLabel("GAP drawing").setInputFiles({name:"gap.dxf",mimeType:"application/octet-stream",buffer:readFileSync(file)});
 await expect(region.getByText(/1 face candidates/)).toBeVisible({timeout:90000});
 const canvas=region.getByLabel("GAP source preview");
 await expect(canvas).toBeVisible();
 const viewport=region.locator(".cad-viewport");
 await expect.poll(async()=>Number(await viewport.getAttribute("data-camera-scale"))).not.toBe(1);
 await canvas.scrollIntoViewIfNeeded();
 const box=(await canvas.boundingBox())!;
 await page.mouse.move(box.x+box.width/2,box.y+Math.min(box.height/2,200));
 const before=await page.evaluate(()=>window.scrollY),s=Number(await viewport.getAttribute("data-camera-scale"));
 await page.mouse.wheel(0,-300);
 await expect.poll(async()=>Number(await viewport.getAttribute("data-camera-scale"))).toBeGreaterThan(s);
 expect(await page.evaluate(()=>window.scrollY)).toBe(before);
 const z=region.getByLabel("Review elevation");
 await expect(z.locator("option")).toHaveCount(2);
 await expect(z.locator("option").nth(1)).toHaveText("Model plane (≈ 0)");
 const titles=region.getByLabel("Deck title hypothesis");
 await expect(titles.locator("option")).toHaveCount(3);
 await titles.selectOption({index:1});
 await expect(z).toHaveValue("");
 await expect(region.getByRole("group",{name:"Review candidates"}).getByRole("button")).toHaveCount(1);
 await region.getByRole("button",{name:"Fit all",exact:true}).click();
 await region.getByRole("button",{name:"Fit content",exact:true}).click();
 await region.getByRole("button",{name:"GAP zoom in"}).click();
 await region.getByRole("button",{name:"Fit",exact:true}).click();
 // Explicit fit, then zoom; selecting a face and growing inspector content
 // must preserve all three camera coordinates.
 await region.getByRole("button",{name:"Fit all",exact:true}).click();
 await region.getByRole("button",{name:"GAP zoom in"}).click();
 const camera=()=>viewport.evaluate(el=>[el.getAttribute("data-camera-x"),el.getAttribute("data-camera-y"),el.getAttribute("data-camera-scale")]);
 const locked=await camera();
 await region.getByRole("group",{name:"Review candidates"}).getByRole("button").first().click();
 await expect(region.getByLabel("Selected face details")).toBeVisible();
 expect(await camera()).toEqual(locked);
 await region.getByLabel("Candidate role").selectOption("room candidate");
 await region.getByLabel("Candidate name").fill("Cabin A");
 await region.getByLabel("Deck / review scope").fill("Deck 1");
 expect(await camera()).toEqual(locked);
 await region.getByRole("button",{name:"Clear selection",exact:true}).click();
 await region.getByRole("button",{name:"Select",exact:true}).click();
 await canvas.scrollIntoViewIfNeeded();
 const projected=await viewport.evaluate(el=>{
   const c=el.querySelector("canvas")!.getBoundingClientRect();
   const x=Number(el.getAttribute("data-camera-x")),y=Number(el.getAttribute("data-camera-y")),s=Number(el.getAttribute("data-camera-scale"));
   return {x:c.x+c.width/2+(2000-x)*s,y:c.y+c.height/2+(y-1500)*s};
 });
 await page.mouse.click(projected.x,projected.y);
 await expect(region.getByLabel("Selected face details")).toBeVisible();
 expect(await camera()).toEqual(locked);
 const rulePanel=region.getByRole("region",{name:"Vessel profile and engineering rules"});
 await rulePanel.getByLabel("Vessel name").fill("QA vessel");
 await rulePanel.getByLabel("Rule limit").fill("13");
 await rulePanel.getByLabel("Rule source / document").fill("Owner QA");
 await rulePanel.getByLabel("Rule edition / revision").fill("1");
 await rulePanel.getByLabel("Rule clause / requirement ID").fill("A1");
 await rulePanel.getByLabel("Rule owner / responsible reviewer").fill("QA reviewer");
 await rulePanel.getByLabel("Rule applicability").selectOption("applicable_declared");
 await rulePanel.getByLabel("Applicability basis").fill("QA fixture only");
 await rulePanel.getByRole("button",{name:"Add draft rule"}).click();
 await rulePanel.getByRole("button",{name:"Evaluate conditional checks"}).click();
 await expect(rulePanel.getByText(/CONDITIONAL_NOT_MET/)).toBeVisible();
 await page.setViewportSize({width:1200,height:850});
 await expect.poll(camera).toEqual(locked);
 await expect(region.getByText("1 annotated candidates. Faces are not verified rooms.")).toBeVisible();
 const download=page.waitForEvent("download");
 await region.getByRole("button",{name:"Download GAP review evidence"}).click();
 const d=await download;const evidence=JSON.parse(readFileSync((await d.path())!,"utf8"));
 expect(evidence.optimization_eligible).toBe(false);expect(evidence.annotations[0].name).toBe("Cabin A");
 expect(evidence.review_region_native).toBeNull();
 expect(evidence.vessel_profile.vessel).toBe("QA vessel");
 expect(evidence.declared_rules[0].limit).toBe(13);
 expect(evidence.deck_title_hypothesis.title).toBe("1-DECK");
 await page.getByRole("button",{name:"Concept design",exact:true}).click();
 await expect(page.getByRole("heading",{name:"network-concept-24",exact:true})).toBeVisible();
 }finally{rmSync(dir,{recursive:true,force:true})}
});
