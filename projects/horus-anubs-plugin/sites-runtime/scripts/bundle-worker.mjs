import { build } from "esbuild";
import { readFile } from "node:fs/promises";
import { resolve } from "node:path";
await build({entryPoints:["src/worker.js"],bundle:true,format:"esm",platform:"browser",target:"es2022",outfile:"dist/server/index.js",loader:{".html":"text"},plugins:[{name:"raw",setup(builder){
 builder.onResolve({filter:/\?raw$/},args=>({path:resolve(args.resolveDir,args.path.replace(/\?raw$/,"")),namespace:"raw-text"}));
 builder.onLoad({filter:/.*/,namespace:"raw-text"},async args=>({contents:await readFile(args.path,"utf8"),loader:"text"}));
}}]});
