"use strict";

const waitingReasons={cpu:"niedrigere CPU-Auslastung",load:"niedrigere Systemlast",ram:"freien Arbeitsspeicher",
  slot:"freien Backup-Slot",stagger:"Startabstand",bandwidth:"verfügbare Bandbreite",lock:"Repository-Sperre",control:"Ressourcenprüfung"};
const ioLabels={system:"Systemstandard",normal:"Normal",low:"Niedrig",idle:"Idle"};
const networkLabels={internet:"Internet",vpn:"VPN",local:"Lokal"};
const units={"Mbit/s":"Mbit/s","MiB/s":"MiB/s"};
const eventLabels={cpu:"Anhaltend hohe CPU-Auslastung",ram:"Zu wenig Arbeitsspeicher",timeout:"Wartezeit überschritten",
  control:"Fehler der Ressourcensteuerung",recovery:"Normalzustand wiederhergestellt"};

function compressionCheck(id,value) {
  return `<label class="tick"><input id="${id}Auto" type="checkbox" ${value?.startsWith("auto,")?"checked":""}> Automatische Kompressionsprüfung</label>
    <small id="${id}Command"></small>`;
}
function compressionValue(id) {
  const codec=$(id).value;
  return (codec.startsWith("zstd,") && $(id+"Auto").checked?"auto,":"")+codec;
}
function showCompression(id,fallback) {
  const auto=$(id+"Auto"), value=$(id).value;
  auto.disabled=!value.startsWith("zstd,");
  if (auto.disabled) auto.checked=!value && fallback.startsWith("auto,");
  const actual=compressionValue(id)||fallback;
  $(id+"Command").textContent="--compression "+actual+" · "+advice(actual)+" Gilt für neue Blöcke. Bestehende Archive bleiben unverändert.";
}

function rateWindow(w={start:"08:00",end:"18:00",days:[1,2,3,4,5],rate:50,unit:"Mbit/s",pause:false}) {
  return `<div class="smb-fields window">
    <div class="edit-row"><label>Von<input type="time" class="from" required value="${w.start}"></label>
    <label>Bis<input type="time" class="to" required value="${w.end}"></label></div>
    <div class="tools">${weekdays.map((day,i)=>`<label class="tick"><input type="checkbox" class="dow" value="${i+1}" ${w.days.includes(i+1)?"checked":""}>${day.slice(0,2)}</label>`).join("")}</div>
    <div class="edit-row"><label>Limit<input class="cap" type="number" step="0.01" min="0" max="100000" required value="${w.rate}"></label>
    <label>Einheit<select class="unit">${options(units,w.unit)}</select></label></div>
    <label class="tick"><input class="pause" type="checkbox" ${w.pause?"checked":""}> Neue externe Jobs zurückstellen</label>
    <button class="link removeWindow" type="button">Zeitfenster entfernen</button></div>`;
}
function resourceFields(values={}) {
  const r={...data.resourceDefaults,...values};
  const num=(key,label,max,min=0,step=1)=>`<label>${label}<input type="number" required id="res-${key}" min="${min}" max="${max}" step="${step}" value="${r[key]}"></label>`;
  return `<div class="between"><h2>Ressourcen</h2>${helpLink("ressourcen","Hilfe zu Ressourcen")}</div>
  <h3>Prozessor und Festplatte</h3>
  <div class="edit-row">${num("cpu","CPU-Grenze (%)",100)}${num("nice","CPU-Priorität (nice)",19,-20)}</div>
  <label>I/O-Priorität<select id="res-io">${options(ioLabels,r.io)}</select></label>
  <small>Ab der CPU-Grenze warten zusätzliche Jobs. 0 deaktiviert die Grenze. Höhere nice-Werte senken die Priorität. Die Wirkung von ionice hängt vom Speicher und Scheduler ab.</small>
  <h3>Arbeitsspeicher</h3>
  <div class="edit-row">${num("available","Mindestens frei (GB)",1000000,0,.01)}${num("reserve","Zusatzreserve bei Parallelstart (GB)",1000000,0,.01)}
  ${num("memory","Maximal belegt (%)",100)}${num("warnRam","Warnen ab (%)",100)}</div>
  <label>Bei RAM-Mangel<select id="res-lowRam">${options({wait:"Bis zum Zeitlimit warten",skip:"Wartenden Auftrag als Fehler melden"},r.lowRam)}</select></label>
  <small>0 deaktiviert die jeweilige Grenze. Die Reserve kommt nur bei weiteren Jobs zum Mindestwert hinzu. Laufende Sicherungen bleiben aktiv.</small>
  <div class="edit-row">${num("interval","Prüfintervall (s)",300,1)}${num("timeout","Maximale Wartezeit (s)",604800)}</div>
  <small>0 lässt bisherige Wartezeiten unverändert. Bei neuen Startgrenzen gilt dann ein Sicherheitslimit von einer Stunde.</small>
  <h3>Gemeinsamer SSH-Upload</h3>
  <div class="edit-row">${num("rate","Grundlimit",100000,0,.01)}
  <label>Einheit<select id="res-unit">${options(units,r.unit)}</select></label></div>
  <small>Internet und VPN teilen das Limit für Borg-Daten vor SSH. Lokal ist ausgenommen. 0 bedeutet unbegrenzt. Für SSH- und Netzwerkaufwand Reserve einplanen.</small>
  ${num("minRate","Mindestens je externem Start (Mbit/s)",1000000,0,.01)}
  <small>0 deaktiviert die Startprüfung. Das gemeinsame Limit muss für alle aktiven externen Jobs und den neuen Job ausreichen.</small>
  <div id="rateWindows">${r.windows.map(rateWindow).join("")}</div>
  <button type="button" class="outline" id="addWindow">＋ Zeitfenster hinzufügen</button>
  <small>Serverzeit · Das erste passende Fenster ersetzt das Grundlimit, auch im laufenden Transfer. Über Mitternacht zählt der Starttag.</small>
  <h3>Ressourcenmeldungen</h3>
  ${Object.entries(eventLabels).map(([key,title])=>`<label class="tick"><input type="checkbox" data-event="${key}" ${r.events.includes(key)?"checked":""}>${title}</label>`).join("")}
  <div class="edit-row">${num("sustained","CPU-Dauer bis Warnung (s)",86400)}${num("cooldown","Sperrzeit je Ereignis (s)",604800)}</div>
  <small>Über die eingerichteten Meldekanäle. Für E-Mail auch Warnungen im SMTP-Dialog aktivieren.</small>`;
}
function resourceValues() {
  const result={};
  for (const [k,v] of Object.entries(data.resourceDefaults)) {
    const field=$("res-"+k);
    if (!field) continue;
    const value=typeof v==="number"?Number(field.value):field.value;
    if (value!==v) result[k]=value;
  }
  const events=[...document.querySelectorAll("[data-event]:checked")].map(node=>node.dataset.event);
  if (events.length) result.events=events;
  const windows=[...document.querySelectorAll("#rateWindows .window")].map(row=>{
    const value=selector=>row.querySelector(selector).value;
    return {start:value(".from"),end:value(".to"),rate:Number(value(".cap")),unit:value(".unit"),
      pause:row.querySelector(".pause").checked,days:[...row.querySelectorAll(".dow:checked")].map(e=>Number(e.value))};
  });
  if (windows.length) result.windows=windows;
  return result;
}

function resourcePanel() {
  const m=data.metrics,r=data.limits;
  const run=data.runs[0]?.status==="running"?data.runs[0]:null;
  const jobs=run?.repos.filter(j=>["running","pending"].includes(j.status))||[];
  const active=jobs.filter(j=>j.status==="running").length;
  const rate=n=>(n*8/1e6).toLocaleString("de-DE",{maximumFractionDigits:2})+" Mbit/s";
  const limits=[r.cpu&&"CPU "+r.cpu+" %",(run?.load??settings.load)&&"Load "+(run?.load??settings.load)+" % je Kern",
    r.memory&&"RAM "+r.memory+" %",r.available&&"Frei "+r.available+" GB",r.reserve&&"Reserve "+r.reserve+" GB",
    r.nice&&"nice "+r.nice,r.io!=="system"&&"I/O "+ioLabels[r.io],data.rate&&"Extern "+rate(data.rate),
    data.paused&&"Externe Starts pausiert",r.minRate&&"Start ab "+r.minRate+" Mbit/s",(run?.stagger??settings.stagger)&&"Abstand "+(run?.stagger??settings.stagger)+" min"].filter(Boolean);
  return `<section class="card resources"><div class="card-head"><h2>Ressourcen</h2><a href="#settings" class="link">Einstellungen</a></div>
    <div class="resource-grid">
    <div><small>CPU · ${data.cpu.cores} Kerne</small><strong>${m?Math.round(m.cpu)+" %":"–"}</strong>Load Average · ${data.cpu.load}</div>
    <div><small>RAM ${m?.ram.constrained?"· cgroup":""}</small><strong>${bytes(m?.ram.available)} frei</strong>${bytes(m?.ram.used)} belegt von ${bytes(m?.ram.total)}</div>
    <div><small>Netzwerk · VM</small><strong>↑ ${m?rate(m.upload):"–"}</strong>↓ ${m?rate(m.download):"–"}</div>
    <div><small>${jobsLabel(run?.jobs||settings.jobs)}</small><strong>${active} aktiv</strong>${jobs.length-active} wartend</div></div>
    <div class="resource-note">${esc(limits.join(" · ")||"Keine zusätzlichen Grenzen")}
    ${jobs.map(j=>`<p><b>${esc(j.name)}</b> · ${j.status==="running"?"Aktiv":"Wartet auf "+(waitingReasons[j.waitReason||run.waiting?.reason]||"Start")} · --compression ${esc(j.compression||run.compression)}${j.upload?" · --upload-ratelimit "+j.upload:""}</p>`).join("")}</div></section>`;
}
