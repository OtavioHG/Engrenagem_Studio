// E2E offline. Chrome DevTools por pipes herdados, sem porta de depuração.
import assert from 'node:assert/strict';
import {spawn} from 'node:child_process';
import {readFileSync, writeFileSync, readdirSync} from 'node:fs';
import {join} from 'node:path';
import {setTimeout as sleep} from 'node:timers/promises';
import {once} from 'node:events';

const [chrome, area, output] = process.argv.slice(2);
const [editable, readonly] = readFileSync(0, 'utf8').trim().split('\n');
for (const url of [editable, readonly]) assert.match(url, /^http:\/\/127\.0\.0\.1:\d+\/#chave=[A-Za-z0-9_-]{43}$/);
const origins = new Set([editable, readonly].map(url => new URL(url).origin));
const child = spawn(chrome, ['--headless', '--remote-debugging-pipe', `--user-data-dir=${join(area, 'chrome')}`,
  '--no-first-run', '--no-default-browser-check', '--disable-background-networking', '--disable-component-update',
  '--no-proxy-server', '--disable-sync', '--disable-dev-shm-usage', 'about:blank'],
  {stdio:['ignore','ignore','pipe','pipe','pipe']});
let stderr=''; child.stderr.on('data', b => { stderr = (stderr + b).slice(-3000); });
const closed = once(child, 'close');
const pending = new Map();
const requests = new Set(), errors = [];
let buffer = '', count = 0, sessionId;
child.stdio[4].setEncoding('utf8');
child.stdio[4].on('data', chunk => {
  buffer += chunk;
  let end;
  while ((end = buffer.indexOf('\0')) >= 0) {
    const {id, error, result, method, params} = JSON.parse(buffer.slice(0, end));
    buffer = buffer.slice(end+1);
    if (id && pending.has(id)) {
      const {resolve, reject, timer} = pending.get(id); pending.delete(id); clearTimeout(timer);
      if (error) reject(new Error(error.message)); else resolve(result);
    }
    if (method === 'Network.requestWillBeSent') {
      const url = new URL(params.request.url);
      if (url.protocol === 'http:' || url.protocol === 'https:') requests.add(url.origin);
    }
    if (method === 'Runtime.exceptionThrown') errors.push(params.exceptionDetails.text);
    if (method === 'Log.entryAdded' && params.entry.level === 'error' && !params.entry.url?.endsWith('/favicon.ico')) errors.push(params.entry.text);
  }
});
function cdp(method, params={}, session=sessionId) {
  return new Promise((resolve,reject) => {
    const id=++count;
    const timer=setTimeout(()=>{pending.delete(id);reject(new Error(`timeout: ${method}`));},8000);
    pending.set(id,{resolve,reject,timer});
    child.stdio[3].write(JSON.stringify({id,method,params,sessionId:session})+'\0', error=>{
      if(error){clearTimeout(timer);pending.delete(id);reject(new Error(`pipe indisponível: ${method}`));}
    });
  });
}
const evaluate = async expression => {
  const result = await cdp('Runtime.evaluate',{expression,returnByValue:true,awaitPromise:true});
  if(result.exceptionDetails) throw new Error(result.exceptionDetails.exception?.description??result.exceptionDetails.text);
  return result.result.value;
};
async function until(expression) {
  for(let i=0;i<80;i++){if(await evaluate(expression))return; await sleep(75);}
  throw new Error(`Estado não observado: ${expression}`);
}
const click = selector => evaluate(`document.querySelector(${JSON.stringify(selector)}).click()`);
const button = label => `[...document.querySelectorAll('button')].find(b => b.textContent===${JSON.stringify(label)} && !b.disabled && b.getClientRects().length)`;
const byText = async label => {await until(`Boolean(${button(label)})`); await evaluate(`${button(label)}.click()`);};
const title = text => until(`document.querySelector('h1')?.textContent === ${JSON.stringify(text)} && document.querySelector('#view .surface, #view .diagram-editor')`);
const path = name => evaluate(`location.hash=${JSON.stringify(name)}`);
const body = text => until(`document.querySelector('#view').innerText.includes(${JSON.stringify(text)})`);
const view = (width,height,mobile=false) => cdp('Emulation.setDeviceMetricsOverride',{width,height,deviceScaleFactor:1,mobile});
const capture = async name => writeFileSync(join(output,name), Buffer.from((await cdp('Page.captureScreenshot',{format:'png',captureBeyondViewport:false})).data,'base64'), {flag:'wx'});
async function key(type, key, windowsVirtualKeyCode, modifiers=0) {
  await cdp('Input.dispatchKeyEvent',{type,key,windowsVirtualKeyCode,modifiers});
}
async function press(value, code, modifiers=0){await key('keyDown',value,code,modifiers);await key('keyUp',value,code,modifiers);}
function chromeRSS(){
  const status = pid => readFileSync(`/proc/${pid}/status`,'utf8');
  const parent = new Map();
  for(const pid of readdirSync('/proc').filter(n=>/^\d+$/.test(n)))try{
    const text=status(pid), match=/^PPid:\s+(\d+)/m.exec(text), rss=/^VmRSS:\s+(\d+)/m.exec(text);
    if(match) parent.set(Number(pid),[Number(match[1]),Number(rss?.[1]??0)]);
  }catch{/* processo curto */}
  const tree=new Set([child.pid]);
  for(let size=0;size!==tree.size;){size=tree.size;for(const [pid,[ppid]] of parent)if(tree.has(ppid))tree.add(pid);}
  return {processos:tree.size,rssSomadoKiB:[...tree].reduce((sum,pid)=>sum+(parent.get(pid)?.[1]??0),0)};
}

try {
  const version = await cdp('Browser.getVersion');
  const {targetId} = await cdp('Target.createTarget',{url:'about:blank'});
  ({sessionId} = await cdp('Target.attachToTarget',{targetId,flatten:true}));
  await Promise.all(['Page','Runtime','Network','Log','Performance','Accessibility'].map(x=>cdp(`${x}.enable`)));
  await view(1440,960);
  const start=performance.now(); await cdp('Page.navigate',{url:editable});
  await title('Central de projetos'); await body('Trilha de engenharia');
  const readyMs = performance.now()-start;
  assert.equal(await evaluate("location.hash === '#projetos'"),true);
  assert.equal(await evaluate("performance.getEntriesByType('resource').some(r=>r.name.endsWith('/diagram.mjs'))"),false);
  await capture('central-1440.png');
  const osMetrics=chromeRSS();
  const {metrics}=await cdp('Performance.getMetrics');
  await press('Tab',9);
  assert.equal(await evaluate("document.activeElement.classList.contains('skip')"),true);
  await press('Enter',13);
  assert.equal(await evaluate("document.activeElement.id"),'conteudo');
  await press('k',75,2); await until("document.querySelector('#palette').open && document.activeElement.id==='filter'");
  await press('Escape',27); await until("!document.querySelector('#palette').open && document.activeElement.id==='conteudo'");
  await click('#theme'); await until("document.documentElement.dataset.theme==='light'");
  await click('#focus'); await until("document.querySelector('#sidebar').hidden && document.querySelector('#inspector').hidden");
  await click('#focus'); await click('#move'); await until("document.querySelector('.layout').classList.contains('left')");
  await cdp('Page.reload'); await title('Central de projetos');
  await until("document.documentElement.dataset.theme==='light' && document.querySelector('.layout').classList.contains('left')");
  await click('#theme'); await click('#move');
  for(const [name,label] of [['planejamento','Planejamento e requisitos'],['codigo','Desenvolvimento e código'],['memoria','Memória e conhecimento'],
    ['contexto','Engenharia de contexto'],['tecnologia','Inteligência tecnológica'],['qualidade','Testes e qualidade'],['design','Design e prototipagem'],
    ['extensoes','Plugins e extensões'],['configuracoes','Configurações e segurança']]) {await path(name);await title(label);}
  await evaluate("const mode=document.querySelector('[aria-label=\"Modo de experiência\"]');mode.value='amador';mode.dispatchEvent(new Event('change'));document.querySelector('input[type=checkbox]').click()");
  await path('planejamento'); await body('Guia de trabalho'); await body('Aprendiz · explicações do projeto');
  await body('Hash vincula versões, mas não autentica pessoas.');
  await path('configuracoes');
  await until("document.querySelector('[aria-label=\"Modo de experiência\"]')?.value === 'amador'");
  await evaluate("(()=>{const mode=document.querySelector('[aria-label=\"Modo de experiência\"]');mode.value='profissional';mode.dispatchEvent(new Event('change'))})()");
  await path('planejamento'); await body('Aprendiz · explicações do projeto'); await body('Consultar inventário');
  await until("!document.querySelector('main').textContent.includes('Guia de trabalho')");
  await cdp('Page.reload'); await body('Aprendiz · explicações do projeto'); await body('Consultar inventário');
  await path('configuracoes');
  await until("document.querySelector('[aria-label=\"Modo de experiência\"]')?.value === 'profissional' && document.querySelector('input[type=checkbox]')?.checked");
  await path('tecnologia'); await body('SQLite · fixture · banco');
  await press('k',75,2); await cdp('Input.insertText',{text:'sqlite'});
  await until("document.querySelector('#matches').textContent.includes('Tecnologia · SQLite') && document.querySelector('#matches').textContent.includes('Memória · Persistência SQLite')");
  await click('#close-palette'); await until("!document.querySelector('#palette').open");
  await path('arquitetura'); await until("document.querySelectorAll('.diagram-node').length===3");
  await capture('arquitetura-1440.png');
  const box=await evaluate("(()=>{const r=document.querySelector('.diagram-node-box').getBoundingClientRect();return {x:r.x+r.width/2,y:r.y+r.height/2}})()");
  assert.equal(await evaluate(`document.elementFromPoint(${box.x},${box.y})?.classList.contains('diagram-node-box')`),true);
  await evaluate("window.pointerTrace=[]; for(const t of ['pointerdown','pointermove','pointerup','lostpointercapture'])document.addEventListener(t,e=>pointerTrace.push([t,e.isPrimary,e.button,e.buttons,e.target.nodeName]),true)");
  await cdp('Input.dispatchMouseEvent',{type:'mouseMoved',...box,pointerType:'mouse'});
  await cdp('Input.dispatchMouseEvent',{type:'mousePressed',...box,button:'left',buttons:1,clickCount:1,pointerType:'mouse'});
  assert.equal(await evaluate("document.querySelector('svg.is-editable')?.classList.contains('is-dragging')"),true,JSON.stringify({errors,trace:await evaluate('pointerTrace')}));
  await cdp('Input.dispatchMouseEvent',{type:'mouseMoved',x:box.x+38,y:box.y+20,button:'left',buttons:1,pointerType:'mouse'});
  await cdp('Input.dispatchMouseEvent',{type:'mouseReleased',x:box.x+38,y:box.y+20,button:'left',buttons:0,clickCount:1,pointerType:'mouse'});
  await until("document.querySelector('.diagram-node').getAttribute('transform') !== 'translate(36 36)'");
  await byText('Desfazer'); await until("document.querySelector('.diagram-node').getAttribute('transform') === 'translate(36 36)'");
  await byText('Refazer'); await until("document.querySelector('.diagram-node').getAttribute('transform') !== 'translate(36 36)'");
  await evaluate("document.querySelector('.diagram-node-form label:nth-child(2) input').value='Workspace revisado'");
  await byText('Aplicar alterações do nó');
  await path('planejamento'); await title('Planejamento e requisitos');
  await evaluate('history.back()'); await until("document.querySelector('.diagram-node title')?.textContent.includes('Workspace revisado')");
  await click('.skip');
  assert.equal(await evaluate("location.hash==='#arquitetura' && document.activeElement.id==='conteudo'"),true);
  await byText('Salvar arquitetura'); await body('Arquitetura salva.');
  await cdp('Page.reload'); await until("document.querySelector('.diagram-node title')?.textContent.includes('Workspace revisado')");
  await path('agentes'); await body('inferência BLOCKED · fila DISABLED');
  await byText('contagem · aguardando_aprovacao');
  await until(`Boolean(${button('Cancelar tarefa…')})`);
  const cancel=evaluate(`${button('Cancelar tarefa…')}.click()`);
  await sleep(100); await cdp('Page.handleJavaScriptDialog',{accept:true}); await cancel;
  await body('contagem · cancelada');
  await body('Cancelamento registrado. Estado do processo: nao_iniciado.');
  await cdp('Emulation.setEmulatedMedia',{features:[{name:'prefers-reduced-motion',value:'reduce'}]});
  await view(390,844,true); await cdp('Page.navigate',{url:readonly}); await title('Central de projetos'); await body('Trilha de engenharia');
  assert.equal(await evaluate("document.querySelector('#sidebar').hidden && document.querySelector('#connection').textContent.includes('somente leitura')"),true);
  assert.equal(await evaluate("getComputedStyle(document.querySelector('#theme')).transitionDuration"),'0s');
  assert.equal(await evaluate('document.documentElement.scrollWidth===innerWidth'),true);
  await capture('central-390.png');
  await click('#rail'); await click('#nav a[href="#arquitetura"]'); await until("document.querySelector('.diagram-node title')?.textContent.includes('Workspace revisado')");
  assert.equal(await evaluate("![...document.querySelectorAll('button')].some(b => b.textContent==='Salvar arquitetura')"),true);
  assert.equal(await evaluate('document.documentElement.scrollWidth===innerWidth'),true);
  const ax=await cdp('Accessibility.getFullAXTree');
  assert(ax.nodes.some(n=>n.role?.value==='main'));
  assert(ax.nodes.some(n=>n.role?.value==='image'&&n.name?.value.includes('Diagrama visual')));
  await evaluate('history.back()'); await title('Central de projetos');
  assert.deepEqual([...requests].filter(origin=>!origins.has(origin)),[]);
  assert.deepEqual(errors,[]);
  console.log(JSON.stringify({chromium:version.product,centralProntaMs:Math.round(readyMs),
    metricas:Object.fromEntries(metrics.filter(x=>['JSHeapUsedSize','TaskDuration','Nodes'].includes(x.name)).map(x=>[x.name,x.value])),
    chromiumAmostra:osMetrics,origensExternas:0,errosJS:errors.length,capturas:3,areas:12},null,2));
} catch(e) {
  if (!sessionId) console.error(stderr);
  throw e;
} finally {
  if (child.exitCode===null) {
    try{await cdp('Browser.close',{},null);}catch{/* pipe fecha primeiro */}
    await Promise.race([closed.catch(()=>{}),sleep(2500,undefined,{ref:false})]);
  }
  if (child.exitCode===null) child.kill('SIGTERM');
  await closed.catch(()=>{});
}
