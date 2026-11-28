'use strict';
/* The avatar runs locally. Its mouth follows the level of the spoken waveform. */
const Avatar = (() => {
  let speaking = false, meter = null, buffer = null, audioContext = null, player = null, requestId = 0;
  const frames = new WeakMap();
  const reduce = matchMedia('(prefers-reduced-motion: reduce)').matches;
  const channel = typeof BroadcastChannel === 'function' ? new BroadcastChannel('orbit-avatar') : null;
  function activate() {
    if (window.AudioContext) {
      audioContext ||= new AudioContext();
      audioContext.resume().catch(() => {});
    }
  }
  function level(t) {
    if (!speaking) return 0;
    if (!meter) return .28 + Math.abs(Math.sin(t * 13) * Math.cos(t * 17)) * .67;
    meter.getByteTimeDomainData(buffer);
    let energy = 0;
    for (const value of buffer) energy += ((value - 128) / 128) ** 2;
    return Math.min(1, Math.sqrt(energy / buffer.length) * 6);
  }
  function mount(canvas) {
    if (!canvas || frames.has(canvas)) return;
    const ctx = canvas.getContext('2d');
    const dpr = Math.min(devicePixelRatio || 1, 2);
    const stage = canvas.dataset.stage === 'true';
    const draw = ms => {
      if (!canvas.isConnected) return;
      const width = canvas.clientWidth, height = canvas.clientHeight;
      if (!width || !height) { requestAnimationFrame(draw); return; }
      if (canvas.width !== Math.round(width * dpr) || canvas.height !== Math.round(height * dpr)) {
        canvas.width = Math.round(width * dpr); canvas.height = Math.round(height * dpr);
      }
      ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
      ctx.clearRect(0, 0, width, height);
      const t = reduce ? 0 : ms / 1000;
      const mouth = level(ms / 1000);
      const scale = Math.min(width / 304, height / (stage ? 355 : 271));
      ctx.translate(width * .51, height * (stage ? .43 : .5));
      ctx.scale(scale, scale);
      const glow = ctx.createRadialGradient(0, 0, 11, 0, 0, 152);
      glow.addColorStop(0, '#9775ff6a'); glow.addColorStop(.57, '#683bca48'); glow.addColorStop(1, '#52258b00');
      ctx.fillStyle = glow;
      ctx.fillRect(-153, -153, 306, 306);
      for (let i = 0; i < 21; i++) {
        const x = -144 + (i * 97 % 296), y = -121 + (i * 61 % 250);
        ctx.fillStyle = i % 3 ? '#b59bff70' : '#d0c1ffac';
        ctx.fillRect(x + Math.sin(t / 2 + i) * 3, y, i % 3 ? 1.5 : 2.6, i % 3 ? 1.5 : 2.6);
      }
      ctx.lineWidth = 1;
      ctx.strokeStyle = '#b59aff59';
      for (const r of [79, 106, 129]) {
        ctx.beginPath(); ctx.ellipse(0, -1, r, r * .93, 0, 0, Math.PI * 2); ctx.stroke();
      }
      for (let j=0;j<3;j++) {
        ctx.save(); ctx.rotate(-.37 + j * .25);
        ctx.strokeStyle = '#b7a4ff3b';
        ctx.beginPath(); ctx.ellipse(0, 3, 146, 35+j*8, 0, 0, Math.PI*2); ctx.stroke();
        const a = t * (.39 + j * .11) + j * 2.1;
        ctx.fillStyle = '#dacdff'; ctx.shadowBlur = 13; ctx.shadowColor = '#bca5ff';
        ctx.beginPath(); ctx.arc(Math.cos(a)*146, 3+Math.sin(a)*(35+j*8), 2.7+j*.35, 0, Math.PI*2); ctx.fill();
        ctx.restore();
      }
      ctx.save(); ctx.translate(0, Math.sin(t*1.5) * 3);
      function shape(fill, drawPath, stroke) {
        ctx.beginPath(); drawPath(); ctx.closePath(); ctx.fillStyle = fill; ctx.fill();
        if (stroke) {ctx.strokeStyle = stroke; ctx.lineWidth = 1.1; ctx.stroke();}
      }
      const jacket = ctx.createLinearGradient(-70, 53, 64, 119);
      jacket.addColorStop(0, '#7361d5'); jacket.addColorStop(.47, '#5542a2'); jacket.addColorStop(1, '#2a245e');
      shape(jacket, () => {ctx.moveTo(-31, 48);ctx.bezierCurveTo(-42,64,-80,67,-93,91);ctx.lineTo(-100,110);ctx.quadraticCurveTo(0,153,100,110);ctx.lineTo(93,91);ctx.bezierCurveTo(80,67,42,64,31,48);}, '#b0a0ff62');
      shape('#29245c', () => {ctx.moveTo(-30,48);ctx.lineTo(-11,97);ctx.lineTo(0,125);ctx.lineTo(13,96);ctx.lineTo(31,48);});
      const skin = ctx.createLinearGradient(-56,-60,51,53);
      skin.addColorStop(0,'#e0c7ff');skin.addColorStop(.5,'#af8ee8');skin.addColorStop(1,'#7251ac');
      shape('#9c78d3', () => {ctx.moveTo(-22,30);ctx.lineTo(-23,57);ctx.quadraticCurveTo(0,77,23,57);ctx.lineTo(22,30);});
      shape('#a27ddb', () => {ctx.moveTo(-41,-22);ctx.bezierCurveTo(-64,-44,-61,16,-39,12);ctx.lineTo(41,12);ctx.bezierCurveTo(61,17,64,-42,42,-22);});
      shape(skin, () => {ctx.moveTo(-48,-38);ctx.bezierCurveTo(-50,-79,-19,-93,0,-93);ctx.bezierCurveTo(39,-93,51,-72,48,-36);ctx.lineTo(43,3);ctx.bezierCurveTo(38,26,22,54,0,54);ctx.bezierCurveTo(-23,54,-43,29,-47,3);}, '#d3b9ff');
      const hair = ctx.createLinearGradient(-45,-96,45,-22);
      hair.addColorStop(0,'#6652ad');hair.addColorStop(.56,'#372b73');hair.addColorStop(1,'#28204d');
      shape(hair, () => {ctx.moveTo(-50,-18);ctx.bezierCurveTo(-67,-51,-57,-79,-33,-88);ctx.bezierCurveTo(-14,-105,14,-91,39,-91);ctx.quadraticCurveTo(60,-87,61,-65);ctx.quadraticCurveTo(64,-53,47,-20);ctx.lineTo(42,-48);ctx.quadraticCurveTo(32,-54,29,-66);ctx.quadraticCurveTo(-4,-48,-37,-55);ctx.lineTo(-46,-25);}, '#af95ec77');
      ctx.lineCap='round';
      ctx.strokeStyle='#59418a';ctx.lineWidth=3;
      for (const x of [-23,23]) {
        ctx.beginPath();ctx.moveTo(x-8,-27);ctx.quadraticCurveTo(x,-30,x+8,-27);ctx.stroke();
        const eye = t%4.7 > 4.57 ? .7 : 3;
        ctx.fillStyle='#39265f';ctx.beginPath();ctx.ellipse(x,-16,5.2,eye,0,0,Math.PI*2);ctx.fill();
        if (eye>1){ctx.fillStyle='#f4e5ff';ctx.beginPath();ctx.arc(x+1,-17,1.2,0,Math.PI*2);ctx.fill();}
      }
      ctx.strokeStyle='#7755aa';ctx.lineWidth=1.55;ctx.beginPath();ctx.moveTo(0,-13);ctx.quadraticCurveTo(-3,1,-5,4);ctx.quadraticCurveTo(0,8,7,4);ctx.stroke();
      shape('#674184', () => {ctx.moveTo(-12,21);ctx.quadraticCurveTo(0,23-mouth*4,12,20);ctx.quadraticCurveTo(2,28+mouth*12,-12,21);});
      if (mouth>.30) shape('#ead7ff', () => {ctx.moveTo(-8,22);ctx.quadraticCurveTo(0,21,8,22);ctx.lineTo(6,24);ctx.lineTo(-6,24);});
      ctx.strokeStyle='#bba0ff76';ctx.lineWidth=1.1;
      for (const d of [-1,1]) {
        ctx.beginPath();ctx.moveTo(d*29,57);ctx.lineTo(d*47,76);ctx.lineTo(d*34,87);ctx.lineTo(d*1,123);ctx.stroke();
      }
      shape('#bba2ff', () => {ctx.arc(51,95,3,0,Math.PI*2);});
      ctx.restore();
      requestAnimationFrame(draw);
    };
    frames.set(canvas, true);
    requestAnimationFrame(draw);
  }
  async function say(text, onEnd = () => {}, relay = false) {
    const id = ++requestId;
    if (player) player.pause();
    if (window.speechSynthesis) speechSynthesis.cancel();
    try {
      activate();
      const response = relay ?
        await fetch('/api/avatar-relay',{method:'POST', headers:{'Content-Type':'application/json'},
          body:JSON.stringify({payload:{text}})}) :
        await fetch('/api/voice?' + new URLSearchParams({text}));
      if (!response.ok) {
        const error=await response.json().catch(()=>({}));
        throw Error(error.error || 'Не удалось получить голос');
      }
      const url = URL.createObjectURL(await response.blob());
      if (id !== requestId) { URL.revokeObjectURL(url); return; }
      player = new Audio(url);
      if (audioContext) {
        meter = audioContext.createAnalyser();
        meter.fftSize = 512;
        buffer = new Uint8Array(meter.fftSize);
        const src = audioContext.createMediaElementSource(player);
        const volume=audioContext.createGain();
        volume.gain.value=relay?0:1;
        src.connect(meter); meter.connect(volume); volume.connect(audioContext.destination);
      }
      if(relay&&!audioContext)player.muted=true;
      player.onended = () => { URL.revokeObjectURL(url); if (id === requestId) { speaking = false; onEnd(); }};
      speaking = true;
      await player.play();
    } catch(error) {
      if (id !== requestId) return;
      speaking = false; meter = null;
      if(relay){onEnd(error.message);return;}
      if (!window.speechSynthesis || !window.SpeechSynthesisUtterance) { onEnd(); return; }
      const phrase = new SpeechSynthesisUtterance(text);
      phrase.lang = 'ru-RU'; phrase.rate = .89;
      phrase.onstart = () => { speaking = true; };
      phrase.onend = phrase.onerror = () => { speaking = false; onEnd(); };
      speechSynthesis.speak(phrase);
    }
  }
  return {mount, say, activate, channel};
})();

if (document.body.classList.contains('avatar-page')) {
  Avatar.mount(document.querySelector('canvas'));
  const caption = document.querySelector('#avatar-caption');
  const title = document.querySelector('#avatar-name');
  const start = document.querySelector('#activate-audio');
  const mic = document.querySelector('#virtual-mic');
  const status = document.querySelector('#stage-audio-status');
  let relay = false;
  const refresh = (state) => {
    mic.hidden=!state.available;
    relay=state.ready;
    mic.setAttribute('aria-pressed',String(relay));
    mic.textContent=relay?'Отключить микрофон':'Включить микрофон ORBIT';
    status.textContent=relay?'В Zoom выберите вход ORBIT Microphone.':'';
  };
  fetch('/api/avatar-audio').then(r=>r.json()).then(refresh).catch(()=>{});
  mic.onclick = async () => {
    mic.disabled=true;
    Avatar.activate();
    try {
      const response=await fetch('/api/avatar-audio',{method:'POST',headers:{'Content-Type':'application/json'},
        body:JSON.stringify({payload:{enabled:!relay}})});
      const out=await response.json();
      if(!response.ok)throw Error(out.error);
      refresh(out);
    } catch (error) {
      status.textContent=error.message;
    } finally {mic.disabled=false;}
  };
  const speak = text => Avatar.say(text, error => { if(error)status.textContent=error; }, relay);
  start.onclick = () => {
    Avatar.activate();
    speak('Здравствуйте. Я цифровой помощник.');
  };
  if (Avatar.channel) {
    Avatar.channel.onmessage = ({data}) => {
      if (data.kind === 'ping') Avatar.channel.postMessage({kind:'ready'});
      if (data.kind === 'speak') {
        title.textContent = data.name ? 'ИИ-помощник · ' + data.name : 'ИИ-помощник';
        caption.textContent = data.text;
        speak(data.text);
      }
    };
    Avatar.channel.postMessage({kind:'ready'});
  }
}
