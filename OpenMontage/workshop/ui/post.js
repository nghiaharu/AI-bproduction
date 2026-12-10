/* Workshop post-production uses the same shots, audio mix and export pipeline. */
let postLayer = null;
let postAssetKind = "";
let postScale = 1;
let postSnap = true;
let postPlayhead = 0;
let postLibraryPane = "Media";
let postInspectorPane = "inspector";
const postPanels = {left:200,right:300};
const compositionModules = [["professional-title","Tiêu đề · Remotion"],["editorial-stagger","Chữ xuất hiện theo nhịp · HyperFrames"],
  ["text-reveal-stagger","Mở dòng chữ theo thứ tự · Remotion"],["custom-remotion","Thiết kế chữ tùy chỉnh · Remotion"],["custom-hyperframes","Thiết kế chữ tùy chỉnh · HyperFrames"]];

function postCompositionDialog(id) {
  const p = state.project;
  const length = p.timeline.frames/p.timeline.fps;
  postLayer = p.post.overlays.find(item=>item.id===id) || null;
  const at = Math.min(postPlayhead,Math.max(0,length-1));
  const layer = postLayer || {text:"",at,end:Math.min(length,at+3),color:"#ffffff"};
  showDialog(postLayer ? "Sửa composition" : "Thêm composition",
    '<label class="field">Composition<select name="module">'+optionList(compositionModules,layer.composition?.module || "professional-title")+'</select></label>'+
    input("Tiêu đề","text",layer.text,'required maxlength="80"')+
    input("Dòng phụ","subtitle",layer.composition?.subtitle || "",'maxlength="100"')+
    input("Màu tiêu đề","color",layer.color,"","color")+
    '<details><summary>Bố cục và chuyển động</summary><label class="field">Tham số thiết kế (JSON)'+
    '<textarea name="compositionStyle" rows="6" placeholder="{&quot;x&quot;:50,&quot;y&quot;:70,&quot;titleSize&quot;:7}">'+
    escape(layer.composition?.style ? JSON.stringify(layer.composition.style,null,2) : "")+'</textarea></label></details>'+
    '<label class="checkbox"><input name="transparent" type="checkbox" '+(layer.composition?.transparent ? "checked" : "")+'> Nền trong suốt, giữ hình bên dưới</label>'+
    input("Bắt đầu (giây)","at",layer.at,'required min="0" max="'+length+'" step="any"',"number")+
    input("Kết thúc (giây)","end",layer.end,'required min="1" max="'+length+'" step="any"',"number"),
    cancelButton()+(postLayer ? button("Gỡ lớp","post-remove",{value:postLayer.id,small:true}) : "")+
    submitButton("Lưu composition"),"post-composition");
}

function postSplit() {
  const id = postCurrent()?.id;
  const entry = state.project.timeline.entries.find(item=>item.id===id);
  const source = selector("#post-source");
  if (!entry) return;
  const shot = postCurrent();
  const take = chosen(shot);
  const start = shot.trim?.[0] || 0;
  const end = shot.trim?.[1] ?? take.seconds;
  const offset = postPlayhead-entry.start/state.project.timeline.fps;
  const time = source?.currentTime || (start+offset*(shot.finish?.speed ?? 1));
  if (time-start<.2 || end-time<.2) {
    toast("Đặt đầu phát bên trong clip, cách mỗi đầu ít nhất 0,2 giây.",true);
    return;
  }
  return postEdit([{action:"split",id,start:time}]);
}

function postResize(event, drag) {
  const control = event.target.closest("[data-post-resize]");
  if (!control) return;
  const side = control.dataset.postResize;
  const stage = control.closest(".post-stage");
  const set = width => {
    const max = Math.max(150,Math.min(430,stage.clientWidth-postPanels[side==="left" ? "right" : "left"]-250));
    postPanels[side] = Math.min(max,Math.max(150,Math.round(width)));
    stage.style.setProperty("--post-"+side,postPanels[side]+"px");
    control.setAttribute("aria-valuenow",postPanels[side]);
  };
  if (!drag) {
    if (!["ArrowLeft","ArrowRight"].includes(event.key)) return;
    event.preventDefault();
    set(postPanels[side]+(event.key==="ArrowRight" ? 16 : -16)*(side==="left" ? 1 : -1));
    return;
  }
  const start = event.clientX;
  const width = postPanels[side];
  control.setPointerCapture(event.pointerId);
  const move = next => set(width+(next.clientX-start)*(side==="left" ? 1 : -1));
  control.addEventListener("pointermove",move);
  control.addEventListener("lostpointercapture",()=>control.removeEventListener("pointermove",move),{once:true});
}
document.addEventListener("pointerdown",event=>postResize(event,true));
document.addEventListener("keydown",event=>postResize(event,false));

function postTrimHandle(event, pointer) {
  const handle = event.target.closest("[data-trim-edge]");
  if (!handle || working()) return;
  const p = state.project;
  const shot = p.shots.find(item=>item.id===handle.dataset.trimShot);
  const take = chosen(shot);
  const fps = p.timeline.fps;
  const edge = handle.dataset.trimEdge;
  const current = shot.trim || [0,take.seconds];
  const speed = shot.finish?.speed ?? 1;
  const change = delta => {
    const min = edge==="in" ? 0 : current[0]+.2;
    const max = edge==="in" ? current[1]-.2 : take.seconds;
    const from = current[edge==="in" ? 0 : 1];
    const next = Math.max(min,Math.min(max,Math.round((from+delta)*fps)/fps));
    return edge==="in" ? [next,current[1]] : [current[0],next];
  };
  const commit = async ([start,end]) => {
    if (start===current[0] && end===current[1]) return;
    try { await postEdit([{action:"clip",id:shot.id,start,end}]); }
    catch (error) { toast(error.message,true); }
  };
  if (!pointer) {
    if (!["ArrowLeft","ArrowRight"].includes(event.key)) return;
    event.preventDefault();
    const frames = (event.shiftKey ? 5 : 1)*(event.key==="ArrowRight" ? 1 : -1);
    commit(change(frames/fps));
    return;
  }
  const slot = handle.closest(".post-slot");
  const rail = slot.parentElement;
  const secondsPerPixel = p.timeline.frames/fps/rail.getBoundingClientRect().width;
  const initial = event.clientX;
  let pending = current;
  const move = next => {
    pending = change((next.clientX-initial)*secondsPerPixel*speed);
    const delta = (pending[edge==="in" ? 0 : 1]-current[edge==="in" ? 0 : 1])/speed;
    handle.style.transform = "translateX("+(delta/secondsPerPixel)+"px)";
    handle.title = pending.map(time=>time.toFixed(2)).join(" – ");
  };
  handle.setPointerCapture(event.pointerId);
  handle.addEventListener("pointermove",move);
  handle.addEventListener("pointerup",()=>commit(pending),{once:true});
  handle.addEventListener("lostpointercapture",()=>{
    handle.removeEventListener("pointermove",move);
    handle.style.transform="";
  },{once:true});
}
document.addEventListener("pointerdown",event=>postTrimHandle(event,true));
document.addEventListener("keydown",event=>postTrimHandle(event,false));

function postSeek(value, snap = false) {
  const timeline = state.project.timeline;
  const frame = Math.max(0,Math.min(timeline.frames,Math.round(value*timeline.fps)));
  const nearest = timeline.entries.map(entry=>entry.start).reduce((best,start)=>
    Math.abs(start-frame)<Math.abs(best-frame) ? start : best,Infinity);
  postPlayhead = (snap && Math.abs(nearest-frame)<=4 ? nearest : frame)/timeline.fps;
  const player = selector("#post-exact");
  if (player?.readyState) player.currentTime = postPlayhead;
  updatePostHead();
}

function updatePostHead() {
  const rail = selector(".post-rails");
  if (!rail) return;
  const timeline = state.project.timeline;
  rail.style.setProperty("--playhead",Math.min(100,postPlayhead*timeline.fps*100/Math.max(1,timeline.frames))+"%");
  const seek = selector("#post-seek");
  if (seek) seek.value = postPlayhead;
}

function postEdit(edits, undo = false, redo = false) {
  return mutate("/post", {revision:state.project.revision, edits, undo, redo}, "PUT");
}

function saveSharedMix(mix) {
  return state.panel === "post" ? postEdit([{action:"mix",mix}]) : mutate("/audio-mix",mix,"PUT");
}

function postWaveform(pid, path, start, length, loop=false) {
  return '<canvas class="post-waveform" aria-hidden="true" width="160" height="24" hidden data-wave-src="'+
    escape(urlMedia(pid,path))+'" data-start="'+start+'" data-length="'+length+'" data-loop="'+loop+'"></canvas>';
}

async function drawPostWaveforms() {
  const canvases = [...document.querySelectorAll(".post-waveform[hidden]")];
  if (!canvases.length) return;
  const AudioDecoder = window.AudioContext || window.webkitAudioContext;
  if (!AudioDecoder) { toast("Trình duyệt chưa hỗ trợ đọc dạng sóng.",true); return; }
  const audio = new AudioDecoder();
  const button = selector('[data-action="post-waveforms"]');
  if (button) button.disabled=true;
  const buffers = new Map();
  let unavailable = 0;
  try {
    for (const canvas of canvases) {
      const {waveSrc,start,length,loop} = canvas.dataset;
      try {
        if (!buffers.has(waveSrc)) {
          const response = await fetch(waveSrc);
          if (!response.ok || Number(response.headers.get("content-length")) > 50_000_000) throw new Error("Media");
          buffers.set(waveSrc,await audio.decodeAudioData(await response.arrayBuffer()));
        }
        const buffer = buffers.get(waveSrc);
        const samples = buffer.getChannelData(0);
        const ctx = canvas.getContext("2d");
        const middle = canvas.height/2;
        ctx.clearRect(0,0,canvas.width,canvas.height);
        ctx.strokeStyle = getComputedStyle(canvas).color;
        ctx.beginPath();
        for (let x=0; x<canvas.width; x++) {
          const first = Math.floor((Number(start)+Number(length)*x/canvas.width)*buffer.sampleRate);
          const count = Math.max(1,Math.floor(Number(length)*buffer.sampleRate/canvas.width));
          const stride = Math.max(1,Math.floor(count/36));
          let peak = 0;
          for (let i=first;i<first+count;i+=stride) {
            const index = loop==="true" ? i%samples.length : i;
            peak = Math.max(peak,Math.abs(samples[index] || 0));
          }
          ctx.moveTo(x,middle*(1-peak)); ctx.lineTo(x,middle*(1+peak));
        }
        ctx.stroke();
        canvas.hidden=false;
      } catch (_) { unavailable++; }
    }
  } finally {
    await audio.close();
    if (button) button.disabled=false;
  }
  if (unavailable) toast("Không đọc được dạng sóng của "+unavailable+" lớp tiếng.",true);
}

function postView(p) {
  const timeline = p.timeline;
  const total = timeline.frames / timeline.fps;
  const current = p.shots.find(shot => shot.id === state.shot && !shot.omitted) || p.shots.find(shot => !shot.omitted);
  const take = current && chosen(current);
  const rendered = p.exports.findLast(item => item.postId === p.post.id);
  const disabled = working() || (p.mode === "ai" && !p.approved);
  const percent = frames => 100 * frames / Math.max(1, timeline.frames);
  const clip = (start, frames, body) => '<div class="post-slot" style="--start:' + percent(start) + '%;--span:' + percent(frames) + '%">' + body + '</div>';
  const track = (label, items) => '<div class="post-track"><strong>' + label + '</strong><div>' + items + '</div></div>';
  const overlays = p.post.overlays.map(layer => clip(layer.at * timeline.fps,(layer.end-layer.at)*timeline.fps,
    button(layer.kind === "logo" ? "Logo" : layer.text, layer.kind==="composition" ? "post-composition" : "post-layer", {value:layer.id, small:true}))).join("");
  const video = timeline.entries.map(entry => {
    const shot = p.shots.find(item => item.id === entry.id);
    const poster = chosen(shot)?.poster;
    const grips = current?.id===shot.id && !disabled && chosen(shot) ? ["in","out"].map(edge=>
      '<button type="button" class="post-trim" data-trim-edge="'+edge+'" data-trim-shot="'+escape(shot.id)+
      '" aria-label="'+(edge==="in" ? "Trim đầu" : "Trim cuối")+' '+escape(shot.id)+'"><span aria-hidden="true">⋮</span></button>').join("") : "";
    return clip(entry.start,entry.frames,'<button type="button" class="post-shot" draggable="'+(!disabled)+'" data-shot-drag="'+escape(shot.id)+'" data-action="post-shot" data-value="'+escape(shot.id)+'" aria-pressed="'+(current?.id===shot.id)+'">'+(poster ? imageArt(poster) : "")+'<span>'+escape(shot.id+' · '+shot.title)+'</span></button>'+grips);
  }).join("");
  const mix = p.audioMix;
  const rows = Object.entries({speech:"Lời thoại",music:"Nhạc nền",sfx:"SFX"}).map(([role,label]) => track(label,
    mix.tracks.filter(item => item.role === role).map(item => {
      const asset = p.library.find(asset => asset.id === item.asset);
      const start = item.inPoint || 0;
      const end = item.loop ? total : Math.min(total,item.at+Math.max(0,(item.outPoint ?? asset?.seconds ?? 1)-start));
      return clip(item.at*timeline.fps, Math.max(0,end-item.at)*timeline.fps,
        button(asset?.name || label,"edit-track",{value:item.id,small:true,disabled})+
        (asset?.path ? postWaveform(p.id,asset.path,start,end-item.at,item.loop) : ""));
    }).join(""))).join("");
  const takes = (postAssetKind === "" || postAssetKind === "video") ? p.shots.filter(shot=>!shot.omitted && chosen(shot)).map(shot=>{
    const take = chosen(shot);
    return '<button type="button" class="btn ghost small" data-action="post-shot" data-value="'+escape(shot.id)+'">'+
      (take.poster ? imageArt(take.poster) : "")+'<span>'+escape(shot.id+" · "+shot.title)+'</span></button>';
  }).join("") : "";
  const assets = takes+p.library.filter(item=>!postAssetKind || item.kind===postAssetKind).map(item => '<button type="button" class="btn ghost small" data-action="asset-view" data-value="'+escape(item.id)+'" title="'+escape(item.name)+'">'+((item.kind === "image" && item.path) ? imageArt(item.path) : "")+'<span>'+escape(item.name)+'</span></button>').join("");
  const titles = {scale:"Tỷ lệ",speed:"Tốc độ",x:"Vị trí X (%)",y:"Vị trí Y (%)",brightness:"Độ sáng",contrast:"Tương phản",saturation:"Độ bão hòa"};
  const defaults = {scale:1,speed:1,x:0,y:0,brightness:0,contrast:1,saturation:1};
  const ranges = {scale:[.5,2],speed:[.5,2],x:[-40,40],y:[-40,40],brightness:[-.2,.2],contrast:[.5,1.5],saturation:[0,2]};
  const finish = {...defaults,...current?.finish};
  const trim = current?.trim || [0,take?.seconds || 0];
  const numeric = (label,name,value,min,max,step=".01") => input(label,name,value,'required min="'+min+'" max="'+max+'" step="'+step+'"',"number");
  const cue = current?.nativeCue;
  const sourceAudio = take?.audio ? '<details><summary>Native Audio · J-cut / L-cut</summary>'+
    '<label class="checkbox"><input name="native_enabled" type="checkbox" '+(cue ? "checked" : "")+'> Đặt lại tiếng gốc theo mốc riêng</label><div class="post-fields">'+
    numeric("Tiếng bắt đầu từ (giây)","native_start",cue?.start ?? trim[0],0,take.seconds,"any")+
    numeric("Tiếng kết thúc tại (giây)","native_end",cue?.end ?? trim[1],0,take.seconds,"any")+
    numeric("Lệch so với hình (giây)","native_offset",cue?.offset ?? 0,-10,10)+
    numeric("Tiếng vào dần (giây)","native_in",cue?.fadeIn ?? 0,0,5)+
    numeric("Tiếng ra dần (giây)","native_out",cue?.fadeOut ?? 0,0,5)+'</div></details>' : "";
  const nativeEntries = timeline.entries.map(entry=>{
    const shot = p.shots.find(item=>item.id===entry.id);
    if (!chosen(shot)?.audio) return "";
    const cue = shot.nativeCue;
    const start = entry.start+(cue?.offset || 0)*timeline.fps;
    const end = Math.min(timeline.frames,cue ? start+(cue.end-cue.start)*timeline.fps : start+entry.frames);
    return end > Math.max(0,start) ? clip(Math.max(0,start),end-Math.max(0,start),
      button(shot.id+" · "+(shot.sourceVolume ?? mix.sourceVolume)+"%","post-shot",{value:shot.id,small:true})+
      postWaveform(p.id,chosen(shot).path,(cue?.start ?? shot.trim?.[0] ?? 0)+Math.max(0,-start)/timeline.fps,
        cue ? (end-Math.max(0,start))/timeline.fps : (shot.trim?.[1] ?? chosen(shot).seconds)-(shot.trim?.[0] ?? 0))) : "";
  }).join("");
  const controls = take ? '<form id="post-clip"><fieldset '+(disabled ? 'disabled' : '')+'><legend>'+escape(current.id)+'</legend><div class="post-fields">'+
    numeric("Điểm vào","start",trim[0],0,take.seconds,"any")+numeric("Điểm ra","end",trim[1],0,take.seconds,"any")+
    Object.entries(titles).map(([key,title]) => numeric(title,key,finish[key],...ranges[key])).join("")+
    numeric("Tiếng clip (%)","volume",current.sourceVolume ?? 100,0,100,"1")+
    '<label class="field">Hiệu ứng<select name="effect">'+optionList([["none","Không"],["vignette","Tối viền"],["mono","Đen trắng"]],finish.effect || "none")+'</select></label>'+
    '<label class="field">Chuyển cảnh vào<select name="transition">'+optionList(Object.entries(transitions),current.transition?.kind || "cut")+'</select></label>'+
    numeric("Chồng cảnh (giây)","overlap",current.transition?.seconds || .5,0,3)+
    '</div>'+sourceAudio+'<div class="actions">'+submitButton("Lưu góc quay")+
    button("Tách tại đầu phát","post-split",{small:true,disabled})+
    button("Đưa lên trước","post-earlier",{small:true,disabled})+
    '</div></fieldset></form>' : '<p class="hint">Chọn một góc đã có take để chỉnh.</p>';
  const pointer = rendered ? '<label class="post-seek">Vị trí phát <input id="post-seek" type="range" min="0" max="'+rendered.seconds+'" step="'+(1/timeline.fps)+'" value="0"></label>' : "";
  const chat = fullState.pid === p.id ? fullState.native?.messages || [] : [];
  const requestIndex = chat.findLastIndex(row=>row.role === "user" && row.text.startsWith("Yêu cầu từ bảng Hậu kỳ"));
  const summary = p.postAgentLast;
  const reply = summary ? "Preview "+summary.export+" · "+summary.model+" · "+summary.thinking+
    "\n"+(summary.qc==="visual" ? (summary.findings || "Đã kiểm tra khung hình.") : "Đã kiểm tra kỹ thuật.") :
    requestIndex >= 0 && chat[requestIndex+1]?.role === "assistant" ? chat[requestIndex+1].text : "";
  const exact = rendered ? '<video id="post-exact" controls playsinline preload="metadata" aria-label="Bản dựng MP4" src="'+urlMedia(p.id,rendered.path)+'"></video>' : "";
  const ai = '<section class="post-ai"><form id="post-ai"><label class="field">Yêu cầu chỉnh bản dựng<textarea name="prompt" required minlength="2" maxlength="3000" rows="3"></textarea></label>'+
    '<label class="field">Model hậu kỳ<select name="post_model">'+optionList([["gemini-3.8-flash","Gemini 3.8 Flash"],["gemini-3.5-flash","Gemini 3.5 Flash"],["gemini-3.5-flash-lite","Gemini 3.5 Flash-Lite"]],p.postAgent?.model || "gemini-3.8-flash")+'</select></label>'+
    '<label class="field">Mức suy luận<select name="post_thinking">'+optionList([["LOW","Thấp"],["MEDIUM","Vừa"],["HIGH","Cao"]],p.postAgent?.thinking || "MEDIUM")+'</select></label>'+
    '<label class="checkbox"><input type="checkbox" name="allow_media_review"> Cho phép AI xem media thực tế · có thể phát sinh phí model</label>'+
    '<button class="btn primary" type="submit" '+(disabled ? 'disabled' : '')+'>Gửi Agent</button></form>'+
    (reply ? '<details><summary>Phản hồi gần nhất</summary><p class="post-reply">'+escape(reply)+'</p></details>' : "")+
    '<a href="#" data-action="panel" data-value="production">Lịch sử Agent</a></section>';
  const paneButton = (label,value,action,selected) => '<button type="button" class="btn ghost small" aria-pressed="'+
    (selected===value)+'" data-action="'+action+'" data-value="'+value+'">'+label+'</button>';
  const leftTabs = [["Tài nguyên","Media"],["Chữ","Text"],["Chuyển cảnh","Transition"],["Hiệu ứng","Effects"]]
    .map(([label,value])=>paneButton(label,value,"post-library-pane",postLibraryPane)).join("");
  const separator = side=>'<div class="post-resize" role="separator" tabindex="0" aria-orientation="vertical" aria-label="Đổi chiều rộng bảng '+
    (side==="left" ? "trái" : "phải")+'" aria-valuemin="150" aria-valuemax="430" aria-valuenow="'+postPanels[side]+'" data-post-resize="'+side+'"></div>';
  const libraryAssets = '<label class="field">Loại tài nguyên<select id="post-media-filter">'+optionList([["","Tất cả"],["image","Hình ảnh"],["video","Video"],["audio","Âm thanh"]],postAssetKind)+'</select></label>'+
    (assets || '<p class="hint">Chưa có tệp bổ sung.</p>');
  const libraryTools = '<div class="post-library-tools">'+(postLibraryPane==="Text" ?
    button("Thêm chữ / CTA / logo","post-layer",{small:true,disabled})+
    button("Thêm composition","post-composition",{small:true,disabled:disabled || total<1}) :
    button(postLibraryPane==="Transition" ? "Chỉnh chuyển cảnh clip" : "Chỉnh hiệu ứng clip","post-inspect-field",
      {value:postLibraryPane==="Transition" ? "transition" : "effect",small:true,disabled:disabled || !take}))+'</div>';
  return '<section class="post-workspace"><header class="section-head"><h2>Hậu kỳ</h2><div class="actions">'+
    button("Hoàn tác","post-undo",{disabled:disabled || !p.post.canUndo})+
    button("Làm lại","post-redo",{disabled:disabled || !p.post.canRedo})+
    button("Mở AI hậu kỳ","post-inspector-pane",{value:"ai",kind:"secondary"})+
    button("Xem trước bản dựng","post-preview",{kind:"primary",disabled:disabled || !timeline.entries.length})+
    (rendered ? '<a class="btn secondary" href="'+urlMedia(p.id,rendered.path)+'" download>Tải MP4</a>' : "")+
    '</div></header><div class="post-stage" style="--post-left:'+postPanels.left+'px;--post-right:'+postPanels.right+'px"><section class="panel post-assets">'+
    '<div class="post-tabs" aria-label="Công cụ hậu kỳ">'+leftTabs+'</div>'+
    (postLibraryPane==="Media" ? button("Nhập tệp","upload",{small:true,disabled})+libraryAssets : libraryTools)+'</section>'+
    separator("left")+'<section class="panel post-screen"><h3>'+ (rendered ? "Preview bản dựng" : "Preview take nguồn")+'</h3>'+
    (exact || (take ? '<video id="post-source" controls playsinline preload="metadata" aria-label="Take nguồn" src="'+urlMedia(p.id,take.path)+'"></video>' : '<p class="hint">Chưa có take để xem.</p>'))+
    (rendered ? '<div class="actions">'+button("Khung trước","post-frame",{value:"-1",small:true})+button("Khung sau","post-frame",{value:"1",small:true})+'</div>' : "")+
    (rendered && take ? '<details><summary>Take nguồn để đặt điểm tách</summary><video id="post-source" controls playsinline preload="metadata" aria-label="Take nguồn" src="'+urlMedia(p.id,take.path)+'"></video></details>' : "")+
    (rendered ? "" : '<p class="hint">Bấm Xem trước bản dựng để render các lớp, màu và âm thanh đang lưu.</p>')+
    '</section>'+separator("right")+'<section class="panel post-properties"><div class="post-tabs">'+
    paneButton("Thuộc tính","inspector","post-inspector-pane",postInspectorPane)+
    paneButton("AI hậu kỳ","ai","post-inspector-pane",postInspectorPane)+'</div>'+
    '<div class="post-inspector-body">'+(postInspectorPane==="ai" ? ai : controls)+'</div></section></div>'+
    '<section class="panel post-timeline"><header class="section-head"><h3>Timeline <small>'+fmtTime(total)+'</small></h3><div class="actions">'+
    button("Thêm chữ / CTA / logo","post-layer",{small:true,disabled})+
    button("Dạng sóng âm","post-waveforms",{small:true})+
    button("Phối âm","mix-settings",{small:true,disabled})+
    button("Thêm lớp tiếng","new-track",{small:true,disabled:disabled || !p.library.some(item=>item.kind==="audio")})+
    '</div></header>'+pointer+'<div class="actions"><label>Thu phóng <select id="post-scale">'+optionList([["1","100%"],["2","200%"],["4","400%"]],String(postScale))+'</select></label>'+
    '<label class="checkbox"><input id="post-snap" type="checkbox" '+(postSnap ? "checked" : "")+'> Bám đầu clip</label></div>'+
    '<div class="post-scroll"><div class="post-rails" style="--zoom:'+postScale+';--playhead:'+Math.min(100,postPlayhead*100/Math.max(.001,total))+'%">'+
    track("Thời gian",'<div class="post-ruler" data-post-ruler>'+Array.from({length:5},(_,i)=>'<span style="left:'+i*25+'%">'+fmtTime(total*i/4)+'</span>').join("")+'</div>')+
    track("Chữ / logo",overlays)+track("Video",video)+track("Native Audio",nativeEntries)+rows+'</div></div>'+
    '</section></section>';
}

function postLayerDialog(id) {
  const p = state.project;
  postLayer = p.post.overlays.find(item => item.id === id) || null;
  const item = postLayer || {kind:"cta",text:"",at:0,end:p.timeline.frames/p.timeline.fps,x:50,y:80,size:6};
  const logos = p.library.filter(asset=>asset.role==="logo").map(asset=>[asset.id,asset.name]);
  const number = (label,key,min,max) => input(label,key,item[key],'step="any" min="'+min+'" max="'+max+'" required',"number");
  showDialog(postLayer ? "Sửa lớp hình" : "Thêm lớp hình", '<label class="field">Loại lớp<select name="kind">'+
    optionList([["text","Chữ"],["cta","CTA"],["logo","Logo"]],item.kind)+'</select></label>'+
    input("Nội dung chữ / CTA","text",item.text,'maxlength="150"')+
    '<label class="field">Tệp logo<select name="asset">'+optionList([["","Chọn logo"],...logos],item.asset || "")+'</select></label>'+
    number("Bắt đầu (giây)","at",0,item.end > p.timeline.frames/p.timeline.fps ? item.end : p.timeline.frames/p.timeline.fps)+
    number("Kết thúc (giây)","end",.2,p.timeline.frames/p.timeline.fps+.001)+
    number("Vị trí X (%)","x",0,100)+number("Vị trí Y (%)","y",0,100)+number("Cỡ (%)","size",2,30)+
    '<label class="field">Kiểu chữ<select name="font">'+optionList([["sans","Sans"],["serif","Serif"]],item.font || "sans")+'</select></label>'+
    input("Màu chữ","color",item.color || "#ffffff","","color")+
    '<label class="field">Nền chữ<select name="treatment">'+optionList([["default","Mặc định"],["clean","Không nền"],["panel","Nền chữ"]],item.treatment || "default")+'</select></label>'+
    '<label class="field">Mặt nạ logo<select name="mask">'+optionList([["none","Không"],["rounded","Bo góc"]],item.mask || "none")+'</select></label>'+
    input("Hiện dần (giây)","fadeIn",item.fadeIn || 0,'min="0" max="5" step=".01" required',"number")+
    input("Mờ dần (giây)","fadeOut",item.fadeOut || 0,'min="0" max="5" step=".01" required',"number")+
    '<details><summary>Keyframe vị trí</summary><p class="hint">Mỗi dòng: giây từ đầu lớp, X%, Y%, easing (linear hoặc ease-in-out).</p><label class="field">Keyframe<textarea name="keyframes" rows="3">'+
    escape((item.keyframes || []).map(frame=>[frame.at,frame.x,frame.y,frame.easing].join(", ")).join("\n"))+'</textarea></label></details>',
    cancelButton()+(postLayer ? button("Gỡ lớp","post-remove",{value:postLayer.id,small:true}) : "")+submitButton("Lưu lớp"),"post-layer");
}

function postCurrent() {
  return state.project.shots.find(shot => shot.id===state.shot && !shot.omitted) || state.project.shots.find(shot=>!shot.omitted);
}

document.addEventListener("submit", async event => {
  const form = event.target;
  if (!["post-clip","post-ai"].includes(form.id)) return;
  event.preventDefault();
  if (working()) return;
  const data = Object.fromEntries(new FormData(form));
  const submit = event.submitter;
  submit.disabled = true;
  try {
    if (form.id === "post-ai") {
      await startJob("/full/agent",{allow_media_review:Boolean(data.allow_media_review),post_model:data.post_model,post_thinking:data.post_thinking,prompt:"Yêu cầu từ bảng Hậu kỳ của Xưởng. Chỉnh bản dựng hiện tại bằng công cụ edit_post_timeline. Dùng các take sẵn có và giữ nội dung đã duyệt. Yêu cầu: "+data.prompt});
    } else {
      const finish = Object.fromEntries(["speed","scale","x","y","contrast","brightness","saturation"].map(key=>[key,Number(data[key])]));
      const native = data.native_enabled ? {start:Number(data.native_start),end:Number(data.native_end),
        offset:Number(data.native_offset),fadeIn:Number(data.native_in),fadeOut:Number(data.native_out)} : null;
      await postEdit([{action:"clip",id:postCurrent().id,start:Number(data.start),end:Number(data.end),native,
        volume:Number(data.volume),transition:data.transition,overlap:Number(data.overlap),finish:{...finish,effect:data.effect}}]);
      toast("Đã lưu góc quay");
    }
  } catch (error) { toast(error.message,true); }
  finally { submit.disabled = false; }
});

document.addEventListener("input", event => {
  if (event.target.id === "post-seek") postSeek(Number(event.target.value),postSnap);
});
document.addEventListener("change",event=>{
  if (event.target.id === "post-media-filter") { postAssetKind=event.target.value; render(); }
  if (event.target.id === "post-scale") {
    postScale=Number(event.target.value);
    selector(".post-rails")?.style.setProperty("--zoom",postScale);
  }
  if (event.target.id === "post-snap") postSnap=event.target.checked;
});
document.addEventListener("click",event=>{
  const ruler=event.target.closest("[data-post-ruler]");
  if (!ruler) return;
  const bounds=ruler.getBoundingClientRect();
  const timeline=state.project.timeline;
  postSeek((event.clientX-bounds.left)/bounds.width*timeline.frames/timeline.fps,postSnap);
});
document.addEventListener("timeupdate", event => {
  if (event.target.id === "post-exact") {
    postPlayhead = event.target.currentTime;
    updatePostHead();
  }
}, true);

document.addEventListener("dragstart", event => {
  const card = event.target.closest("[data-shot-drag]");
  if (card && !working()) event.dataTransfer.setData("text/plain", card.dataset.shotDrag);
});
document.addEventListener("dragover", event => {
  if (event.target.closest("[data-shot-drag]") && !working()) event.preventDefault();
});
document.addEventListener("drop", async event => {
  const target = event.target.closest("[data-shot-drag]");
  if (!target || working()) return;
  event.preventDefault();
  const id = event.dataTransfer.getData("text/plain");
  const shots = state.project.timeline.entries;
  const index = shots.findIndex(shot=>shot.id===target.dataset.shotDrag);
  const bounds = target.getBoundingClientRect();
  const before = event.clientX > bounds.left + bounds.width/2 ? shots[index+1]?.id || null : target.dataset.shotDrag;
  if (!shots.some(shot=>shot.id===id) || id === before) return;
  try { await postEdit([{action:"move",id,before}]); }
  catch (error) { toast(error.message,true); }
});
