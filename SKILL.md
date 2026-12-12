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

### 2. 生成内嵌字典的 plugin.js

```bash
python scripts/build_plugin.py \
  --catalog  "$LOCALAPPDATA/hermes/cache/plugin-catalog.json" \
  --zh       "$LOCALAPPDATA/hermes/cache/catalog-zh.json" \
  --out      "$LOCALAPPDATA/hermes/desktop-plugins/catalog-zh/plugin.js" \
  --max-chars 80
```

要点：键取英文简介**前 32 字符**（卡片会截断，全文匹配不上）；中文截 80 字；gzip(level 9) + base64 内嵌；脚本末行断言 `plugin.js < 512 KiB`。

体积参考（3003 条）：全文字 1487 KiB ❌ / 110 字 458 KiB ✅ / 80 字 354 KiB ✅。

### 3. 落到桌面插件目录，放对标记

```bash
mkdir -p "$LOCALAPPDATA/hermes/desktop-plugins/catalog-zh"
# 只放 plugin.js —— 不要 .hermes-package.json，否则被打成默认关闭
```

不要在 `plugins/catalog-zh/desktop/` 同时留一份：Electron 每次启动会 reconcile 并把标记写回来，把插件重新锁成关闭。

### 4. 重启一次（这一步躲不掉）

新目录只在启动时进加载清单；`Ctrl+K → reload` 只重载**已认识**的插件。文件改动也不会热重载（实测：改 `plugin.js` 后 `desktop.log` 无任何新行）。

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

## 用户可感知的取舍

- **插件名保留英文**（`Bubblewrap` / `Accent Picker`）——产品名，硬译更陌生。只翻简介。
- 中文截 80 字：卡片本来两行就截断，够用。要全文就得把插件拆成多个（每个 ≤512 KiB）。

## 文件

- `scripts/build_plugin.py` —— 生成内嵌字典的 `plugin.js`（含断言）
- `scripts/fix_undefined_idents.py` —— 循环修语言包裸标识符
- `references/desktop-plugin-loader.md` —— 加载器源码要点、行号、报错原文
- `templates/plugin.js` —— 插件骨架（fetch 拦截 + DOM 兜底 + 日志探针）

## 环境事实（本机）

- Hermes 桌面 = Microsoft Store MSIX 版 v1.0.2；CDP 调试端口关闭
- 日志：`%LOCALAPPDATA%\hermes\logs\desktop.log`（renderer console + error）
- 桌面插件根：`%LOCALAPPDATA%\hermes\desktop-plugins\<name>\plugin.js`
- 源码参照：`NousResearch/hermes-agent` → `apps/desktop/src/contrib/{runtime-loader,plugins,plugins-store,plugin}.ts`
---
name: hermes-plugin-market-zh
description: Use when 汉化 Hermes 插件市场，或写/调试桌面插件。
version: 1.0.0
author: 姜礼福 (yuneryun)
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

### 2. 生成内嵌字典的 plugin.js

```bash
python scripts/build_plugin.py \
  --catalog  "$LOCALAPPDATA/hermes/cache/plugin-catalog.json" \
  --zh       "$LOCALAPPDATA/hermes/cache/catalog-zh.json" \
  --out      "$LOCALAPPDATA/hermes/desktop-plugins/catalog-zh/plugin.js" \
  --max-chars 80
```

要点：键取英文简介**前 32 字符**（卡片会截断，全文匹配不上）；中文截 80 字；gzip(level 9) + base64 内嵌；脚本末行断言 `plugin.js < 512 KiB`。

体积参考（3003 条）：全文字 1487 KiB ❌ / 110 字 458 KiB ✅ / 80 字 354 KiB ✅。

### 3. 落到桌面插件目录，放对标记

```bash
mkdir -p "$LOCALAPPDATA/hermes/desktop-plugins/catalog-zh"
# 只放 plugin.js —— 不要 .hermes-package.json，否则被打成默认关闭
```

不要在 `plugins/catalog-zh/desktop/` 同时留一份：Electron 每次启动会 reconcile 并把标记写回来，把插件重新锁成关闭。

### 4. 重启一次（这一步躲不掉）

新目录只在启动时进加载清单；`Ctrl+K → reload` 只重载**已认识**的插件。文件改动也不会热重载（实测：改 `plugin.js` 后 `desktop.log` 无任何新行）。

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

## 用户可感知的取舍

- **插件名保留英文**（`Bubblewrap` / `Accent Picker`）——产品名，硬译更陌生。只翻简介。
- 中文截 80 字：卡片本来两行就截断，够用。要全文就得把插件拆成多个（每个 ≤512 KiB）。

## 文件

- `scripts/build_plugin.py` —— 生成内嵌字典的 `plugin.js`（含断言）
- `scripts/fix_undefined_idents.py` —— 循环修语言包裸标识符
- `references/desktop-plugin-loader.md` —— 加载器源码要点、行号、报错原文
- `templates/plugin.js` —— 插件骨架（fetch 拦截 + DOM 兜底 + 日志探针）

## 环境事实（本机）

- Hermes 桌面 = Microsoft Store MSIX 版 v1.0.2；CDP 调试端口关闭
- 日志：`%LOCALAPPDATA%\hermes\logs\desktop.log`（renderer console + error）
- 桌面插件根：`%LOCALAPPDATA%\hermes\desktop-plugins\<name>\plugin.js`
- 源码参照：`NousResearch/hermes-agent` → `apps/desktop/src/contrib/{runtime-loader,plugins,plugins-store,plugin}.ts`
