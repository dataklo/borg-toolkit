"use strict";

const byId=id=>document.getElementById(id);
const panel=byId("panel");
const error=byId("error");
const escapeText=value=>String(value).replace(/[&<>"']/g,ch=>"&#"+ch.charCodeAt(0)+";");
let first=false;

function showError(message) {
  error.hidden=!message;
  error.textContent=message;
}
function step(n) {
  showError("");
  byId("steps").innerHTML=first?["Passwort festlegen","HTTPS-Zertifikat","Erste Sicherung"].map((label,i)=>
    `<div class="step ${i+1===n?"active":i+1<n?"done":""}"><b>${i+1<n?"✓":i+1}</b>${label}</div>`).join(""):"";
}
async function request(path, values) {
  const options=values?{method:"POST",headers:{"Content-Type":"application/json","X-Borg-Toolkit":"1"},
    body:JSON.stringify(values)}:{};
  const response=await fetch("/api/"+path,options);
  const result=await response.json();
  if (!response.ok) throw Error(result.error||"Bitte erneut anmelden und Eingaben prüfen.");
  return result;
}
function submit(handler) {
  byId("form").onsubmit=async event=>{
    event.preventDefault();
    const button=byId("submit");
    if (button.disabled) return;
    button.disabled=true;
    showError("");
    try {await handler(event.submitter);}
    catch(e){showError(e.message||"Bitte Verbindung prüfen.");}
    finally {button.disabled=false;}
  };
}
function feedback() {
  const password=byId("password").value, repeat=byId("repeat").value;
  const plain=password.normalize("NFKC").toLowerCase();
  const compact=plain.replace(/[^\p{L}\p{N}]/gu,"");
  const easy=compact.replace(/[01345789]/g,c=>"oieastbg"["01345789".indexOf(c)]);
  const common=/password|passwort|changeme|letmein|administrator|willkommen|welcome|borgtoolkit|borgbackup|iloveyou|qwert|asdfgh|abcdef/;
  const classes=[/\p{Ll}/u,/\p{Lu}/u,/\p{N}/u,/[^\p{L}\p{N}]/u].filter(rule=>rule.test(password)).length;
  const length=[...password].length;
  let hint="";
  if (length<16) hint="Mindestens 16 Zeichen. Eine lange, einzigartige Passphrase ist ideal.";
  else if (length>128) hint="Höchstens 128 Zeichen verwenden.";
  else if (/[^\p{L}\p{M}\p{N}\p{P}\p{S} ]/u.test(password)) hint="Bitte keine Steuerzeichen verwenden.";
  else if (password!==password.trim()) hint="Keine Leerzeichen am Anfang oder Ende.";
  else if (new Set(plain).size<8 || /^(.{1,32})\1+$/.test(plain)) hint="Mehr Abwechslung, mindestens acht verschiedene Zeichen.";
  else if (common.test(easy)||common.test(compact)||/123456|654321|098765|987654/.test(compact)) hint="Vermeide bekannte Wörter, Tastaturfolgen und den Produktnamen.";
  else if (length<22 && classes<3) hint="Nutze drei Zeichentypen oder mindestens 22 Zeichen.";
  byId("meter").dataset.level=!password?0:length<16?1:hint?2:3;
  byId("hint").textContent=hint||(repeat && password!==repeat?"Passwörter stimmen noch nicht überein.":"Passwort erfüllt die Anforderungen.");
  byId("hint").className=hint||repeat && password!==repeat?"":"good";
  byId("submit").disabled=Boolean(hint||!repeat||password!==repeat);
}
const current='<label>Aktuelles Passwort<input id="current" type="password" autocomplete="current-password" maxlength="128" required></label>';
function credentials(mode) {
  const setup=mode==="setup", login=mode==="login";
  step(1);
  panel.innerHTML=`<h1>${setup?"Login-Passwort festlegen":login?"Anmelden":"Passwort ändern"}</h1>
   <p>${setup?"Dieses Passwort schützt deine Weboberfläche. Bewahre die Borg-Passphrase für deine Backups separat auf.":login?"Gib das Passwort deiner Weboberfläche ein.":"Nach dem Speichern werden alle anderen Sitzungen abgemeldet."}</p>
   <form id="form">
   <input type="text" name="username" value="borg" autocomplete="username" hidden>
   ${setup?'<label>Einrichtungscode<input type="password" id="code" placeholder="Aus der Installationsausgabe" autocomplete="one-time-code" required maxlength="128"></label>':login?"":current}
   <div><div class="between"><label for="password">${login?"Passwort":"Neues Passwort"}</label>
   <button id="reveal" type="button">Anzeigen</button></div>
   <input type="password" id="password" autocomplete="${login?"current-password":"new-password"}" required maxlength="128"></div>
   ${login?"":`<div><div id="meter" aria-hidden="true"><span></span></div><small id="hint" role="status"></small></div>
     <label>Passwort wiederholen<input id="repeat" type="password" autocomplete="new-password" maxlength="128" required></label>`}
   <button class="primary" id="submit">${login?"Anmelden":setup?"Passwort festlegen und weiter":"Passwort speichern"}</button>
   ${mode==="password"?'<button type="button" id="back">Abbrechen</button>':""}</form>`;
  byId("reveal").onclick=()=>{
    const field=byId("password");
    field.type=field.type==="password"?"text":"password";
    byId("reveal").textContent=field.type==="password"?"Anzeigen":"Verbergen";
  };
  if (!login) {
    byId("password").oninput=byId("repeat").oninput=feedback;
    feedback();
  }
  if (byId("back")) byId("back").onclick=load;
  submit(async()=>{
    const values={password:byId("password").value};
    if (!login) values.repeat=byId("repeat").value;
    if (setup) values.code=byId("code").value;
    if (mode==="password") values.current=byId("current").value;
    const result=await request(mode,values);
    if (login && result.ticket) await useKey(result,false);
    if (login) {
      if (location.hash==="#first") {first=true; finish();}
      else if (location.pathname==="/") location.reload();
      else location.replace("/"+location.hash);
    } else {
      history.replaceState(null,"","/access");
      await load();
    }
  });
}
function finish() {
  step(3);
  panel.innerHTML=`<h1>Erste Sicherung</h1>
    <p>Der Webzugang ist eingerichtet. Starte mit einer Quelle und wähle anschließend den Speicherort für deine erste Kopie.</p>
    <div class="fields"><div class="info"><b>Vor dem ersten Lauf</b>
      <small>Sichere die Borg-Passphrase und die Repository-Schlüssel unabhängig von der VM. Teste eine Wiederherstellung, bevor du die Timer aktivierst.</small></div>
      <a class="primary" id="firstSource" href="/#new-source">Quelle einrichten</a>
      <a class="secondary" href="/#sites">Standorte und Import</a><a href="/">Zur Übersicht</a></div>`;
}
async function useKey({ticket,options},register) {
  const api=window.PublicKeyCredential;
  if (!api?.parseCreationOptionsFromJSON || !api?.parseRequestOptionsFromJSON)
    throw Error("Bitte einen aktuellen Browser mit WebAuthn und ein vertrauenswürdiges HTTPS-Zertifikat verwenden.");
  const publicKey=register?api.parseCreationOptionsFromJSON(options):api.parseRequestOptionsFromJSON(options);
  let credential;
  try {
    credential=register?await navigator.credentials.create({publicKey}):await navigator.credentials.get({publicKey});
  } catch {
    throw Error("Passkey abgebrochen oder nicht verfügbar. Hostname, Zertifikatsvertrauen und Sicherheitsschlüssel prüfen.");
  }
  await request(register?"saveKey":"assertKey",{ticket,credential:credential.toJSON()});
}
function keysPanel(keys,rp) {
  step(1);
  panel.innerHTML=`<h1>Passkeys</h1>
    <p>${keys.length?"Zweiter Faktor aktiv · "+escapeText(rp):"Nach der Registrierung brauchst du zusätzlich zum Passwort einen deiner Passkeys."}</p>
    <p>Verwende einen vertrauenswürdigen HTTPS-Zugang über localhost oder deinen DNS-Namen. Registriere möglichst einen zweiten Schlüssel als Reserve.</p>
    ${location.hostname==="127.0.0.1"?'<p>Für die Registrierung über denselben SSH-Tunnel <a href="https://localhost:'+location.port+'/access">localhost öffnen</a> und erneut anmelden.</p>':""}
    <form id="form">
      ${current}
      <label>Name für neuen Schlüssel<input id="keyName" maxlength="48" placeholder="z. B. YubiKey Büro"></label>
      <button id="submit" class="primary">Passkey hinzufügen</button>
      ${keys.map((key,i)=>`<div class="between"><b>${escapeText(key.name)}</b><button type="submit" data-index="${i}">Entfernen</button></div>`).join("")}
      <button id="back" type="button">Zurück</button></form>`;
  byId("back").onclick=load;
  submit(async button=>{
    const current=byId("current").value;
    if (button?.dataset.index!==undefined) {
      if (!confirm(keys.length===1?"Letzten Passkey entfernen und zweiten Faktor deaktivieren?":"Passkey entfernen?")) return;
      await request("removeKey",{current,id:keys[button.dataset.index].id});
    } else {
      const name=byId("keyName").value.trim();
      if (!name) throw Error("Bitte einen Namen angeben.");
      await useKey(await request("register",{current,name}),true);
    }
    const access=await request("access");
    keysPanel(access.keys,access.rp);
  });
}
function certificate(info,keys,rp) {
  step(2);
  const self=info.mode==="self";
  panel.innerHTML=`<h1>${first?"HTTPS-Zertifikat":"Zugang und HTTPS"}</h1>
    <p>Deine Verbindung ist verschlüsselt. Ein selbst signiertes Zertifikat kann eine Browserwarnung auslösen.</p>
    <form id="form"><div class="info"><b>${self?"Selbst signiert":"Eigenes Zertifikat"} · ${escapeText(info.host)}</b>
    <small>Gültig bis ${new Date(info.expires*1000).toLocaleDateString("de-DE")} · SHA-256</small>
    <code>${escapeText(info.fingerprint)}</code></div>
    <label class="choice"><input name="mode" type="radio" value="keep" checked>Aktuelles Zertifikat behalten</label>
    <label class="choice"><input name="mode" type="radio" value="custom">Eigenes Zertifikat verwenden</label>
    ${first?"":'<label class="choice"><input name="mode" type="radio" value="self">Neues selbst signiertes Zertifikat erzeugen</label>'}
    <div id="change" class="fields" hidden>
      <div id="pem" class="fields" hidden>
        <label>Hostname im Zertifikat<input id="hostname" value="${escapeText(location.hostname)}" placeholder="backup.example.org"></label>
        <label>Zertifikat mit Zwischenzertifikaten (PEM)<input type="file" id="cert"></label>
        <label>Privater Schlüssel (PEM, unverschlüsselt)<input type="file" id="key"></label>
        <small>Der Hostname muss auf die LAN-Adresse oder den SSH-Tunnel zeigen. Wähle nur Dateien von einem vertrauenswürdigen Gerät.</small>
      </div>${current}<small>Ein Wechsel beendet alle Sitzungen. Prüfe den neuen Fingerabdruck beim Anmelden.</small></div>
    <button class="primary" id="submit">${first?"Weiter zur ersten Sicherung":"Zur Übersicht"}</button>
    ${first?"":'<div class="between"><button type="button" id="changePassword">Passwort ändern</button><button type="button" id="logout">Abmelden</button></div>'}
    ${first?"":`<button type="button" class="secondary" id="passkeys">Passkeys · ${keys.length||"Einrichten"}</button>`}
    </form>`;
  const mode=()=>byId("form").elements.mode.value;
  byId("current").disabled=true;
  document.querySelectorAll('[name="mode"]').forEach(r=>r.onchange=()=>{
    byId("change").hidden=byId("current").disabled=mode()==="keep";
    byId("pem").hidden=mode()!=="custom";
    byId("submit").textContent=mode()==="keep"?first?"Weiter zur ersten Sicherung":"Zur Übersicht":"Zertifikat wechseln";
    showError("");
  });
  if (!first) {
    byId("passkeys").onclick=()=>keysPanel(keys,rp);
    byId("changePassword").onclick=()=>credentials("password");
    byId("logout").onclick=async()=>{await request("logout",{}); location.replace("/");};
  }
  submit(async()=>{
    if (mode()==="keep") return first?finish():location.replace("/");
    const values={current:byId("current").value,mode:mode()};
    if (mode()==="custom") {
      values.host=byId("hostname").value;
      for (const field of ["cert","key"]) {
        const file=byId(field).files[0];
        if (!file || file.size>(field==="cert"?131072:32768)) throw Error("Bitte beide PEM-Dateien wählen. Maximal 128 KiB für die Kette und 32 KiB für den Schlüssel.");
        values[field]=await file.text();
      }
    }
    const result=await request("certificate",values);
    const target=new URL(location.href);
    if (mode()!=="self") target.hostname=result.host;
    target.pathname=first?"/access":"/";
    target.hash=first?"first":"";
    panel.innerHTML=`<h1>Zertifikat gewechselt</h1><p>Öffne die neue Adresse und melde dich erneut an. Vergleiche bei einer Browserwarnung den Fingerabdruck.</p>
      <div class="fields"><div class="info">SHA-256<code>${escapeText(result.fingerprint)}</code></div>
      <a class="primary" href="${escapeText(target.href)}">${escapeText(target.origin)}</a></div>`;
  });
}
async function load() {
  try {
    const access=await request("access");
    if (access.authenticated && location.hash==="#first") {first=true; finish();}
    else if (access.authenticated) certificate(access.certificate,access.keys,access.rp);
    else {first=access.setup; credentials(first?"setup":"login");}
  } catch {showError("Die Verbindung zum Server ist unterbrochen. Bitte neu laden.");}
}
load();
