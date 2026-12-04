"use strict";

const icons = {
  film: '<rect x="3" y="4" width="18" height="16" rx="2"/><path d="M7 4v16M17 4v16M3 9h4m-4 6h4m10-6h4m-4 6h4"/>',
  clapper: '<path d="M3 11h18v8a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2Zm0 0L2 6l17-4 1 5Zm6-7 3 5m3-7 3 5"/><path d="M8 16h8"/>',
  grid: '<rect x="3" y="3" width="7" height="7" rx="1"/><rect x="14" y="3" width="7" height="7" rx="1"/><rect x="3" y="14" width="7" height="7" rx="1"/><rect x="14" y="14" width="7" height="7" rx="1"/>',
  library: '<rect x="4" y="7" width="16" height="13" rx="2"/><path d="M8 3h8m-8 10 3 3 4-5 3 4"/><circle cx="8.5" cy="11.5" r=".7"/>',
  plus: '<path d="M12 5v14M5 12h14"/>',
  settings: '<path d="M12 8v8M4 8h16M4 16h16"/><circle cx="8" cy="8" r="2" fill="currentColor"/><circle cx="16" cy="16" r="2" fill="currentColor"/>',
  upload: '<path d="M12 16V4m-5 5 5-5 5 5M4 16v4h16v-4"/>',
  download: '<path d="M12 4v12m-5-5 5 5 5-5M4 16v4h16v-4"/>',
  arrow: '<path d="M6 18 18 6M8 6h10v10"/>',
  play: '<path d="M8 5v14l11-7Z"/>',
  pause: '<path d="M9 5v14m6-14v14"/>',
  volume: '<path d="M4 9h3l5-4v14l-5-4H4Zm12 1c1.3 1 1.3 3 0 4m2.5-6c3 2.2 3 5.8 0 8"/>',
  mute: '<path d="M4 9h3l5-4v14l-5-4H4Zm12 1 4 4m0-4-4 4"/>',
  expand: '<path d="M8 4H4v4m12-4h4v4M4 16v4h4m12-4v4h-4"/>',
  edit: '<path d="m4 16-1 5 5-1L20 8l-4-4Zm10-10 4 4"/>',
  dots: '<circle cx="5" cy="12" r="1"/><circle cx="12" cy="12" r="1"/><circle cx="19" cy="12" r="1"/>',
  check: '<path d="m5 12 4 4L19 6"/>',
  close: '<path d="M6 6l12 12M18 6 6 18"/>',
  sparkle: '<path d="m12 3 2.6 6.4L21 12l-6.4 2.6L12 21l-2.6-6.4L3 12l6.4-2.6Z"/>',
  folder: '<path d="M3 6h7l2 3h9v10H3Z"/>',
  text: '<path d="M6 3h9l4 4v14H6Zm8 0v5h5M9 12h7m-7 4h7"/>',
  code: '<path d="m8 6-6 6 6 6m8-12 6 6-6 6m-2-15-4 18"/>',
};
const escape = value => String(value ?? "").replace(/[&<>"']/g, ch => ({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;"}[ch]));
const icon = name => `<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.65" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">${icons[name] || ""}</svg>`;
const selector = (query, root = document) => root.querySelector(query);
const modal = selector("#modal");
const main = selector("#main");
const sidebar = selector("#sidebar");
const state = {
  projects: [], project: null, connection: null,
  panel: "storyboard", shot: null, scene: "all", viewer: "film", take: null, release: null,
  busy: false, ready: false, muted: false, load: 0, poll: 0, tray: 0, brandOpen: null, boxes: {},
};
const roles = {
  character: ["Character sheet", ".jpg,.jpeg,.png,.webp"], location: ["Bối cảnh", ".jpg,.jpeg,.png,.webp"],
  prop: ["Đạo cụ", ".jpg,.jpeg,.png,.webp"], frame: ["Ảnh khung hình", ".jpg,.jpeg,.png,.webp"],
  reference: ["Ảnh tham chiếu", ".jpg,.jpeg,.png,.webp"], logo: ["Logo thương hiệu", ".png,.jpg,.jpeg,.webp"],
  script: ["Kịch bản", ".docx,.txt"],
  music: ["Nhạc nền", ".mp3,.wav,.m4a,.aac,.ogg,.flac"],
  voice: ["Lời thoại / lời dẫn", ".mp3,.wav,.m4a,.aac,.ogg,.flac"],
  sfx: ["Hiệu ứng / tiếng động", ".mp3,.wav,.m4a,.aac,.ogg,.flac"],
  audio: ["Âm thanh nguồn", ".mp3,.wav,.m4a,.aac,.ogg,.flac"], subtitle: ["Phụ đề", ".srt"],
  footage: ["Video thành góc mới", ".mp4,.mov,.mkv,.webm,.m4v"], take: ["Video thành take mới", ".mp4,.mov,.mkv,.webm,.m4v"],
};
const models = {
  "gemini-omni-1.2-flash": "Gemini Omni 1.2 Flash",
  "veo-3.1-fast-generate-001": "Veo 3.1 Fast",
  "veo-3.1-generate-001": "Veo 3.1",
  "gemini-nano-banana-2.1": "Nano Banana 2.1",
};
const textFields = {
  picture:"Ý đồ khung hình", opening:"Bố cục, ánh sáng và điểm mở", action:"Chuyển động và điểm kết",
  camera:"Máy quay", sound:"Âm thanh", dialogue:"Lời thoại nguyên văn", continuity:"Chi tiết cần giữ nhất quán",
  avoid:"Ràng buộc hình ảnh", risk:"Lỗi dễ xảy ra", check:"Tiêu chí duyệt",
};
const transitions = {
  cut:"Cắt thẳng", dissolve:"Hòa tan", black:"Qua màn đen", white:"Lóe trắng",
  slideleft:"Trượt sang trái", slideright:"Trượt sang phải", slideup:"Trượt lên", slidedown:"Trượt xuống",
  wipeleft:"Quét sang trái", wiperight:"Quét sang phải", zoom:"Zoom vào",
  circleopen:"Mở tròn", circleclose:"Khép tròn", radial:"Quét kim đồng hồ",
  blur:"Nhòe ngang", pixel:"Vỡ điểm ảnh",
};
const trackRoles = {speech:"Lời thoại / lời dẫn", music:"Nhạc nền", sfx:"Hiệu ứng / tiếng động"};
const subtitleLanguages = {vi:"Tiếng Việt", en:"Tiếng Anh", ja:"Tiếng Nhật"};
const gainDefaults = {speech:100, music:18, sfx:65};
const corners = {"top-right":"Trên, bên phải", "top-left":"Trên, bên trái", "bottom-right":"Dưới, bên phải", "bottom-left":"Dưới, bên trái"};
const noMusicAnswer = "Không cần nhạc nền";

function urlMedia(id, path) {
  if (!path) return "";
  return `/media/${encodeURIComponent(id)}/${path.split("/").map(encodeURIComponent).join("/")}`;
}
function projectUrl(projectId) { return `/workshop/p/${encodeURIComponent(projectId)}`; }
function endpoint(suffix) { return `/projects/${encodeURIComponent(state.project.id)}${suffix}`; }
function fmtTime(seconds, precision = false) {
  const length = Math.max(0, Number(seconds) || 0);
  const hours = Math.floor(length / 3600);
  const minutes = Math.floor(length / 60) % 60;
  const remainder = Math.floor(length) % 60;
  const two = n => String(n).padStart(2, "0");
  return (hours > 0 ? `${two(hours)}:` : "") + `${two(minutes)}:${two(remainder)}` +
    (precision ? `.${two(Math.round(length * 24) % 24)}` : "");
}
function fmtShort(seconds) {
  return new Intl.NumberFormat("vi-VN", {maximumFractionDigits: 1}).format(seconds) + "s";
}
function chosen(shot) { return shot?.takes.find(take => take.id === shot.selected); }
function duration(shot) { return shot.trim ? shot.trim[1] - shot.trim[0] : (chosen(shot)?.seconds ?? shot.seconds); }
function audioMix() { return state.project.audioMix || {sourceVolume:100,duckMusic:true,normalize:false,tracks:[]}; }
function selectShot() {
  const shots = state.project?.shots || [];
  return shots.find(s => s.id === state.shot) || shots.find(s => !s.omitted) || shots[0];
}
function imageRef(id) { return state.project.library.find(a => a.id === id && a.kind === "image"); }
// Thương hiệu của phim khách: tệp logo, vị trí logo đang áp dụng và nhạc nền.
function brandStatus(p) {
  const b = p.branding || {};
  const profile = p.brand || {};
  const sounds = new Set(p.library.filter(a => a.kind === "audio").map(a => a.id));
  return {
    b, profile, customer: Boolean(p.brand), logo: p.library.filter(a => a.role === "logo").at(-1),
    wantsLogo: Boolean(b.watermark || b.endCard),
    noMusic: profile.music === noMusicAnswer || /^no music/i.test(p.musicBrief || ""),
    hasMusic: (p.audioMix?.tracks || []).some(t => t.role === "music" && t.volume > 0 && sounds.has(t.asset)),
  };
}
// Yêu cầu của khách đối chiếu với storyboard: mỗi mục nằm ở góc quay nào. Góc đã bỏ khỏi bản dựng không được tính.
function coverageStatus(p) {
  const live = new Set(p.shots.filter(s => !s.omitted).map(s => s.id));
  const items = (p.coverage || []).map(item => ({...item, shots: (item.shots || []).filter(id => live.has(id))}));
  const planned = live.size > 0;
  return {items, planned, missing: planned ? items.filter(item => !item.shots.length) : []};
}
function logoPlacement(b) {
  return [b.watermark ? `góc màn hình (${(corners[b.corner] || corners["top-right"]).toLowerCase()})` : "", b.endCard ? `màn hình kết ${fmtShort(b.endCardSeconds)}` : ""]
    .filter(Boolean).join(" và ");
}
function working() { return state.busy || state.project?.job?.state === "running"; }

async function api(path, options = {}) {
  const {method = "GET", payload} = options;
  const headers = new Headers({});
  if (method !== "GET") headers.set("X-Workshop", "1");
  if (payload && !(payload instanceof FormData)) headers.set("Content-Type", "application/json");
  let response;
  try {
    response = await fetch(`/workshop/api${path}`, {
      method, headers, body: payload instanceof FormData ? payload : (payload ? JSON.stringify(payload) : undefined),
      cache: "no-store",
    });
  } catch {
    throw new Error("Không kết nối được máy chủ Xưởng Dựng. Kiểm tra mạng hoặc đường hầm SSH.");
  }
  if (response.status === 401) {
    location.href = "/workshop/login?next=" + encodeURIComponent(location.pathname + location.search);
    throw new Error("Cần đăng nhập Xưởng Dựng.");
  }
  const data = await response.json().catch(() => ({}));
  if (!response.ok) {
    const detail = typeof data.detail === "string" ? data.detail : Array.isArray(data.detail) ?
      "Thông tin chưa hợp lệ. Hãy kiểm tra " + data.detail.map(d => d.loc.at(-1)).join(", ") + "." :
      `Xưởng Dựng trả lỗi HTTP ${response.status}.`;
    throw new Error(detail);
  }
  return data;
}

function button(text, action, opts = {}) {
  const {glyph, kind = "", small, disabled, value} = opts;
  return `<button type="button" class="btn ${kind} ${small ? "small" : ""}" data-action="${action}"${value !== undefined ? ` data-value="${escape(value)}"` : ""}${disabled ? " disabled" : ""}>${glyph ? icon(glyph) : ""}${escape(text)}</button>`;
}
function mini(glyph, label, action, small = false, disabled = false) {
  return `<button type="button" class="icon-btn ${small ? "small" : ""}" data-action="${action}" title="${escape(label)}" aria-label="${escape(label)}"${disabled ? " disabled" : ""}>${icon(glyph)}</button>`;
}
function toast(message, error = false) {
  const notice = document.createElement("div");
  notice.className = "toast" + (error ? " error" : "");
  notice.textContent = message;
  selector("#toasts").append(notice);
  window.setTimeout(() => notice.remove(), error ? 8500 : 3700);
}

function topbar() {
  const current = state.project?.title;
  selector("#topbar").innerHTML = `<div class="top-left">
      <a class="brand" href="/workshop" aria-label="B PRODUCTIONS, Xưởng dựng phim"><img class="brand-logo" src="/workshop/static/brand/logo-chu-den-nho.webp" width="240" height="162" alt="B PRODUCTIONS"><span class="brand-product">Xưởng dựng phim</span></a>
      <div class="crumbs"><span>Dự án</span>${current ? `<span>/</span><span class="current">${escape(current)}</span>` : ""}</div>
    </div>
    <div class="top-right"><span class="local-indicator"><span class="live-dot${state.connection?.media === false ? " dim" : ""}"></span>Máy chủ</span>
    <a class="local-indicator" href="/workshop/logout" title="Đăng xuất">Đăng xuất</a>
    <span class="top-divider"></span>${mini("settings", "Kết nối và cài đặt", "settings")}</div>`;
}

function sidebarView() {
  const navigation = [
    ["production", "Agent sản xuất", "sparkle", null],
    ["storyboard", "Storyboard", "film", state.project?.shots.length],
    ["library", "Thư viện", "library", state.project?.library.length],
    ["audio", "Âm thanh", "volume", state.project?.library.filter(a => a.kind === "audio").length],
    ["exports", "Bản xuất", "download", state.project?.exports.length],
  ];
  sidebar.innerHTML = `<section class="side-section">
      <div class="side-title">Dự án ${mini("plus", "Tạo dự án", "new-project", true)}</div>
      <div class="side-list">${state.projects.map(p => `<a class="project-link ${p.id === state.project?.id ? "active" : ""}"
          href="${projectUrl(p.id)}" data-action="open-project" data-value="${p.id}" title="${escape(p.title)}"
          ${p.id === state.project?.id ? 'aria-current="page"' : ""}>
        ${p.poster ? `<img src="${urlMedia(p.id,p.poster)}" alt="">` : `<span class="project-tile">${icon("film")}</span>`}
        <div><strong>${escape(p.title)}</strong><small>${p.demo ? "Bản dựng Ariyana" : p.shotCount ? `${p.shotCount} góc quay` : "Dự án mới"}</small></div>
      </a>`).join("")}</div>
    </section>${state.project ? `<nav class="side-nav" aria-label="Sản xuất">
      <div class="side-title">Sản xuất</div>
      ${navigation.map(([key,label,glyph,count]) => `<button class="nav-btn ${key === state.panel ? "active" : ""}" type="button"
       data-action="panel" data-value="${key}" ${key === state.panel ? 'aria-current="page"' : ""}>${icon(glyph)}${label}<span class="nav-count">${count || "0"}</span></button>`).join("")}
    </nav>` : ""}
    <nav class="side-nav full-navigation" aria-label="OpenMontage">
      <div class="side-title">OpenMontage</div>
      <button type="button" class="nav-btn ${state.panel === "full" ? "active" : ""}" data-action="full">${icon("grid")} Pipeline &amp; Skills</button>
      ${state.project ? `<button type="button" class="nav-btn ${state.panel === "full-runs" ? "active" : ""}" data-action="full-runs">${icon("code")} Lượt công cụ</button>` : ""}
    </nav>
    <div class="side-bottom">
      ${state.project ? `<a class="nav-btn" target="_blank" rel="noopener" href="/p/${state.project.id}">${icon("arrow")} Mở Backlot</a>` : ""}
      <button class="nav-btn" type="button" data-action="about">${icon("code")} Mã nguồn và giấy phép</button>
    </div>`;
}

function jobView(p) {
  const j = p.job;
  if (j?.state === "running") return `<div class="notice"><div class="notice-line"><strong>${escape(j.detail)}</strong><span class="spinner" aria-label="Đang chạy"></span></div><progress class="job-progress" value="${j.done}" max="${j.total}">${j.done} / ${j.total}</progress></div>`;
  if (j?.error || j?.state === "interrupted") return `<div class="notice error"><strong>${escape(j.detail)}</strong><p>${escape(j.error || "Hãy mở góc quay để lấy kết quả theo mã Vertex đã lưu.")}</p></div>`;
  if (p.recoveries.length) return `<div class="notice warning"><strong>Có lượt Vertex chờ lấy kết quả</strong><p>Chọn góc quay tương ứng trong storyboard.</p></div>`;
  return "";
}

function projectHead(p) {
  const active = p.shots.filter(s => !s.omitted);
  const nScenes = new Set(active.map(s => s.scene)).size;
  const time = p.timeline ? p.timeline.frames / p.timeline.fps : active.reduce((sum, shot) => sum + duration(shot), 0);
  const disabled = working();
  return `<header class="project-head"><div><h1>${escape(p.title)}</h1>
    <div class="project-meta">${p.demo ? '<span>Bản dựng Ariyana</span><i class="sep">·</i>' : ""}
      <span>${nScenes} cảnh</span><i class="sep">·</i><span>${active.length} góc quay</span><i class="sep">·</i>
      <span>${fmtTime(active.length ? time : p.duration)}</span><i class="sep">·</i><span>${escape(p.aspect)}</span>
    </div></div>
    <div class="actions">${button("Nhập tệp", "upload", {glyph:"upload",kind:"ghost",disabled})}
      ${button("Phụ đề tự động", "auto-captions", {glyph:"text",kind:"secondary",disabled})}
      ${button("Xuất phim", "export", {glyph:"download",kind:"primary",disabled:disabled || !active.some(chosen)})}
    </div></header>`;
}

function imageArt(path, title = "") {
  return path ? `<img src="${urlMedia(state.project.id, path)}" alt="${escape(title)}" loading="lazy">` : icon("film");
}

function playerView(p, shot) {
  const output = p.exports.find(e => e.id === state.release) || p.exports.at(-1);
  const take = shot?.takes.find(t => t.id === state.take) || chosen(shot) || shot?.takes.at(-1);
  const full = state.viewer === "film" && output;
  const item = full ? output : take;
  const still = !item && imageRef(shot?.first);
  const source = item && urlMedia(p.id, item.path);
  const outputTitle = full ? output.label : (shot ? `${shot.id} · ${shot.title}` : "");
  const aspect = item?.height && item?.width ? (item.height > item.width ? "9:16" : "16:9") : p.aspect;
  const quality = item?.height && item?.width ? `${Math.min(item.width, item.height)}p` : "720p";
  const lang = item?.subtitleLanguage || "vi";
  return `<section class="panel viewer" aria-label="Xem trước video">
    <header class="panel-head"><h2 class="viewer-title">${icon("film")} Màn hình xem trước</h2>
      <div class="segmented" aria-label="Nguồn xem">
        <button type="button" data-action="viewer" data-value="film" class="${full ? "active" : ""}" ${output ? "" : "disabled"}>Cả phim</button>
        <button type="button" data-action="viewer" data-value="shot" class="${full ? "" : "active"}">Góc quay</button>
      </div></header>
    <div class="screen" id="screen">
      ${source ? `<video id="player" preload="metadata" playsinline tabindex="0" aria-label="${escape(outputTitle)}"
        poster="${urlMedia(p.id,item.poster)}" src="${source}" ${state.muted ? "muted" : ""}>
        ${item.subtitle ? `<track kind="subtitles" srclang="${escape(lang)}" label="${escape(subtitleLanguages[lang] || "Phụ đề")}" src="${urlMedia(p.id,item.subtitle)}">` : ""}
      </video><button class="play-overlay" type="button" id="play-overlay" data-action="play" aria-label="Phát video">${icon("play")}</button>`
      : still ? `<img class="still" src="${urlMedia(p.id,still.path)}" alt="Ảnh khung đầu">`
      : `<div class="screen-empty">${icon("film")}<span>Chưa có ảnh hoặc take</span></div>`}
      ${outputTitle ? `<span id="screen-label" class="screen-label">${escape(outputTitle)}</span>` : ""}
    </div>
    <div class="transport">
      ${mini("play","Phát hoặc tạm dừng","play",true,!source)}
      <span class="time" id="clock">00:00 / ${fmtTime(item?.seconds)}</span>
      <input type="range" id="seek" aria-label="Vị trí phát" class="range" min="0" max="1000" value="0" ${source ? "" : "disabled"}>
      <span class="format">${escape(aspect)} · ${quality}</span>
      ${item?.subtitle ? mini("text", "Bật hoặc tắt phụ đề", "captions", true) : ""}
      ${mini(state.muted ? "mute" : "volume","Bật hoặc tắt tiếng","volume",true,!source)}
      ${mini("expand","Toàn màn hình","fullscreen",true,!source)}
    </div>
  </section>`;
}

function inspectorView(p, s) {
  if (!s) return "";
  const scene = p.scenes.find(c => c.id === s.scene);
  const media = [s.first, s.last, ...s.references].filter(Boolean);
  const refs = Array.from(new Set(media)).map(imageRef).filter(Boolean);
  const isSelected = Boolean(chosen(s));
  const status = s.omitted ? "Đã bỏ khỏi bản dựng" : isSelected ? "Đã chọn take" : s.takes.length ? "Chờ duyệt" : "Chưa có take";
  const job = p.recoveries.find(r => r.shot === s.id);
  const dis = working();
  const before = p.shots.filter(s => !s.omitted);
  const hasPredecessor = before.indexOf(s) > 0;
  const timing = p.timeline?.entries.find(e => e.id === s.id);
  const incoming = s.transition || {kind:"cut",seconds:0};
  const owed = s.omitted ? [] : (p.coverage || []).filter(item => (item.shots || []).includes(s.id));
  function menu(text, action, value = "") {
    return `<button type="button" data-action="${action}" data-value="${value}" ${dis ? "disabled" : ""}>${text}</button>`;
  }
  return `<aside class="panel inspector" aria-label="Chi tiết góc quay">
    <div class="inspector-heading"><span class="section-label">${escape(s.id)} <span class="sep">/</span> Cảnh ${escape(s.scene.split("-").at(-1))}</span>
      <span class="chip ${s.omitted ? "muted" : isSelected ? "" : "pending"}">${isSelected && !s.omitted ? icon("check").replace('viewBox','style="width:11px;height:11px" viewBox') : ""}${status}</span>
    </div>
    <h2>${escape(s.title)}</h2>
    <p class="inspector-copy">${escape(s.picture || scene?.title || "Góc quay trong storyboard")}</p>
    ${owed.length ? `<div class="inspector-block"><span class="section-label">Yêu cầu của khách ở góc này</span>
      <ul class="owed">${owed.map(item => `<li><span class="req-id">${escape(item.id)}</span><span>${escape(item.how || item.text)}</span></li>`).join("")}</ul></div>` : ""}
    <div class="inspector-block"><span class="section-label">Kiểm khi duyệt</span>
      <p>${escape(s.check || "Kiểm tra khung hình, chuyển động và tiếng ở điểm vào và ra.")}</p></div>
    ${s.dialogue ? `<div class="inspector-block"><span class="section-label">Lời thoại</span><p>${escape(s.dialogue)}</p></div>` : ""}
    ${hasPredecessor ? `<div class="inspector-block">
      <span class="section-label">Chuyển vào góc · ${fmtTime((timing?.start ?? 0) / 24, true)}</span>
      ${button(transitions[incoming.kind] + (incoming.seconds ? ` · ${fmtShort(incoming.seconds)}` : ""), "transition", {small:true,kind:"ghost",disabled:dis})}
    </div>` : ""}
    <div class="inspector-block"><span class="section-label">Tham chiếu</span>
      <div class="ref-strip">${refs.length ? refs.slice(0,4).map(r => `<button class="ref-mini" type="button" aria-label="${escape(r.name)}" title="${escape(r.name)}" data-action="asset-view" data-value="${r.id}">${imageArt(r.path)}</button>`).join("") : `<p>Chưa gán ảnh cho góc này.</p>`}</div></div>
    ${job && ["unknown","sending"].includes(job.state) ? '<div class="inspector-block"><p>Chưa xác định kết quả lượt gửi gần nhất. Kiểm tra Google Cloud hoặc nhập clip đã thu được.</p></div>' : ""}
    <div class="choices"><div class="inspector-separator"></div><div class="actions" style="padding-top:11px">
      ${button("Sửa góc", "edit-shot", {glyph:"edit", small:true, disabled:dis})}
      ${job && ["accepted","downloaded"].includes(job.state) ? button("Lấy kết quả","recover",{kind:"secondary",small:true,value:job.id,disabled:dis})
        : button("Các take", "takes", {glyph:"film", small:true, kind:"secondary"})}
      <details class="inspect-menu"><summary class="icon-btn small" aria-label="Thêm thao tác" title="Thêm thao tác">${icon("dots")}</summary>
        <div class="menu-drop">
          ${menu("Nhập take", "upload-take")}
          ${p.mode === "ai" || s.action ? menu("Tạo khung đầu", "quote", "frame") + menu("Tạo clip mới", "quote", "take") : ""}
          ${isSelected ? menu("Cắt đoạn đang dùng", "trim") : ""}
          ${isSelected ? menu("Tách góc tại một điểm", "split") : ""}
          ${chosen(s)?.audio ? menu("Mức tiếng gốc", "shot-audio") + menu("Tách tiếng take", "extract-audio") : ""}
          ${menu("Đẩy lên trước", "shot-action", "up")}${menu("Đẩy xuống sau", "shot-action", "down")}
          ${menu(s.omitted ? "Đưa lại vào bản dựng" : "Bỏ khỏi bản dựng", "shot-action", s.omitted ? "keep" : "omit")}
        </div>
      </details>
    </div></div>
  </aside>`;
}

function timeline(p, current) {
  const shots = p.shots.filter(s => state.scene === "all" || state.scene === s.scene);
  const active = p.shots.filter(s => !s.omitted).length;
  const filters = [["all","Tất cả"],...p.scenes.map(s => [s.id, `Cảnh ${Number(s.id.split("-").at(-1))}`])];
  return `<section class="panel timeline" aria-label="Dòng thời gian">
    <header class="section-head"><h2>Dòng thời gian <small>${active} góc quay</small></h2>
      <div class="actions"><div class="scene-filters" aria-label="Lọc theo cảnh">${filters.map(([value, label]) =>
        `<button type="button" class="${state.scene === value ? "active" : ""}" data-action="scene" data-value="${value}">${label}</button>`).join("")}</div>
        ${mini("plus","Thêm góc quay","add-shot",true,working())}</div>
    </header>
    <div class="filmstrip" id="filmstrip">${shots.map(s => {
      const take = chosen(s) || s.takes.at(-1);
      const image = take?.poster || imageRef(s.first)?.path;
      return `<button type="button" class="shot-card ${current?.id === s.id ? "active" : ""} ${s.omitted ? "omitted" : ""}"
       data-action="shot" data-value="${s.id}" title="${escape(s.title)}" aria-pressed="${current?.id === s.id}">
        <span class="shot-thumb">${image ? imageArt(image) : `<span class="card-placeholder">${icon("film")}</span>`}
          <span class="id-label">${escape(s.id)}</span><span class="length-label">${fmtShort(duration(s))}</span>
          ${!s.omitted && p.timeline?.entries.find(entry => entry.id === s.id)?.overlap ? `<span class="transition-mark" title="${escape(transitions[s.transition.kind])}">⇄</span>` : ""}
        </span><span class="shot-name">${escape(s.title)}</span>
      </button>`;
    }).join("") || '<p class="timeline-empty">Chưa có góc quay trong cảnh này.</p>'}</div>
  </section>`;
}

function catalog(p) {
  return `<section class="panel catalog"><header class="section-head"><h2>Thư viện dự án <small>${p.library.length} tệp</small></h2>
    ${button("Nhập tệp", "upload", {glyph:"upload",small:true,disabled:working()})}</header>
    ${p.library.length ? `<div class="grid">${p.library.map(a => `<article class="media-card">
      <button type="button" class="media-art${a.role === "logo" ? " logo-art" : ""}" data-action="asset-view" data-value="${a.id}" aria-label="Mở ${escape(a.name)}">
      ${a.kind === "image" ? imageArt(a.path) : icon("text")}</button>
      <div class="card-body"><strong title="${escape(a.name)}">${escape(a.name)}</strong><small>${escape(roles[a.role]?.[0])}</small></div>
    </article>`).join("")}</div>` : '<p class="timeline-empty">Bạn có thể nhập ảnh sản phẩm, logo, character sheet, bối cảnh, kịch bản, nhạc và phụ đề.</p>'}</section>`;
}

function brandNotice(p) {
  const s = brandStatus(p);
  if (!s.customer && !s.logo) return "";
  let notes = "";
  if (s.wantsLogo && !s.logo) {
    notes += `<div class="notice warning"><div class="notice-line">
      <div><strong>Chưa có tệp logo của khách</strong><p>${s.b.customerChoice ? `Khách chọn: ${escape(s.b.customerChoice)}. ` : ""}Bản xuất chưa có logo cho tới khi nhập tệp logo. Tệp PNG nền trong suốt là tốt nhất.</p></div>
      <div class="actions">${button("Nhập logo", "upload-logo", {glyph:"upload",kind:"secondary",small:true,disabled:working()})}</div>
    </div></div>`;
  }
  if (p.shots.length && !s.noMusic && !s.hasMusic) {
    const wish = s.profile.music && !s.profile.music.includes("tư vấn") ? `Khách chọn: ${escape(s.profile.music)}. ` : "";
    notes += `<div class="notice"><div class="notice-line">
      <div><strong>Phim chưa có nhạc nền</strong><p>${wish}Nhập một bản nhạc theo định hướng ở mục Âm thanh. Nhạc chạy liền suốt phim và nhỏ dần ở cuối.</p></div>
      <div class="actions">${button("Nhập nhạc", "upload-music", {glyph:"upload",small:true,disabled:working()})}</div>
    </div></div>`;
  }
  return notes;
}

function coverageBox(p) {
  const c = coverageStatus(p);
  if (!c.items.length) return "";
  const chip = !c.planned ? '<span class="chip pending">Chờ storyboard</span>'
    : c.missing.length ? `<span class="chip alert">${c.missing.length} mục chưa thể hiện</span>` : `<span class="chip ok">Đủ ${c.items.length} mục</span>`;
  return `<details class="panel brand-box coverage-box" data-box="coverage" ${(state.boxes.coverage ?? true) ? "open" : ""}>
    <summary>Yêu cầu của khách trong phim <span class="brand-status">${chip}</span></summary>
    <ul class="coverage-list">${c.items.map(item => `<li class="${c.planned && !item.shots.length ? "missing" : ""}">
      <span class="req-id">${escape(item.id)}</span>
      <div class="req-text"><span class="req-kind">${escape(item.label || "")}</span><strong>${escape(item.text)}</strong>
        ${item.how ? `<p>${escape(item.how)}</p>` : ""}
        ${item.post ? '<p class="hint">Chữ này do người dựng thêm sau khi xuất phim. Câu chữ nằm ở mục Chữ ghép và gợi ý khi đăng.</p>' : ""}</div>
      <div class="req-shots">${item.shots.length ? item.shots.map(id => `<button type="button" class="shot-link" data-action="shot" data-value="${escape(id)}" title="Mở góc ${escape(id)}">${escape(id)}</button>`).join("")
        : c.planned ? '<span class="chip alert">Chưa thể hiện</span>' : ""}</div>
    </li>`).join("")}</ul>
    <p class="hint">${c.planned ? "Storyboard báo mỗi yêu cầu nằm ở góc quay nào. Bấm mã góc để mở góc đó và kiểm lại trước khi duyệt."
      : "Khi lập storyboard, AI phải cho biết từng mục nằm ở góc quay nào. Mục chưa thể hiện sẽ được đánh dấu tại đây."}</p>
  </details>`;
}

function postingBox(p) {
  const pub = p.publishing;
  if (!pub) return "";
  const lines = (p.posting || "").split("\n").map(line => line.trim()).filter(Boolean);
  const rows = lines.map(line => {
    const cut = line.indexOf(":");
    return cut > 0 && cut <= 40 ? `<div class="wide"><dt>${escape(line.slice(0, cut))}</dt><dd>${escape(line.slice(cut + 1).trim())}</dd></div>`
      : `<div class="wide"><dd class="plain">${escape(line)}</dd></div>`;
  }).join("");
  const places = p.brand?.platforms ? `Khách đăng ở: ${escape(p.brand.platforms)}. ` : "";
  return `<details class="panel brand-box posting-box" data-box="posting" ${(state.boxes.posting ?? lines.length > 0) ? "open" : ""}>
    <summary>Chữ ghép và gợi ý khi đăng <span class="brand-status">${lines.length ? "" : '<span class="chip pending">Chờ storyboard</span>'}</span></summary>
    <p class="hint">${places}Phim này làm theo nguyên tắc của ${escape(pub.title)}.</p>
    ${lines.length ? `<dl class="brand-grid">${rows}</dl>
      <div class="actions">${button("Sao chép", "copy-posting", {small:true})}</div>`
      : `<p class="hint">${p.shots.length ? "Storyboard này chưa có phần chữ ghép và gợi ý khi đăng. Lập lại storyboard để có."
        : "Storyboard sẽ viết sẵn chữ cần ghép ở hậu kỳ, caption hoặc tiêu đề, từ khóa và ảnh bìa cho nơi đăng này."}</p>`}
    <div class="reminders"><strong>Nhắc khi đăng</strong><ul>${pub.reminders.map(text => `<li>${escape(text)}</li>`).join("")}</ul></div>
  </details>`;
}

function brandBox(p) {
  const s = brandStatus(p);
  if (!s.customer && !s.logo && !p.musicBrief) return "";
  const f = s.profile;
  const row = (label, value, wide = false) => value ? `<div class="${wide ? "wide" : ""}"><dt>${label}</dt><dd>${escape(value)}</dd></div>` : "";
  const list = (label, value) => value ? `<div class="wide"><dt>${label}</dt><ul>${value.split(" / ").map(item => `<li>${escape(item)}</li>`).join("")}</ul></div>` : "";
  const swatches = s.logo?.colours?.length ? `<span class="swatches" title="Màu đo từ tệp logo">${s.logo.colours.map(c =>
    /^#[0-9A-F]{6}$/i.test(c) ? `<i class="swatch" style="background:${c}"></i>` : "").join("")}</span>` : "";
  const reference = f.musicReference ? `<div><dt>Nhạc tham khảo của khách</dt><dd>${/^https?:\/\//i.test(f.musicReference)
    ? `<a class="quote-source" href="${escape(f.musicReference)}" target="_blank" rel="noopener noreferrer">${escape(f.musicReference)}</a>`
    : escape(f.musicReference)}</dd></div>` : "";
  const placement = s.wantsLogo ? `Ghép ở ${logoPlacement(s.b)}` : "Không đưa logo vào phim";
  const chips = (s.logo ? '<span class="chip ok">Đã có logo</span>' : s.wantsLogo ? '<span class="chip alert">Thiếu logo</span>' : '<span class="chip muted">Không dùng logo</span>')
    + (s.noMusic ? '<span class="chip muted">Không dùng nhạc</span>' : s.hasMusic ? '<span class="chip ok">Đã có nhạc</span>' : '<span class="chip pending">Chưa có nhạc</span>');
  return `<details class="panel brand-box" ${(state.brandOpen ?? s.customer) ? "open" : ""}>
    <summary>Thương hiệu, chất lượng sản phẩm và nhạc <span class="brand-status">${chips}</span></summary>
    <dl class="brand-grid">
      ${row("Sản phẩm, dịch vụ hoặc chủ đề", f.product)}${row("Tên thương hiệu ghi trong phim", f.brandName)}
      ${list("Điểm mạnh cần thể hiện, mỗi ý một góc quay", f.strengths)}
      ${row("Điều chứng minh chất lượng", f.proof, !f.proofDetail)}${row("Chi tiết chứng minh", f.proofDetail, !f.proof)}
      ${row("Điểm nhấn", f.highlights, !f.callToAction)}${row("Kêu gọi hành động", f.callToAction, !f.highlights)}
      <div><dt>Logo trong phim</dt><dd>${escape(placement)}${s.b.customerChoice ? `<br><span class="hint">Khách chọn: ${escape(s.b.customerChoice)}</span>` : ""}</dd></div>
      <div><dt>Tệp logo</dt><dd>${s.logo ? escape(s.logo.name) + swatches : "Chưa có"}</dd></div>
      ${row("Slogan hoặc câu chốt", f.slogan, !f.colours)}${row("Màu thương hiệu", f.colours, !f.slogan)}
      ${row("Nhạc khách chọn", f.music, !f.musicReference)}${reference}
      ${p.musicBrief ? `<div class="wide"><dt>Định hướng nhạc nền từ storyboard</dt><dd class="plain">${escape(p.musicBrief)}</dd></div>` : ""}
    </dl>
    <p class="hint">AI không vẽ logo và chữ. Tệp logo của khách được ghép vào phim ở bước Xuất phim, nên logo luôn đúng nét và đúng màu.</p>
    <div class="actions">${button(s.logo ? "Đổi logo" : "Nhập logo", "upload-logo", {glyph:"upload",small:true,disabled:working()})}
      ${s.noMusic ? "" : button("Nhập nhạc", "upload-music", {glyph:"upload",small:true,disabled:working()})}</div>
  </details>`;
}

function musicDirection(p) {
  const s = brandStatus(p);
  if (!p.musicBrief && !s.profile.music) return "";
  return `<section class="panel catalog music-brief">
    <header class="section-head"><h2>Định hướng nhạc nền</h2>
      ${s.noMusic ? '<span class="chip muted">Khách không dùng nhạc nền</span>' : button("Nhập nhạc", "upload-music", {glyph:"upload",small:true,disabled:working()})}</header>
    <dl class="brand-grid">
      ${s.profile.music ? `<div><dt>Khách chọn</dt><dd>${escape(s.profile.music)}</dd></div>` : ""}
      ${s.profile.musicReference ? `<div><dt>Nhạc tham khảo của khách</dt><dd>${escape(s.profile.musicReference)}</dd></div>` : ""}
      ${p.musicBrief ? `<div class="wide"><dt>Định hướng từ storyboard</dt><dd class="plain">${escape(p.musicBrief)}</dd></div>` : ""}
    </dl>
    ${s.noMusic ? "" : '<p class="hint">Dùng một bản nhạc chạy liền suốt phim. Các clip AI được yêu cầu không tự chèn nhạc, nên nhạc không đứt ở chỗ cắt cảnh. Khi phim có màn hình kết, nhạc chạy tiếp dưới logo rồi nhỏ dần.</p>'}
  </section>`;
}

function audioView(p) {
  const mix = audioMix();
  const files = p.library.filter(a => a.kind === "audio");
  return `${musicDirection(p)}<section class="panel catalog">
    <header class="section-head"><h2>Phối âm thanh</h2><div class="actions">
      ${button("Thiết lập phối", "mix-settings", {glyph:"settings",small:true,disabled:working()})}
      ${button("Thêm lớp", "new-track", {glyph:"plus",small:true,kind:"secondary",disabled:working() || !files.length})}
    </div></header>
    <div class="mix-summary"><span>Tiếng clip <strong>${mix.sourceVolume}%</strong></span>
      <span>Hạ nhạc khi có thoại <strong>${mix.duckMusic ? "Bật" : "Tắt"}</strong></span>
      <span>Chuẩn hóa <strong>${mix.normalize ? "−16 LUFS" : "Tắt"}</strong></span></div>
    ${mix.tracks.length ? `<div class="track-stack">${mix.tracks.map(track => {
      const asset = files.find(a => a.id === track.asset);
      if (!asset) return "";
      return `<article class="track-row"><div><strong>${escape(asset.name)}</strong>
        <p>${escape(trackRoles[track.role])} · ${fmtTime(track.at,true)} · ${track.volume}%${track.loop ? " · Lặp" : ""}</p></div>
        ${button("Sửa lớp", "edit-track", {glyph:"edit", small:true,value:track.id,disabled:working()})}</article>`;
    }).join("")}</div>` : '<p class="timeline-empty">Bản dựng đang dùng tiếng từ các clip. Thêm lớp để đặt nhạc, thoại hoặc hiệu ứng theo mốc phim.</p>'}
  </section>
  <section class="panel catalog audio-library">
    <header class="section-head"><h2>Nguồn âm thanh <small>${files.length} tệp</small></h2>
      ${button("Nhập tệp âm thanh", "upload-audio", {glyph:"upload",small:true,disabled:working()})}</header>
    ${files.length ? `<div class="grid">${files.map(asset => `<article class="media-card audio-card">
      <div class="card-body"><strong title="${escape(asset.name)}">${escape(asset.name)}</strong>
      <small>${escape(roles[asset.role]?.[0])} · ${fmtShort(asset.seconds)}</small>
      <audio src="${urlMedia(p.id,asset.path)}" controls preload="none" aria-label="${escape(asset.name)}"></audio>
      <div class="actions">${button("Đặt vào phim", "new-track", {glyph:"plus",small:true,value:asset.id,disabled:working()})}
      <a class="btn ghost small" href="${urlMedia(p.id,asset.path)}" download>${icon("download")}Tải tệp</a></div></div>
    </article>`).join("")}</div>` : '<p class="timeline-empty">Nhập tệp tiếng hoặc dùng Tách tiếng take từ một góc quay.</p>'}
  </section>`;
}

function exportCatalog(p) {
  return `<section class="panel catalog"><header class="section-head"><h2>Bản xuất <small>${p.exports.length} phiên bản</small></h2></header>
    ${p.exports.length ? `<div class="grid">${p.exports.slice().reverse().map(a => `<article class="media-card">
      <button type="button" class="media-art" data-action="watch-export" data-value="${a.id}" aria-label="Xem ${escape(a.label)}">${imageArt(a.poster)}</button>
      <div class="card-body"><strong title="${escape(a.label)}">${escape(a.label)}</strong><small>MP4 · ${fmtTime(a.seconds)} · ${a.height && a.width ? Math.min(a.height,a.width) : 720}p${a.subtitleBurned ? " · Phụ đề trên hình" : ""}</small>
      ${a.branding?.missing ? '<span class="chip alert">Thiếu logo</span>' : a.branding ? `<span class="chip ok" title="${[a.branding.watermark ? "Logo ở góc màn hình" : "", a.branding.endCard ? "Màn hình kết có logo" : ""].filter(Boolean).join(", ")}">Có logo</span>` : ""}
      <div class="actions">${button("Xem", "watch-export", {small:true,value:a.id,glyph:"play"})}
      <a class="btn ghost small" href="${urlMedia(p.id,a.path)}" download="${escape(a.label)}.mp4">${icon("download")}Tải MP4</a>
      ${a.srt ? `<a class="btn ghost small" href="${urlMedia(p.id,a.srt)}" download>Tải SRT</a>` : ""}
      </div></div></article>`).join("")}</div>` : '<p class="timeline-empty">Bản MP4 đã xuất sẽ xuất hiện tại đây.</p>'}</section>`;
}

function emptyBoard(p) {
  if (!p) {
    return `<section class="panel empty-board"><span class="ma-vach" aria-hidden="true"></span><h2>Phim của bạn bắt đầu ở đây</h2>
      <p>Bắt đầu từ kịch bản, ảnh tham chiếu hoặc vài đoạn phim có sẵn.</p>
      <div class="actions">${button("Tạo dự án", "new-project", {glyph:"plus",kind:"primary"})}</div></section>`;
  }
  const dis = working();
  return `<section class="panel empty-board">${icon(p.mode === "ai" ? "sparkle" : "film")}
    <h2>${p.mode === "ai" ? "Lên storyboard cho dự án" : "Thêm các góc quay đầu tiên"}</h2>
    <p>${p.mode === "ai" ? "Nhập brief và ảnh tham chiếu. Model AI chia cảnh, viết prompt và đề xuất tiêu chí duyệt từng góc."
        : "Nhập clip theo thứ tự mong muốn. Bạn có thể cắt đoạn, đổi thứ tự, thêm nhạc hoặc phụ đề."}</p>
    <div class="actions">${p.mode === "ai" ? button("Lập storyboard với AI", "plan", {kind:"primary",glyph:"sparkle",disabled:dis}) 
      : button("Nhập video", "upload-video", {kind:"primary",glyph:"upload",disabled:dis})}
      ${button("Thêm góc thủ công", "add-shot", {glyph:"plus",disabled:dis})}</div>
  </section>`;
}

function stageActions(p) {
  if (!p.shots.length || p.mode !== "ai") return "";
  if (!p.approved) {
    const open = coverageStatus(p).missing;
    return `<div class="notice${open.length ? " warning" : ""}"><div class="notice-line">
      <div><strong>Storyboard chờ duyệt</strong><p>${open.length
        ? `Còn ${open.length} yêu cầu của khách chưa thể hiện: ${escape(open.map(item => item.id).join(", "))}. Sửa góc quay hoặc lập lại trước khi duyệt.`
        : "Xem góc quay, ảnh neo và tiêu chí kiểm tra trước khi tạo clip."}</p></div>
      <div class="actions">${p.shots.some(s => s.takes.length) ? "" : button("Lập lại", "plan", {small:true,kind:"ghost",disabled:working()})}
      ${button("Duyệt storyboard", "approve", {glyph:"check",kind:"secondary",small:true,disabled:working()})}</div>
    </div></div>`;
  }
  if (p.shots.some(s => !s.omitted && !s.selected)) {
    return `<div class="notice"><div class="notice-line">
    <div><strong>Storyboard đã duyệt</strong><p>Có thể tạo các góc chưa có clip bằng ${escape(models[p.model])}.</p></div>
    <div class="actions">${p.shots.some(s => !s.omitted && !s.takes.length) ? button("Tạo clip còn thiếu", "quote-batch", {small:true,kind:"ghost",disabled:working()}) : ""}
    ${button("Tạo bản nháp tự động", "quote-draft", {glyph:"sparkle",kind:"secondary",small:true,disabled:working()})}</div>
    </div></div>`;
  }
  return "";
}

function briefBox(p) {
  return p.bible || p.brief ? `<details class="panel brief-box"><summary>Kịch bản và ghi chú nhất quán</summary>
    <div class="pre-text">${escape([p.brief,p.bible].filter(Boolean).join("\n\n"))}</div></details>` : "";
}

function savePlayer() {
  const video = selector("#player");
  if (!video) return null;
  return {src: video.getAttribute("src"), time: video.currentTime, paused: video.paused,
          captions: Array.from(video.textTracks).some(t => t.mode === "showing")};
}

function bindPlayer(previous) {
  const video = selector("#player");
  if (!video) return;
  const slider = selector("#seek");
  const clock = selector("#clock");
  const play = selector(".transport [data-action=play]");
  const overlay = selector("#play-overlay");
  const update = () => {
    const hasDuration = Number.isFinite(video.duration) && video.duration > 0;
    if (hasDuration) {
      slider.value = Math.round(video.currentTime / video.duration * 1000);
      clock.textContent = `${fmtTime(video.currentTime)} / ${fmtTime(video.duration)}`;
    }
    play.innerHTML = icon(video.paused ? "play" : "pause");
    overlay.hidden = !video.paused || video.currentTime > .05;
    overlay.style.display = overlay.hidden ? "none" : "grid";
  };
  ["loadedmetadata","timeupdate","play","pause","ended"].forEach(ev => video.addEventListener(ev, update));
  video.addEventListener("click", () => togglePlay());
  video.addEventListener("keydown", (event) => {
    if (event.key === " " || event.key === "Enter") {
      event.preventDefault();
      togglePlay();
    }
  });
  video.addEventListener("error", () => toast("Video chưa phát được trong trình duyệt.", true), {once:true});
  slider.addEventListener("input", () => {
    if (Number.isFinite(video.duration)) video.currentTime = Number(slider.value) / 1000 * video.duration;
  });
  if (previous?.src === video.getAttribute("src")) {
    video.addEventListener("loadedmetadata", () => {
      video.currentTime = previous.time;
      if (previous.captions && video.textTracks[0]) video.textTracks[0].mode = "showing";
      if (!previous.paused) video.play().catch(() => {});
      update();
    }, {once:true});
  }
}

function togglePlay() {
  const video = selector("#player");
  if (!video) return;
  if (!video.paused) video.pause();
  else video.play().catch(() => toast("Không phát được video này.", true));
}

function render(preserve = false) {
  const previous = preserve ? savePlayer() : null;
  const scroll = selector("#filmstrip")?.scrollLeft || 0;
  const p = state.project;
  topbar();
  sidebarView();
  if (["full","full-runs","production"].includes(state.panel)) {
    main.innerHTML = fullViews(state.panel, p);
    bindFullView();
    return;
  }
  if (!p) {
    main.innerHTML = emptyBoard(null);
    return;
  }
  const s = selectShot();
  let body;
  if (state.panel === "library") body = catalog(p);
  else if (state.panel === "audio") body = audioView(p);
  else if (state.panel === "exports") body = brandNotice(p) + exportCatalog(p) + postingBox(p);
  else if (s) body = stageActions(p) + brandNotice(p) + `<div class="stage">${playerView(p,s)}${inspectorView(p,s)}</div>${timeline(p,s)}${coverageBox(p)}${brandBox(p)}${postingBox(p)}${briefBox(p)}`;
  else if (state.viewer === "film" && p.exports.length) body = playerView(p, null);
  else body = brandNotice(p) + emptyBoard(p) + coverageBox(p) + brandBox(p) + postingBox(p) + briefBox(p);
  const invalid = p.timeline?.issues.length > 0 ? `<div class="notice warning"><strong>Cần chỉnh lại chuyển cảnh</strong><p>${escape(p.timeline.issues[0])}</p></div>` : "";
  main.innerHTML = projectHead(p) + jobView(p) + invalid + body;
  const strip = selector("#filmstrip");
  if (strip) strip.scrollLeft = scroll;
  bindPlayer(previous);
}

async function refreshProjects() {
  state.projects = await api("/projects");
}
async function openProject(id, push = true) {
  const count = ++state.load;
  const result = await api(`/projects/${encodeURIComponent(id)}`);
  if (count !== state.load) return;
  if (state.project?.id !== result.id) {
    fullState.prompt = null;
    fullState.agent = result.agent || null;
    fullState.geminiModel = result.geminiModel || null;
  }
  state.project = result;
  state.panel = result.mode === "native" ? "production" : "storyboard";
  state.shot = result.shots.find(s => !s.omitted)?.id ?? null;
  state.viewer = result.exports.length ? "film" : "shot";
  state.take = state.release = null;
  state.scene = "all";
  if (push && location.pathname !== projectUrl(id)) history.pushState({}, "", projectUrl(id));
  render();
  if (result.mode === "native") loadNativeProject().catch(error => toast(error.message,true));
  schedulePoll();
}
function schedulePoll() {
  window.clearTimeout(state.poll);
  if (state.project?.job?.state === "running") state.poll = window.setTimeout(pollJob, 1800);
}
async function pollJob() {
  const p = state.project;
  if (!p) return;
  try {
    const current = await api(endpoint(""));
    if (state.project.id !== p.id) return;
    state.project = current;
    if (!p.shots.length && current.shots.length) state.shot = current.shots[0].id;
    if (p.job?.state === "running" && current.job?.state === "done") {
      toast(current.job.detail);
      if (["export","draft","captions"].includes(current.job.kind)) state.panel = "exports";
      await refreshProjects();
    }
    if (current.job?.state !== "running" && p.job?.state === "running" && current.job?.kind?.startsWith("openmontage-")) {
      await refreshFullProject();
    }
    if (current.revision !== p.revision || current.job?.state !== p.job?.state) render(true);
    schedulePoll();
  } catch (exc) {
    toast(exc.message, true);
    state.poll = window.setTimeout(pollJob, 5000);
  }
}

async function applyProject(result, refresh = false) {
  if (!result || result.id !== state.project?.id) return;
  state.project = result;
  if (refresh) await refreshProjects();
  render(true);
  schedulePoll();
}

async function mutate(suffix, payload, method = "POST", refresh = false) {
  const result = await api(endpoint(suffix), {method, payload});
  await applyProject(result, refresh);
  return result;
}

async function startJob(suffix, payload) {
  await api(endpoint(suffix), {method:"POST",payload});
  closeDialog();
  state.project = await api(endpoint(""));
  render(true);
  schedulePoll();
}

function showDialog(title, content, footer = "", formName = "", wide = false) {
  modal.classList.toggle("wide", wide);
  const head = `<header class="modal-head"><h2 id="dialog-title">${escape(title)}</h2>${mini("close","Đóng","close",true)}</header>`;
  const inner = `${head}<div class="form-body">${content}<p class="error-text" id="form-error" role="alert"></p></div>${footer ? `<footer class="form-foot">${footer}</footer>` : ""}`;
  modal.innerHTML = formName ? `<form data-form="${formName}">${inner}</form>` : inner;
  if (!modal.open) modal.showModal();
  modal.scrollTop = 0;
}
function closeDialog() { if (modal.open) modal.close(); }
function cancelButton() { return button("Hủy", "close", {kind:"ghost"}); }
function submitButton(label, value = "", type = "primary") {
  return `<button class="btn ${type}" type="submit" value="${escape(value)}">${escape(label)}</button>`;
}
function input(label, name, val = "", attrs = "", type = "text") {
  return `<label class="field">${label}<input name="${name}" type="${type}" value="${escape(val)}" ${attrs}></label>`;
}
function textarea(label, name, val = "", attrs = "") {
  return `<label class="field">${label}<textarea name="${name}" ${attrs}>${escape(val)}</textarea></label>`;
}
function optionList(options, current) {
  return options.map(([value,text]) => `<option value="${escape(value)}" ${value === current ? "selected" : ""}>${escape(text)}</option>`).join("");
}
function select(label, name, options, current) {
  return `<label class="field">${label}<select name="${name}">${optionList(options,current)}</select></label>`;
}
function aboutDialog() {
  showDialog("Xưởng Dựng Phim", `<p>Phiên bản Windows 2.3.1 có bộ chọn Agent và model Gemini, phụ đề tự động và thư viện skill OpenMontage.</p>
    <p class="hint">Bản này gồm mã nguồn, trình khởi động và dự án Ariyana đã nhập. Giấy phép GNU AGPL phiên bản 3 của OpenMontage áp dụng cho bản sửa đổi này.</p>
    <a class="quote-source" href="/workshop/license" target="_blank" rel="noopener">Đọc giấy phép</a>
    <a class="quote-source" href="https://github.com/calesthio/OpenMontage" target="_blank" rel="noopener">Mã nguồn OpenMontage gốc</a>`);
}
function newDialog() {
  showDialog("Tạo dự án", `
    ${input("Tên phim","title","","required maxlength=140 placeholder='Ví dụ Đêm hội ở Hội An'")}
    ${select("Nguồn dự án","mode",[["ai","Lập storyboard nhanh từ brief"],["local","Dựng từ video có sẵn"],["native","Pipeline OpenMontage đầy đủ"]],"ai")}
    <div class="field-row">${input("Thời lượng dự kiến (giây)","duration",24,"required min=4 max=180 step=1","number")}
      ${select("Khung hình","aspect",[["16:9","16:9 · ngang"],["9:16","9:16 · dọc"]],"16:9")}</div>
    ${select("Model tạo video","model",Object.entries(models).filter(([id]) => !id.includes("banana")),"gemini-omni-1.2-flash")}
    ${textarea("Brief gửi AI", "brief", "", "rows=4 maxlength=22000 placeholder='Nhân vật, bối cảnh, nhịp phim và chi tiết cần giữ…'")}
    <p class="hint">Để đưa character sheet hoặc kịch bản vào brief, tạo dự án trước rồi nhập tệp.</p>`,
    `${cancelButton()}${submitButton("Tạo dự án","create","ghost")}${submitButton("Tạo và lập storyboard","plan")}`, "new");
  selector("select[name=mode]", modal).addEventListener("change", ({target}) => {
    if (target.value === "native") {
      openFull("pipelines").catch(error => toast(error.message,true));
      closeDialog();
      return;
    }
    const isLocal = target.value === "local";
    selector('button[value="plan"]', modal).hidden = isLocal;
    for (const field of ["model","brief"]) selector(`[name=${field}]`, modal).closest("label").hidden = isLocal;
  });
}
function planDialog() {
  showDialog("Lập storyboard với AI", `
    ${textarea(state.project.brand ? "Đề bài sản xuất" : "Brief sản xuất","brief",state.project.brief,`required minlength=3 maxlength=22000 rows=${state.project.brand ? 18 : 8}`)}
    <p class="hint">Dùng model AI chọn trong Kết nối và cài đặt (Gemini, Claude hoặc OpenAI qua API). Brief, kịch bản đã nhập và tối đa 8 ảnh đầu trong thư viện được dùng để lập storyboard. Bước này chưa gọi Vertex tạo media.</p>
    ${state.project.brand ? '<p class="hint">Phim của khách: đề bài liệt kê từng yêu cầu (R1, R2…), mạch phim theo giây và nguyên tắc theo nơi đăng. Storyboard phải báo mỗi yêu cầu nằm ở góc quay nào và viết sẵn chữ ghép, caption, từ khóa. Logo không gửi cho AI, tệp logo được ghép ở bước Xuất phim.</p>' : ""}`,
    `${cancelButton()}${submitButton("Lập storyboard")}`, "plan");
}
function uploadDialog(role) {
  const isTake = role === "take";
  const options = isTake ? [["take", roles.take[0]]] : Object.entries(roles).filter(([id]) => id !== "take").map(([id, value]) => [id,value[0]]);
  const chosenRole = role || (state.project.mode === "local" ? "footage" : "character");
  showDialog(isTake ? `Nhập take · ${selectShot().id}` : "Nhập tệp vào dự án", `
    ${select("Loại tư liệu","role",options,chosenRole)}
    <div id="upload-subtitle-language" hidden>${select("Ngôn ngữ phụ đề","subtitle_language",
      [["und","Không chỉ định"],...Object.entries(subtitleLanguages)],"und")}</div>
    <label class="field">Chọn tệp<input name="file" type="file" required multiple accept="${escape(roles[chosenRole][1])}"></label>
    <p class="hint" id="format-hint"></p>`, `${cancelButton()}${submitButton("Nhập tệp")}`, "upload");
  const roleSelect = selector("select[name=role]", modal);
  const message = {
    character:"Dùng ảnh duyệt thiết kế nhân vật. Bạn có thể chọn ảnh này làm tham chiếu tạo khung đầu.",
    logo:"Tệp logo được ghép vào phim ở bước Xuất phim: góc màn hình, màn hình kết, hoặc cả hai. PNG nền trong suốt là tốt nhất. AI không vẽ lại logo.",
    frame:"Dùng ảnh đúng bố cục làm khung mở hoặc kết của góc quay.", footage:"Mỗi clip tạo một góc quay theo thứ tự tệp đã chọn.",
    take:"Clip nhập sẽ xuất hiện để xem và chọn. Take đang dùng được giữ cho đến khi bạn đổi lựa chọn.",
    music:"Dùng mục Âm thanh để chọn mốc vào, mức tiếng và thời gian fade của nhạc.",
    voice:"Bản phát có thể tự hạ nhạc nền khi lớp thoại này vang lên.",
    sfx:"Nhập tiếng động rời để đặt đúng mốc hành động trên phim.",
    audio:"Nhập nguồn âm thanh để xếp lớp hoặc nghe thử.",
    subtitle:"Nhập phụ đề UTF-8 theo mốc thời gian toàn phim.",
  };
  const onChange = () => {
    selector("input[type=file]", modal).accept = roles[roleSelect.value][1];
    selector("#upload-subtitle-language", modal).hidden = roleSelect.value !== "subtitle";
    selector("#format-hint", modal).textContent = message[roleSelect.value] || `Định dạng hỗ trợ ${roles[roleSelect.value][1].replaceAll(",", ", ")}`;
  };
  roleSelect.addEventListener("change", onChange);
  onChange();
}
function shotDialog(shot = null) {
  const imgs = state.project.library.filter(a => a.kind === "image" && a.role !== "logo");      // logo chỉ ghép ở bước xuất
  const options = [["","Chưa gán"], ...imgs.map(a => [a.id,a.name])];
  const refs = shot?.references || [];
  const fieldRows = Object.entries(textFields).map(([key,label]) =>
    textarea(label,key,shot?.[key],"maxlength=3000 rows=2")).join("");
  showDialog(shot ? `Sửa góc ${shot.id}` : "Thêm góc quay", `
    <div class="field-row shot-title-fields">
      ${input("Tên góc","title",shot?.title,"required maxlength=140")}
      ${input("Giây","seconds",shot?.seconds ?? 6,"required min=.2 max=300 step=.001","number")}
    </div>
    <div class="field-row">${select("Ảnh đầu","first",options,shot?.first || "")}
      ${select("Ảnh cuối","last",options,shot?.last || "")}</div>
    ${imgs.length ? `<span class="field">Ảnh tham chiếu khi tạo khung đầu (tối đa 3)
      <span class="check-list">${imgs.map(a => `<label><input type="checkbox" name="references" value="${a.id}" ${refs.includes(a.id) ? "checked" : ""}>${escape(a.name)}</label>`).join("")}</span>
    </span>` : ""}
    <div class="field-row">${fieldRows}</div>`,
    `${cancelButton()}${submitButton(shot ? "Lưu góc" : "Thêm góc")}`, shot ? "shot-edit" : "shot-new", true);
}

function previewAsset(id) {
  const asset = state.project.library.find(a => a.id === id);
  if (!asset) return;
  const url = urlMedia(state.project.id, asset.path);
  if (asset.kind === "image") {
    showDialog(asset.name, `<img class="modal-image" src="${url}" alt="${escape(asset.name)}">`, "", "", true);
  } else {
    showDialog(asset.name, `<p class="hint">${escape(roles[asset.role]?.[0])}</p>
      ${asset.kind === "audio" ? `<audio src="${url}" controls preload="none"></audio>` : ""}
      <a class="quote-source" href="${url}" download="${escape(asset.name)}">Tải tệp</a>`);
  }
}

function takesDialog() {
  const shot = selectShot();
  if (!shot) return;
  const rows = shot.takes.map((take, index) => `
    <div class="take-line">
      ${imageArt(take.poster)}
      <div class="take-name"><strong>Take ${index+1}</strong><br><span class="hint">${fmtShort(take.seconds)} · ${escape(models[take.model] || "Clip nhập")}</span></div>
      ${button("Xem", "preview-take", {glyph:"play",small:true,value:take.id})}
      ${take.id === shot.selected ? '<span class="chip">Đang dùng</span>' :
        button("Dùng take", "select-take", {glyph:"check",small:true,kind:"secondary",value:take.id,disabled:working()})}
    </div>`).join("");
  showDialog(`Các take · ${shot.id}`, rows || '<p class="hint">Chưa có clip cho góc này.</p>',
    `${button("Nhập take", "upload-take", {glyph:"upload",kind:"ghost",disabled:working()})}
    ${state.project.mode === "ai" || shot.action ? button("Tạo take mới", "quote", {glyph:"sparkle",kind:"secondary",value:"take",disabled:working()}) : ""}`);
}
function trimDialog() {
  const shot = selectShot();
  const take = chosen(shot);
  if (!take) return;
  showDialog(`Cắt đoạn · ${shot.id}`, `<div class="field-row">
    ${input("Từ giây","start",shot.trim?.[0] ?? 0,"required min=0 step=.001","number")}
    ${input("Đến giây","end",shot.trim?.[1] ?? take.seconds,`required max=${take.seconds} step=.001`,"number")}
    </div><p class="hint">Take gốc dài ${fmtShort(take.seconds)}. Điểm cắt áp dụng khi xuất phim.</p>`,
    `${button("Dùng cả take","reset-trim",{kind:"ghost"})}${submitButton("Lưu điểm cắt")}`, "trim");
}

function transitionDialog() {
  const s = selectShot();
  const active = state.project.shots.filter(shot => !shot.omitted);
  const i = active.indexOf(s);
  if (i < 1) return;
  const existing = s.transition || {kind:"cut",seconds:0};
  showDialog(`Chuyển cảnh · ${active[i-1].id} → ${s.id}`, `
    <div class="field-row">
      ${select("Kiểu chuyển","transition",Object.entries(transitions),existing.kind)}
      ${input("Thời lượng chồng hình (giây)","seconds",existing.seconds ? Number(existing.seconds.toFixed(3)) : .5,
        "min=.125 max=3 step=.001 required","number")}
    </div>
    <p class="hint">Mọi kiểu ngoài cắt thẳng chồng phần cuối của góc trước với phần đầu của góc này. Tiếng gốc chuyển mượt cùng mốc hình.</p>`,
    `${cancelButton()}${submitButton("Lưu chuyển cảnh")}`,"transition");
  const kind = selector("[name=transition]",modal);
  const seconds = selector("[name=seconds]",modal);
  const refresh = () => { seconds.disabled = kind.value === "cut"; };
  kind.addEventListener("change",refresh);
  refresh();
}

function splitDialog() {
  const s = selectShot(), take = chosen(s);
  if (!take) return;
  const [start,end] = s.trim || [0,take.seconds];
  showDialog(`Tách góc · ${s.id}`,`
    ${input("Giây của take nguồn","start",Number(((start+end)/2).toFixed(3)),
      `min=${start.toFixed(3)} max=${end.toFixed(3)} step=.001 required`,"number")}
    <p class="hint">Hai góc sau khi tách cùng tham chiếu đến take này. Có thể cắt hoặc đổi thứ tự riêng.</p>`,
    `${cancelButton()}${submitButton("Tách góc")}`,"split");
}

function shotAudioDialog() {
  const s = selectShot();
  showDialog(`Tiếng gốc · ${s.id}`, `
    ${input("Mức tiếng gốc (%)","volume",s.sourceVolume ?? 100,"min=0 max=100 step=1 required","number")}
    <p class="hint">Đặt 0% nếu dùng lớp tiếng riêng cho góc này.</p>`,
    `${cancelButton()}${submitButton("Lưu mức tiếng")}`, "shot-audio");
}

function checkbox(label, name, checked) {
  return `<label class="checkbox"><input name="${name}" type="checkbox" ${checked ? "checked" : ""}> ${label}</label>`;
}
function mixDialog() {
  const mix = audioMix();
  showDialog("Thiết lập phối âm", `
    ${input("Tiếng gốc toàn phim (%)","sourceVolume",mix.sourceVolume,"min=0 max=100 step=1 required","number")}
    ${checkbox("Hạ nhạc khi lớp thoại phát", "duckMusic", mix.duckMusic)}
    ${checkbox("Chuẩn hóa bản phối về −16 LUFS", "normalize", mix.normalize)}
    <p class="hint">Các thiết lập áp dụng khi xuất MP4. Mức tiếng của từng góc cũng có thể chỉnh riêng.</p>`,
    `${cancelButton()}${submitButton("Lưu bản phối")}`, "audio-mix");
}
function trackDialog(id, track = null) {
  const files = state.project.library.filter(a => a.kind === "audio");
  if (!files.length) return uploadDialog("audio");
  const asset = files.find(a => a.id === (track?.asset ?? id)) || files[0];
  const roleFor = a => a.role === "voice" ? "speech" : a.role === "music" ? "music" : "sfx";
  const role = track?.role ?? roleFor(asset);
  showDialog(track ? "Sửa lớp âm thanh" : "Thêm lớp âm thanh", `
    <input type="hidden" name="track-id" value="${escape(track?.id || "")}">
    ${select("Nguồn âm thanh","asset",files.map(a => [a.id,a.name]),asset.id)}
    ${select("Vai trò trong bản phối","role",Object.entries(trackRoles),role)}
    <div class="field-row">
      ${input("Mốc vào phim (giây)","at",track?.at ?? 0,"min=0 max=3600 step=.001 required","number")}
      ${input("Mức tiếng (%)","volume",track?.volume ?? gainDefaults[role],"min=0 max=100 step=1 required","number")}
    </div>
    <div class="field-row">
      ${input("Fade vào (giây)","fadeIn",track?.fadeIn ?? 0,"min=0 max=15 step=.001 required","number")}
      ${input("Fade ra (giây)","fadeOut",track?.fadeOut ?? (role === "music" ? 1.5 : 0),"min=0 max=15 step=.001 required","number")}
    </div>
    ${checkbox("Lặp đến cuối bản xuất","loop",track?.loop ?? role === "music")}`,
    `${track ? button("Bỏ lớp","remove-track",{kind:"ghost danger",value:track.id}) : cancelButton()}
    ${submitButton(track ? "Lưu lớp" : "Thêm vào phim")}`,"audio-track");
  if (!track) {
    selector("[name=asset]",modal).addEventListener("change",({target}) => {
      const suggested = roleFor(files.find(a => a.id === target.value));
      selector("[name=role]",modal).value = suggested;
      selector("[name=volume]",modal).value = gainDefaults[suggested];
      selector("[name=fadeOut]",modal).value = suggested === "music" ? 1.5 : 0;
      selector("[name=loop]",modal).checked = suggested === "music";
    });
  }
}
async function quoteDialog(kind, shot) {
  const quote = await api(endpoint("/quote"), {method:"POST",payload:{kind,shot}});
  const summary = quote.project ? `Dự toán đầu ra · ${escape(models[quote.model] || quote.model)} · ${escape(quote.project)}${kind !== "frame" ? " · 720p" : ""}` : "Dựng từ các clip đã có trên máy.";
  const footerText = quote.project ? "Gửi tới Vertex AI" : "Dựng bản nháp";
  showDialog(kind === "frame" ? "Tạo ảnh khung đầu" : kind === "draft" ? "Tạo bản nháp tự động" : "Gửi lượt tạo video", `
    <div class="quote-total">≈ ${new Intl.NumberFormat("en-US",{style:"currency",currency:"USD",minimumFractionDigits:2,maximumFractionDigits:4}).format(quote.baseUsd)}</div>
    <p class="hint">${summary}</p>
    ${kind === "draft" ? `<p class="hint">Giữ take đã chọn, tạo phần còn thiếu và xuất MP4 để duyệt.${quote.imageCount ? ` Sẽ tạo thêm ${quote.imageCount} khung đầu bằng Nano Banana 2.1.` : ""}</p>` : ""}
    <div class="quote-list">${quote.items.map(item => `<div>${escape(item.id)} · ${escape(item.title)}
      ${kind !== "frame" ? ` · ${fmtShort(item.seconds)} · ${kind === "draft" && item.existing ? "Clip có sẵn" : item.first ? (item.last ? "Ảnh đầu và cuối" : "Ảnh đầu") : item.newFrame ? "Tạo khung đầu" : "Từ prompt"}` : ""}</div>`).join("")}</div>
    ${quote.project ? `<p class="hint">Google Cloud tính phí theo mức sử dụng thực tế. Model có thể tính thêm token đầu vào và suy luận. Kiểm tra tín dụng trong Cloud Billing.</p>
    <a class="quote-source" href="${escape(quote.pricing)}" target="_blank" rel="noopener">Bảng giá Google Cloud</a>` : ""}
    <input type="hidden" name="revision" value="${quote.revision}"><input type="hidden" name="kind" value="${quote.kind}">
    <input type="hidden" name="cloud_project" value="${escape(quote.project)}">
    <input type="hidden" name="shot" value="${escape(quote.shot || "")}">`,
    `${cancelButton()}${submitButton(footerText)}`,"generate");
}
function exportDialog() {
  const active = state.project.shots.filter(s => !s.omitted);
  const stops = [["","Hết dòng thời gian"]];
  let position = 0;
  active.forEach((s, i) => {
    position += duration(s);
    const entry = state.project.timeline?.entries.find(t => t.id === s.id);
    if (i !== active.length - 1) stops.push([s.id, `${fmtTime(entry ? entry.end / 24 : position, true)} · ${s.id} · ${s.title}`]);
  });
  const s = brandStatus(state.project);
  const logoOptions = s.logo ? `<fieldset class="option-group"><legend>Logo thương hiệu</legend>
      <input type="hidden" name="has_logo" value="1">
      ${checkbox("Logo ở góc màn hình suốt phim","watermark",s.b.watermark)}
      ${checkbox(`Màn hình kết có logo, thêm ${fmtShort(s.b.endCardSeconds)} vào cuối phim`,"endCard",s.b.endCard)}
      ${select("Góc đặt logo","corner",Object.entries(corners),s.b.corner)}
      <p class="hint">${s.b.customerChoice ? `Khách chọn: ${escape(s.b.customerChoice)}. ` : ""}Dùng tệp ${escape(s.logo.name)}.${s.profile.slogan ? ` Màn hình kết ghi thêm câu “${escape(s.profile.slogan)}”.` : ""}</p>
    </fieldset>`
    : s.customer && s.wantsLogo ? `<p class="hint attention">Dự án chưa có tệp logo, nên bản xuất này chưa có logo.${s.b.customerChoice ? ` Khách chọn: ${escape(s.b.customerChoice)}.` : ""} Nhập tệp logo ở Nhập tệp, loại Logo thương hiệu.</p>` : "";
  showDialog("Xuất phim", `${input("Tên bản xuất","label","Bản phim","maxlength=140 required")}
    ${select("Điểm kết thúc","last",stops,"")}
    ${logoOptions}
    <p class="hint">MP4 H.264 · 720p · 24 fps · âm thanh stereo. Bản xuất áp dụng chuyển cảnh và các lớp tiếng đã đặt. Kiểm tra lại mốc âm thanh rời và SRT nếu vừa đổi thứ tự hoặc chuyển cảnh.</p>`,
    `${cancelButton()}${submitButton("Xuất MP4")}`,"export");
}

async function autoCaptionsDialog() {
  const pid = state.project.id;
  const options = await api(endpoint("/captions"));
  if (state.project?.id !== pid) return;
  const blocked = !options.sources.length ? "Nhập video vào dòng thời gian hoặc chọn một bản đã xuất."
    : !options.whisper ? "Bộ chạy Faster Whisper chưa sẵn sàng."
    : !options.llm?.ready ? `Cần cấu hình ${options.llm?.label || "model AI"} trong Kết nối và cài đặt để dịch và chọn cụm nhấn.` : "";
  if (blocked) {
    showDialog("Phụ đề tự động", `<p class="hint">${escape(blocked)}</p>`, button("Đóng", "close"));
    return;
  }
  const source = options.sources.find(item => item.id === state.release) || options.sources[0];
  showDialog("Phụ đề tự động", `
    ${select("Ngôn ngữ đầu ra","language",Object.entries(subtitleLanguages),"vi")}
    ${select("Video nguồn","source",options.sources.map(item => [item.id,item.label]),source.id)}
    <p class="hint">Faster Whisper chép lời trên máy chủ. ${escape(options.llm.label)} đọc phần chữ và thoại tham chiếu của dự án để rà, dịch khi cần và chọn cụm nhấn. Bản xuất có phụ đề trên hình, tiếng gốc và tệp SRT rời.</p>`,
    cancelButton() + submitButton("Tạo phụ đề và xuất MP4"), "auto-captions");
}

async function settingsDialog(vertexOnly = false) {
  const [settings, status] = await Promise.all([api("/settings"),vertexOnly ? null : api("/status?force=true")]);
  if (status) state.connection = status;
  const ai = status?.llm;
  const geminiModels = ai ? (await api("/agents?agent=gemini")).gemini.models : {};
  const keyChip = (name, ok) => `<span class="chip ${ok ? "" : "muted"}">${name}: ${ok ? "đã có key" : "chưa có key"}</span>`;
  showDialog(vertexOnly ? "Kết nối Vertex AI" : "Kết nối và cài đặt", `
    ${ai ? `<div class="connection"><strong>Model AI cho storyboard và phụ đề</strong><span class="chip ${ai.ready ? "" : "pending"}">${ai.ready ? "Sẵn sàng" : "Chưa cấu hình"}</span></div>
    ${select("Nhà cung cấp","llm_provider",Object.entries(ai.providers),ai.provider)}
    ${select("Model Gemini (khi chọn Gemini)","llm_gemini_model",Object.entries(geminiModels),ai.geminiModel || Object.keys(geminiModels)[0])}
    <div class="actions">${keyChip("Claude",ai.configured.claude)}${keyChip("OpenAI",ai.configured.openai)}
      ${button("API key Anthropic","agent-key",{small:true})}${button("API key OpenAI","openai-key",{small:true})}</div>
    <p class="hint">Gemini dùng Google Cloud bên dưới. Claude và OpenAI dùng API key lưu trên máy chủ.</p>` : ""}
    <div class="connection"><strong>Vertex AI</strong><span class="chip ${settings.checked ? "" : "muted"}">${settings.checked ? "Đã kiểm tra" : "Chưa kiểm tra"}</span></div>
    ${input("Google Cloud Project ID","project",settings.project,"required maxlength=64 placeholder=ten-du-an")}
    ${input("Đường dẫn Service Account JSON","credential",settings.credential,"maxlength=1024 placeholder='/home/…/key.json'")}
    <p class="hint">Đường dẫn tới tệp JSON trên máy chủ. Để trống dùng GOOGLE_APPLICATION_CREDENTIALS hoặc tài khoản dịch vụ của máy ảo.</p>
    ${status ? `<div class="connection"><strong>FFmpeg</strong><span class="chip ${status.media ? "" : "pending"}">${status.media ? "Sẵn sàng" : "Thiếu bộ dựng"}</span></div>` : ""}`,
    `${cancelButton()}${submitButton("Lưu","save","ghost")}${submitButton("Lưu và kiểm tra","check")}`,vertexOnly ? "vertex-settings" : "settings");
}

async function runForm(form, command) {
  const data = new FormData(form);
  const picked = Object.fromEntries(data);
  const name = form.dataset.form;
  if (name.startsWith("full:")) return runFullForm(name.slice(5), picked, data);
  if (name === "new") {
    if (command === "plan" && picked.brief.trim().length < 3) {
      throw new Error("Hãy nhập brief trước khi lập storyboard.");
    }
    const result = await api("/projects", {method:"POST",payload:{...picked,duration:Number(picked.duration)}});
    closeDialog();
    await refreshProjects();
    await openProject(result.id);
    if (command === "plan") await startJob("/plan",{brief:picked.brief});
  } else if (name === "plan") {
    await startJob("/plan",{brief:picked.brief});
  } else if (name === "upload") {
    const pid = state.project.id;
    const files = data.getAll("file");
    const sid = picked.role === "take" ? selectShot()?.id : null;
    let count = 0;
    try {
      for (const file of files) {
        const body = new FormData();
        body.append("role",picked.role);
        body.append("file",file);
        if (picked.role === "subtitle") body.append("subtitle_language",picked.subtitle_language);
        if (sid) body.append("shot",sid);
        const next = await api(`/projects/${pid}/upload`,{method:"POST",payload:body});
        await applyProject(next);
        count++;
      }
    } catch (error) {
      if (count) await refreshProjects();
      const prefix = count ? `Đã nhập ${count}/${files.length} tệp. ` : "";
      throw new Error(prefix + error.message);
    }
    closeDialog();
    await refreshProjects();
    if (picked.role === "take") takesDialog();
    else if (["music","voice","sfx","audio"].includes(picked.role)) state.panel = "audio";
    else if (picked.role !== "footage") state.panel = "library";
    render(true);
    toast(`Đã nhập ${count} tệp`);
  } else if (name === "shot-edit" || name === "shot-new") {
    const payload = {...picked, seconds:Number(picked.seconds), first:picked.first || null,
      last:picked.last || null, references:data.getAll("references")};
    if (payload.references.length > 3) throw new Error("Chọn tối đa 3 ảnh tham chiếu.");
    if (name === "shot-new") {
      const result = await api(endpoint("/shots"), {method:"POST",payload});
      state.shot = result.shot;
      state.viewer = "shot";
      state.scene = "all";
      await applyProject(result.project,true);
    } else {
      await mutate(`/shots/${selectShot().id}`,payload,"PUT");
    }
    closeDialog();
    toast("Đã lưu góc quay");
  } else if (name === "trim") {
    await shotAction("trim", {start:Number(picked.start),end:Number(picked.end)});
    closeDialog();
  } else if (name === "split") {
    await shotAction("split",{start:Number(picked.start)});
    closeDialog();
  } else if (name === "transition") {
    await shotAction("transition",{transition:picked.transition,seconds:Number(picked.seconds || 0)});
    closeDialog();
  } else if (name === "shot-audio") {
    await shotAction("audio",{volume:Number(picked.volume)});
    closeDialog();
  } else if (name === "audio-mix") {
    await mutate("/audio-mix",{...audioMix(),sourceVolume:Number(picked.sourceVolume),
      duckMusic:data.has("duckMusic"),normalize:data.has("normalize")},"PUT");
    closeDialog();
  } else if (name === "audio-track") {
    const mix = audioMix();
    const id = picked["track-id"];
    const track = {id:id || crypto.randomUUID().replaceAll("-",""),asset:picked.asset,role:picked.role,
      at:Number(picked.at),volume:Number(picked.volume),fadeIn:Number(picked.fadeIn),fadeOut:Number(picked.fadeOut),
      loop:data.has("loop")};
    const tracks = id ? mix.tracks.map(t => t.id === id ? track : t) : [...mix.tracks,track];
    await mutate("/audio-mix",{...mix,tracks},"PUT");
    closeDialog();
  } else if (name === "generate") {
    await startJob("/generate", {kind:picked.kind,shot:picked.shot || null,revision:Number(picked.revision),
      cloud_project:picked.cloud_project,confirm:true});
  } else if (name === "export") {
    const logo = picked.has_logo ? {watermark:data.has("watermark"),endCard:data.has("endCard"),corner:picked.corner} : {};
    await startJob("/export", {label:picked.label,last:picked.last || null,...logo});
  } else if (name === "auto-captions") {
    await startJob("/captions", {language:picked.language,source:picked.source});
  } else if (name === "settings" || name === "vertex-settings") {
    const {llm_provider, llm_gemini_model, ...vertexFields} = picked;
    await api("/settings",{method:"POST",payload:vertexFields});
    if (llm_provider) {
      await api("/llm",{method:"PUT",payload:{provider:llm_provider,gemini_model:llm_gemini_model || null}});
    }
    delete fullState.agents.gemini;
    if (command === "check") {
      selector("#form-error",modal).textContent = "Đang kiểm tra kết nối Google Cloud…";
      const probe = await api("/settings/check",{method:"POST"});
      toast(`Vertex AI đã trả lời từ ${probe.project}`);
    } else toast("Đã lưu kết nối");
    if (state.panel === "production" && selectedAgent()==="gemini") await refreshAgents("gemini");
    await settingsDialog(name === "vertex-settings");
  }
}

async function shotAction(action, params = {}) {
  const shot = selectShot();
  if (!shot) return;
  return mutate(`/shots/${shot.id}/action`, {action,...params}, "POST", true);
}

const actions = {
  "close": closeDialog, "about": aboutDialog, "new-project": newDialog, "settings": () => settingsDialog(),
  "vertex-settings": () => settingsDialog(true),
  "open-project": id => openProject(id),
  "panel": async value => {
    state.panel = value;
    render();
    if (value === "production") await loadNativeProject();
  },
  "plan": planDialog,
  "approve": async () => { await mutate("/approve"); toast("Đã duyệt storyboard"); },
  "copy-posting": async () => {
    const text = state.project?.posting || "";
    try {
      await navigator.clipboard.writeText(text);
      toast("Đã sao chép");
    } catch {
      toast("Trình duyệt không cho sao chép tự động. Hãy bôi đen và sao chép bằng tay.", true);
    }
  },
  "upload": () => uploadDialog(),
  "upload-video": () => uploadDialog("footage"),
  "upload-audio": () => uploadDialog("audio"),
  "upload-logo": () => uploadDialog("logo"),
  "upload-music": () => uploadDialog("music"),
  "upload-take": () => uploadDialog("take"),
  "asset-view": previewAsset,
  "add-shot": () => shotDialog(),
  "edit-shot": () => shotDialog(selectShot()),
  "takes": takesDialog,
  "trim": trimDialog,
  "split": splitDialog,
  "transition": transitionDialog,
  "shot-audio": shotAudioDialog,
  "extract-audio": async () => {
    const shot = selectShot();
    const result = await api(endpoint(`/shots/${shot.id}/extract-audio`),{method:"POST"});
    state.panel = "audio";
    await applyProject(result.project);
    toast("Âm thanh take đã có trong thư viện");
  },
  "mix-settings": mixDialog,
  "new-track": asset => trackDialog(asset),
  "edit-track": id => { const track = audioMix().tracks.find(t => t.id === id); if (track) trackDialog(null,track); },
  "remove-track": async id => {
    const mix = audioMix();
    await mutate("/audio-mix",{...mix,tracks:mix.tracks.filter(t => t.id !== id)},"PUT");
    closeDialog();
  },
  "reset-trim": async () => { await shotAction("trim"); closeDialog(); },
  "shot-action": val => shotAction(val),
  "preview-take": val => { state.take = val; state.viewer = "shot"; closeDialog(); render(); },
  "select-take": async val => {
    state.take = val;
    state.viewer = "shot";
    await shotAction("select",{take:val});
    closeDialog();
    toast("Đã đổi take đang dùng");
  },
  "quote": kind => quoteDialog(kind, selectShot()?.id),
  "quote-batch": () => quoteDialog("take", null),
  "quote-draft": () => quoteDialog("draft", null),
  "recover": val => startJob(`/recover/${encodeURIComponent(val)}`),
  "export": exportDialog,
  "auto-captions": autoCaptionsDialog,
  "watch-export": value => {
    state.panel = "storyboard";
    state.viewer = "film";
    state.release = value;
    render();
  },
  "shot": value => { state.shot = value; state.take = null; state.viewer = "shot"; render(); },
  "viewer": value => { state.viewer = value; render(); },
  "scene": value => {
    state.scene = value;
    const initialShot = state.project.shots.find(s => s.scene === value && !s.omitted);
    if (initialShot && selectShot()?.scene !== value) {
      state.shot = initialShot.id; state.viewer = "shot"; state.take = null;
    }
    render();
    selector("#filmstrip").scrollLeft = 0;
  },
  "play": togglePlay,
  "volume": () => {
    const video = selector("#player");
    if (!video) return;
    state.muted = !video.muted;
    video.muted = state.muted;
    selector(".transport [data-action=volume]").innerHTML = icon(state.muted ? "mute" : "volume");
  },
  "captions": () => {
    const track = selector("#player")?.textTracks[0];
    if (track) {
      track.mode = track.mode === "showing" ? "disabled" : "showing";
      toast(track.mode === "showing" ? "Đã bật phụ đề" : "Đã tắt phụ đề");
    }
  },
  "fullscreen": async () => {
    const screen = selector("#screen");
    if (document.fullscreenElement) await document.exitFullscreen();
    else if (screen?.requestFullscreen) await screen.requestFullscreen();
  },
};

document.addEventListener("click", async event => {
  const element = event.target.closest("[data-action]");
  if (!element || element.disabled) return;
  const action = actions[element.dataset.action];
  if (!action || (element.tagName === "A" && (event.ctrlKey || event.metaKey || event.shiftKey))) return;
  event.preventDefault();
  try {
    const details = element.closest("details");
    if (details?.classList.contains("inspect-menu")) details.open = false;
    await action(element.dataset.value);
  } catch (error) {
    toast(error.message, true);
  }
});

document.addEventListener("submit", async event => {
  const form = event.target.closest("[data-form]");
  if (!form) return;
  event.preventDefault();
  if (state.busy) return;
  state.busy = true;
  const submit = event.submitter;
  const errorNode = selector("#form-error",form);
  errorNode.textContent = "";
  Array.from(form.querySelectorAll("[type=submit]")).forEach(el => { el.disabled = true; });
  try {
    await runForm(form,submit?.value);
  } catch (error) {
    if (modal.open && errorNode.isConnected) {
      errorNode.textContent = error.message;
      errorNode.scrollIntoView({block:"nearest"});
    } else toast(error.message,true);
  } finally {
    state.busy = false;
    Array.from(form.querySelectorAll("[type=submit]")).forEach(el => { el.disabled = false; });
    if (state.project) render(true);
  }
});

document.addEventListener("toggle", event => {
  const box = event.target;
  if (!box.classList?.contains("brand-box")) return;
  if (box.dataset.box) state.boxes[box.dataset.box] = box.open;
  else state.brandOpen = box.open;
}, true);

function routeId() {
  const match = /^\/workshop\/p\/([^/]+)$/.exec(location.pathname);
  return match ? decodeURIComponent(match[1]) : null;
}

window.addEventListener("popstate", () => {
  const id = routeId() || state.projects[0]?.id;
  if (id) openProject(id, false).catch(error => toast(error.message,true));
});

async function init() {
  try {
    await refreshProjects();
    const id = routeId() || state.projects[0]?.id;
    if (id) await openProject(id, false);
    else render();
    api("/status?media_only=true").then(connection => {
      state.connection = connection;
      topbar();
    }).catch(() => {});
  } catch (error) {
    render();
    toast(error.message,true);
  }
}
init();
