// Run from the NOX root: its loader resolves the offline tools relative to cwd.
import { resolve } from "node:path";
import { writeFileSync } from "node:fs";
import { cohort } from "../NOX/tools/sec-improvement/inputs";
import { replayCase, builtins, compare } from "../NOX/tools/sec-improvement/replay";

const root = resolve("../PERFIT-Bench");
const rows = [];
const changes = [];
const manifests = [];
const recovered = [];
for (let batch = 0; batch < 5; batch++) {
  const input = cohort(`${root}/data/sec/${batch}/manifest.json`, ".nox_data/sec-curated/official-cache");
  manifests.push(input.manifest_sha256);
  const base = input.cases.map(c => replayCase(c, input.frozen_at));
  const gaps = new Set(base.filter(c => !c.primary_verified || c.missing_items.length).map(c => c.accession));
  for (const proposal of builtins) {
    const test = input.cases.map(c => replayCase(c, input.frozen_at, proposal.mechanism));
    const delta = compare(base, test, gaps);
    for (const row of test.filter(r => gaps.has(r.accession) && r.primary_verified && !r.missing_items.length)) {
      recovered.push({accession:row.accession, mechanism:proposal.mechanism,
        receipts:row.receipts.filter(r => r.key !== "primary")});
    }
    changes.push({batch, mechanism: proposal.mechanism, improved: delta.improved,
      regressions: delta.regressions, reads: delta.additional_document_reads,
      closed: test.filter(r => gaps.has(r.accession) && r.primary_verified && !r.missing_items.length).map(r => r.accession)});
  }
  rows.push(...base.map((r, i) => ({batch, accession: r.accession, archive: r.archive_sha256,
    primary: r.primary_verified, items: input.cases[i].item_codes, missing: r.missing_items,
    disposition: r.policy.disposition, url: input.cases[i].source_url})));
  console.log({batch, gaps:gaps.size});
}
if (new Set(rows.map(r => r.accession)).size !== 1000) throw Error("Cohort size mismatch");
const summary = {cases: rows.length, primary: rows.filter(r => r.primary).length,
  complete: rows.filter(r => r.primary && !r.missing.length).length,
  auto: rows.filter(r => r.disposition === "auto_handled").length,
  items: rows.flatMap(r => r.items).length, missing: rows.flatMap(r => r.missing).length,
  candidates: builtins.map(({mechanism}) => {
    const group = changes.filter(c => c.mechanism === mechanism);
    return {mechanism, improved:group.flatMap(c => c.improved).length, closed:group.flatMap(c => c.closed).length,
      regressions:group.flatMap(c => c.regressions).length, reads:group.reduce((n,c) => n+c.reads, 0)};
  })};
console.log(summary);
writeFileSync(`${root}/results/sec.json`, JSON.stringify({summary, manifests, changes, recovered, rows}, null, 2));
