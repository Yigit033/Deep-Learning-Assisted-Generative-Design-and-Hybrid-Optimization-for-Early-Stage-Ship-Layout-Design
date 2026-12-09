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
d.saveas(sys.argv[1])`,file]);
 await page.getByRole("button",{name:"Existing GAP",exact:true}).click();
 const region=page.getByRole("region",{name:"Existing GAP review"});
 await region.getByLabel("GAP drawing").setInputFiles({name:"gap.dxf",mimeType:"application/octet-stream",buffer:readFileSync(file)});
 await expect(region.getByText(/1 face candidates/)).toBeVisible({timeout:90000});
 await expect(region.getByLabel("GAP source preview")).toBeVisible();
 await region.getByRole("button",{name:"GAP zoom in"}).click();
 await region.getByRole("button",{name:"Fit",exact:true}).click();
 await region.getByLabel("Review face").selectOption({index:1});
 await region.getByLabel("Candidate role").selectOption("room candidate");
 await region.getByLabel("Candidate name").fill("Cabin A");
 await region.getByLabel("Deck / review scope").fill("Deck 1");
 await expect(region.getByText("1 annotated candidates. Faces are not verified rooms.")).toBeVisible();
 const download=page.waitForEvent("download");
 await region.getByRole("button",{name:"Download GAP review evidence"}).click();
 const d=await download;const evidence=JSON.parse(readFileSync((await d.path())!,"utf8"));
 expect(evidence.optimization_eligible).toBe(false);expect(evidence.annotations[0].name).toBe("Cabin A");
 await page.getByRole("button",{name:"Concept design",exact:true}).click();
 await expect(page.getByRole("heading",{name:"network-concept-24",exact:true})).toBeVisible();
 }finally{rmSync(dir,{recursive:true,force:true})}
});
