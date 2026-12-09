"""难题集：8 题，尽量自动判分。用法: hard.py <model_path> <alias> [start]"""
import json, re, subprocess, sys, time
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
    aa = tune.build_args(cfg)
    aa[aa.index(tune.MODEL)] = MODEL
    aa[aa.index('kvmem-qwen4-iq3xxs')] = ALIAS
    lg = open(r'C:\KVMem\tmp\server_%s.log' % ALIAS, 'w', encoding='utf-8', errors='replace')
    pp = subprocess.Popen(aa, cwd=tune.ROOT, stdout=lg, stderr=subprocess.STDOUT,
                          creationflags=subprocess.CREATE_NO_WINDOW)
    print('ready %.0fs' % (tune.wait_ready() or -1))

URL = 'http://127.0.0.1:18200/v1/chat/completions'


def ask(prompt, maxtok=1200, temp=0.2):
    body = {'model': ALIAS, 'messages': [{'role': 'user', 'content': prompt}],
            'max_tokens': maxtok, 'temperature': temp}
    req = urllib.request.Request(URL, data=json.dumps(body).encode(),
                                 headers={'Content-Type': 'application/json'})
    t = time.time()
    with urllib.request.urlopen(req, timeout=1800) as r:
        d = json.loads(r.read().decode())
    return (d['choices'][0]['message'].get('content') or ''), time.time() - t, d['usage']['completion_tokens']


def blk(t):
    m = re.findall(r'```(?:python)?\n(.*?)```', t, re.S)
    return m[0] if m else t


res = []


def mark(name, ok, detail=''):
    res.append({'task': name, 'pass': bool(ok), 'detail': detail[:150]})
    print('%-20s %s  %s' % (name, 'PASS' if ok else 'FAIL', detail[:80].replace('\n', ' ')))


# H1 容斥原理
a, dt, ct = ask('1 到 1000 中，不能被 2、3、5 中任何一个整除的整数有多少个？只给数字。', 400)
nums = re.findall(r'\d+', a)
mark('H1_inclusion', nums and nums[-1] == '266', a[:50])

# H2 LIS O(n log n)
a, dt, ct = ask('写 Python 函数 solve(nums) 返回最长严格递增子序列长度，要求 O(n log n)。只输出代码块，函数名 solve。', 1200)
ok = False
try:
    ns = {}
    exec(blk(a), ns)
    f = ns['solve']
    ok = (f([10, 9, 2, 5, 3, 7, 101, 18]) == 4 and f([]) == 0 and f([1]) == 1
          and f([7, 7, 7]) == 1 and f([1, 2, 3, 4]) == 4)
except Exception:
    pass
mark('H2_lis_nlogn', ok)

# H3 LRU 缓存
a, dt, ct = ask('用 Python 实现 LRUCache(capacity)，支持 get(key) 和 put(key, value)，O(1)。只输出代码块，类名 LRUCache。', 1400)
ok = False
try:
    ns = {}
    exec(blk(a), ns)
    C = ns['LRUCache']
    c = C(2); c.put(1, 1); c.put(2, 2)
    r1 = c.get(1); c.put(3, 3); r2 = c.get(2); r3 = c.get(3); c.put(4, 4); r4 = c.get(1); r5 = c.get(3); r6 = c.get(4)
    miss = lambda v: v in (None, -1)
    ok = (r1 == 1 and miss(r2) and r3 == 3 and miss(r4) and r5 == 3 and r6 == 4)
except Exception:
    pass
mark('H3_lru_cache', ok)

# H4 多针召回（约 16K token）
para = '长江发源于青藏高原唐古拉山脉，干流全长约六千三百公里，是中国第一长河，流域面积约一百八十万平方公里。'
needles = ['第一处：黄铜钥匙 3301。', '第二处：青瓷花瓶 7712。', '第三处：乌木算盘 9548。']
body = (para * 105) + needles[0] + (para * 35) + needles[1] + (para * 35) + needles[2] + (para * 20)
a, dt, ct = ask(body + '\n\n按出现顺序列出文中三处暗号（只列三行，格式：名字 四位数字）。', 200)
ok = ('黄铜' in a and '3301' in a and '青瓷' in a and '7712' in a and '乌木' in a and '9548' in a)
mark('H4_multineedle_16k', ok, a[:90])

# H5 约束排班
a, dt, ct = ask('五个任务 A、B、C、D、E 排在周一到周五，每天一个。条件：A 不在周一；B 紧接在 C 之后；D 在 A 之后但不紧接；E 在周五之前且不在周一。给出一个满足全部条件的完整安排（格式：周一=A,周二=...,一行）。',
                600)
ok = False
m = a
order = {d: v for d, v in re.findall(r'周([一二三四五])[=＝:：]\s*([A-E])', m)}
if len(order) == 5 and len(set(order.values())) == 5:
    seq = [order[k] for k in '一二三四五']
    ia, ib, ic, idd, ie = (seq.index(x) for x in 'ABCDE')
    ok = (ia != 0 and ib == ic + 1 and idd > ia and idd != ia + 1 and ie < 4 and ie != 0)
mark('H5_scheduling', ok, m[:100].replace('\n', ' '))

# H6 正则
a, dt, ct = ask('用 Python re 写一个函数 solve(s)，判断 s 是否是中国大陆 11 位手机号（1 开头，第二位 3-9，全数字）。只输出代码块，函数名 solve，返回 True/False。', 700)
ok = False
try:
    ns = {}
    exec(blk(a), ns)
    f = ns['solve']
    ok = (f('13812345678') is True and f('12812345678') is False and f('1381234567') is False
          and f('138123456789') is False and f('01012345678') is False and f('1381234567a') is False)
except Exception:
    pass
mark('H6_regex_phone', ok)

# H7 冲突指令
a, dt, ct = ask('用不超过 20 个汉字解释"熵"，必须包含"无序"，且不得出现"能量"二字。只输出这句话。', 300)
ok = ('无序' in a) and ('能量' not in a) and len(re.findall(r'[\u4e00-\u9fa5]', a)) <= 20
mark('H7_constrained_writing', ok, a[:60])

# H8 表格推理
table = ('员工|部门|销量\n张三|华东|120\n李四|华东|95\n王五|华南|150\n赵六|华南|150\n孙七|华北|80\n'
         '问题：销量最高的部门是哪个？若并列请都列出。只答部门名，逗号分隔。')
a, dt, ct = ask(table, 300)
mark('H8_table_reason', ('华南' in a) and ('华东' not in a or '并列' in a), a[:60])

score = sum(1 for r in res if r['pass'])
print('\n=== %s: %d/%d ===' % (ALIAS, score, len(res)))
json.dump({'model': ALIAS, 'score': score, 'total': len(res), 'results': res},
          open(r'C:\KVMem\tmp\hard_%s.json' % ALIAS, 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
