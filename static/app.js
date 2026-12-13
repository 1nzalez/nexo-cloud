(() => {
  const token = document.querySelector('meta[name="csrf-token"]')?.content || '';
  const $ = (id) => document.getElementById(id);
  const addModal = $('addModal'), importModal = $('importModal');
  const state = { items: [], searchTimer: null, toastTimer: null };
  const dateLabel = $('dateGreeting');
  if (dateLabel) dateLabel.textContent = new Intl.DateTimeFormat('es-ES',{weekday:'long',day:'2-digit',month:'long'}).format(new Date()).toUpperCase() + ' · TU ESPACIO ESTÁ LISTO';
  const statusOptions = [
    ['new','Pendiente'],['opened','Perfil revisado'],['followed','Ya lo sigues'],['reciprocated','Te sigue de vuelta'],['skipped','Omitido']
  ];
  const sourceLabels = { own_reel:'Comentario en mi Reel', csv:'Importación CSV', manual:'Añadido manualmente', referral:'Recomendación' };
  const escapeHtml = (value) => String(value ?? '').replace(/[&<>"']/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
  function toast(message) {
    const el = $('toast'); el.textContent = message; el.classList.add('show');
    clearTimeout(state.toastTimer); state.toastTimer = setTimeout(() => el.classList.remove('show'), 3000);
  }
  async function api(url, options = {}) {
    const headers = { ...(options.headers || {}) };
    if (options.body && !(options.body instanceof FormData)) headers['Content-Type'] = 'application/json';
    if (['POST','PATCH','DELETE'].includes((options.method || 'GET').toUpperCase())) headers['X-CSRF-Token'] = token;
    const response = await fetch(url, { ...options, headers });
    if (response.status === 401) { window.location.href = '/login'; throw new Error('Tu sesión terminó.'); }
    const data = response.headers.get('content-type')?.includes('application/json') ? await response.json() : {};
    if (!response.ok) throw new Error(data.error || 'No se pudo completar la operación.');
    return data;
  }
  async function loadStats() {
    const s = await api('/api/stats');
    $('metricTotal').textContent = s.total;
    $('metricNew').textContent = s.statuses.new;
    $('metricFollowed').textContent = s.statuses.followed;
    $('metricReciprocal').textContent = s.statuses.reciprocated;
  }
  function renderRows(items) {
    const tbody = $('leadRows'); $('contactCount').textContent = items.length;
    $('tableSummary').textContent = `Mostrando ${items.length} contacto${items.length === 1 ? '' : 's'}`;
    $('emptyState').classList.toggle('hidden', items.length !== 0);
    tbody.innerHTML = items.map(item => {
      const opts = statusOptions.map(([value,label]) => `<option value="${value}" ${item.status===value?'selected':''}>${label}</option>`).join('');
      const initial = escapeHtml((item.username[0] || '?').toUpperCase());
      const source = escapeHtml(sourceLabels[item.source] || item.source);
      const date = item.created_at ? new Intl.DateTimeFormat('es-ES',{day:'2-digit',month:'short',year:'numeric'}).format(new Date(item.created_at)) : '—';
      return `<tr data-id="${item.id}"><td><div class="profile-cell"><div class="profile-avatar">${initial}</div><div><div class="profile-name">@${escapeHtml(item.username)}</div><div class="profile-handle">instagram.com/${escapeHtml(item.username)}</div></div></div></td><td><span class="source-tag">${source}</span></td><td><select class="status-select" data-status="${item.id}" aria-label="Estado de @${escapeHtml(item.username)}">${opts}</select></td><td>${date}</td><td><div class="row-actions"><a class="open-profile" href="${escapeHtml(item.profile_url)}" target="_blank" rel="noopener noreferrer" data-open="${item.id}">Abrir perfil ↗</a><button class="delete-row" data-delete="${item.id}" title="Eliminar" aria-label="Eliminar @${escapeHtml(item.username)}">×</button></div></td></tr>`;
    }).join('');
  }
  async function loadLeads() {
    const q = $('searchInput').value.trim(); const status = $('statusFilter').value;
    const params = new URLSearchParams({q, status});
    const data = await api(`/api/leads?${params}`); state.items = data.items; renderRows(state.items);
  }
  async function refresh() { try { await Promise.all([loadStats(), loadLeads()]); } catch (e) { toast(e.message); } }
  function openDialog(dialog) { if (typeof dialog.showModal === 'function') dialog.showModal(); else dialog.setAttribute('open',''); }
  function closeDialog(dialog) { if (typeof dialog.close === 'function') dialog.close(); else dialog.removeAttribute('open'); }
  function addOpen() { $('usernameInput').value=''; $('notesInput').value=''; $('sourceInput').value='manual'; openDialog(addModal); setTimeout(()=>$('usernameInput').focus(),80); }
  function importOpen() { $('csvFile').value=''; $('fileName').textContent='o arrástralo aquí · máximo 2 MB'; $('doImport').disabled=true; openDialog(importModal); }
  ['openAdd','addShortcut','emptyAdd'].forEach(id => $(id)?.addEventListener('click', addOpen));
  ['openImport','importShortcut'].forEach(id => $(id)?.addEventListener('click', importOpen));
  $('searchInput').addEventListener('input', () => { clearTimeout(state.searchTimer); state.searchTimer = setTimeout(loadLeads,220); });
  $('statusFilter').addEventListener('change', loadLeads);
  $('addForm').addEventListener('submit', async (event) => {
    if (event.submitter?.value === 'cancel') return;
    event.preventDefault();
    const button = $('saveLead'); button.disabled = true;
    try {
      await api('/api/leads',{method:'POST',body:JSON.stringify({username:$('usernameInput').value,source:$('sourceInput').value,notes:$('notesInput').value})});
      closeDialog(addModal); toast('Contacto añadido a tu espacio.'); await refresh();
    } catch(e) { toast(e.message); } finally { button.disabled=false; }
  });
  $('csvFile').addEventListener('change', () => { const f=$('csvFile').files[0]; $('fileName').textContent=f?`${f.name} · ${(f.size/1024).toFixed(0)} KB`:'o arrástralo aquí · máximo 2 MB'; $('doImport').disabled=!f; });
  $('importForm').addEventListener('submit', async (event) => {
    if (event.submitter?.value === 'cancel') return;
    event.preventDefault(); const file=$('csvFile').files[0]; if(!file)return;
    const button=$('doImport');button.disabled=true;
    const form=new FormData();form.append('file',file);
    try { const result=await api('/api/import',{method:'POST',body:form});closeDialog(importModal);toast(`${result.created} añadidos · ${result.duplicates} repetidos · ${result.invalid} inválidos`);await refresh(); }
    catch(e){toast(e.message);} finally{button.disabled=false;}
  });
  $('leadRows').addEventListener('change', async (event) => {
    const select=event.target.closest('[data-status]');if(!select)return;
    select.disabled=true;
    try{await api(`/api/leads/${select.dataset.status}`,{method:'PATCH',body:JSON.stringify({status:select.value})});toast('Estado actualizado.');await refresh();}
    catch(e){toast(e.message);await loadLeads();}finally{select.disabled=false;}
  });
  $('leadRows').addEventListener('click', async (event) => {
    const open=event.target.closest('[data-open]');
    if(open){const row=open.closest('tr');const select=row?.querySelector('[data-status]');if(select&&select.value==='new'){try{await api(`/api/leads/${open.dataset.open}`,{method:'PATCH',body:JSON.stringify({status:'opened'})});select.value='opened';await loadStats();}catch(e){toast(e.message);}}return;}
    const del=event.target.closest('[data-delete]');if(!del)return;
    const row=del.closest('tr');const handle=row?.querySelector('.profile-name')?.textContent||'este contacto';
    if(!window.confirm(`¿Eliminar ${handle} de tu lista?`))return;
    try{await api(`/api/leads/${del.dataset.delete}`,{method:'DELETE'});toast('Contacto eliminado.');await refresh();}catch(e){toast(e.message);}
  });
  refresh();
})();
