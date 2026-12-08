import {defineConfig} from "@playwright/test";
export default defineConfig({testDir:"./tests",workers:1,timeout:90000,use:{baseURL:"http://127.0.0.1:8765",viewport:{width:1440,height:1000},headless:true},webServer:{command:"python -m ship_layout.studio_service --workspace results/studio-browser-test",cwd:"..",url:"http://127.0.0.1:8765/",timeout:60000,reuseExistingServer:false}});
