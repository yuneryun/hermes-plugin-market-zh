# Hermes Desktop 插件加载器：源码级要点

参照仓库 `NousResearch/hermes-agent`，路径 `apps/desktop/src/contrib/`。下面每条都在
v1.0.2（MSIX 打包版）上实测确认过。

## 1. 发现与注册（`plugins.ts`）

```
BUNDLED:  src/plugins/<name>/plugin.{js,ts,tsx}  —— vite glob，随应用打包
RUNTIME:  <hermes home>/desktop-plugins/<name>/plugin.js
          <hermes home>/plugins/<name>/desktop/plugin.js   ← 统一包（agent+desktop）
```

`discoverBundledPlugins()` 之后调 `watchRuntimePlugins()`：on-disk 那两个门由 fs watcher
负责，新目录、文件改动都该热重载。**实测 v1.0.2 新目录不会热加载**——改 `plugin.js` 后
`desktop.log` 一行新日志都没有，只能重启。`Ctrl+K → reload` 只重载已认识的插件。

## 2. 评估方式（`runtime-loader.ts`）

```ts
const url = URL.createObjectURL(new Blob([rewriteSpecifiers(source)], { type: 'text/javascript' }))
mod = await Promise.race([import(/* @vite-ignore */ url), timeout(IMPORT_TIMEOUT_MS)])
```

后果（写插件时必须知道）：

- `import.meta.url` = `blob:file:///<uuid>`，**任何相对路径 fetch 都不可能成功**
- 只允许 import `@hermes/plugin-sdk` 和 `react`（`unsupportedImports()` 静态扫描），
  其余一律 `unsupported import: …`
- 有 `IMPORT_TIMEOUT_MS`：模块求值卡住会被判成 `import timed out`
- 超过 512 KiB 直接报 `plugin.js exceeds this shell's 512 KiB read limit`

## 3. 默认开关（`runtime-loader.ts:686` 附近）

```ts
defaultEnabled: marker ? false : undefined
```

`marker` = 目录里的 `.hermes-package.json`（含 `package` 字段，Electron 的 reconcile 写）。
带标记 = 某 agent 包的桌面半体 = **默认关闭**，要等 UI 开关。

## 4. 开关存哪（`plugins-store.ts`）

```ts
const DECISIONS_KEY = 'hermes.desktop.pluginDecisions.v2'   // localStorage
// 读取时：缺省 → 插件自己的 defaultEnabled
```

**不读** `config.yaml` 的 `plugins.enabled`；`hermes plugins enable <name>` 对桌面侧无效。

## 5. 验证通道

`%LOCALAPPDATA%\hermes\logs\desktop.log` 里只有 `[renderer console:main]` 与
`[renderer error:main]` 两类——即 renderer 的 `warn`/`error`。

- ❌ `localStorage.setItem` 探针（本机静默失败，leveldb 里查不到）
- ❌ `document.title = …`（OS 标题由主进程控制，看不到）
- ❌ 截图读角标（能看见，但每轮都要人肉看图）
- ✅ `console.error('TAG …')` → `grep -ai TAG desktop.log`

## 6. 已装插件的实际形态（本机）

```
%LOCALAPPDATA%\hermes\desktop-plugins\
  accent-picker\ chroma\ theme-engine\      ← 市场安装，带 .hermes-package.json
  chat-distinction\ hermes-lang-zh\         ← 本地源码包（plugins/<name>/desktop 同步来）
  catalog-zh\plugin.js                      ← 无标记 = 默认启用
```

`chat-distinction` / `hermes-lang-zh` 能跑是因为**用户在插件页手动开过**（localStorage 决定），
不是配置文件的功劳。

## 7. 语言包另一个坑

生成的 i18n bundle 里裸标识符（`sessionCommands: enSessionCommands`）语法合法、`node --check`
通过，但模块求值抛 `ReferenceError`，宿主提示
`Plugin "x" failed to load: enSessionCommands is not defined`，整包不生效。
验收要用 `node -e "import('file:///…')…"`，不是 `--check`。
