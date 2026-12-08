import assert from 'node:assert/strict';
import { resolveObjectURL } from 'node:buffer';
import test from 'node:test';
import * as diagram from '../engrenagem/studio_assets/diagram.mjs';

const { normalizeDiagram } = diagram;

const graph = () => ({
  nos: [{ id: 'A', rotulo: 'Entrada', x: 30, y: 30 }, { id: 'B', rotulo: 'Saída', x: 260, y: 70 }],
  arestas: [{ de: 'A', para: 'B' }],
});

function plan(arquitetura = graph(), versao = 1) {
  return { versao, sha256: `hash-${versao}`, dados: { arquitetura, fluxo: {
    nos: [{ id: 'T1', rotulo: 'Calcular fluxo', x: 0, y: 0 }], arestas: [],
  } } };
}

test('o diagrama adota o esquema local, sem compartilhar dados da entrada', () => {
  const input = graph();
  const draft = normalizeDiagram(input);
  assert.deepEqual(draft, input);
  draft.nos[0].x = 0;
  draft.arestas.pop();
  assert.equal(input.nos[0].x, 30);
  assert.equal(input.arestas.length, 1);
  assert.deepEqual(normalizeDiagram({ nos: [{ id: 'A', rotulo: 'A' }], arestas: [] }).nos[0],
    { id: 'A', rotulo: 'A', x: 0, y: 0 });
});

test('rejeita extensões de esquema, arestas pendentes, IDs duplicados e valores fora da cota', () => {
  assert.throws(() => normalizeDiagram({ ...graph(), grupos: [] }), /campos/i);
  assert.throws(() => normalizeDiagram({ ...graph(), arestas: [{ de: 'A', para: 'Z' }] }), /inexistente/i);
  assert.throws(() => normalizeDiagram({ ...graph(), nos: [graph().nos[0], graph().nos[0]] }), /duplicado/i);
  for (const x of [-1, 1.5, 10001, '1', Infinity, null]) {
    assert.throws(() => normalizeDiagram({ nos: [{ id: 'A', rotulo: 'A', x }], arestas: [] }), /coordenada/i);
  }
  for (const rotulo of ['', 'é'.repeat(81), 'a\nb']) {
    assert.throws(() => normalizeDiagram({ nos: [{ id: 'A', rotulo }], arestas: [] }), /rótulo/i);
  }
  assert.throws(() => normalizeDiagram({ nos: [], arestas: Array(201).fill({}) }), /limite/i);
});

// Apenas o adaptador da plataforma é simulado; o módulo e seus handlers são reais.
class Element extends EventTarget {
  children = [];
  attributes = new Map();
  textContent = '';
  value = '';
  constructor(tag, doc) { super(); this.tagName = tag; this.ownerDocument = doc; }
  setAttribute(name, value) { this.attributes.set(name, String(value)); }
  getAttribute(name) { return this.attributes.get(name) ?? null; }
  append(...children) { this.children.push(...children); children.forEach(child => { child.parent = this; }); }
  replaceChildren(...children) { this.children = []; this.append(...children); }
  remove() { this.parent?.replaceChildren(...this.parent.children.filter(child => child !== this)); }
  get lastElementChild() { return this.children.at(-1); }
  focus() { this.ownerDocument.activeElement = this; }
  click() { this.ownerDocument.activatedLink = this; }
  getScreenCTM() { return { inverse: () => ({ scale: 0.5 }) }; }
  createSVGPoint() { return { matrixTransform(m) { return { x: this.x * m.scale, y: this.y * m.scale }; } }; }
  setPointerCapture(id) { this.pointerId = id; }
  hasPointerCapture(id) { return this.pointerId === id; }
  releasePointerCapture() { this.pointerId = null; }
}

const doc = {
  createElement(tag) { return new Element(tag, this); },
  createElementNS(_namespace, tag) { return this.createElement(tag); },
};

function* elements(root) {
  yield root;
  for (const child of root.children) yield* elements(child);
}

function first(root, predicate) {
  const result = Array.from(elements(root)).find(predicate);
  assert.ok(result, 'controle ou elemento SVG esperado');
  return result;
}

const byText = (root, tag, text) => first(root, el => el.tagName === tag && el.textContent === text);
const byLabel = (root, label) => byText(root, 'span', label).parent.children[1];
const fire = (el, type, detail = {}) => el.dispatchEvent(Object.assign(new Event(type, { cancelable: true }), detail));
const click = (root, text) => fire(byText(root, 'button', text), 'click');
const fill = (el, value) => { el.value = value; fire(el, 'change'); };
const status = root => first(root, el => el.getAttribute('role') === 'status').textContent;
const nodeLabel = (root, text) => byText(root, 'text', text);

test('monta a arquitetura em SVG e permite consultar o fluxo em modo leitura', () => {
  const host = doc.createElement('main');
  const handle = diagram.mountDiagram(host, { plan: plan(), editable: false });
  nodeLabel(host, 'Entrada');
  assert.ok(!Array.from(elements(host)).some(el => el.textContent === 'Salvar arquitetura'));
  fill(byLabel(host, 'Diagrama'), 'fluxo');
  nodeLabel(host, 'Calcular fluxo');
  assert.ok(!Array.from(elements(host)).some(el => el.textContent === 'Entrada'));
  handle.destroy();
  assert.deepEqual(host.children, []);
});

test('sem plano ou importado mostra o estado vazio e não disponibiliza exportação', () => {
  const host = doc.createElement('main');
  diagram.mountDiagram(host, { plan: null, editable: true });
  assert.match(status(host), /nenhum diagrama/i);
  assert.equal(byText(host, 'button', 'Exportar JSON').disabled, true);
  assert.equal(byLabel(host, 'Exportação').parent.parent.hidden, true);
});

const graphNode = (host, id) => first(host, el => el.getAttribute('data-node-id') === id);
const submitField = field => fire(field.parent.parent, 'submit');
const flush = () => new Promise(resolve => setImmediate(resolve));

function editNode(host, rotulo, x, y) {
  const input = byLabel(host, 'Rótulo');
  input.value = rotulo;
  byLabel(host, 'X').value = x;
  byLabel(host, 'Y').value = y;
  submitField(input);
}

test('editar por formulário valida coordenadas e mantém alterações desfeitas/refeitas no rascunho', () => {
  const host = doc.createElement('main');
  const record = plan();
  diagram.mountDiagram(host, { plan: record, editable: true });
  editNode(host, 'Nova entrada', '', '0');
  assert.match(status(host), /coordenada/i);
  assert.equal(byLabel(host, 'Rótulo').value, 'Nova entrada');
  nodeLabel(host, 'Entrada');
  editNode(host, 'Nova entrada', '80', '0');
  nodeLabel(host, 'Nova entrada');
  assert.equal(graphNode(host, 'A').getAttribute('transform'), 'translate(80 0)');
  click(host, 'Desfazer');
  nodeLabel(host, 'Entrada');
  click(host, 'Refazer');
  nodeLabel(host, 'Nova entrada');
  assert.deepEqual(record.dados.arquitetura, graph());
});

test('adiciona nós e conexões e remover um nó remove suas conexões no mesmo passo', () => {
  const host = doc.createElement('main');
  diagram.mountDiagram(host, { plan: plan(), editable: true });
  click(host, 'Adicionar nó');
  const newId = byLabel(host, 'Nó').value;
  assert.ok(!['', 'A', 'B'].includes(newId));
  fill(byLabel(host, 'De'), 'A');
  fill(byLabel(host, 'Para'), newId);
  submitField(byLabel(host, 'Para'));
  const hasEdge = text => Array.from(elements(host)).some(el => el.tagName === 'li' && el.textContent === text);
  assert.ok(hasEdge(`A → ${newId}`));
  click(host, 'Remover nó');
  assert.ok(!hasEdge(`A → ${newId}`));
  click(host, 'Desfazer');
  assert.ok(hasEdge(`A → ${newId}`));
});

test('salvar envia só a arquitetura, evita reentrada e mantém o rascunho em caso de conflito', async () => {
  const host = doc.createElement('main');
  const calls = [];
  const notices = [];
  let rejectSave;
  diagram.mountDiagram(host, { plan: plan(), editable: true, notify: (...args) => notices.push(args),
    save: (...args) => {
      calls.push(args);
      if (calls.length === 1) return new Promise((_resolve, reject) => { rejectSave = reject; });
      const canonical = normalizeDiagram(args[0]);
      canonical.nos[0].rotulo = 'Confirmado';
      return Promise.resolve(plan(canonical, 2));
    },
  });
  editNode(host, 'Rascunho', '30', '30');
  click(host, 'Salvar arquitetura');
  assert.match(status(host), /salvando/i);
  assert.equal(byText(host, 'button', 'Salvar arquitetura').disabled, true);
  click(host, 'Salvar arquitetura');
  assert.equal(calls.length, 1);
  assert.equal(calls[0].length, 1);
  assert.deepEqual(calls[0][0], { ...graph(), nos: [{ ...graph().nos[0], rotulo: 'Rascunho' }, graph().nos[1]] });
  rejectSave(new Error('Conflito de versão'));
  await flush();
  nodeLabel(host, 'Rascunho');
  assert.match(status(host), /conflito de versão/i);
  assert.equal(notices.at(-1)[1], 'erro');
  click(host, 'Salvar arquitetura');
  await flush();
  nodeLabel(host, 'Confirmado');
  assert.equal(notices.at(-1)[1], 'sucesso');
  assert.equal(byText(host, 'button', 'Salvar arquitetura').disabled, true);
});

test('adaptador que devolve null preserva o aviso externo mais específico e permite nova tentativa', async () => {
  const host = doc.createElement('main');
  const notices = [];
  diagram.mountDiagram(host, { plan: plan(), editable: true, notify: text => notices.push(text),
    save: async () => { notices.push('O plano foi alterado em outra sessão.'); return null; },
  });
  editNode(host, 'Nova entrada', '30', '30');
  click(host, 'Salvar arquitetura');
  await flush();
  assert.match(status(host), /rascunho.*preservado/i);
  assert.deepEqual(notices, ['O plano foi alterado em outra sessão.']);
  assert.equal(byText(host, 'button', 'Salvar arquitetura').disabled, false);
  nodeLabel(host, 'Nova entrada');
});

test('zoom altera o viewBox e o arrasto converte pixels em coordenadas SVG num único passo desfeito', () => {
  const host = doc.createElement('main');
  diagram.mountDiagram(host, { plan: plan(), editable: true });
  const svg = first(host, el => el.tagName === 'svg');
  const initial = svg.getAttribute('viewBox');
  click(host, 'Aproximar');
  assert.ok(Number(svg.getAttribute('viewBox').split(' ')[2]) < Number(initial.split(' ')[2]));
  const pointer = (element, type, clientX, clientY, pointerId = 1) =>
    fire(element, type, { pointerId, clientX, clientY, button: 0, isPrimary: true });
  const edge = first(host, el => el.getAttribute('class') === 'diagram-edge');
  const initialPath = edge.getAttribute('d');
  pointer(graphNode(host, 'A'), 'pointerdown', 60, 60);
  assert.equal(svg.hasPointerCapture(1), true);
  pointer(svg, 'pointermove', 300, 300, 2);
  assert.equal(graphNode(host, 'A').getAttribute('transform'), 'translate(30 30)');
  pointer(svg, 'pointermove', 100, 80);
  assert.equal(graphNode(host, 'A').getAttribute('transform'), 'translate(50 40)');
  assert.notEqual(edge.getAttribute('d'), initialPath);
  pointer(svg, 'pointerup', 120, 90);
  assert.equal(byLabel(host, 'X').value, '60');
  assert.equal(byLabel(host, 'Y').value, '45');
  assert.equal(svg.hasPointerCapture(1), false);
  click(host, 'Desfazer');
  assert.equal(graphNode(host, 'A').getAttribute('transform'), 'translate(30 30)');
  pointer(graphNode(host, 'A'), 'pointerdown', 60, 60);
  pointer(svg, 'pointermove', 180, 160);
  pointer(svg, 'pointercancel', 180, 160);
  assert.equal(graphNode(host, 'A').getAttribute('transform'), 'translate(30 30)');
  click(host, 'Ajustar zoom');
  assert.equal(svg.getAttribute('viewBox'), initial);
});

test('importação JSON exige esquema válido e entra no histórico sem salvar automaticamente', async () => {
  const host = doc.createElement('main');
  let saves = 0;
  diagram.mountDiagram(host, { plan: plan(), editable: true, save: async () => { saves++; } });
  fill(byLabel(host, 'JSON da arquitetura'), '{');
  click(host, 'Importar JSON');
  assert.match(status(host), /json inválido/i);
  nodeLabel(host, 'Entrada');
  fill(byLabel(host, 'JSON da arquitetura'), JSON.stringify({ ...graph(), grupos: [] }));
  click(host, 'Importar JSON');
  assert.match(status(host), /campos/i);
  nodeLabel(host, 'Entrada');
  const imported = { nos: [{ id: 'X', rotulo: 'Importado' }], arestas: [{ de: 'X', para: 'X' }] };
  const file = byLabel(host, 'Arquivo JSON');
  file.files = [{ size: 90, text: async () => JSON.stringify(imported) }];
  fire(file, 'change');
  await flush();
  click(host, 'Importar JSON');
  nodeLabel(host, 'Importado');
  assert.equal(saves, 0);
  click(host, 'Desfazer');
  nodeLabel(host, 'Entrada');
});

test('exporta JSON da vista selecionada e Mermaid sem aceitar HTML ou sintaxe de rótulos', async () => {
  const host = doc.createElement('main');
  const data = graph();
  data.nos[0].rotulo = 'Á <b>] " %%{';
  diagram.mountDiagram(host, { plan: plan(data), editable: true });
  nodeLabel(host, data.nos[0].rotulo);
  assert.ok(!Array.from(elements(host)).some(el => el.tagName === 'b'));
  click(host, 'Exportar JSON');
  assert.deepEqual(JSON.parse(byLabel(host, 'Exportação').value), data);
  click(host, 'Exportar Mermaid');
  const text = byLabel(host, 'Exportação').value;
  assert.match(text, /^flowchart TD\n  n0\["Á/);
  assert.match(text, /n0 --> n1/);
  assert.doesNotMatch(text, /<b>|%%\{|\] "/);
  click(host, 'Baixar exportação');
  assert.equal(doc.activatedLink.download, 'diagrama.mmd');
  assert.equal(await resolveObjectURL(doc.activatedLink.href).text(), text);
  fill(byLabel(host, 'Diagrama'), 'fluxo');
  click(host, 'Exportar JSON');
  assert.deepEqual(JSON.parse(byLabel(host, 'Exportação').value), plan().dados.fluxo);
});

test('importações declaradas são vistas de leitura e só substituem o rascunho por ação explícita', () => {
  const host = doc.createElement('main');
  const imported = { dados: { referencia: 'Exemplo', diagrama: { nos: [{ id: 'I', rotulo: 'Análise' }], arestas: [] } } };
  diagram.mountDiagram(host, { plan: plan(), editable: true, imported: [imported] });
  nodeLabel(host, 'Entrada');
  const sources = byLabel(host, 'Diagrama');
  const option = sources.children.find(item => item.textContent.includes('Exemplo'));
  assert.ok(option);
  fill(sources, option.value);
  nodeLabel(host, 'Análise');
  assert.equal(first(host, el => el.getAttribute('class') === 'diagram-inspector').hidden, true);
  fill(sources, 'arquitetura');
  nodeLabel(host, 'Entrada');
  fill(sources, option.value);
  click(host, 'Usar na arquitetura');
  assert.equal(sources.value, 'arquitetura');
  nodeLabel(host, 'Análise');
  click(host, 'Desfazer');
  nodeLabel(host, 'Entrada');
});
