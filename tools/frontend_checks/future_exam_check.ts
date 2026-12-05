// A new exam is added by adding its validated data; the existing engine handles it. This runs an exam
// GovOS does not hold (future_exam_fixture.ts: an invented authority, its own stage labels, subjects,
// marking and dates) through the unchanged assistant, section-state resolver, exam page and practice
// rules, and checks that every answer comes from its own record, no other exam's evidence or words
// reach it, and that none of this needed a line of src/ to name it.
// Run: npm run check:frontend
import './stub';
import { readFileSync } from 'fs';
import { join } from 'path';
import * as React from 'react';
import { renderToString } from 'react-dom/server';
import { answerCandidateQuery, buildTestAlert, ExamDetailView, liveNoticeBoardOf, resolveSectionState, showTestDesktopNotification, skillTestInRecord } from '../../src/ui';
import { buildChatContext, conversationService } from '../../src/services';
import { ALL_EXAMS, LIVE_NOTICE_BOARDS, mockPaperProblems, SSC_TIER1_MARKING } from '../../src/data';
import type { MockPaper } from '../../src/data';
import type { DiscoveredSourceItem, DiscoveredSources, Exam, PracticeQuestion } from '../../src/types';
import { FUTURE_AUTHORITY, FUTURE_ID, FUTURE_TITLE, futureExam, futureMachineExam } from './future_exam_fixture';

(globalThis as any).fetch = async () => ({ ok: false, status: 503, json: async () => ({}) });

const quietly = <T,>(f: () => T): T => { const w = console.warn; console.warn = () => {}; try { return f(); } finally { console.warn = w; } };
let failures = 0;
const check = (name: string, ok: boolean, detail = '') => {
  if (!ok) failures++;
  if (!ok || process.env.VERBOSE) console.log((ok ? 'PASS ' : 'FAIL ') + name + (detail ? ' :: ' + detail : ''));
};
const flat = (html: string) => html.replace(/<!--.*?-->/g, '').replace(/<[^>]+>/g, ' ').replace(/&amp;/g, '&')
  .replace(/&#x27;/g, "'").replace(/&quot;/g, '"').replace(/\s+/g, ' ');

// Everything that identifies another exam: titles, authorities, codes, and the vocabulary only one
// authority uses. None of it may appear in what GovOS tells this exam's candidate.
const OTHER_EXAM_WORDS: RegExp[] = [
  ...ALL_EXAMS.flatMap(e => [e.title, e.authorityName.split(' (')[0]]).map(s => new RegExp(s.replace(/[.*+?^${}()|[\]\\]/g, '\\$&'), 'i')),
  /\bSSC\b/, /\bUPSC\b/, /\bIBPS\b/, /\bAPPSC\b/, /\bTGPSC\b/, /\bCGL\b/, /\bCSAT\b/, /\bDEST\b/, /\bCKT\b/, /Data Entry Speed Test/i,
  /\bTier-?(?:I|II|1|2)\b/i, /Online CBT \+ Typing Test/i,
];
const leaks = (text: string) => OTHER_EXAM_WORDS.filter(re => re.test(text)).map(re => {
  const m = text.match(new RegExp(`.{0,50}${re.source}.{0,30}`, re.flags.replace('g', '')));
  return m ? m[0] : String(re);
});

const exam = futureExam();
check('fixture: not one of the register\'s exams', !ALL_EXAMS.some(e => e.id === FUTURE_ID || e.title === FUTURE_TITLE));

// ---------------------------------------------------------------- 1. assistant answers from its own record
conversationService.clear('ASSISTANT');
const ask = (e: Exam, q: string) => {
  const r = answerCandidateQuery(q, buildChatContext(e, 'ASSISTANT'));
  return r.text;
};
const answers: Record<string, { q: string; must: (string | RegExp)[] }> = {
  typing: { q: 'where is the typing practice tool', must: ['Paper III: Typing Test (qualifying)', 'Phase B: Written Examination', 'Qualifying at 25 words a minute (Para 7.4)'] },
  negative: { q: 'is there negative marking', must: ['one-third of the marks of a question deducted', 'no deduction for a wrong answer'] },
  pattern: { q: 'what is the exam pattern', must: ['Phase A: Screening Test', 'Phase B: Written Examination'] },
  syllabus: { q: 'what is the syllabus', must: [/3 topics/, 'General Studies: 2 topics', /Applied Statistics: 1 topic$/m] },
  lastDate: { q: 'what is the last date to apply', must: [/2031-02-19|19(?:th)? Feb(?:ruary)? 2031|19-02-2031/] },
  vacancies: { q: 'how many vacancies are there', must: ['612'] },
};
for (const [name, { q, must }] of Object.entries(answers)) {
  const t = ask(exam, q);
  for (const m of must) check(`assistant ${name}: states its own "${m}"`, typeof m === 'string' ? t.includes(m) : m.test(t), t.slice(0, 300));
  check(`assistant ${name}: no other exam's words`, leaks(t).length === 0, leaks(t).join(' | '));
}
// The typing answer follows wherever the record states the test, and only there.
const viaMode = ask(futureExam('MODE'), 'where is the typing practice tool');
check('assistant typing (mode only): quotes the stage and its mode', viaMode.includes('"Computer-based test with a keyboard typing test"')
  && viaMode.includes('Phase B: Written Examination') && !/record has no typing/.test(viaMode), viaMode);
check('assistant typing (mode only): invents no speed, duration or marks', !/\d+\s*(?:words|wpm|minutes?|marks?)\b/i.test(viaMode.split('\n\n')[1] || ''), viaMode);
const none = ask(futureExam('NONE'), 'where is the typing practice tool');
check('assistant typing (none): says its record has none', /record has no typing or data-entry test/.test(none), none);
check('skill-test reader: section, then mode, then none', skillTestInRecord(futureExam('SECTION'))?.where === 'SECTION'
  && skillTestInRecord(futureExam('MODE'))?.where === 'MODE' && skillTestInRecord(futureExam('NONE')) === null);
// Switching from a real exam to this one carries nothing over.
const ssc = ALL_EXAMS[0];
conversationService.append('ASSISTANT', { role: 'assistant', text: ask(ssc, 'where is the typing practice tool'), examId: ssc.id });
conversationService.clear('ASSISTANT');
const afterSwitch = ask(exam, 'and the typing test?');
check('assistant: after a switch from another exam, only this exam\'s answer', afterSwitch.includes(FUTURE_AUTHORITY.split(' (')[0])
  && leaks(afterSwitch).length === 0, afterSwitch.slice(0, 200));
conversationService.clear('ASSISTANT');

// ---------------------------------------------------------------- 2. section banners from its own evidence
const NF = 'SOURCE_NOT_FOUND_AFTER_SEARCH';
const machine = futureMachineExam();
const item = (over: Partial<DiscoveredSourceItem>): DiscoveredSourceItem => ({
  title: 'Item', url: 'https://zssc.example.gov.in/doc.pdf', context: '', role: 'QUESTION_PAPER', section: 'PRACTICE',
  sourceLabel: 'Official source', sourceClass: 'PRIMARY_OFFICIAL', status: 'FETCHED', obtainable: true, foundOn: '',
  foundOnTitle: '', relation: 'THIS_EXAM', identity: {}, duplicateOf: '', ...over
});
const walk = (examId: string, states: Record<string, string>, items: DiscoveredSourceItem[]): DiscoveredSources => ({
  examId, state: 'DISCOVERED', portals: items.filter(i => /PORTAL/.test(i.role)),
  repositories: [{ title: 'Listing', url: 'https://zssc.example.gov.in/list', role: 'NOTIFICATION', section: 'OFFICIAL_LINKS',
    sourceLabel: 'Official source', items: items.filter(i => !/PORTAL/.test(i.role)), itemCount: items.length, listedWithoutLink: [],
    itemsForThisExam: items.length, status: 'FETCHED', note: '' }],
  searchStates: Object.fromEntries(Object.entries(states).map(([k, v]) => [k, { state: v, reason: '' }])) as any
});
const ROLES = ['QUESTION_PAPER', 'ANSWER_KEY', 'CUTOFF', 'RESULT', 'ADMIT_CARD', 'SYLLABUS', 'CORRIGENDUM', 'NOTIFICATION', 'APPLICATION_PORTAL'] as const;
const everything = (relation: string) => ROLES.map(role => item({ role, relation, url: `https://zssc.example.gov.in/${role.toLowerCase()}` }));
const allFound = Object.fromEntries(ROLES.map(r => [r, 'FOUND_VERIFIED']));
const nums = Object.values(machine.sectionStates!).map(s => s.sectionNum);
const states = (d: DiscoveredSources | null, e: Exam = machine) => Object.fromEntries(nums.map(n => [n, resolveSectionState(e, n, d)]));

// Another exam's walk, carrying an item of every role "for this exam": none of it may reach this exam.
const foreign = states(walk('exam-some-other-board-2031', allFound, everything('THIS_EXAM')));
check('banners: another exam\'s evidence satisfies no section', Object.values(foreign).every(s => s === NF), JSON.stringify(foreign));
// Its own walk, every item naming another exam or cycle: found nowhere, and not "not found" either.
const otherRel = states(walk(FUTURE_ID, allFound, [...everything('OTHER_EXAM'), ...everything('THIS_EXAM_OTHER_CYCLE')]));
check('banners: other exams\' and cycles\' items prove nothing', !Object.values(otherRel).includes('FOUND_AFTER_BUILD'), JSON.stringify(otherRel));
// Its own walk, its own items: each section found by its own evidence role, and only those.
const own = states(walk(FUTURE_ID, allFound, everything('THIS_EXAM')));
const EXPECT_FOUND = [4, 6, 9, 10, 12, 13, 14, 16, 30];
check('banners: sections with their own evidence are found', EXPECT_FOUND.every(n => own[n] === 'FOUND_AFTER_BUILD'), JSON.stringify(own));
check('banners: sections with no evidence role keep the build state (1, 2, 3, 5, 15)', [1, 2, 3, 5, 15].every(n => own[n] === NF), JSON.stringify(own));
// A section the platform has no default for works from the role the record declares.
const keysOnlyIncomplete = states(walk(FUTURE_ID, { ANSWER_KEY: 'SEARCH_INCOMPLETE' }, []));
check('banners: a record-declared section (30, answer keys) reads its declared role', keysOnlyIncomplete[30] === 'SEARCH_INCOMPLETE'
  && keysOnlyIncomplete[9] === NF, JSON.stringify(keysOnlyIncomplete));
const declaredPyqs = futureMachineExam({ pyqs: { state: NF, nature: 'OFFICIAL_FACT', studentStatusSummary: '', sectionNum: 9, isApplicable: true,
  evidenceRoles: ['QUESTION_PAPER', 'ANSWER_KEY'] } });
const keyFound = walk(FUTURE_ID, { ANSWER_KEY: 'FOUND_VERIFIED' }, [item({ role: 'ANSWER_KEY' })]);
check('banners: a record may widen a section\'s evidence (pyqs + answer keys)', resolveSectionState(declaredPyqs, 9, keyFound) === 'FOUND_AFTER_BUILD',
  String(resolveSectionState(declaredPyqs, 9, keyFound)));
check('banners: without that declaration an answer key is a sibling and proves nothing', resolveSectionState(machine, 9, keyFound) === NF,
  String(resolveSectionState(machine, 9, keyFound)));
check('banners: no walk keeps every build state', Object.values(states(null)).every(s => s === NF));

// ---------------------------------------------------------------- 3. the exam page renders its own record
const page = (e: Exam, n: number) => flat(renderToString(React.createElement(ExamDetailView as any, {
  exam: e, initialSection: n, onOpenProvenanceModal() {}, onOpenReportModal() {}
})));
const PAGE_SECTIONS: Record<number, (string | RegExp)[]> = {
  1: [FUTURE_AUTHORITY, 'Phase A → Phase B'],
  2: ['Last date for online applications'],
  3: [/AGE MAX\s*(?:<=|&lt;=)\s*37/],
  5: ['Phase A: Screening Test', 'Phase B: Written Examination', 'one-third of the marks of a question deducted'],
  6: ['History of Zenith State', 'Sampling methods'],
  9: ['Phase A: Screening Test', 'practice is not available yet'],
  15: [],
};
for (const [n, must] of Object.entries(PAGE_SECTIONS)) {
  const text = page(exam, Number(n));
  // The page chrome lists every exam's name in the header and finder; read the section's own body.
  const body = text.slice(Math.max(0, text.indexOf('Ask about this exam')));
  if (n === '1') check('page 1: carries its own title', text.includes(FUTURE_TITLE));
  for (const m of must) check(`page ${n}: shows its own "${m}"`, typeof m === 'string' ? body.includes(m) : m.test(body), body.slice(0, 200));
  check(`page ${n}: no other exam's words`, leaks(body).length === 0, leaks(body).slice(0, 4).join(' | '));
  check(`page ${n}: no other exam's practice papers`, !/Full-length practice paper/.test(body));
}
check('page 9 (machine): the build state reaches the banner', /Not found\s*\./.test(page(machine, 9)));

// ---------------------------------------------------------------- 4. practice metadata, at any scale
// 100 papers in this exam's own marking (+1, one-third off), each stating its own level.
const question = (p: number, i: number, difficulty: 'EASY' | 'MEDIUM' | 'HARD'): PracticeQuestion => ({
  id: `zssc-p${p}-q${i}`, topicId: 'syl-zssc-history', subject: 'General Studies', topicName: 'History of Zenith State', tier: 'PHASE_A',
  shiftInfo: 'GovOS practice question', questionType: 'SECTIONAL_MOCK', questionText: `Question ${i}`, difficulty,
  options: [{ id: 0, text: 'a' }, { id: 1, text: 'b' }, { id: 2, text: 'c' }, { id: 3, text: 'd' }], correctOptionIndex: i % 4,
  explanation: 'Worked from the record.', provenance: exam.dates[0].provenance
} as PracticeQuestion);
const ZSSC_MARKING = { correct: 1, wrong: 1 / 3, clause: 'Phase A: one mark a question; one-third off for a wrong answer (Para 6.3)' };
const LEVELS = ['EASY', 'MEDIUM', 'HARD'] as const;
const papers: MockPaper[] = Array.from({ length: 100 }, (_, p) => {
  const level = LEVELS[p % 3];
  const questions = Array.from({ length: 50 }, (_, i) => question(p, i, i < 30 ? level : LEVELS[(p + 1) % 3]));
  return { id: `zssc-paper-${p + 1}`, title: `Screening practice paper ${p + 1}`, category: 'FULL_SHIFT', examTier: 'Phase A',
    totalQuestions: 50, totalMarks: 50, durationMinutes: 60, difficulty: p % 10 === 0 ? 'ADAPTIVE' : level,
    description: 'GovOS practice paper written to the ZSSC Screening Test pattern.', provenanceTag: 'GovOS practice paper',
    marking: ZSSC_MARKING, questions } as MockPaper;
});
const found = papers.map(p => mockPaperProblems(p)).filter(x => x.length);
check('practice: 100 papers in its own marking pass the same rules', found.length === 0, found.slice(0, 3).join(' / '));
check('practice: scored by its own marking, never SSC\'s', papers.every(p => p.marking !== SSC_TIER1_MARKING && p.marking.wrong === 1 / 3));
const bad = (over: Partial<MockPaper>) => mockPaperProblems({ ...papers[1], ...over });
check('practice: a relative claim is caught', bad({ title: 'Screening practice paper 2 (harder mix)' }).some(s => /claims/.test(s)));
check('practice: a level its questions do not bear is caught', bad({ difficulty: 'HARD' }).some(s => /labelled HARD/.test(s)));
check('practice: totals that do not follow from the marking are caught', bad({ totalMarks: 100 }).some(s => /totalMarks/.test(s)));
check('practice: a paper without its marking is caught', bad({ marking: undefined as any }).some(s => /marking/.test(s)));

// ---------------------------------------------------------------- 5. no exam-specific code was needed
// The functions this rests on name no exam: no exam id, no exam constant, no authority, in their code.
const read = (f: string) => readFileSync(join(process.cwd(), 'src', f), 'utf8').replace(/\r\n/g, '\n');
const ui = read('ui.tsx');
const dataSrc = read('data.ts');
const body = (src: string, start: string) => {
  const i = src.indexOf(start);
  if (i < 0) return '';
  const j = src.indexOf('\n};', i);
  const k = src.indexOf('\n}\n', i);
  const end = [j, k].filter(x => x > i).sort((a, b) => a - b)[0] ?? src.length;
  return src.slice(i, end).replace(/\/\*[\s\S]*?\*\//g, '').replace(/\/\/[^\n]*/g, '');   // code, not comments
};
// The age answer reads the exam's own relaxations: SC and ST printed as two rows, EWS where stated, and no
// "a PwBD candidate who is also OBC or SC/ST gets both" unless the record carries such a combined relaxation.
{
  const cite = exam.posts[0].provenance;
  const relaxed: Exam = { ...exam, ageRelaxations: [
    { category: 'SC', years: 5, status: 'VERIFIED', provenance: cite }, { category: 'ST', years: 5, status: 'VERIFIED', provenance: cite },
    { category: 'EWS', years: 4, status: 'VERIFIED', provenance: cite }, { category: 'Persons with Benchmark Disabilities', years: 10, status: 'VERIFIED', provenance: cite }
  ] };
  const all = ask(relaxed, 'what is the age limit');
  check('age: SC and ST rows read as the record prints them', /SC\/ST \+5 years/.test(all), all);
  check('age: EWS relaxation stated where the record has one', /EWS \+4 years/.test(all) && /4 years/.test(ask(relaxed, 'age relaxation for ews')), all);
  check('age: no null or NaN, and no combined PwBD claim the record lacks', !/null|NaN|gets both/.test(all + ask(relaxed, 'age relaxation for pwbd')), all);
  check('age: nothing read for a category is never "no relaxation"', /has not read a relaxation for OBC/.test(all) && !/get no age relaxation/.test(ask(relaxed, 'age relaxation for obc')), all);
}

// "Is there an interview?" is answered from the record's own stages, either way.
{
  const withInterview: Exam = { ...exam, stages: [...exam.stages, { ...exam.stages[0], id: 'stage-zssc-interview', stageNumber: 9, stageName: 'Personality Test', tier: 'INTERVIEW', totalMarks: 60, qualifyingNature: 'Called at 1:3.' }] };
  const yes = ask(withInterview, 'is there an interview');
  check('interview: a record with an interview stage says so, with its marks', /^Yes\./.test(yes) && /Personality Test, 60 marks/.test(yes), yes);
  const without: Exam = { ...exam, stages: exam.stages.filter(st => st.tier !== 'INTERVIEW' && !/interview|personality/i.test(st.stageName)) };
  const no = ask(without, 'is there an interview');
  check('interview: a record without one says none is on record and names its own stages', /No interview is on record/.test(no) && without.stages.every(st => no.includes(st.stageName)), no);
}

const GENERIC = [
  ['skillTestInRecord', body(ui, 'export const skillTestInRecord')], ['SKILL_TEST_WORDS', body(ui, 'export const SKILL_TEST_WORDS')],
  ['typingAnswerFor', body(ui, 'const typingAnswerFor')], ['SECTION_EVIDENCE_ROLES', body(ui, 'export const SECTION_EVIDENCE_ROLES')],
  ['provesSection', body(ui, 'const provesSection')], ['resolveSectionState', body(ui, 'export const resolveSectionState')],
  ['SectionStateNote', body(ui, 'const SectionStateNote')], ['mockPaperProblems', body(dataSrc, 'export function mockPaperProblems')],
] as const;
const EXAM_SPECIFIC = /'exam-[a-z0-9-]+'|\b(?:SSC_CGL|UPSC_CSE|IBPS_PO|APPSC_GROUP[12]|TGPSC)\w*|PRACTICE_BANK_EXAM_ID|\b(?:SSC|UPSC|IBPS|APPSC|TGPSC|DEST|CKT)\b/;
for (const [name, code] of GENERIC) {
  check(`generic: ${name} found`, code.length > 0);
  check(`generic: ${name} names no exam`, !EXAM_SPECIFIC.test(code), (code.match(EXAM_SPECIFIC) || [''])[0]);
}
// Live boards are on record by exam id; letters in an id give an exam no other exam's board. This exam's id
// holds "ssc", which used to be enough to show it SSC CGL's notice board.
check('boards: the new exam has no live board', liveNoticeBoardOf(exam) === undefined);
check('boards: each board on record is found by its exam id', Object.keys(LIVE_NOTICE_BOARDS).every(id => ALL_EXAMS.some(e => e.id === id && liveNoticeBoardOf(e) === LIVE_NOTICE_BOARDS[id])));
check('boards: no exam id is searched for letters', !/\bexam\.id\.(?:includes|startsWith|endsWith|match)\(/.test(ui));
// The test alert is about no exam, so it opens none (it named SSC CGL, which "Take Action" then opened).
check('test alert: names no exam', buildTestAlert(false).examId === '' && buildTestAlert(true).examId === '');
// It names only the channels that delivered it: a desktop notification only when one was shown.
{
  const g = globalThis as any;
  const saved = g.Notification;
  const shown: string[] = [];
  const fake = (permission: string, throws = false) => {
    const N: any = function (title: string) { if (throws) throw new Error('blocked'); shown.push(title); };
    N.permission = permission;
    return N;
  };
  g.Notification = fake('default');
  const notGranted = showTestDesktopNotification(true);
  g.Notification = fake('granted');
  const switchedOff = showTestDesktopNotification(false);
  const granted = showTestDesktopNotification(true);
  g.Notification = fake('granted', true);
  const refused = quietly(() => showTestDesktopNotification(true));
  g.Notification = saved;
  check('test alert: no desktop notification without permission', notGranted === false);
  check('test alert: none when push is switched off', switchedOff === false);
  check('test alert: shown when push is on and granted', granted === true && shown.length === 1);
  check('test alert: a notification the browser refuses is not counted', refused === false);
  check('test alert: lists the bell only, when none was shown', JSON.stringify(buildTestAlert(false).channelsDelivered) === '["IN_APP"]' && !/desktop/i.test(buildTestAlert(false).message));
  check('test alert: lists a desktop notification only when one was shown', JSON.stringify(buildTestAlert(true).channelsDelivered) === '["IN_APP","PUSH"]');
}
check('generic: nothing in src/ names the new exam', !/zssc|zenith/i.test(ui + dataSrc + read('services.ts')));

console.log(failures === 0 ? 'ALL FUTURE EXAM CHECKS PASSED' : failures + ' FAILED');
process.exit(failures === 0 ? 0 : 1);
