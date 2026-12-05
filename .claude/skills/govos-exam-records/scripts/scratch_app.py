"""Run app.py against a scratch copy of govos.db, so nothing touches the real database.

    python .claude/skills/govos-exam-records/scripts/scratch_app.py --serve        # API + built dist/ on :5055
    python .claude/skills/govos-exam-records/scripts/scratch_app.py --dir          # print the scratch dir only

importing app.py runs init_database() on the database next to the file it is loaded from, so the app is loaded
from a copy of app.py inside a scratch directory holding a backup of govos.db and a copy of dist/. The project
root stays on sys.path, so `tools.*` imports resolve to the real code. Other scripts import `load_app()`.
"""
import argparse, importlib.util, os, shutil, sqlite3, sys, tempfile

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), '..', '..', '..', '..'))
SCRATCH = os.path.join(tempfile.gettempdir(), 'govos-scratch-app')


def prepare(with_dist: bool = False) -> str:
    os.makedirs(SCRATCH, exist_ok=True)
    shutil.copy2(os.path.join(ROOT, 'app.py'), os.path.join(SCRATCH, 'app.py'))
    db = os.path.join(SCRATCH, 'govos.db')
    if os.path.exists(db):
        os.remove(db)
    src = sqlite3.connect('file:' + os.path.join(ROOT, 'govos.db') + '?mode=ro', uri=True)
    dst = sqlite3.connect(db)
    src.backup(dst)
    dst.close(); src.close()
    if with_dist:
        built = os.path.join(ROOT, 'dist')
        if not os.path.isdir(built):
            sys.exit('dist/ is missing: run `npm run build` first')
        shutil.rmtree(os.path.join(SCRATCH, 'dist'), ignore_errors=True)
        shutil.copytree(built, os.path.join(SCRATCH, 'dist'))
    return SCRATCH


def load_app():
    """app.py loaded from the scratch copy; its DB_FILE is the scratch database (asserted)."""
    prepare()
    if ROOT not in sys.path:
        sys.path.insert(0, ROOT)
    spec = importlib.util.spec_from_file_location('app', os.path.join(SCRATCH, 'app.py'))
    app = importlib.util.module_from_spec(spec)
    sys.modules['app'] = app
    spec.loader.exec_module(app)
    assert os.path.dirname(os.path.abspath(app.DB_FILE)) == os.path.abspath(SCRATCH), app.DB_FILE
    return app


if __name__ == '__main__':
    ap = argparse.ArgumentParser()
    ap.add_argument('--serve', action='store_true', help='run the API and the built frontend on PORT (default 5055)')
    ap.add_argument('--dir', action='store_true', help='prepare and print the scratch directory')
    a = ap.parse_args()
    if a.serve:
        prepare(with_dist=True)
        sys.path.insert(0, ROOT)
        os.environ.setdefault('PORT', '5055')
        import runpy
        runpy.run_path(os.path.join(SCRATCH, 'app.py'), run_name='__main__')
    else:
        print(prepare())
