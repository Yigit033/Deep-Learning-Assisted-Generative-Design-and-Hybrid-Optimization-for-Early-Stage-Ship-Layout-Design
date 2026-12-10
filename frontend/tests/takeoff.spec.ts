import {test,expect,type Locator,type Page} from "@playwright/test";
import {execFileSync} from "node:child_process";
import {mkdtempSync,readFileSync,rmSync} from "node:fs";
import {tmpdir} from "node:os";
import {join} from "node:path";

// Same deck as tests/test_takeoff.py: 24 m in millimetres, raked bow, a 1.1 m
// centre corridor, six cabins with 800 mm doors, a bed on a furniture layer,
// a stair, and the printed room areas.
const DECK=`import ezdxf,sys
d=ezdxf.new("R2010");d.units=4;m=d.modelspace()
S=[("C1",0,4000),("C2",4000,8500),("C3",8500,12000)];N=[("C4",0,5000),("C5",5000,9000),("C6",9000,12000)]
O=[(0,0),(20000,0),(24000,4000),(20000,8000),(0,8000),(0,0)]
for a,b in zip(O,O[1:]):m.add_line(a,b,dxfattribs={"layer":"HULL"})
for y,side in ((3500,S),(4600,N)):
  x=0
  for _,x0,x1 in side:
    door=(x0+x1)/2;m.add_line((x,y),(door-400,y),dxfattribs={"layer":"WALL"});x=door+400
  m.add_line((x,y),(20000,y),dxfattribs={"layer":"WALL"})
for _,x0,x1 in S:m.add_line((x1,0),(x1,3500),dxfattribs={"layer":"WALL"})
for _,x0,x1 in N:m.add_line((x1,4600),(x1,8000),dxfattribs={"layer":"WALL"})
P=[(12000,4600),(14000,4600),(14000,6600),(12000,6600),(12000,4600)]
for a,b in zip(P,P[1:]):m.add_line(a,b,dxfattribs={"layer":"STAIR"})
m.add_lwpolyline([(4300,300),(8200,300),(8200,1200),(4300,1200)],close=True,dxfattribs={"layer":"FURNITURE"})
R={k:(a,0,b,3500) for k,a,b in S};R.update({k:(a,4600,b,8000) for k,a,b in N})
for k,(a,b,c,e) in R.items():m.add_text(f"{(c-a)*(e-b)/1e6:.1f}m2",dxfattribs={"insert":((a+c)/2,(b+e)/2+400),"layer":"TEXT"})
d.saveas(sys.argv[1])`;
const ROOMS:[string,number,number,number,number][]=[["C1",0,0,4000,3500],["C2",4000,0,8500,3500],["C3",8500,0,12000,3500],["C4",0,4600,5000,8000],["C5",5000,4600,9000,8000],["C6",9000,4600,12000,8000]];

// Native drawing coordinates to page pixels, from the viewport's own camera.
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

test("deck takeoff turns a reviewed drawing into a validated concept project",async({page})=>{
 await page.goto("/studio/");
 await expect(page.getByRole("heading",{name:"network-concept-24",exact:true})).toBeVisible();
 const dir=mkdtempSync(join(tmpdir(),"takeoff-")),file=join(dir,"deck.dxf");
 try{
 execFileSync("python",["-c",DECK,file]);
 await page.getByRole("button",{name:"Existing GAP",exact:true}).click();
 const region=page.getByRole("region",{name:"Existing GAP review"});
 await region.getByLabel("GAP drawing").setInputFiles({name:"deck.dxf",mimeType:"application/octet-stream",buffer:readFileSync(file)});
 await expect(region.getByText(/face candidates/).first()).toBeVisible({timeout:90000});
 await expect.poll(async()=>Number(await region.locator(".cad-viewport").getAttribute("data-camera-scale"))).not.toBe(1);
 const bar=region.getByRole("group",{name:"Deck takeoff tools"}),panel=region.getByRole("region",{name:"Deck takeoff"});
 await expect(panel.getByRole("button",{name:"Build concept project"})).toBeDisabled();
 await expect(panel.getByText(/Missing: deck outline, at least one room/)).toBeVisible();

 // Detection reads the visible layers: the bed stops it until its layer is off.
 await bar.getByRole("button",{name:"Room",exact:true}).click();
 await expect(region.getByRole("button",{name:"Pick",exact:true})).toHaveAttribute("aria-pressed","true");
 const proposal=bar.getByLabel("Room proposal");
 await click(page,region,[6250,1450]);
 await expect(proposal).toBeVisible();
 await expect(proposal).not.toContainText("15.75 m²");
 await region.getByRole("checkbox",{name:"FURNITURE"}).uncheck();
 await click(page,region,[6250,1450]);
 await expect(proposal).toContainText("15.75 m²");
 await expect(proposal).toContainText("Printed 15.8 m²");
 await bar.getByLabel("Proposed room name").fill("Owner cabin");
 await bar.getByRole("button",{name:"Accept room"}).click();
 for(const [id,x0,y0,x1,y1] of ROOMS.filter(r=>r[0]!=="C2")){
   await click(page,region,[(x0+x1)/2,(y0+y1)/2-300]);
   await expect(proposal).toContainText(((x1-x0)*(y1-y0)/1e6).toFixed(2)+" m²");
   await bar.getByLabel("Proposed room name").fill(id);
   await bar.getByRole("button",{name:"Accept room"}).click();
 }
 await expect(panel.getByLabel("Room name")).toHaveCount(6);
 await expect(panel.getByLabel("Room name").first()).toHaveValue("Owner cabin");

 // Corridor and stair are dragged a little inside their walls; outward grid
 // snapping restores the clear width. The outline is a generous rectangle.
 await bar.getByRole("button",{name:"Corridor",exact:true}).click();
 await drag(page,region,[60,3560],[19940,4540]);
 await bar.getByRole("button",{name:"Fixed space",exact:true}).click();
 await drag(page,region,[12060,4660],[13940,6540]);
 await panel.getByLabel("Fixed space name").fill("Stair");
 await bar.getByRole("button",{name:"Access",exact:true}).click();
 await click(page,region,[300,4050]);
 await click(page,region,[13000,4050]);
 await bar.getByRole("button",{name:"Outline",exact:true}).click();
 await drag(page,region,[-500,-500],[24500,8500]);
 await expect(bar.getByRole("button",{name:"Outline",exact:true})).toHaveAttribute("aria-pressed","false");
 await expect(panel.getByLabel("Corridor name")).toHaveCount(1);
 await expect(panel.getByLabel("Access name")).toHaveCount(2);

 // A grid that is not an exact binary fraction is not offered at all.
 await expect(panel.getByLabel("Takeoff grid").locator("option")).toHaveText(["1 m","0.5 m","0.25 m","0.125 m","0.0625 m"]);
 await panel.getByRole("button",{name:"Build concept project"}).click();
 const report=panel.getByLabel("Takeoff report");
 await expect(report).toBeVisible({timeout:60000});
 await expect(report.locator("tbody tr")).toHaveCount(6);
 await expect(report).toContainText("Owner cabin");
 // Traced decks become rooms that follow the deck (concept-project-v3).
 await expect(report).toContainText("Follows the deck · fill ≥ 70.0%");
 await expect(report.getByRole("columnheader",{name:"As-built fill"})).toBeVisible();
 await expect(panel.getByLabel("Minimum fill")).toHaveValue("0.7");
 // Editing the takeoff invalidates the built project.
 await panel.getByLabel("Area tolerance").fill("0.1");
 await expect(report).toBeHidden();
 await expect(panel.getByText("Takeoff changed since the last build.")).toBeVisible();
 await panel.getByLabel("Area tolerance").fill("0.05");
 await panel.getByRole("button",{name:"Build concept project"}).click();
 await expect(report).toBeVisible({timeout:60000});
 await report.getByRole("button",{name:"Open in concept editor"}).click();

 await expect(page.getByRole("button",{name:"Concept design",exact:true})).toHaveAttribute("aria-pressed","true");
 const note=page.getByRole("note",{name:"Project provenance"});
 await expect(note).toContainText("FROM DRAWING TAKEOFF");
 await expect(note).toContainText("6 rooms");
 await expect(page.getByRole("group",{name:"Room shape"}).getByRole("button",{name:"Follow the deck"})).toHaveAttribute("aria-pressed","true");
 await expect(page.getByRole("heading",{name:/^takeoff-[0-9a-f]{8}-/})).toBeVisible();
 await page.getByRole("button",{name:"Validate geometry"}).click();
 await expect(page.getByText("Validated input")).toBeVisible({timeout:60000});
 // Loading a template clears the provenance.
 await page.getByRole("button",{name:"Load",exact:true}).click();
 await expect(note).toBeHidden();
 }finally{rmSync(dir,{recursive:true,force:true})}
});
