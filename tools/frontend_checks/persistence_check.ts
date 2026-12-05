// Candidate data and application state are never silently lost, overwritten, downgraded or shown from a
// failed read. Each case is a defect reproduced before it was fixed:
//  * a corrupt or refused localStorage write lost the practice attempt (and the local sync was skipped);
//    a second save of one sitting added a duplicate; the server's rows replaced local ones field-for-field;
//  * the server's tracked-exam list (a new server's seeded SSC CGL, or one that missed an offline toggle)
//    replaced the browser's; server-side default preferences replaced the candidate's own;
//  * regenerated alerts kept "sent" times stamped by an earlier generator outside their own window;
//  * a slower, older registry load overwrote a newer one, and a failed load handed back [];
//  * a new candidate was shown two study modules as completed; a corrupt tick store dropped ticks silently;
//  * two sync clicks sent everything twice; a 413 from the scorecard reader read as "server unreachable".
// Run: npm run check:frontend
import './stub';
import { readFileSync } from 'node:fs';
import {
  applySyllabusRevisions, calendarDaysBetween, evaluatePostEligibility, examRegistryService, readStoredJson, storageService
} from '../../src/services';
import { ALL_EXAMS, IBPS_PO_EXAM, SSC_CGL_EXAM, UPSC_CSE_EXAM } from '../../src/data';
import type { CandidateNotification, Exam, MockAttemptRecord } from '../../src/types';

let failures = 0;
const check = (name: string, ok: boolean, detail = '') => {
  if (!ok) failures++;
  if (!ok || process.env.VERBOSE) console.log((ok ? 'PASS ' : 'FAIL ') + name + (detail ? ' :: ' + detail : ''));
};
const ls = (globalThis as any).localStorage;
const realSetItem = ls.setItem;
const refuse = (keyPart: string) => { ls.setItem = (k: string, v: string) => { if (k.includes(keyPart)) throw new Error('QuotaExceededError'); realSetItem(k, v); }; };
const allow = () => { ls.setItem = realSetItem; };
const calls: { url: string; body?: any; method?: string }[] = [];
let respond: (url: string, init?: any) => Promise<any> = async () => { throw new Error('offline'); };
(globalThis as any).fetch = (url: string, init?: any) => {
  calls.push({ url, method: init?.method, body: init?.body ? JSON.parse(init.body) : undefined });
  return respond(url, init);
};
const json = (body: any, status = 200) => Promise.resolve({ ok: status < 400, status, json: async () => body });
const quiet = <T,>(fn: () => T): T => { const w = console.warn; console.warn = () => {}; try { return fn(); } finally { console.warn = w; } };
const quietAsync = async <T,>(fn: () => Promise<T>): Promise<T> => { const w = console.warn; console.warn = () => {}; try { return await fn(); } finally { console.warn = w; } };

const att = (over: Partial<MockAttemptRecord> = {}): MockAttemptRecord => ({
  id: 'attempt-1', exam_id: SSC_CGL_EXAM.id, subject: 'Full Mock', score: 150, total_marks: 200, correct_count: 80,
  incorrect_count: 10, unattempted_count: 10, time_taken_seconds: 3000, attempted_at: '04/10/2026',
  userAnswers: { q1: 2 } as any, paperData: { id: 'p1' } as any, ...over
} as MockAttemptRecord);

(async () => {
  // ===================================================================== 1. practice attempts
  ls.clear();
  check('modules: a new candidate has completed nothing', JSON.stringify(storageService.getCompletedModules()) === '{}');

  calls.length = 0;
  let r = storageService.saveMockAttempt(att());
  r = storageService.saveMockAttempt(att({ score: 151 }));
  const kept = storageService.getMockAttempts();
  check('attempts: a second save of one sitting replaces, never duplicates', kept.length === 1 && kept[0].score === 151 && r.local);

  refuse('mock_attempts');
  calls.length = 0;
  const refused = quiet(() => storageService.saveMockAttempt(att({ id: 'attempt-2' })));
  allow();
  check('attempts: a refused local write says so', refused.local === false);
  check('attempts: ...the previous history is intact', storageService.getMockAttempts().map(a => a.id).join() === 'attempt-1');
  check('attempts: ...and the server copy is still sent', calls.some(c => c.url === '/api/sqlite/mock-attempts' && c.body?.id === 'attempt-2'));

  ls.setItem('govos_mock_attempts', '{broken');
  ls.setItem('govos_target_post_id', 'post-x');
  check('attempts: a corrupt store reads as empty', quiet(() => storageService.getMockAttempts()).length === 0);
  check('attempts: ...its text is kept aside, not lost', ls.getItem('govos_mock_attempts__corrupt') === '{broken');
  check('attempts: ...and unrelated keys are untouched', storageService.getTargetPost() === 'post-x');
  ls.setItem('govos_mock_attempts', JSON.stringify({ not: 'a list' }));
  check('attempts: a store of the wrong shape is not iterated as one', quiet(() => storageService.getMockAttempts(SSC_CGL_EXAM.id)).length === 0);

  ls.clear();
  storageService.saveMockAttempt(att({ localOnlyNote: 'mine' } as any));
  respond = (url) => url.startsWith('/api/sqlite/mock-attempts')
    ? json({ attempts: [{ id: 'attempt-1', exam_id: SSC_CGL_EXAM.id, score: 150, details: null }] }) : json({});
  const merged = (await storageService.loadMockAttemptsFromSQLite(SSC_CGL_EXAM.id))[0] as any;
  check('attempts: the server row is laid over the local one, keeping what only the browser holds',
    merged.localOnlyNote === 'mine' && merged.paperData?.id === 'p1' && merged.userAnswers?.q1 === 2, JSON.stringify(merged));

  // ===================================================================== 2. tracked exams
  ls.clear(); calls.length = 0;
  ls.setItem('govos_tracked_exams', '[]');
  respond = (url) => url === '/api/sqlite/tracked-exams' ? json({ tracked_exam_ids: [SSC_CGL_EXAM.id] }) : json({});
  let tracked = await storageService.loadTrackedExamsFromSQLite();
  check('tracked: the browser\'s empty list is not replaced by the server\'s', tracked.length === 0, tracked.join());
  check('tracked: ...the server is told instead', calls.some(c => c.body?.exam_id === SSC_CGL_EXAM.id && c.body?.is_tracked === false));
  ls.setItem('govos_tracked_exams', JSON.stringify([UPSC_CSE_EXAM.id]));
  calls.length = 0;
  tracked = await storageService.loadTrackedExamsFromSQLite();
  check('tracked: an exam tracked while offline survives the next start', tracked.join() === UPSC_CSE_EXAM.id);
  check('tracked: ...and is sent to the server', calls.some(c => c.body?.exam_id === UPSC_CSE_EXAM.id && c.body?.is_tracked === true));
  ls.clear();
  respond = (url) => url === '/api/sqlite/tracked-exams' ? json({ tracked_exam_ids: [UPSC_CSE_EXAM.id] }) : json({});
  check('tracked: a browser that never held a list adopts the server\'s', (await storageService.loadTrackedExamsFromSQLite()).join() === UPSC_CSE_EXAM.id);
  respond = async () => { throw new Error('offline'); };
  check('tracked: offline keeps the browser\'s list', (await storageService.loadTrackedExamsFromSQLite()).join() === UPSC_CSE_EXAM.id);

  // ===================================================================== 3. notification preferences
  ls.clear();
  const mine = { ...storageService.getNotificationPreferences(), eventSubscriptions: { ...storageService.getNotificationPreferences().eventSubscriptions, results: false } };
  ls.setItem('govos_notification_preferences', JSON.stringify(mine));
  respond = () => json({ user_id: 'u', channels: { inApp: true }, eventSubscriptions: { results: true } });
  check('prefs: the candidate\'s own preferences stand against the server\'s', (await storageService.loadNotificationPreferencesFromSQLite()).eventSubscriptions.results === false);
  ls.clear();
  respond = () => json({ user_id: 'u', stored: false });
  const none = await storageService.loadNotificationPreferencesFromSQLite();
  check('prefs: "nothing stored" is not adopted as a choice', none.eventSubscriptions.results === true && ls.getItem('govos_notification_preferences') === null);
  respond = () => json({ user_id: 'u', channels: { inApp: true }, eventSubscriptions: { results: false } });
  check('prefs: stored server preferences fill an empty browser', (await storageService.loadNotificationPreferencesFromSQLite()).eventSubscriptions.results === false);

  // ===================================================================== 4. notifications, on a controlled clock
  const realNow = Date.now;
  const at = (iso: string) => { Date.now = () => Date.parse(iso); };
  const close = UPSC_CSE_EXAM.dates.find(d => d.type === 'APPLICATION_CLOSE' && d.status !== 'SUPERSEDED' && !d.displayWhen)!;
  const closeMs = Date.parse(close.dateTimeStr.replace(' ', 'T'));
  const regen = (exams: Exam[] = [UPSC_CSE_EXAM]) => storageService.generatePersonalizedNotificationsForTrackedExams(exams);
  ls.clear();
  ls.setItem('govos_tracked_exams', JSON.stringify([UPSC_CSE_EXAM.id, SSC_CGL_EXAM.id]));
  respond = () => json({});
  // a stored alert from the earlier generator: a September "sent" time for a February deadline, and read
  const staleId = `notif-${UPSC_CSE_EXAM.id}-deadline-1d`;
  ls.setItem('govos_candidate_notifications', JSON.stringify([
    { id: staleId, examId: UPSC_CSE_EXAM.id, title: 'old', createdAt: '2026-09-26 10:00:00', isRead: true },
    { id: `notif-${UPSC_CSE_EXAM.id}-obsolete`, examId: UPSC_CSE_EXAM.id, title: 'gone', createdAt: '2026-01-01 00:00:00', isRead: false }
  ]));
  at(new Date(closeMs - 6 * 36e5).toISOString());
  const first = regen([UPSC_CSE_EXAM, SSC_CGL_EXAM]);
  const oneDay = first.find(n => n.id === staleId)!;
  check('alerts: a "sent" time outside the alert\'s own window is replaced', !!oneDay && oneDay.createdAt !== '2026-09-26 10:00:00', oneDay?.createdAt);
  check('alerts: ...its read state is kept', oneDay?.isRead === true);
  check('alerts: an alert no longer generated is not resurrected', !first.some(n => n.id.endsWith('-obsolete')));
  at(new Date(closeMs - 3 * 36e5).toISOString());
  const second = regen([UPSC_CSE_EXAM, SSC_CGL_EXAM]);
  check('alerts: a still-valid "sent" time survives regeneration', second.find(n => n.id === staleId)?.createdAt === oneDay.createdAt);
  check('alerts: regeneration adds no duplicates', new Set(second.map(n => n.id)).size === second.length && second.length === first.length,
    `${first.length} -> ${second.length}`);
  check('alerts: one exam\'s alerts never carry another\'s id', second.every(n => n.id.startsWith(`notif-${n.examId}-`)));
  const result = UPSC_CSE_EXAM.dates.find(d => d.type === 'RESULT' && !d.isTentative && !d.displayWhen);
  if (result) {
    const rMs = Date.parse(result.dateTimeStr.replace(' ', 'T'));
    at(new Date(rMs - 864e5).toISOString());
    check('alerts: a result due tomorrow is not "declared" today', !regen().some(n => n.id.endsWith('-result')));
    at(new Date(rMs + 864e5).toISOString());
    check('alerts: ...and is, once its date has passed', regen().some(n => n.id.endsWith('-result')));
  }
  Date.now = realNow;

  // ===================================================================== 5. registry loads
  const pending: Record<string, (v: any) => void> = {};
  respond = (url) => new Promise(res => { pending[`load${Object.keys(pending).length}`] = (body: any) => res({ ok: true, status: 200, json: async () => body }); });
  const exam = (id: string) => ({ ...ALL_EXAMS[0], id } as Exam);
  const a = examRegistryService.loadWithStatus();
  const b = examRegistryService.loadWithStatus();
  pending.load1({ exams: [exam('exam-new-b')] });
  const bDone = await b;
  pending.load0({ exams: [exam('exam-old-a')] });
  const aDone = await a;
  check('registry: the newer load stands when an older one finishes after it',
    bDone.status === 'FRESH' && aDone.status === 'SUPERSEDED' && examRegistryService.loaded().map(e => e.id).join() === 'exam-new-b',
    `${aDone.status}/${bDone.status}/${examRegistryService.loaded().map(e => e.id)}`);
  respond = async () => { throw new Error('aborted'); };
  const failed = await examRegistryService.loadWithStatus();
  check('registry: a failed or cancelled load keeps the last good list', failed.status === 'FAILED' && failed.exams.map(e => e.id).join() === 'exam-new-b');
  respond = () => json({ error: 'maintenance' });
  check('registry: a reply without a list is a failure, not an empty registry', (await examRegistryService.loadWithStatus()).exams.length === 1);
  respond = () => json({ exams: [exam('exam-new-c')] });
  check('registry: the next good load recovers', (await examRegistryService.loadWithStatus()).exams.map(e => e.id).join() === 'exam-new-c');

  // ===================================================================== 6. results, ticks, sync, scorecard
  ls.clear();
  const entry = { examId: SSC_CGL_EXAM.id, examType: 'GENERIC', marks: 120, category: 'UR', source: 'TYPED' } as any;
  check('results: a saved entry reports success', storageService.setResultEntry(entry, SSC_CGL_EXAM.id) === true);
  refuse('result_entry');
  const refusedEntry = quiet(() => storageService.setResultEntry({ ...entry, marks: 1 }, SSC_CGL_EXAM.id));
  allow();
  check('results: a refused save reports failure and keeps the previous entry',
    refusedEntry === false && storageService.getResultEntry(SSC_CGL_EXAM.id)?.marks === 120);

  ls.setItem('govos_completed_syllabus_topics', 'not json');
  respond = () => json({});
  const ticked = quiet(() => storageService.toggleCompletedTopic(SSC_CGL_EXAM.id, 't1'));
  check('ticks: a corrupt store no longer swallows the tick', ticked.t1 === true && storageService.getCompletedTopics(SSC_CGL_EXAM.id).t1 === true);
  check('ticks: ...the unreadable text was kept aside', ls.getItem('govos_completed_syllabus_topics__corrupt') === 'not json');
  check('readStoredJson: a missing key is the fallback, nothing written', readStoredJson('govos_absent', Array.isArray, ['x']).join() === 'x' && ls.getItem('govos_absent__corrupt') === null);

  calls.length = 0;
  let release!: () => void;
  respond = (url) => url === '/api/sqlite/sync-all' ? new Promise(res => { release = () => res({ ok: true, status: 200, json: async () => ({}) }); }) : json({});
  const s1 = storageService.syncAllToSQLite();
  const s2 = storageService.syncAllToSQLite();
  await new Promise(res => setTimeout(res, 0));
  release();
  const [r1, r2] = await Promise.all([s1, s2]);
  check('sync: two clicks while one sync runs send it once', calls.filter(c => c.url === '/api/sqlite/sync-all').length === 1 && r1 === r2);
  respond = () => Promise.resolve({ ok: false, status: 500, json: async () => ({}) });
  const failedSync = await storageService.syncAllToSQLite();
  check('sync: a server error is not reported as offline', !failedSync.success && /reachable but returned error/.test(failedSync.message), failedSync.message);

  respond = () => Promise.resolve({ ok: false, status: 413, json: async () => { throw new SyntaxError('not json'); } });
  const big = await storageService.parseResultDocument({ name: 'x.pdf', arrayBuffer: async () => new ArrayBuffer(4) } as any, SSC_CGL_EXAM.id);
  check('scorecard: a 413 is "too large", not "server unreachable"', big.ok === false && big.reason === 'FILE_TOO_LARGE', String(big.reason));

  // The syllabus revisions the page applies are a merge over the seed, never a replacement by nothing.
  check('revisions: no revisions leaves the seed as it is', applySyllabusRevisions(SSC_CGL_EXAM, []) === SSC_CGL_EXAM);

  const mainSrc = readFileSync('src/main.tsx', 'utf8');
  check('report: a second click while a report is on its way does not file it twice',
    mainSrc.includes('if (!reportModalData || reportSendingRef.current) return;'));

  // A track the browser refused is not shown as made, the server is not told, and the shell is told once.
  {
    ls.removeItem('govos_tracked_exams');
    calls.length = 0;
    const heard: string[] = [];
    const g = globalThis as any;
    const hadDispatch = g.window && g.window.dispatchEvent;
    if (g.window) g.window.dispatchEvent = (e: any) => { heard.push(e.type); return true; };
    refuse('govos_tracked_exams');
    const after = await quietAsync(() => storageService.toggleTrackExam(SSC_CGL_EXAM.id));
    allow();
    if (g.window) g.window.dispatchEvent = hadDispatch;
    check('tracking: a refused save leaves the list unchanged', after.length === 0, JSON.stringify(after));
    check('tracking: a refused save is not sent to the server', !calls.some(c => c.url.includes('tracked-exams')));
    check('tracking: a refused save is announced to the shell', heard.includes('govos:storage-refused'), heard.join());
  }

  // A tick the browser refused is not shown and not sent.
  {
    calls.length = 0;
    refuse('govos_completed_syllabus_topics');
    const tick = quiet(() => storageService.toggleCompletedTopic(UPSC_CSE_EXAM.id, 'refused-topic'));
    allow();
    check('ticks: a refused tick is not shown as made', !tick['refused-topic']);
    check('ticks: a refused tick is not sent to the server', !calls.some(c => JSON.stringify(c.body || '').includes('refused-topic')));
  }

  // A corrupt store is set aside, never overwritten by the next save (F7). A corrupt report queue read as []
  // and the next queued report replaced every report in it.
  {
    ls.clear();
    respond = async () => { throw new Error('offline'); };
    ls.setItem('govos_pending_reports', '[{broken');
    const r = await quietAsync(() => storageService.submitReport({ entityType: 'EXAM', entityId: 'x', description: 'wrong date' }));
    check('corrupt store: a queued report still queues', r.queued === true);
    check('corrupt store: ...and the corrupt queue is kept aside, not lost', ls.getItem('govos_pending_reports__corrupt') === '[{broken');
    ls.setItem('govos_candidate_profile', 'null');
    check('corrupt store: a profile of the wrong shape reads as none', quiet(() => storageService.getProfile()) === null);
    ls.setItem('govos_user_interactions', '{"not":"a list"}');
    check('corrupt store: interactions of the wrong shape read as none', quiet(() => storageService.getUserInteractions()).length === 0);
  }

  // Exam and resource bookmarks are two lists. They shared one key, so each held the other's ids.
  {
    ls.clear();
    ls.setItem('govos_bookmarked_resources', JSON.stringify(['exam-a-2026', 'res-one']));
    check('bookmarks: exam ids in the old shared list are read as exam bookmarks', JSON.stringify(storageService.getBookmarkedExams()) === '["exam-a-2026"]');
    check('bookmarks: ...and are not resources', JSON.stringify(storageService.getBookmarkedResourceIds()) === '["res-one"]');
    storageService.toggleBookmarkExam('exam-b-2026');
    check('bookmarks: an exam bookmark is saved under its own key', JSON.stringify(JSON.parse(ls.getItem('govos_bookmarked_exams'))) === '["exam-a-2026","exam-b-2026"]');
    check('bookmarks: ...leaving the resource list as it was', JSON.stringify(storageService.getBookmarkedResourceIds()) === '["res-one"]');
    calls.length = 0;
    refuse('govos_bookmarked_resources');
    const refusedRes = quiet(() => storageService.toggleResourceBookmark({ id: 'res-two', title: 't', type: 'PDF', url: 'u' }));
    allow();
    check('bookmarks: a refused resource bookmark is not shown as made', !refusedRes.includes('res-two'));
    check('bookmarks: ...and not sent', !calls.some(c => c.url === '/api/sqlite/bookmarks'));
  }

  // The browser's bookmark list wins over the server's; the union brought back one removed offline (F9).
  {
    ls.clear();
    ls.setItem('govos_bookmarked_resources', JSON.stringify(['res-one']));
    calls.length = 0;
    respond = (url, init) => url === '/api/sqlite/bookmarks' && !init?.method ? json({ resource_ids: ['res-one', 'res-removed-offline'] }) : json({});
    const ids = await storageService.loadBookmarksFromSQLite();
    check('bookmarks: one removed offline does not come back', JSON.stringify(ids) === '["res-one"]', JSON.stringify(ids));
    check('bookmarks: ...and the server is told it was removed', calls.some(c => c.method === 'POST' && c.body?.resource_id === 'res-removed-offline' && c.body?.is_bookmarked === false));
    ls.clear();
    const adopted = await storageService.loadBookmarksFromSQLite();
    check('bookmarks: a browser with no list adopts the server\'s', JSON.stringify(adopted) === '["res-one","res-removed-offline"]', JSON.stringify(adopted));
    respond = async () => { throw new Error('offline'); };
  }

  // Practice history is capped per exam; one exam's attempts pushed another's out, and its server copy was cut
  // off again on every load (F10).
  {
    ls.clear();
    respond = async () => { throw new Error('offline'); };
    for (let i = 0; i < 50; i++) storageService.saveMockAttempt(att({ id: `ssc-${i}` }));
    respond = (url) => url.startsWith('/api/sqlite/mock-attempts')
      ? json({ attempts: [{ id: 'ibps-server-only', exam_id: IBPS_PO_EXAM.id, score: 60, total_marks: 100 }] }) : json({});
    const ibps = await storageService.loadMockAttemptsFromSQLite(IBPS_PO_EXAM.id);
    check('attempts: another exam\'s server history survives 50 of this exam\'s', ibps.map(a => a.id).join() === 'ibps-server-only', ibps.map(a => a.id).join());
    respond = async () => { throw new Error('offline'); };
    storageService.saveMockAttempt(att({ id: 'ssc-50' }));
    check('attempts: ...and a 51st attempt of this exam does not push it out', storageService.getMockAttempts(IBPS_PO_EXAM.id).length === 1
      && storageService.getMockAttempts(SSC_CGL_EXAM.id).length === 50 && storageService.getMockAttempts(SSC_CGL_EXAM.id)[0].id === 'ssc-50');
  }

  // Every countdown is one calendar-day rule: a deadline on 11 Dec 23:59 is 7 days away all of 4 Dec.
  {
    const close = new Date('2026-12-11T23:59:00').getTime();
    const days = ['2026-12-04T00:30:00', '2026-12-04T10:00:00', '2026-12-04T23:30:00'].map(t => calendarDaysBetween(new Date(t).getTime(), close));
    check('countdown: calendar days, whatever the hour', days.every(d => d === 7), days.join());
  }

  // An empty date of birth is no age, not age 0 ("Underage: 0 yrs" on every post).
  {
    const v = evaluatePostEligibility({ ...SSC_CGL_EXAM.posts[0] }, { dateOfBirth: '', degree: '', branch: '', percentage: 0, category: 'GENERAL', gender: 'Male', domicileState: '', nationality: 'INDIAN' }, SSC_CGL_EXAM.crucialEligibilityDate || '2026-08-01', SSC_CGL_EXAM);
    check('eligibility: no date of birth leaves age undetermined', v.ageStatus === 'UNKNOWN' && !/Underage: 0/.test(v.reason), v.ageStatus);
  }

  if (failures) { console.log(`\n${failures} persistence check(s) failed`); process.exit(1); }
  console.log('persistence: all checks passed');
})();
