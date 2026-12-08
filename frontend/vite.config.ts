import { defineConfig } from "vite";
import tailwindcss from "@tailwindcss/vite";
export default defineConfig({base:"/studio/",plugins:[tailwindcss()],build:{outDir:"dist",emptyOutDir:true}});
