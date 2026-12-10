import {test,expect} from "@playwright/test";
import {execFileSync} from "node:child_process";
import {mkdtempSync,readFileSync,rmSync} from "node:fs";
import {tmpdir} from "node:os";
import {join} from "node:path";
test("DXF source upload, explicit unit/role mapping and real engine validation",async({page})=>{
 await page.goto("/studio/");await expect(page.getByRole("heading",{name:"network-concept-24",exact:true})).toBeVisible();
 await page.getByLabel("Template",{exact:true}).selectOption("concept10");await page.getByRole("button",{name:"Load",exact:true}).click();await expect(page.getByRole("heading",{name:"concept-project-10",exact:true})).toBeVisible();
 const dir=mkdtempSync(join(tmpdir(),"studio-cad-"));const file=join(dir,"fixture.dxf");
 try{
 execFileSync("python",["-c",`import json,ezdxf,sys
 p=json.load(open("examples/concept_project_10.json"))
 d=ezdxf.new("R2010");d.units=4;m=d.modelspace()
 def add(g,layer):
     m.add_lwpolyline([(x*1000,y*1000) for x,y in g["shell"][:-1]],close=True,dxfattribs={"layer":layer})
 add(p["design"]["boundary"],"DECK")
 add(p["design"]["circulation"],"CIRCULATION")
 for g in p["design"]["exclusions"]:add(g,"FIXED")
 for x,y in p["design"]["access_points_m"]:m.add_point((x*1000,y*1000),dxfattribs={"layer":"ENDPOINT"})
 d.saveas(sys.argv[1])`.replace(/^ /gm,""),file],{cwd:".."});
 const region=page.getByRole("region",{name:"CAD import workspace"}),response=page.waitForResponse(r=>r.url().endsWith("/api/v1/cad/inspect")&&r.status()===200);
 await region.getByLabel("DXF drawing",{exact:true}).setInputFiles({name:"fixture.dxf",mimeType:"application/octet-stream",buffer:readFileSync(file)});
 const scan=await (await response).json();
 await expect(region.getByLabel("Metres per drawing unit")).toHaveValue("0.001");
 for(const c of scan.candidates){const role=({DECK:"boundary",CIRCULATION:"corridor",FIXED:"fixed",ENDPOINT:"endpoint"} as Record<string,string>)[c.layer];if(role)await region.getByLabel("CAD role "+c.handle,{exact:true}).selectOption(role)}
 await region.getByRole("checkbox",{name:/I checked source units/}).check();
 await region.getByRole("button",{name:"Apply CAD geometry"}).click();
 await expect(page.getByText("CAD geometry applied as draft; validate all geometry and requirements before generation.")).toBeVisible();
 await page.getByRole("button",{name:"Validate geometry"}).click();await expect(page.getByText("Engineering input validated.")).toBeVisible();
 await page.screenshot({path:"test-results/cad-import.png",fullPage:true});
 }finally{rmSync(dir,{recursive:true,force:true})}
});
