import { readFileSync, writeFileSync } from "node:fs";
import { createHash } from "node:crypto";
import { stripTypeScriptTypes } from "node:module";
import { runInNewContext } from "node:vm";
import { fileURLToPath } from "node:url";

const root = fileURLToPath(new URL(".", import.meta.url));
const source = readFileSync(root + "data/validate-even-dimensions-with-codec.ts", "utf8");
const marker = "const displayName =";
const proposed = source.replace(marker, `if (scale !== 1) {
    if (actualWidth > 1 && actualWidth % 2 === 1) actualWidth -= 1;
    if (actualHeight > 1 && actualHeight % 2 === 1) actualHeight -= 1;
  }
  ${marker}`);
if (source === proposed) throw Error("Unexpected upstream source");
const hash = text => createHash("sha256").update(text).digest("hex");
const tests = [
  [4000,2592,0.35,"h264",false,[1400,906]],
  [2592,4000,0.35,"h265",false,[906,1400]],
  [1920,1080,0.5,"h264",false,[960,540]],
  [1921,1080,1,"h264",false,"uneven"],
  [1920,1081,1,"h265",false,"uneven"],
  [4000,2592,0.35,"h264",true,[1400,907.2]],
  [4000,2592,0.35,"vp9",false,[1400,907.2]],
];
function check(text, cases) {
  const input = text.replace(/^import .*$/gm,"").replace("export const","const");
  const fn = runInNewContext(stripTypeScriptTypes(input)+"\nvalidateEvenDimensionsWithCodec",
    {Log:{verbose(){}}, truthy:Boolean}, {timeout:500});
  return cases.map(([width,height,scale,codec,wantsImageSequence,expected])=>{
    try {
      const result=fn({width,height,scale,codec,wantsImageSequence});
      return Array.isArray(expected) && Math.abs(result.actualWidth-expected[0])<1e-8 &&
        Math.abs(result.actualHeight-expected[1])<1e-8;
    } catch(e) { return expected==="uneven" && /uneven/.test(e.message); }
  });
}
if (hash(source)!=="603db4dcbf410ab3b11affc4c783716ea65865e2d911628aadef556d4705b825")
  throw Error("Upstream checksum mismatch");
const upstream = JSON.parse(readFileSync(root+"data/repair-checks.json","utf8"));
const revised = proposed.replace("if (scale !== 1) {", "{");
const report = {task:"remotion-dev__remotion-5529", official_harness:false, tests, upstream,
  experiments:Object.entries({source,proposed,revised}).map(([name,code])=>({
    name,hash:hash(code),self:check(code,tests),upstream:check(code,upstream)
  }))};
writeFileSync(root + "results/repair.json",JSON.stringify(report,null,2));
for(const row of report.experiments)
  console.log(row.name,row.self.filter(Boolean).length, row.upstream.filter(Boolean).length);
