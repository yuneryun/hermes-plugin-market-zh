---
name: hermes-plugin-market-zh
description: Use when 汉化 Hermes 插件市场，或写/调试桌面插件。
version: 1.0.0
author: yuneryun
license: MIT
metadata:
  hermes:
    tags: [Hermes, 桌面插件, 汉化, i18n, 插件市场]
    related_skills: [hermes-plugin-catalog-zh, inspecting-hermes-desktop-dom]
---

# Hermes 插件市场汉化（桌面插件）

## When to Use（什么时候用）

- 用户说「插件商店/市场里的简介还是英文，汉化一下」
- 要写一个纯前端的 Hermes 桌面插件（`desktop/plugin.js`）
- 桌面插件「文件对着却不生效」——先读本 skill 的**三条硬规则**，能省掉一轮轮重启

## 结论先行：三条硬规则（源码验证，先看这个再看代码）

| # | 规则 | 出处 |
|---|---|---|
| 1 | 带 `.hermes-package.json`（含 `package` 字段）的目录，`defaultEnabled` 一律为 **false** —— 默认关，等 UI 开关 | `apps/desktop/src/contrib/runtime-loader.ts:686` |
| 2 | 桌面插件的开关状态存在 **localStorage**（`pluginDecisions`），**不读** `config.yaml` 的 `plugins.enabled` | `apps/desktop/src/contrib/plugins-store.ts` |
| 3 | 插件源码被 `URL.createObjectURL` 包成 **blob: 模块**再 `import()`；`import.meta.url` 是 `blob:`，**同级文件 fetch 不到**；`plugin.js` 超 **512 KiB** 直接拒 | `runtime-loader.ts:411` / sdk 报错原文 |

推论，按优先级：

1. **想免开关** → 目录里**不要放** `.hermes-package.json`。无标记 = standalone，`defaultEnabled` 走插件自己的值（写 `true`）。
2. **想改开关** → 只能让用户在「插件」页点，或改 localStorage。`hermes plugins enable/disable` 对桌面侧**无效**（它只动网关配置）。
3. **想带大字典** → **必须内嵌**进 `plugin.js`（gzip+base64 字符串 + `DecompressionStream`），不能放同级 JSON。

## 卡住时先读加载器源码（不要再重启一轮）

宿主是打包的、CDP 关闭、界面上只有一个红字 toast——这种时候**猜一版重启一次是最贵的做法**。
加载器是开源 TS，直接用 raw 拉下来读就能拿到规则和行号：

```bash
B=https://gh-proxy.com/https://raw.githubusercontent.com/NousResearch/hermes-agent/main/apps/desktop/src/contrib
for f in runtime-loader.ts plugins.ts plugins-store.ts plugin.ts; do
  curl -s --max-time 60 "$B/$f" -o "$f"
done
grep -n "defaultEnabled\|DECISIONS_KEY\|createObjectURL\|512" *.ts
```

各自回答什么：

| 文件 | 回答 |
|---|---|
| `plugins.ts` | 两种发现方式（打包内 / 磁盘），以及 `watchRuntimePlugins()` 在什么时机跑 |
| `runtime-loader.ts` | 默认开关、blob 求值、可用 import 白名单、体积与超时上限 |
| `plugins-store.ts` | 开关到底存哪里（localStorage 而非 `config.yaml`） |
| `plugin.ts` | `ctx` 上真有什么（`i18n` / palette / events）再写代码 |

拿到结论后把**文件名 + 行号**写进本 skill 或 `references/`，下次直接引用，而不是重新猜一遍。
找不到答案时再去看 `hermes_cli/` 那侧（它对同一件事有一套 Python 实现，比如 reconcile 写标记）。

## 架构：为什么语言包翻不到市场简介

- 市场**界面壳子**（`插件 / 技能 / 连接器 / 搜索插件 / 分类`）= i18n 键，语言包能翻。
- 市场**条目内容**（插件名、`description`）= 目录 feed 的**数据**，不是键。
  `ctx.i18n.registerAppLocale()` 在这一层上无能为力——要动就得在渲染层替换文本。

所以汉化市场 = 一个**桌面插件**：拦 `fetch` 改 JSON + `MutationObserver` 兜底改 DOM。

## 流程

### 1. 备好数据与译文

```
<hermes-home>/cache/plugin-catalog.json   目录 feed 缓存（entries[].name / .description）
<hermes-home>/cache/catalog-zh.json       { 插件名: 中文简介 }   ← 自己生成或翻译
```

没有缓存就先跑一次 `hermes plugins browse`（或任何触发目录拉取的命令）让它落盘。

### 1b. 译文质量闸门（必做，不要跳）

「有些翻完了，有些翻一半就没了」几乎从来不是插件问题，是**译文数据本身被截断**：
批处理机翻有输出 token 上限，长简介会从中间断。先量一遍再生成字典：

```bash
python scripts/retranslate_truncated.py --catalog <catalog.json> --zh <zh.json> --out <zh-fixed.json> --dry-run
```

判定标准就两条（不调模型就能测）：

| 信号 | 含义 |
|---|---|
| 译文最后一个字符不是 `。！？…”」』）)】:：;；` | 句子被切断（最常见，实测 3025 条里有 654 条）|
| `len(zh)/len(en) < 0.25` | 只翻了个开头或大量遗漏（正常区间 0.35–0.7）|

修法：**只重译坏的那批**，提示词必须写明「完整翻译，不省略、不总结、不截断」，并把
列表/代码/环境变量/参数名/URL 原样保留；拿到回包后用**同一条规则**验收，不达标就重试一次。
6 线程并发（单条约 3 秒），每 25 条落一次断点，中断可续跑 —— 全在 `scripts/retranslate_truncated.py` 里。

注意：长度上限不是唯一的翻漏原因，但**先跑一遍这两条检测**能立刻把「数据坏」和「插件没生效」分开，
避免又去改一遍 CSS/选择器。

### 1c. 单次重译还是一半就断 → 分段翻

`max_tokens=4000` 也救不了 2000+ 字符的原文：模型仍会在中途停（实测 3025 条里 191 条，长度比低到 0.09）。
把原文按段落切成 **≤1200 字符**的块，逐块翻再按序拼接——每块都小到必然收尾完整：

```bash
python scripts/retranslate_chunked.py --workers 12
```

并发取值：**10–14**。6 线程只有约 13 条/分钟（每条 20–30 秒是模型延迟，不是网络），14 线程约 30–45 条/分钟；
再高就开始撞限流，失败项留在 todo 里等下一轮。

重译分层落盘，**合并时按优先级覆盖**：`catalog-zh-fin2.json` > `catalog-zh-fin.json` > 原始
`catalog-zh.json`。生成字典的脚本要按这个顺序 `update()`，否则第二轮的好数据会被第一轮盖回去。
API 的 `base_url` / `model` / `key_env` 从 `<hermes-home>/config.yaml` 的 provider 段读，不要写死 key。

### 2. 生成字典（两条路，按用户要摘要还是要全文选）

```bash
# A) 全文、分 4 片 —— 用户要「只保留中文 / 全文中文」时走这条（默认选它）
python scripts/split_catalog_zh.py \
  --catalog "$LOCALAPPDATA/hermes/cache/plugin-catalog.json" \
  --zh      "$LOCALAPPDATA/hermes/cache/catalog-zh.json" \
  --slices 4
# 产物：desktop-plugins/catalog-zh-1..4/plugin.js，每片 < 512 KiB，共用 window.__CZDICT

# B) 单片摘要 —— 只在用户明确接受摘要时用，必须把原文追加在后面
python scripts/build_plugin.py ... --max-chars 110
```

要点：键取英文简介**前 32 字符**；gzip(level 9) + base64 内嵌；脚本末尾断言 `plugin.js < 512 KiB`。

体积参考（3003 条）：全文 base64 **1487 KiB ❌ 单片**（→ 分 4 片每片 ~372 KiB ✅）/ 200 字 732 KiB ❌ / 110 字 458 KiB ✅。

### 3. 落到桌面插件目录，放对标记

```bash
mkdir -p "$LOCALAPPDATA/hermes/desktop-plugins/catalog-zh"
# 只放 plugin.js —— 不要 .hermes-package.json，否则被打成默认关闭
```

不要在 `plugins/catalog-zh/desktop/` 同时留一份：Electron 每次启动会 reconcile 并把标记写回来，把插件重新锁成关闭。

### 4. 新目录重启一次；改已加载的插件不用

- **新建目录**（宿主还不认识）→ 重启 App。`Ctrl+K → reload` 只重载**已认识**的插件，不扫描新目录。
- **改已加载插件的 `plugin.js`** → 存盘后 fs watcher 会换个新 blob 重新 `import()`，**热重载生效**。日志里同一插件突然出现第二个 blob URL，就是重载了——别为了改一行代码就让用户重启。

热重载**不会**撤销旧实例的副作用：`onDispose` 里要把自己挂的东西清干净（`style.remove()`、`observer.disconnect()`、`window.fetch` 还原），否则旧实例的观察器会和新实例抢同一批节点。

### 5. 验证（只看日志，不看界面、不用剪贴板）

```bash
grep -ai "CATALOG-ZH" "$LOCALAPPDATA/hermes/logs/desktop.log" | tail -5
# CATALOG-ZH register() reached
# CATALOG-ZH[dict] dict=3003 ok fetch=… dom=…
```

`desktop.log` **只转发 renderer 的 `warn/error`**，`console.log` 不进日志——探针一律用 `console.error`。

失败信号与含义：

| 日志 | 含义 | 下一步 |
|---|---|---|
| 完全没有该插件行 | 没进加载（多为被标成默认关） | 查 `.hermes-package.json` → 删掉 |
| `dict=0 … fail:<msg>` | 内嵌字典解压/解析失败 | 查 base64 是否被编辑器改写、`DecompressionStream` 是否可用 |
| `dict=N ok fetch=0` 且卡片仍英文 | 数据不走 `fetch`（走 IPC），DOM 兜底未命中 | 打开市场页再看 `dom=` 是否增长 |
| `failed to load: X is not defined` | 模块求值期 ReferenceError | 见下「语言包的坑」 |

## 语言包的坑（顺手修）

生成的 `plugin.js` 里只要有**裸标识符**（`sessionCommands: enSessionCommands` 这种从别的模块 spread 进来的），`node --check` 照样过，但模块求值抛 `ReferenceError`，整包不加载。

```bash
# 真正的验收：让 node 求值一次，而不是只看语法
node -e "import('file:///C:/path/plugin.mjs').then(()=>console.log('OK')).catch(e=>console.log('FAIL',e.message))"
# 循环到 OK 为止：scripts/fix_undefined_idents.py
```

`X['en']` 这种成员访问形态也要处理，正则只匹配 `key: X` 会漏。

## 译文质量：先验，再信

批量 LLM 翻译**一定会截断**（输出 token 上限），而且看不出来：卡片上就两三行，截断的句子和完整的句子长得一样。实测第一版 3025 条里有 **654 条**停在中途、**179 条**明显翻漏。

**验收两个机器可判的指标**（不要人工瞄）：

```python
END = "。！？…”」』）)】:：；"
ends_ok  = t.strip()[-1] in END or t.strip().endswith(".")
ratio_ok = len(t) / max(1, len(en)) >= 0.25     # 中/英长度比中位数约 0.44
```

修复顺序（实测有效）：

1. **单条重译**（max_tokens 4000）：修好了 497/635，剩余都是长文本
2. **分段重译**（按段落切 ≤1200 字符，逐段翻再拼）：修好 75，但并发 10 会截流→大量 chunk 失败拖死整条
3. **降并发 + 限长**：并发 4、每条最多 4 段，超长部分接一句明确说明：
   `……（原文较长，此处为前段完整译文，其余细节见该插件仓库文档。）`
4. 剩下反复失败的长尾（英文原文 5000～29000 字符）：**本地处理**——回退到最后一个完整句，再拼同一句说明。零 API 调用。

铁律：

- 并发不要超过 **4**，否则限流后 chunk 失败率骤升（10 并发时 191 条里死了 116 条）。
- 每段重试 3 次 + 指数退避。
- **绝不允许以半句话结尾**：要么翻完，要么切到完整句再加显式说明。

## 用户可感知的取舍

- **插件名保留英文**（`Bubblewrap` / `Accent Picker`）——产品名，硬译更陌生。只翻简介。
- **要全文就分片，不要截断**：用户明确要「只保留中文」时，字典必须是全文——`o.description = 中文全文`，不拼接英文、不截断。全文（3003 条，gzip 1115 KiB / base64 1487 KiB）单文件装不下，就切 4 片（`scripts/split_catalog_zh.py`），每片 ~374 KiB，共用 `window.__CZDICT` 一个 Map。
- **译文是数据，不是代码**：`catalog-zh.json` / `plugin-catalog.json` 不随 skill 仓库发布，只发布生成它的脚本 + 模板；别人自己跑一遍就能复现。
- 发布前跑一遍 `publish-to-github` 的脱敏清单：这里最容易带出去的是 `LICENSE` / `author:` 里的真名，以及开发机用户名路径。

## 坑：字典不全文 = 内容消失（必读）

「点进去一大段英文全消失了」不是排版问题，是**替换的文本比原文短**。两条铁律：

- **要么全文，要么不换。** 拿 110 字摘要去替一段 800 字的正文，无论走 DOM 还是走 feed，结果都是内容被吃掉。截断只能在「用户接受摘要」时用，且必须把原文追加在后面（`中文 + '\n\n' + 原文`），不能直接覆盖。
- **feed 层是主通道，DOM 层命不中。** 用 DOM 层扫市场文本时 `dom=0` 是常态：渲染后的文本被规范化/裁剪，前 32 字符对不上字典键（加 Shadow DOM 穿透也一样）。真正生效的一直是 `fetch` 拦截改 `description`——所以字典必须是全文，靠分片塞进 512 KiB 上限。

分片的两个坑：

- **共用一本字典**：`window.__CZDICT` 只建一次（`Object.defineProperty` 设成不可枚举），每片加载完往里 `set`；`fetch` 包装器用 `window.__CZPatched` 去重，谁先加载谁装，后装的是空操作。
- **任何一片被关掉只影响它那 25%**，不报错——告诉用户这个取舍，别让他以为「开关没用」。

## 文件

- `scripts/build_plugin.py` —— 单文件版：内嵌字典的 `plugin.js`（摘要模式，带 512 KiB 断言）
- `scripts/split_catalog_zh.py` —— 分片版：全文切成 N 片、共用 `window.__CZDICT`（推荐）
- `scripts/retranslate_truncated.py` —— 检测译文是否被截断，只重译坏的那批（带验收与断点）
- `scripts/retranslate_chunked.py` —— 单次仍截断时的分段重译（≤1200 字符一块，按序拼接）
- `scripts/fix_undefined_idents.py` —— 循环修语言包裸标识符
- `references/desktop-plugin-loader.md` —— 加载器源码要点、行号、报错原文
- `templates/plugin.js` —— 插件骨架（fetch 拦截 + DOM 兜底 + 日志探针）

## 环境事实（本机）

- Hermes 桌面 = Microsoft Store MSIX 版 v1.0.2；CDP 调试端口关闭
- 日志：`%LOCALAPPDATA%\hermes\logs\desktop.log`（renderer console + error）
- 桌面插件根：`%LOCALAPPDATA%\hermes\desktop-plugins\<name>\plugin.js`
- 源码参照：`NousResearch/hermes-agent` → `apps/desktop/src/contrib/{runtime-loader,plugins,plugins-store,plugin}.ts`
