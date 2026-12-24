'use strict';
/* El oído, del lado de la ventana. Tiene dos maneras de oír:
   - en este PC: abre el micrófono, sabe cuándo acabó una frase y la deja en un
     WAV de 16 kHz para el motor local. Ese audio no sale de la máquina.
   - en línea (`dicta`): el reconocimiento de voz del propio navegador. No carga
     el PC ni necesita instalar nada; lo que se dice pasa por el servicio de voz
     del navegador (el de Microsoft en Edge, el de Google en Chrome). */
const AlphaOido=(()=>{
  const RITMO=16000;
  const NIVEL=0.018;      // volumen que ya cuenta como voz
  const CALLA=1100;       // silencio que cierra una frase, en ms
  const PACIENCIA=20000;  // sin oír nada, se vuelve a empezar
  const TOPE=30000;       // frase más larga que se manda de una vez

  // Decide cuándo terminó una frase. Devuelve: oyendo, esperando, frase o nada.
  function frase(o={}){
    const nivel=o.nivel??NIVEL, calla=o.calla??CALLA, paciencia=o.paciencia??PACIENCIA, tope=o.tope??TOPE;
    let empezo=null, hablo=false, quieto=0;
    return function mide(fuerza,cuando){
      if(empezo===null)empezo=cuando;
      if(fuerza>=nivel){
        hablo=true;quieto=0;
        return cuando-empezo>=tope?'frase':'oyendo';
      }
      if(!hablo)return cuando-empezo>=paciencia?'nada':'esperando';
      if(!quieto)quieto=cuando;
      return cuando-quieto>=calla?'frase':'oyendo';
    };
  }

  function wav(audio){
    const largo=audio.length*2, bytes=new ArrayBuffer(44+largo), v=new DataView(bytes);
    const pon=(en,texto)=>{for(let i=0;i<texto.length;i++)v.setUint8(en+i,texto.charCodeAt(i))};
    pon(0,'RIFF');v.setUint32(4,36+largo,true);pon(8,'WAVE');pon(12,'fmt ');
    v.setUint32(16,16,true);v.setUint16(20,1,true);v.setUint16(22,1,true);
    v.setUint32(24,RITMO,true);v.setUint32(28,RITMO*2,true);
    v.setUint16(32,2,true);v.setUint16(34,16,true);
    pon(36,'data');v.setUint32(40,largo,true);
    const canales=Array.from({length:audio.numberOfChannels},(_,c)=>audio.getChannelData(c));
    for(let i=0;i<audio.length;i++){
      let suma=0;
      for(const canal of canales)suma+=canal[i];
      const x=Math.max(-1,Math.min(1,suma/canales.length));
      v.setInt16(44+2*i,Math.round(x*(x<0?32768:32767)),true);
    }
    return new Blob([bytes],{type:'audio/wav'});
  }
  // El navegador remuestrea a 16 kHz al decodificar. Si no sabe leer su propio
  // contenedor, se manda tal cual: el motor también lo entiende.
  async function prepara(clip){
    try{
      const contexto=new OfflineAudioContext(1,1,RITMO);
      const audio=await contexto.decodeAudioData(await clip.arrayBuffer());
      if(audio.sampleRate===RITMO&&audio.length)return wav(audio);
    }catch{}
    return clip;
  }

  const MOTIVOS={
    NotAllowedError:'Permite el micrófono en Windows (Privacidad → Micrófono) y en la ventana.',
    NotFoundError:'No encuentro ningún micrófono conectado.',
    NotReadableError:'No puedo abrir el micrófono: puede que lo esté usando otro programa.',
    OverconstrainedError:'El micrófono no admite la captura que pide ALPHA.'};

  let flujo=null, medidor=null;
  async function abre(){
    if(flujo)return;
    if(!navigator.mediaDevices||!navigator.mediaDevices.getUserMedia||!window.MediaRecorder||!window.AudioContext)
      throw Error('Esta ventana no deja usar el micrófono. Abre ALPHA con Edge.');
    try{
      flujo=await navigator.mediaDevices.getUserMedia(
        {audio:{channelCount:1,echoCancellation:true,noiseSuppression:true}});
    }catch(e){throw Error(MOTIVOS[e.name]||e.message||'No se pudo abrir el micrófono.')}
    const contexto=new AudioContext(), oido=contexto.createAnalyser();
    oido.fftSize=1024;
    contexto.createMediaStreamSource(flujo).connect(oido);
    medidor={contexto,oido,datos:new Float32Array(oido.fftSize)};
  }
  function suelta(){
    if(flujo)flujo.getTracks().forEach(t=>t.stop());
    if(medidor)medidor.contexto.close().catch(()=>{});
    flujo=null;medidor=null;
  }
  function fuerza(){
    medidor.oido.getFloatTimeDomainData(medidor.datos);
    let suma=0;
    for(const x of medidor.datos)suma+=x*x;
    return Math.sqrt(suma/medidor.datos.length);
  }
  // Una frase: resuelve con el WAV, o con null si no se dijo nada o se dejó de escuchar.
  // `sigue()` dice si todavía se quiere oír; `nivel(x)` recibe el volumen, para la cara.
  function escucha(sigue,nivel){
    return new Promise((resuelve,rechaza)=>{
      let graba;
      try{graba=new MediaRecorder(flujo)}
      catch(e){rechaza(Error('Esta ventana no sabe grabar el micrófono.'));return}
      const trozos=[], mide=frase();
      let dicho=false, cerrando=false;
      const para=()=>{cerrando=true;clearInterval(vigila);if(graba.state==='recording')graba.stop();else resuelve(null)};
      const vigila=setInterval(()=>{
        if(cerrando)return;
        if(!sigue()){para();return}
        const f=fuerza();
        nivel(Math.min(1,f*7));
        const veredicto=mide(f,performance.now());
        if(veredicto==='frase'){dicho=true;para()}
        else if(veredicto==='nada')para();
      },100);
      graba.ondataavailable=e=>{if(e.data.size)trozos.push(e.data)};
      graba.onerror=()=>{clearInterval(vigila);cerrando=true;rechaza(Error('La grabación se ha interrumpido. Revisa el micrófono.'))};
      graba.onstop=async()=>{
        clearInterval(vigila);
        if(!dicho||!sigue()){resuelve(null);return}
        const clip=new Blob(trozos,{type:graba.mimeType});
        resuelve(clip.size?await prepara(clip):null);
      };
      graba.start();
    });
  }
  // ───── En línea ─────
  const Dictado=window.SpeechRecognition||window.webkitSpeechRecognition||null;
  const NO_DICTA={
    'not-allowed':'Permite el micrófono en Windows (Privacidad → Micrófono) y en la ventana.',
    'service-not-allowed':'Este navegador no deja usar su reconocimiento de voz.',
    'audio-capture':'No encuentro ningún micrófono conectado.',
    'network':'El reconocimiento de voz en línea no responde: no hay conexión con el servicio.',
    'language-not-supported':'El reconocimiento de voz en línea no admite el español en este navegador.'};
  let dictando=null;
  // Una frase, ya en texto: resuelve con lo dicho, o con '' si no se dijo nada o
  // se dejó de escuchar. `a_medias(texto)` recibe lo que va entendiendo.
  function dicta(sigue,nivel,a_medias=()=>{},idioma='es-ES'){
    return new Promise((resuelve,rechaza)=>{
      let r;
      try{r=new Dictado()}catch(e){rechaza(falla('Este navegador no trae reconocimiento de voz.'));return}
      r.lang=idioma;r.continuous=false;r.interimResults=true;r.maxAlternatives=1;
      let dicho='', acabado=false, late=0;
      const acaba=hace=>{
        if(acabado)return;
        acabado=true;dictando=null;
        clearInterval(vigila);nivel(0);
        hace();
      };
      // Si se deja de querer oír (cuelgas, o ALPHA empieza a hablar), se corta.
      const vigila=setInterval(()=>{
        if(!sigue()){try{r.abort()}catch(e){}acaba(()=>resuelve(''));return}
        // El navegador no da el volumen: la cara late mientras hay voz, y se apaga sola.
        late=Math.max(0,late-0.12);nivel(late);
      },100);
      r.onspeechstart=()=>{late=0.8};
      r.onresult=e=>{
        let firme='', suelto='';
        for(const trozo of e.results)(trozo.isFinal?(firme+=trozo[0].transcript):(suelto+=trozo[0].transcript));
        dicho=(firme||suelto).trim();
        late=0.9;
        a_medias(dicho);
      };
      r.onerror=e=>{
        // «No se oyó nada» y «se cortó» no son fallos: se vuelve a escuchar.
        if(e.error==='no-speech'||e.error==='aborted'){acaba(()=>resuelve(''));return}
        acaba(()=>rechaza(falla(NO_DICTA[e.error]||('El reconocimiento de voz en línea ha fallado ('+e.error+').'))));
      };
      r.onend=()=>acaba(()=>resuelve(dicho));
      dictando=r;
      try{r.start()}catch(e){acaba(()=>rechaza(falla('No se ha podido empezar a escuchar en línea.')))}
    });
  }
  const falla=texto=>Object.assign(Error(texto),{codigo:'DICTADO'});
  function suelta_dictado(){if(dictando){try{dictando.abort()}catch(e){}}}
  return Object.freeze({frase,abre,suelta,escucha,dicta,suelta_dictado,
    get abierto(){return !!flujo},get dictable(){return !!Dictado}});
})();
