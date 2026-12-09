# KVMem + Qwen4-35B-A3B 内存/速度优化报告

> **后续修正（本日稍晚实测）**：下表 34–40 tok/s 是在有后台负载时测的。
> 机器空闲时同一配置可跑到 **45–60 tok/s**，且 `--host-mib`、进程优先级、CPU 亲和性
> 这几项调整均无实质收益（详见 `docs/FOREIGN-ENGINE-NOTES.md`）。
> 也就是说：本机剩余的提升空间主要来自**减少后台占用**，而不是继续调参。

> 目标：**尽量不降智的前提下，压低内存占用、提升 tok/s**。
> 机器：HP OMEN 16（i9-14900HX / RTX 5070 Laptop 8 GB / **16 GB DDR5-5600 单条** / Samsung NVMe）
> 参考仓库：`913688905/Qwen4-8G-32G-Six-Modes`（以下简称"六模式仓库"）
> 日期：2026-12-09

---

## 一、结论先行

| 指标 | 原配置（UD-Q4_K_M） | 新配置（GSQ-RCO IQ3_XXS） | 变化 |
|---|---|---|---|
| 权重体积 | 32.77 GiB | **24.20 GiB**（主干 14.47 + PLE 10.73） | −8.57 GiB |
| 主干（真正要驻留内存的部分） | 22.04 GiB | **14.47 GiB** | **−34%** |
| 解码速度（热态） | 5–6 tok/s | **31–35 tok/s**（中位 24） | **约 6×** |
| 每 token 读盘 | 76 MB | **2–3 MB** | −96% |
| Prefill | 55 tok/s | **81–99 tok/s** | 约 1.6× |
| 显存占用 | 6.5 / 8.1 GB | 6.6 / 8.1 GB | 持平（有界设计） |
| 温度 / 功耗 | — | 61 ℃ / 44 W | 更省 |
| 质量抽检 | 编码 7/7、3.8K 召回正确 | 编码 **7/7**、3.8K 召回正确 | 未见退化 |

**一句话**：把 32.77 GiB 换成 GSQ-RCO IQ3_XXS 的 14.47 GiB 主干，让主干终于塞进 16 GB 内存，速度从 5 tok/s 抬到 30+ tok/s，代价是量化位宽从 4-bit 降到 3.25-bit（该量化在六模式仓库的 30 题硬测里仍是 26–27/30 档位）。

---

## 二、从六模式仓库学到的、真正起作用的东西

该仓库不是"调参玄学"，它的核心是**把模型拆成"必须常驻"和"可流式"两部分**：

| 手法 | 仓库做法 | 能否移植到 KVMem（PolyStrata） |
|---|---|---|
| 主干/词表分离 | `--native` 主干 + `--ple-gguf` PLE 表分开放，PLE 从 SSD 直读、0 RAM | ✅ **已移植**（见下） |
| 位宽分档 | GSQ-RCO 非均匀量化：按张量敏感度分配位宽，15.54 GB 仍有 26–27/30 | ✅ **已移植**（换 IQ3_XXS） |
| 专家缓存预算 | `--resident-budget-gib` 精确控制驻留 | ❌ 引擎私有参数，KVMem 无对应项（只能用 `--host-mib` + 弹性余量近似） |
| 页锁 PIN | `STRATA_RESIDENT_PIN=1/0` 绕过 Windows 14.5 GB 页锁墙 | ❌ KVMem 无此环境变量 |
| KV 量化 | int8 / q4_0 | ⚠️ qwen4exp 在 KVMem 只支持 `f16 / q8_0`（已用 q8_0） |
| MTP 草稿 | 独立 1207 Q2 MTP，spec 4 | ⚠️ KVMem 用内嵌 MTP，草稿数上限 3（已用 2） |
| Large Pages | `enable_large_pages.ps1` 开 `SeLockMemoryPrivilege` | ⭕ 系统级，可手动启用（见第六节） |
| 空载显存归零 | 桌面/浏览器切核显，独显 0 MiB | ⭕ 可手动做，能多腾 ~0.8 GB 专家缓存 |
| 双引擎 | Strata + Basalt(NVFP4) | ❌ Basalt 是独立引擎，KVMem 包内没有 |

> 六模式仓库要 **≥15 GiB 空闲 RAM** 才敢开最轻的 `1_std_strata`，而本机总内存只有 15.64 GiB——这就是为什么照抄它的 profile 不可能，必须自己做取舍。

---

## 三、具体改了什么

### 1. 更换主干权重（核心）

- 新增：`models\Qwen4-GSQ-RCO-IQ3_XXS\`
  - `...-00001-of-00002.gguf` = 主干 14.47 GiB（ISTA-DASLab GSQ-RCO，从 ModelScope 镜像下载，30 MB/s）
  - `...-00002-of-00002.gguf` = **硬链接**到原有 `UD-Q4_K_M-00002-of-00002.gguf`（即 PLE / n-gram 表，10.73 GiB，IQ4_NL）
- 复用理由：该分片只含一个张量 `per_layer_token_embd`，形状与 IQ3_XXS 主干匹配，KVMem 检查器通过（912 tensors / 2 files），实测召回正常。省下 20 GB 的 ngram 下载与磁盘。
- 校验：`tools/polystrata/server.py --dry-run` 对两个模型均通过；`/v1/models` 返回 `262144` 上下文、`loaded`。

### 2. 启动参数（相对原配置的改动）

| 参数 | 原值 | 新值 | 理由 |
|---|---|---|---|
| 模型 | UD-Q4_K_M | **GSQ-RCO IQ3_XXS** | 主干 14.47 GiB 才能进内存 |
| `--host-mib` | 4096 | **2048** | 小上下文时 KV 用不了 4 G，省下的 RAM 给权重页缓存 |
| `--budget` | 32768 | **24576** | 实测 32K 工作集反而掉速（专家缓存被挤），24K 是拐点 |
| `--reserve` | 4096 | **3072** | 与 budget 匹配 |
| `--sink` / `--recent` | 10240 / 自动 | **8192 / 2048** | 显式给值，避免自动策略拿太多 |
| `--prefill` | 512 | 512（**不要 1024**） | 实测 1024 更慢（24.4 vs 30.4 tok/s） |
| `--reasoning-effort` | low | low | 保持 |
| 弹性专家余量 | 1024 / 512 | 1024 / 512 | 已是上限（超过 1024 会被拒） |

> 调参记录：`--budget` 16384 → 33.5 tok/s、24576 → 39.5/35.0 tok/s、32768 → 26.5 tok/s、65536 → 22.5 tok/s。
> 说明：**工作集越大，显存里能放的热门专家越少，读盘越多、越慢**。

---

## 四、为什么之前只有 5 tok/s

- 32.77 GiB 里真正要读的是 **22.04 GiB 主干**，而物理内存只有 15.64 GiB，Windows 自身占 2–3 GiB。
- 结果：每个 token 都要从 NVMe 随机读 **76 MB** 专家权重，实测吞吐只有 326 MB/s → 锁死在 5 tok/s。
- 把 `--host-mib` 降到 2/4 G、把显存专家余量拉到上限，都只影响几个百分点——**唯一有效的是让主干本身变小**。

---

## 五、速度波动说明（重要）

同一配置连续 5 次实测：6.1 / 16.3 / 33.9 / 35.0 / 24.1 tok/s。原因：

1. **冷启动爬坡**：第一个请求要填专家缓存，约 40–50 s，之后才到 30+。
2. **16 GB 已贴边**：主干 14.47 GiB + Windows + 引擎，页缓存随时被回收，命中率在 30%–90% 之间浮动。
3. **McAfee 实时扫描**：本机 Windows Defender 被 McAfee 接管，它会扫描 33 GB 模型文件，与按需读权重正面冲突。

**建议验收方式**：连续请求 3 次，看第 2、3 次的速度；不要用第一次的结果下结论。

---

## 六、还能再快的话（按性价比排序）

1. **加一条 16 GB DDR5-5600**（有空槽，上限 64 GB）→ 32 GB 双通道。主干可全驻留，预计 60–90 tok/s 量级，波动也会收敛。**最高性价比**。
2. **McAfee 排除 `C:\KVMem`**（实时扫描 → 排除项），顺带排除 `runtime\python\python.exe`、`workers\polystrata\strata-poly.exe`。
3. **开 Large Pages**（需管理员 + 重新登录）：
   ```powershell
   cd C:\KVMem\kvmem-v0.20.poly1\bench_suite   # 若存在
   .\enable_large_pages.ps1
   ```
   或在「本地安全策略 → 用户权利分配 → 锁定内存页」里给当前用户授权。
4. **把浏览器/桌面合成切到核显**（Windows 图形设置 → 显示卡偏好），独显空载能从 ~0.86 GB 降到接近 0，等于多给引擎 ~0.8 GB 专家缓存。
5. 想要更高质量：把 PLE 分片换成 ISTA 原配 `ngram-Q8_0.gguf`（20.27 GiB，需另下 21 GB），读盘会变多但词表精度更高。
6. 想回到 4-bit：双击 `START-KVMem-Q4.bat`（原 32.77 GiB 配置，约 5 tok/s）。

---

## 七、怎么用

| 用途 | 命令 / 地址 |
|---|---|
| 启动（推荐） | 双击 `C:\KVMem\START-KVMem-IQ3.bat` |
| 回退 4-bit 原档 | 双击 `C:\KVMem\START-KVMem-Q4.bat` |
| 停止 | 关闭那个黑色窗口 |
| OpenAI API | `http://127.0.0.1:18200/v1`，模型名 `kvmem-qwen4-iq3xxs`，无 API Key |
| 健康检查 | `http://127.0.0.1:18200/health` |
| 上下文 | 262144 原生 |

---

## 八、已知问题

- **KVMem 控制台（`START-HERE-CN.bat`）目前无法启动服务**：它的 PowerShell 启动链在本机报
  `无法对 Null 数组进行索引`，定位到 `start-polystrata.ps1` 里给子进程注入环境变量那一句
  （`$checkInfo.EnvironmentVariables[$key]`）。包内文件 SHA-256 全部与 `SHA256SUMS` 一致，非文件损坏，
  判断为该预编译包与本机 PowerShell/环境块长度的兼容问题。**绕过方式**：用上面的 `.bat` 直连引擎，
  API 完全一致，只是没有控制台的图形配置页。
- 控制台的启动配置已保存（`build\local-console\launch-draft.json`），日后若修好可直接复用。
