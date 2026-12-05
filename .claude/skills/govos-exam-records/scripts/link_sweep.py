"""Check every link in every exam record with app.py's own checker (on a scratch database).

    npm run export:authored
    python .claude/skills/govos-exam-records/scripts/link_sweep.py                 # every exam
    python .claude/skills/govos-exam-records/scripts/link_sweep.py exam-ibps-po-2026

Authored exams come from exam_data/authored_exams.json, machine-built ones from the scratch copy of
exam_registry. A link that fails is re-tried twice before it is reported: government hosts are intermittent.
A URL quoted inside prose can end in ')' or ']' -- check such an entry by hand before calling it broken.
"""
import collections, json, os, re, sqlite3, sys
from concurrent.futures import ThreadPoolExecutor

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from scratch_app import ROOT, load_app  # noqa: E402

URL = re.compile(r'https?://[^\s"\'<>`\]]+')


def urls_of(obj, out):
    if isinstance(obj, dict):
        for v in obj.values():
            urls_of(v, out)
    elif isinstance(obj, list):
        for v in obj:
            urls_of(v, out)
    elif isinstance(obj, str):
        out.update(u.rstrip('.,;') for u in URL.findall(obj))


def main(only):
    app = load_app()
    exams = {}
    data = json.load(open(os.path.join(ROOT, 'exam_data', 'authored_exams.json'), encoding='utf-8'))
    for e in (data.get('exams', data) if isinstance(data, dict) else data):
        exams[e['id']] = e
    db = sqlite3.connect('file:' + app.DB_FILE + '?mode=ro', uri=True)
    cols = [r[1] for r in db.execute('PRAGMA table_info(exam_registry)')]
    for row in db.execute('SELECT * FROM exam_registry'):
        rec = dict(zip(cols, row))
        blob = next((rec[c] for c in cols if 'json' in c and rec[c]), None)
        if blob:
            e = json.loads(blob)
            exams[e.get('id', rec.get('exam_id'))] = e
    if only:
        exams = {k: v for k, v in exams.items() if k in only}
    per = {}
    for eid, e in exams.items():
        s = set(); urls_of(e, s)
        per[eid] = {u for u in s if '.' in u.split('/')[2]}
    every = sorted(set().union(*per.values())) if per else []

    def check(u):
        r = {}
        for _ in range(3):
            r = app._check_one_link(u)
            if r.get('status') in ('HEALTHY', 'REDIRECT'):
                break
        return r

    with ThreadPoolExecutor(12) as ex:
        res = dict(zip(every, ex.map(check, every)))
    bad_total = 0
    for eid, us in per.items():
        c = collections.Counter(res[u].get('status') for u in us)
        bad = sorted((res[u].get('status'), res[u].get('httpCode'), u) for u in us if res[u].get('status') not in ('HEALTHY', 'REDIRECT'))
        bad_total += len(bad)
        print(f'{eid}: {len(us)} links {dict(c)}')
        for s, code, u in bad:
            print(f'   {s:11} {code} {u[:160]}')
    print(f'\n{len(every)} distinct links, {bad_total} not opening after 3 tries')


if __name__ == '__main__':
    main(set(sys.argv[1:]))
