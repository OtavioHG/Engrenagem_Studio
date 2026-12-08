import {mount, el, btn, note, panel} from './views.mjs';

const $=id=>document.getElementById(id);
const groups=[['Workspace',['projetos','planejamento','arquitetura','codigo']],['Inteligência',['agentes','memoria','contexto','tecnologia']],['Operação',['qualidade','design','extensoes','configuracoes']]];
const areas={
 projetos:['Central de projetos','Selecione um projeto e acompanhe seu ciclo de engenharia.','ciclo','engenharia'],
 planejamento:['Planejamento e requisitos','Ideias, decisões e versões produzidas pelo motor de engenharia.','planejamento','engenharia'],
 arquitetura:['Arquitetura e diagramas','Inspecione o fluxo calculado ou edite o desenho vinculado ao plano.','arquitetura','engenharia'],
 codigo:['Desenvolvimento e código','Arquivos da árvore virtual, sem execução de código.','codigo','engenharia'],
 agentes:['Agentes','Registro e fila local; provedores externos permanecem bloqueados.','agentes','agentes'],
 memoria:['Memória e conhecimento','Consulte registros de conhecimento do projeto ativo.','memoria','conhecimento'],
 contexto:['Engenharia de contexto','Mapa do índice e trechos locais, com origem verificável.','contexto','conhecimento'],
 tecnologia:['Inteligência tecnológica','Catálogo, evidências, comparações e ensaios registrados no TIE.','catalogo','tie'],
 qualidade:['Testes e qualidade','Inspecione a trilha de evidências sem confundir teste com prontidão.','qualidade','engenharia'],
 design:['Design e prototipagem','Identidade visual e acesso ao editor de diagramas.'],
 extensoes:['Plugins e extensões','Inventário declarativo de módulos locais.','extensoes'],
 configuracoes:['Configurações e segurança','Controle visual, permissões e histórico de recuperação.']
};
const defaults={theme:'dark',mode:'profissional',learn:false,rail:!matchMedia('(max-width:620px)').matches,inspector:true,left:false,focus:false,width:220,tabs:['projetos']};
const pref={...defaults};
try {
 const input=JSON.parse(localStorage.getItem('genesis.visual.v1')??'{}');
 for(const k of ['learn','rail','inspector','left','focus']) if(typeof input[k]==='boolean')pref[k]=input[k];
 if(['dark','light'].includes(input.theme))pref.theme=input.theme;
 if(['amador','profissional'].includes(input.mode))pref.mode=input.mode;
 if([180,200,220,240,260,280,300].includes(input.width))pref.width=input.width;
 if(Array.isArray(input.tabs))pref.tabs=[...new Set(['projetos',...input.tabs.filter(x=>typeof x==='string'&&Object.hasOwn(areas,x))])].slice(0,12);
} catch { /* Storage bloqueado: manter preferências em memória. */ }
const notify=(text)=>{$('status').textContent=text;};
let key='';
try {
 if(location.hash.startsWith('#chave=')) {
   const input=location.hash.slice(7);
   history.replaceState(null,'','#projetos');
   if(/^[A-Za-z0-9_-]{43}$/.test(input)){key=input;sessionStorage.setItem('genesis.session',key);}
 } else key=sessionStorage.getItem('genesis.session')??'';
} catch { /* A sessão em memória ainda pode funcionar. */ }
async function api(op,body={}) {
 const response=await fetch(`/api/${op}`,{method:'POST',headers:{'X-Studio-Key':key,'Content-Type':'application/json'},body:JSON.stringify(body),cache:'no-store',credentials:'omit',redirect:'error',signal:AbortSignal.timeout(15000)});
 const data=await response.json(); if(!response.ok) throw new Error(data.erro||`Falha HTTP ${response.status}`); return data;
}
async function safe(op,body,stamp=generation) {try {return await api(op,body);}catch(e){if(stamp===generation)notify(e.message||'Operação local indisponível.');return null;}}
function persist(){try{localStorage.setItem('genesis.visual.v1',JSON.stringify(pref));}catch{/* sem armazenamento persistente */}}
function layout(){
 document.documentElement.dataset.theme=pref.theme; const frame=document.querySelector('.layout');
 frame.className=`layout w${pref.width}${pref.rail?'':' no-rail'}${pref.inspector?'':' no-inspector'}${pref.left?' left':''}${pref.focus?' focus':''}`;
 $('sidebar').hidden=!pref.rail||pref.focus; $('inspector').hidden=!pref.inspector||pref.focus;
 $('rail').setAttribute('aria-expanded',String(pref.rail&&!pref.focus));$('alerts').setAttribute('aria-expanded',String(pref.inspector&&!pref.focus));$('focus').setAttribute('aria-pressed',String(pref.focus));
 $('theme').textContent=pref.theme==='dark'?'Tema claro':'Tema escuro'; $('width').value=pref.width; persist();
}
let session,projects=[],project=null,route='projetos',generation=0;
const editors=new Map();
window.addEventListener('beforeunload',event=>{
 if([...editors.values()].some(item=>item.editor.hasDraft())){event.preventDefault();event.returnValue=true;}
});
const fold=s=>String(s).normalize('NFD').replace(/\p{M}/gu,'').toLowerCase();
function anchor(text,target){const a=el('a',text);a.href=`#${target}`;if(target===route)a.setAttribute('aria-current','page');return a;}
function nav(){
 const body=$('nav');body.replaceChildren();let idx=0;
 for(const [heading,keys] of groups){const section=el('section');section.append(el('h2',heading));
 for(const k of keys){idx++;const label=pref.mode==='amador'&&k==='contexto'?'Contexto do projeto':areas[k][0];const a=anchor('',k);const n=el('span',String(idx).padStart(2,'0'),'index');n.setAttribute('aria-hidden','true');a.append(n,el('span',label));section.append(a);}body.append(section);}
 const tabs=$('tabs');tabs.replaceChildren();
 for(const k of pref.tabs){const node=el('span',null,'tab');node.append(anchor(areas[k][0],k));if(k!=='projetos'){const close=btn('×',()=>{pref.tabs=pref.tabs.filter(x=>x!==k);persist();if(route===k)location.hash='projetos';else{nav();tabs.querySelector('[aria-current=page]')?.focus();}});close.setAttribute('aria-label',`Fechar aba ${areas[k][0]}`);node.append(close);}tabs.append(node);}
}
function page(title, description, kicker){const h=el('header',null,'page');h.append(el('div',kicker,'eyebrow lead'),el('h1',title),note(description));return h;}
function select(id){ project=projects.find(p=>p.id===id)??null; $('project').value=project?.id??'';render(false);}
function settings(view){const mode=el('select');mode.setAttribute('aria-label','Modo de experiência');for(const [id,label] of [['amador','Amador'],['profissional','Profissional']]){const opt=el('option',label);opt.value=id;mode.append(opt);}mode.value=pref.mode;
 const learner=el('input');learner.type='checkbox';learner.checked=pref.learn; const label=el('label',' Camada Aprendiz');label.prepend(learner);
 const save=()=>{pref.mode=mode.value;pref.learn=learner.checked;persist();nav();notify('Preferências visuais salvas neste navegador. Nenhuma permissão foi alterada.');};mode.addEventListener('change',save);learner.addEventListener('change',save);
 view.prepend(panel('Modos de experiência',mode,label,note('Amador inclui guias; Profissional mantém a leitura técnica. Aprendiz é independente dos dois modos.')));
}
async function render(focus=true){
 const seq=++generation;const wanted=location.hash.slice(1);route=Object.hasOwn(areas,wanted)?wanted:'projetos';
 if(!pref.tabs.includes(route)){pref.tabs.push(route);persist();} nav();
 const [title,desc,op,module]=areas[route]; document.title=`${title} · Engrenagem Studio`;
 const main=$('conteudo'),view=$('view');view.replaceChildren(page(title,desc,project?`GENESIS / ${project.nome}`:'GENESIS / ESPAÇO DE TRABALHO'));
 if(focus)main.focus(); notify('');
 if(wanted&&!Object.hasOwn(areas,wanted))notify('Destino não encontrado. A central de projetos está aberta.');
 if(!session){view.append(panel('Conectar ao Studio',note('Abra a URL completa impressa pelo servidor local. A chave não é enviada a serviços externos.')));return;}
 const current=project;
 for(const [id,item] of editors)if(!item.editor.hasDraft()){item.editor.destroy();editors.delete(id);}
 const cached=route==='arquitetura'&&current&&editors.get(current.id);
 if(cached){cached.stamp=seq;view.append(cached.selected);return;}
 const selected=el('div');view.append(selected);
 const needed=!!module;
 let data=null;
 if(op&&(!needed||current&&session.modulos[module])){notify('Consultando o workspace local…');data=await safe(op,needed?{projeto:current.id}:{});if(seq!==generation)return;if(data!==null)notify('');}
 if(seq!==generation)return;
 if(needed&&(!current||!session.modulos[module])&&route!=='projetos'){
   if(route==='agentes')selected.append(panel('Provedores externos',...session.provedores.map(p=>note(`${p.nome} · ${p.inferencia} / ${p.fila}`))));
   selected.append(panel('Área indisponível',note(!current?'Selecione um projeto na Central.':session.estado_modulos[module]==='incompativel'?'O módulo tem esquema incompatível; confira pela CLI autorizada.':'O módulo não está inicializado neste workspace.'),anchor('Central de projetos','projetos')));return;
 }
 if(op && data===null && (!needed||current&&session.modulos[module])){selected.append(panel('Não foi possível carregar',btn('Tentar novamente',()=>render(false))));return;}
 if(pref.mode==='amador')selected.append(panel('Guia de trabalho',note(desc),...(route==='projetos'?[anchor('Abrir planejamento','planejamento')]:[anchor('Voltar à Central','projetos')])));
 try {
   const item={selected,stamp:seq};
   await mount(selected,{route,data,safe:(op,body)=>safe(op,body,item.stamp),project:current,projects,session,select,
     notify:message=>{if(item.stamp===generation)notify(message);},refresh:()=>{if(seq===generation)render(false);},
     keepEditor:editor=>{if(seq===generation&&current){item.editor=editor;editors.set(current.id,item);}else editor.destroy();}});
 } catch {
   if(seq===generation){notify('A interface desta área não carregou.');selected.append(btn('Tentar novamente',()=>render(false)));}
   return;
 }
 if(seq!==generation)return;
 if(route==='configuracoes')settings(selected);
 if(pref.learn&&current&&session.modulos.engenharia){const report=await safe('aprender',{projeto:current.id});if(seq!==generation||!report)return;
   const list=el('ul',null,'list'); for(const step of report.proximos_passos??[])list.append(el('li',step.orientacao));
   if(report.aprendizado?.conceitos)for(const concept of report.aprendizado.conceitos)list.append(el('li',concept));
   for(const decision of report.aprendizado?.decisoes??[])list.append(el('li',`Decisão: ${decision.titulo??decision.id}`));
   selected.append(panel('Aprendiz · explicações do projeto',list.childElementCount?list:note('Nenhuma orientação registrada para esta etapa.'),note('Conteúdo local; não é inferência.')));
 }
}
async function events(){const records=await safe('atividade');if(!records)return;const list=el('ol');for(const e of records){const li=el('li');li.append(el('strong',e.tipo),el('time',e.registrado_em));list.append(li);}$('events').replaceChildren(records.length?list:note('Nenhuma atividade registrada.'));}
function toggle(name){pref[name]=!pref[name];layout();}
$('rail').onclick=()=>{if(pref.focus)pref.focus=false;else toggle('rail');layout();};$('focus').onclick=()=>toggle('focus');$('alerts').onclick=()=>{if(pref.focus){pref.focus=false;pref.inspector=true;layout();}else toggle('inspector');if(pref.inspector&&session)events();};$('move').onclick=()=>toggle('left');$('theme').onclick=()=>{pref.theme=pref.theme==='dark'?'light':'dark';layout();};$('width').oninput=e=>{pref.width=Number(e.target.value);layout();};$('project').onchange=e=>select(e.target.value);
const dialog=$('palette'), field=$('filter');let opener,paletteSeq=0,timer;
function choices(extra=[]){ const query=fold(field.value.trim());const out=$('matches');out.replaceChildren();
 for(const [id,[label]] of Object.entries(areas))if(fold(label).includes(query)){const a=anchor(label,id);a.onclick=()=>{if(route===id)dialog.close();else dialog.close('route');};out.append(a);}
 for(const p of projects)if(query&&fold(p.nome).includes(query))out.append(btn(`Projeto · ${p.nome}`,()=>{select(p.id);dialog.close();}));
 for(const [label,dest] of extra){const a=anchor(label,dest);a.onclick=()=>dialog.close(dest===route?'':'route');out.append(a);}
 if(!out.childElementCount)out.append(note('Nenhum resultado.'));}
function openPalette(){if(!dialog.open){opener=document.activeElement;field.value='';choices();dialog.showModal();field.focus();}}
$('find').onclick=openPalette;$('close-palette').onclick=()=>dialog.close();dialog.addEventListener('close',()=>{paletteSeq++;clearTimeout(timer);if(dialog.returnValue!=='route')opener?.focus();dialog.returnValue='';});
field.oninput=()=>{choices();clearTimeout(timer);const stamp=++paletteSeq;const query=field.value.trim(),id=project?.id;if(!id||!session||query.length<2)return;
 timer=setTimeout(async()=>{const records=await Promise.allSettled([session.modulos.tie?api('catalogo',{projeto:id,consulta:query}):null,session.modulos.conhecimento?api('memoria',{projeto:id,consulta:query}):null]);if(stamp!==paletteSeq||!dialog.open)return;const entries=[];for(const t of records[0].value?.itens?.slice(0,5)??[])entries.push([`Tecnologia · ${t.nome}`,'tecnologia']);for(const m of records[1].value?.resultados?.slice(0,5)??[])entries.push([`Memória · ${m.titulo}`,'memoria']);choices(entries);},250);
};
document.addEventListener('keydown',event=>{if((event.ctrlKey||event.metaKey)&&event.key.toLowerCase()==='k'){event.preventDefault();openPalette();}});
document.querySelector('.skip').addEventListener('click',event=>{event.preventDefault();$('conteudo').focus();$('conteudo').scrollIntoView();});
window.addEventListener('hashchange',()=>render()); layout(); nav();
if(key){try {
 [session,projects]=await Promise.all([api('sessao'),api('projetos')]);
 const s=$('project');s.replaceChildren(); if(!projects.length){const o=el('option','Nenhum projeto');o.value='';s.append(o);}for(const p of projects){const option=el('option',p.nome);option.value=p.id;s.append(option);} project=projects[0]??null;
 $('connection').textContent=`● Local / ${session.edicao?'edição autorizada':session.recuperacao?'leitura e reconciliação':'somente leitura'}`;
 await render(false); if(pref.inspector)await events();
} catch(e){session=null;await render(false);notify(e.message||'Servidor indisponível.');}}
else {await render(false);$('connection').textContent='● Sem sessão';}
