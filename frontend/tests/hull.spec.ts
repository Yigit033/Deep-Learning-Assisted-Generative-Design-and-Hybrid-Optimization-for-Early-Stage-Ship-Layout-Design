import {test,expect} from "@playwright/test";

// The deck and program of tests/test_hull.py (HullProjectTests): a 12 x 6 m
// deck with a chamfered stern corner and a half-ellipse bow, a centre corridor
// and six 6.5 m² rooms. As whole rectangles the program is proven impossible;
// rooms that follow the deck fit.
type Pt=[number,number];
const ring=(pts:Pt[])=>({shell:[...pts,pts[0]],holes:[] as Pt[][]});
const box=(x0:number,y0:number,x1:number,y1:number)=>ring([[x0,y0],[x1,y0],[x1,y1],[x0,y1]]);
function bowDeck(n=24):Pt[]{
 const pts:Pt[]=[[0,-2.2],[1.3,-3],[6,-3]];
 for(let i=1;i<n;i++){const a=-Math.PI/2+Math.PI*i/n;pts.push([6+6*Math.cos(a),3*Math.sin(a)])}
 return [...pts,[6,3],[0,3]];
}
function hullProject(){
 const ids=[0,1,2,3,4,5].map(i=>"R"+i),hall=box(0,-.5,11,.5);
 return {version:"concept-project-v3",
  design:{id:"bow",source_kind:"declared_concept_design",units:"m",delta_m:.5,boundary:ring(bowDeck()),circulation:hall,exclusions:[],access_points_m:[[.25,0]],
   rooms:ids.map(id=>({id,min_area_m2:6.5,max_area_m2:13,shapes_m:[[3,2.5],[2.5,3],[3,3]]})),
   relations:[["R0","R1",1]],required:[["R4","R5"]],forbidden:[["R0","R2"]]},
  requirements:{rule_version:"metric-engineering-v2",basis:"declared_project_requirements",corridor_min_width_m:1,zones:{},
   rooms:Object.fromEntries(ids.map(id=>[id,{zone:null,min_side_m:1.5,min_contact_m:.5,max_corridor_path_m:50,min_fill:.6}]))},
  corridor_segments:[hall]};
}

test("rooms follow a curved hull: program fields, room-shape switch and clipped 2D/3D results",async({page})=>{
 await page.goto("/studio/");
 await expect(page.getByRole("heading",{name:"network-concept-24",exact:true})).toBeVisible();
 await page.getByLabel("Import project JSON").setInputFiles({name:"bow.json",mimeType:"application/json",buffer:Buffer.from(JSON.stringify(hullProject()))});
 await expect(page.getByRole("heading",{name:"bow",exact:true})).toBeVisible();
 const shape=page.getByRole("group",{name:"Room shape"});
 await expect(shape.getByRole("button",{name:"Follow the deck"})).toHaveAttribute("aria-pressed","true");

 // v3 program fields, checked like the engine checks them.
 const form=page.getByRole("region",{name:"Room requirements"});
 await page.getByRole("button",{name:"R0",exact:true}).click();
 await expect(form.getByLabel("Maximum area (m²)")).toHaveValue("13");
 await expect(form.getByLabel("Minimum fill")).toHaveValue("0.6");
 await form.getByLabel("Minimum fill").fill("0.2");
 await form.getByRole("button",{name:"Apply room changes"}).click();
 await expect(form.getByRole("alert")).toContainText("between 0.3 and 1");
 await form.getByLabel("Minimum fill").fill("0.6");
 await form.getByLabel("Maximum area (m²)").fill("6");
 await form.getByRole("button",{name:"Apply room changes"}).click();
 await expect(form.getByRole("alert")).toContainText("at least the minimum area");

 // Rectangles drop the v3 fields; following the deck again restores defaults
 // (30% above the program area, but never below the largest rectangle).
 await shape.getByRole("button",{name:"Rectangles"}).click();
 await expect(shape.getByRole("button",{name:"Rectangles"})).toHaveAttribute("aria-pressed","true");
 await expect(form.getByLabel("Minimum fill")).toHaveCount(0);
 await shape.getByRole("button",{name:"Follow the deck"}).click();
 await expect(form.getByLabel("Maximum area (m²)")).toHaveValue("9");
 await expect(form.getByLabel("Minimum fill")).toHaveValue("0.7");
 await page.getByRole("button",{name:"Undo",exact:true}).click();
 await page.getByRole("button",{name:"Undo",exact:true}).click();
 await page.getByRole("button",{name:"R0",exact:true}).click();
 await expect(form.getByLabel("Maximum area (m²)")).toHaveValue("13");
 await expect(form.getByLabel("Minimum fill")).toHaveValue("0.6");

 // The learned model is trained on whole rectangles and stays off here.
 await expect(page.getByRole("checkbox",{name:"Experimental AI"})).toBeDisabled();
 await page.getByRole("button",{name:"Validate geometry"}).click();
 await expect(page.getByText("Engineering input validated.")).toBeVisible({timeout:60000});
 await page.getByLabel("Search seconds").fill("8");
 const submitted=page.waitForResponse(r=>r.url().endsWith("/api/v1/jobs")&&r.request().method()==="POST"&&r.status()===202);
 await page.getByRole("button",{name:"Generate alternatives"}).click();
 const {id}=await (await submitted).json();
 await expect.poll(async()=>(await (await page.request.get("/api/v1/jobs/"+id)).json()).state,{timeout:60000}).toBe("SUCCEEDED");
 const report=await (await page.request.get("/api/v1/jobs/"+id+"/files/report.json")).json();
 expect(report.version).toBe("concept-project-v3");

 const area=page.getByRole("region",{name:"Computed design workspace"});
 await expect(area).toBeVisible({timeout:15000});
 const plan=area.locator('svg[aria-label="Computed 2D layout"]');
 await expect(plan.locator("[data-room]")).toHaveCount(6);
 const clipped=plan.locator('path[data-clipped="true"]');
 expect(await clipped.count()).toBeGreaterThan(0);
 // Exactly the rooms the deck cuts are drawn clipped; the rest stay rectangles.

 // The drawn outline is the audited polygon of the alternative on screen.
 const shown=await area.locator('.alternative[aria-pressed="true"] b').textContent();
 const rows=[...report.designs.map((d:{id:string;audit:{rooms:unknown[]}})=>({id:d.id,rooms:d.audit.rooms})),
  ...(report.design_intelligence?.alternatives??[]).map((a:{id:string;assessment:{rooms:unknown[]}})=>({id:a.id,rooms:a.assessment.rooms}))];
 const audit=rows.find(r=>r.id===shown)!.rooms as {room_id:string;polygon_m?:Pt[];fill?:number}[];
 const cut=audit.filter(r=>(r.fill??1)<1-1e-9).map(r=>r.room_id).sort();
 expect((await clipped.evaluateAll(els=>els.map(e=>e.getAttribute("data-room")!))).sort()).toEqual(cut);
 expect(await plan.locator("rect[data-room]").count()).toBe(6-cut.length);
 const rid=(await clipped.first().getAttribute("data-room"))!,row=audit.find(r=>r.room_id===rid)!;
 expect(row.polygon_m).toBeTruthy();
 const d=(await clipped.first().getAttribute("d"))!;
 const drawn=[...d.matchAll(/[ML](-?[\d.e+-]+) (-?[\d.e+-]+)/g)].map(m=>[Number(m[1]),-Number(m[2])]);
 expect(drawn.length).toBe(row.polygon_m!.length);
 drawn.forEach(([x,y],i)=>{expect(x).toBeCloseTo(row.polygon_m![i][0],9);expect(y).toBeCloseTo(row.polygon_m![i][1],9)});
 expect(row.fill!).toBeLessThan(1);

 await area.getByLabel("Inspect result room").selectOption(rid);
 const inspect=area.getByTestId("room-inspection");
 await expect(inspect).toContainText("Follows the deck");
 await expect(inspect).toContainText(((row.fill!)*100).toFixed(1)+"%");
 await expect(plan.locator(`rect[data-grid-rect="${rid}"]`)).toHaveCount(1);
 await page.screenshot({path:"test-results/hull-2d-results.png",fullPage:true});
 await area.getByRole("button",{name:"3D View",exact:true}).click();
 await expect(area.getByTestId("webgl-status")).toHaveText("3D ready",{timeout:15000});
 await page.screenshot({path:"test-results/hull-3d-results.png",fullPage:true});
});
