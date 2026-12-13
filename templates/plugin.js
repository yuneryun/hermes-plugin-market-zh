/**
 * 目录汉化 (catalog-zh) — template
 *
 * 宿主用 URL.createObjectURL + import() 加载本文件，所以：
 *   - import.meta.url 是 blob:，同级文件 fetch 不到 → 字典必须内嵌（__B64__ 注入）
 *   - plugin.js 超 512 KiB 被拒 → gzip + base64 + 截断中文
 *
 * 两条命中路径：
 *   1. fetch 拦截：URL 含 catalog 的 JSON 响应，逐条替换 description
 *   2. DOM 兜底：MutationObserver 扫文本节点，按英文简介前 32 字符匹配
 *
 * 探针一律走 console.error —— 宿主只把 renderer 的 warn/error 转发到 desktop.log。
 */

const ID = 'catalog-zh'
const HEAD = 32
// feed 被改写会让详情页正文变短（原文被截断的中文替掉），默认只做 DOM 层
const PATCH_FETCH = false
// 判据是「视觉上是否被 CSS 裁掉」，不是文本长度：卡片节点里存的是全文，靠
// -webkit-line-clamp 只显示两行，长度跟详情页正文一样长，分不开。
function looksClamped(el) {
  try {
    if (!el) return false
    const n = getComputedStyle(el).webkitLineClamp
    return !!n && n !== 'none' && n !== 'unset'
  } catch (e) { return false }
}
const B64 = '__B64__'

let MAP = null
let fetchHits = 0
let domHits = 0
let dictState = 'loading'

function zhFor(text) {
  if (!MAP || !text) return null
  const t = text.trim()
  if (t.length < HEAD) return null
  if (/[\u4e00-\u9fff]/.test(t.slice(0, 24))) return null   // 已经是中文，别二次替换
  return MAP.get(t.slice(0, HEAD)) || null
}

async function loadDict() {
  if (MAP) return MAP
  try {
    const bin = Uint8Array.from(atob(B64), c => c.charCodeAt(0))
    const stream = new Blob([bin]).stream().pipeThrough(new DecompressionStream('gzip'))
    const text = await new Response(stream).text()
    MAP = new Map(Object.entries(JSON.parse(text)))
    dictState = 'ok'
  } catch (e) {
    MAP = new Map()
    dictState = 'fail:' + (e && e.message ? String(e.message).slice(0, 40) : 'unknown')
  }
  return MAP
}

function patchFetch() {
  const orig = window.fetch
  if (!orig || orig.__czPatched) return
  const wrapped = async (...args) => {
    const res = await orig.apply(window, args)
    try {
      const input = args[0]
      const url = String(typeof input === 'string' ? input : (input && input.url) || '')
      if (!/catalog/i.test(url)) return res
      const ct = (res.headers.get('content-type') || '').toLowerCase()
      if (!ct.includes('json')) return res
      const data = await res.clone().json()
      const walk = o => {
        if (!o || typeof o !== 'object') return o
        if (Array.isArray(o)) { o.forEach(walk); return o }
        if (typeof o.description === 'string') {
          const hit = zhFor(o.description)
          if (hit) { o.description = hit; fetchHits++ }
        }
        for (const k in o) {
          if (k !== 'description' && o[k] && typeof o[k] === 'object') walk(o[k])
        }
        return o
      }
      walk(data)
      return new Response(JSON.stringify(data), { status: res.status, statusText: res.statusText, headers: res.headers })
    } catch (e) { return res }
  }
  wrapped.__czPatched = true
  origFetch = orig
  window.fetch = wrapped
}

const seen = new WeakSet()

function scanText(root) {
  if (!MAP || !MAP.size || !root) return
  const walker = document.createTreeWalker(root, NodeFilter.SHOW_TEXT, null)
  let n
  while ((n = walker.nextNode())) {
    if (seen.has(n)) continue
    const el = n.parentElement
    if (!el) continue
    // 别碰聊天消息和输入框
    if (el.closest('[data-slot^="aui_"], input, textarea, [contenteditable="true"]')) { seen.add(n); continue }
    const hit = zhFor(n.nodeValue)
    // 只替换视觉上被裁的节点：详情页正文没被裁 → 原样保留英文全文，零内容丢失
    if (hit && (looksClamped(el) || looksClamped(el.parentElement))) { n.nodeValue = hit; domHits++ }
    seen.add(n)
  }
}

let observer = null
let origFetch = null

function startObserver() {
  let timer = null
  observer = new MutationObserver(() => {
    if (timer) return
    timer = setTimeout(() => { timer = null; scanText(document.body) }, 250)
  })
  observer.observe(document.body, { childList: true, subtree: true, characterData: true })
  scanText(document.body)
}

function probe(tag) {
  try {
    console.error(`CATALOG-ZH[${tag}] dict=${MAP ? MAP.size : 0} ${dictState} fetch=${fetchHits} dom=${domHits}`)
  } catch (e) {}
}

export default {
  id: ID,
  name: '目录汉化',
  description: '把插件市场里的英文简介换成中文（语言包覆盖不到的内容层）。',
  defaultEnabled: true,
  register(ctx) {
    console.error('CATALOG-ZH register() reached')
    const boot = () => {
      try {
        if (PATCH_FETCH) patchFetch()
        if (document.body) startObserver()
        probe('boot')
        setTimeout(() => probe('t3'), 3000)
        setTimeout(() => probe('t8'), 8000)
      } catch (e) { console.error('CATALOG-ZH boot failed: ' + e) }
    }
    if (document.body) boot()
    else document.addEventListener('DOMContentLoaded', boot, { once: true })
    loadDict().then(() => probe('dict'))
    if (typeof ctx?.onDispose === 'function') {
      // 热重载先 dispose 旧实例再注册新实例；不收尾就会让旧观察器抢同一批节点
      ctx.onDispose(() => {
        MAP = null
        try { observer && observer.disconnect() } catch (e) {}
        try { if (window.fetch && window.fetch.__czPatched && origFetch) window.fetch = origFetch } catch (e) {}
      })
    }
  }
}
