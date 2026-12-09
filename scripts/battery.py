"""客观题测试集：12 题，自动判分。用法: battery.py <model_path> <alias>"""
import json, os, re, subprocess, sys, time
import urllib.request
sys.path.insert(0, r'C:\KVMem\tmp')
import tune

MODEL, ALIAS = sys.argv[1], sys.argv[2]
if len(sys.argv) > 3 and sys.argv[3] == 'start':
    cfg = dict(tune.BASE)
    cfg.update(dict(Budget=24576, Reserve=3072, SinkTokens=8192, RecentTokens=2048,
                    Prefill=512, HostMiB=2048, VramReserveMiB=256, MtpDrafts=2,
                    Headroom=1024, PhysReserve=512))
    tune.kill_server()
    a_ = tune.build_args(cfg)
    a_[a_.index(tune.MODEL)] = MODEL
    a_[a_.index('kvmem-qwen4-iq3xxs')] = ALIAS
    _log = open(r'C://KVMem//tmp//server_%s.log' % ALIAS, 'w', encoding='utf-8', errors='replace')
    _p = subprocess.Popen(a_, cwd=tune.ROOT, stdout=_log, stderr=subprocess.STDOUT,
                          creationflags=subprocess.CREATE_NO_WINDOW)
    r_ = tune.wait_ready()
    print('server ready in %.0fs (pid %d)' % (r_ or -1, _p.pid))
URL = 'http://127.0.0.1:18200/v1/chat/completions'


def call(msgs, maxtok, extra=None, temp=0.2):
    body = {'model': ALIAS, 'messages': msgs, 'max_tokens': maxtok, 'temperature': temp}
    if extra:
        body.update(extra)
    req = urllib.request.Request(URL, data=json.dumps(body).encode(),
                                 headers={'Content-Type': 'application/json'})
    t = time.time()
    with urllib.request.urlopen(req, timeout=1800) as r:
        d = json.loads(r.read().decode())
    return d, time.time() - t


def ask(prompt, maxtok=600, extra=None):
    d, dt = call([{'role': 'user', 'content': prompt}], maxtok, extra)
    return (d['choices'][0]['message'].get('content') or ''), dt, d['usage']['completion_tokens']


def run_code(code, cases):
    ns = {}
    exec(code, ns)
    fn = ns.get('solve')
    if fn is None:
        raise ValueError('no solve()')
    return all(fn(a) == b for a, b in cases)


def block(txt):
    m = re.findall(r'```(?:python)?\n(.*?)```', txt, re.S)
    return m[0] if m else txt


results = []


def check(name, ok, detail=''):
    results.append({'task': name, 'pass': bool(ok), 'detail': detail[:120]})
    print('%-22s %s  %s' % (name, 'PASS' if ok else 'FAIL', detail[:90].replace('\n', ' ')))


# 1 工程数学
a, dt, ct = ask('甲管单独注满水池需 6 小时，乙管需 4 小时。两管同时开，几小时注满？只给数字（小时），保留一位小数。')
check('01_math_work', '2.4' in a.replace(' ', ''), a[:40])

# 2 鸡兔同笼
a, dt, ct = ask('笼中鸡兔共 35 头、94 只脚。鸡几只、兔几只？格式：鸡=X,兔=Y')
nums = re.findall(r'\d+', a)
check('02_math_chicken', nums[:2] == ['23', '12'], a[:40])

# 3 逻辑推理
a, dt, ct = ask('三人中只有一人说真话。甲说：乙在说谎。乙说：丙在说谎。丙说：甲和乙都在说谎。谁说了真话？只答姓名。')
check('03_logic_truth', '乙' in a and '甲' not in a.split('乙')[0][-3:], a[:60])

# 4 代码：偶数平方
a, dt, ct = ask('写 Python 函数 solve(nums)，返回列表内所有偶数的平方，按升序。只输出代码块，函数名必须是 solve。')
ok = False
try:
    ok = run_code(block(a), [([1, 2, 3, 4], [4, 16]), ([], []), ([5, 7], []), ([-2, 3, 0], [0, 4])])
except Exception as e:
    ok = False
check('04_code_even_square', ok)

# 5 代码：二分查找修复
buggy = '''def solve(arr, target):
    lo, hi = 0, len(arr)
    while lo < hi:
        mid = (lo + hi) // 2
        if arr[mid] < target:
            lo = mid
        else:
            hi = mid
    return lo'''
a, dt, ct = ask('下面这个二分查找有死循环 bug，请修好并只输出完整代码块（函数名保持 solve，返回第一个 >= target 的下标，找不到返回 len(arr)）：\n' + buggy)
ok = False
try:
    ns = {}
    exec(block(a), ns)
    f = ns['solve']
    ok = (f([1, 3, 5], 3) == 1 and f([1, 3, 5], 4) == 2 and f([], 1) == 0
          and f([2], 3) == 1 and f([1, 3, 5], 0) == 0 and f([1, 3, 5], 9) == 3)
except Exception:
    ok = False
check('05_code_bisect_fix', ok)

# 6 严格格式指令
a, dt, ct = ask('只输出三行，每行一个英文单词，依次是：red / green / blue 的中文拼音（小写，不加声调、不加标点、不要解释）。')
lines = [x.strip() for x in a.strip().splitlines() if x.strip()]
check('06_instruction_format', lines == ['hong', 'lv', 'lan'] or lines == ['hongse', 'lvse', 'lanse'], str(lines[:3]))

# 7 JSON 严格输出
a, dt, ct = ask('输出一个 JSON 对象，恰好含三个键：name（字符串 "kvmem"）、size_gib（数字 12.47）、ready（布尔 true）。不要任何解释。')
ok = False
try:
    s = a[a.index('{'):a.rindex('}') + 1]
    o = json.loads(s)
    ok = o == {'name': 'kvmem', 'size_gib': 12.47, 'ready': True}
except Exception:
    pass
check('07_json_strict', ok, a[:60])

# 8 知识
a, dt, ct = ask('世界最长河流是哪条？它最终注入哪个海？用一句话回答，两个名称都要出现。')
check('08_knowledge_geo', ('尼罗' in a or '亚马逊' in a) and ('地中海' in a or '大西洋' in a), a[:60])

# 9 翻译（专业术语）
a, dt, ct = ask('把这句话翻译成英文，只输出译文：量化后的专家权重在推理时需要按需从磁盘加载。')
low = a.lower()
check('09_translate', ('quantiz' in low) and ('expert' in low) and ('disk' in low or 'ssd' in low), a[:80])

# 10 长文召回 8K
para = '华中科技大学位于湖北省武汉市洪山区珞喻路1037号，是一所以工科见长的研究型大学，校园绿化率高。'
needle = '签到口令：紫竹 4471。'
ctx = (para * 110) + needle + (para * 6)
a, dt, ct = ask(ctx + '\n\n请只回答上文的签到口令（四个字+四位数字）。', 120)
check('10_recall_8k', ('紫竹' in a) and ('4471' in a), a[:50])

# 11 工具调用
tools = [{'type': 'function', 'function': {'name': 'run_command', 'description': '执行 shell 命令',
          'parameters': {'type': 'object', 'properties': {'command': {'type': 'string'}}, 'required': ['command']}}}]
d, dt = call([{'role': 'system', 'content': '可调用工具。'}, {'role': 'user', 'content': '统计当前目录下 .py 文件有多少行'}], 300, {'tools': tools, 'tool_choice': 'auto'})
tc = d['choices'][0].get('message', {}).get('tool_calls') or []
ok = bool(tc) and tc[0]['function']['name'] == 'run_command'
check('11_tool_call', ok, json.dumps(tc, ensure_ascii=False)[:80])

# 12 长链推理（多步，可自动判分）
a, dt, ct = ask('一个数加上 7，乘以 3，减去 5，再除以 2，结果是 20。这个数是多少？只给数字。', 200)
nums = re.findall(r'-?\d+', a)
check('12_math_chain', nums and nums[-1] == '8', a[:40])

score = sum(1 for r in results if r['pass'])
print('\n=== %s: %d/%d ===' % (ALIAS, score, len(results)))
json.dump({'model': ALIAS, 'score': score, 'total': len(results), 'results': results},
          open(r'C:\KVMem\tmp\battery_%s.json' % ALIAS, 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
