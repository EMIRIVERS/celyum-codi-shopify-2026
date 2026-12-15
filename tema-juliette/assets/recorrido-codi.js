(() => {
  const juliette = location.hostname === 'juliette.celyum.com';
  const query = new URLSearchParams(location.search);
  const get = key => { try { return sessionStorage.getItem(key); } catch { return null; } };
  const save = (key,value) => { try { sessionStorage.setItem(key,value); } catch {} };
  if (query.get('recorrido') === '1') save('cf-recorrido','1');
  if (query.get('recorrido') !== '1' && get('cf-recorrido') !== '1') return;

  const host = document.createElement('div');
  host.id = 'celyum-recorrido';
  document.body.append(host);
  const ui = host.attachShadow({mode:'open'});
  ui.innerHTML = `<style>
    :host{position:fixed;inset:0;z-index:2147483000;pointer-events:none;font:500 15px/1.35 system-ui,sans-serif}

    :host{overflow:hidden}:host([hidden]){display:none}
    aside{position:absolute;left:clamp(20px,6vw,96px);right:clamp(20px,6vw,96px);bottom:max(6vh,env(safe-area-inset-bottom));color:#fff;text-shadow:0 2px 15px #0006;z-index:1}
    aside[data-above=true]{bottom:auto;top:max(6vh,env(safe-area-inset-top))}
    p{font-size:clamp(19px,2.4vw,34px);font-weight:520;letter-spacing:-.045em;line-height:1.08;max-width:26ch;text-wrap:balance;margin:0;}
    button{pointer-events:auto;background:transparent;color:#fff;border:0;cursor:pointer;min-height:44px;padding:0;text-decoration:none;text-decoration-color:#ffffff65;text-underline-offset:5px;font:500 13px/1.3 inherit;font-family:inherit;font-size:13px;margin-right:18px}
    i{position:absolute;inset:0;pointer-events:none;background:
      radial-gradient(ellipse var(--rx) var(--ry) at var(--x) var(--y),rgba(255,229,193,.12),rgba(255,225,183,.09) 48%,transparent 100%),
      radial-gradient(ellipse var(--rx) var(--ry) at var(--x) var(--y),transparent 42%,rgba(14,15,17,.08) 66%,rgba(14,15,17,.19) 100%,rgba(14,15,17,.39) 145%)}
    @media(prefers-reduced-motion:no-preference){aside p{animation:cf-reveal .25s ease-out}@keyframes cf-reveal{from{opacity:.45}to{opacity:1}}}

aside{isolation:isolate}

aside::before{content:"";position:absolute;z-index:-1;pointer-events:none;left:-100vw;right:-100vw;bottom:-100vh;top:-78px;background:linear-gradient(to bottom,transparent,#101012ef 76px,#101012fa 95px)}
aside[data-above=true]::before{top:-100vh;bottom:-78px;background:linear-gradient(to top,transparent,#101012ef 76px,#101012fa 95px)}
  
    .volver{display:inline-flex;align-items:center;min-height:44px;pointer-events:auto;color:#fff;font:inherit;font-size:13px;text-underline-offset:5px} @media(max-width:380px){aside button{margin-right:12px;font-size:12px}.volver{font-size:12px}}
    .progreso{display:flex;align-items:center;gap:9px;margin-bottom:8px;font-size:12px;letter-spacing:.025em;color:#e7dfd3}
    .progreso b{display:flex;gap:3px}.progreso em{width:16px;height:2px;background:#ffffff45}.progreso em.activa{background:#e9ceab}
    @media(max-width:700px){aside{left:max(18px,env(safe-area-inset-left));right:max(18px,env(safe-area-inset-right));bottom:max(10px,env(safe-area-inset-bottom))}
    aside[data-above=true]{top:max(12px,env(safe-area-inset-top))}p{font-size:clamp(18px,5vw,22px);line-height:1.18}button{margin-right:20px}}
</style><aside aria-label="Recorrido guiado"><div class="progreso"><b aria-hidden="true"><em></em><em></em><em></em></b><span></span></div><p aria-live="polite"></p><button id="voice"></button><button id="quit">Salir</button><a class="volver" href="https://handoff.celyum.com/#tiendas">Handoff ↗</a></aside><i aria-hidden="true"></i>`;
  const caption=ui.querySelector('p'), arrow=ui.querySelector('i'), sound=ui.querySelector('#voice');
  const audio=new Audio();
  const efecto=new Audio();
  function sonar(nombre){
    if(!voice || host.hidden)return;
    efecto.src='https://handoff.celyum.com/hackaton/sonidos/'+nombre+'.mp3';
    efecto.volume=0.24;
    efecto.play().catch(()=>{});
  }
  let scene='', target=null, frame=0, finish=false, stone=false;
  let voice=get('cf-voz')!=='0', blocked=false;
  const vis = e => !!e && e.getClientRects().length && getComputedStyle(e).visibility !== 'hidden';
  const first = s => [...document.querySelectorAll(s)].find(vis);
  const button = pattern => [...document.querySelectorAll('button')].find(e=>vis(e)&&pattern.test(e.textContent.trim()));
  const isStone = e => e && /^(Blanco Carrara|Negro Marquina|Gris Pietra|Travertino)$/i.test(e.textContent.trim());
  const assetBase = new URL('.',document.currentScript.src);
  let practice=null, stage='', opener=null, piedraElegida='';
  const mobile = matchMedia('(max-width: 700px)');
  const guideStyle = document.createElement('style');
  guideStyle.textContent = `
    @media(max-width:700px){
      main [data-juliette-duplicate]{display:none!important}
      main [data-juliette-swatch]{scroll-margin-top:24vh}
      main [data-juliette-info]{position:relative}
      main [data-juliette-info] .juliette-preview{display:block;position:absolute;right:22px;top:14px;width:28%;height:145px;object-fit:cover;transform:scale(1.18);transform-origin:center right;mix-blend-mode:multiply}
      main [data-juliette-info] [data-juliette-order]+p{display:none}
    }
    [data-juliette-order]{font-size:0!important}
    [data-juliette-order]::after{content:"Probar CoDi · $0.01 MXN";font:500 13px/1.3 system-ui;letter-spacing:.035em}
  `;
  document.head.append(guideStyle);
  function restoreProduct(){
    guideStyle.remove();
    document.querySelector('.juliette-preview')?.remove();
    document.querySelector('[data-juliette-info]')?.removeAttribute('data-juliette-info');
    document.querySelectorAll('[data-juliette-order]').forEach(el=>{
      el.removeAttribute('data-juliette-order');
      if(el.dataset.oldLabel)el.setAttribute('aria-label',el.dataset.oldLabel);
      else el.removeAttribute('aria-label');
      delete el.dataset.oldLabel;
    });
    document.querySelectorAll('[data-juliette-duplicate]').forEach(el=>el.removeAttribute('data-juliette-duplicate'));
  }
  function closePractice(){
    if(!practice)return;
    document.body.append(host);
    practice.close();
    practice.remove();
    practice=null;stage='';
    opener?.focus({preventScroll:true});
    queue();
  }
  function openPractice(trigger){
    if(practice)return;
    opener=trigger;
    practice=document.createElement('dialog');
    practice.setAttribute('aria-label','Cobro individual de Juliette');
    Object.assign(practice.style,{position:'fixed',inset:'0',width:'100vw',height:'100dvh',maxWidth:'none',maxHeight:'none',margin:'0',padding:'0',border:'0',background:'#f5f2ec',color:'#221f1d'});
    practice.innerHTML=`<section class="jl-practice">
      <style>
      .jl-practice{min-height:100%;display:grid;align-content:center;justify-items:start;gap:12px;max-width:540px;margin:auto;padding:24px;font:500 16px/1.4 system-ui}
      .jl-practice small{font-size:13px}.jl-practice [data-real]{font:600 19px/1.4 system-ui;color:inherit;padding:10px 0;text-underline-offset:4px}.jl-practice h2{font:400 clamp(32px,6vw,52px)/1.1 Georgia,serif;margin:0 0 12px}
      .jl-practice [data-step]{background:transparent;color:#221f1d;border:0;border-radius:0;padding:10px 0;text-align:left;font:600 clamp(20px,4vw,26px)/1.3 system-ui;min-height:48px;cursor:pointer}
      .jl-practice [hidden]{display:none}.jl-practice img{display:block;width:min(200px,52vw);height:auto}.jl-practice figure{margin:0;background:transparent;padding:0;color:#171514;text-align:left}.jl-practice figcaption{font-size:14px}.jl-practice [data-return]{text-decoration:underline;min-height:44px;color:inherit}
      .jl-practice figure:focus{outline:none}.jl-practice button:focus-visible{outline:0;text-decoration:underline;text-underline-offset:5px}.jl-practice figcaption{margin-top:8px}
      @media(max-width:700px){.jl-practice{box-sizing:border-box;padding:calc(var(--guide-space,145px) + 12px) 24px max(16px,env(safe-area-inset-bottom));align-content:safe center}.jl-practice img{width:min(60vw,220px);padding:8px;background:white;box-sizing:border-box}.jl-practice [data-pieza]{color:#61574f;font-size:15px}.jl-practice [data-real]{font-size:16px;min-height:44px}.jl-practice [data-step]{border-bottom:1px solid #89796a}.jl-practice h2{margin-bottom:4px}}
      @media(forced-colors:active){.jl-practice button:focus-visible{outline:2px solid Highlight}}
      .jl-practice [data-real]{display:flex;justify-content:center;align-items:center;width:100%;min-height:54px;background:#211f1d;color:#fff;text-decoration:none;font-size:16px}
      .jl-practice small{font:400 15px/1.55 system-ui;color:#4f4a44}
      .jl-practice .foto-piedra{height:clamp(94px,19svh,180px);aspect-ratio:1.48;overflow:hidden;margin:0 auto 18px;mix-blend-mode:multiply}.jl-practice .muestra{display:block;width:100%;height:100%;object-fit:contain;transform:scale(2.55)}
      </style><div class="foto-piedra"><img class="muestra" alt=""></div><small>Juliette · Ánfora</small><span data-pieza></span><h2>Prueba CoDi</h2>
      <a data-real href="/cart/68308752793782:1">Pagar $0.01 MXN con CoDi ↗</a><small>En Shopify, baja a Pago y selecciona CoDi. No captures datos de tarjeta. El centavo corresponde a la prueba y no incluye la pieza.</small>
      <button type="button" data-return>Volver a la pieza</button></section>`;
    const method=practice.querySelector('[data-real]'), back=practice.querySelector('[data-return]');
    const seleccion = [...document.querySelectorAll('main button[aria-pressed="true"]')].find(isStone);
    const piedra = piedraElegida || document.documentElement.dataset.juliettePiedra || seleccion?.textContent.trim();
    const sample = [...document.querySelectorAll('main img')].find(img=>img.alt==='Ánfora en '+piedra);
    const preview = practice.querySelector('.muestra');
    if (sample) preview.src=sample.currentSrc || sample.src;
    else preview.hidden=true;
    practice.querySelector('[data-pieza]').textContent = piedra ? 'Ánfora · '+piedra : 'Ánfora';
    back.onclick=closePractice;
    practice.addEventListener('cancel',e=>{e.preventDefault();closePractice();});
    document.body.append(practice);stage='metodo';practice.showModal();method.focus();update();
  }
  function startOnClick(e){
    const trigger=e.target.closest?.('main button');
    if(!trigger || !/^Encargar$/i.test(trigger.textContent.trim()) || location.pathname.replace(/\/$/,'')!=='/products/anfora')return;
    e.preventDefault();e.stopImmediatePropagation();openPractice(trigger);
  }
  if(juliette)window.addEventListener('click',startOnClick,true);
  function step(){
    if(practice){
      return ['solicitud','En el siguiente paso, elige CoDi debajo de PayPal.',practice.querySelector('[data-real]')];
    }
    if(juliette){
      const orders=[...document.querySelectorAll('main button')].filter(el=>/^Encargar$/i.test(el.textContent.trim()));
      const order=orders[0];
      if (order && !order.hasAttribute('data-juliette-order')){
        order.dataset.oldLabel = order.getAttribute('aria-label') || '';
        order.dataset.julietteOrder='';
        order.setAttribute('aria-label','Probar CoDi por $0.01 MXN');
      }
      for(const extra of orders.slice(1)){
        if(extra.parentElement.classList.contains('fixed')) extra.parentElement.dataset.julietteDuplicate='';
      }
      if(!order)return null;
      const material=[...document.querySelectorAll('main button')].find(isStone);
      if (material && mobile.matches) {
        const info = order.parentElement;
        info.dataset.julietteInfo='';
        const chosen = piedraElegida || document.documentElement.dataset.juliettePiedra || 'Blanco Carrara';
        const photo = [...document.querySelectorAll('main img')].find(img=>img.alt==='Ánfora en '+chosen);
        let preview=info.querySelector('.juliette-preview');
        if (photo && !preview) {
          preview=document.createElement('img');
          preview.className='juliette-preview';
          preview.alt='';
          info.append(preview);
        }
        if (photo && preview.src !== (photo.currentSrc || photo.src)) preview.src=photo.currentSrc || photo.src;
      }
      return !stone && material ? ['piedra','Elige la piedra de tu Ánfora.',material.parentElement] : ['encargar','Toca Probar CoDi. Solo pagarás un centavo.',order];
    }
    const panel=first('#pey-codi-panel'), ticket=first('.cf-printer');
    if(panel || ticket){
      const state=panel?.dataset.state;
      if(ticket || state==='paid')return ['pagado','Pago confirmado. Revisa tu ticket.',ticket || panel];
      if(state==='choose'){
        const qr=first('.pey-codi__option:has(input[value="qr"])');
        if(!panel.querySelector('input[value="qr"]:checked') && !finish)return ['metodo','Elige código QR o solicitud al celular.',qr];
        const phone=first('#pey-codi-phone');
        if(phone && phone.value.replace(/\D/g,'').length!==10)return ['telefono','Escribe el celular vinculado a tu banco.',phone];
        return ['solicitud','Revisa el importe y solicita el cobro.',first('.pey-codi__form button[type="submit"]')];
      }
      if(state==='qr'||state==='push')return [state,state==='qr'?'Escanea el QR en tu app bancaria.':'Revisa la solicitud en tu app bancaria.',first('.pey-codi__body')];
      if(state==='error'||state==='expired')return ['reintento','Revisa el aviso antes de volver a intentarlo.',panel.querySelector('button')];
      return null;
    }
    if(location.pathname.includes('/checkout')){
      const missing=[...document.querySelectorAll('.wc-block-checkout input[required],.wc-block-checkout input[aria-required="true"]')].find(e=>vis(e)&&!e.disabled&&!e.validity.valid && e.type!=='checkbox');
      if(missing)return ['datos','Completa los datos del pedido.',missing];
      const pay=first('#payment-method .pey-codi-method');
      if(!pay)return null;
      const selected=first('#payment-method input:checked');
      if(!selected || !selected.value.includes('pey'))return ['codi','Selecciona Paga con CoDi.',pay];
      return ['pedido','Revisa el total. Confirmar crea el pedido pendiente de pago.',first('.wc-block-components-checkout-place-order-button')];
    }
    const dialog=first('dialog[open]');
    if(dialog)return ['checkout','Continúa al checkout desde la bolsa.',button(/^Continuar a WooCommerce/i) || dialog.querySelector('button')];
    const size=first('label:has(input[name="talla"]:not(:disabled))');
    if(size){
      if(!document.querySelector('input[name="talla"]:checked'))return ['talla','Elige tu talla en centímetros.',size];
      if(document.querySelector('[role="status"]') && [...document.querySelectorAll('[role="status"]')].some(e=>/agregado a la bolsa/i.test(e.textContent)))return ['bolsa','Abre tu bolsa para revisar el par y la talla.',button(/^Bolsa\s*\(/i)];
      return ['agregar','Agrega el par a tu bolsa.',button(/^Agregar a la bolsa/i)];
    }
    const detail=button(/^Ver par$/i);
    return detail ? ['ver','Toca Ver par para acercarte.',detail] : ['par','Elige un par de la pared.',first('button[aria-label^="01."]')];
  }
  function label(){sound.textContent=voice&&!blocked?'Silenciar':'Escuchar guía';}
  function play(){const id=scene;audio.play().then(()=>{if(scene===id){blocked=false;label()}}).catch(()=>{if(scene===id && voice){blocked=true;label()}});}
  function position(){
    if(!target || !vis(target)){arrow.hidden=true;return;}
    const r=target.getBoundingClientRect();
    arrow.hidden=r.bottom<=0 || r.top>=innerHeight;
    arrow.style.setProperty('--x',(r.left+r.width/2)+'px');
    arrow.style.setProperty('--y',(r.top+r.height/2)+'px');
    arrow.style.setProperty('--rx',Math.max(88,r.width*.7+32)+'px');
    arrow.style.setProperty('--ry',Math.max(62,r.height*.7+24)+'px');
    const note=ui.querySelector('aside');
    const mobilePractice=practice && matchMedia('(max-width:700px)').matches;
    note.dataset.above=String(mobilePractice || r.top > innerHeight-r.bottom);
    if(mobilePractice){
      const space=Math.ceil(note.getBoundingClientRect().bottom+40)+'px';
      if(practice.style.getPropertyValue('--guide-space')!==space){
        practice.style.setProperty('--guide-space',space);
        queue();
      }
    }
  }
  let tracking = 0;
  function followTransition(){
    cancelAnimationFrame(tracking);
    const end = performance.now() + 1500;
    function tick(){
      if (!host.isConnected || host.hidden) return;
      position();
      if (performance.now() < end) tracking = requestAnimationFrame(tick);
    }
    tracking = requestAnimationFrame(tick);
  }
  function update(){
    frame=0;
    const dialog=first('dialog[open]');
    if(host.parentNode!==(dialog||document.body))(dialog||document.body).append(host);
    const next=step();
    host.hidden=!next || !next[2];
    if(host.hidden){scene='';audio.pause();return;}
    const changed=target!==next[2];
    target=next[2];
    if(changed){
      followTransition();
      const r=target.getBoundingClientRect();
      if (mobile.matches && next[0]==='piedra') {
        target.dataset.julietteSwatch='';
        window.scrollBy({top:r.top-innerHeight*.54,behavior:'instant'});
      } else if(r.top<12 || r.bottom>innerHeight-12)target.scrollIntoView({block:'center',behavior:'instant'});
    }
    position();
    if(scene===next[0])return;
    scene=next[0];caption.textContent=next[1];
    const fase=scene==='practica-fin' ? 2 : scene==='solicitud' ? 1 : 0;
    ui.querySelector('.progreso span').textContent=(fase+1)+' de 3 · '+['Pieza','CoDi','Código QR'][fase];
    ui.querySelectorAll('.progreso em').forEach((el,i)=>el.classList.toggle('activa',i<=fase));
    position();
    const clip = {piedra:'juliette-inicio',encargar:'juliette-pieza',solicitud:'juliette-checkout'}[scene] || 'tienda-'+scene;
    audio.src = 'https://handoff.celyum.com/hackaton/voz/diana-tiendas/'+clip+'.mp3';
    if(scene==='qr' || scene==='practica-fin')sonar('qr');
    if(voice)play();
  }
  function queue(){if(!frame)frame=requestAnimationFrame(update);}
  function acted(e){
    if(isStone(e.target.closest?.('button'))){stone=true;piedraElegida=e.target.closest('button').textContent.trim();if(e.type==='click')sonar('piedra');}
    if(e.target.closest?.('.pey-codi__option'))finish=true;
    if(e.type==='click' && blocked && voice && e.isTrusted && scene && !e.composedPath().includes(host)){
      const previous=scene;
      queueMicrotask(()=>{update();if(scene===previous && blocked && voice)play();});
    }
    queue();
  }
  sound.onclick=()=>{if(!voice||blocked){voice=true;play();}else{voice=false;audio.pause();efecto.pause();}save('cf-voz',voice?'1':'0');label();};
  const observer=new MutationObserver(queue);
  observer.observe(document.body,{subtree:true,childList:true,characterData:true,attributes:true,attributeFilter:['open','disabled','data-modo','data-state','checked','aria-checked','aria-expanded']});
  const events=['click','input','change','toggle'];
  events.forEach(e=>document.addEventListener(e,acted,true));
  window.addEventListener('scroll',position,true);window.addEventListener('resize',queue);
  ui.querySelector('#quit').onclick=()=>{window.removeEventListener('click',startOnClick,true);restoreProduct();closePractice();observer.disconnect();events.forEach(e=>document.removeEventListener(e,acted,true));window.removeEventListener('scroll',position,true);window.removeEventListener('resize',queue);cancelAnimationFrame(frame);audio.pause();efecto.pause();save('cf-recorrido','0');host.remove();};
  label();queue();
})();
