'use strict';
/* Grabar una reunion, del lado de la ventana, que es quien tiene el microfono.

   El sonido se manda a LIV cada pocos segundos, segun se graba: si la ventana se cierra a
   medias, lo grabado hasta ahi ya esta guardado en este PC. Si LIV tarda en contestar, los
   trozos esperan en orden y se vuelven a mandar. De aqui no sale nada a internet.

     LivGraba.empieza({titulo, proyecto, pc})   abre el microfono y empieza; con `pc`, tambien el sonido del PC
     LivGraba.termina()                         cierra, espera a que llegue lo ultimo y lo da por acabado
     LivGraba.descarta()                        cierra y lo tira
     LivGraba.trae(archivo, proyecto, avance)   sube un audio que ya existe (del movil, de una llamada)
     LivGraba.estado()                          null, o {id, titulo, segundos, nivel, espera, pc}
     LivGraba.conecta({reunion, trozo, cambia, fin})   una vez, al abrir */
const LivGraba=(()=>{
  const TROZO=5000;                  // cada cuanto se manda lo grabado, en ms
  const BITS=32000;                  // de sobra para la voz: una hora son unos 14 MB
  const TOPE=6*3600;                 // segundos de una grabacion, como mucho
  const SUBE=4*1024*1024;            // lo que se manda de una vez de un audio que se trae
  const REINTENTA=[400,1500,4000];   // esperas entre intentos; a partir de ahi, la ultima
  const PACIENCIA=20000;             // lo que se espera al terminar a que llegue lo que falte
  const CLASES=['audio/webm;codecs=opus','audio/webm','audio/mp4','audio/ogg;codecs=opus'];
  const YA_NO=['REUNION_CERRADA','REUNION_NADA','REUNION_ORDEN'];     // el servidor ya no espera ese audio
  const MOTIVOS={
    NotAllowedError:'Permite el micrófono en Windows (Privacidad → Micrófono) y en la ventana.',
    NotFoundError:'No encuentro ningún micrófono conectado.',
    NotReadableError:'No puedo abrir el micrófono: puede que lo esté usando otro programa.'};
  const duerme=ms=>new Promise(r=>setTimeout(r,ms));
  const reloj=()=>performance.now();
  let manos=null, va=null, abriendo=false;

  const conecta=m=>{manos=m};
  const suelta=flujos=>{for(const f of flujos)if(f)f.getTracks().forEach(t=>t.stop())};

  async function micro(conPc){
    // En una sala se oye a gente que esta lejos: sin la limpieza que recorta lo que no es una voz pegada
    // al microfono. Con el sonido del PC, en cambio, hay que quitar su eco: ya se graba por su lado.
    try{
      return await navigator.mediaDevices.getUserMedia({audio:{channelCount:1,echoCancellation:!!conPc,
        noiseSuppression:!!conPc,autoGainControl:true}});
    }catch(e){throw Error(MOTIVOS[e.name]||e.message||'No se pudo abrir el micrófono.')}
  }
  // El sonido del PC (lo que dicen los demas en una videollamada). El navegador pregunta que se comparte.
  async function sonidoDelPc(){
    let flujo;
    try{flujo=await navigator.mediaDevices.getDisplayMedia({video:true,audio:{suppressLocalAudioPlayback:false},systemAudio:'include'})}
    catch(e){throw Error('Sin permiso para el sonido del PC no se puede grabar la videollamada. Vuelve a intentarlo y elige «Pantalla completa».')}
    if(!flujo.getAudioTracks().length){
      suelta([flujo]);
      throw Error('No se ha compartido el sonido: al elegir la pantalla hay que marcar «Compartir también el audio del sistema».');
    }
    return flujo;
  }

  async function empieza(o={}){
    if(va||abriendo)throw Error('Ya se está grabando.');
    if(!navigator.mediaDevices||!navigator.mediaDevices.getUserMedia||!window.MediaRecorder||!window.AudioContext)
      throw Error('Esta ventana no deja usar el micrófono. Abre LIV con Edge.');
    abriendo=true;
    let mic=null, pc=null, contexto=null, id=0;
    try{
      if(o.pc)pc=await sonidoDelPc();                      // primero: el navegador solo lo deja justo tras el clic
      mic=await micro(o.pc);
      contexto=new AudioContext();
      const oido=contexto.createAnalyser(), une=contexto.createMediaStreamDestination();
      oido.fftSize=1024;
      for(const f of [mic,pc])if(f){const s=contexto.createMediaStreamSource(f);s.connect(oido);s.connect(une)}
      const clase=CLASES.find(c=>MediaRecorder.isTypeSupported(c))||'';
      const graba=new MediaRecorder(une.stream,{...(clase?{mimeType:clase}:{}),audioBitsPerSecond:BITS});
      const d=await manos.reunion({empieza:{titulo:o.titulo||'',proyecto:o.proyecto||0,tipo:graba.mimeType||clase}});
      id=d.id;
      const nueva={id,titulo:(d.ficha&&d.ficha.titulo)||o.titulo||'Reunión',graba,mic,pc,contexto,oido,
        datos:new Float32Array(oido.fftSize),empezo:reloj(),cola:[],parte:0,manda:null,perdido:'',cerrando:null,late:null,despierta:null};
      graba.ondataavailable=e=>{if(e.data&&e.data.size){nueva.cola.push(e.data);vacia(nueva)}};
      // El microfono se desconecta, o se deja de compartir el sonido: se guarda lo que haya.
      graba.onerror=()=>{if(va===nueva)termina('La grabación se ha interrumpido. He guardado lo que había.').catch(()=>{})};
      for(const pista of mic.getAudioTracks())
        pista.onended=()=>{if(va===nueva)termina('Se ha desconectado el micrófono. He guardado lo grabado hasta ahí.').catch(()=>{})};
      graba.start(TROZO);
      va=nueva;
      va.late=setInterval(()=>{
        if(va!==nueva)return;
        if(nueva.perdido){termina(nueva.perdido).catch(()=>{});return}
        if((reloj()-nueva.empezo)/1000>=TOPE){termina('He llegado al tope de seis horas y he guardado la reunión.').catch(()=>{});return}
        manos.cambia(estado());
      },500);
      // Que el PC no se duerma en mitad de la reunion. Si no se puede, se graba igual.
      try{if(navigator.wakeLock)navigator.wakeLock.request('screen').then(w=>{nueva.despierta=w;if(va!==nueva)w.release().catch(()=>{})},()=>{})}catch(e){}
      manos.cambia(estado());
      return d;
    }catch(e){
      suelta([mic,pc]);
      if(contexto)contexto.close().catch(()=>{});
      if(id)manos.reunion({quita:id}).catch(()=>{});       // que no quede una reunion vacia
      throw e;
    }finally{abriendo=false}
  }

  // Los trozos van de uno en uno y en orden. Si uno falla, se vuelve a mandar ese mismo.
  function vacia(g){
    if(!g.manda)g.manda=(async()=>{
      let falla=0;
      while(g.cola.length&&!g.perdido){
        try{
          await manos.trozo(g.id,g.parte,g.cola[0]);
          g.cola.shift();g.parte++;falla=0;
        }catch(e){
          if(YA_NO.includes(e.codigo)){g.perdido='LIV había cerrado ya esta grabación. Lo grabado hasta ahí está guardado.';break}
          if(e.codigo==='REUNION_GRANDE'||e.codigo==='REUNION_DISCO'){g.perdido=String(e.message||e).replace(/\s*\[[A-Z_0-9]+\]$/,'');break}
          await duerme(REINTENTA[Math.min(falla++,REINTENTA.length-1)]);
        }
      }
      g.manda=null;
    })();
    return g.manda;
  }

  function cierraTodo(g){
    clearInterval(g.late);
    suelta([g.mic,g.pc]);
    g.contexto.close().catch(()=>{});
    if(g.despierta)g.despierta.release().catch(()=>{});
  }
  // Parar y esperar a su ultimo trozo, que llega despues de pararla.
  const para=g=>new Promise(r=>{
    if(g.graba.state==='inactive'){r();return}
    g.graba.onstop=()=>r();
    try{g.graba.stop()}catch(e){r()}
  });

  function termina(porque=''){
    const g=va;
    if(!g)return Promise.resolve(null);
    if(g.cerrando)return g.cerrando;
    g.cerrando=(async()=>{
      const dura=Math.round((reloj()-g.empezo)/1000);
      await para(g);
      cierraTodo(g);
      manos.cambia({...estado(),cerrando:true});
      await Promise.race([vacia(g),duerme(PACIENCIA)]);
      let d=null, mal=porque;
      try{d=await manos.reunion({termina:g.id,dura})}
      catch(e){mal=mal||String(e.message||e)}
      const faltan=g.cola.length;
      g.cola.length=0;                                     // cerrada, no se sigue llamando a quien no contesta
      va=null;
      manos.cambia(null);
      manos.fin({id:g.id,guardada:!!(d&&d.id),porque:mal,faltan});
      return d;
    })();
    return g.cerrando;
  }
  async function descarta(){
    const g=va;
    if(!g||g.cerrando)return null;
    g.cerrando=Promise.resolve(null);
    g.graba.ondataavailable=null;
    await para(g);
    cierraTodo(g);
    g.cola.length=0;
    if(g.manda)await g.manda;
    va=null;
    manos.cambia(null);
    return manos.reunion({quita:g.id});
  }

  async function trae(archivo,proyecto,avance=()=>{}){
    const d=await manos.reunion({sube:{nombre:archivo.name||'audio',pesa:archivo.size,proyecto:proyecto||0}});
    let desde=0, parte=0;
    try{
      while(desde<archivo.size){
        const tramo=archivo.slice(desde,desde+SUBE);
        for(let falla=0;;falla++){
          try{await manos.trozo(d.id,parte,tramo);break}
          catch(e){if(e.codigo||falla>=REINTENTA.length)throw e;await duerme(REINTENTA[falla])}
        }
        desde+=tramo.size;parte++;
        avance(Math.min(1,desde/archivo.size));
      }
    }catch(e){
      manos.reunion({quita:d.id}).catch(()=>{});           // medio audio no sirve: se vuelve a traer
      throw e;
    }
    return manos.reunion({termina:d.id});
  }

  function nivel(g){
    g.oido.getFloatTimeDomainData(g.datos);
    let suma=0;
    for(const x of g.datos)suma+=x*x;
    return Math.min(1,Math.sqrt(suma/g.datos.length)*7);
  }
  function estado(){
    if(!va)return null;
    return {id:va.id,titulo:va.titulo,segundos:Math.floor((reloj()-va.empezo)/1000),pc:!!va.pc,
            nivel:va.cerrando?0:nivel(va),espera:va.cola.length,cerrando:!!va.cerrando};
  }
  const activa=()=>!!va||abriendo;
  // Cerrar la ventana a medias pregunta antes. Lo ya mandado esta guardado de todas formas.
  window.addEventListener('beforeunload',e=>{if(va)e.preventDefault()});

  return Object.freeze({conecta,empieza,termina,descarta,trae,estado,activa});
})();
