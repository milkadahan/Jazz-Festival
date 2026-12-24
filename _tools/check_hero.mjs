// Hero check at phone + desktop sizes. Usage: node _tools/check_hero.mjs <output folder> [url]
// Default url needs a server from the repo root: python3 -m http.server 8791
import {spawn} from 'child_process'; import fs from 'fs';
const S=process.argv[2], base=process.argv[3]||'http://localhost:8791/winter/index.html';
const c=spawn('/Applications/Google Chrome.app/Contents/MacOS/Google Chrome',['--headless=new','--remote-debugging-port=9333','--user-data-dir='+S+'/prof','--hide-scrollbars','--autoplay-policy=no-user-gesture-required','about:blank'],{stdio:'ignore'});
const z=t=>new Promise(r=>setTimeout(r,t)); let t;
for(let i=0;i<40&&!t;i++){await z(300);try{t=(await(await fetch('http://127.0.0.1:9333/json')).json()).find(x=>x.type=='page')}catch{}}
const ws=new WebSocket(t.webSocketDebuggerUrl); await new Promise(r=>ws.onopen=r); let n=0,p={};
ws.onmessage=m=>{m=JSON.parse(m.data);if(p[m.id])p[m.id](m.result)}; const q=(method,params={})=>new Promise(r=>{p[++n]=r;ws.send(JSON.stringify({id:n,method,params}))});
const size=(w,h,m)=>q('Emulation.setDeviceMetricsOverride',{width:w,height:h,deviceScaleFactor:m?2:1,mobile:m});
const info=async()=>(await q('Runtime.evaluate',{returnByValue:true,expression:`(()=>{const b=s=>{const r=document.querySelector(s).getBoundingClientRect();return [r.x,r.y,r.width,r.height].map(Math.round)};const v=document.querySelector('.hero-bg-video');return JSON.stringify({src:v.currentSrc.split('/').pop(),paused:v.paused,frame:b('.hero-image-frame'),logo:b('.hero-main-logo'),card:b('.hero-content'),sw:document.documentElement.scrollWidth})})()`})).result.value;
const shot=async f=>fs.writeFileSync(S+'/'+f,Buffer.from((await q('Page.captureScreenshot',{format:'png'})).data,'base64'));
for(const [w,h] of [[390,844],[375,667],[430,932],[360,640],[1440,900]]){await size(w,h,w<800);await q('Page.navigate',{url:base+'?'+w});await z(4000);console.log(w,h,await info());await shot(`s${w}.png`)}
await size(390,844,false);await z(3000);console.log('resized',await info());
ws.close();c.kill();process.exit();
