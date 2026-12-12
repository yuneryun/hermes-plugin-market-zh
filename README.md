# hermes-plugin-market-zh

把 **Hermes Desktop 插件市场**里那一堆英文简介换成中文。

界面壳子（`插件 / 技能 / 连接器 / 搜索插件`）由 i18n 语言包负责，那些本来就能翻；
翻不到的是**条目内容**——插件名和 `description` 是目录 feed 的数据，不是 i18n 键。
所以这个方案是一个**纯前端桌面插件**：拦 `fetch` 改 JSON，`MutationObserver` 兜底改 DOM。

```
插件市场（英文）
  ↓ fetch 拦截 / DOM 文本替换
插件市场（中文）· 3003 条简介 · 单文件 359 KiB
```

## 它解决的三件真问题

这三条不是猜的，是从 `NousResearch/hermes-agent` 的加载器源码读出来、并在 v1.0.2 上实测确认的：

1. **带 `.hermes-package.json` 的插件默认关闭** —— `runtime-loader.ts` 里
   `defaultEnabled: marker ? false : undefined`。所以本地插件想免开关，就别放这个标记。
2. **桌面插件开关存在 localStorage，不读 `config.yaml`** ——
   `hermes plugins enable xxx` 对桌面侧完全无效，改了也没用。
3. **`plugin.js` 是以 Blob URL 求值的** —— `URL.createObjectURL` + `import()`，所以
   `import.meta.url` 是 `blob:`，同级 `.json` 永远 fetch 不到；字典**必须内嵌**。
   而内嵌体积又卡在 **512 KiB**（超了直接拒载）→ 只能 gzip + base64 + 截断。

## 用法

```bash
python scripts/build_plugin.py \
  --catalog "$LOCALAPPDATA/hermes/cache/plugin-catalog.json" \
  --zh      "$LOCALAPPDATA/hermes/cache/catalog-zh.json" \
  --out     "$LOCALAPPDATA/hermes/desktop-plugins/catalog-zh/plugin.js" \
  --max-chars 80
```

`catalog-zh.json` 是 `{ 插件名: 中文简介 }` 映射，自己生成（LLM 批量翻译或人工）即可。

然后**重启一次** Hermes Desktop（新目录只在启动时进加载清单，`reload` 不认新插件），
验证看日志而不是看界面：

```bash
grep -ai "CATALOG-ZH" "$LOCALAPPDATA/hermes/logs/desktop.log" | tail -5
# CATALOG-ZH register() reached
# CATALOG-ZH[dict] dict=3003 ok fetch=0 dom=0
```

## 目录

| 路径 | 作用 |
|---|---|
| `SKILL.md` | Hermes Agent 技能本体（含完整流程与坑） |
| `scripts/build_plugin.py` | 生成内嵌字典的 `plugin.js`，带 512 KiB 断言 |
| `scripts/fix_undefined_idents.py` | 循环修生成物的裸标识符（`ReferenceError` 炸弹） |
| `templates/plugin.js` | 插件骨架：fetch 拦截 + DOM 兜底 + 日志探针 |
| `references/desktop-plugin-loader.md` | 加载器源码要点、行号、报错原文 |

## 体积实测（3003 条）

| 中文截断 | 原始 JSON | gzip | base64（内嵌大小） | 判定 |
|---|---|---|---|---|
| 全文 | 2694 KiB | 1115 KiB | 1487 KiB | ❌ |
| 110 字 | 769 KiB | 343 KiB | 458 KiB | ✅ 勉强 |
| **80 字** | 595 KiB | 266 KiB | **354 KiB** | ✅ 推荐 |

## 取舍

- **插件名保留英文**（`Bubblewrap`、`Accent Picker`）——产品名硬译更陌生，只翻简介。
- 中文截 80 字：卡片本来就两行截断，够用。要全文得拆成多个插件，每个 ≤512 KiB。

## 许可

MIT
