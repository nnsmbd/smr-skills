// Перенос чистого анализа структуры из рабочей версии e1b2ffd (02.10.2026).
// DOM-адаптер заменён на htmlparser2; сети, API компании и личных данных здесь нет.
const SKIP = new Set([
  'script', 'style', 'noscript', 'template', 'svg', 'math', 'canvas', 'iframe', 'object', 'embed',
  'video', 'audio', 'nav', 'aside', 'footer', 'menu', 'button', 'select', 'option', 'textarea', 'dialog',
])
const SKIP_ROLES = new Set(['navigation', 'complementary', 'contentinfo', 'banner'])
const BLOCK = new Set([
  'p', 'div', 'section', 'article', 'main', 'header', 'li', 'ul', 'ol', 'dl', 'dt', 'dd', 'table', 'tr',
  'td', 'th', 'pre', 'blockquote', 'figure', 'figcaption', 'h1', 'h2', 'h3', 'h4', 'h5', 'h6', 'br', 'hr',
])
// Ниже этого объёма страница почти наверняка рисуется скриптом в браузере.
const THIN_TEXT = 500
const MAX_HEADINGS = 200

const attr = (node, name) => node.attrs?.find((a) => a.name === name)?.value

function excluded(node) {
  if (SKIP.has(node.tagName)) return true
  if (SKIP_ROLES.has(attr(node, 'role'))) return true
  return Boolean(node.attrs?.some((a) =>
    a.name === 'hidden' ||
    (a.name === 'aria-hidden' && a.value === 'true') ||
    (a.name === 'style' && /display\s*:\s*none/i.test(a.value))))
}

const clean = (s) => s.replace(/\s+/g, ' ').trim()

function textParts(node, parts = []) {
  for (const child of node.childNodes ?? []) {
    if (child.nodeName === '#text') parts.push(child.value)
    else if (child.tagName && !excluded(child)) {
      const block = BLOCK.has(child.tagName)
      if (block) parts.push(' ')
      textParts(child, parts)
      if (block) parts.push(' ')
    }
  }
  return parts
}

const textOf = (node) => clean(textParts(node).join(''))
const textLength = (node) => Array.from(textOf(node)).length

/** Все видимые элементы с тегом из набора, по порядку документа. */
function findAll(node, match, out = []) {
  for (const child of node.childNodes ?? []) {
    if (!child.tagName || excluded(child)) continue
    if (match(child)) out.push(child)
    findAll(child, match, out)
  }
  return out
}

/** Счётчики и заголовки внутри выбранной области. */
function scan(root) {
  const r = { headings: [], tables: 0, lists: 0, codeBlocks: 0, inlineCode: 0, images: 0, times: [] }
  const visit = (node, inPre) => {
    for (const child of node.childNodes ?? []) {
      if (!child.tagName || excluded(child)) continue
      const tag = child.tagName
      if (tag === 'h1' || tag === 'h2' || tag === 'h3') {
        const text = textOf(child)
        if (text) r.headings.push({ level: Number(tag[1]), text: text.slice(0, 300) })
      } else if (tag === 'table') r.tables++
      else if ((tag === 'ul' || tag === 'ol') && (child.childNodes ?? []).filter((c) => c.tagName === 'li').length >= 2) r.lists++
      else if (tag === 'pre') r.codeBlocks++
      else if (tag === 'code' && !inPre) r.inlineCode++
      else if (tag === 'img') r.images++
      else if (tag === 'time' && attr(child, 'datetime')) r.times.push(attr(child, 'datetime'))
      visit(child, inPre || tag === 'pre')
    }
  }
  visit(root, false)
  return r
}

const PUBLISHED_META = new Set(['article:published_time', 'og:published_time', 'datepublished', 'date', 'pubdate', 'publish-date'])
const MODIFIED_META = new Set(['article:modified_time', 'og:updated_time', 'datemodified', 'last-modified'])

function findKey(value, key, depth = 0) {
  if (!value || typeof value !== 'object' || depth > 8) return null
  if (typeof value[key] === 'string' && value[key].trim()) return value[key].trim()
  for (const v of Object.values(value)) {
    const hit = findKey(v, key, depth + 1)
    if (hit) return hit
  }
  return null
}

/** Даты из разметки: meta, JSON-LD, затем первый <time datetime> в области. Не проверяются. */
function pageDates(doc, times) {
  let published = null, modified = null
  const all = (node, out = []) => {
    for (const child of node.childNodes ?? []) {
      if (!child.tagName) continue
      if (child.tagName === 'meta' || child.tagName === 'script') out.push(child)
      all(child, out)
    }
    return out
  }
  for (const el of all(doc)) {
    if (el.tagName === 'meta') {
      const name = (attr(el, 'property') || attr(el, 'name') || attr(el, 'itemprop') || '').toLowerCase()
      const content = attr(el, 'content')?.trim()
      if (!content) continue
      if (!published && PUBLISHED_META.has(name)) published = content
      if (!modified && MODIFIED_META.has(name)) modified = content
    } else if ((attr(el, 'type') || '').toLowerCase() === 'application/ld+json') {
      try {
        const data = JSON.parse((el.childNodes ?? []).map((c) => c.value || '').join(''))
        published ??= findKey(data, 'datePublished')
        modified ??= findKey(data, 'dateModified')
      } catch {
        // битый JSON-LD у чужой страницы - не наша забота, идём дальше
      }
    }
  }
  published ??= times[0] ?? null
  const cut = (v) => (v ? String(v).slice(0, 40) : null)
  return { published: cut(published), modified: cut(modified) }
}

let parserPromise
// htmlparser2 - открытая зависимость переносимого пакета, загружается только для HTML.
const loadParser = () => (parserPromise ??= import('htmlparser2').then(({parseDocument}) => {
  const convert = (node) => ({
    nodeName: node.type === 'text' ? '#text' : node.name ?? '#document',
    ...(node.name ? {tagName:node.name,attrs:Object.entries(node.attribs ?? {}).map(([name,value])=>({name,value}))} : {}),
    ...(node.type === 'text' ? {value:node.data} : {}),
    childNodes:(node.children ?? []).map(convert),
  });
  return html => convert(parseDocument(html,{decodeEntities:true}));
}))

/**
 * Структура HTML-страницы: область содержания (article, затем main, затем body),
 * заголовки H1-H3, длина видимого текста, таблицы, списки, код, картинки, даты.
 */
export async function analyzePageHtml(html) {
  const parse = await loadParser()
  const doc = parse(String(html))
  // У полного документа выбираемbody; у фрагмента корень документа — безопасная область разбора.
  const page = (doc.childNodes ?? []).find((n) => n.tagName === 'html')
  const body = (page?.childNodes ?? []).find((n) => n.tagName === 'body') ?? page ?? doc
  const bodyLength = textLength(body)
  const enough = (len) => len >= Math.max(400, bodyLength * 0.25)
  const longest = (nodes) => nodes.map((node) => ({ node, len: textLength(node) })).sort((a, b) => b.len - a.len)[0]

  let scope = 'body', root = body
  const article = longest(findAll(body, (n) => n.tagName === 'article' || attr(n, 'itemprop') === 'articleBody'))
  const main = longest(findAll(body, (n) => n.tagName === 'main' || attr(n, 'role') === 'main'))
  if (article && enough(article.len)) { scope = 'article'; root = article.node }
  else if (main && enough(main.len)) { scope = 'main'; root = main.node }

  const s = scan(root)
  let h1 = s.headings.filter((h) => h.level === 1).map((h) => h.text)
  let h1Source = 'scope'
  if (!h1.length) {
    // Заголовок статьи часто стоит над областью текста (articleBody без H1).
    h1 = findAll(body, (n) => n.tagName === 'h1').map(textOf).filter(Boolean).slice(0, 3)
    h1Source = h1.length ? 'page' : 'none'
  }
  const text = textOf(root)
  const length = Array.from(text).length
  const result = {
    scope,
    h1,
    h1Source,
    headings: s.headings.slice(0, MAX_HEADINGS),
    headingsTotal: s.headings.length,
    h2: s.headings.filter((h) => h.level === 2).length,
    h3: s.headings.filter((h) => h.level === 3).length,
    textLength: length,
    words: (text.match(/[\p{L}\p{N}]+/gu) ?? []).length,
    tables: s.tables,
    lists: s.lists,
    codeBlocks: s.codeBlocks,
    inlineCode: s.inlineCode,
    images: s.images,
    has: { tables: s.tables > 0, lists: s.lists > 0, code: s.codeBlocks + s.inlineCode > 0 },
    ...pageDates(doc, s.times),
  }
  if (length < THIN_TEXT) result.note = 'мало текста в HTML: страница, вероятно, собирается скриптом в браузере - открыть глазами'
  return result
}

