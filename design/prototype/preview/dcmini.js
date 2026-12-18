// A small stand-in for the canvas runtime, used only to preview .dc.html files locally.
(async function () {
  const q = new URLSearchParams(location.search);
  const file = q.get('file') || 'Home.dc.html';
  const src = await (await fetch(file + '?t=' + Date.now())).text();
  const xdc = src.slice(src.indexOf('<x-dc>') + 6, src.lastIndexOf('</x-dc>'));
  const helmet = xdc.slice(xdc.indexOf('<helmet>') + 8, xdc.indexOf('</helmet>'));
  let tpl = xdc.slice(xdc.indexOf('</helmet>') + 9);
  const m = src.match(/<script type="text\/x-dc" data-dc-script data-props='([^']*)'>([\s\S]*?)<\/script>/);
  const decl = JSON.parse(m[1].replace(/&#39;/g, "'").replace(/&amp;/g, '&'));
  document.title = (src.match(/<title>([^<]*)<\/title>/) || [])[1] || file;
  document.head.insertAdjacentHTML('beforeend', helmet);
  tpl = tpl.replace(/<sc-for\b/g, '<template data-k="for"').replace(/<\/sc-for>/g, '</template>')
           .replace(/<sc-if\b/g, '<template data-k="if"').replace(/<\/sc-if>/g, '</template>');
  const T = document.createElement('template'); T.innerHTML = tpl;
  const props = {};
  for (const [k, v] of Object.entries(decl)) if (k[0] !== '$' && v && 'default' in v) props[k] = v.default;
  if (q.get('props')) Object.assign(props, JSON.parse(q.get('props')));
  class DCLogic {
    constructor(p) { this.props = p || {}; this.state = {}; }
    setState(u) { const x = typeof u === 'function' ? u(this.state, this.props) : u; this.state = Object.assign({}, this.state, x); sched(); }
    forceUpdate() { sched(); }
  }
  const Component = new Function('DCLogic', m[2] + '\nreturn Component;')(DCLogic);
  const inst = new Component(props); inst.props = props; if (!inst.state) inst.state = {};
  window.__inst = inst;
  if (q.get('state')) Object.assign(inst.state, JSON.parse(q.get('state')));
  const HOLE = /\{\{([^}]*)\}\}/g;
  const whole = (s) => { const r = s.match(/^\s*\{\{([^}]*)\}\}\s*$/); return r ? r[1].trim() : null; };
  function get(scope, p) {
    p = p.trim();
    if (p === 'true') return true; if (p === 'false') return false; if (p === 'null') return null;
    if (/^-?\d+(\.\d+)?$/.test(p)) return +p;
    if (/^'.*'$|^".*"$/.test(p)) return p.slice(1, -1);
    const parts = p.split('.'); let v, found = false;
    for (const s of scope) if (s && parts[0] in s) { v = s[parts[0]]; found = true; break; }
    if (!found) { console.warn('missing hole', p, file); return undefined; }
    for (const k of parts.slice(1)) v = v == null ? undefined : v[k];
    return v;
  }
  const interp = (s, scope) => s.replace(HOLE, (_, p) => { const v = get(scope, p); return v == null ? '' : String(v); });
  const EV = { click: 'click', mouseenter: 'mouseenter', mouseleave: 'mouseleave', mousemove: 'mousemove', change: 'change', input: 'input', submit: 'submit', focus: 'focus', blur: 'blur' };
  function build(nodes, scope, parent) {
    for (const n of nodes) {
      if (n.nodeType === 3) { parent.appendChild(document.createTextNode(interp(n.nodeValue, scope))); continue; }
      if (n.nodeType !== 1) continue;
      const kids = n.content ? n.content.childNodes : n.childNodes;
      const k = n.getAttribute('data-k');
      if (n.localName === 'template' && k) {
        if (k === 'if') { if (get(scope, whole(n.getAttribute('value')))) build(kids, scope, parent); }
        else { const list = get(scope, whole(n.getAttribute('list'))) || []; const as = n.getAttribute('as');
          list.forEach((it, i) => build(kids, [{ [as]: it, $index: i }, ...scope], parent)); }
        continue;
      }
      const el = n.namespaceURI === 'http://www.w3.org/2000/svg' ? document.createElementNS(n.namespaceURI, n.localName) : document.createElement(n.localName);
      el.__h = {}; el.__p = {};
      for (const a of n.attributes) {
        const w = whole(a.value);
        if (/^on[a-z]+$/.test(a.name)) {
          const fn = w ? get(scope, w) : null; let ev = EV[a.name.slice(2)] || a.name.slice(2);
          if (ev === 'change' && (el.localName === 'textarea' || (el.localName === 'input' && !/checkbox|radio/.test(n.getAttribute('type') || '')))) ev = 'input';
          if (typeof fn === 'function') el.__h[ev] = fn;
          continue;
        }
        let v = w !== null ? get(scope, w) : interp(a.value, scope);
        if (/^(checked|value|selected|disabled)$/.test(a.name)) { el.__p[a.name] = w !== null ? v : (a.name === 'value' ? v : true); if (v === false || v == null) continue; }
        if (v === false || v == null) continue;
        if (a.name === 'href' && /\.dc\.html/.test(v)) v = '?file=' + v.replace(/^\.?\//, '');
        el.setAttribute(a.name, v === true ? '' : String(v));
      }
      build(kids, scope, el);
      parent.appendChild(el);
    }
  }
  function bind(el) {
    for (const ev of Object.keys(el.__h || {})) {
      if (!el.__b) el.__b = {};
      if (!el.__b[ev]) { el.__b[ev] = true; el.addEventListener(ev, (e) => { const f = el.__h[ev]; if (f) { if (ev === 'submit') e.preventDefault(); f(e); } }); }
    }
    for (const [k, v] of Object.entries(el.__p || {})) if (el[k] !== v && !(k === 'value' && document.activeElement === el && el.value === v)) { try { el[k] = v; } catch (e) {} }
  }
  function morph(a, b) {
    const ak = Array.from(a.childNodes), bk = Array.from(b.childNodes);
    for (let i = 0; i < bk.length; i++) {
      const x = ak[i], y = bk[i];
      if (!x) { a.appendChild(y); walk(y); continue; }
      if (x.nodeType !== y.nodeType || x.nodeName !== y.nodeName) { a.replaceChild(y, x); walk(y); continue; }
      if (y.nodeType === 3) { if (x.nodeValue !== y.nodeValue) x.nodeValue = y.nodeValue; continue; }
      for (const at of Array.from(x.attributes)) if (!y.hasAttribute(at.name)) x.removeAttribute(at.name);
      for (const at of Array.from(y.attributes)) if (x.getAttribute(at.name) !== at.value) x.setAttribute(at.name, at.value);
      x.__h = y.__h; x.__p = y.__p; bind(x);
      morph(x, y);
    }
    for (let i = ak.length - 1; i >= bk.length; i--) a.removeChild(ak[i]);
  }
  function walk(n) { if (n.nodeType === 1) { bind(n); n.childNodes.forEach(walk); } }
  const root = document.getElementById('root');
  let pending = false;
  function draw() {
    pending = false;
    const frag = document.createElement('div');
    build(T.content.childNodes, [inst.renderVals()], frag);
    morph(root, frag);
  }
  function sched() { if (!pending) { pending = true; Promise.resolve().then(draw); } }
  draw();
  if (inst.componentDidMount) inst.componentDidMount();
  window.__h = () => Math.max(document.documentElement.scrollHeight, root.scrollHeight);
  if (/[?&]measure/.test(location.search)) setTimeout(() => { document.body.setAttribute('data-h', String(window.__h())); }, 1500);
})();
