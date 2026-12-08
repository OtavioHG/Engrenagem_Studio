export function el(tag, text, cls) {
  const node = document.createElement(tag);
  if (text !== undefined && text !== null) node.textContent = String(text);
  if (cls) node.className = cls;
  return node;
}
export function btn(text, action) {
  const node = el('button', text); node.type = 'button'; node.addEventListener('click', action); return node;
}
export function panel(title, ...children) {
  const box = el('section', null, 'surface'); box.append(el('h2', title), ...children); return box;
}
export function note(text) { return el('p', text, 'muted'); }
function raw(value) { return el('pre', JSON.stringify(value, null, 2)); }
function detail(title, value) { const node = el('details'); node.append(el('summary', title), raw(value)); return node; }
function empty(text) { return note(text); }
function rows(items, label, message = 'Nenhum registro nesta vista.') {
  if (!items?.length) return empty(message);
  const box = el('div'); for (const item of items) box.append(detail(label(item), item)); return box;
}
function link(text, route) { const a = el('a', text); a.href = `#${route}`; return a; }
function form(label, button, action, type='search') {
  const f = el('form', null, 'toolbar'), field = el('label', label, 'field');
  const input = el('input'); input.type = type; input.required = true; input.maxLength = 160;
  field.append(input); const b = el('button', button); b.type = 'submit'; f.append(field, b);
  f.addEventListener('submit', async event => {event.preventDefault(); b.disabled = true; try { await action(input.value.trim()); } finally {b.disabled = false;}});
  return f;
}
function viewlist(items, format) {
  const out = el('ul', null, 'list'); for (const x of items) out.append(el('li', format(x))); return out;
}
const STEPS = ['Concepção','Especificação','Projeção','Contextualização','Construção','Verificação','Evolução'];
export async function mount(view, ctx) {
  const {route, data, safe, project, session, projects, select, notify, refresh} = ctx;
  const call = (op, body={}) => safe(op,{...body,projeto:project?.id});
  if (route === 'projetos') {
    const flow = el('ol', null, 'flow');
    (data?.etapas ?? []).forEach((s,i) => { const li=el('li'); li.append(el('span',`0${i+1}`,'index'),el('strong',STEPS[i]),el('span',s.estado==='concluida'?'Concluída':'Pendente',`badge ${s.estado==='concluida'?'done':''}`)); flow.append(li); });
    const list = el('div',null,'stack');
    for(const p of projects) list.append(btn(`${p.nome} · ${p.estado}`, () => select(p.id)));
    const progress = panel('Trilha de engenharia', flow.childElementCount ? flow : empty('Sem trilha neste projeto. Inicialize a engenharia pela CLI no workspace escolhido.'));
    progress.append(link('Abrir planejamento →','planejamento'));
    const split=el('div',null,'split'); split.append(progress,panel('Projetos cadastrados',projects.length?list:empty('Nenhum projeto. Cadastre um diretório com a CLI.'))); view.append(split);
    return;
  }
  if (route === 'planejamento') {
    view.append(panel('Concepção e revisão', data.ideia ? detail(data.ideia.dados.titulo,data.ideia) : empty('Nenhuma ideia registrada.'),
      data.classificacao ? detail(`Classificação ${data.classificacao.dados.nivel}`,data.classificacao) : empty('Sem classificação.'),
      data.plano ? detail(`Plano v${data.plano.versao} · ${data.plano.dados.duracao_min} min estimados`,data.plano) : empty('Sem plano registrado.'),
      data.revisao ? detail('Última revisão registrada',data.revisao) : empty('Sem revisão.')),
      panel('Requisitos',rows(data.requisitos,x=>`${x.id} · ${x.dados.titulo}`)));
  } else if (route === 'arquitetura') {
    if (!data.plano) view.append(panel('Editor de arquitetura',empty('Crie um plano no motor de engenharia para salvar uma arquitetura vinculada.')));
    else {
      const editor=el('div'); view.append(editor);
      const {mountDiagram}=await import('./diagram.mjs');
      ctx.keepEditor(mountDiagram(editor,{plan:data.plano,editable:session.edicao&&project.estado==='ativo',notify,
        imported:data.importados,save:async diagrama=>safe('salvar-diagrama',{projeto:project.id,versao:data.plano.versao,sha256:data.plano.sha256,diagrama}).then(record=>{if(record)data.plano=record;return record;})}));
    }
    if(data.plano?.dados.fluxo) view.append(panel('Fluxo calculado pelo planejamento',detail('Nós e dependências',data.plano.dados.fluxo)));
    view.append(panel('Importações declaradas / REA',rows(data.importados,x=>`${x.dados.origem} · ${x.dados.referencia}`)));
  } else if (route === 'codigo') {
    const entries=Object.entries(data.arvore?.dados?.arquivos ?? {}), nav=el('div'), content=el('pre');
    const layout=el('div',null,'workspace-files'); layout.append(nav,content);
    for(const [name,text] of entries) nav.append(btn(name,()=>{content.textContent=text;}));
    content.textContent=entries[0]?.[1]??'';
    view.append(panel('Explorador do snapshot virtual',note('Apenas arquivos da árvore versionada; não navega pelo disco.'),entries.length?layout:empty('Nenhum arquivo construído.')));
  } else if(route==='agentes') {
    view.append(panel('Provedores externos',viewlist(session.provedores,x=>`${x.nome} · inferência ${x.inferencia} · fila ${x.fila}`)),panel('Registro e especializações',rows(data.agentes,x=>`${x.id} · ${x.adaptador} · ${x.disponivel?'disponível':'indisponível'}`)));
    const selected = el('div',null,'stack');
    const tasks=el('div',null,'stack'); let pick=0;
    function page(value) {
      ++pick; selected.replaceChildren(); tasks.replaceChildren();
      for(const task of value.tarefas) {const row=btn(`${task.tipo} · ${task.estado}`,async()=>{
        const request=++pick; selected.replaceChildren(note('Consultando tarefa…'));
        const item=await call('tarefa',{id:task.id}); if(request!==pick)return;
        if(!item){selected.replaceChildren(note('Tarefa indisponível; selecione novamente.'));return;}
        selected.replaceChildren(raw(item));
        if (session.edicao && ['aguardando_aprovacao','pronta','executando'].includes(item.tarefa.estado)) {
          const cancel=btn('Cancelar tarefa…',async()=>{
            if(!confirm(`Registrar cancelamento de ${task.tipo} (${task.id})? Isso não confirma o encerramento do processo.`))return;
            cancel.disabled=true;
            const result=await call('cancelar-tarefa',{id:task.id});
            if(result)row.textContent=`${task.tipo} · ${result.estado}`;
            if(request!==pick)return;
            if(result)selected.replaceChildren(note(`Cancelamento registrado. Estado do processo: ${result.processo.estado}.`),raw(result));
            else cancel.disabled=false;
          });
          selected.append(cancel);
        }
      }); tasks.append(row);}
      if(!value.tarefas.length)tasks.append(empty('Nenhuma tarefa registrada.'));
      if(value.proximo)tasks.append(btn('Próxima página de tarefas',async event=>{
        const control=event.currentTarget;control.disabled=true;
        const next=await call('agentes',{apos:value.proximo});if(next)page(next);else control.disabled=false;
      }));
    }
    page(data);
    view.append(panel('Fila local',tasks,selected,note('Aprovação e início de workers continuam pela CLI.')));
  } else if(route==='memoria'||route==='contexto') {
    const results=el('div');
    let stamp=0;
    const update = value=>{const list=value.resultados??value.trechos??value.arquivos;
      results.replaceChildren(rows(list,x=>x.titulo??x.caminho??x.id,'Nenhum resultado. Altere a consulta.'));
      if(value.geracao!==undefined)results.prepend(note(`Geração do índice: ${value.geracao}`));
      if(value.proximo)results.append(btn('Próxima página de arquivos',async()=>{
        const revision=++stamp;const next=await call('contexto',{apos:value.proximo});if(next&&revision===stamp)update(next);
      }));};
    if(route==='contexto')update(data);else results.append(note('Pesquise a memória local deste projeto.'));
    view.append(panel(route==='memoria'?'Consultar memória':'Buscar no índice',form('Consulta','Pesquisar',async q=>{
      const revision=++stamp;const found=await call(route,{consulta:q}); if(found&&revision===stamp) update(found);
    }),results));
  } else if(route==='tecnologia') {
    const results=el('div'); const filter=el('select'); filter.setAttribute('aria-label','Tipo tecnológico');
    for(const type of ['','biblioteca','framework','linguagem','api','sdk','mcp','skill','plugin','agente','modelo','banco','desenvolvimento','design','seguranca','automacao','metodologia']) {const option=el('option',type||'Todos os tipos');option.value=type; filter.append(option);}
    let query='', stamp=0;
    async function search(after=0){const revision=++stamp;results.replaceChildren(note('Consultando catálogo…'));
      const page=await call('catalogo',{...(query?{consulta:query}:{}),...(filter.value?{tipo:filter.value}:{}),apos:after});
      if(revision===stamp){if(page)show(page);else results.replaceChildren(note('Catálogo indisponível.'));}}
    function show(page) {results.replaceChildren(rows(page.itens,x=>`${x.nome} · ${x.versao} · ${x.tipo}`)); if(page.proximo)results.append(btn('Próxima página',()=>search(page.proximo)));}
    const queryForm=form('Nome da tecnologia','Filtrar',q=>{query=q;return search();});
    show(data); filter.addEventListener('change',()=>search());
    view.append(panel('Catálogo tecnológico',filter,queryForm,btn('Limpar filtros',()=>{query='';queryForm.reset();filter.value='';return search();}),results));
    const verdict=el('div');
    view.append(panel('Comparar avaliações registradas',note('Digite o número da avaliação e, opcionalmente, alternativas separadas por vírgula. Pontuação, cobertura e confiança são valores distintos.'),
      form('Avaliação e alternativas','Consultar',async q=>{if(!/^\d+(?:\s*,\s*\d+){0,10}$/.test(q)){notify('Use números de avaliação separados por vírgula.');return;} const [id,...others]=q.split(',').map(Number);const result=await call('recomendacao',{avaliacao:id,alternativas:others});if(result)verdict.replaceChildren(raw(result));},'text'),verdict));
    const trial=el('div'); view.append(panel('Benchmark registrado',form('UUID do ensaio','Consultar',async id=>{const result=await call('benchmark',{id});if(result)trial.replaceChildren(raw(result));},'text'),trial),panel('Monitoramento local',rows(data.fontes,x=>`${x.origem} / ${x.canal}`),rows(data.sinais,x=>`${x.nome} · ${x.versao} · ${x.sinais.join(', ')}`)));
  } else if(route==='qualidade') {
    view.append(panel('Histórico de evidências',rows(data,x=>`${x.tipo} · ${x.dados.estado??x.dados.resultado??'registro'}`),note('Registros históricos não certificam a árvore atual. Consulte a trilha de engenharia.')));
  } else if(route==='design') {
    view.append(panel('Sistema visual',note('Superfícies, estados e comandos deste workspace. Os temas podem ser alternados no cabeçalho.'),link('Editar arquitetura →','arquitetura'),note('Prototipagem de telas, Stitch e Miro não estão habilitados.')));
  } else if(route==='extensoes') {
    view.append(panel('Registro declarativo de módulos',rows(data,x=>`${x.id} · ${x.versao}`),note('Nenhum plugin, MCP ou skill é executado pelo navegador.')));
  } else if(route==='configuracoes') {
    view.append(panel('Permissões da sessão',note(session.edicao?'Edição e cancelamento autorizados no workspace privado.':'Edição e cancelamento desabilitados.'),note(session.recuperacao?'Reconciliação global autorizada.':'Reconciliação global desabilitada.'),raw(session)));
    if(session.recuperacao) {const actions=el('div',null,'toolbar'), result=el('div'); for(const [id,label] of [['agentes','Agentes'],['qualidade','Qualidade'],['tie','TIE']]) if(session.modulos[id==='qualidade'?'engenharia':id]) actions.append(btn(`Reconciliar ${label}…`,async()=>{
      const scope=id==='agentes'?' Pode resolver concessões expiradas quando houver evidência suficiente.':'';
      if(confirm(`Reconciliar ${label} em todos os projetos deste banco, inclusive arquivados?${scope}`)){const r=await safe('reconciliar',{motor:id});if(r)result.replaceChildren(raw(r));}
    }));view.append(panel('Recuperação durável',note('Operação no banco inteiro: reaplica recibos e pode resolver concessões. Não inicia ou reexecuta trabalhos.'),actions,result));}
  }
}
