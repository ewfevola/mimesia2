/* MiMesia · Area riservata: modifica dei contenuti del sito.
   Legge e salva i file data/*.json passando dal servizio Cloudflare (che custodisce il token GitHub).
   Lo schema dei campi arriva da admin/schema.json, generato da .pages.yml. */
(function () {
  'use strict';
  const CSS = `
.ed-wrap{margin-top:6px}
.ed-sez{display:grid;grid-template-columns:repeat(auto-fill,minmax(210px,1fr));gap:10px;margin-top:16px}
.ed-sez button{text-align:left;border-radius:18px;border:1px solid rgba(255,255,255,.14);background:rgba(255,255,255,.07);color:#fff;padding:16px;font:600 16px Figtree,sans-serif;cursor:pointer}
.ed-sez button:hover{background:rgba(255,255,255,.12)}
.ed-top{display:flex;align-items:center;gap:10px;flex-wrap:wrap;margin:10px 0 4px}
.ed-top h2{margin:0;font:400 26px/1.2 Fraunces,Georgia,serif;color:#fff;flex:1}
.ed-b{background:none;border:1px solid rgba(255,255,255,.3);color:#fff;border-radius:999px;padding:8px 14px;font:600 14px Figtree,sans-serif;cursor:pointer}
.ed-b.pri{background:#f0b48a;border-color:#f0b48a;color:#2a1b36}
.ed-b.warn{border-color:rgba(255,150,130,.6);color:#ffc9bd}
.ed-b:disabled{opacity:.5;cursor:default}
.ed-f{display:block;margin:14px 0}
.ed-f>.ed-l{display:block;font:600 14px Figtree,sans-serif;color:rgba(239,233,243,.85);margin-bottom:6px}
.ed-f input[type=text],.ed-f input[type=number],.ed-f input[type=date],.ed-f textarea,.ed-f select{width:100%;box-sizing:border-box;border-radius:14px;border:1.5px solid rgba(255,255,255,.22);background:rgba(15,10,24,.4);color:#fff;font:400 16px/1.45 Figtree,sans-serif;padding:11px 14px;outline:none;color-scheme:dark}
.ed-f textarea{min-height:96px;resize:vertical}
.ed-f textarea.rt{min-height:260px;font-family:ui-monospace,Menlo,monospace;font-size:15px}
.ed-f input:focus,.ed-f textarea:focus,.ed-f select:focus{border-color:#ffd3a8}
.ed-h{font-size:13px;color:rgba(239,233,243,.6);margin-top:5px}
.ed-chk{display:flex;align-items:center;gap:10px;font:500 16px Figtree,sans-serif;color:#fff;cursor:pointer}
.ed-chk input{width:22px;height:22px;accent-color:#f0b48a}
.ed-grp{border:1px solid rgba(255,255,255,.12);border-radius:20px;padding:6px 16px 10px;margin:18px 0;background:rgba(255,255,255,.03)}
.ed-grp>legend{font:600 15px Figtree,sans-serif;color:#ffd3a8;padding:0 8px}
.ed-item{border:1px solid rgba(255,255,255,.12);border-radius:16px;margin:10px 0;background:rgba(15,10,24,.25)}
.ed-item>summary{list-style:none;cursor:pointer;padding:12px 14px;font:600 15px Figtree,sans-serif;color:#fff;display:flex;gap:8px;align-items:center}
.ed-item>summary::-webkit-details-marker{display:none}
.ed-item>summary::before{content:"▸";color:#f0b48a}
.ed-item[open]>summary::before{content:"▾"}
.ed-item>.ed-in{padding:0 14px 12px}
.ed-acts{display:flex;gap:6px;flex-wrap:wrap;margin-top:8px}
.ed-acts .ed-b{padding:6px 11px;font-size:13px}
.ed-row{display:flex;gap:6px;margin:6px 0}
.ed-row input{flex:1}
.ed-media{display:flex;flex-direction:column;gap:8px}
.ed-media img{max-width:220px;max-height:160px;border-radius:12px;object-fit:cover}
.ed-media audio,.ed-media video{max-width:100%}
.ed-media .p{font-size:13px;color:rgba(239,233,243,.7);word-break:break-all}
.ed-bar{position:sticky;bottom:0;z-index:5;margin:24px -6px 0;padding:12px;border-radius:18px;background:rgba(26,20,36,.96);box-shadow:0 -6px 24px rgba(0,0,0,.35);display:flex;gap:10px;align-items:center;flex-wrap:wrap}
.ed-bar .st{flex:1;min-width:160px;font-size:14px;color:#ffe2c9}
.ed-msg{margin:16px 0;font-size:15px;color:#ffe2c9;background:rgba(224,125,74,.14);border-radius:14px;padding:12px 14px}`;

  let api, root, schema = null, cur = null, dirty = false;
  const el = (tag, attrs, ...kids) => {
    const n = document.createElement(tag);
    for (const k in attrs || {}) {
      if (k === 'class') n.className = attrs[k];
      else if (k === 'text') n.textContent = attrs[k];
      else if (k.startsWith('on')) n.addEventListener(k.slice(2), attrs[k]);
      else if (attrs[k] !== false && attrs[k] != null) n.setAttribute(k, attrs[k] === true ? '' : attrs[k]);
    }
    kids.flat().forEach(k => k != null && n.append(k.nodeType ? k : document.createTextNode(String(k))));
    return n;
  };
  const mark = () => { dirty = true; const s = root.querySelector('.ed-bar .st'); if (s) s.textContent = 'Modifiche non salvate'; };
  // Non salvare contenitori vuoti creati solo per mostrare il modulo (il sito userebbe un elenco vuoto al posto dei testi predefiniti)
  const isObj = v => v && typeof v === 'object' && !Array.isArray(v);
  function prune(o, orig) {
    if (Array.isArray(o)) { o.forEach((v, i) => prune(v, Array.isArray(orig) ? orig[i] : undefined)); return o; }
    if (!isObj(o)) return o;
    Object.keys(o).forEach(k => {
      const ov = isObj(orig) ? orig[k] : undefined;
      prune(o[k], ov);
      const v = o[k];
      const empty = v === '' || v == null || (Array.isArray(v) && !v.length) || (isObj(v) && !Object.keys(v).length);
      if (ov === undefined && empty) delete o[k];
    });
    return o;
  }
  const label = t => String(t || '').replace(/^\d+b?\s*·\s*/, '');

  async function loadSchema() {
    if (schema) return schema;
    const r = await fetch('admin/schema.json?v=' + Date.now());
    schema = await r.json();
    return schema;
  }

  /* ---------- campi ---------- */
  function media(def, obj, key) {
    const box = el('div', { class: 'ed-media' });
    const kind = def.t === 'image' ? 'immagini' : (def.m || 'immagini');
    const show = (src, local) => {
      box.querySelectorAll('img,audio,video,.p').forEach(n => n.remove());
      const v = obj[key];
      if (v) {
        if (kind === 'immagini') box.prepend(el('img', { src: local || v, alt: '' }));
        else if (kind === 'audio') box.prepend(el('audio', { src: local || v, controls: true, preload: 'none' }));
        box.prepend(el('div', { class: 'p', text: v + (local ? '  (appena caricato: sarà online dopo il salvataggio)' : '') }));
      } else box.prepend(el('div', { class: 'p', text: 'Nessun file' }));
    };
    const accept = { immagini: 'image/*', audio: 'audio/*', video: 'video/mp4,video/webm,video/quicktime' }[kind];
    const inp = el('input', { type: 'file', accept, hidden: true });
    const st = el('span', { class: 'ed-h' });
    inp.addEventListener('change', async () => {
      let file = inp.files[0]; if (!file) return;
      try {
        if (kind === 'immagini' && /jpe?g|png|webp/i.test(file.type) && file.size > 1.2e6) { st.textContent = 'Riduco la foto…'; file = await shrink(file); }
        if (file.size > 24e6) { st.textContent = 'Il file è troppo grande (massimo 24 MB). Prova a comprimerlo.'; return; }
        st.textContent = 'Caricamento in corso…';
        const data = await new Promise((ok, ko) => { const fr = new FileReader(); fr.onload = () => ok(fr.result); fr.onerror = ko; fr.readAsDataURL(file); });
        const r = await api('/carica', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ media: kind, nome: file.name || 'foto.jpg', base64: String(data).split(',')[1] }) });
        const j = await r.json();
        if (!r.ok || !j.ok) throw new Error(j.errore || r.status);
        obj[key] = j.path; mark(); st.textContent = 'Caricato. Ricordati di salvare.';
        show(j.path, kind === 'video' ? null : data);
      } catch (e) { st.textContent = 'Caricamento non riuscito. ' + why(e); }
      inp.value = '';
    });
    box.append(el('div', { class: 'ed-acts' },
      el('button', { type: 'button', class: 'ed-b', text: obj[key] ? 'Sostituisci' : 'Carica', onclick: () => inp.click() }),
      el('button', { type: 'button', class: 'ed-b warn', text: 'Rimuovi', onclick: () => { obj[key] = ''; mark(); show(); } })
    ), inp, st);
    show();
    return box;
  }

  function shrink(file) {
    return new Promise((ok) => {
      const img = new Image();
      img.onload = () => {
        const max = 2000, k = Math.min(1, max / Math.max(img.width, img.height));
        const c = document.createElement('canvas'); c.width = Math.round(img.width * k); c.height = Math.round(img.height * k);
        c.getContext('2d').drawImage(img, 0, 0, c.width, c.height);
        c.toBlob(b => { URL.revokeObjectURL(img.src); ok(b ? new File([b], (file.name || 'foto').replace(/\.[^.]+$/, '') + '.jpg', { type: 'image/jpeg' }) : file); }, 'image/jpeg', 0.85);
      };
      img.onerror = () => ok(file);
      img.src = URL.createObjectURL(file);
    });
  }

  function input(def, obj, key) {
    const v = obj[key];
    switch (def.t) {
      case 'text': { const t = el('textarea', {}); t.value = v == null ? '' : v; t.addEventListener('input', () => { obj[key] = t.value; mark(); }); return t; }
      case 'rich-text': { const t = el('textarea', { class: 'rt' }); t.value = v == null ? '' : v; t.addEventListener('input', () => { obj[key] = t.value; mark(); }); return t; }
      case 'number': { const t = el('input', { type: 'number' }); t.value = v == null ? '' : v; t.addEventListener('input', () => { obj[key] = t.value === '' ? '' : Number(t.value); mark(); }); return t; }
      case 'date': { const t = el('input', { type: 'date' }); t.value = v ? String(v).slice(0, 10) : ''; t.addEventListener('input', () => { obj[key] = t.value; mark(); }); return t; }
      case 'boolean': {
        const t = el('input', { type: 'checkbox' }); t.checked = v == null ? !!def.d : !!v;
        t.addEventListener('change', () => { obj[key] = t.checked; mark(); });
        return el('label', { class: 'ed-chk' }, t, 'Sì');
      }
      case 'select': {
        const t = el('select', {}, el('option', { value: '', text: '—' }), (def.v || []).map(o => el('option', { value: o, text: o })));
        t.value = v == null ? '' : v; t.addEventListener('change', () => { obj[key] = t.value; mark(); }); return t;
      }
      case 'image': case 'file': return media(def, obj, key);
      default: { const t = el('input', { type: 'text' }); t.value = v == null ? '' : v; t.addEventListener('input', () => { obj[key] = t.value; mark(); }); return t; }
    }
  }

  function strList(def, obj, key) {
    if (!Array.isArray(obj[key])) obj[key] = obj[key] ? [String(obj[key])] : [];
    const arr = obj[key], box = el('div', {});
    const draw = () => {
      box.textContent = '';
      arr.forEach((s, i) => {
        const t = el('input', { type: 'text' }); t.value = s == null ? '' : s;
        t.addEventListener('input', () => { arr[i] = t.value; mark(); });
        box.append(el('div', { class: 'ed-row' }, t, el('button', { type: 'button', class: 'ed-b warn', text: '✕', 'aria-label': 'Togli', onclick: () => { arr.splice(i, 1); mark(); draw(); } })));
      });
      box.append(el('button', { type: 'button', class: 'ed-b', text: '+ Aggiungi', onclick: () => { arr.push(''); mark(); draw(); box.querySelectorAll('input')[arr.length - 1].focus(); } }));
    };
    draw();
    return box;
  }

  function title(def, it, i) {
    const f = (def.f || []).find(x => ['string', 'text'].includes(x.t) && it && it[x.n] && String(it[x.n]).trim());
    return f ? String(it[f.n]).trim().slice(0, 70) : 'Elemento ' + (i + 1);
  }

  function objList(def, obj, key) {
    if (!Array.isArray(obj[key])) obj[key] = [];
    const arr = obj[key], box = el('div', {});
    const draw = openIdx => {
      box.textContent = '';
      arr.forEach((it, i) => {
        if (!it || typeof it !== 'object') arr[i] = it = {};
        const sum = el('summary', { text: title(def, it, i) });
        const det = el('details', { class: 'ed-item', open: i === openIdx }, sum,
          el('div', { class: 'ed-in' }, fields(def.f, it),
            el('div', { class: 'ed-acts' },
              el('button', { type: 'button', class: 'ed-b', text: '↑ Su', disabled: i === 0, onclick: () => { [arr[i - 1], arr[i]] = [arr[i], arr[i - 1]]; mark(); draw(i - 1); } }),
              el('button', { type: 'button', class: 'ed-b', text: '↓ Giù', disabled: i === arr.length - 1, onclick: () => { [arr[i + 1], arr[i]] = [arr[i], arr[i + 1]]; mark(); draw(i + 1); } }),
              el('button', { type: 'button', class: 'ed-b warn', text: 'Elimina', onclick: () => { if (confirm('Eliminare “' + title(def, it, i) + '”?')) { arr.splice(i, 1); mark(); draw(); } } }))));
        det.addEventListener('input', () => { sum.textContent = title(def, it, i); });
        box.append(det);
      });
      box.append(el('button', { type: 'button', class: 'ed-b', text: '+ Aggiungi', onclick: () => { arr.push({}); mark(); draw(arr.length - 1); } }));
    };
    draw();
    return box;
  }

  function fields(defs, obj) {
    const frag = document.createDocumentFragment();
    (defs || []).forEach(def => {
      if (def.t === 'object' && !def.list) {
        if (!obj[def.n] || typeof obj[def.n] !== 'object' || Array.isArray(obj[def.n])) obj[def.n] = {};
        frag.append(el('fieldset', { class: 'ed-grp' }, el('legend', { text: def.l }), fields(def.f, obj[def.n])));
        return;
      }
      const ctl = def.t === 'object' ? objList(def, obj, def.n) : def.list ? strList(def, obj, def.n) : input(def, obj, def.n);
      const wrap = def.t === 'object' ? el('fieldset', { class: 'ed-grp' }, el('legend', { text: def.l }), ctl)
        : el('div', { class: 'ed-f' }, el('span', { class: 'ed-l', text: def.l }), ctl, def.t === 'rich-text' ? el('div', { class: 'ed-h', text: 'Riga vuota = nuovo paragrafo · **grassetto** · *corsivo* · ## sottotitolo · - elenco' }) : null, def.h ? el('div', { class: 'ed-h', text: def.h }) : null);
      frag.append(wrap);
    });
    return frag;
  }

  /* ---------- schermate ---------- */
  async function home() {
    if (dirty && !confirm('Ci sono modifiche non salvate. Uscire comunque?')) return;
    dirty = false; cur = null;
    root.textContent = '';
    root.append(el('p', { class: 'soft', text: 'Scegli la sezione da modificare. Le modifiche salvate compaiono sul sito dopo 1–2 minuti.' }));
    try {
      const [s, r] = await Promise.all([loadSchema(), api('/contenuti')]);
      const j = await r.json();
      if (!j.attivo) { root.append(el('div', { class: 'ed-msg', text: 'La modifica dei contenuti non è ancora attiva: nel servizio Cloudflare mancano GITHUB_TOKEN e REPO.' })); return; }
      root.append(el('div', { class: 'ed-sez' }, s.map(sez => el('button', { type: 'button', text: label(sez.l), onclick: () => open(sez) }))));
    } catch (e) { root.append(el('div', { class: 'ed-msg', text: 'Non riesco a caricare le sezioni. Controlla la connessione e riprova.' })); }
  }

  async function open(sez) {
    root.textContent = '';
    root.append(el('p', { class: 'soft', text: 'Caricamento…' }));
    let j;
    try { const r = await api('/contenuti/' + sez.id); j = await r.json(); if (!r.ok || !j.ok) throw new Error(j.errore || r.status); }
    catch (e) { root.textContent = ''; root.append(el('div', { class: 'ed-msg', text: 'Non riesco ad aprire la sezione. ' + why(e) }), el('button', { type: 'button', class: 'ed-b', text: '← Sezioni', onclick: home })); return; }
    cur = { sez, sha: j.sha, dati: j.dati && typeof j.dati === 'object' ? j.dati : {} };
    cur.orig = JSON.parse(JSON.stringify(cur.dati));
    dirty = false;
    const save = el('button', { type: 'button', class: 'ed-b pri', text: 'Salva modifiche' });
    const st = el('span', { class: 'st', text: 'Nessuna modifica' });
    save.addEventListener('click', async () => {
      save.disabled = true; st.textContent = 'Salvataggio…';
      try {
        const r = await api('/contenuti/' + sez.id, { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ dati: prune(JSON.parse(JSON.stringify(cur.dati)), cur.orig), sha: cur.sha }) });
        const k = await r.json();
        if (r.status === 409) { st.textContent = 'Questa sezione è stata modificata altrove (forse da Pages CMS). Riaprila per vedere la versione aggiornata, poi rifai la modifica.'; return; }
        if (!r.ok || !k.ok) throw new Error(k.errore || r.status);
        cur.sha = k.sha; cur.orig = prune(JSON.parse(JSON.stringify(cur.dati)), cur.orig); dirty = false; st.textContent = 'Salvato ✓ Il sito si aggiorna da solo in 1–2 minuti.';
      } catch (e) { st.textContent = 'Salvataggio non riuscito. ' + why(e); }
      finally { save.disabled = false; }
    });
    root.textContent = '';
    root.append(
      el('div', { class: 'ed-top' }, el('button', { type: 'button', class: 'ed-b', text: '← Sezioni', onclick: home }), el('h2', { text: label(sez.l) })),
      el('div', { class: 'ed-wrap' }, fields(sez.f, cur.dati)),
      el('div', { class: 'ed-bar' }, st, save)
    );
    scrollTo(0, 0);
  }

  // spiegazioni comprensibili per gli errori di GitHub
  const why = e => {
    const m = String(e && e.message || e);
    if (/github 401/.test(m)) return 'GitHub non riconosce il permesso salvato su Cloudflare (GITHUB_TOKEN). Va rifatto il token e incollato di nuovo nel servizio.';
    if (/github 403/.test(m)) return 'Il permesso GitHub non basta: il token deve avere "Contents: Read and write" sul repository del sito.';
    if (/github 404/.test(m)) return 'GitHub non trova il repository: controlla la voce REPO nel servizio (es. ewfevola/mimesia2) e che il token includa quel repository.';
    if (/github non collegato/.test(m)) return 'Nel servizio Cloudflare mancano GITHUB_TOKEN e REPO.';
    return m;
  };
  window.MiMesiaEditor = {
    mount(container, apiFn) {
      api = apiFn; root = container;
      if (!document.getElementById('ed-css')) document.head.append(el('style', { id: 'ed-css', text: CSS }));
      home();
    },
    isDirty: () => dirty
  };
  addEventListener('beforeunload', e => { if (dirty) { e.preventDefault(); e.returnValue = ''; } });
})();
