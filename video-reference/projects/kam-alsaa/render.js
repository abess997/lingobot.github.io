// node render.js stills 0,1.5,...  |  node render.js video out.mp4
const {chromium}=require('playwright'),{spawn}=require('child_process'),path=require('path'),fs=require('fs');
(async()=>{const[,,mode,arg]=process.argv,FPS=30;const b=await chromium.launch();
const open=async()=>{const p=await b.newPage({viewport:{width:1080,height:1920}});p.on('pageerror',e=>console.error(e));await p.goto('file://'+path.join(__dirname,'index.html'));await p.evaluate(async()=>{await Promise.all([document.fonts.load('800 50px A','م'),document.fonts.load('800 50px A','3')]);await document.fonts.ready;fit()});return p};
const shot=async(p,t)=>{await p.evaluate(t=>render(t),t);return p.screenshot({type:'jpeg',quality:95})};
if(mode==='stills'){const p=await open();fs.mkdirSync('/tmp/st',{recursive:true});for(const t of arg.split(','))fs.writeFileSync(`/tmp/st/${(+t).toFixed(2).padStart(5,'0')}.jpg`,await shot(p,+t))}
else{const pages=await Promise.all([0,1,2].map(open)),n=Math.round(await pages[0].evaluate('DUR')*FPS);
const ff=spawn('ffmpeg',['-y','-loglevel','error','-f','image2pipe','-c:v','mjpeg','-r',FPS,'-i','-','-vf','scale=in_range=full:in_color_matrix=bt601:out_range=tv:out_color_matrix=bt709,format=yuv420p','-c:v','libx264','-crf','16','-preset','medium','-colorspace','bt709','-color_primaries','bt709','-color_trc','bt709',arg],{stdio:['pipe','inherit','inherit']});
for(let i=0;i<n;i+=3){const fs3=await Promise.all(pages.map((p,k)=>i+k<n?shot(p,(i+k)/FPS):null));for(const f of fs3)if(f&&!ff.stdin.write(f))await new Promise(r=>ff.stdin.once('drain',r))}
ff.stdin.end();await new Promise(r=>ff.on('close',r))}
await b.close()})();
