import {test,expect} from "@playwright/test";
test("malformed CAD is rejected without losing draft; mobile navigation and recovery",async({page})=>{
 await page.goto("/studio/");
 await expect(page.getByRole("heading",{name:"network-concept-24",exact:true})).toBeVisible();
 const nav=page.getByRole("navigation",{name:"Engineering workflow"});
 await expect(nav.getByRole("link",{name:"01 Geometry"})).toBeVisible();
 const region=page.getByRole("region",{name:"CAD import workspace"});
 await region.getByLabel("DXF drawing",{exact:true}).setInputFiles({name:"invalid.dxf",mimeType:"application/octet-stream",buffer:Buffer.from("invalid CAD")});
 await expect(region.getByRole("alert")).toBeVisible();
 await expect(page.getByRole("heading",{name:"network-concept-24",exact:true})).toBeVisible();
 await page.getByRole("button",{name:"Validate geometry"}).click();await expect(page.getByText("Engineering input validated.")).toBeVisible();
 await page.setViewportSize({width:390,height:844});
 await expect(nav).toBeVisible();
 await expect(nav.getByRole("link",{name:"04 Generate"})).toBeAttached();
 await page.screenshot({path:"test-results/mobile-resilience.png",fullPage:true});
});
