# Qwen4-35B-A3B on a 16 GB laptop

在 **16 GB 内存 + 8 GB 显存** 的笔记本上把 Qwen4-35B-A3B（35B 总参 / 3B 激活 MoE）跑出 **34–60 tok/s** 的实操记录、脚本与实测数据。

> 目标不是"炫参数"，而是把 **"权重体积 vs 物理内存"** 这个唯一决定性的比值压到可用区间，
> 并留下可复现的证据：每一条结论都有本机实测数字或明确的负面结论。

---

## 结论一览（同一台机器，同一套启动参数，只换权重档）

| 档位 | 主干体积 | 专家/15.64 GiB | 热态解码 | 每 token 读盘 | 质量抽检 |
|---|---|---|---|---|---|
| `UD-Q4_K_M` | 22.04 GiB | **115%** | 5–6 tok/s | 76 MB | 参照基线 |
| `GSQ-RCO IQ3_XXS` | 14.47 GiB | 67% | 28–35 tok/s | 2–4 MB | 23 项全过 |
| **`GSQ-RCO IQ2_S`** | **12.47 GiB** | **54%** | **34–40 tok/s（有负载）<br>45–60 tok/s（空闲）** | **1.6–2.2 MB** | 23 项全过 |

> **速度对后台负载极其敏感**：同一配置、同一套参数，机器空闲时实测 **45–60 tok/s**；
> 同时开着后台应用（IDE / 浏览器 / 杀软实时扫描）时掉到 **34–40**。
> 对比速度前请先确认机器状态，别把两次不同负载下的数字放在一起比。

**关键比值**：MoE 专家权重 ≤ 物理内存约 **70%** 时速度基本不受影响；>100% 时每个 token 都在读盘，直接掉到个位数 tok/s。
本机 15.64 GiB 内存，所以主干必须 ≤ ~14.5 GiB —— 这就是为什么 4-bit（22 GiB 主干）在这台机器上不可能快。

---

## 硬件前提

| 项 | 本机实测值 |
|---|---|
| GPU | RTX 5070 Laptop, 8151 MiB, 驱动 617.14 / CUDA 13.4 |
| 内存 | **15.64 GiB 单条 DDR5-5600**（另有空槽，上限 64 GiB） |
| 磁盘 | Samsung NVMe 1 TB |
| 系统 | Windows 11 + McAfee（实时扫描会拖慢按需读权重） |
| 引擎 | KVMem 0.20.poly1 → PolyStrata `v0.2.20-poly.10` |

> 16 GB 是这套方案的下限。**加一条 16 GB 内存**会让专家/内存比从 54% 掉到 30%，
> 预计进入 60 tok/s 以上区间，且速度抖动消失。这是唯一能改变量级的动作。

---

## 三个启动脚本

把 `launchers/*.bat` 里的 `GPU-000...` 换成你的 GPU UUID（`nvidia-smi --query-gpu=uuid --format=csv,noheader`），
并确认脚本里的模型路径存在，然后双击运行。

| 脚本 | 用途 |
|---|---|
| `START-KVMem-IQ2.bat` | **推荐**：最省内存、最快 |
| `START-KVMem-IQ3.bat` | 保真档：位宽高一档，慢 15% 左右 |
| `START-KVMem-Q4.bat` | 原 4-bit 参照档（约 5 tok/s） |

启动后会自动打开浏览器聊天页（`ui/uiserver.py` 监听 18201，用 TCP 中继把请求转给引擎，
避免引擎不发跨域头导致的 CORS 问题）：

```
聊天页   http://127.0.0.1:18201/
API      http://127.0.0.1:18200/v1        (OpenAI 兼容)
模型名   kvmem-qwen4-iq2s / -iq3xxs / -35b-a3b
健康检查 http://127.0.0.1:18201/health    (转发)
上下文   262144（原生支持 1M）
```

---

## 权重怎么准备

| 文件 | 来源 | 大小 |
|---|---|---|
| `...-GSQ-RCO-IQ2_S-00001-of-00002.gguf` | `ISTA-DASLab/Qwen4-35B-A3B-GSQ-RCO-GGUF`（HF / ModelScope 镜像） | 12.47 GiB |
| `...-GSQ-RCO-IQ3_XXS-00001-of-00002.gguf` | 同上 | 14.47 GiB |
| `...-00002-of-00002.gguf`（PLE / n-gram 表） | `unsloth/Qwen4-35B-A3B-GGUF` 的 `UD-Q4_K_M` 分片 2 | 10.73 GiB |

**要点**：分片 2 只含一个张量 `per_layer_token_embd`，各档共用。用 NTFS 硬链接挂到每个模型目录，
三档只占一份物理磁盘（省 20 GB），运行时也由引擎按需读取，不常驻内存：

```bat
mklink /H Qwen4-35B-A3B-GSQ-RCO-IQ2_S-00002-of-00002.gguf ..\Qwen4-35B-A3B-UD-Q4_K_M\Qwen4-35B-A3B-UD-Q4_K_M-00002-of-00002.gguf
```

---

## 目录

```
docs/OPTIMIZATION-REPORT.md   从 5 tok/s 到 30+：改造过程、参数取舍、调参矩阵
docs/MEMORY-REDUCTION.md      FerriteCore 9 项手法逐条裁决 + 权重去重实测 0% + 专家/内存比值
docs/INTELLIGENCE.md          这个模型相当于什么智力（本地 23 项探针 + 公开基准锚点）
scripts/battery.py            12 道客观题（数学/逻辑/代码/指令/召回/工具调用）
scripts/hard.py               8 道难题（容斥、LIS、LRU、16K 三针召回、约束排班、正则、冲突指令、表格推理）
scripts/gguf_dedup_scan.py    权重块级去重扫描器（证明量化权重无可去重冗余）
ui/chat.html                  本地聊天页（流式、显示 tok/s）
ui/uiserver.py                聊天页服务 + TCP 中继（18201 → 18200）
stop-kvmem.py                 启动前清理残留进程与端口
docs/FOREIGN-ENGINE-NOTES.md  两份上游 Strata 仓库的拆解与可移植性判定
results/*.json                原始判分记录
```

---

## 已证实无效的方向（别再走）

- **权重去重**：3,790,694 个 4 KiB 块（主干）+ 2,812,563 个块（PLE），**重复 0 个**。量化权重熵接近满格。
- **无损压缩省内存**：`foldz` 类工具只减磁盘 8.66%，引擎不读压缩流，运行时内存不变。
- **容器/元数据优化**（FerriteCore #2/#3/#9）：C++ 引擎无 GC，收益几十 MB 量级。
- **`--prefill 1024`**：实测比 512 慢。
- **大工作集**：`--budget` 32768/65536 反而掉速（显存里能放的热门专家变少）。

## 启动脚本的两个硬性约定（踩过坑）

1. **`.bat` 正文必须是纯 ASCII**。cmd 按字节偏移逐行读取批处理文件，一旦在文件里出现中文再配合
   `chcp 65001`，切换代码页后行指针会错位，后面的路径与参数会被切成碎片（表现为
   `'VMem' is not recognized`、`'.poly1' is not recognized`），python 收到残缺参数后只吐 argparse usage。
2. **启动前先清残留**。`stop-kvmem.py` 会杀掉上一次的 `strata-poly.exe` 与 `polystrata/server.py`，
   等端口 18200 释放后再启动。这样连点两次不会撞 "port 18200 is already in use"。
   脚本同时用 CRLF 行尾（LF 对 `^` 续行同样有风险）。

## 已知问题

- **KVMem 自带控制台 GUI（18199）在本机起不来**，根因已定位：
  本机环境变量块 **33,184 字节**，超过 Windows 32,767 上限，且存在大小写重名项
  （枚举环境变量直接抛「已添加了具有相同键的项」）。这会让 .NET 的
  `ProcessStartInfo.EnvironmentVariables` 返回 null，最终在启动脚本里表现为
  「无法对 Null 数组进行索引」。包内 SHA-256 全部校验通过，非文件损坏。
  用 596 字节的干净环境重启控制台能让报错消失，但 `preview/start` 仍返回空错误，未继续深挖。
  → 本仓库改为自带聊天页 + 直连引擎，不依赖控制台。

---

## 许可与致谢

本仓库只含脚本与文档，**不含模型权重**。模型遵循其原始许可（Apache-2.0）。
思路部分参考：`913688905/Qwen4-8G-32G-Six-Modes`（分档与 PLE 分离）、`ISTA-DASLab`（GSQ-RCO 非均匀量化）、
`malte0811/FerriteCore`（内存优化方法论）、KVMem / PolyStrata（KV 有界驻留引擎）。
