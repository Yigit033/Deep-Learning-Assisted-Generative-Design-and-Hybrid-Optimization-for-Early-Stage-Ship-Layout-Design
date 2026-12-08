import { defineConfig } from "vite";
import tailwindcss from "@tailwindcss/vite";
export default defineConfig({
  base:"/studio/",
  plugins:[tailwindcss()],
  build:{outDir:"dist",emptyOutDir:true},
  server:{host:"127.0.0.1",proxy:{"/api":{target:"http://127.0.0.1:8765",changeOrigin:true,configure(proxy){proxy.on("proxyReq",(req)=>{req.removeHeader("origin")})}}}}
});
