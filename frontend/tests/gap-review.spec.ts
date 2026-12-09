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

test("partition draft works from two CAD candidates, without changing source or concept",async({page})=>{
 await page.goto("/studio/");
 await expect(page.getByRole("heading",{name:"network-concept-24",exact:true})).toBeVisible();
 const dir=mkdtempSync(join(tmpdir(),"gap-partition-")),file=join(dir,"pair.dxf");
 try{
 execFileSync("python",["-c",`import ezdxf,sys
d=ezdxf.new("R2010");d.units=6;m=d.modelspace()
for name,x0,x1 in [("GALLEY",0,2),("MESS",2.125,5.125)]:
 p=[(x0,0),(x1,0),(x1,3),(x0,3),(x0,0)]
 for a,b in zip(p,p[1:]):m.add_line(a,b,dxfattribs={"layer":"WALL"})
 m.add_text(name,dxfattribs={"insert":((x0+x1)/2,1)})
d.saveas(sys.argv[1])`,file]);
 await page.getByRole("button",{name:"Existing GAP",exact:true}).click();
 const region=page.getByRole("region",{name:"Existing GAP review"});
 await region.getByLabel("GAP drawing").setInputFiles(file);
 await expect(region.getByText(/2 face candidates/)).toBeVisible({timeout:90000});
 const list=region.getByRole("group",{name:"Review candidates"});
 for(const name of ["GALLEY","MESS"]){
   await list.getByRole("button",{name:new RegExp(name)}).click();
   await region.getByLabel("Candidate role").selectOption("room candidate");
   await region.getByLabel("Candidate name").fill(name);
 }
 await region.getByRole("button",{name:"Fit all",exact:true}).click();
 await region.getByRole("button",{name:"Region",exact:true}).click();
 const canvas=region.getByLabel("GAP source preview");
 await canvas.scrollIntoViewIfNeeded();
 const vp=region.locator(".cad-viewport");
 const points=await vp.evaluate(el=>{
   const c=el.querySelector("canvas")!.getBoundingClientRect();
   const x=Number(el.getAttribute("data-camera-x")),y=Number(el.getAttribute("data-camera-y")),s=Number(el.getAttribute("data-camera-scale"));
   return [[-.08,3.08],[5.205,-.08]].map(([a,b])=>({x:c.x+c.width/2+(a-x)*s,y:c.y+c.height/2+(y-b)*s}));
 });
 await page.mouse.move(points[0].x,points[0].y);await page.mouse.down();await page.mouse.move(points[1].x,points[1].y,{steps:8});await page.mouse.up();
 await region.getByLabel("Deck / review scope").fill("QA plan");
 await region.getByLabel("Actual revision request (if available)").fill("QA fixture only");
 const rev=region.getByRole("region",{name:"Parametric partition revision"});
 await rev.getByLabel("Target room").selectOption({label:await rev.getByLabel("Target room").locator("option").filter({hasText:"GALLEY"}).innerText()});
 await rev.getByLabel("Donor room").selectOption({label:await rev.getByLabel("Donor room").locator("option").filter({hasText:"MESS"}).innerText()});
 for(const [label,value] of [["Scale evidence (two anchors / source)","QA only"],["Movable partition evidence / permission","QA only"],["Declared wall gap (m)","0.125"],["Maximum shift (m)","1"],["Target minimum area (m²)","7"],["Donor minimum area (m²)","7"],["Search increment (m)","0.25"]])await rev.getByLabel(label,{exact:true}).fill(value);
 await rev.getByRole("button",{name:"Search minimum shift"}).click();
 await expect(rev.getByText("CONDITIONAL_DRAFT",{exact:true})).toBeVisible();
 await expect(rev.getByText(/Shift: 0.500 m/)).toBeVisible();
 const downloaded=page.waitForEvent("download");await rev.getByRole("button",{name:"Download revision evidence"}).click();
 const ev=JSON.parse(readFileSync((await (await downloaded).path())!,"utf8"));
 expect(ev.engineering_approved).toBe(false);expect(ev.after[0].metrics.area_m2).toBe(7.5);
 expect(ev.overlay_roundtrip_passed).toBe(true);
 await rev.getByRole("button",{name:"Show draft on CAD"}).click();
 await rev.getByLabel("Target minimum area (m²)").fill("8");
 await expect(rev.getByText("CONDITIONAL_DRAFT",{exact:true})).toHaveCount(0);
 await page.getByRole("button",{name:"Concept design",exact:true}).click();
 await expect(page.getByRole("heading",{name:"network-concept-24",exact:true})).toBeVisible();
 }finally{rmSync(dir,{recursive:true,force:true})}
});

test("multi-room and source-line lock workflow on a small CAD regression fixture",async({page})=>{
 await page.goto("/studio/");
 await expect(page.getByRole("heading",{name:"network-concept-24",exact:true})).toBeVisible();
 const dir=mkdtempSync(join(tmpdir(),"gap-multi-")),file=join(dir,"multi.dxf");
 try{
 execFileSync("python",["-c",`import ezdxf,sys
d=ezdxf.new("R2010");d.units=6;m=d.modelspace()
for name,x0,x1 in [("GALLEY",0,4),("MESS",-3,-.125),("CABIN",4.125,7)]:
 p=[(x0,0),(x1,0),(x1,3),(x0,3),(x0,0)]
 for a,b in zip(p,p[1:]):m.add_line(a,b,dxfattribs={"layer":"WALL"})
 m.add_text(name,dxfattribs={"insert":((x0+x1)/2,1)})
m.add_line((4.4,1),(4.4,2),dxfattribs={"layer":"LOCK"})
d.saveas(sys.argv[1])`,file]);
 await page.getByRole("button",{name:"Existing GAP",exact:true}).click();
 const region=page.getByRole("region",{name:"Existing GAP review"});
 await region.getByLabel("GAP drawing").setInputFiles(file);
 await expect(region.getByText(/3 face candidates/)).toBeVisible({timeout:90000});
 const list=region.getByRole("group",{name:"Review candidates"});
 for(const name of ["GALLEY","MESS","CABIN"]){
   await list.getByRole("button",{name:new RegExp(name)}).click();
   await region.getByLabel("Candidate role").selectOption("room candidate");
   await region.getByLabel("Candidate name").fill(name);
 }
 await region.getByRole("button",{name:"Fit all",exact:true}).click();
 await region.getByRole("button",{name:"Region",exact:true}).click();
 const canvas=region.getByLabel("GAP source preview");
 await canvas.scrollIntoViewIfNeeded();
 const vp=region.locator(".cad-viewport");
 const pts=await vp.evaluate(el=>{
   const c=el.querySelector("canvas")!.getBoundingClientRect();
   const x=Number(el.getAttribute("data-camera-x")),y=Number(el.getAttribute("data-camera-y")),s=Number(el.getAttribute("data-camera-scale"));
   return [[-3.08,3.08],[7.08,-.08]].map(([a,b])=>({x:c.x+c.width/2+(a-x)*s,y:c.y+c.height/2+(y-b)*s}));
 });
 await page.mouse.move(pts[0].x,pts[0].y);await page.mouse.down();await page.mouse.move(pts[1].x,pts[1].y,{steps:8});await page.mouse.up();
 await region.getByLabel("Deck / review scope").fill("QA plan");
 await region.getByLabel("Actual revision request (if available)").fill("QA only");
 const locks=region.getByRole("region",{name:"Source geometry protection"});
 await locks.getByLabel("Find source line (layer / handle)").fill("LOCK");
 await locks.getByLabel("Source line",{exact:true}).selectOption({index:1});
 await locks.getByLabel("Declared clearance (m)").fill("0.05");
 await locks.getByLabel("Protection evidence / source").fill("QA only");
 await locks.getByRole("button",{name:"Add source lock"}).click();
 const multi=region.getByRole("region",{name:"Multi-room conditional optimization"});
 for(const [label,name] of [["Multi-room target","GALLEY"],["Donor 1 room","MESS"],["Donor 2 room","CABIN"]]){
   const input=multi.getByLabel(label,{exact:true});
   await input.selectOption({label:await input.locator("option").filter({hasText:name}).innerText()});
 }
 await multi.getByLabel("Multi-room minimum target area (m²)").fill("15");
 await multi.getByLabel("Multi-room scale evidence").fill("QA only");
 for(const i of [1,2])for(const [label,value] of [["Wall gap (m)","0.125"],["Maximum shift (m)","1"],["Grid step (m)","0.25"],["Minimum area (m²)","5"],["Mobility evidence","QA only"]])await multi.getByLabel("Donor "+i+" "+label,{exact:true}).fill(value);
 await multi.getByRole("button",{name:"Search multi-room alternatives"}).click();
 await expect(multi.getByRole("heading",{name:"CONDITIONAL_DRAFTS"})).toBeVisible();
 await expect(multi.getByText(/total 1.000 m · max 1.000 m/)).toBeVisible();
 const dl=page.waitForEvent("download");
 await multi.getByRole("button",{name:"Download multi-room evidence"}).click();
 const ev=JSON.parse(readFileSync((await (await dl).path())!,"utf8"));
 expect(ev.alternatives[0].shifts_m).toEqual([1,0]);expect(ev.engineering_approved).toBe(false);
 expect(ev.alternatives[0].overlay_roundtrip_passed).toBe(true);
 await multi.getByRole("button",{name:"Show alternative 1 on CAD"}).click();
 await multi.getByLabel("Multi-room minimum target area (m²)").fill("16");
 await expect(multi.getByRole("heading",{name:"CONDITIONAL_DRAFTS"})).toHaveCount(0);
 }finally{rmSync(dir,{recursive:true,force:true})}
});
