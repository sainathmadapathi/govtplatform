"""AGENTS.md, README.md and the exam-records skill are held to the code, and the always-loaded files to a budget.

CLAUDE.md only imports AGENTS.md, which Claude Code loads into every session, so its size is a cost paid on every
turn; the full design record is docs/DESIGN.md, read on demand. These tests fail when one of the three short
documents names a file, an npm script, an identifier or an exam the code no longer has, or when it outgrows its
budget -- which is what "maintained properly" means for them.
"""
import json
import os
import re
import unittest

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), '..', '..'))
SKILL = '.claude/skills/govos-exam-records/SKILL.md'
SHORT_DOCS = ['AGENTS.md', 'README.md', SKILL]
BUDGET = {'CLAUDE.md': 1_500, 'AGENTS.md': 12_000, SKILL: 12_000, 'README.md': 10_000}
GENERATED = ('exam_data/', 'dist/')          # built by npm scripts; absent from a fresh clone


def read(rel):
    with open(os.path.join(ROOT, rel), encoding='utf-8') as fh:
        return fh.read()


def inline_code(text):
    """Every `inline code` span outside fenced blocks."""
    text = re.sub(r'```.*?```', '', text, flags=re.S)
    return re.findall(r'`([^`\n]+)`', text)


def register_ids():
    """The ids of the exams in ALL_EXAMS, read from src/data.ts."""
    src = read('src/data.ts')
    names = re.search(r'export const ALL_EXAMS: Exam\[\] = \[(.*?)\];', src, re.S).group(1)
    ids = []
    for name in re.findall(r'[A-Z0-9_]+', names):
        m = re.search(r'export const ' + name + r': Exam = \{\s*id: (?:\'([^\']+)\'|([A-Z0-9_]+))', src)
        if m.group(1):
            ids.append(m.group(1))
        else:                                   # an id held in a constant (JEE27_EXAM_ID)
            ids.append(re.search(r'const ' + m.group(2) + r" = '([^']+)'", src).group(1))
    return ids


def code_corpus():
    parts = []
    for base, _, files in os.walk(ROOT):
        rel = os.path.relpath(base, ROOT).replace(os.sep, '/')
        if rel.startswith(('node_modules', '.git', 'dist', '.claude/worktrees', 'exam_data', 'scratch')):
            continue
        for f in files:
            if f.endswith(('.ts', '.tsx', '.py', '.mjs')):
                with open(os.path.join(base, f), encoding='utf-8', errors='ignore') as fh:
                    parts.append(fh.read())
    return '\n'.join(parts)


class AgentDocs(unittest.TestCase):

    def test_claude_md_only_imports_the_short_guide(self):
        text = read('CLAUDE.md')
        self.assertIn('@AGENTS.md', text)
        self.assertNotIn('\n## ', text, 'CLAUDE.md must stay an import, not grow its own sections')

    def test_budgets(self):
        for rel, limit in BUDGET.items():
            size = len(read(rel).encode('utf-8'))
            self.assertLessEqual(size, limit, f'{rel} is {size} bytes; budget {limit}. Move detail to docs/DESIGN.md.')

    def test_the_design_record_is_where_the_guide_links(self):
        self.assertTrue(os.path.exists(os.path.join(ROOT, 'docs', 'DESIGN.md')))
        headings = {re.sub(r'^#+\s*', '', l).strip() for l in read('docs/DESIGN.md').split('\n') if re.match(r'^#{1,6}\s', l)}
        wanted = set(re.findall(r'\{\{doc:([^}]+)\}\}', read('tools/docs/guide_text.py'))) - {'Heading'}
        self.assertEqual(sorted(wanted - headings), [], 'guide_text.py links to docs/DESIGN.md headings that do not exist')

    def test_skill_frontmatter(self):
        text = read(SKILL)
        front = re.match(r'---\n(.*?)\n---\n', text, re.S)
        self.assertIsNotNone(front, 'the skill needs YAML frontmatter')
        self.assertRegex(front.group(1), r'(?m)^name: govos-exam-records$')
        self.assertRegex(front.group(1), r'(?m)^description: .{60,}')

    def test_the_exam_tables_match_the_register(self):
        ids = set(register_ids())
        for rel in ('AGENTS.md', 'README.md'):
            listed = set(re.findall(r'`(exam-[a-z0-9-]+)`', read(rel)))
            self.assertEqual(listed, ids, f'{rel} lists {sorted(listed ^ ids)} differently from ALL_EXAMS')

    def test_named_paths_exist(self):
        names = set()
        for base, dirs, files in os.walk(ROOT):
            dirs[:] = [d for d in dirs if d not in ('node_modules', '.git', 'worktrees')]
            names.update(files)
        missing = []
        for rel in SHORT_DOCS + ['CLAUDE.md']:
            for span in inline_code(read(rel)) + re.findall(r'@([\w./-]+\.md)', read(rel)):
                path = span.strip().split(' ')[0]
                if not re.fullmatch(r'[\w.\-/]+(\.(md|py|ts|tsx|mjs|json|html|txt|example)|/)', path):
                    continue
                if path.startswith(('/', 'http', '..')) or path.startswith(GENERATED):
                    continue
                if re.match(r'[a-z0-9-]+(\.[a-z0-9-]+)+/', path):      # a web address ("ibps.in/…"), not a repo path
                    continue
                # a bare file name ("plain.json") names a file somewhere in the repo; a path names that path
                found = os.path.exists(os.path.join(ROOT, path)) if '/' in path else path in names
                if not found:
                    missing.append(f'{rel}: {path}')
        self.assertEqual(missing, [], 'named in the docs but not in the repository')

    def test_npm_scripts_exist(self):
        scripts = set(json.loads(read('package.json'))['scripts'])
        for rel in SHORT_DOCS:
            for name in re.findall(r'npm run ([\w:.-]+)', read(rel)):
                self.assertIn(name, scripts, f'{rel} runs `npm run {name}`, which package.json does not define')

    def test_named_identifiers_exist(self):
        corpus = code_corpus()
        commands = {'curl', 'node', 'python', 'pytest', 'npm', 'npx', 'git', 'pypdfium2', 'esbuild'}
        missing = []
        for rel in SHORT_DOCS:
            for span in inline_code(read(rel)):
                ident = span.strip()
                if not re.fullmatch(r'[A-Za-z_][A-Za-z0-9_]{3,}(\.[A-Za-z_][A-Za-z0-9_]+)?', ident) or ident in commands:
                    continue
                last = ident.split('.')[-1]
                if not re.search(r'\b' + re.escape(last) + r'\b', corpus):
                    missing.append(f'{rel}: `{ident}`')
        self.assertEqual(missing, [], 'named in the docs but defined or used by no source file')


if __name__ == '__main__':
    unittest.main()
