'use strict';
/* El oído, del lado de la ventana: abrir el micrófono, saber cuándo acabó una
   frase y dejarla en un WAV de 16 kHz, que es lo que entiende el motor de tu PC.
   El audio va de aquí al servidor local y no sale de la máquina. */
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
  return Object.freeze({frase,abre,suelta,escucha,get abierto(){return !!flujo}});
})();
