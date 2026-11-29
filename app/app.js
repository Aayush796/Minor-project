import { blank, diamond, nextId, validId, connect, layout, deleteComponent, renameComponent, replayState, routingDefaults } from './model.mjs';
const $ = id => document.getElementById(id), NS = 'http://www.w3.org/2000/svg', clone = x => structuredClone(x);
let project = diamond(), stage = 'build', tool = 'select', selected = null, connectFrom = null, base = null, result = null, prediction = null, index = 0, undo = [], redo = [], view = [0, 0, 1000, 600], drag = null, playing = null, routeId = '';
const token = document.querySelector('meta[name="app-token"]').content;
const esc = s => String(s ?? '').replace(/[&<>"']/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
const field = (label, id, value, type = 'number', attrs = '') => `<label class="field">${label}<input id="${id}" type="${type}" value="${esc(value)}" ${attrs}></label>`;
const options = (items, value) => items.map(x => `<option value="${esc(typeof x === 'string' ? x : x.value)}" ${(typeof x === 'string' ? x : x.value) === value ? 'selected' : ''}>${esc(typeof x === 'string' ? x : x.label)}</option>`).join('');
const select = (label, id, items, value) => `<label class="field">${label}<select id="${id}">${options(items, value)}</select></label>`;
function notice(text, error = false) { $('notice').hidden = false; $('notice').textContent = text; $('notice').className = error ? 'error' : ''; }
function listen(id, event, fn) { $(id)?.addEventListener(event, fn); }
async function api(action, data = {}) { document.body.classList.add('busy'); try { const r = await fetch('/api/' + action, { method: 'POST', headers: { 'Content-Type': 'application/json', 'X-App-Token': token }, body: JSON.stringify(data) }); const out = await r.json(); if (!r.ok) throw Error(out.error || 'Unable to finish this action.'); return out; } finally { document.body.classList.remove('busy'); } }
function guarded(fn) { return async (...args) => { try { await fn(...args); } catch (e) { notice(e.message, true); } }; }
function remember() { undo.push(clone(project)); if (undo.length > 50) undo.shift(); redo = []; $('undo').disabled = false; $('redo').disabled = true; }
function invalidate(full = true) { stop(); result = null; prediction = null; index = 0; if (full) base = null; }
function edit(fn, full = true) { const before = clone(project); try { fn(); } catch (e) { project = before; throw e; } undo.push(before); if (undo.length > 50) undo.shift(); redo = []; invalidate(full); render(); }
function restore(p) { project = p; selected = null; connectFrom = null; routeId = ''; invalidate(); render(); }
function download(name, value) { const blob = new Blob([typeof value === 'string' ? value : JSON.stringify(value, null, 2)], { type: 'application/json' }); const a = document.createElement('a'); a.href = URL.createObjectURL(blob); a.download = name; a.click(); setTimeout(() => URL.revokeObjectURL(a.href), 1000); }
function stop() { if (playing) clearInterval(playing); playing = null; $('play').textContent = 'Play'; }
function setStage(s) { stop(); stage = s; tool = 'select'; connectFrom = null; render(); }
function currentState() { return stage === 'replay' && result ? replayState(result.base, result.events, index) : stage !== 'build' && base ? base.baseline : null; }
function svgEl(tag, attrs, parent) { const el = document.createElementNS(NS, tag); for (const [k, v] of Object.entries(attrs)) el.setAttribute(k, v); parent.append(el); return el; }
function componentColor(c) { return !c ? '#16788a' : c.status === 'failed' ? '#ce4c5c' : c.load > c.capacity + 1e-8 ? '#dd753e' : c.load / c.capacity >= .8 ? '#c39122' : '#138475'; }
function draw() {
    const s = currentState(), ns = $('nodes'), es = $('edges'); ns.replaceChildren(); es.replaceChildren(); const allocated = s?.routes[routeId], highlight = new Set(allocated?.paths.flatMap(p => p.links) || []);
    for (const e of project.network.links) { const a = project.positions[e.source], b = project.positions[e.target]; if (!a || !b) continue; const c = s?.links[e.id], active = selected?.kind === 'links' && selected.id === e.id; const g = svgEl('g', { 'data-kind': 'links', 'data-id': e.id }, es); svgEl('line', { x1: a[0], y1: a[1], x2: b[0], y2: b[1], stroke: active ? '#176dca' : highlight.has(e.id) ? '#7151b1' : s ? componentColor(c) : '#9cb0bf', 'stroke-width': active ? 4 : s ? 2 + Math.min(5, (c?.load || 0) / 12) : 2, 'stroke-dasharray': c?.status === 'failed' ? '3 6' : c?.status === 'degraded' ? '8 5' : 'none', opacity: allocated && !highlight.has(e.id) ? .2 : .8 }, g); svgEl('line', { x1: a[0], y1: a[1], x2: b[0], y2: b[1], stroke: 'transparent', 'stroke-width': 20, class: 'edge-hit' }, g); const label = svgEl('text', { x: (a[0] + b[0]) / 2, y: (a[1] + b[1]) / 2 - 8, 'text-anchor': 'middle', fill: '#617b8d', 'font-size': 11, 'paint-order': 'stroke', stroke: '#f5f8fa', 'stroke-width': 4, 'stroke-linejoin': 'round' }, g); label.textContent = s ? `${e.id} · ${(c?.load || 0).toFixed(1)}/${(c?.capacity || 0).toFixed(1)}` : `${e.id} · ${e.capacity}`; g.setAttribute('tabindex', '0'); g.setAttribute('role', 'button'); g.setAttribute('aria-label', `Link ${e.id}: ${e.source} to ${e.target}`); g.addEventListener('keydown', ev => { if (ev.key === 'Enter') { selected = { kind: 'links', id: e.id }; renderInspector(); draw(); } }); }
    for (const n of project.network.nodes) { const pos = project.positions[n.id]; if (!pos) continue; const [x, y] = pos, c = s?.nodes[n.id], active = selected?.kind === 'nodes' && selected.id === n.id, r = Math.max(17, 29 - n.level * 2); const g = svgEl('g', { 'data-kind': 'nodes', 'data-id': n.id, class: 'node', tabindex: 0, role: 'button', 'aria-label': `Node ${n.id}, level ${n.level}` }, ns); if (active || connectFrom === n.id) svgEl('circle', { cx: x, cy: y, r: r + 7, fill: 'none', stroke: '#83b0db', 'stroke-width': 2, 'stroke-dasharray': connectFrom === n.id ? '4 4' : 'none' }, g); svgEl('circle', { cx: x, cy: y, r: r, fill: componentColor(c), stroke: '#fff', 'stroke-width': 3 }, g); const glyph = svgEl('text', { x, y: y + 5, 'text-anchor': 'middle', fill: 'white', 'font-size': 14, 'font-weight': 600 }, g); glyph.textContent = c?.status === 'failed' ? '×' : n.level === 1 ? 'H' : String(n.level); const name = svgEl('text', { x, y: y + r + 23, 'text-anchor': 'middle', fill: '#25485e', 'font-size': 13, 'font-weight': 650 }, g); name.textContent = n.id; const sub = svgEl('text', { x, y: y + r + 40, 'text-anchor': 'middle', fill: '#7b92a2', 'font-size': 11 }, g); sub.textContent = c ? `${c.load.toFixed(1)} / ${c.capacity.toFixed(1)}` : `L${n.level} · capacity ${n.capacity}`; g.addEventListener('keydown', guarded(ev => { if (ev.key === 'Enter') chooseNode(n.id); if (ev.key === 'Delete' && stage === 'build') { edit(() => deleteComponent(project, 'nodes', n.id)); selected = null; render(); } })); }
    $('empty-canvas').hidden = project.network.nodes.length > 0; $('node-count').textContent = project.network.nodes.length + ' nodes'; $('link-count').textContent = project.network.links.length + ' links'; $('canvas').dataset.tool = tool; $('canvas').setAttribute('viewBox', view.join(' ')); $('zoom-label').textContent = Math.round(100000 / view[2]) + '%'; $('state-caption').textContent = s ? 'Live loads · traffic / effective capacity' : 'Design mode · capacities in traffic units';
}
function chooseNode(id) { if (tool === 'edge' && stage === 'build') { if (!connectFrom) { connectFrom = id; notice(`Now choose the node to connect to ${id}.`); } else { const from = connectFrom; connectFrom = null; edit(() => { const edge = connect(project, from, id); selected = { kind: 'links', id: edge.id }; }); notice(`Connected ${from} ↔ ${id}. Set this link’s properties in the inspector.`); } } else selected = { kind: 'nodes', id }; draw(); renderInspector(); }
function renderInspector() {
    const panel = $('inspector'), sel = selected && project.network[selected.kind].find(c => c.id === selected.id); if (!sel) { selected = null; $('selection-kind').textContent = 'Nothing selected'; panel.innerHTML = '<div class="inspector-empty"><div class="diagram">◎ — ◎</div><h2>Every component,<br>under your control.</h2><p>Select a node or link to edit its capacity, latency and reliability.</p><p>Node levels define the hierarchy. Traffic and incidents are entered in the next steps.</p></div>'; return; }
    $('selection-kind').textContent = selected.kind === 'nodes' ? 'NODE' : 'LINK'; const c = currentState()?.[selected.kind][sel.id]; panel.innerHTML = `<h2>${esc(sel.id)}</h2>${c ? `<div class="metric"><small>LOAD / EFFECTIVE CAPACITY</small><strong>${c.load.toFixed(1)} <span style="font-size:15px;color:#7592a3">/ ${c.capacity.toFixed(1)}</span></strong><div class="stat-row"><span>Status</span><b>${esc(c.status)}</b></div></div>` : ''}<form id="component-form">${field('Component ID', 'component-id', sel.id, 'text', 'required maxlength="64"')}${selected.kind === 'nodes' ? field('Hierarchy level', 'component-level', sel.level, 'number', 'min="1" max="99" step="1" required') : select('From node', 'component-source', project.network.nodes.map(n => n.id), sel.source) + select('To node', 'component-target', project.network.nodes.map(n => n.id), sel.target)}${field(selected.kind === 'nodes' ? 'Processing capacity' : 'Link capacity', 'component-capacity', sel.capacity, 'number', 'min="0.000001" step="any" required')}${field('Latency (ms)', 'component-latency', sel.latency, 'number', 'min="0" step="any" required')}${field('Reliability (0–1)', 'component-reliability', sel.reliability, 'number', 'min="0.000001" max="1" step="any" required')}<button class="primary wide" type="submit">Apply properties</button></form><p class="help">Editing a component clears computed results. Run routing again to update loads.</p><button id="delete-component" class="danger wide">Delete ${selected.kind === 'nodes' ? 'node & its links' : 'link'}</button>${c ? `<details><summary>Active incident effects</summary><pre>${esc(JSON.stringify(c.effects, null, 2))}</pre></details>` : ''}`;
    listen('component-form', 'submit', guarded(ev => { ev.preventDefault(); const kind = selected.kind, old = selected.id, id = $('component-id').value.trim(); edit(() => { renameComponent(project, kind, old, id); const obj = project.network[kind].find(x => x.id === id); if (kind === 'nodes') { obj.level = Number($('component-level').value); if (!Number.isInteger(obj.level) || obj.level < 1) throw Error('Hierarchy level must be a positive integer.'); } else { const a = $('component-source').value, b = $('component-target').value; if (a === b || project.network.links.some(e => e.id !== id && ((e.source === a && e.target === b) || (e.source === b && e.target === a)))) throw Error('Choose two different nodes without an existing duplicate link.'); obj.source = a; obj.target = b; } for (const k of ['capacity', 'latency', 'reliability']) obj[k] = Number($('component-' + k).value); selected = { kind, id }; }); notice('Component updated.'); }));
    listen('delete-component', 'click', () => { if (!confirm(`Delete ${sel.id}? Attached links, traffic demands and incidents that need this component will also be removed.`)) return; edit(() => deleteComponent(project, selected.kind, sel.id)); selected = null; render(); });
}
function renderPanel() {
    if (stage === 'build') { $('panel').innerHTML = `<div class="section"><span class="section-label">YOUR NETWORK</span><h2>Start with a canvas</h2><p>Place nodes. Draw links. Set every property yourself.</p><div class="stack"><button id="blank-network">＋ New empty graph</button><button id="demo-network">Load cascade demo</button></div></div><div class="section"><span class="section-label">OR GENERATE ONE</span>${field('Random seed', 'generator-seed', 42, 'number', 'step="1"')}${field('Nodes per level', 'level-counts', '1, 3, 6, 10', 'text')}<p class="help">Start with one HQ. Example: 1, 3, 6, 10.</p><details><summary>Connection settings</summary>${field('Maximum upstream links', 'upstream-max', 2, 'number', 'min="1" step="1"')}${field('Maximum children per parent', 'downstream-max', 20, 'number', 'min="1" step="1"')}${field('Parent-link probability', 'parent-probability', .35, 'number', 'min="0" max="1" step=".01"')}${field('Same-level backup probability', 'peer-probability', .1, 'number', 'min="0" max="1" step=".01"')}${field('Skip-level backup probability', 'skip-probability', .04, 'number', 'min="0" max="1" step=".01"')}</details><button id="generate" class="wide">Generate network</button></div><div class="section"><button id="validate" class="wide">Check graph</button><button id="network-export" class="wide" style="margin-top:8px">Export network JSON</button><p class="help">Maximum 80 nodes / 400 links here. Larger batches remain available in the Python commands.</p></div><div class="section"><button id="go-traffic" class="primary wide">Continue to traffic →</button><p class="help">Drawn links are bidirectional with shared capacity.</p></div>`; listen('blank-network', 'click', () => { if (confirm('Start an empty graph? Save your current project first if you want to keep it.')) { remember(); restore(blank()); } }); listen('demo-network', 'click', () => { if (confirm('Replace the current design with the cascade demo?')) { remember(); restore(diamond()); } }); listen('go-traffic', 'click', () => setStage('traffic')); listen('generate', 'click', guarded(generateNetwork)); listen('validate', 'click', guarded(async () => { const r = await api('validate', { project }); notice(r.connected ? 'Graph is valid and connected.' : 'Graph is valid but disconnected. Traffic without a route will be unserved.'); })); listen('network-export', 'click', () => download('network.json', project.network)); return; }
    if (stage === 'traffic') { renderTraffic(); return; } if (stage === 'incidents') { renderIncidents(); return; } renderReplay();
}
function renderTraffic() {
    const ids = project.network.nodes.map(n => n.id); $('panel').innerHTML = `<div class="section"><span class="section-label">COMMUNICATION DEMANDS</span><h2>Who talks to whom?</h2><p>Enter directional traffic. Smaller priority numbers are routed first.</p><form id="demand-form">${field('Demand ID', 'demand-id', nextId(project.demands, 'D'), 'text', 'required')}${select('From', 'demand-source', ids, ids[0])}${select('To', 'demand-target', ids, ids[1] || ids[0])}<div class="two">${field('Traffic units', 'demand-amount', 12, 'number', 'min="0" step="any" required')}${field('Priority', 'demand-priority', 0, 'number', 'min="0" max="10" step="1" required')}</div><button class="wide" type="submit">Add / update demand</button></form><div class="item-list">${project.demands.map((d, i) => `<div class="item"><div class="item-text"><b>${esc(d.id)}</b> · ${esc(d.source)} → ${esc(d.target)}<small>${d.amount} units · priority ${d.priority}</small></div><button data-demand-edit="${i}" aria-label="Edit ${esc(d.id)}">Edit</button><button data-demand-delete="${i}" aria-label="Delete ${esc(d.id)}">×</button></div>`).join('')}</div></div><div class="section"><span class="section-label">HIERARCHY-AWARE GENERATION</span><div class="two">${field('Seed', 'traffic-seed', 43, 'number', 'step="1"')}${field('Scale', 'traffic-scale', .65, 'number', 'min="0" step="any"')}</div><button id="auto-traffic" class="wide">Generate traffic</button><p class="help">Replaces the current demand list using hierarchy-conditioned probabilities.</p></div><div class="section"><span class="section-label">ROUTING SETTINGS</span><form id="routing-form">${field('Temporary capacity headroom', 'route-headroom', project.routing.headroom, 'number', 'min="1" max="3" step=".05" required')}<p class="help">1 = strict capacity. 1.25 permits temporary overload up to 125%.</p><div class="two">${field('Max paths', 'route-max_paths', project.routing.max_paths, 'number', 'min="1" max="12" step="1" required')}${field('Split chunks', 'route-split_chunks', project.routing.split_chunks, 'number', 'min="1" max="32" step="1" required')}</div><details><summary>Path cost weights</summary>${['latency', 'congestion', 'reliability', 'hop', 'capacity'].map(k => field(k[0].toUpperCase() + k.slice(1), 'route-' + k + '_weight', project.routing[k + '_weight'], 'number', 'min="0" step="any" required')).join('')}</details><button class="primary wide" type="submit">Calculate routes & loads</button></form>${base ? '<button id="go-incidents" class="wide" style="margin-top:10px">Continue to incidents →</button>' : ''}</div>${base ? `<div class="section"><span class="section-label">BASELINE</span>${loadSummary(base.baseline)}${routePicker()}</div>` : ''}`;
    listen('demand-form', 'submit', guarded(ev => { ev.preventDefault(); const id = $('demand-id').value.trim(), source = $('demand-source').value, target = $('demand-target').value, amount = Number($('demand-amount').value), priority = Number($('demand-priority').value); if (!validId(id) || !source || !target || source === target) throw Error('Choose a valid ID and two different existing nodes.'); if (project.demands.length >= 1200 && !project.demands.some(d => d.id === id)) throw Error('Maximum 1200 demands in the interactive app.'); edit(() => { const d = { id, source, target, amount, priority, kind: 'manual' }, at = project.demands.findIndex(d => d.id === id); if (at < 0) project.demands.push(d); else project.demands[at] = d; }); notice('Demand saved. Recalculate routes to update loads.'); }));
    $('panel').querySelectorAll('[data-demand-edit]').forEach(b => b.onclick = () => { const d = project.demands[Number(b.dataset.demandEdit)]; for (const k of ['id', 'source', 'target', 'amount', 'priority']) $('demand-' + k).value = d[k]; $('demand-id').focus(); }); $('panel').querySelectorAll('[data-demand-delete]').forEach(b => b.onclick = () => edit(() => project.demands.splice(Number(b.dataset.demandDelete), 1)));
    listen('auto-traffic', 'click', guarded(async () => { const seed = Number($('traffic-seed').value), scale = Number($('traffic-scale').value); if (project.demands.length && !confirm('Replace the current traffic demands?')) return; const r = await api('traffic', { project, seed, scale }); edit(() => { project.demands = r.demands; }); notice(`Generated ${r.demands.length} hierarchy-aware demands.`); }));
    listen('routing-form', 'submit', guarded(async ev => { ev.preventDefault(); const cfg = {}; for (const k of Object.keys(routingDefaults)) cfg[k] = Number($('route-' + k).value); edit(() => project.routing = cfg); const r = await api('baseline', { project }); base = r.base; render(); notice(r.connected ? 'Routes calculated. Select a demand to highlight its traffic splits.' : 'Routes calculated. This graph is disconnected; unreachable traffic is shown as unserved.'); })); listen('go-incidents', 'click', () => setStage('incidents')); bindRoutePicker();
}
function loadSummary(s) { const offered = project.demands.reduce((a, d) => a + d.amount, 0), dropped = Object.values(s.routes).reduce((a, r) => a + r.dropped, 0), over = Object.values(s.nodes).concat(Object.values(s.links)).filter(c => c.status !== 'failed' && c.load > c.capacity + 1e-8).length; return `<div class="stat-row"><span>Offered</span><b>${offered.toFixed(2)}</b></div><div class="stat-row"><span>Routed</span><b>${(offered - dropped).toFixed(2)}</b></div><div class="stat-row"><span>Unserved</span><b>${dropped.toFixed(2)}</b></div><div class="stat-row"><span>Overloaded components</span><b>${over}</b></div>`; }
function routePicker() { return select('Highlight traffic route', 'route-picker', [{ value: '', label: 'All traffic' }, ...project.demands.map(d => ({ value: d.id, label: d.id + ' · ' + d.source + ' → ' + d.target }))], routeId) + '<div id="route-detail"></div>'; }
function bindRoutePicker() { listen('route-picker', 'change', () => { routeId = $('route-picker').value; draw(); showRoute(); }); showRoute(); }
function showRoute() { const target = $('route-detail'); if (!target) return; const route = currentState()?.routes[routeId]; target.innerHTML = route ? route.paths.map(p => `<p class="help">${esc(p.nodes.join(' → '))}<br><b>${p.amount.toFixed(3)} traffic units</b></p>`).join('') + `<p class="help">Unserved: ${route.dropped.toFixed(3)}</p>` : ''; }
const causeOptions = [{ value: 'hardware', label: 'Hardware / equipment failure' }, { value: 'power_loss', label: 'Power loss' }, { value: 'environmental', label: 'Environmental disruption' }, { value: 'software', label: 'Software fault' }, { value: 'link_degradation', label: 'Link degradation' }, { value: 'maintenance', label: 'Maintenance' }, { value: 'external', label: 'Generic external disruption' }];
function renderIncidents() {
    const ids = project.network.nodes.map(n => n.id); $('panel').innerHTML = `<div class="section"><span class="section-label">INITIAL INCIDENT MODEL</span><h2>Cause changes behavior</h2><p>Schedule failures or degradation. Recovery reroutes traffic automatically.</p><form id="incident-form">${field('Incident ID', 'incident-id', nextId(project.incidents, 'I'), 'text', 'required')}${select('Cause', 'incident-cause', causeOptions, 'hardware')}${select('Component type', 'incident-kind', [{ value: 'nodes', label: 'Node' }, { value: 'links', label: 'Link' }], 'nodes')}${select('Affected component', 'incident-target', ids, selected?.kind === 'nodes' ? selected.id : ids[0])}<div class="two">${field('Start (hours)', 'incident-time', 1, 'number', 'min="0" step="any" required')}${field('Severity (0–1)', 'incident-severity', .6, 'number', 'min="0.000001" max="1" step="any" required')}</div><label class="field">Recovery after (hours)<input id="incident-duration" type="number" min="0.000001" step="any" placeholder="Automatic"><small id="duration-help">Hardware failure is permanent.</small></label><p class="connection-note" id="cause-description"></p><button class="wide" type="submit">Add / update incident</button></form></div><div class="section"><span class="section-label">SCHEDULE · ${project.incidents.length} EVENTS</span>${project.incidents.length ? project.incidents.map((i, j) => `<div class="item"><div class="item-text"><b>${esc(i.target)}</b> · ${esc(i.cause.replaceAll('_', ' '))}<small>${esc(i.id)} · t=${i.time} h${i.duration ? ' · recovery +' + i.duration + ' h' : ''}</small></div><button data-incident-edit="${j}">Edit</button><button data-incident-delete="${j}" aria-label="Delete ${esc(i.id)}">×</button></div>`).join('') : '<p>No incidents yet. A run with no incidents records the baseline behavior.</p>'}</div><div class="section"><span class="section-label">SIMULATION</span><form id="simulate-form">${field('Run until (hours)', 'sim-horizon', project.horizon, 'number', 'min="0.000001" max="10000" step="any" required')}${field('Overload persistence (hours)', 'sim-delay', project.overload_delay, 'number', 'min="0.000001" max="10000" step="any" required')}${field('Incident random seed', 'sim-seed', project.seed, 'number', 'step="1" required')}<button class="primary wide" type="submit">Run simulation →</button><p class="help">The run uses the incidents in the saved schedule above. Unsaved form entries are not included.</p></form></div>`;
    const updateTargets = () => { const kind = $('incident-kind').value, old = $('incident-target').value; $('incident-target').innerHTML = options(project.network[kind].map(c => c.id), old); };
    const updateCause = () => { const cause = $('incident-cause').value; if (cause === 'link_degradation') $('incident-kind').value = 'links'; if (['software', 'power_loss'].includes(cause)) $('incident-kind').value = 'nodes'; $('incident-kind').disabled = ['software', 'power_loss', 'link_degradation'].includes(cause); updateTargets(); const permanent = ['hardware', 'equipment'].includes(cause); $('incident-duration').disabled = permanent; $('incident-duration').required = cause === 'maintenance'; $('duration-help').textContent = permanent ? 'Permanent failure: no recovery.' : cause === 'maintenance' ? 'Required: explicitly set the maintenance duration.' : 'Leave blank to sample a reproducible recovery duration.'; $('cause-description').textContent = ({ hardware: 'Completely disconnects the component for the rest of the run.', power_loss: 'Temporary node outage, followed by recovery.', environmental: 'Reduces capacity and reliability; increases latency.', software: 'Reduces node capacity and increases processing latency.', link_degradation: 'Reduces link bandwidth and reliability; increases latency.', maintenance: 'Severity 1 means full unavailability. Smaller values reduce capacity.', external: 'Samples a temporary outage or partial degradation.' })[cause]; }; listen('incident-cause', 'change', updateCause); listen('incident-kind', 'change', updateTargets); updateCause();
    listen('incident-form', 'submit', guarded(ev => { ev.preventDefault(); const id = $('incident-id').value.trim(); if (!validId(id)) throw Error('Choose an incident ID using letters, numbers, underscores or hyphens.'); const row = { id, cause: $('incident-cause').value, kind: $('incident-kind').value, target: $('incident-target').value, time: Number($('incident-time').value), severity: Number($('incident-severity').value) }; if (!row.target) throw Error('Create a component before adding an incident.'); if (!['hardware', 'equipment'].includes(row.cause) && $('incident-duration').value !== '') row.duration = Number($('incident-duration').value); edit(() => { const at = project.incidents.findIndex(i => i.id === id); if (at < 0) { if (project.incidents.length >= 100) throw Error('Maximum 100 incidents per interactive run.'); project.incidents.push(row); } else project.incidents[at] = row; }, false); notice('Incident added to the schedule.'); }));
    $('panel').querySelectorAll('[data-incident-delete]').forEach(b => b.onclick = () => edit(() => project.incidents.splice(Number(b.dataset.incidentDelete), 1), false)); $('panel').querySelectorAll('[data-incident-edit]').forEach(b => b.onclick = () => { const i = project.incidents[Number(b.dataset.incidentEdit)]; $('incident-cause').value = i.cause === 'equipment' ? 'hardware' : i.cause; $('incident-kind').value = i.kind; updateCause(); for (const k of ['id', 'target', 'time', 'severity']) $('incident-' + k).value = i[k]; $('incident-duration').value = i.duration ?? ''; $('incident-id').focus(); });
    listen('simulate-form', 'submit', guarded(async ev => { ev.preventDefault(); const horizon = Number($('sim-horizon').value), delay = Number($('sim-delay').value), seed = Number($('sim-seed').value); edit(() => { project.horizon = horizon; project.overload_delay = delay; project.seed = seed; }, false); notice('Simulating incidents, rerouting and recording decision events…'); const r = await api('simulate', { project }); base = r.base; result = r; index = 0; stage = 'replay'; render(); notice(`Simulation complete: ${r.events.length} decision events. The experience is temporary until you choose Save experience.`); }));
}
async function runAIPrediction() {
    if (!result?.saved) {
        notice('Save the experience first so the AI can analyze its recorded scenario.', true);
        return;
    }

    notice('Analyzing the recorded network for cascading-failure risk…');

    const r = await api('predict', {
        graph_id: result.graph_id,
        scenario_id: result.scenario_id
    });

    prediction = r;
    renderPanel();

    notice(
        `AI prediction complete. ${r.components.length} highest-risk components identified.`
    );
}
function renderReplay() {
    if (!result) { $('panel').innerHTML = `<span class="section-label">EXPERIENCE REPLAY</span><h2>No recording yet</h2><p>Run a simulation from Incidents, or open one from Saved experiences.</p><button id="return-incidents" class="primary wide">Set up incidents →</button>`; listen('return-incidents', 'click', () => setStage('incidents')); return; } const s = currentState(); $('panel').innerHTML = `<div class="section"><span class="section-label">RECORDED EXPERIENCE</span><h2>Follow each change</h2><p>Only decision events are recorded. Move through the timeline below the graph.</p>${loadSummary(s)}${routePicker()}</div>
   <div class="section">
    <span class="section-label">AI NETWORK IMPACT ASSESSMENT</span>

    <h2>Network impact analysis</h2>

    <p>
        Analyze how severely the recorded incident could affect
        the network and identify the components with the highest
        predicted impact.
    </p>

    <button id="run-ai-prediction" class="primary wide">
        ${prediction ? 'Run AI Analysis Again' : 'Run AI Analysis'}
    </button>

    ${prediction ? `
        <div class="ai-result">

            <div class="ai-impact-summary">
                <div class="metric">
                    <small>NETWORK IMPACT</small>
                    <strong>
                        ${prediction.network_impact.score.toFixed(1)}
                        <span>/100</span>
                    </strong>
                </div>

                <div class="metric">
                    <small>IMPACT LEVEL</small>
                    <strong>
                        ${esc(prediction.network_impact.level)}
                    </strong>
                </div>

                <div class="metric">
                    <small>AFFECTED COMPONENTS</small>
                    <strong>
                        ${prediction.network_impact.affected_components}
                    </strong>
                </div>
            </div>

            <div class="ai-prediction-summary">
                <small>INCIDENT</small>
                <strong>
                    ${esc(prediction.incident.target)}
                </strong>
            </div>

            <div class="ai-prediction-summary">
                <small>PREDICTION POINT</small>
                <strong>
                    Event sequence ${prediction.prediction_seq}
                </strong>
            </div>

            <h3>Highest-impact components</h3>

            <div class="ai-risk-list">
                ${prediction.components.map(c => `
                    <div class="ai-risk-row">

                        <div class="ai-risk-component">
                            <b>${esc(c.component_id)}</b>
                            <small>
                                ${esc(c.component_type)}
                            </small>
                        </div>

                        <div class="ai-risk-load">
                            ${(c.load_ratio * 100).toFixed(1)}% load
                        </div>

                        <div class="ai-risk-value">
                            ${c.impact.toFixed(1)}
                        </div>

                        <div class="ai-risk-probability">
                            ${(c.risk * 100).toFixed(1)}% risk
                        </div>

                    </div>
                `).join('')}
            </div>

        </div>
    ` : `
        <p class="help">
            The AI model will analyze the network state immediately
            after incident rerouting and estimate the potential
            impact of cascading failures.
        </p>
    `}
</div>
    <div class="section"><span class="section-label">EVENT TIMELINE</span><div class="event-list"><button data-event="0" class="${index === 0 ? 'active' : ''}">0 · Loaded baseline</button>${result.events.map((e, i) => `<button data-event="${i + 1}" class="${index === i + 1 ? 'active' : ''}">${e.seq} · ${Number(e.time.toFixed(3))} h<br>${esc(e.kind.replaceAll('_', ' '))}${e.details.target ? ' · ' + esc(e.details.target) : ''}</button>`).join('')}</div></div><div class="section"><button id="save-experience" class="primary wide" ${!result.run_id ? 'disabled' : ''}>${result.saved ? 'Experience saved' : result.run_id ? 'Save experience' : 'Already in library'}</button><p class="help">Shares one base graph across scenarios in your local dataset.</p><div class="stack"><button id="export-experience">Export complete recording</button><button id="export-deltas">Export event deltas</button><button id="export-checkpoints">Export checkpoint index</button></div></div>`;

    $('panel').querySelectorAll('[data-event]').forEach(b => b.onclick = () => { stop(); seek(Number(b.dataset.event)); });
    listen('run-ai-prediction', 'click', guarded(runAIPrediction));
    listen('save-experience', 'click', guarded(async () => {
    const r = await api('save', { run_id: result.run_id });

    result.saved = true;
    result.graph_id = r.graph_id;
    result.scenario_id = r.scenario_id;

    renderPanel();

    notice('Saved locally: ' + r.graph_id + ' / ' + r.scenario_id);
    $('footer-status').textContent = 'Saved to ' + r.path;
}));
    
    listen('export-experience', 'click', () => download('experience.json', { base: result.base, manifest: result.manifest, events: result.events, checkpoints: result.checkpoints })); listen('export-deltas', 'click', () => download('events.jsonl', result.events.map(e => JSON.stringify(e)).join('\n') + '\n')); listen('export-checkpoints', 'click', () => download('checkpoints.jsonl', result.checkpoints.map(e => JSON.stringify(e)).join('\n') + '\n')); bindRoutePicker();
}

async function generateNetwork() { const counts = $('level-counts').value.split(',').map(x => Number(x.trim())); if (counts[0] !== 1 || counts.some(n => !Number.isInteger(n) || n < 1) || counts.length > 8 || counts.reduce((a, b) => a + b, 0) > 80) throw Error('Use 1–8 levels, starting with one HQ, and at most 80 nodes.'); const cfg = { levels: counts.map(n => [n, n]), upstream_min: 1, upstream_max: Number($('upstream-max').value), downstream_max: Number($('downstream-max').value), parent_probability: Number($('parent-probability').value), peer_probability: Number($('peer-probability').value), skip_probability: Number($('skip-probability').value), node_capacity: counts.map((_, i) => [Math.max(100, 900 >> i), Math.max(200, 1400 >> i)]), link_capacity: counts.map((_, i) => [Math.max(35, 180 >> i), Math.max(90, 320 >> i)]) }; const seed = Number($('generator-seed').value); if (!confirm('Replace this graph with a generated network? Save the current project first if needed.')) return; const out = await api('generate', { seed, config: cfg }); remember(); const p = blank(); p.name = 'Generated network · seed ' + seed; p.network = out.network; layout(p); restore(p); notice('Network generated. Select any component to edit its properties.'); }
function render() { document.querySelectorAll('[data-stage]').forEach(b => b.classList.toggle('active', b.dataset.stage === stage)); document.querySelectorAll('[data-tool]').forEach(b => { b.classList.toggle('active', b.dataset.tool === tool); b.disabled = stage !== 'build'; }); $('project-name').value = project.name; $('undo').disabled = !undo.length; $('redo').disabled = !redo.length; $('timeline').hidden = stage !== 'replay' || !result; $('canvas-kicker').textContent = ({ build: 'NETWORK DESIGN', traffic: 'TRAFFIC ALLOCATION', incidents: 'CAUSE-SPECIFIC EVENTS', replay: 'EVENT–DELTA REPLAY' })[stage]; $('canvas-title').textContent = ({ build: 'Build a network. Explore what happens.', traffic: 'Give your network something to carry.', incidents: 'Choose what changes, and when.', replay: 'Follow the consequences, event by event.' })[stage]; renderPanel(); renderInspector(); draw(); renderPlayback(); }
function renderPlayback() { if (!result) return; $('scrubber').max = result.events.length; $('scrubber').value = index; $('event-position').textContent = `${index} / ${result.events.length}`; $('previous').disabled = index === 0; $('next').disabled = index === result.events.length; const ev = result.events[index - 1]; $('event-summary').textContent = ev ? `t = ${Number(ev.time.toFixed(4))} h · ${ev.kind.replaceAll('_', ' ')}${ev.details.target ? ' · ' + ev.details.target : ''}` : 't = 0 h · Loaded baseline, before any incident.'; }
function point(ev) { const p = $('canvas').createSVGPoint(); p.x = ev.clientX; p.y = ev.clientY; return p.matrixTransform($('canvas').getScreenCTM().inverse()); }
$('canvas').addEventListener('pointerdown', guarded(ev => { if (ev.button !== 0) return; const hit = ev.target.closest('[data-kind]'), p = point(ev); if (hit) { if (hit.dataset.kind === 'links') { selected = { kind: 'links', id: hit.dataset.id }; renderInspector(); draw(); return; } const id = hit.dataset.id; if (tool === 'edge') { chooseNode(id); return; } selected = { kind: 'nodes', id }; renderInspector(); draw(); if (stage === 'build' && tool === 'select') drag = { kind: 'node', id, start: [p.x, p.y], at: [...project.positions[id]], snapshot: clone(project), moved: false }; } else if (tool === 'node' && stage === 'build') { if (project.network.nodes.length >= 80) throw Error('Interactive editor supports up to 80 nodes.'); edit(() => { const id = nextId(project.network.nodes, 'N'); project.network.nodes.push({ id, level: project.network.nodes.length ? 2 : 1, capacity: 100, latency: 1, reliability: .99 }); project.positions[id] = [p.x, p.y]; selected = { kind: 'nodes', id }; }); } else { drag = { kind: 'pan', client: [ev.clientX, ev.clientY], view: [...view] }; } $('canvas').setPointerCapture(ev.pointerId); }));
$('canvas').addEventListener('pointermove', ev => { if (!drag) return; if (drag.kind === 'node') { const p = point(ev); project.positions[drag.id] = [drag.at[0] + p.x - drag.start[0], drag.at[1] + p.y - drag.start[1]]; drag.moved = true; draw(); } else { const rect = $('canvas').getBoundingClientRect(), scale = Math.max(drag.view[2] / rect.width, drag.view[3] / rect.height); view = [drag.view[0] - (ev.clientX - drag.client[0]) * scale, drag.view[1] - (ev.clientY - drag.client[1]) * scale, ...drag.view.slice(2)]; draw(); } });
function finishDrag() { if (drag?.kind === 'node' && drag.moved) { undo.push(drag.snapshot); redo = []; $('undo').disabled = false; $('redo').disabled = true; } drag = null; }
$('canvas').addEventListener('pointerup', finishDrag); $('canvas').addEventListener('pointercancel', finishDrag);
function zoom(factor) { const w = Math.min(6000, Math.max(250, view[2] * factor)), h = w * .6; view = [view[0] + (view[2] - w) / 2, view[1] + (view[3] - h) / 2, w, h]; draw(); }
$('canvas').addEventListener('wheel', ev => { ev.preventDefault(); zoom(ev.deltaY > 0 ? 1.1 : .9); }, { passive: false });
listen('zoom-in', 'click', () => zoom(.8)); listen('zoom-out', 'click', () => zoom(1.25)); listen('fit', 'click', () => { const ps = Object.values(project.positions); if (!ps.length) view = [0, 0, 1000, 600]; else { const xs = ps.map(p => p[0]), ys = ps.map(p => p[1]), w = Math.max(700, Math.max(...xs) - Math.min(...xs) + 180, (Math.max(...ys) - Math.min(...ys) + 180) / .6); view = [(Math.min(...xs) + Math.max(...xs) - w) / 2, (Math.min(...ys) + Math.max(...ys) - w * .6) / 2 + 20, w, w * .6]; } draw(); });
listen('arrange', 'click', () => { remember(); layout(project); view = [0, 0, 1000, 600]; render(); });
document.querySelectorAll('[data-stage]').forEach(b => b.onclick = () => setStage(b.dataset.stage)); document.querySelectorAll('[data-tool]').forEach(b => b.onclick = () => { tool = b.dataset.tool; connectFrom = null; render(); notice(tool === 'node' ? 'Click empty canvas to place a node.' : tool === 'edge' ? 'Click the first node, then the second node.' : 'Drag a node to move it, or select a component to edit it.'); });
listen('undo', 'click', () => { if (undo.length) { redo.push(clone(project)); restore(undo.pop()); } }); listen('redo', 'click', () => { if (redo.length) { undo.push(clone(project)); restore(redo.pop()); } });
listen('project-name', 'change', () => { remember(); project.name = $('project-name').value.trim() || 'Untitled network'; });
listen('export', 'click', () => download((project.name.replace(/[^a-z0-9_-]/gi, '_') || 'network') + '.json', { studio_version: 1, ...project }));
listen('import', 'click', () => $('file-input').click());
listen('file-input', 'change', guarded(async ev => { const f = ev.target.files[0]; if (!f) return; try { if (f.size > 2000000) throw Error('Choose a JSON file smaller than 2 MB.'); const raw = JSON.parse(await f.text()); let p; if (raw.network) p = { ...blank(), ...raw, routing: { ...routingDefaults, ...(raw.routing || raw.routing_config || {}) } }; else if (raw.nodes && raw.links) p = { ...blank(), name: f.name.replace(/\.json$/, ''), network: raw }; else throw Error('Choose a saved project or network JSON file.'); delete p.baseline; delete p.studio_version; p.positions = p.positions || {}; const answer = await api('validate', { project: p }); p = answer.project; if (!p.network.nodes.every(n => Array.isArray(p.positions[n.id]) && p.positions[n.id].length === 2 && p.positions[n.id].every(Number.isFinite))) layout(p); if (!confirm('Replace the current project with this file?')) return; remember(); restore(p); notice('Project loaded' + (answer.connected ? '.' : '. This graph is disconnected; unreachable demands will be unserved.')); } finally { ev.target.value = ''; } }));
listen('previous', 'click', () => seek(index - 1)); listen('next', 'click', () => seek(index + 1)); listen('scrubber', 'input', ev => { stop(); seek(Number(ev.target.value)); }); function seek(n) { if (!result) return; index = Math.max(0, Math.min(result.events.length, n)); draw(); renderInspector(); renderPlayback(); renderPanel(); if (index === result.events.length) stop(); }
listen('play', 'click', () => { if (playing) { stop(); return; } if (!result) return; if (index === result.events.length) seek(0); $('play').textContent = 'Pause'; playing = setInterval(() => seek(index + 1), 850); });
listen('library', 'click', guarded(async () => { const r = await api('library'); $('library-list').innerHTML = r.scenarios.length ? r.scenarios.map((s, i) => `<div class="library-row"><div>${esc(s.graph_id)}<small>${esc(s.scenario_id)} · ${s.events} events</small></div><button data-load="${i}">Open</button></div>`).join('') : '<p>No saved experiences yet. Run a simulation and choose Save experience.</p>'; $('library-dialog').showModal(); $('library-list').querySelectorAll('[data-load]').forEach(b => b.onclick = guarded(async () => { if (!confirm('Open this experience and replace the current editor project?')) return; const s = r.scenarios[Number(b.dataset.load)], loaded = await api('load', s); remember(); restore(loaded.project); if (!project.network.nodes.every(n => project.positions[n.id])) layout(project); result = loaded; base = loaded.base; stage = 'replay'; index = 0; selected = null; $('library-dialog').close(); render(); notice('Saved experience loaded. Go to Build network to edit a copy.'); })); })); listen('close-library', 'click', () => $('library-dialog').close());
if (location.protocol === 'file:') notice('Double-click Start App.command in the project folder to launch the connected app.', true); render();

if (document.modelContext?.registerTool) {
    const lifecycle = new AbortController();
    const tools = [{ name: 'read_network_project', title: 'Read current network', description: 'Read counts and workflow state for the open network project.', inputSchema: { type: 'object', properties: {}, additionalProperties: false }, annotations: { readOnlyHint: true }, execute() { return { name: project.name, nodes: project.network.nodes.length, links: project.network.links.length, demands: project.demands.length, incidents: project.incidents.length, stage, recordedEvents: result?.events.length || 0 }; } },
    { name: 'show_recorded_event', title: 'Show recorded event', description: 'Navigate the visible graph to a recorded event. Does not change the graph or save data.', inputSchema: { type: 'object', properties: { sequence: { type: 'integer', minimum: 0 } }, required: ['sequence'], additionalProperties: false }, annotations: { readOnlyHint: false }, execute(input) { if (!result) throw Error('Run or load an experience first.'); if (!Number.isInteger(input.sequence) || input.sequence < 0 || input.sequence > result.events.length) throw Error('Sequence is outside this recording.'); stop(); stage = 'replay'; index = input.sequence; render(); return { sequence: index, event: index ? result.events[index - 1].kind : 'baseline' }; } }];
    for (const tool of tools) { try { Promise.resolve(document.modelContext.registerTool(tool, { signal: lifecycle.signal })).catch(() => { }); } catch { } }
    window.addEventListener('pagehide', () => lifecycle.abort(), { once: true });
}
