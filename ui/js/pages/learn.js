import { api, must } from '../api.js';
import { icon } from '../icons.js';
import { $, $$, esc, toast, copyText } from '../ui.js';
import { go } from '../router.js';

function makeDocsPage(kind, id, title, ic) {
  return {
    id,
    title,
    icon: ic,
    full: true,
    async mount(box) {
      this.box = box;
      box.innerHTML = `<div class="docs"><div class="docs-nav" id="dc-nav"></div><div class="docs-body" id="dc-body"></div></div>`;
      this.list = await api.docs_list(kind);
      const progress = JSON.parse(localStorage.getItem(`cf-read-${kind}`) || '[]');
      this.read = new Set(progress);
      this.renderNav();
      if (!document.getElementById('code-css').textContent) document.getElementById('code-css').textContent = (await api.docs_css()).css;
    },
    show(params) {
      const docId = params?.id || this.cur || this.list?.[0]?.id;
      if (docId) this.open(docId);
    },
    renderNav() {
      $('#dc-nav', this.box).innerHTML = `<div class="row" style="padding:0 8px 10px"><b class="grow">${title}</b><button class="btn btn-sm btn-ghost" id="dc-export" title="导出为静态网站">${icon('globe', 'sm')}导出网站</button></div>
        ${this.list.map((d, i) => `<a href="#/${id}?id=${d.id}" class="${d.id === this.cur ? 'on' : ''}" data-id="${d.id}"><span class="num">${this.read.has(d.id) ? '✓' : kind === 'tutorial' ? i + 1 : icon('file', 'sm')}</span><span>${esc(d.title)}</span></a>`).join('')}
        <div class="muted small" style="padding:14px 10px">${kind === 'tutorial' ? `已完成 ${this.read.size} / ${this.list.length} 课` : ''}</div>`;
      $('#dc-export', this.box).onclick = async () => {
        const r = await must(api.docs_export());
        toast(`已导出 ${r.pages} 页到 docs 资料夹`, 'ok', '教学网站已产生');
        api.open_path(r.path);
      };
    },
    async open(docId) {
      this.cur = docId;
      const r = await api.docs_render(kind, docId);
      if (r.ok === false) return;
      this.read.add(docId);
      localStorage.setItem(`cf-read-${kind}`, JSON.stringify([...this.read]));
      this.renderNav();
      const body = $('#dc-body', this.box);
      const prevT = this.list.find((d) => d.id === r.prev)?.title;
      const nextT = this.list.find((d) => d.id === r.next)?.title;
      body.innerHTML = `<article class="prose">${kind === 'tutorial' ? `<div class="muted small" style="margin-bottom:6px">第 ${r.index} 课 / 共 ${r.count} 课</div>` : ''}${r.html}
        <div class="pager">${r.prev ? `<button data-go="${r.prev}"><small>← 上一篇</small>${esc(prevT)}</button>` : '<span style="flex:1"></span>'}
        ${r.next ? `<button class="nx" data-go="${r.next}"><small>下一篇 →</small>${esc(nextT)}</button>` : '<span style="flex:1"></span>'}</div></article>`;
      body.scrollTop = 0;
      $$('[data-go]', body).forEach((b) => (b.onclick = () => go(id, { id: b.dataset.go })));
      $$('[data-action="create-from-template"]', body).forEach((b) => (b.onclick = () => go('projects', { new: 1, template: b.dataset.template })));
      $$('.codehilite', body).forEach((pre) => {
        const btn = document.createElement('button');
        btn.className = 'btn btn-sm copy'; btn.innerHTML = icon('copy', 'sm');
        btn.onclick = () => copyText(pre.innerText);
        pre.appendChild(btn);
      });
      $$('a[href^="http"]', body).forEach((a) => (a.onclick = (e) => { e.preventDefault(); api.open_url(a.href); }));
      $$('a[href^="#/"]', body).forEach((a) => (a.onclick = null));
      for (const img of $$('img[src^="cf-doc-img/"]', body)) {
        const name = img.getAttribute('src').split('/').pop();
        const r2 = await api.docs_image(kind, name);
        if (r2.src) img.src = r2.src;
      }
    },
  };
}

export const learnPage = makeDocsPage('tutorial', 'learn', '教学课程', 'book');
export const manualPage = makeDocsPage('manual', 'manual', '使用说明书', 'manual');
