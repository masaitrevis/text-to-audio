'use strict';
const $ = id => document.getElementById(id);
const show = (id, visible) => { $(id).hidden = !visible; };
let id, timer, last, current, pending = false, cast = {}, refreshTimer, clipRequested;
const voiceName = v=>names[v]||v[3].toUpperCase()+v.slice(4)+' · '+(v[0]==='a'?'US':'UK');
const face = (v,seat)=>'/api/presenter/'+v+'/'+seat;
function previewCast(key){
  const image=$(key+'Image'), v=$(key).value;
  image.src=face(v,key.slice(-1));
  image.alt=cast[v]+' presenter';
}
function drawCast(cfg){
  $('cast').replaceChildren();
  for(const seat of cfg.mode==='book'?['A']:['A','B']){
    const v=cfg['voice'+seat], row=document.createElement('div');
    const img=document.createElement('img');
    img.src=face(v,seat);img.className='portrait';img.alt=cast[v]+' presenter';
    row.append(img,voiceName(v));$('cast').append(row);
  }
  show('cast',$('style').value==='hosts');
}
const project = () => '/api/projects/' + id;
const file = name => '/files/' + id + '/' + name;
const names = {slt:'SLT · US',rms:'RMS · US',awb:'AWB · Scottish',kal16:'Kal · 16 kHz',kal:'Kal · 8 kHz'};
const descriptions = {
  book:'Read the reviewed script in order at its natural length. No time limit.',
  reading:'Two voices alternate between passages selected across the book. No AI account needed.',
  ollama:'A private two-host draft on the studio server. Start with a one-minute test. A full episode can take hours. Check facts and dialogue before recording.',
  openai:'A two-host discussion. The book is sent to OpenAI for analysis and scripting. API charges apply.'
};
function notice(message=''){
  $('notice').textContent = message;
  show('notice',!!message);
  if(message) $('notice').scrollIntoView({block:'nearest'});
}
async function api(url, options={}){
  const result = await fetch(url,{...options,headers:{'X-Studio':'1',...options.headers}});
  if(!result.ok){
    if(result.status===401){location.reload();throw new Error('Sign in required.');}
    const detail = (await result.json().catch(()=>({}))).detail;
    throw new Error(Array.isArray(detail)?detail[0].msg:detail || 'Request failed. Check the local server.');
  }
  return result.json();
}
function choices(){
  const mode = $('mode').value, art = $('art').value==='true';
  show('second',mode!=='book');
  show('minutesLabel',mode!=='book');
  $('description').textContent=descriptions[mode];
  $('role').textContent=mode==='book'?'Narrator':'Host A';
  show('direction',art);
  $('artInfo').textContent=$('art').value==='cast'?'A square cover with the same presenters as the video.':art?'OpenAI receives the title and art direction. Image generation incurs API charges.':'Square cover art and waveform videos. Add an OpenAI API key on the server to enable AI covers.';
}
async function library(){
  const data = await api('/api');
  show('logout',data.secured);
  $('library').replaceChildren(new Option('My projects',''),...data.projects.map(p=>new Option(p.title,p.id)));
  $('library').value=id||'';
  $('cloud').disabled=$('aiArt').disabled=!data.cloud;
  $('localAI').disabled=!data.localAI;
  cast=data.presenters;
  if(!$('voiceA').options.length){
    for(const key of ['voiceA','voiceB','takeA','takeB']){
      for(const v of data.voices) $(key).add(new Option(voiceName(v)+' · '+cast[v],v));
    }
    $('voiceB').selectedIndex=1;
    $('takeB').selectedIndex=1;
    for(const key of ['voiceA','voiceB','takeA','takeB']){
      $(key).onchange=()=>previewCast(key);previewCast(key);
    }
    $('takeDelivery').replaceChildren(...Array.from($('delivery').options,o=>o.cloneNode(true)));
    for(const el of ['deliveryLabel','takeDeliveryLabel'])show(el,data.voices.includes('af_heart'));
  }
  choices();
}
function count(){
  $('wordcount').textContent=($('script').value.match(/\S+/g)||[]).length.toLocaleString()+' words';
}
function clock(t){
  return [Math.floor(t/3600), Math.floor(t/60)%60, Math.floor(t)%60].map(x=>String(x).padStart(2,'0')).join(':');
}
function download(link,name){
  link.href=file(name)+'?download=true';
  link.download=name;
}
function clipNotes(){
  const start=Number($('offset').value), seconds=Number($('length').value);
  const max=Math.min(90,Math.floor((current.duration-start+.00001)*10)/10);
  const valid=$('offset').value!=='' && start>=0 && seconds>=3 && seconds<=max;
  $('clip').disabled=!valid;
  $('length').max=Math.max(3,max);
  $('clipInfo').textContent=!valid?(max<3 || start<0?'Choose a start with at least 3 seconds left.':'Choose 3–'+max+' seconds from this position.'):
    clock(start)+' – '+clock(start+seconds)+(seconds<15?' · Shorts only. Spotify Clips require 15–90 seconds.':' · Spotify Clips and YouTube Shorts');
}
function publish(job){
  $('primaryFiles').replaceChildren();
  show('publish',job.files.includes('episode.mp3'));
  show('longEpisode',job.duration>900);
  const links=[['episode.mp3','Spotify audio'],['episode-hosts.mp4','Spotify & YouTube · presenters'],['episode.mp4','Spotify & YouTube · waveform'],['thumbnail.jpg','YouTube thumbnail']];
  for(const [name,title] of links){
    if(!job.files.includes(name))continue;
    const a=document.createElement('a'), label=document.createElement('strong'), detail=document.createElement('small');
    download(a,name);label.textContent=title;
    const c=job.checks[name];
    detail.textContent=c?(c.video?'Checked · MP4 · 1080p · H.264 + AAC':'Checked · MP3 · '+c.kbps+' kbps'):
      name.endsWith('.jpg')?'JPG · 1280 × 720':'Earlier export · render again to update';
    a.append(label,detail);$('primaryFiles').append(a);
  }
  clearTimeout(refreshTimer);
  show('upgrade',!!job.upgrade);
  if(job.upgrade){
    $('upgrade').textContent='Updating saved video · '+job.upgrade.message+'. Earlier downloads remain available.';
    refreshTimer=setTimeout(async()=>{
      if(job.id!==id || pending || current.state==='busy')return;
      try{
        const latest=await api(project());
        if(id!==job.id || latest.state==='busy')return;
        if(!latest.upgrade || JSON.stringify(latest.checks)!==JSON.stringify(job.checks)){
          if(last===$('script').value && $('player').paused && $('reel').paused && $('episodeVideo').paused)return poll();
          $('upgrade').textContent='Updated files are available. Reopen the project when ready.';
        }else publish(latest);
      }catch(e){notice(e.message);}
    },20000);
  }
}
async function media(job){
  publish(job);
  const available = n=>job.files.includes(n);
  const labels={'episode-hosts.mp4':'Animated studio · MP4','episode-hosts.srt':'Presenter captions · SRT','episode.mp3':'Podcast audio · MP3','cover.png':'Square cover · PNG','episode.mp4':'Widescreen video · MP4','script.txt':'Script · TXT','episode.srt':'Captions · SRT','timeline.json':'Speech timeline · JSON'};
  $('downloads').replaceChildren(...job.files.map(name=>{
    const a=document.createElement('a');
    download(a,name);
    const parts=name.match(/^clip-(\d+)-(\d+)(-hosts)?(\.original)?\.(mp4|srt)$/);
    a.textContent=labels[name] || (parts?(parts[4]?'Original · ':'')+clock(parts[1]/1000)+' · '+(parts[2]/1000)+'s · '+(parts[3]?'Hosts':'Waveform')+' · '+parts[5].toUpperCase():name);
    return a;
  }));
  $('assets').open=!job.duration;
  show('empty',!job.files.length);
  show('player',available('episode.mp3'));
  show('cover',available('cover.png'));
  if(available('cover.png')) $('cover').src=file('cover.png');
  const episode = available('episode-hosts.mp4') && (!available('episode.mp4') || $('style').value==='hosts') ? 'episode-hosts.mp4' : 'episode.mp4';
  show('episodeVideo',available(episode));
  if(available(episode)) $('episodeVideo').src=file(episode);
  const reel=job.files.find(x=>x.startsWith('clip-') && job.message.endsWith(x) && x.endsWith('.mp4')) ||
    job.files.filter(x=>x.startsWith('clip-') && x.endsWith('.mp4') && !x.includes('.original.')).pop();
  show('reel',!!reel);
  show('clipDownload',!!reel);show('clipCheck',!!reel);
  if(reel){
    $('reel').src=file(reel);
    const report=job.checks[reel];
    download($('clipDownload'),reel);
    $('clipCheck').textContent=report?clock(+reel.split('-')[1]/1000)+' · '+report.duration.toFixed(1)+'s · '+(report.spotifyClip?'Spotify Clips and YouTube Shorts':'YouTube Shorts'):'Previous export · create the clip again to update it.';
  }
  const canClip=available('cover.png')&&available('episode.mp3')&&job.duration>=3;
  show('clips',canClip);
  if(available('episode.mp3')) $('player').src=file('episode.mp3');
  if(!canClip) return;
  const turns=await api(file('timeline.json'));
  if(job.id!==id)return;
  $('offset').max=Math.floor((job.duration-3)*10)/10;
  $('length').value=Math.min(30,Math.floor(job.duration));
  $('offset').value=0;clipNotes();
  $('suggestions').replaceChildren();
  const points = new Set();
  for(const f of [0,.33,.66]){
    const s=turns.find(t=>t.start>=job.duration*f && t.start+Number($('length').value)<=job.duration);
    if(!s || points.has(s.start)) continue;
    points.add(s.start);
    const b=document.createElement('button');
    b.textContent='▶ '+clock(s.start); b.title=s.text.slice(0,120);
    b.onclick=()=>{$('offset').value=Math.floor(s.start*10)/10; clipNotes(); $('player').currentTime=s.start; $('player').play().catch(e=>notice(e.message));};
    $('suggestions').append(b);
  }
}
async function poll(){
  clearTimeout(timer);
  const key=id;
  try{
    const job=await api(project());
    if(id!==key)return;
    current=job;
    const busy=job.state==='busy', cfg=job.config, draft=job.files.includes('script.txt');
    $('heading').textContent=cfg.title;
    $('summary').textContent=cfg.mode.toUpperCase()+'   /   '+(job.duration?clock(job.duration):cfg.mode==='book'?'FULL BOOK':cfg.minutes+' MIN');
    $('status').textContent=job.message;
    show('progress',busy); show('stop',busy); show('delete',!busy);
    show('retry',!draft&&!busy); show('draft',draft&&!busy);show('exports',!busy);
    show('clips',false);
    $('status').setAttribute('role',job.state==='error'?'alert':'status');
    if(busy){timer=setTimeout(poll,1300);return;}
    if(draft){
      last=await (await fetch(file('script.txt'))).text();
      if(id!==key)return;
      $('script').value=last; count();
      show('trim',cfg.mode==='book');
      show('takeSecond',cfg.mode!=='book');
      $('takeRole').textContent=cfg.mode==='book'?'Narrator':'Host A';
      $('takeDelivery').value=cfg.mode==='book'?'story':'conversation';
      $('retake').open=false;
      for(const seat of ['A','B']){
        const key='take'+seat;
        if(cast[cfg['voice'+seat]])$(key).value=cfg['voice'+seat];
        previewCast(key);
      }
      if(job.files.includes('episode.mp4') && !job.files.includes('episode-hosts.mp4'))$('style').value='cover';
      drawCast(cfg);
      $('directions').textContent=cfg.mode==='book'?'Check the first lines and page headers. Place the cursor where narration should begin, then choose Start at cursor.':'One turn per line, starting with A: or B:. Aim for about '+(155*cfg.minutes).toLocaleString()+' words. Check the discussion against the book.';
      $('video').checked=job.files.includes('episode.mp4')||job.files.includes('episode-hosts.mp4')||(!job.duration && cfg.mode!=='book');
      $('styleInfo').textContent=cfg.mode==='book'?'One illustrated narrator follows the audio.':'Both hosts appear in the wide shot. Portrait clips follow the speaker.';

      $('render').textContent=job.duration?'Render / add video →':'Record episode →';
    }
    await media(job);
    if(clipRequested===key){
      clipRequested=null;
      if(job.state==='ready' && job.message.startsWith('Ready: clip-')){
        $('clipDownload').scrollIntoView({block:'center'});
        $('clipDownload').focus({preventScroll:true});
      }
    }
  }catch(e){notice(e.message);}
}
async function openProject(key){
  clearTimeout(timer);clearTimeout(refreshTimer); notice(); id=key; current=null; last='';
  for(const el of ['preview','reel','player','episodeVideo']) { $(el).pause(); $(el).removeAttribute('src'); }
  show('start',!key); show('workspace',!!key);
  clipRequested=null;
  if(!key){location.href='/';return;}
  for(const el of ['draft','exports','clips','retry','delete','stop'])show(el,false);
  $('status').textContent='Opening project…';$('heading').textContent='';$('summary').textContent='';
  location.hash=key;window.scrollTo(0,0);
  await library(); await poll();
}
async function action(route,body,method='POST'){
  if(pending)return;
  pending=true;notice();clearTimeout(timer);
  if(route==='/clip')clipRequested=id;
  try{
    const result=await api(project()+route,{method,headers:{'Content-Type':'application/json'},body:JSON.stringify(body)});
    if(result.id && route==='/take'){await openProject(result.id);return;}
    if(result.deleted){location.href='/';return;}
    window.scrollTo(0,0);
    await poll();
  }catch(e){clipRequested=null;notice(e.message);}
  finally{pending=false;}
}
$('mode').onchange=()=>{$('delivery').value=$('mode').value==='book'?'story':'conversation';choices();};
$('art').onchange=choices;
$('script').oninput=count;
$('library').onchange=()=>{if($('library').value)openProject($('library').value).catch(e=>notice(e.message));};
$('logout').onclick=async()=>{await api('/logout',{method:'POST'});location.href='/';};
$('new').onclick=()=>location.href='/';
$('book').onchange=()=>{
  const src=$('book').files[0];
  $('fileLabel').textContent=src?src.name:'Drop a book or browse files';
  if(src){$('text').value='';$('title').value=src.name.replace(/\.[^.]+$/,'').slice(0,100);}
};
$('text').oninput=()=>{if($('text').value){$('book').value='';$('book').onchange();}};
$('sample').onclick=()=>{
  $('title').value='The last train';
  $('text').value='At dawn, Nia opened the train window. Beyond the hills, the sea had turned silver. In her pocket was a map, folded so many times the paper felt like cloth. Her grandfather had marked a route in blue ink. It ended at a station that no longer appeared on any timetable. As the train slowed, she heard the conductor call its name.';
  $('text').oninput();$('mode').value='book';choices();
};
for(const b of document.querySelectorAll('[data-voice]')) b.onclick=async()=>{
  try{
    const player=$('preview'); player.src='/api/voice/'+$(b.dataset.voice).value+'?delivery='+$('delivery').value;show('preview',true);
    await player.play();
  }catch{notice('Voice preview unavailable. Check FFmpeg or the Kokoro service.');}
};
$('setup').onsubmit=async e=>{
  e.preventDefault(); notice();$('submit').disabled=true;
  try{
    const data=new FormData(e.target);
    data.set('cast_cover',String($('art').value==='cast'));
    data.set('art',String($('art').value==='true'));
    data.set('skip_front',String($('skipFront').checked));
    if(!$('book').files.length)data.delete('book');
    const job=await api('/api/projects',{method:'POST',body:data});
    await openProject(job.id);
  }catch(e){notice(e.message);}
  finally{$('submit').disabled=false;}
};
$('trim').onclick=()=>{
  const input=$('script'), pos=input.selectionStart;
  if(!pos || !input.value.slice(pos).trim())return notice('Place the cursor just before the first word you want to hear.');
  if(confirm('Remove everything before the cursor from this draft?')){
    notice();input.setRangeText('',0,pos,'start');input.scrollTop=0;count();
  }
};
$('take').onclick=()=>action('/take',{script:$('script').value,video:$('video').checked,style:$('style').value,
  voiceA:$('takeA').value,voiceB:$('takeB').value,delivery:$('takeDelivery').value});
$('render').onclick=()=>{
  if(current.duration && last!==$('script').value && !confirm('Changing the script replaces the previous recording and clips. Continue?'))return;
  action('/render',{script:$('script').value,video:$('video').checked,style:$('style').value});
};
$('style').onchange=()=>show('cast',$('style').value==='hosts');
$('offset').oninput=$('length').oninput=clipNotes;
$('mark').onclick=()=>{
  $('offset').value=Math.floor($('player').currentTime*10)/10;
  const remaining=Math.floor((current.duration-Number($('offset').value))*10)/10;
  if(remaining>=3)$('length').value=Math.min(remaining,Number($('length').value));
  clipNotes();
};
$('clip').onclick=()=>{
  const start=Number($('offset').value),length=Number($('length').value);
  if(start<0||length<3||length>90||start+length>current.duration+.01)return notice('Choose 3–90 seconds inside the recording.');
  if(last!==$('script').value)return notice('Record the edited script before cutting a clip.');
  $('episodeVideo').pause();$('reel').pause();$('player').pause();action('/clip',{start,length,style:$('clipStyle').value});
};
$('retry').onclick=()=>action('/retry');
$('stop').onclick=()=>action('/stop');
$('delete').onclick=()=>{if(confirm('Delete this local project, source and all its exports?'))action('',undefined,'DELETE');};
const initial=location.hash.slice(1);
(/^[a-f0-9]{32}$/.test(initial)?openProject(initial):library()).catch(e=>notice(e.message));
