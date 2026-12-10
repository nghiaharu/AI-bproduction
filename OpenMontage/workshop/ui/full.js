"use strict";

const fullState = {
  tab:"pipelines", query:"", filter:"", limit:32, library:null, preflight:null,
  providers:null, native:null, runs:null, prompt:null, pid:null, guide:null, result:null, agents:{}, agent:null,
  geminiModel:null,
};
const fullTabs = {pipelines:"Pipeline",skills:"Skills",tools:"Công cụ",providers:"Nhà cung cấp"};
const agentLabels = {gemini:"Gemini · Vertex AI",claude:"Claude",openai:"ChatGPT · OpenAI API"};
const legacyAgent = agent => agent === "codex" ? "openai" : agent;
const statusLabels = {
  available:"Sẵn sàng", degraded:"Giới hạn", unavailable:"Cần thiết lập",
  prepared:"Chờ chạy", running:"Đang chạy", done:"Hoàn tất", error:"Gặp lỗi", interrupted:"Gián đoạn",
  waiting:"Chưa bắt đầu", in_progress:"Đang làm", completed:"Đã xong", awaiting_human:"Chờ duyệt",
  failed:"Gặp lỗi", skipped:"Đã bỏ qua",
};

function statusChip(status) {
  const active = ["available","done","completed"].includes(status);
  return `<span class="chip ${active ? "" : ["waiting","skipped"].includes(status) ? "muted" : "pending"}">
    ${escape(statusLabels[status] || status)}</span>`;
}
function fullHeader(title, subtitle, tools = "") {
  return `<header class="project-head"><div><h1>${escape(title)}</h1>
    <div class="project-meta"><span>${escape(subtitle)}</span></div></div>
    <div class="actions">${tools}</div></header>`;
}
function waiting(text) {
  return `<div class="initial" role="status"><span class="spinner" aria-hidden="true"></span> ${escape(text)}</div>`;
}
function row(title, detail, actions, extra = "") {
  return `<article class="full-row"><div><strong>${escape(title)}</strong>${detail ? `<p>${escape(detail)}</p>` : ""}${extra}</div>
    <div class="actions">${actions}</div></article>`;
}

function dataForTab() {
  if (fullState.tab === "pipelines") return fullState.library?.pipelines;
  if (fullState.tab === "skills") return fullState.library?.skills;
  if (fullState.tab === "tools") return fullState.preflight?.tools;
  return fullState.providers;
}
function selectedGroup(item) {
  if (fullState.tab === "tools") return item.capability;
  if (fullState.tab === "skills") return item.category;
  if (fullState.tab === "providers") return item.configured ? "Đã thiết lập" : "Chưa thiết lập";
  return item.category;
}
function filterItems(items) {
  const query = fullState.query.trim().toLocaleLowerCase("vi");
  return items.filter(item =>
    (!fullState.filter || selectedGroup(item) === fullState.filter)
    && (!query || Object.values(item).flat().some(value => String(value).toLocaleLowerCase("vi").includes(query))));
}
function fullRows() {
  const items = dataForTab();
  if (!items) return waiting("Đang đọc dữ liệu OpenMontage");
  const matches = filterItems(items);
  if (!matches.length) return '<div class="timeline-empty">Không có mục phù hợp.</div>';
  const cards = matches.slice(0, fullState.limit).map(item => {
    if (fullState.tab === "skills") {
      return row(item.title, item.path, button("Mở skill","full-guide",{kind:"ghost",small:true,value:item.path}));
    }
    if (fullState.tab === "tools") {
      return row(item.name, [item.capability,item.provider,item.runtime].join(" · "),
        statusChip(item.status) + button("Chi tiết","full-tool",{kind:"ghost",small:true,value:item.name}));
    }
    if (fullState.tab === "providers") {
      return row(item.key,item.hint,statusChip(item.configured ? "available" : "waiting") +
        button(item.vertex ? "Vertex AI" : "Thiết lập",item.vertex ? "settings" : "full-provider",{kind:"ghost",small:true,value:item.key}));
    }
    return row(item.name, `${item.stageCount} bước · ${item.description}`,
      button("Xem pipeline","full-pipeline",{kind:"ghost",small:true,value:item.name}) +
      button("Tạo dự án","full-new",{kind:"secondary",small:true,value:item.name}));
  }).join("");
  return `<div class="full-list">${cards}</div>
    <div class="section-head" style="margin-top:12px;margin-bottom:0">
    <small>${Math.min(matches.length,fullState.limit)} / ${matches.length} mục</small>
    ${matches.length > fullState.limit ? button("Xem thêm","full-more",{small:true}) : ""}
  </div>`;
}

function fullLibrary(p) {
  const lib = fullState.library;
  const current = dataForTab() || [];
  const groups = [...new Set(current.map(selectedGroup).filter(Boolean))].sort();
  const engines = fullState.preflight?.engines;
  const order = [["ffmpeg","FFmpeg"],["remotion","Remotion"],["hyperframes","HyperFrames"]];
  const headline = lib ? `${lib.pipelines.length} pipeline · ${lib.skills.length} mục skill${fullState.preflight ? ` · ${fullState.preflight.tools.length} công cụ` : ""}` : "Pipeline, kỹ năng và công cụ của dự án";
  return fullHeader("OpenMontage",headline,button("Hướng dẫn Agent","full-guide",{glyph:"text",kind:"ghost",value:"AGENT_GUIDE.md"})) +
    (p ? jobView(p) : "") + `<section class="panel">
    <nav class="full-tabs" aria-label="Thư viện OpenMontage">
      ${Object.entries(fullTabs).map(([key,label])=>`<button type="button" class="${key===fullState.tab?"active":""}" data-action="full-tab" data-value="${key}" aria-pressed="${key===fullState.tab}">${label}</button>`).join("")}
    </nav><div class="full-body">
      ${engines && ["tools","pipelines"].includes(fullState.tab) ? `<div class="full-runtime">
        ${order.map(([key,label])=>`<span class="chip ${engines[key]?"":"pending"}">${label} · ${engines[key]?"Sẵn sàng":"Cần thiết lập"}</span>`).join("")}
      </div>` : ""}
      <div class="full-filter">
        <input id="full-search" value="${escape(fullState.query)}" type="search" aria-label="Tìm trong thư viện OpenMontage" placeholder="Tìm ${fullTabs[fullState.tab].toLowerCase()}">
        <select id="full-group" aria-label="Nhóm">${optionList([["","Tất cả nhóm"],...groups.map(x=>[x,x])],fullState.filter)}</select>
        ${fullState.tab==="tools"?button("Kiểm tra lại","full-preflight",{small:true}):""}
      </div>
      <div id="full-results">${fullRows()}</div>
    </div></section>`;
}

async function openFull(tab = "pipelines") {
  state.panel = "full";
  fullState.tab = tab;
  fullState.query = fullState.filter = "";
  fullState.limit = 32;
  render();
  if (!fullState.library) fullState.library = await api("/full");
  if (fullState.tab === "tools" && !fullState.preflight) fullState.preflight = await api("/full/preflight");
  if (fullState.tab === "providers" && !fullState.providers) fullState.providers = (await api("/full/providers")).fields;
  if (state.panel === "full") render();
}

async function refreshFullProject() {
  if (!state.project) return;
  const pid = state.project.id;
  const [runs, native] = await Promise.all([api(endpoint("/full/runs")),api(endpoint("/full/agent"))]);
  if (state.project?.id !== pid) return;
  fullState.runs = runs;
  fullState.native = native || null;
  fullState.pid = pid;
}
async function loadNativeProject() {
  await refreshFullProject();
  if (["full-runs","production"].includes(state.panel)) render();
  if (state.panel === "production" && !fullState.agents[selectedAgent()]) await refreshAgents();
}
function selectedAgent() {
  return legacyAgent(fullState.agent || state.project?.agent || "gemini");
}
function selectedGeminiModel() {
  return fullState.geminiModel || state.project?.geminiModel || fullState.agents.gemini?.model;
}
async function refreshAgents(agent = selectedAgent()) {
  Object.assign(fullState.agents, await api(`/agents?agent=${encodeURIComponent(agent)}`));
  if (state.panel === "production" && agent === selectedAgent()) render();
}
function agentControls(agent) {
  const info = fullState.agents?.[agent];
  const status = !info ? "Đang kiểm tra kết nối" : agent === "gemini" ?
    (info.ready ? `Vertex AI · ${info.project}` : "Cần cấu hình Google Cloud") :
    info.ready ? `${agent==="claude" ? "API Anthropic" : "API OpenAI"} · ${info.model}` :
    agent==="claude" ? "Chưa có API key Anthropic" : "Chưa có API key OpenAI";
  return `<div class="full-agent-controls">
    ${select("Agent","agent",Object.entries(agentLabels),agent)}
    ${agent==="gemini" && info ? select("Model Gemini","gemini_model",Object.entries(info.models),selectedGeminiModel()) : ""}
    <div class="full-agent-status"><span class="hint">${escape(status)}</span>
    <div class="actions">
      ${agent==="claude" ? button(info?.ready ? "Đổi API key" : "Nhập API key Anthropic","agent-key",{small:true,disabled:working()}) : ""}
      ${agent==="openai" ? button(info?.ready ? "Đổi API key" : "Nhập API key OpenAI","openai-key",{small:true,disabled:working()}) : ""}
      ${agent==="gemini" && !info?.ready ? button("Cấu hình Vertex","vertex-settings",{small:true,disabled:working()}) : ""}
      ${button("Kiểm tra kết nối","agent-check",{small:true,value:agent,disabled:working()})}
    </div></div></div>
    ${agent==="gemini" ? '<p class="hint">Lượt chat Gemini dùng hạn mức và phí token theo dự án Google Cloud.</p>' :
      agent==="claude" ? '<p class="hint">Lượt chat Claude dùng hạn mức và phí token của Anthropic Console.</p>' :
      '<p class="hint">Lượt chat ChatGPT dùng hạn mức và phí token của OpenAI Platform.</p>'}`;
}
function fullRuns(p) {
  if (!p) return fullLibrary(p);
  const result = fullState.pid === p.id ? fullState.runs : null;
  return fullHeader("Lượt công cụ",p.title,button("Thêm lượt","full-tab",{glyph:"plus",kind:"primary",value:"tools"}))
    + jobView(p) + `<section class="panel catalog">${!result ? waiting("Đang mở lịch sử công cụ") : result.length ?
        `<div class="full-list">${result.map(item => row(item.name, `${item.provider} · ${item.created.replace("T"," ").slice(0,16)}`,
        statusChip(item.status) + button("Biên nhận","full-receipt",{kind:"ghost",small:true,value:item.id}))).join("")}</div>` :
        '<p class="timeline-empty">Các lượt chạy và tệp kết quả sẽ xuất hiện ở đây.</p>'}</section>`;
}

function nativeView(p) {
  const notebook = fullState.pid === p.id ? fullState.native : null;
  const job = jobView(p);
  const loading = !notebook ? waiting("Đang mở pipeline") : "";
  const files = notebook?.renders || [];
  const agent = selectedAgent();
  return fullHeader(p.title, p.pipeline_type || "OpenMontage",
    button("Nhập tệp","upload",{glyph:"upload",disabled:working()}) +
    button("Phụ đề tự động","auto-captions",{glyph:"text",kind:"secondary",disabled:working()}) +
    `<a class="btn ghost" href="/p/${p.id}" target="_blank" rel="noopener">${icon("arrow")}Backlot</a>`) + job +
    `<div class="full-chat ${p.mode==="native"?"":"full-chat-single"}"><section class="panel">
      <div class="full-transcript">${loading}${notebook?.messages.length ? notebook.messages.map(r =>
      `<article class="full-message ${r.role==="user"?"user":""}"><strong>${r.role==="user"?"Bạn":escape(r.model || agentLabels[legacyAgent(r.agent)] || "Agent")}</strong><p>${escape(r.text)}</p></article>`).join("")
      : (notebook ? '<p class="hint">Chọn Agent và gửi yêu cầu cho dự án này.</p>' : "")}</div>
      <form id="native-chat" class="full-compose">
        ${agentControls(agent)}
        ${textarea("Yêu cầu cho Agent","prompt",fullState.prompt ?? (!notebook?.messages.length?(p.intake ? "Soạn phương án Nội dung phim theo hồ sơ khách hàng và định tuyến Phase 2." : p.brief):""), "required minlength=2 maxlength=35000")}
        <div class="actions"><button type="submit" class="btn primary" ${working() || !notebook || !fullState.agents?.[agent]?.ready?"disabled":""}>${icon("sparkle")}Gửi Agent</button>
        ${button("Lượt công cụ","full-runs",{kind:"ghost",small:true})}</div>
      </form>
    </section>${p.mode==="native"?`<aside class="panel full-pipeline"><header class="section-head"><h2>Checkpoint</h2></header>
      <div class="full-list">${(notebook?.stages||[]).map(stage=>row(stage.name, stage.approval?"Có bước duyệt":"",
      statusChip(stage.status) + (stage.guide?button("Skill","full-guide",{kind:"ghost",small:true,value:stage.guide}):"") +
      (stage.status==="awaiting_human"?button("Duyệt","full-gate",{kind:"secondary",small:true,disabled:working(),value:stage.name}):""))).join("")}</div>
    </aside>`:""}</div>
    ${files.length?`<section class="panel catalog full-native-renders"><header class="section-head"><h2>Bản render của pipeline</h2></header>
      <div class="full-list">${files.map(path=>row(path.split("/").at(-1),path,
        button("Xem","full-preview",{small:true,value:path}) + `<a class="btn ghost small" href="${urlMedia(p.id,path)}" download>Tải</a>`)).join("")}</div>
    </section>`:""}`;
}

function fullViews(view, p) {
  if (view === "full-runs") return fullRuns(p);
  if (view === "production" && p) return nativeView(p);
  return fullLibrary(p);
}
function bindFullView() {
  selector("#full-search")?.addEventListener("input", ({target}) => {
    fullState.query = target.value;
    fullState.limit = 32;
    selector("#full-results").innerHTML = fullRows();
  });
  selector("#full-group")?.addEventListener("change", ({target}) => {
    fullState.filter = target.value;
    fullState.limit = 32;
    selector("#full-results").innerHTML = fullRows();
  });
  const chat = selector("#native-chat");
  if (chat) {
    chat.addEventListener("input", () => { fullState.prompt = new FormData(chat).get("prompt"); });
    selector('select[name="agent"]',chat)?.addEventListener("change", ({target}) => {
      fullState.prompt = new FormData(chat).get("prompt");
      fullState.agent = target.value;
      render();
      refreshAgents(target.value).catch(error => toast(error.message,true));
    });
    selector('select[name="gemini_model"]',chat)?.addEventListener("change", ({target}) => { fullState.geminiModel = target.value; });
    chat.addEventListener("submit", async ev => {
      ev.preventDefault();
      if (working()) return;
      const submit = selector("[type=submit]",chat);
      submit.disabled = true;
      try {
        const fields = new FormData(chat);
        const agent = fields.get("agent");
        await startJob("/full/agent",{prompt:fields.get("prompt"),agent,
          ...(agent==="gemini" ? {gemini_model:fields.get("gemini_model")} : {})});
        fullState.prompt = null;
        await refreshFullProject();
        render();
      } catch(error) { toast(error.message,true); submit.disabled = false; }
    });
  }
}

async function guideDialog(path, offset = 0) {
  const guide = await api(`/full/guide?path=${encodeURIComponent(path)}&offset=${offset}`);
  fullState.guide = guide;
  showDialog(guide.title,`<p class="hint">${escape(guide.path)}</p><pre class="full-code">${escape(guide.text)}</pre>
    ${guide.files.length ? `<details><summary>Tài liệu và mã đi kèm</summary><div class="full-list">
      ${guide.files.map(f=>row(f.split("/").at(-1),f,button("Mở","full-guide",{small:true,value:f}))).join("")}
    </div></details>` : ""}`,
    `${guide.next !== null ? button("Trang kế","full-guide-next",{small:true}) : ""}
    ${state.project?.mode==="native"?button("Dùng skill với Agent","full-apply-guide",{glyph:"sparkle",kind:"secondary"}):""}`,"",true);
}

async function pipelineDialog(name) {
  const manifest = await api(`/full/pipelines/${encodeURIComponent(name)}`);
  showDialog(name, `<p class="hint">${escape(manifest.description)}</p><div class="full-list">
    ${manifest.stages.map(stage=>row(stage.name,(stage.tools_available || []).join(" · "),
      (stage.human_approval_default?statusChip("awaiting_human"):"") +
      (stage.guide?button("Skill","full-guide",{small:true,value:stage.guide}):""))).join("")}</div>`,
    button("Mở manifest","full-guide",{value:manifest.source})+button("Tạo dự án","full-new",{kind:"primary",value:name}),"",true);
}

function createProduction(name) {
  showDialog(`Tạo dự án · ${name}`, `
    <input type="hidden" name="pipeline" value="${escape(name)}">
    ${input("Tên dự án","title","","required maxlength=140")}
    ${textarea("Brief sản xuất","brief","","maxlength=25000 rows=5 placeholder='Mục tiêu, chất liệu nguồn và bản giao mong muốn'")}`,
    cancelButton()+submitButton("Tạo dự án"),"full:new");
}

function sampleFor(spec, key) {
  if (spec.default !== undefined) return spec.default;
  if (spec.enum?.length) return spec.enum[0];
  if (spec.type === "array") return [];
  if (spec.type === "object") return {};
  if (spec.type === "boolean") return false;
  if (["integer","number"].includes(spec.type)) return spec.minimum ?? 0;
  return key === "output_path" ? "renders/" : "";
}
async function toolDialog(name) {
  const info = await api(`/full/tools/${encodeURIComponent(name)}`);
  const schema = info.input_schema || {};
  const properties = schema.properties || {};
  const required = schema.required || [];
  const examples = Object.fromEntries(required.map(key=>[key,sampleFor(properties[key]||{},key)]));
  const links = (info.skill_paths || []).map(path=>button(path.split("/").at(-2),"full-guide",{kind:"ghost",small:true,value:path})).join("");
  const parameters = Object.entries(properties).map(([key,s])=>row(key,
    [required.includes(key)?"Bắt buộc":s.type,(s.enum||[]).join(" / "),s.description].filter(Boolean).join(" · "),"")).join("");
  const disabled = working() || !state.project || info.status === "unavailable";
  const form = !disabled ? `
    <input type="hidden" name="tool" value="${escape(name)}">
    ${textarea("Tham số JSON","inputs",JSON.stringify(examples,null,2),"rows=8 spellcheck=false maxlength=240000 required")}
    <p class="hint">Dùng đường dẫn tương đối trong dự án, ví dụ assets/video/clip.mp4 hoặc renders/ban-thu.mp4.</p>` : "";
  const files = state.project ? [...state.project.shots.flatMap(s=>s.takes.map(t=>t.path)),
    ...state.project.library.map(a=>a.path), ...state.project.exports.map(a=>a.path)].filter(Boolean) : [];
  showDialog(name, `<div class="connection">${statusChip(info.status)}<strong>${escape(info.provider)}</strong>
    <span class="hint">${escape(info.capability)} · ${escape(info.runtime)}</span></div>
    ${info.install_instructions ? `<details ${info.status === "unavailable"?"open":""}><summary>Điều kiện và cách thiết lập</summary>
      <pre class="full-code path">${escape(info.install_instructions)}</pre></details>` : ""}
    ${links ? `<div class="actions">${links}</div>` : ""}
    ${parameters ? `<details><summary>Tham số của công cụ</summary><div class="full-list">${parameters}</div></details>` : ""}
    ${files.length && form ? `<details><summary>Đường dẫn trong dự án</summary><pre class="full-code path">${escape([...new Set(files)].join("\n"))}</pre></details>` : ""}
    ${!state.project ? '<p class="hint">Tạo hoặc mở dự án để đưa kết quả vào thư mục sản xuất.</p>' : ""}
    ${form}`,
    disabled ? button("Đóng","close") : cancelButton()+submitButton("Chuẩn bị chạy"), disabled ? "" : "full:tool",true);
}

function costText(receipt) {
  if (receipt.estimatedUsd === null || receipt.estimatedUsd === undefined) return "Cần xem giá nhà cung cấp";
  return receipt.estimatedUsd > 0 ? `Dự toán $${Number(receipt.estimatedUsd).toFixed(4)}` :
    receipt.external ? "Dự toán theo hợp đồng công cụ $0" : "Chạy trên máy";
}
async function receiptDialog(id) {
  const item = await api(endpoint(`/full/runs/${encodeURIComponent(id)}`));
  fullState.result = item;
  const pending = item.status === "prepared";
  const files = item.files || [];
  return showDialog(item.name, `
    <div class="connection">${statusChip(item.status)}<strong>${escape(item.provider)}</strong>
      <span class="hint">${escape(costText(item))}</span></div>
    ${item.quoteNote ? `<p class="hint">${escape(item.quoteNote)}</p>` : ""}
    ${item.error ? `<p class="error-text">${escape(item.error)}</p>` : ""}
    ${files.length ? `<div class="full-list">${files.map(path=>{
      const suffix = "."+path.split(".").at(-1).toLowerCase();
      const importable = Object.values(roles).some(([,types])=>types.split(",").includes(suffix));
      const canPreview = [".mp4",".webm",".mov",".jpg",".jpeg",".png",".webp",".gif",".wav",".mp3",".m4a",".ogg"].includes(suffix);
      return row(path.split("/").at(-1),path,
        (canPreview ? button("Xem","full-preview",{small:true,value:path}):"") +
        (importable ? button("Dùng trong dự án","full-use-file",{small:true,kind:"secondary",disabled:working(),value:path}):"")+
        `<a class="btn ghost small" href="${urlMedia(state.project.id,path)}" download>Tải</a>`);
    }).join("")}</div>` : ""}
    <details><summary>Tham số đã lưu</summary><pre class="full-code">${escape(JSON.stringify(item.inputs,null,2))}</pre></details>
    ${item.result ? `<details><summary>Kết quả công cụ</summary><pre class="full-code">${escape(JSON.stringify(item.result,null,2))}</pre></details>` : ""}
    ${pending && item.external ? '<p class="hint">Lượt này có thể dùng dịch vụ bên ngoài. Kiểm tra nhà cung cấp và dự toán trước khi gửi.</p>' : ""}`,
    `${cancelButton()}${pending?button(item.external?"Xác nhận & chạy":"Chạy công cụ","full-run-start",{kind:"primary",disabled:working(),value:id}):""}
    ${item.canRecover?button("Lấy kết quả Vertex","full-run-recover",{kind:"secondary",disabled:working(),value:id}):""}`,"",true);
}

async function providerDialog(key) {
  const field = fullState.providers?.find(f=>f.key===key);
  showDialog(key,`<p class="hint">${escape(field?.hint || "")}</p>
    <input type="hidden" name="key" value="${escape(key)}">
    ${input("Giá trị trên máy","value","","maxlength=12000 autocomplete=new-password","password")}
    <p class="hint">Lưu giá trị mới để cập nhật. Để trống và lưu để gỡ cấu hình của ứng dụng cho biến này.</p>`,
    cancelButton()+submitButton("Lưu"),"full:provider");
}
function previewFullFile(path) {
  const url = urlMedia(state.project.id,path);
  const name = path.split("/").at(-1);
  const suffix = name.split(".").at(-1).toLowerCase();
  let media;
  if (["jpg","jpeg","png","webp","gif"].includes(suffix)) media = `<img class="modal-image" alt="${escape(name)}" src="${url}">`;
  else if (["wav","aac","flac","mp3","m4a","ogg"].includes(suffix)) media = `<audio controls src="${url}"></audio>`;
  else media = `<video controls preload="metadata" style="width:100%;max-height:70vh" src="${url}"></video>`;
  showDialog(name,media,"","",true);
}
function importFullFile(path) {
  const suffix = "."+path.split(".").at(-1).toLowerCase();
  const choices = Object.entries(roles).filter(([, [,types]])=>types.split(",").includes(suffix)).map(([key,[label]])=>[key,label]);
  const shots = state.project.shots.map(s=>[s.id,`${s.id} · ${s.title}`]);
  showDialog("Dùng kết quả trong dự án",`
    <input type="hidden" name="path" value="${escape(path)}">
    <input type="hidden" name="receipt" value="${escape(fullState.result.id)}">
    ${select("Cách nhập","role",choices,choices[0]?.[0])}
    ${shots.length && choices.some(([key])=>key==="take") ? select("Góc quay đích nếu nhập take","shot",[["","Chọn góc"],...shots],"") : ""}`,
    cancelButton()+submitButton("Nhập kết quả"),"full:import");
}
async function gateDialog(stage) {
  const stages = fullState.native?.stages || [];
  const entry = stages.find(s=>s.name===stage);
  let options = "";
  if (stage === "proposal") {
    const readiness = fullState.preflight || (fullState.preflight = await api("/full/preflight"));
    options = select("Ý tưởng","concept",(entry?.concepts || []).map(x=>[x.id,x.title]),"") +
      select("Bộ dựng","runtime",Object.entries(readiness.engines).filter(([,valid])=>valid).map(([name])=>[name,name]),"");
  }
  showDialog(`Duyệt bước ${stage}`,`
    <input type="hidden" name="stage" value="${escape(stage)}">
    <p class="hint">Xem nội dung đã lưu trong Backlot trước khi duyệt bước này.</p>
    ${options}
    <a class="quote-source" href="/p/${state.project.id}" target="_blank" rel="noopener">Xem Backlot</a>`,
    cancelButton()+submitButton("Duyệt"),"full:gate");
}
async function runFullForm(kind,picked) {
  if (kind === "claude-key") {
    const result = await api("/agents/claude/key",{method:"PUT",payload:{key:picked.key}});
    closeDialog();
    await refreshAgents("claude");
    toast(`Claude đã kết nối · ${result.model}`);
  } else if (kind === "openai-key") {
    const result = await api("/agents/openai/key",{method:"PUT",payload:{key:picked.key,model:picked.model || null}});
    closeDialog();
    await refreshAgents("openai");
    toast(`OpenAI đã kết nối · ${result.model}`);
  } else if (kind === "new") {
    const stateNew = await api("/full/productions",{method:"POST",payload:picked});
    fullState.prompt = null;
    closeDialog();
    await refreshProjects();
    await openProject(stateNew.id);
  } else if (kind === "tool") {
    let inputs;
    try { inputs = JSON.parse(picked.inputs); }
    catch { throw new Error("Tham số cần là một đối tượng JSON hợp lệ."); }
    const r = await api(endpoint("/full/runs"),{method:"POST",payload:{name:picked.tool,inputs}});
    if (r.external) await receiptDialog(r.id);
    else await launchFullRun(r.id);
  } else if (kind === "provider") {
    await api("/full/providers",{method:"PUT",payload:picked});
    fullState.providers = (await api("/full/providers")).fields;
    fullState.preflight = null;
    closeDialog();
    toast("Đã lưu cấu hình công cụ");
  } else if (kind === "import") {
    await mutate(`/full/runs/${picked.receipt}/import`,{path:picked.path,role:picked.role,shot:picked.shot || null},"POST",true);
    closeDialog();
    toast("Đã nhập kết quả vào dự án");
  } else if (kind === "gate") {
    fullState.native = await api(endpoint("/full/gate"),{method:"POST",payload:{
      stage:picked.stage,concept:picked.concept || null,runtime:picked.runtime || null,
    }});
    closeDialog();
    toast(`Đã duyệt bước ${picked.stage}`);
  }
}
async function launchFullRun(id, recover = false) {
  state.panel = "full-runs";
  await startJob(`/full/runs/${id}/start${recover?"?recover=true":""}`);
  await loadNativeProject();
}

Object.assign(actions, {
  "full": () => openFull(),
  "full-tab": openFull,
  "full-more": () => { fullState.limit += 32; selector("#full-results").innerHTML=fullRows(); },
  "full-preflight": async () => {
    fullState.preflight = null;
    render();
    fullState.preflight = await api("/full/preflight?refresh=true");
    render();
  },
  "full-guide": guideDialog,
  "full-guide-next": () => guideDialog(fullState.guide.path,fullState.guide.next),
  "full-apply-guide": async () => {
    fullState.prompt = `Hãy áp dụng skill ${fullState.guide.path} cho dự án này.\n\n`;
    closeDialog();
    state.panel = "production";
    await loadNativeProject();
    selector("#native-chat textarea")?.focus();
  },
  "full-pipeline": pipelineDialog,
  "full-new": createProduction,
  "full-provider": providerDialog,
  "full-tool": toolDialog,
  "full-runs": async () => {
    state.panel="full-runs";
    render();
    await loadNativeProject();
  },
  "full-receipt": receiptDialog,
  "full-run-start": launchFullRun,
  "full-run-recover": id => launchFullRun(id,true),
  "agent-key": () => showDialog("API key Anthropic",
    `${input("API key","key","","required maxlength=512 autocomplete=new-password","password")}
    <p class="hint">Xưởng Dựng kiểm tra key và lưu trên máy. Mỗi lượt chat chỉ dùng Agent bạn chọn.</p>`,
    cancelButton()+submitButton("Kiểm tra và lưu"),"full:claude-key"),
  "openai-key": () => showDialog("API key OpenAI",
    `${input("API key","key","","required maxlength=512 autocomplete=new-password","password")}
    ${input("Model (để trống để tự chọn)","model","","maxlength=80 placeholder='gpt-5.1'")}
    <p class="hint">Xưởng Dựng kiểm tra key và lưu trên máy chủ. Dùng cho Agent ChatGPT và khi chọn OpenAI cho storyboard, phụ đề.</p>`,
    cancelButton()+submitButton("Kiểm tra và lưu"),"full:openai-key"),
  "agent-check": async agent => {
    let result;
    if (agent==="gemini") {
      const model = selectedGeminiModel();
      result = await api(`/agents/gemini/check${model ? `?model=${encodeURIComponent(model)}` : ""}`,{method:"POST"});
    } else {
      result = await api(`/agents/${agent}/check`,{method:"POST"});
    }
    toast(`Đã kiểm tra ${result.model}`);
    await refreshAgents(agent);
  },
  "full-preview": previewFullFile,
  "full-use-file": importFullFile,
  "full-gate": gateDialog,
});
