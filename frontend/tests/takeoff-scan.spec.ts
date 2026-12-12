import {test,expect,type Locator,type Page} from "@playwright/test";
import {execFileSync} from "node:child_process";
import {mkdtempSync,readFileSync,rmSync} from "node:fs";
import {tmpdir} from "node:os";
import {join} from "node:path";

// The deck of takeoff.spec.ts printed at 1:100 and scanned at 127 dpi (one
// pixel is 20 mm), as tests/test_raster_review.py draws it: 3 px walls, a
// dashed joiner bulkhead, a free-standing bed and table, room names as ink.
const SCAN=`import sys;sys.path[:0]=["tests","."]
from test_raster_review import make_scan
open(sys.argv[1],"wb").write(make_scan())`;
const ROOMS:[string,number,number,number,number][]=[["C1",0,0,4000,3500],["C2",4000,0,8500,3500],["C3",8500,0,12000,3500],["C4",0,4600,5000,8000],["C5",5000,4600,9000,8000],["C6",9000,4600,12000,8000]];
const OUTLINE:[number,number][]=[[0,0],[20000,0],[24000,4000],[20000,8000],[0,8000]];
// Drawing millimetres to native scan units (working pixels, y up).
const px=(x:number,y:number):[number,number]=>[50+x/20,50+y/20];

async function at(region:Locator,q:[number,number]):Promise<[number,number]>{
 const canvas=region.getByLabel("GAP source preview");await canvas.scrollIntoViewIfNeeded();
 const [x,y,s]=await region.locator(".cad-viewport").evaluate(el=>["data-camera-x","data-camera-y","data-camera-scale"].map(k=>Number(el.getAttribute(k))));
 const b=(await canvas.boundingBox())!;
 return [b.x+b.width/2+(q[0]-x)*s,b.y+b.height/2+(y-q[1])*s];
}
async function click(page:Page,region:Locator,q:[number,number]){const [x,y]=await at(region,q);await page.mouse.click(x,y)}
async function drag(page:Page,region:Locator,a:[number,number],b:[number,number]){
 const p=await at(region,a),q=await at(region,b);
 await page.mouse.move(...p);await page.mouse.down();await page.mouse.move(q[0],q[1],{steps:6});await page.mouse.up();
}

test("a scanned deck is traced by click, snapped box and polygon into a validated concept project",async({page})=>{
 await page.goto("/studio/");
 await expect(page.getByRole("heading",{name:"network-concept-24",exact:true})).toBeVisible();
 const dir=mkdtempSync(join(tmpdir(),"scan-")),file=join(dir,"deck.png");
 try{
 execFileSync("python",["-c",SCAN,file],{cwd:".."});
 await page.getByRole("button",{name:"Existing GAP",exact:true}).click();
 const region=page.getByRole("region",{name:"Existing GAP review"});
 await region.getByLabel("GAP drawing").setInputFiles({name:"deck.png",mimeType:"image/png",buffer:readFileSync(file)});
 await expect(region.getByText(/Scanned sheet · 1300×500 px at 127 dpi/)).toBeVisible({timeout:90000});
 await expect(region.getByText("SOURCE SCAN / WORKING PIXELS")).toBeVisible();
 const bar=region.getByRole("group",{name:"Deck takeoff tools"}),panel=region.getByRole("region",{name:"Deck takeoff"});
 await expect(bar.getByRole("button",{name:"Room box",exact:true})).toBeDisabled();
 // The printed scale sets metres per working pixel: 0.2 mm on paper x 100.
 await region.getByLabel("Drawing scale").selectOption("100");
 await expect(region.getByLabel("Review metres per drawing unit")).toHaveValue("0.02");
 const proposal=bar.getByLabel("Room proposal");

 // Click detection, through the bed and past the dashed bulkhead.
 await bar.getByRole("button",{name:"Room",exact:true}).click();
 for(const [id,x0,,x1] of ROOMS.filter(r=>["C1","C2","C4","C5"].includes(r[0]))){
   await click(page,region,px((x0+x1)/2,id<"C4"?2000:7000));
   await expect(proposal).toContainText("outline follows the walls");
   await bar.getByLabel("Proposed room name").fill(id);
   await bar.getByLabel("Proposed room name").press("Enter");
   await expect(proposal).toBeHidden();
 }
 // A rough drag snaps onto the wall faces of C3.
 await bar.getByRole("button",{name:"Room box",exact:true}).click();
 await drag(page,region,px(8700,250),px(11750,3300));
 await expect(proposal).toContainText("box snapped to the walls");
 await expect(proposal).toContainText("11.83 m²");
 await bar.getByLabel("Proposed room name").fill("C3");
 await bar.getByRole("button",{name:"Accept room"}).click();
 // C6 is traced corner by corner and closed on its first corner.
 await bar.getByRole("button",{name:"Room trace",exact:true}).click();
 const c6:[number,number][]=[[9050,4650],[11950,4650],[11950,7950],[9050,7950]];
 for(const q of c6)await click(page,region,px(...q));
 await click(page,region,px(...c6[0]));
 await expect(proposal).toContainText("traced outline");
 await bar.getByLabel("Proposed room name").fill("C6");
 await bar.getByRole("button",{name:"Accept room"}).click();
 await expect(panel.getByLabel("Room name")).toHaveCount(6);

 await bar.getByRole("button",{name:"Corridor",exact:true}).click();
 await drag(page,region,px(60,3560),px(19940,4540));
 await bar.getByRole("button",{name:"Fixed space",exact:true}).click();
 await drag(page,region,px(12060,4660),px(13940,6540));
 await panel.getByLabel("Fixed space name").fill("Stair");
 await bar.getByRole("button",{name:"Access",exact:true}).click();
 await click(page,region,px(300,4050));
 await click(page,region,px(13000,4050));
 // The raked bow is traced, not boxed; Enter closes the outline.
 await bar.getByRole("button",{name:"Outline trace",exact:true}).click();
 for(const q of OUTLINE)await click(page,region,px(...q));
 await page.keyboard.press("Enter");
 await expect(bar.getByRole("button",{name:"Outline trace",exact:true})).toHaveAttribute("aria-pressed","false");
 await expect(panel.getByText(/^5 vertices/)).toBeVisible();

 await panel.getByLabel("Area tolerance").fill("0.08");
 await panel.getByRole("button",{name:"Build concept project"}).click();
 const report=panel.getByLabel("Takeoff report");
 await expect(report).toBeVisible({timeout:60000});
 await expect(report.locator("tbody tr")).toHaveCount(6);
 await expect(report).toContainText("Follows the deck");
 // The downloaded takeoff carries the tracing effort for the pilot.
 const [download]=await Promise.all([page.waitForEvent("download"),report.getByRole("button",{name:"Download takeoff + report"}).click()]);
 const saved=JSON.parse(readFileSync((await download.path())!,"utf-8"));
 expect(saved.takeoff.schema).toBe("deck-takeoff-v1");
 expect(saved.tracing.schema).toBe("takeoff-tracing-v1");
 expect(saved.tracing.source).toBe("scan");
 expect(saved.tracing.accepted).toEqual({click:4,box:1,trace:1});
 expect(saved.tracing.rooms).toBe(6);
 expect(saved.tracing.active_seconds).toBeGreaterThanOrEqual(0);
 await report.getByRole("button",{name:"Open in concept editor"}).click();
 await page.getByRole("button",{name:"Validate geometry"}).click();
 await expect(page.getByText("Validated input")).toBeVisible({timeout:60000});
 }finally{rmSync(dir,{recursive:true,force:true})}
});
