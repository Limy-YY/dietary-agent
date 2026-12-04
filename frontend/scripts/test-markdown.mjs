/**
 * Markdown 渲染单测：<small> 白名单 + 其他 HTML 继续转义。
 * 用法：node scripts/test-markdown.mjs
 */
import assert from 'node:assert/strict'
import { renderMarkdown } from '../src/utils/markdown.js'

const cases = [
  {
    name: '<small> 渲染为免责小字',
    input: '<small>以上为一般营养参考</small>',
    includes: ['<small class="md-disclaimer">以上为一般营养参考</small>'],
    excludes: ['&lt;small&gt;']
  },
  {
    name: '<small> 内保留 Markdown 强调',
    input: '<small>**仅供参考**</small>',
    includes: ['<small class="md-disclaimer"><strong>仅供参考</strong></small>']
  },
  {
    name: '<small> 属性被丢弃，只保留统一 class',
    input: '<small class="x" style="color:red">免责</small>',
    includes: ['<small class="md-disclaimer">免责</small>'],
    excludes: ['class="x"', 'style=']
  },
  {
    name: 'script 继续转义',
    input: '<script>alert(1)</script>',
    includes: ['&lt;script&gt;alert(1)&lt;/script&gt;'],
    excludes: ['<script>']
  },
  {
    name: 'img onerror 继续转义',
    input: '<img src=x onerror=alert(1)>',
    includes: ['&lt;img src=x onerror=alert(1)&gt;'],
    excludes: ['<img']
  },
  {
    name: '孤立的 </small> 保持文本',
    input: '孤立 </small> 标签',
    includes: ['&lt;/small&gt;'],
    excludes: ['</small>']
  },
  {
    name: '代码里的 <small> 不转换',
    input: '代码 `<small>不转换</small>`',
    includes: ['<code>&lt;small&gt;不转换&lt;/small&gt;</code>'],
    excludes: ['md-disclaimer']
  },
  {
    name: '未闭合的 <small> 自动补齐，不把后续正文括进小字',
    input: '<small>没有收尾',
    includes: ['<small class="md-disclaimer">没有收尾</small></p>']
  },
  {
    name: '跨段落未闭合只闭合本段，不污染下一段',
    input: '<small>第一段开头\n\n第二段正文',
    includes: [
      '<small class="md-disclaimer">第一段开头</small></p>',
      '<p>第二段正文</p>'
    ]
  },
  {
    name: '代码块里的未闭合 <small> 不补标签',
    input: '```\n<small>代码\n```',
    includes: ['&lt;small&gt;代码'],
    excludes: ['md-disclaimer']
  }
]

let passed = 0
for (const c of cases) {
  const out = renderMarkdown(c.input)
  for (const s of c.includes || []) {
    assert.ok(out.includes(s), `${c.name}\n期望包含：${s}\n实际输出：${out}`)
  }
  for (const s of c.excludes || []) {
    assert.ok(!out.includes(s), `${c.name}\n期望不包含：${s}\n实际输出：${out}`)
  }
  passed += 1
  console.log(`  ✓ ${c.name}`)
}

console.log(`\nMarkdown 单测：${passed}/${cases.length} 通过`)
