"use strict";

const jobNames={external:"Externer Restore-Test",integrity:"Borg-Datenprüfung",mailSave:"E-Mail-Einstellungen",mailTest:"Testmail",installToolkit:"Toolkit-Wechsel",targetRemove:"Standort entfernen",sourceAdd:"Quelle einrichten",targetAdd:"Standort freigeben",sshKey:"SSH-Schlüssel",
  preview:"Löschvorschau",search:"Dateisuche",backup:"Sicherung",archives:"Archivliste",browse:"Dateiliste",restore:"Wiederherstellung",
  dryrun:"Probewiederherstellung",doctor:"Systemcheck",verify:"Datenintegrität",smoke:"Restore-Test",
  packages:"Paketprüfung",applyPackages:"Paketinstallation",
  monitor:"Endpunkte prüfen",updates:"Versionsprüfung",safetest:"Restore-Stichprobe",
  enable:"Timer aktivieren",disable:"Timer pausieren",capacity:"Speichermessung"};
const activeRequests=new Set();

function keySummary(keys) {
  return `<details open><summary>${keys.reused?"Standortschlüssel bereits vorhanden":keys.inspect?"Standortschlüssel noch nicht hinterlegt":"Standortschlüssel hinzugefügt"} · ${keys.otherCount} weitere Einträge</summary>
    ${keys.fingerprint?"Standort · "+esc(keys.fingerprint)+"<br>":""}
    ${keys.others.map(esc).join("<br>")}
    <p>Bis zu 20 weitere Fingerabdrücke. Letzte Nutzung unbekannt. Vor dem Entfernen beim Anbieter andere Server und Notfallzugänge prüfen.</p></details>`;
}
function showJob(job) {
  const box=$("jobStatus");
  box.hidden=!job?.action;
  if (box.hidden) return;
  const failed=["error","interrupted"].includes(job.status);
  box.className=failed?"failed":job.status;
  const title=job.inspect?"SSH-Schlüssel prüfen":jobNames[job.action];
  const note=failed?esc(job.message||"Details im Serverjournal für borg-toolkit-runner@*.service prüfen."):
    job.destination?"Ziel auf dem Server · "+esc(job.destination):date(job.end||job.start);
  box.innerHTML=`<b>${title}${job.name?" · "+esc(job.name):""} · ${labels[job.status]}</b> ${note}`;
  if(job.sshKeys) box.insertAdjacentHTML("beforeend",keySummary(job.sshKeys));
}
async function runJob(payload, complete) {
  const lane=["sourceAdd","targetAdd","sshKey"].includes(payload.action)?"setup":"default";
  if (activeRequests.has(lane)) return siteError("Ein Auftrag läuft bereits. Bitte das Ergebnis abwarten.");
  activeRequests.add(lane);
  const modal=$("editor"), inspect=payload.rsync?.inspect, preview=payload.action==="preview" || inspect;
  try {
    const response=await fetch("/api/action",{method:"POST",
      headers:{"Content-Type":"application/json","X-Borg-Toolkit":"1"},body:JSON.stringify(payload)});
    delete payload.current;
    delete payload.config;
    delete payload.smb;
    delete payload.rsync;
    const job=await response.json();
    if (!response.ok) return siteError(job.error||"Auftrag konnte nicht gestartet werden.");
    if (!preview && modal.open) modal.close();
    warn("");
    showJob(job);
    data.job=job;
    if (payload.action==="installToolkit") {
      toast("Der Webdienst startet beim Wechsel neu. Danach erneut anmelden.");
    }
    while(true) {
      await new Promise(resolve=>setTimeout(resolve,1500));
      const response=await fetch(job.setup?"/api/setup-job":"/api/job",{headers:{"X-Borg-Poll":"1"}}).catch(()=>null);
      if (payload.action==="installToolkit" && (!response || response.status===401)) {
        if (!response) continue;
        return location.reload();
      }
      if (!response.ok) throw Error();
      const status=await response.json();
      if (status.id!==job.id) return warn("Ein anderer Auftrag hat die Anzeige übernommen. Bitte Status aktualisieren.");
      data.job=status;
      showJob(status);
      if (status.status==="running") continue;
      if (["mailSave","mailTest"].includes(payload.action)) {
        const updated=await fetch("/api/status");
        if (!updated.ok) throw Error();
        const fresh=await updated.json();
        data.mail=fresh.mail;
        data.mailDelivery=fresh.mailDelivery;
        if ($("mailPanel")) $("mailPanel").innerHTML=mailPanel();
      }
      if (status.status==="ok" && complete) complete(status);
      if (preview && status.status!=="ok") siteError(inspect?(status.message||"Schlüsselliste konnte nicht geladen werden."):"Vorschau fehlgeschlagen. Prüfe Ziel und Serverjournal.");
      if (!preview && page!=="settings") await refresh();
      break;
    }
  } catch {
    siteError("Auftragsstatus unbekannt. Bitte aktualisieren, bevor du den Auftrag erneut startest.");
  } finally { activeRequests.delete(lane); }
}
function readyNames() {
  return siteNames().filter(n=>data.targets?.[n]?.ready);
}
function startBackup() {
  const names=readyNames();
  if (!names.length) { location.hash="sites"; return toast("Bitte erst ein Ziel freigeben."); }
  openEditor("Backup starten",`<div class="edit-section">
    ${helpLink("start","Hilfe zum ersten Backup")}
    <label>Auswahl<select id="backupSelection"><option value="">Alle aktiven Ziele</option>${names.map(n=>`<option value="${esc(n)}">${esc(n)}${siteProfile(n).enabled?"":" (pausiert)"}</option>`).join("")}</select></label>
    <p>Der manuelle Lauf sichert unabhängig vom Zeitplan und behält alle Archive. Die Einzelauswahl erlaubt auch einen einmaligen Lauf für ein pausiertes Ziel.</p>
    <small>${jobsLabel(settings.jobs)} · ${settings.stagger||0} Min. Startabstand · ${settings.load?settings.load+" % Lastgrenze":"ohne Lastgrenze"}</small>
    <button class="primary" id="startJob">Jetzt sichern</button></div>`);
  $("startJob").onclick=()=>runJob({action:"backup",name:$("backupSelection").value});
}
function confirmJob(action,name="") {
  const descriptions={
    packages:"Aktualisiert die APT-Paketlisten der VM und simuliert beide Update-Varianten. Es werden keine Programme installiert. Währenddessen warten geplante Backups.",
    updates:"Vergleicht die Toolkit-Version und die installierte Git-Revision mit dem Hauptzweig auf GitHub. Die Prüfung installiert keine Updates.",
    monitor:"Prüft den Zugriff auf konfigurierte Quellen und überwachte Borg-Ziele.",
    safetest:`Das letzte erfolgreiche Archiv von ${esc(name)} wird geprüft. Fehlt ein protokollierter Erfolg, wird das neueste Archiv verwendet. Eine Datei wird vorübergehend auf dem Server wiederhergestellt und per SHA-256 verglichen. ${siteProfile(name).restoreTest==="full"?"Zusätzlich wird das gesamte Archiv gelesen.":""}`,
    enable:"Aktiviert die Überwachung, den Backup-Timer, die stündliche Zustandsprüfung und die wöchentliche Speichermessung. Fällige Sicherungen können sofort starten. Die Aufbewahrungsregeln gelten.",
    disable:"Pausiert Überwachung, automatische Sicherungen, Wiederholungen, Zustandsprüfung und Speichermessung. Bereits laufende Aufträge und separate Prüftimer bleiben erhalten.",
    verify:"Prüft die Daten in den Repositories. Das kann Stunden dauern und weitere Aufträge blockieren.",
    smoke:"Prüft die Dateiliste oder den auf dem Server ausgewählten Testpfad.",
    capacity:"Liest die Borg-Metadaten aller eingerichteten Ziele. Auch entfernte Speicher werden kontaktiert.",
    doctor:"Bindet konfigurierte Freigaben ein und prüft die Erreichbarkeit der Quellen und Ziele."
  };
  openEditor(jobNames[action],`<div class="edit-section"><p>${descriptions[action]}</p>
    <button class="primary" id="startJob">${jobNames[action]} bestätigen</button></div>`);
  $("startJob").onclick=()=>runJob({action,name});
}
function chart(samples) {
  if (samples.length<2) return '<div class="graph empty">Verlauf ab dem zweiten Messtag</div>';
  const series=samples.map(p=>p[1]), low=Math.min(...series), high=Math.max(...series);
  const x0=samples[0][0], span=samples.at(-1)[0]-x0;
  const points=samples.map(([time,y])=>[300*(time-x0)/span,low===high?34:60-52*(y-low)/(high-low)]);
  const line=points.map(([x,y])=>x.toFixed(2)+","+y.toFixed(2)).join(" ");
  return `<svg class="graph" role="img" aria-label="Borg-Datenmenge von ${bytes(series[0])} bis ${bytes(series.at(-1))}" viewBox="0 0 300 68" preserveAspectRatio="none">
    <polygon fill="#eaf1ff" points="0,68 ${line} 300,68"/><polyline fill="none" stroke="#2459e5" stroke-width="2.3" points="${line}"/>
    ${points.map(([x,y],i)=>`<circle cx="${x}" cy="${y}" r="2" fill="#2459e5"><title>${date(samples[i][0])} · ${bytes(series[i])}</title></circle>`).join("")}</svg>`;
}
function storagePage() {
  const names=readyNames();
  const sources={manual:"Manuelle Quote",server:"Serverquote",filesystem:"Dateisystem",unknown:"Kapazität unbekannt"};
  $("content").innerHTML=`<div class="site-toolbar"><div><b>Speicher pro Standort</b><small>Bis zu 180 Messtage · Wachstum der eindeutigen komprimierten Borg-Daten</small></div>
    <button class="primary" id="measure">${icon("refresh")} Speicher messen</button></div>
    <div class="site-grid">${names.map(n=>{
      const s=data.storage?.[n];
      const percent=s?.total?Math.round(100*(1-s.free/s.total)):null;
      return `<article class="card capacity"><h2>${esc(n)}</h2>
      ${s?`<small>${sources[s.source]} · ${date(s.samples.at(-1)[0])}</small>
        <div class="between"><strong>${s.total?bytes(s.free)+" frei":"Limit fehlt"}</strong><b>${percent==null?"":percent+" %"}</b></div>
        ${s.total?`<progress class="${percent>=90?"critical":""}" value="${Math.max(0,percent)}" max="100"></progress>`:""}
        <small>${s.total?"Gesamt · "+bytes(s.total):"Hinterlege eine Quote unter Kapazität."}</small>
        ${chart(s.samples)}
        <dl class="plan"><div><dt>Borg-Daten</dt><dd>${bytes(s.used)}</dd></div>
          <div><dt>Wachstum / Tag</dt><dd>${s.growth==null?"–":(s.growth<0?"−":"")+bytes(Math.abs(s.growth))}</dd></div>
          <div><dt>Restlaufzeit</dt><dd>${s.days==null?"–":"ca. "+s.days+" Tage"}</dd></div></dl>`:
        "<p>Erste Messung ausstehend.</p>"}
        <button class="link" data-capacity="${esc(n)}">${icon("settings")} Kapazität einstellen</button></article>`;
    }).join("")||'<p>Bitte zuerst unter Standorte ein Ziel freigeben.</p>'}</div>
    <p class="site-note">Bei einer Quote ist der freie Platz geschätzt. Borg zählt eindeutige komprimierte Blöcke. Metadaten, noch belegte Segmente oder andere Nutzer können den verfügbaren Platz verkleinern. Die Restlaufzeit basiert auf dem jüngsten Wachstum, in der Regel über höchstens 30 Tage.</p>`;
  $("measure").onclick=()=>confirmJob("capacity");
  document.querySelectorAll("[data-capacity]").forEach(b=>b.onclick=()=>{
    editSite(b.dataset.capacity,false,"storage"); $("capacity").focus(); $("capacity").select();
  });
}

let wizard={};
function restorePage() {
  const names=readyNames();
  if (!names.includes(wizard.name)) wizard={name:names[0]};
  if (!names.length) {
    $("content").innerHTML='<p>Unter <a href="#sites" class="link">Standorte</a> zuerst ein Ziel freigeben.</p>';
    return;
  }
  const {name,archives,archive,folder="",items,selection=""}=wizard;
  $("content").innerHTML=`<section class="card restore">
    <div class="edit-section"><h2>1 · Standort und Archiv</h2><div class="edit-row">
      <label>Standort<select id="restoreName">${names.map(n=>`<option ${n===name?"selected":""}>${esc(n)}</option>`).join("")}</select></label>
      <button class="outline" id="listArchives">Archive laden</button></div>
      ${archives?.length?`<label>Archiv · die letzten 100<select id="archive">${archives.map(a=>`<option ${archive===a?"selected":""}>${esc(a)}</option>`).join("")}</select></label>`:
        archives?"Keine unterstützten Archive gefunden.":""}</div>
    ${archive?`<div class="edit-section"><h2>2 · Dateien auswählen</h2>
      <form class="edit-row" id="searchForm"><label>Im ganzen Archiv suchen<input id="searchPath" type="search" required maxlength="160" placeholder="Datei- oder Ordnername" value="${esc(wizard.query||"")}"></label>
        <button class="outline">Suchen</button></form>
      <div class="between"><b>${wizard.query?"Treffer für „"+esc(wizard.query)+"“":"/"+esc(folder)}</b><button id="browse" class="link">${wizard.query?"Zur Ordneransicht":items?"Neu laden":"Archiv öffnen"}</button></div>
      ${items?`<div class="file-list">${folder?'<button id="up">↑ Übergeordneter Ordner</button>':""}
        ${items.map((entry,i)=>`<button data-index="${i}">${icon(entry.directory?"folder":"file")}<span>${esc(entry.name)}</span><small>${entry.directory?"Öffnen":bytes(entry.size)}</small></button>`).join("")||(wizard.query?"Keine Treffer.":"Ordner ist leer.")}</div>
        ${wizard.more?"<small>Die ersten 300 Einträge werden angezeigt. Weitere Pfade direkt eingeben.</small>":""}`:""}
      <label>Auswahl im Archiv<input id="restorePath" value="${esc(selection)}" placeholder="Leer lassen für das gesamte Archiv"></label>
      <small>Wähle eine Datei, öffne einen Ordner oder gib den relativen Pfad ein. Ein leeres Feld wählt das gesamte Archiv.</small></div>`:""}
    </section>
    <aside class="card"><h2>${icon("restore")} Wiederherstellen</h2>
      <p>Zuerst mit einem Probelauf prüfen. Dabei liest Borg die ausgewählten Daten, ohne Dateien zu schreiben.</p>
      <p>Der echte Restore legt ein neues Verzeichnis auf dem Server unter <code>/var/lib/borg-toolkit/restores/</code> an. Prüfe vorher den freien Platz auf diesem Laufwerk.</p>
      <h3>Prüfungen für ${esc(name)}</h3>
      <button class="outline" id="integrity">Repository vollständig prüfen</button>
      <button class="outline" id="external" ${archive?"":"disabled"}>Archiv extern testen</button>
      <small>Schreibt alle regulären Dateiinhalte auf die Testfreigabe, prüft SHA-256 und räumt danach auf. Die Pfadauswahl gilt nur für die Wiederherstellung unten.</small>
      ${["external","integrity"].map(kind=>`<details><summary>${jobNames[kind]} · Verlauf</summary>${[...(data[kind]?.[name]||[])].reverse().map(r=>`<p>${date(r.time)} · ${r.status==="ok"?"OK":"Fehler"} · ${r.duration} s ${r.archive?esc(r.archive)+" · "+r.files+" Dateien · "+bytes(r.size):""}</p>`).join("")||"Noch keine Prüfungen"}</details>`).join("")}
      <h3>Auf der VM</h3>
      <button class="outline" id="tryRestore" ${archive?"":"disabled"}>Probelauf</button>
      <button class="primary" id="realRestore" ${archive?"":"disabled"}>Wiederherstellen</button>
      <small>Ergebnis und Zielpfad erscheinen oben. Prüfe Dateien und Rechte vor der Übernahme.</small>
    </aside>`;
  for (const action of ["external","integrity"]) $(action).onclick=()=>{
    if (confirm(jobNames[action]+" starten? Während der Prüfung warten Backups.")) runJob({action,name,archive:action==="external"?archive:""});
  };
  $("restoreName").onchange=e=>{wizard={name:e.target.value}; restorePage();};
  $("listArchives").onclick=()=>runJob({action:"archives",name},result=>{
    wizard={name,archives:result.archives,archive:result.archives[0]};
  });
  if (!archive) return;
  $("archive").onchange=e=>{wizard={name,archives,archive:e.target.value}; restorePage();};
  const browse=path=>runJob({action:"browse",name,archive,path},result=>{
    wizard={name,archives,archive,folder:path,selection:path,items:result.items,more:result.more};
  });
  $("searchForm").onsubmit=e=>{
    e.preventDefault();
    const path=$("searchPath").value.trim();
    if (!path) return;
    runJob({action:"search",name,archive,path},result=>{
      wizard={name,archives,archive,query:path,items:result.items,more:result.more};
    });
  };
  $("browse").onclick=()=>browse(folder);
  if ($("up")) $("up").onclick=()=>browse(folder.split("/").slice(0,-1).join("/"));
  document.querySelectorAll("[data-index]").forEach(b=>b.onclick=()=>{
    const item=items[b.dataset.index], path=(folder?folder+"/":"")+item.name;
    if (item.directory) browse(path);
    else { wizard.selection=path; $("restorePath").value=path; $("restorePath").focus(); }
  });
  $("restorePath").oninput=e=>wizard.selection=e.target.value;
  $("tryRestore").onclick=()=>runJob({action:"dryrun",name,archive,path:$("restorePath").value});
  $("realRestore").onclick=()=>{
    const path=$("restorePath").value;
    openEditor("Wiederherstellung bestätigen",`<div class="edit-section"><b>${esc(name)} · ${esc(archive)}</b>
      <p>${path?esc(path):"Gesamtes Archiv"} in ein neues Verzeichnis auf dem Server entpacken?</p>
      <button class="primary" id="confirmRestore">Jetzt wiederherstellen</button></div>`);
    $("confirmRestore").onclick=()=>runJob({action:"restore",name,archive,path});
  };
}


function monitorOptions(value) {
  return `<option value="">Serverwert · Ein</option>`+options({0:"Aus",1:"Ein"},value);
}
function monitoredTargets() {
  return readyNames().filter(n=>siteProfile(n).enabled && siteProfile(n).monitor);
}
function reachLabel(kind,name) {
  if (kind==="repo" && (!siteProfile(name).enabled||!siteProfile(name).monitor)) return "Prüfung aus";
  const record=data.reachability;
  const status=record?.[kind]?.[name];
  if (!status) return "Ungeprüft";
  if (status==="timeout") return "Zeitüberschreitung";
  if (status!=="ok") return "Prüfung fehlgeschlagen";
  if (data.now-record.time>Math.max(300,(settings.monitorMinutes||15)*120)) return "Messung veraltet";
  return record.light?"Verbindung erkannt":"Erreichbar";
}
function testLabel(name) {
  const test=data.restoreTests?.[name];
  if (!test) return "Noch kein Test";
  if (test.reason==="noSample") return "Keine passende Datei · Größenlimit prüfen";
  if (test.status!=="ok") return "Test fehlgeschlagen";
  if (test.backup && data.lastByRepo?.[name]>test.backup) return "Vorheriges Archiv geprüft";
  return "Restore geprüft";
}
function operationsAlert() {
  const names=monitoredTargets();
  const sources=data.sources||[];
  const failed=(a,k)=>a.filter(n=>["timeout","error"].includes(data.reachability?.[k]?.[n]));
  const down=failed(names,"repo"), missing=failed(sources,"source");
  const errors=readyNames().filter(n=>["timeout","error"].includes(data.restoreTests?.[n]?.status));
  const warnings=[];
  const failedBackups=readyNames().filter(n=>siteProfile(n).enabled && data.failedByRepo?.[n]);
  const unbound=(data.repos||[]).filter(n=>siteProfile(n).enabled && !data.targets?.[n]?.ready);
  if (unbound.length) warnings.push("Zuordnung prüfen · "+unbound.join(", "));
  if (failedBackups.length) warnings.push("Letzte Sicherung fehlgeschlagen · "+failedBackups.join(", "));
  if (down.length) warnings.push((down.length===names.length?"Alle überwachten Ziele betroffen":"Zielprüfung fehlgeschlagen")+" · "+down.join(", "));
  if (missing.length) warnings.push("Quellen prüfen · "+missing.join(", "));
  if (errors.length) warnings.push("Restore-Test fehlgeschlagen · "+errors.join(", "));
  if (data.update?.versionStatus==="available") warnings.push("Toolkit "+data.update.latest+" verfügbar");
  else if (data.update?.status==="available") warnings.push("Neuer Git-Stand verfügbar");
  if (data.packages?.status==="error") warnings.push("Paketverwaltung prüfen");
  if (data.packages?.plans?.tools.changes.length) warnings.push("Updates für Backup-Werkzeuge verfügbar");
  if (data.packages?.reboot) warnings.push("Neustart der VM erforderlich");
  if (!warnings.length) return "";
  return `<a class="attention" href="#checks">${icon("pulse")}<span>${warnings.map(esc).join("<br>")}</span>${icon("next")}</a>`;
}
function monitorPanel() {
  const targets=readyNames(), sources=data.sources||[];
  const row=(n,isRepo)=>{
    const test=isRepo?data.restoreTests?.[n]:null;
    const profile=isRepo?siteProfile(n):null;
    const status=reachLabel(isRepo?"repo":"source",n);
    const color=["Erreichbar","Verbindung erkannt"].includes(status)?"ok":["Prüfung fehlgeschlagen","Zeitüberschreitung"].includes(status)?"error":"pending";
    const auto=profile?.restoreTest==="off"?"manuell":profile?.testDays?"alle "+profile.testDays+" Tage":"nach dem Backup";
    return `<div class="probe-row">
      <div class="probe-name"><span class="tile">${icon(isRepo?"server":"folder")}</span>
        <div><b>${esc(n)}</b><small>${isRepo?"Ziel · "+(kinds[profile.kind]||"Server"):"Quelle"}</small></div></div>
      <span class="badge ${color}">${status}</span>
      ${isRepo?`<div><b class="${test&&test.status!=="ok"?"bad":""}">${testLabel(n)}</b>
        <small>${test?date(test.time)+(test.size?" · "+bytes(test.size):"")+" · ":""}${auto}</small></div>
        <button class="link" data-safetest="${esc(n)}">${icon("check")} Restore testen</button>`:""}
    </div>`;
  };
  return `${operationsAlert()}<section class="card probe">
    <div class="card-head"><div><h2>Erreichbarkeit und Restore-Tests</h2>
      <small>${data.reachability?"Zuletzt geprüft am "+date(data.reachability.time):"Noch keine Messung"} · ${settings.monitorMinutes?"alle "+settings.monitorMinutes+" Minuten":"manuell"}</small></div>
      <button class="outline" data-task="monitor">${icon("refresh")} Jetzt messen</button></div>
    ${targets.map(n=>row(n,true)).join("")}${sources.map(n=>row(n,false)).join("")}
    <p>${data.reachability?.light?"Während eines laufenden Auftrags wird nur die Verbindung zum Ziel geprüft. ":""}${targets.length?"Eine Stichprobe vergleicht eine wiederhergestellte Datei mit der Prüfsumme im Archiv. Die Automatik lässt sich pro Standort einstellen.":"Richte unter Standorte dein erstes Ziel ein."} <a class="link" href="#sites">Zu den Standorten ${icon("arrow")}</a></p>
  </section>`;
}
function updatePanel() {
  const update=data.update;
  const status={current:"Gleicher Git-Basisstand",available:"Neuer Git-Stand verfügbar",local:"Lokaler Stand voraus",diverged:"Entwicklung abgewichen",unknown:"Git-Verlauf unbekannt",error:"Prüfung fehlgeschlagen"};
  const versions={current:"Version aktuell",available:"Neuere Version verfügbar",local:"Lokale Version voraus",unknown:"Versionsnummer nicht abrufbar"};
  return `<aside class="card"><h2>${icon("box")} Borg Toolkit ${esc(data.version)}</h2>
    <h3>${versions[update?.versionStatus]||status[update?.status]||"Noch nicht geprüft"}</h3>
    ${update?.status==="error"?"<p>Verbindung zu GitHub und Git-Konfiguration prüfen.</p>":""}
    ${update?.latest?`<p>Version auf GitHub · <b>${esc(update.latest)}</b></p>`:""}
    <small>${update?date(update.time)+" · ":""}${settings.updateDays===1?"Täglich":settings.updateDays?"Alle "+settings.updateDays+" Tage":"Nur manuell"}</small>
    ${update?.local?`<p>${status[update.status]}<br>Basis ${esc(update.local)} · GitHub ${esc(update.remote)}${update.modified?" · lokale Änderungen":""}</p>`:""}
    <p>Die automatische Prüfung meldet neue Versionen. Du bestimmst, wann und auf welchen Stand du wechselst.</p>
    <button class="link" data-task="updates">${icon("refresh")} Nach Updates suchen</button>
    ${update?.modified?"<p>Lokale Änderungen zuerst sichern.</p>":""}
    ${update?.status==="available" && toolkitOptions().some(row=>row.revision===update.head)?
      '<div class="edit-row"><button class="primary" data-toolkit-latest>Auf neueste Version aktualisieren</button><button class="outline" data-toolkit>Andere Version wählen</button></div>':
      toolkitOptions().length?'<p><button class="primary" data-toolkit>Version auswählen</button></p>':
      update?.latest?"<p>Kein anderer kompatibler Stand verfügbar.</p>":""}</aside>`;
}

const packageScopes={tools:"Backup-Werkzeuge",system:"Gesamte VM"};
function packagePanel() {
  const info=data.packages, ready=info?.status==="ready", last=info?.lastInstall;
  const expired=ready && (data.now>=info.expires || data.now<info.time);
  const errors={check:"Paketlisten oder APT-Vorschau konnten nicht gelesen werden.",
    changed:"Die Paketvorschau hat sich geändert. Bitte erneut prüfen.",
    install:"Installation fehlgeschlagen. Prüfe das APT-Protokoll vor dem nächsten Versuch.",
    verify:"Installation beendet. Die Nachprüfung ist fehlgeschlagen."};
  const busy=data.job?.status==="running" || data.runs[0]?.status==="running";
  const repeat=settings.packageDays===1?"Täglich":settings.packageDays?"Alle "+settings.packageDays+" Tage":"Nur manuell";
  const planBox=scope=>{
    const plan=info.plans[scope], count=plan.changes.length;
    return `<div class="package-option">
      <div class="between"><b>${packageScopes[scope]}</b><span class="badge ${plan.blocked?"error":count?"running":"ok"}">${count} ${count===1?"Update":"Updates"}</span></div>
      <small>${scope==="tools"?"Installierte Werkzeuge und benötigte Abhängigkeiten":"Reguläres APT-Upgrade aller installierten Pakete"}</small>
      ${scope==="system"&&plan.deferred?`<small>${plan.deferred} zurückgestellt</small>`:""}
      ${plan.blocked?'<small class="bad">Gesperrt · erfordert Borg 1.2 bis 1.x</small>':""}
      ${count?`<button class="link" data-package-scope="${scope}">Pakete ansehen ${icon("next")}</button>`:""}
    </div>`;
  };
  return `<section class="card packages">
    <div class="card-head"><div><h2>Systemupdates</h2>
      <small>${info?"Stand "+date(info.time):"Noch nicht geprüft"} · ${repeat}</small></div>
      <button class="outline" data-task="packages" ${busy?"disabled":""}>${icon("refresh")} Pakete prüfen</button></div>
    <div class="package-body">
      ${info?.status==="error"?`<b class="bad">${errors[info.reason]||"Paketverwaltung prüfen."}</b>`:""}
      ${info?.status==="installing"?(busy?"Installation läuft …":"Installation unterbrochen. APT prüfen und Paketlisten neu laden."):""}
      ${ready?`<div class="package-version"><b>BorgBackup</b> ${esc(info.installed.borgbackup||"kein APT-Paket erkannt")} · Paketquelle ${esc(info.candidate||"unbekannt")}</div>
        <div class="edit-row">${planBox("tools")}${planBox("system")}</div>
        ${info.held.length?`<small>Gesperrte Werkzeuge · ${info.held.map(esc).join(", ")}</small>`:""}
        ${expired?"<small>Vorschau abgelaufen. Vor der Installation erneut prüfen.</small>":""}`:""}
      ${last?`<small>Zuletzt installiert · ${last.count} Pakete · ${packageScopes[last.scope]} · ${date(last.time)}</small>`:""}
      ${info?.reboot?'<b class="bad">Neustart erforderlich. Bitte ein Wartungsfenster planen.</b>':""}
      <small>Die Prüfung aktualisiert die Paketlisten. Installationen erfordern deine Bestätigung. Das Toolkit startet die VM nicht neu.</small>
    </div></section>`;
}
function reviewPackages(scope) {
  const info=data.packages, plan=info.plans[scope];
  const expired=data.now>=info.expires || data.now<info.time;
  const canInstall=!expired && !plan.blocked && plan.changes.length && data.job?.status!=="running" && data.runs[0]?.status!=="running";
  openEditor("Updates · "+packageScopes[scope],`<div class="edit-section">
    ${helpLink("updates","Hilfe zu Systemupdates")}
    <b>${plan.changes.length} Paketänderungen auf ${esc(data.host)}</b>
    <div class="package-list">${plan.changes.map(p=>`<div><b>${esc(p.name)}</b><span>${esc(p.old||"neu")} → ${esc(p.new)}</span></div>`).join("")}</div>
    ${canInstall?`<p>${scope==="system"?"Das betrifft auch andere Dienste auf der VM. ":""}Dienste können neu starten, die Verbindung kann abbrechen. Geplante Sicherungen warten bis zum Ende der Wartung.</p>
      <small>Kein automatischer Neustart der VM. Prüfe danach den Systemcheck und einen Restore. Vorschau gültig bis ${date(info.expires)}.</small>
      <label class="tick"><input id="approvePackages" type="checkbox"> Ich möchte diese Pakete jetzt aktualisieren.</label>
      <button id="installPackages" class="primary" disabled>Updates installieren</button>`:
      `<p>${plan.blocked?"Die geplante Borg-Version ist nicht kompatibel.":expired?"Vorschau abgelaufen. Bitte erneut prüfen.":"Ein Auftrag läuft. Bitte später erneut prüfen."}</p>`}
    </div>`);
  if (canInstall) {
    $("approvePackages").onchange=e=>$("installPackages").disabled=!e.target.checked;
    $("installPackages").onclick=()=>runJob({action:"applyPackages",scope,plan:info.id,confirm:true});
  }
}

function toolkitOptions() {
  const update=data.update, last=data.previousToolkit;
  const rows=[];
  if (last && (!update?.base || update.base===last.current)) rows.push({...last,base:last.current,label:"Zurück zur vorherigen Version · lokal"});
  if (update?.modified || !update?.choices) return rows;
  for (const item of update.choices) {
    if (item.revision===update.base || rows.some(row=>row.revision===item.revision)) continue;
    rows.push({...item,base:update.base,label:item.revision===update.head?"Neuester Stand auf main":item.date});
  }
  return rows;
}

function chooseToolkit(latestOnly=false) {
  let rows=toolkitOptions();
  const head=data.update?.status==="available"?data.update.head:null;
  if (latestOnly) rows=rows.filter(row=>row.revision===head);
  if (!rows.length) return warn("Bitte erneut nach Toolkit-Updates suchen.");
  openEditor(latestOnly?"Neueste Toolkit-Version installieren":"Toolkit-Version auswählen",`<form class="edit-section" id="toolkitForm">
    ${helpLink("updates","Hilfe zur Versionswahl")}
    <p>Installiert · ${esc(data.version)} · ${esc(rows[0].base.slice(0,10))}</p>
    <label>Zielversion<select id="toolkitRevision" required>
      ${latestOnly?"":'<option value="">Bitte auswählen</option>'}
      ${rows.map((r,i)=>`<option value="${i}" ${r.revision===head?"selected":""}>${esc(r.version)} · ${esc(r.label)} · ${esc(r.revision.slice(0,10))}</option>`).join("")}
    </select></label>
    <small>GitHub-Auswahl eine Stunde gültig. Die vorherige lokale Version ist auch offline verfügbar.</small>
    <p>Der Webdienst startet neu. Ältere Stände können Fehler enthalten oder neue Einstellungen nicht verstehen. Sichere die Konfiguration vor dem Wechsel. Archive und Systempakete bleiben unverändert.</p>
    ${confirmPassword}
    <label class="tick"><input id="toolkitConfirm" type="checkbox" required> Ich habe den Zielstand geprüft und möchte ihn installieren.</label>
    <button class="primary" disabled id="toolkitApply">${latestOnly?"Neueste Version installieren":"Ausgewählte Version installieren"}</button>
  </form>`);
  $("toolkitRevision").onchange=()=>{$("toolkitConfirm").checked=false;$("toolkitApply").disabled=true;};
  $("toolkitConfirm").onchange=()=>$("toolkitApply").disabled=!$("toolkitConfirm").checked || !$("toolkitRevision").value;
  $("toolkitForm").onsubmit=e=>{
    e.preventDefault();
    const row=rows[$("toolkitRevision").value];
    if (!row || !$("toolkitConfirm").checked) return;
    runJob({action:"installToolkit",revision:row.revision,base:row.base,confirm:true,current:$("approvePassword").value});
  };
}

function mailPanel() {
  const cfg=data.mail, last=data.mailDelivery;
  const status={ok:"Vom SMTP-Server angenommen",tls:"TLS oder Zertifikat prüfen",auth:"Anmeldung abgelehnt",
    recipients:"Empfänger abgelehnt",error:"Versand fehlgeschlagen oder nur teilweise angenommen"};
  if (cfg?.invalid) return "<b>E-Mail · SMTP-Datei auf der VM prüfen</b>";
  return `<div><b>E-Mail-Benachrichtigungen</b>
    <small>${cfg?.enabled?`${cfg.warnings?"Fehler und Warnungen":"Nur Fehler"} · ${cfg.recipients.length} Empfänger`:"Versand deaktiviert"}</small>
    ${last?`<small>${last.test?"Testmail":"Letzte Meldung"} · ${date(last.time)} · ${status[last.status]}</small>`:""}</div>
    <div class="mail-buttons"><button type="button" class="outline" id="configureMail">SMTP einrichten</button>
    ${cfg?'<button type="button" class="link" id="testMail">Testmail senden</button>':""}</div>`;
}

function editMail() {
  const cfg=data.mail||{port:587,mode:"starttls",recipients:[],enabled:false,warnings:true};
  openEditor("E-Mail-Benachrichtigungen",`<form id="mailForm" class="edit-section">
    ${helpLink("e-mail","Hilfe zu SMTP und Alarmen")}
    <small>Nur ausgehende Nachrichten. Ein Versandfehler hat keinen Einfluss auf deine Sicherungen.</small>
    <label class="tick"><input id="mailEnabled" type="checkbox" ${cfg.enabled?"checked":""}> Bei Fehlern automatisch E-Mails senden</label>
    <label class="tick"><input id="mailWarnings" type="checkbox" ${cfg.warnings?"checked":""}> Auch Warnungen senden, etwa bei knappem Speicher</label>
    <div class="edit-row"><label>SMTP-Server<input required id="mailHost" maxlength="253" placeholder="smtp.example.org" value="${esc(cfg.host||"")}"></label>
    <label>Port<input required type="number" id="mailPort" min="1" max="65535" value="${cfg.port}"></label></div>
    <label>Verschlüsselung<select id="mailMode"><option value="starttls">STARTTLS · 587</option><option value="tls">Direktes TLS · 465</option></select></label>
    <div class="edit-row"><label>SMTP-Benutzer<input id="mailUser" autocomplete="off" maxlength="512" value="${esc(cfg.username||"")}"></label>
    <label>SMTP-Passwort<input type="password" id="mailPassword" autocomplete="off" maxlength="512" placeholder="${cfg.username?"Leer lassen zum Beibehalten":"App-Passwort"}"></label></div>
    <small>Für ein Relay ohne Anmeldung beide Felder leer lassen. Bei Änderungen am Server oder Login das SMTP-Passwort neu eingeben.</small>
    <label>Absender<input required type="email" id="mailSender" value="${esc(cfg.sender||"")}"></label>
    <label>Empfänger<textarea id="mailRecipients" rows="3" required placeholder="admin@example.org">${esc(cfg.recipients.join("\n"))}</textarea></label>
    <small>Bis zu 20 Adressen, getrennt durch Komma, Semikolon oder Zeilenumbruch. Die Adressen bleiben für andere Empfänger verborgen.</small>
    ${confirmPassword}
    <button class="primary">E-Mail-Einstellungen speichern</button>
  </form>`);
  $("mailMode").value=cfg.mode;
  $("mailMode").onchange=()=>$("mailPort").value=$("mailMode").value==="tls"?465:587;
  $("mailForm").onsubmit=e=>{
    e.preventDefault();
    const config={enabled:$("mailEnabled").checked,warnings:$("mailWarnings").checked,
      host:$("mailHost").value.trim(),port:Number($("mailPort").value),mode:$("mailMode").value,
      username:$("mailUser").value.trim(),password:$("mailPassword").value,sender:$("mailSender").value.trim(),
      recipients:$("mailRecipients").value.split(/[,;\n]/).map(s=>s.trim()).filter(Boolean)};
    runJob({action:"mailSave",previous:cfg.id||"",current:$("approvePassword").value,config},
      ()=>toast("Gespeichert. Prüfe den Versand mit einer Testmail."));
  };
}

function testMail() {
  const cfg=data.mail;
  openEditor("Testmail senden",`<form id="mailTestForm" class="edit-section">
    <p>Diese Testmail geht einmalig an alle gespeicherten Empfänger, auch bei deaktiviertem automatischem Versand.</p>
    <p>${cfg.recipients.map(esc).join("<br>")}</p>${confirmPassword}
    <button class="primary">Jetzt Testmail senden</button></form>`);
  $("mailTestForm").onsubmit=e=>{
    e.preventDefault();
    runJob({action:"mailTest",previous:cfg.id,current:$("approvePassword").value},
      ()=>toast("Der SMTP-Server hat die Testmail angenommen."));
  };
}
