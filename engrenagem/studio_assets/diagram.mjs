const MAX_NODES = 100;
const MAX_EDGES = 200;
const MAX_COORD = 10000;
const ID = /^[A-Za-z][A-Za-z0-9_-]{0,47}$/u;
const NON_PRINTABLE = /(?! )[\p{C}\p{Z}]/u;
const utf8 = new TextEncoder();

function shape(value, required, optional = []) {
  if (!value || typeof value !== 'object' || Array.isArray(value) ||
      required.some(key => !Object.hasOwn(value, key)) ||
      Object.keys(value).some(key => !required.includes(key) && !optional.includes(key))) {
    throw new Error('O diagrama contém campos ausentes ou desconhecidos.');
  }
}

function coordinate(value) {
  if (!Number.isInteger(value) || value < 0 || value > MAX_COORD) {
    throw new Error(`Cada coordenada deve ser um inteiro de 0 a ${MAX_COORD}.`);
  }
  return value === 0 ? 0 : value;
}

function label(value, maxBytes) {
  if (typeof value !== 'string' || !value.trim() || NON_PRINTABLE.test(value) ||
      utf8.encode(value).length > maxBytes) {
    throw new Error(`Informe um rótulo imprimível de até ${maxBytes} bytes em UTF-8.`);
  }
  return value;
}

function normalize(value, maxLabelBytes, maxEdges) {
  shape(value, ['nos', 'arestas']);
  if (!Array.isArray(value.nos) || value.nos.length > MAX_NODES ||
      !Array.isArray(value.arestas) || value.arestas.length > maxEdges) {
    throw new Error('Listas de nós ou conexões inválidas ou acima do limite.');
  }
  const ids = new Set();
  const nos = Array.from(value.nos, node => {
    shape(node, ['id', 'rotulo'], ['x', 'y']);
    const { id, rotulo, x = 0, y = 0 } = node;
    if (typeof id !== 'string' || !ID.test(id)) throw new Error('Identificador de nó inválido.');
    if (ids.has(id)) throw new Error('Identificador de nó duplicado.');
    ids.add(id);
    return { id, rotulo: label(rotulo, maxLabelBytes), x: coordinate(x), y: coordinate(y) };
  });
  const arestas = Array.from(value.arestas, edge => {
    shape(edge, ['de', 'para']);
    const { de, para } = edge;
    if (!ids.has(de) || !ids.has(para)) throw new Error('A conexão aponta para um nó inexistente.');
    return { de, para };
  });
  return { nos, arestas };
}

export function normalizeDiagram(value) {
  return normalize(value, 160, MAX_EDGES);
}

const SVG = 'http://www.w3.org/2000/svg';
const BOX_W = 184;
const BOX_H = 44;
const EMPTY = { nos: [], arestas: [] };
let diagramCount = 0;

function createCanvas(doc) {
  function part(tag, attrs, content) {
    const el = doc.createElementNS(SVG, tag);
    for (const [name, value] of Object.entries(attrs)) el.setAttribute(name, value);
    if (content !== undefined) el.textContent = content;
    return el;
  }
  const arrowId = `studio-diagram-arrow-${++diagramCount}`;
  const svg = part('svg', {
    class: 'diagram-canvas', role: 'img', width: 900, height: 540,
    'aria-label': 'Diagrama visual. Consulte também a lista de nós e conexões.',
  });
  const defs = part('defs', {});
  const marker = part('marker', {
    id: arrowId, markerWidth: 8, markerHeight: 8, refX: 8, refY: 4, orient: 'auto', viewBox: '0 0 8 8',
  });
  marker.append(part('path', { class: 'diagram-arrow', d: 'M0 0 L8 4 L0 8 Z', fill: 'currentColor' }));
  defs.append(marker);
  const edgesLayer = part('g', { class: 'diagram-edges' });
  const nodesLayer = part('g', { class: 'diagram-nodes' });
  svg.append(defs, edgesLayer, nodesLayer);
  let nodes;
  let groups;
  let paths;

  function viewport(graph, zoom = 1, center) {
    const xs = graph.nos.map(node => node.x);
    const ys = graph.nos.map(node => node.y);
    const left = (xs.length ? Math.min(...xs) : 0) - 44;
    const top = (ys.length ? Math.min(...ys) : 0) - 72;
    const width = Math.max(660, (xs.length ? Math.max(...xs) : 0) + BOX_W + 44 - left);
    const height = Math.max(360, (ys.length ? Math.max(...ys) : 0) + BOX_H + 44 - top);
    const cx = zoom > 1 && center ? center.x + BOX_W / 2 : left + width / 2;
    const cy = zoom > 1 && center ? center.y + BOX_H / 2 : top + height / 2;
    svg.setAttribute('viewBox', `${cx - width / zoom / 2} ${cy - height / zoom / 2} ${width / zoom} ${height / zoom}`);
  }

  function draw(graph, selected, onPick) {
    nodes = new Map(graph.nos.map(node => [node.id, node]));
    groups = new Map();
    paths = graph.arestas.map(({ de, para }) => ({ de, para, el: part('path', {
      class: 'diagram-edge', d: edgePath(nodes.get(de), nodes.get(para)),
      'marker-end': `url(#${arrowId})`, stroke: 'currentColor', fill: 'none',
    }) }));
    edgesLayer.replaceChildren(...paths.map(item => item.el));
    nodesLayer.replaceChildren(...graph.nos.map(node => {
      const group = part('g', {
        class: node.id === selected ? 'diagram-node is-selected' : 'diagram-node',
        'data-node-id': node.id, transform: `translate(${node.x} ${node.y})`,
      });
      const chars = Array.from(node.rotulo);
      group.append(part('title', {}, `${node.id} — ${node.rotulo}`),
        part('rect', { class: 'diagram-node-box', width: BOX_W, height: BOX_H, rx: 6,
          fill: 'Canvas', stroke: 'currentColor' }),
        part('text', { class: 'diagram-node-label', x: BOX_W / 2, y: BOX_H / 2,
          'text-anchor': 'middle', 'dominant-baseline': 'middle', fill: 'currentColor' },
        chars.length <= 18 ? node.rotulo : `${chars.slice(0, 17).join('')}…`));
      if (onPick) group.addEventListener('pointerdown', event => onPick(event, node));
      groups.set(node.id, group);
      return group;
    }));
  }

  function preview(node) {
    nodes.set(node.id, node);
    groups.get(node.id).setAttribute('transform', `translate(${node.x} ${node.y})`);
    for (const { de, para, el } of paths) {
      if (de === node.id || para === node.id) el.setAttribute('d', edgePath(nodes.get(de), nodes.get(para)));
    }
  }

  function highlight(id) {
    for (const [key, group] of groups) group.setAttribute('class', key === id ? 'diagram-node is-selected' : 'diagram-node');
  }

  function projector() {
    const matrix = svg.getScreenCTM()?.inverse();
    if (!matrix) return null;
    const point = svg.createSVGPoint();
    return event => {
      point.x = event.clientX;
      point.y = event.clientY;
      return point.matrixTransform(matrix);
    };
  }
  return { svg, draw, viewport, preview, highlight, projector };
}

function edgePath(a, b) {
  const dx = b.x - a.x;
  const dy = b.y - a.y;
  const ax = a.x + BOX_W / 2;
  const ay = a.y + BOX_H / 2;
  if ((dx === 0 && dy === 0) || (Math.abs(dx) < BOX_W && Math.abs(dy) < BOX_H)) {
    return `M${ax + 26} ${a.y} C${ax + 58} ${a.y - 62} ${b.x + 36} ${b.y - 62} ${b.x + 55} ${b.y}`;
  }
  const factor = Math.min(BOX_W / 2 / Math.abs(dx), BOX_H / 2 / Math.abs(dy));
  return `M${ax + dx * factor} ${ay + dy * factor} L${ax + dx * (1 - factor)} ${ay + dy * (1 - factor)}`;
}

function html(doc) {
  const make = (tag, className, text) => {
    const el = doc.createElement(tag);
    if (className) el.setAttribute('class', className);
    if (text !== undefined) el.textContent = text;
    return el;
  };
  const field = (label, input) => {
    const wrap = make('label', 'diagram-field');
    wrap.append(make('span', '', label), input);
    return wrap;
  };
  const option = (value, text) => {
    const el = make('option', '', text);
    el.value = value;
    return el;
  };
  const button = (text, onClick) => {
    const el = make('button', 'diagram-button', text);
    el.type = onClick ? 'button' : 'submit';
    if (onClick) el.addEventListener('click', onClick);
    return el;
  };
  return { make, field, option, button };
}

function createInspector({ make, field, option, button }, actions) {
  const root = make('div', 'diagram-inspector');
  const controls = make('fieldset');
  const nodeSelect = make('select');
  nodeSelect.addEventListener('change', () => actions.select(nodeSelect.value));
  const add = button('Adicionar nó', actions.addNode);
  const remove = button('Remover nó', actions.removeNode);
  const form = make('form', 'diagram-node-form');
  form.noValidate = true;
  const id = make('input');
  id.maxLength = 48;
  const title = make('input');
  const x = make('input');
  const y = make('input');
  for (const input of [x, y]) {
    input.type = 'number';
    input.min = '0';
    input.max = String(MAX_COORD);
    input.step = '1';
  }
  const apply = button('Aplicar alterações do nó');
  form.append(field('ID', id), field('Rótulo', title), field('X', x), field('Y', y), apply);
  form.addEventListener('submit', event => {
    event.preventDefault();
    actions.editNode({ id: id.value, rotulo: title.value, x: x.value === '' ? NaN : Number(x.value),
      y: y.value === '' ? NaN : Number(y.value) });
  });

  const edgeForm = make('form', 'diagram-edge-form');
  const from = make('select');
  const to = make('select');
  const connect = button('Adicionar conexão');
  edgeForm.append(field('De', from), field('Para', to), connect);
  edgeForm.addEventListener('submit', event => {
    event.preventDefault();
    actions.addEdge(from.value, to.value);
  });
  const connections = make('ul', 'diagram-connections');
  controls.append(make('legend', '', 'Editar arquitetura'), field('Nó', nodeSelect), add, remove, form,
    edgeForm, connections);
  root.append(controls);

  function render(graph, selected) {
    const node = graph.nos.find(item => item.id === selected);
    for (const select of [nodeSelect, from, to]) {
      const previous = select === nodeSelect ? selected : select.value;
      select.replaceChildren(...graph.nos.map(item => option(item.id, `${item.id} — ${item.rotulo}`)));
      const fallback = select === to ? (graph.nos[1]?.id ?? graph.nos[0]?.id) : graph.nos[0]?.id;
      select.value = graph.nos.some(item => item.id === previous) ? previous : fallback ?? '';
      select.disabled = !node;
    }
    id.value = node?.id ?? '';
    title.value = node?.rotulo ?? '';
    x.value = node ? String(node.x) : '';
    y.value = node ? String(node.y) : '';
    for (const el of [id, title, x, y, remove, apply]) el.disabled = !node;
    add.disabled = graph.nos.length >= MAX_NODES;
    connect.disabled = !node || graph.arestas.length >= MAX_EDGES;
    connections.replaceChildren(...graph.arestas.map(({ de, para }, index) => {
      const row = make('li');
      const drop = button('Remover conexão', () => {
        actions.removeEdge(index);
        (connections.children[index]?.lastElementChild ?? connect).focus();
      });
      drop.setAttribute('aria-label', `Remover conexão ${index + 1}: ${de} → ${para}`);
      row.append(make('span', '', `${de} → ${para}`), drop);
      return row;
    }));
  }
  return { root, controls, render };
}

function newNode(graph) {
  let i = 1;
  while (graph.nos.some(node => node.id === `No${i}`)) i++;
  let x;
  let y;
  for (let pos = 0; ; pos++) {
    x = 20 + (pos % 3) * (BOX_W + 32);
    y = 20 + Math.floor(pos / 3) * (BOX_H + 22);
    if (graph.nos.every(node => Math.abs(node.x - x) >= BOX_W || Math.abs(node.y - y) >= BOX_H)) break;
  }
  return { id: `No${i}`, rotulo: `Nó ${i}`, x, y };
}

const MAX_JSON_BYTES = 256 * 1024;

function toMermaid(graph) {
  const ids = new Map(graph.nos.map((node, index) => [node.id, `n${index}`]));
  const nodes = graph.nos.map(node => {
    // Rótulos são dados, nunca HTML, diretivas ou sintaxe Mermaid.
    const text = node.rotulo.replace(/[^\p{L}\p{M}\p{N}_ .,:!?-]/gu, ' ').trim();
    return `  ${ids.get(node.id)}["${text || 'Nó'}"]`;
  });
  return ['flowchart TD', ...nodes, ...graph.arestas.map(({ de, para }) => `  ${ids.get(de)} --> ${ids.get(para)}`), ''].join('\n');
}

function declaredDiagram(record, index) {
  const data = record?.dados ?? record;
  return {
    graph: normalizeDiagram(data?.diagrama ?? data),
    label: `Importado ${index + 1}${typeof data?.referencia === 'string' ? ` — ${data.referencia}` : ''}`,
    imported: true,
  };
}

function createTransfer(dom, actions) {
  const { make, field, button } = dom;
  const root = make('div', 'diagram-transfer');
  const ingress = make('details', 'diagram-import');
  const file = make('input');
  file.type = 'file';
  file.accept = '.json,application/json';
  const json = make('textarea');
  json.rows = 5;
  let fileRevision = 0;
  json.addEventListener('input', () => { fileRevision++; });
  const importButton = button('Importar JSON', () => {
    if (!actions.canChange()) return;
    if (utf8.encode(json.value).length > MAX_JSON_BYTES) return actions.error('JSON acima de 256 KiB.');
    let value;
    try { value = JSON.parse(json.value.replace(/^\uFEFF/u, '')); }
    catch { actions.error('JSON inválido.'); return; }
    actions.replace(value);
  });
  ingress.append(make('summary', '', 'Importação JSON'), field('Arquivo JSON', file),
    field('JSON da arquitetura', json), importButton);
  file.addEventListener('change', async () => {
    const revision = ++fileRevision;
    if (!actions.canChange()) return;
    const selectedFile = file.files?.[0];
    if (!selectedFile) return;
    file.value = '';
    if (selectedFile.size > MAX_JSON_BYTES) return actions.error('Arquivo JSON acima de 256 KiB.');
    try {
      const text = await selectedFile.text();
      if (revision === fileRevision && actions.canChange()) json.value = text;
    } catch {
      if (revision === fileRevision && actions.canChange()) actions.error('Não foi possível ler o arquivo JSON.');
    }
  });

  const exportActions = make('div', 'diagram-export-actions');
  const output = make('textarea');
  output.readOnly = true;
  output.rows = 6;
  const result = make('div', 'diagram-export');
  result.hidden = true;
  let format = '';
  let active = null;
  const render = () => {
    result.hidden = !format || !active;
    output.value = result.hidden ? '' : format === 'json' ? `${JSON.stringify(active, null, 2)}\n` : toMermaid(active);
  };
  const choose = value => { format = value; render(); };
  const exportJSON = button('Exportar JSON', () => choose('json'));
  const exportMermaid = button('Exportar Mermaid', () => choose('mmd'));
  const download = button('Baixar exportação', () => {
    if (result.hidden) return;
    const type = format === 'json' ? 'application/json' : 'text/plain';
    const url = URL.createObjectURL(new Blob([output.value], { type: `${type};charset=utf-8` }));
    const link = make('a');
    link.href = url;
    link.download = `diagrama.${format}`;
    root.append(link);
    try { link.click(); } finally {
      link.remove();
      setTimeout(() => URL.revokeObjectURL(url), 1000);
    }
  });
  const copy = button('Usar na arquitetura', actions.copy);
  exportActions.append(exportJSON, exportMermaid, copy);
  result.append(field('Exportação', output), download);
  root.append(ingress, exportActions, result);
  return { root, sync(view, graph, writable, blocked, copyAllowed) {
    if (!writable) fileRevision++;
    ingress.hidden = !writable;
    file.disabled = json.disabled = importButton.disabled = blocked;
    copy.hidden = !copyAllowed;
    copy.disabled = blocked;
    exportJSON.disabled = exportMermaid.disabled = !view;
    const next = view ? graph : null;
    if (active !== next) {
      active = next;
      render();
    }
  } };
}

/**
 * `plan` é `data.plano`: só `dados.arquitetura` pode ser editada. O fluxo e
 * `imported` (registros de `data.importados` com `dados.diagrama`) são vistas de leitura.
 * `save(diagrama)` devolve o novo registro do plano; o chamador mantém a versão e
 * o SHA-256 para a próxima chamada. Rejeite em falha ou devolva `null` se já avisada.
 * `notify(mensagem, tipo)` é opcional (`erro` ou `sucesso`). `destroy()` desmonta a instância.
 */
export function mountDiagram(container, { plan, editable, save, notify, imported } = {}) {
  const doc = container.ownerDocument;
  const dom = html(doc);
  const { make, field, option, button } = dom;
  const root = make('section', 'diagram-editor');
  root.setAttribute('aria-label', 'Diagramas do plano');
  const toolbar = make('div', 'diagram-toolbar');
  const source = make('select');
  const message = make('p', 'diagram-status');
  message.setAttribute('role', 'status');
  const workspace = make('div', 'diagram-workspace');
  const { svg, draw, viewport, preview, highlight, projector } = createCanvas(doc);
  const outline = make('details', 'diagram-outline');
  const overview = make('ul');
  outline.append(make('summary', '', 'Nós e conexões'), overview);
  toolbar.append(field('Diagrama', source));
  workspace.append(svg);
  root.append(toolbar, message, workspace, outline);

  const views = new Map();
  const architecture = plan?.dados?.arquitetura && normalizeDiagram(plan.dados.arquitetura);
  const makeFlow = flow => ({ label: 'Fluxo de tarefas (leitura)', graph: normalize(flow, 240, 4000) });
  if (architecture) views.set('arquitetura', { label: 'Arquitetura do plano' });
  // O fluxo é gerado: títulos e número de dependências têm outras cotas.
  if (plan?.dados?.fluxo) views.set('fluxo', makeFlow(plan.dados.fluxo));
  let invalidImports = 0;
  const imports = Array.isArray(imported) ? imported : imported == null ? [] : [imported];
  imports.forEach((record, index) => {
    try { views.set(`importado-${index}`, declaredDiagram(record, index)); }
    catch { invalidImports++; }
  });
  let draft = architecture ?? EMPTY;
  let persisted = JSON.stringify(draft);
  let selected = draft.nos[0]?.id;
  let pending = false;
  let destroyed = false;
  let zoom = 1;
  let drag = null;
  const past = [];
  const future = [];
  const dirty = () => JSON.stringify(draft) !== persisted;
  const canEdit = () => Boolean(editable && architecture && source.value === 'arquitetura');
  const canChange = () => canEdit() && !pending && !destroyed && !drag;
  const zoomOut = button('Afastar', () => setZoom(zoom / 1.25));
  const zoomReset = button('Ajustar zoom', () => setZoom(1));
  const zoomIn = button('Aproximar', () => setZoom(zoom * 1.25));
  toolbar.append(zoomOut, zoomReset, zoomIn);
  const undo = button('Desfazer', () => restore(past, future));
  const redo = button('Refazer', () => restore(future, past));
  const saveButton = button('Salvar arquitetura', persist);
  const inspector = createInspector(dom, {
    select(id) {
      if (!canChange()) return;
      selected = id;
      render();
    },
    addNode() {
      if (!canChange() || draft.nos.length >= MAX_NODES) return;
      const node = newNode(draft);
      change({ ...draft, nos: [...draft.nos, node] }, node.id);
    },
    editNode(node) {
      if (!draft.nos.some(item => item.id === selected)) return;
      const update = id => id === selected ? node.id : id;
      change({ nos: draft.nos.map(item => item.id === selected ? node : item),
        arestas: draft.arestas.map(edge => ({ de: update(edge.de), para: update(edge.para) })) }, node.id);
    },
    removeNode() {
      if (!selected) return;
      change({ nos: draft.nos.filter(node => node.id !== selected),
        arestas: draft.arestas.filter(edge => edge.de !== selected && edge.para !== selected) });
    },
    addEdge(de, para) {
      change({ ...draft, arestas: [...draft.arestas, { de, para }] });
    },
    removeEdge(index) {
      change({ ...draft, arestas: draft.arestas.filter((_, i) => i !== index) });
    },
  });
  if (editable && architecture) {
    toolbar.append(undo, redo);
    if (typeof save === 'function') toolbar.append(saveButton);
    workspace.append(inspector.root);
  }
  const transfer = createTransfer(dom, {
    canChange,
    error: text => announce(text, 'erro'),
    replace(value) { change(value, value?.nos?.[0]?.id); },
    copy() {
      const view = views.get(source.value);
      if (pending || destroyed || drag || !editable || !architecture || !view?.imported) return;
      source.value = 'arquitetura';
      zoom = 1;
      if (!change(view.graph, view.graph.nos[0]?.id)) render();
      source.focus();
    },
  });
  root.append(transfer.root);
  populateSources(views.keys().next().value ?? '');

  function populateSources(active) {
    source.replaceChildren(...Array.from(views, ([id, view]) => option(id, view.label)));
    source.value = active;
  }

  function currentGraph() {
    return source.value === 'arquitetura' ? draft : views.get(source.value)?.graph ?? EMPTY;
  }

  function frame() {
    viewport(currentGraph(), zoom, canEdit() ? draft.nos.find(node => node.id === selected) : undefined);
  }

  function setZoom(value) {
    if (drag || destroyed || !currentGraph().nos.length) return;
    zoom = Math.min(4, Math.max(0.4, value));
    frame();
    syncControls();
  }

  function pick(event, node) {
    if (!canChange() || !event.isPrimary || event.button !== 0) return;
    if (selected !== node.id) {
      selected = node.id;
      highlight(selected);
      inspector.render(draft, selected);
    }
    const projectPoint = projector();
    if (!projectPoint) return;
    const start = projectPoint(event);
    if (!Number.isFinite(start.x) || !Number.isFinite(start.y)) return;
    svg.setPointerCapture(event.pointerId);
    event.preventDefault();
    drag = { node, pointerId: event.pointerId, projectPoint, start, position: node };
    svg.setAttribute('class', 'diagram-canvas is-editable is-dragging');
    syncControls();
  }

  function move(event) {
    if (!drag || drag.pointerId !== event.pointerId) return;
    const point = drag.projectPoint(event);
    if (!Number.isFinite(point.x) || !Number.isFinite(point.y)) return;
    const clamp = value => Math.min(MAX_COORD, Math.max(0, Math.round(value)));
    const x = clamp(drag.node.x + point.x - drag.start.x);
    const y = clamp(drag.node.y + point.y - drag.start.y);
    if (x === drag.position.x && y === drag.position.y) return;
    drag.position = { ...drag.node, x, y };
    preview(drag.position);
  }

  function finishDrag(event, commit) {
    if (!drag || drag.pointerId !== event.pointerId) return;
    if (commit) move(event);
    const { node, position, pointerId } = drag;
    drag = null;
    if (svg.hasPointerCapture(pointerId)) svg.releasePointerCapture(pointerId);
    svg.setAttribute('class', 'diagram-canvas is-editable');
    syncControls();
    if (!commit) preview(node);
    else if (position.x !== node.x || position.y !== node.y) {
      change({ ...draft, nos: draft.nos.map(item => item.id === node.id ? position : item) });
    }
  }
  svg.addEventListener('pointermove', move);
  svg.addEventListener('pointerup', event => finishDrag(event, true));
  svg.addEventListener('pointercancel', event => finishDrag(event, false));
  svg.addEventListener('lostpointercapture', event => finishDrag(event, false));

  function announce(text, type) {
    message.textContent = text;
    if (type && root.isConnected !== false && typeof notify === 'function') notify(text, type);
  }

  function change(next, nextSelected = selected) {
    if (!canChange()) return;
    let graph;
    try { graph = normalizeDiagram(next); } catch (error) { announce(error.message, 'erro'); return; }
    if (JSON.stringify(draft) === JSON.stringify(graph)) return;
    past.push(draft);
    if (past.length > 60) past.shift();
    future.length = 0;
    draft = graph;
    selected = nextSelected;
    render();
    return true;
  }

  function restore(from, to) {
    if (!canChange() || !from.length) return;
    to.push(draft);
    draft = from.pop();
    render();
  }

  function syncControls() {
    const writable = canEdit();
    const blocked = pending || Boolean(drag);
    const noNodes = !currentGraph().nos.length;
    source.disabled = blocked || views.size < 2;
    undo.hidden = redo.hidden = saveButton.hidden = inspector.root.hidden = !writable;
    undo.disabled = blocked || !past.length;
    redo.disabled = blocked || !future.length;
    saveButton.disabled = blocked || !dirty();
    inspector.controls.disabled = blocked;
    zoomOut.disabled = noNodes || Boolean(drag) || zoom <= 0.4;
    zoomIn.disabled = noNodes || Boolean(drag) || zoom >= 4;
    zoomReset.disabled = noNodes || Boolean(drag) || zoom === 1;
    const view = views.get(source.value);
    transfer.sync(view, currentGraph(), writable, blocked, Boolean(editable && architecture && view?.imported));
  }

  async function persist() {
    if (!canChange() || !dirty() || typeof save !== 'function') return;
    pending = true;
    syncControls();
    announce('Salvando arquitetura…');
    try {
      const result = await save(normalizeDiagram(draft));
      if (destroyed) return;
      if (result === null) {
        // O adaptador safe do Studio já emite o erro específico na barra global.
        pending = false;
        syncControls();
        announce('Não foi possível salvar. O rascunho foi preservado.');
        return;
      }
      if (!Number.isInteger(result?.versao) || typeof result.sha256 !== 'string') {
        throw new Error('O salvamento não retornou um registro de plano.');
      }
      const saved = normalizeDiagram(result.dados?.arquitetura);
      const flow = result.dados?.fluxo && makeFlow(result.dados.fluxo);
      if (flow) {
        views.set('fluxo', flow);
        populateSources('arquitetura');
      }
      draft = saved;
      persisted = JSON.stringify(saved);
    } catch (error) {
      if (destroyed) return;
      pending = false;
      syncControls();
      announce(`Não foi possível salvar. ${error?.message || 'O rascunho foi preservado.'}`, 'erro');
      return;
    }
    pending = false;
    render();
    announce('Arquitetura salva.', 'sucesso');
  }

  function render() {
    const view = views.get(source.value);
    const graph = currentGraph();
    if (!draft.nos.some(node => node.id === selected)) selected = draft.nos[0]?.id;
    frame();
    svg.setAttribute('class', canEdit() ? 'diagram-canvas is-editable' : 'diagram-canvas');
    draw(graph, canEdit() ? selected : undefined, canEdit() ? pick : undefined);
    syncControls();
    if (canEdit()) inspector.render(graph, selected);
    overview.replaceChildren(...graph.nos.map(node => make('li', '', `${node.id} — ${node.rotulo}`)),
      ...graph.arestas.map(edge => make('li', '', `${edge.de} → ${edge.para}`)));
    announce(!view ? 'Nenhum diagrama disponível.' : canEdit() && dirty() ? 'Alterações não salvas.' :
      !graph.nos.length ? 'Sem nós neste diagrama.' : canEdit() ? 'Arquitetura do plano.' : 'Diagrama em modo de leitura.');
  }
  source.addEventListener('change', () => {
    if (pending || destroyed || drag) return;
    zoom = 1;
    render();
  });
  container.append(root);
  render();
  if (invalidImports) announce('Uma ou mais importações declaradas têm diagrama inválido e foram ignoradas.', 'erro');
  return { hasDraft: () => dirty() || pending || Boolean(drag), destroy() {
    destroyed = true;
    if (drag) finishDrag(drag, false);
    root.remove();
  } };
}
