// Which displayed dates and posts of each exam the badge counts as verified, and why the others are not.
// The same functions the exam page uses (dateClaim, withClaim, factVerification), so this is the page's own verdict.
//
//   npx esbuild .claude/skills/govos-exam-records/scripts/badge_probe.ts --bundle --platform=node --format=cjs \
//     --jsx=automatic --log-level=error --outfile=exam_data/badge_probe.cjs && node exam_data/badge_probe.cjs [exam-id]
import '../../../../tools/frontend_checks/stub';
import { ALL_EXAMS } from '../../../../src/data';
import { dateClaim, factVerification, withClaim } from '../../../../src/ui';

const only = process.argv.slice(2);
for (const exam of ALL_EXAMS.filter(e => only.length === 0 || only.includes(e.id))) {
  const states: Record<string, number> = {};
  const notInQuote: string[] = [];
  for (const d of exam.dates.filter(x => x.status !== 'SUPERSEDED')) {
    const s = factVerification(d.provenance, dateClaim(d));
    states[s] = (states[s] || 0) + 1;
    if (withClaim(d.provenance, dateClaim(d))?.claimNotInQuote) {
      notInQuote.push(`DATE ${d.id} claim=${JSON.stringify(dateClaim(d))} quote="${(d.provenance?.excerptText || '').slice(0, 140)}"`);
    }
  }
  for (const p of exam.posts) {
    const s = factVerification(p.provenance, p.postName);
    states[s] = (states[s] || 0) + 1;
    if (withClaim(p.provenance, p.postName)?.claimNotInQuote) {
      notInQuote.push(`POST ${p.id} claim="${p.postName}" quote="${(p.provenance?.excerptText || '').slice(0, 140)}"`);
    }
  }
  console.log(`${exam.id}: ${JSON.stringify(states)}`);
  for (const line of notInQuote) console.log('   ' + line);
}
