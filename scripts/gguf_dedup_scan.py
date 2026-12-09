"""GGUF 块级冗余扫描 —— FerriteCore #8（int[] 去重）在权重上的对应量化。

按 4 KiB 块切分张量数据，统计重复块的占比，估算"结构性共享"的上限收益。
"""
import sys, os, hashlib, struct, time
from array import array

PATH = sys.argv[1]
BLOCK = 4096

# 读取 GGUF 张量表，拿到每个张量的数据区间
def read_index(path):
    with open(path, 'rb') as f:
        if f.read(4) != b'GGUF':
            raise SystemExit('not gguf')
        ver = struct.unpack('<I', f.read(4))[0]
        nt = struct.unpack('<Q', f.read(8))[0]
        nkv = struct.unpack('<Q', f.read(8))[0]

        def r_str():
            n = struct.unpack('<Q', f.read(8))[0]
            return f.read(n).decode('utf-8', 'replace')

        def r_val(t):
            if t in (0, 1, 7): return f.read(1)
            if t in (2, 3): return f.read(2)
            if t in (4, 5, 6): return f.read(4)
            if t in (10, 11, 12): return f.read(8)
            if t == 8: return r_str()
            if t == 9:
                at = struct.unpack('<I', f.read(4))[0]
                n = struct.unpack('<Q', f.read(8))[0]
                for _ in range(n):
                    r_val(at)
                return None
            raise ValueError('kv type %d' % t)

        for _ in range(nkv):
            r_str(); r_val(struct.unpack('<I', f.read(4))[0])

        tensors = []
        for _ in range(nt):
            name = r_str()
            nd = struct.unpack('<I', f.read(4))[0]
            dims = [struct.unpack('<Q', f.read(8))[0] for _ in range(nd)]
            tt = struct.unpack('<I', f.read(4))[0]
            off = struct.unpack('<Q', f.read(8))[0]
            tensors.append((name, dims, tt, off))
        align = 32
        pos = f.tell()
        data_start = (pos + align - 1) // align * align
    return tensors, data_start


tensors, data_start = read_index(PATH)
size = os.path.getsize(PATH)
# 按偏移排序，得到每个张量的长度
tensors.sort(key=lambda t: t[3])
print('tensors: %d | file %.2f GiB | data starts at %d' % (len(tensors), size / 2**30, data_start))

spans = []
for i, (name, dims, tt, off) in enumerate(tensors):
    nxt = tensors[i + 1][3] if i + 1 < len(tensors) else size - data_start
    spans.append((name, data_start + off, nxt - off))

t0 = time.time()
hashes = array('Q')
total_bytes = 0
per_tensor = []
buf = bytearray(BLOCK)
with open(PATH, 'rb', buffering=0) as f:
    for name, start, length in spans:
        if length < BLOCK:
            continue
        f.seek(start)
        remain = length
        local = array('Q')
        while remain >= BLOCK:
            f.readinto(buf)
            h = hashlib.blake2b(buf, digest_size=8).digest()
            v = struct.unpack('<Q', h)[0]
            local.append(v)
            hashes.append(v)
            remain -= BLOCK
        total_bytes += (length // BLOCK) * BLOCK
        per_tensor.append((name, len(local)))

print('hashed %d blocks (%.2f GiB) in %.0fs' % (len(hashes), total_bytes / 2**30, time.time() - t0))

s = sorted(hashes)
uniq = 1
for i in range(1, len(s)):
    if s[i] != s[i - 1]:
        uniq += 1
dup_blocks = len(s) - uniq
print('--- 全局块级去重 ---')
print('unique blocks : %d' % uniq)
print('duplicate     : %d (%.2f%%)' % (dup_blocks, 100.0 * dup_blocks / len(s)))
print('可省字节      : %.2f GiB (%.1f%%)' % (dup_blocks * BLOCK / 2**30, 100.0 * dup_blocks * BLOCK / total_bytes))

# 找出重复最严重的张量
from collections import Counter
worst = []
for name, n in per_tensor:
    if n < 64:
        continue
    f.seek(data_start if False else 0)
    worst.append((name, n))
print('--- 说明 ---')
print('按 4KiB 粒度统计；GGUF 无张量别名机制，故此为"理论可省"上限。')
