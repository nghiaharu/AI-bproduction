import {copyFile, mkdir, readFile, writeFile} from 'node:fs/promises';
import {createRequire} from 'node:module';
import {join, dirname} from 'node:path';
import {pathToFileURL} from 'node:url';
import {execFileSync} from 'node:child_process';

const [root, jobPath, output] = process.argv.slice(2);
const {module, title, subtitle, color, width, height, fps, frames, browser, transparent, style} =
  JSON.parse(await readFile(jobPath, 'utf8'));
const library = join(root,'production','post');
const require = createRequire(join(root,'package.json'));
const work = dirname(output);
const remotion = ['professional-title','custom-remotion','text-reveal-stagger'].includes(module);
const libraryReveal = module === 'text-reveal-stagger';
const custom = module.startsWith('custom-') || Boolean(style) && !libraryReveal;
const look = {align:'left',x:50,y:70,width:76,titleSize:7,bodySize:3.6,gap:2,weight:700,font:'sans',
  entrance:'rise',duration:.5,stagger:.14,easing:'ease-out',backdrop:'scrim',...style};
const font = {sans:'Arial, sans-serif',serif:'Georgia, serif',mono:'Consolas, monospace'}[look.font];
const x = Math.max(look.width/2+3,Math.min(97-look.width/2,look.x));
const background = look.backdrop==='panel' ? 'rgba(14,19,22,.78)' : 'transparent';
const design = {position:'absolute',left:x+'%',top:look.y+'%',width:look.width+'%',transform:'translate(-50%,-50%)',
  boxSizing:'border-box',textAlign:look.align,fontFamily:font,color,background,
  padding:look.backdrop==='panel'?width*.035:0,borderRadius:width*.015,
  textShadow:look.backdrop==='none'?'none':'0 2px 10px rgba(0,0,0,.85)'};
const scrim = look.backdrop==='scrim'
  ? `linear-gradient(180deg,transparent ${Math.max(0,look.y-26)}%,rgba(12,14,15,.65) ${look.y}%,rgba(12,14,15,.42))`
  : 'transparent';
const headingStyle = {fontSize:width*look.titleSize/100,fontWeight:look.weight,lineHeight:1.12,margin:0,overflowWrap:'anywhere'};
const subStyle = {fontSize:width*look.bodySize/100,lineHeight:1.25,margin:`${width*look.gap/100}px 0 0`,overflowWrap:'anywhere'};
const safeData = value => JSON.stringify(value).replaceAll('<','\\u003c');
if (remotion) {
  const {bundle} = require('@remotion/bundler');
  const {selectComposition, renderMedia} = require('@remotion/renderer');
  const {catalog} = await import(pathToFileURL(join(library,'catalog.mjs')).href);
  const id = libraryReveal ? 'TextRevealStagger' : 'ProfessionalTypography';
  const assetDir = join(work,'public');
  await mkdir(assetDir,{recursive:true});
  const defaults = catalog[id];
  let entryPoint = join(library,'remotion','index.jsx');
  if (custom) {
    entryPoint = join(work,'typed-graphic.jsx');
    const props = {look,design,headingStyle,subStyle,scrim,title,subtitle,transparent};
    await writeFile(entryPoint,`import React from 'react';
import {AbsoluteFill,Composition,registerRoot,useCurrentFrame,useVideoConfig} from 'remotion';
const data=${safeData(props)};
function Graphic(){
  const frame=useCurrentFrame(); const {fps}=useVideoConfig();
  const motion = index=>{
    let p=Math.min(1,Math.max(0,(frame/fps-index*data.look.stagger)/data.look.duration));
    if(data.look.easing==="ease-out") p=1-(1-p)**3;
    if(data.look.easing==="ease-in-out") p=p*p*(3-2*p);
    if(data.look.entrance==="none") return {};
    if(data.look.entrance==="reveal") return {clipPath:"inset(0 "+(100-100*p)+"% 0 0)"};
    return {opacity:p,transform:data.look.entrance==="rise"?"translateY("+((1-p)*22)+"px)":undefined};
  };
  return <AbsoluteFill style={{background:data.transparent?data.scrim:"#141b22"}}>
    <section style={data.design}><h1 style={{...data.headingStyle,...motion(0)}}>{data.title}</h1>
    {data.subtitle && <p style={{...data.subStyle,...motion(1)}}>{data.subtitle}</p>}</section>
  </AbsoluteFill>;
}
registerRoot(()=> <Composition id="ProfessionalTypography" component={Graphic} width={${width}} height={${height}}
 fps={${fps}} durationInFrames={${frames}}/>);`);
  } else if (transparent) {
    const scenes = join(library,'remotion','scenes.jsx').replaceAll('\\','/');
    entryPoint = join(work,'transparent.jsx');
    await writeFile(entryPoint,`import React from 'react';
import {Composition, registerRoot} from 'remotion';
import {TimelineScene} from ${JSON.stringify(scenes)};
const Graphic = props => <div id="workshop-graphic"><style>{
  '#workshop-graphic > div{background:transparent!important}' +
  '#workshop-graphic h1{text-shadow:0 2px 9px #181411;font-size:7.1cqw!important}' +
  '#workshop-graphic section p:last-child{font-size:4cqw!important;text-shadow:0 2px 8px #181411}' +
  '#workshop-graphic section{translate:0 18cqw}'
}</style><TimelineScene {...props}/></div>;
registerRoot(() => <Composition id="${id}" component={Graphic} width={${width}} height={${height}}
  fps={${fps}} durationInFrames={${frames}} defaultProps={${JSON.stringify({id,input:defaults})}}/>);`);
  }
  const serveUrl = await bundle({entryPoint,outDir:join(work,'bundle'),publicDir:assetDir,webpackOverride: config=>({
    ...config,resolve:{...config.resolve,modules:[join(root,'node_modules'),...(config.resolve?.modules || [])]},
  })});
  const copy = libraryReveal ? {lines:[title,subtitle].filter(Boolean),delay:look.stagger,reveal:look.duration}
                             : {title,body:subtitle,eyebrow:'',maxWidth:95};
  const inputProps = {id,input:{...defaults,...copy,theme:{...defaults.theme,foreground:color}}};
  const opts = {serveUrl,inputProps,browserExecutable:browser,chromeMode:'chrome-for-testing'};
  const composition = await selectComposition({...opts,id});
  const encoding = transparent ? {codec:'prores',proResProfile:'4444',pixelFormat:'yuva444p10le',imageFormat:'png'} : {codec:'h264'};
  await renderMedia({...opts,...encoding,composition:{...composition,width,height,fps,durationInFrames:frames},
    concurrency:1,muted:true,outputLocation:output});
} else if (module === 'editorial-stagger' || module === 'custom-hyperframes') {
  const source = join(library,'hyperframes');
  const htmlEscape = text => text.replaceAll('&','&amp;').replaceAll('<','&lt;').replaceAll('>','&gt;');
  const seconds = frames/fps;
  const stage = join(work,'editorial');
  await mkdir(join(stage,'vendor'),{recursive:true});
  await copyFile(join(source,'timeline.js'),join(stage,'timeline.js'));
  await copyFile(require.resolve('gsap/dist/gsap.min.js'),join(stage,'vendor','gsap.min.js'));
  const template = await readFile(join(source,'index.html'),'utf8');
  const html = template.replace(/<html[^]*?<head>/,'<html lang="vi"><head>')
    .replaceAll('data-duration="4"',`data-duration="${seconds}"`)
    .replace('data-width="960"',`data-width="${width}"`).replace('data-height="540"',`data-height="${height}"`)
    .replace('<div class="image"></div>','').replace(/<p id="eyebrow"[^]*?<\/p>/,'')
    .replace('Một chi tiết đúng',()=>htmlEscape(title)).replace('Đủ để đổi điểm nhìn',()=>htmlEscape(subtitle))
    .replace('</style>',`${transparent?'html,body{background:transparent}.scrim{background:linear-gradient(0deg,#161716b0 0%,#16171666 29%,transparent 56%)}':''}
      .position-copy {left:10%;right:12%} h1 {color:${color};top:${transparent?58:38}%;font-size:${Math.round(Math.min(width,height)*.073)}px}
      .subtitle {top:${transparent?75:55}%;font-size:${Math.round(Math.min(width,height)*.040)}px}
      ${transparent?'h1,.subtitle{text-shadow:0 2px 9px #181411}':''}</style>`);
  const css = object=>Object.entries(object).map(([key,value])=>key.replace(/[A-Z]/g,c=>'-'+c.toLowerCase())+':'+
    (typeof value==='number' && ['fontSize','padding','borderRadius'].includes(key)?value+'px':value)).join(';');
  const motion = look.entrance==='rise'?{opacity:0,y:22}:look.entrance==='reveal'?{clipPath:'inset(0 100% 0 0)'}:{opacity:0};
  const target = look.entrance==='reveal'?{clipPath:'inset(0 0% 0 0)'}:{opacity:1,y:0};
  const ease = {'linear':'none','ease-out':'power2.out','ease-in-out':'power2.inOut'}[look.easing];
  const authored = `<!doctype html><html lang="vi"><head><meta charset="utf-8"><style>
  html,body{margin:0;background:${transparent?'transparent':'#141b22'}}
  #art{overflow:hidden;position:relative;background:${scrim}}
  .position{${css(design)}} h1{${css(headingStyle)}} p{${css(subStyle)}}
  </style></head><body>
  <main id="art" data-composition-id="art" data-width="${width}" data-height="${height}" data-start="0" data-duration="${seconds}" data-fps="${fps}">
  <section id="copy" class="position clip" data-start="0" data-duration="${seconds}" data-track-index="0">
  <h1>${htmlEscape(title)}</h1>${subtitle?'<p>'+htmlEscape(subtitle)+'</p>':''}</section></main>
  <script src="vendor/gsap.min.js"></script><script>
  const tl=gsap.timeline({paused:true});tl.to({}, {duration:${seconds}},0);
  const nodes=[...document.querySelectorAll('#copy h1,#copy p')];
  if(${JSON.stringify(look.entrance)}!=="none"){
    nodes.forEach((node,i)=>tl.fromTo(node,${safeData(motion)},
      {...${safeData(target)},ease:${JSON.stringify(ease)},duration:${look.duration}},i*${look.stagger}));
  }window.__timelines={art:tl};
  </script></body></html>`;
  await writeFile(join(stage,'index.html'),custom?authored:html);
  const cli = join(root,'node_modules','hyperframes','bin','hyperframes.mjs');
  const env = {...process.env,HYPERFRAMES_BROWSER_PATH:browser,HYPERFRAMES_CHROME_SANDBOX:'1',
    HYPERFRAMES_NO_TELEMETRY:'1',DO_NOT_TRACK:'1',HYPERFRAMES_CACHE_DIR:join(work,'cache'),
    HYPERFRAMES_CONFIG_DIR:join(work,'config')};
  for (const args of [['lint',stage],['render',stage,'--fps',String(fps),...(transparent?['--format','mov']:[]),'-o',output]]) {
    execFileSync(process.execPath,[cli,...args],{env,stdio:['ignore','pipe','inherit'],timeout:150_000,windowsHide:true});
  }
} else {
  throw new Error('Unknown Production Library module');
}
