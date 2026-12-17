#!/usr/bin/env python3
"""問題データ（index.html の D・SG・FIG）に、よくあるミスがないか調べる。
問題を追加・修正したら、コミットする前に実行する。GitHub でも自動で実行される。
使い方: python3 tools/check.py

調べること
  1. 問題番号が 1 から順に、飛びや重なりなく並んでいるか（コラムは 0）
  2. 同じ科目の中で、テーマ（問題の見出し）が重なっていないか
     （「解けた！」などの記録はテーマで覚えているので、重なると記録が混ざる）
  3. 問題文・解説の中の「番号「テーマ」」という参照が、その問題の今の番号と合っているか
  4. 選択式の問題に選択肢が2つ以上あるか、問題文・解答・解説が空でないか
  5. 単元（SG）の番号が範囲内か
  6. 図（FIG）の名前が、どれかの問題のテーマと合っているか
  7. 教師用ページが、生徒用ページから作り直されて最新になっているか
  8. ページの JavaScript に書き間違い（文法の誤り）がないか（Node.js が入っているときだけ）
"""
import json, re, pathlib, subprocess, sys

root = pathlib.Path(__file__).resolve().parent.parent
s = (root / 'index.html').read_text(encoding='utf-8')
errors = []

def load(name):
    m = re.search(rf'^const {name}=(\[.*?\]);$', s, re.M)
    if not m:
        sys.exit(f'index.html の中に const {name}=[...]; が見つかりません')
    try:
        return json.loads(m.group(1))
    except json.JSONDecodeError as e:
        sys.exit(f'{name} のデータの書き方がおかしいです（{e}）')

D = load('D')
SG = load('SG')
# 列: 0科目 1編 2章 3節 4単元 5形式 6テーマ 7問題文 8選択肢 9解答 10解説 11分野 12単元番号 13問題番号 14難易度
COLUMN = 'コラム'

def name(r):
    return f'No.{r[13]}「{r[6]}」' if r[13] else f'コラム「{r[6]}」'

# 0. 列の数
for i, r in enumerate(D):
    if len(r) != 15:
        errors.append(f'{i + 1} 行目のデータの項目数が {len(r)} 個です（15 個のはず）: {r[:7]}')
D = [r for r in D if len(r) == 15]

# 1. 問題番号
nos = [r[13] for r in D if r[5] != COLUMN]
for k, n in enumerate(nos, 1):
    if n != k:
        errors.append(f'問題番号が順に並んでいません: {k} 番目の問題が No.{n} になっています（「{[r for r in D if r[5] != COLUMN][k - 1][6]}」）')
        break
for r in D:
    if r[5] == COLUMN and r[13] != 0:
        errors.append(f'コラムの番号は 0 のはずです: {name(r)}')

# 2. テーマの重なり
seen = {}
for r in D:
    k = (r[0], r[6])
    if k in seen:
        errors.append(f'{r[0]} の中でテーマが重なっています: {name(seen[k])} と {name(r)}')
    seen[k] = r

# 3. 参照番号
no_of = {}
for r in D:
    no_of.setdefault(r[6], set()).add(r[13])
for r in D:
    for f, label in ((7, '問題文'), (9, '解答'), (10, '解説')):
        for n, t in re.findall(r'(\d+)「([^」]+)」', r[f]):
            if t in no_of and int(n) not in no_of[t]:
                now = '・'.join(str(x) for x in sorted(no_of[t]))
                errors.append(f'{name(r)} の{label}の参照が古いです: {n}「{t}」→ 今は {now}')

# 4. 中身が空でないか
for r in D:
    if not r[6]:
        errors.append(f'テーマが空です: No.{r[13]}')
    if r[5] == COLUMN:
        continue
    for f, label in ((7, '問題文'), (9, '解答'), (10, '解説')):
        if not str(r[f]).strip():
            errors.append(f'{name(r)} の{label}が空です')
    if r[5] == '選択' and len(r[8]) < 2:
        errors.append(f'{name(r)} は選択式なのに選択肢が {len(r[8])} 個です')
    if r[14] not in (0, 1, 2, 3):
        errors.append(f'{name(r)} の難易度が {r[14]} になっています（0〜3 のはず）')

# 5. 単元番号
for r in D:
    if not (isinstance(r[12], int) and 0 <= r[12] < len(SG)):
        errors.append(f'{name(r)} の単元番号 {r[12]} が範囲外です（0〜{len(SG) - 1}）')

# 6. 図の名前
m = re.search(r'^const FIG=\{\n(.*?)^\};', s, re.M | re.S)
if m:
    for key in re.findall(r'^"([^"]+)":', m.group(1), re.M):
        if key.split('#')[0] not in no_of:
            errors.append(f'図「{key}」に合うテーマの問題がありません（テーマ名を変えたときは図の名前も変える）')
else:
    errors.append('index.html の中に const FIG={ ... }; が見つかりません')

# 7. 教師用ページ
r = subprocess.run([sys.executable, str(root / 'tools' / 'build_teacher.py'), '--check'],
                   capture_output=True, text=True)
if r.returncode != 0:
    errors.append((r.stderr or r.stdout).strip())

# 8. JavaScript の文法
import shutil, tempfile
if shutil.which('node'):
    for page in ('index.html', 'teacher/index.html', 'sw.js'):
        text = (root / page).read_text(encoding='utf-8')
        js = text if page.endswith('.js') else '\n;\n'.join(re.findall(r'<script>(.*?)</script>', text, re.S))
        with tempfile.NamedTemporaryFile('w', suffix='.js', delete=False, encoding='utf-8') as f:
            f.write(js)
        r = subprocess.run(['node', '--check', f.name], capture_output=True, text=True)
        pathlib.Path(f.name).unlink()
        if r.returncode != 0:
            lines = r.stderr.splitlines()
            err = next((l for l in lines if 'Error' in l), '')
            code = lines[1].strip()[:80] if len(lines) > 1 else ''
            errors.append(f'{page} の JavaScript に書き間違いがあります: {err}（該当箇所: {code}）')
else:
    print('（Node.js がないので、JavaScript の文法は調べませんでした）')

n_q = len(nos)
n_c = len(D) - n_q
if errors:
    print(f'見つかった問題: {len(errors)} 件\n')
    for e in errors:
        print('・' + e)
    sys.exit(1)
print(f'問題なし（問題 {n_q} 題・コラム {n_c} 本）')
