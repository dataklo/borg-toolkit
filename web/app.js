"use strict";
const $ = id => document.getElementById(id);
const paths = {
  restore:"M3 5v6h6M3 11a9 9 0 1 1 2 7M12 7v9m-4-4 4 4 4-4",
  folder:"M3 6v14h18V7H11L9 4H3v2Z",
  file:"M5 3v18h14V9l-6-6H5M13 3v6h6",
  pulse: "M2 12h5l3-9 4 18 3-9h5",
  copy: "M8 8h13v13H8z M15 5V3H3v12h2",
  serial: "M3 5h6M9 12h6M15 19h6",
  limited: "M3 5h10M3 12h10M12 19h9",
  parallel: "M3 5h18M3 12h18M3 19h18",
  grid: "M3 3h7v7H3z M14 3h7v7h-7z M3 14h7v7H3z M14 14h7v7h-7z",
  history: "M3 11a9 9 0 1 1 2 7 M3 5v6h6 M12 7v5l3 2",
  settings: "M4 6h9m4 0h3M4 12h3m4 0h9M4 18h9m4 0h3 M13 6a2 2 0 1 0 4 0 2 2 0 1 0-4 0 M7 12a2 2 0 1 0 4 0 2 2 0 1 0-4 0 M13 18a2 2 0 1 0 4 0 2 2 0 1 0-4 0",
  server: "M3 4h18v6H3z M3 14h18v6H3z M6 7h1M6 17h1",
  disk: "M2 14l3-9h14l3 9v5H2z M2 14h20M16 16.5h.2M19 16.5h.2",
  cloud: "M7 18H6a4 4 0 1 1 0-8 6.5 6.5 0 0 1 12.5 0 4 4 0 1 1 0 8z",
  refresh: "M20 5v5h-5M4 19v-5h5 M4 9a8.3 8.3 0 0 1 16 1M20 15a8.3 8.3 0 0 1-16-1",
  clock: "M21 12a9 9 0 1 1-18 0 9 9 0 1 1 18 0M12 7v5l3 2",
  check: "M5 12l4 4 10-10",
  arrow: "M5 12h14m-6-6 6 6-6 6",
  next: "M9 6l6 6-6 6",
  close: "M6 6l12 12M6 18 18 6",
  box: "M3 7l9-5 9 5v10l-9 5-9-5z M3 7l9 5 9-5M12 12v10M7.5 4.5l9 5",
  compress: "M4 9h16M4 15h16M12 2v4m-3-3 3 3 3-3M12 22v-4m-3 3 3-3 3 3",
  file: "M6 3h8l5 5v13H6z M14 3v6h5M9 13h7M9 17h5",
  alert: "M12 7v6m0 4v.1 M21 12a9 9 0 1 1-18 0 9 9 0 1 1 18 0"
};
function icon(key) {
  return `<svg class="icon" aria-hidden="true" viewBox="0 0 24 24"><path d="${paths[key]}"/></svg>`;
}
const esc = value => String(value).replace(/[&<>"']/g, ch => "&#" + ch.charCodeAt(0) + ";");
const date = t => t ? new Date(t*1000).toLocaleString("de-DE", {dateStyle:"medium",timeStyle:"short"}) : "–";
function duration(s) {
  if (s == null) return "–";
  if (s < 60) return s + " s";
  if (s < 3600) return Math.floor(s/60) + " min " + s%60 + " s";
  return Math.floor(s/3600) + " h " + Math.floor(s/60)%60 + " min";
}
function bytes(n) {
  if (n == null) return "–";
  let i = 0;
  while (n >= 1000 && i < 5) { n /= 1000; i++; }
  return n.toLocaleString("de-DE",{maximumFractionDigits:2})+" "+["B","KB","MB","GB","TB","PB"][i];
}
const labels = {scheduled:"Plan erfüllt",ok:"Erfolgreich",error:"Fehler",running:"Läuft",partial:"Teilauswahl",
  skipped:"Übersprungen",interrupted:"Abgebrochen",pending:"Wartet",unseen:"Noch offen",late:"Überfällig",empty:"Noch kein Lauf"};
const phases = {control:"Ressourcensteuerung",ram:"Zu wenig RAM",timeout:"Wartezeit überschritten",identity:"Repository-ID prüfen",mismatch:"Repository ausgetauscht",guard:"Sicherheitsprüfung",
  drop:"Dateizahl stark gesunken",shrink:"Datenmenge stark gesunken",empty:"Zu wenige Dateien",duplicate:"Doppeltes Ziel",config:"Konfiguration",init:"Vorbereitung",mount:"Einbinden",create:"Archivierung",prune:"Aufbewahrung",
  compact:"Speicherfreigabe",backup:"Sicherung",pre_hook:"Vorbereitungsskript",post_hook:"Nachbereitungsskript",
  sources:"Quellen",state:"Statusdatei",append:"Nur anhängen",retained:"Ohne Bereinigung",complete:"Abgeschlossen",interrupted:"Abbruch"};
const kinds = {local:"Lokal",ssh:"SSH",s3:"S3",smb:"SMB",nfs:"NFS"};
const pages = {storage:"Speicher",restore:"Restore-Assistent",sites:"Standorte",overview:"Backup-Übersicht",history:"Backup-Verlauf",checks:"Systemcheck",settings:"Einstellungen"};
const helpPages={storage:"speicher",restore:"restore",sites:"standorte",overview:"start",history:"verlauf",checks:"systemcheck",settings:"einstellungen"};
function helpLink(topic,label="Hilfe") {
  return `<a class="link context-help" href="https://github.com/dataklo/borg-toolkit/blob/main/docs/HILFE.md#${encodeURIComponent(topic)}" target="_blank" rel="noopener noreferrer" title="GitHub-Hilfe in neuem Tab öffnen">${esc(label)} ↗</a>`;
}
const badge = status => `<span class="badge ${status}">${labels[status]}</span>`;
const count = r => r.repos.filter(x=>x.status==="ok").length;
function elapsed(r) {
  const end = r?.end || (r?.status==="running" ? data.now : null);
  return end && r.start ? duration(end - r.start) : "–";
}
const method = s => esc(s.replace("auto,","Auto · ").replace("zstd,","Zstd ").replace("lz4","LZ4").replace("none","Ohne"));
let data, page, settings, previous, filter = "all", busy = false, toastTimer;

function hero() {
  const run = data.runs[0];
  const late=Object.entries(data.targets||{}).filter(([,t])=>t.late).map(([name])=>name);
  const overdue = Object.keys(data.overrides.sites||{}).length ? late.length : data.success && data.now - data.success > settings.hours*3600;
  let status = run?.status || "empty";
  if (overdue && !["running","error","interrupted"].includes(status)) status = "late";
  const titles = {scheduled:"Geplante Ziele gesichert",ok:"Backup erfolgreich",error:"Backup fehlgeschlagen",partial:"Auswahl gesichert",
    late:"Backup überfällig",running:"Backup läuft",interrupted:"Backup abgebrochen",empty:"Noch kein Lauf im Verlauf"};
  const first = run?.repos.find(repo=>repo.size != null);
  const number = run ? count(run) + " von " + run.repos.length : (data.repos||[]).length;
  let sub = data.success ? "Letzte vollständige Sicherung am " + date(data.success) + " Uhr" :
    "Noch keine vollständige Sicherung erfasst.";
  if (status==="late" && late.length) sub="Ausstehend · "+late.map(esc).join(", ");
  if (status==="ok"||status==="scheduled") sub = "Abgeschlossen am " + date(run.end) + " Uhr";
  if (status==="running") {
    const active = run.repos.filter(x=>x.status==="running").length;
    const queued = run.repos.filter(x=>x.status==="pending").length;
    sub = active + " aktiv · " + queued + " in der Warteschlange · Start " + date(run.start);
    if (run.waiting) sub+=" · "+esc(run.waiting.name)+" wartet auf "+(waitingReasons[run.waiting.reason]||"Start");
    const forecast=data.forecast;
    if (forecast?.uncertain) sub+=" · Laufzeitprognose unsicher: länger als bisherige Vergleichsläufe";
    else if (forecast) {
      const finish=new Date((data.now+forecast.seconds)*1000).toLocaleTimeString("de-DE",{hour:"2-digit",minute:"2-digit"});
      sub+=` · Voraussichtliches Ende ca. ${finish} Uhr (noch ${duration(forecast.seconds)}, Schätzung aus ${forecast.samples} erfolgreichen ${forecast.samples===1?"Lauf":"Läufen"})`;
    } else sub+=" · Laufzeitprognose nach einem erfolgreichen Vergleichslauf verfügbar";
  }
  if (status==="error") sub = (phases[run.step]||"Fehler") + " · " + sub;
  const metrics = run ? [["server","Ziele erfolgreich",number],["clock","Dauer",elapsed(run)],
    ["box","Archivgröße",bytes(first?.size)],["compress","Kompression",method(run.compression)]] :
    [["server","Ziele",number],["compress","Kompression",method(settings.compression)],["clock","Warnung nach",settings.hours+" h"]];
  return `<section class="hero ${status}">
    <div class="eyebrow"><i></i>${run ? (status==="running"?"Aktueller Lauf":"Letzter Lauf"):"Backup-Status"}</div>
    <h2>${titles[status]}</h2><p>${sub}</p>
    <div class="metrics">${metrics.map(([i,k,v])=>`<div title="${k==="Archivgröße"?"Originalgröße des ersten erfassten Archivs":k}"><span>${icon(i)}${k}</span><strong>${v}</strong></div>`).join("")}</div>
  </section>`;
}
function target(repo, i) {
  const sym = repo.kind==="local"?"disk":repo.kind==="s3"?"cloud":"server";
  const detail = ["running","error"].includes(repo.status) ? phases[repo.step] :
    repo.step==="append" ? "Nur anhängen" : "";
  return `<button class="target" data-repo="${i}" type="button">
    <span class="tile ${sym}">${icon(sym)}</span>
    <span class="repo-name"><b>${esc(repo.name)}</b><small>${kinds[repo.kind]||"Repository"}${detail?" · "+detail:""}</small></span>
    <span class="runtime">${elapsed(repo)}</span>${badge(repo.status)}${icon("next")}</button>`;
}
function repositories() {
  const repos = (data.repos||[]).map(name => {
    const run = data.runs.find(r=>r.repos.some(x=>x.name===name));
    return run?.repos.find(x=>x.name===name) || data.lastResult?.[name] || {name,status:"empty"};
  });
  return `<section class="card targets"><div class="card-head"><h2>Backup-Ziele <span class="num">${repos.length}</span></h2>
    <span class="hint">Letzter Lauf je Ziel</span></div>
    ${repos.length ? repos.map(target).join("") :
      '<div class="empty"><b>Noch keine Ziele erfasst</b><p>Unter <a class="link" href="#sites">Standorte</a> kannst du Quellen einrichten und dein erstes Ziel anlegen.</p></div>'}
  </section>`;
}
function jobsLabel(value) {
  if (value === "all") return "Alle gleichzeitig";
  return value === 1 ? "Nacheinander" : "Max. " + value + " gleichzeitig";
}

function timerInfo() {
  const t = data.timer;
  if (!t || t.status === "unknown") return "Zeitplan unbekannt";
  if (data.now - t.recorded > 7200) return "Zeitplan erneut prüfen";
  if (t.status !== "active") return "Zeitplan inaktiv";
  const targets=Object.values(data.targets||{}).filter(x=>x.ready && (x.next||x.retry));
  if (!targets.length) return "Keine Termine";
  const nextTime=x=>x.retry||(!x.exhausted && x.due?0:x.next);
  const next=targets.sort((a,b)=>nextTime(a)-nextTime(b))[0];
  return nextTime(next)>data.now?next.retryText||next.nextText:"Sicherung fällig";
}

function quickSettings() {
  const individual=Object.values(data.overrides.sites||{}).some(s=>s.enabled && s.compression);
  return `<section class="card quick"><div class="card-head"><h2>Nächster Lauf</h2>
      <a href="#settings" title="Einstellungen" aria-label="Backup einstellen">${icon("settings")}</a></div>
    <div class="body">
      <dl class="plan">
        <div><dt>${icon("parallel")}Startmodus</dt><dd>${jobsLabel(settings.jobs)}</dd></div>
        <div><dt>${icon("compress")}Kompression</dt><dd>${individual?'<a href="#sites">Je Standort</a>':method(settings.compression)}</dd></div>
        <div><dt>${icon("clock")}Zeitplan</dt><dd><a href="#checks">${timerInfo()}</a></dd></div>
      </dl>
      <a href="#settings" class="link">Einstellungen anpassen ${icon("arrow")}</a>
    </div></section>`;
}

function jobSelector() {
  const modes = [
    ["one","serial","Nacheinander","Ein Ziel nach dem anderen"],
    ["limit","limited","Begrenzt","2 bis 8 gleichzeitig"],
    ["all","parallel","Alle gleichzeitig","Ein Prozess pro Ziel"]
  ];
  return `<div class="job-field">
    <div class="between"><b id="modeTitle">Wie sollen die Ziele starten?</b>
    <button class="inherit" type="button" id="inherit">Serverwert verwenden</button></div>
    <div class="modes" role="group" aria-labelledby="modeTitle">
      ${modes.map(([id,path,title,sub])=>`<button id="${id}" data-mode="${id}" type="button" aria-pressed="false">
        ${icon(path)}<span><b>${title}</b><small>${sub}</small></span>${icon("check")}</button>`).join("")}
    </div>
    <div id="limitControl" hidden><label for="jobs">Maximal gleichzeitig</label>
      <select id="jobs">${[2,3,4,5,6,7,8].map(n=>`<option value="${n}">${n} Ziele</option>`).join("")}</select>
    </div>
    <small id="modeSummary"></small></div>`;
}

let jobOverride, resourceBaseline;
function chooseMode(value) {
  jobOverride=value;
  const jobs = value ?? data.defaults.jobs;
  const selected = jobs === "all" ? "all" : jobs === 1 ? "one" : "limit";
  document.querySelectorAll("[data-mode]").forEach(button=>{
    button.setAttribute("aria-pressed", String(button.id === selected));
  });
  $("inherit").hidden = value == null;
  $("limitControl").hidden = selected !== "limit" || jobs > 8;
  if (selected === "limit" && jobs <= 8) $("jobs").value=String(jobs);
  $("modeSummary").textContent = (value == null ? "Serverwert aktiv · " : "Eigene Auswahl · ") + jobsLabel(jobs);
  const names=readyNames().filter(n=>siteProfile(n).enabled);
  const paced=jobs!==1 && (Number($("stagger").value||data.defaults.stagger)||Number($("load").value||data.defaults.load));
  const slots=jobs==="all" ? names.length : Math.min(jobs,names.length);
  const remaining=names.length-slots;
  const description=paced?"Weitere Ziele starten, sobald Abstand und Last es erlauben.":remaining ? "Sobald ein Ziel fertig ist, startet das nächste." :
    "Jedes ausgewählte Ziel startet sofort nach der Vorbereitung.";
  $("preview").innerHTML=names.length ? `
    <strong>${slots} von ${names.length}</strong><span> gleichzeitig möglich</span>
    <ul>${names.map((name,i)=>`<li>${icon("server")}<b>${esc(name)}</b><span class="${i<slots?"ready":""}">${i<slots&&(!i||!paced)?"Sofort":"Wartet"}</span></li>`).join("")}</ul>
    <p>${description}</p>` : "<p>Die Vorschau erscheint, sobald der Server die Ziele gemeldet hat.</p>";
}

function checks() {
  const tests=[
    ["doctor","Quellen und Ziele","Prüft die Erreichbarkeit und erkennt doppelte Borg-IDs.","bin/doctor.sh"],
    ["smoke","Restore-Test","Liest die neueste Dateiliste oder testet den konfigurierten Pfad per Dry-Run.","restore-smoke.sh"],
    ["verify","Datenintegrität","Prüft die Daten in allen Repositories. Das kann mehrere Stunden dauern.","weekly-check.sh"]
  ];
  const command = cmd => `<div class="command"><code>${esc(cmd)}</code><button type="button" data-copy title="Befehl kopieren" aria-label="Befehl kopieren">${icon("copy")}</button></div>`;
  return `${monitorPanel()}${packagePanel()}<section class="card checks"><div class="card-head"><h2>Letzte Prüfungen</h2><span class="hint">Auf dem Backup-Server ausführen</span></div>
    ${tests.map(([key,title,description,cmd])=>{
      const check=data.checks?.[key];
      return `<div class="test"><div class="between"><h3>${title}</h3>${badge(check?.status||"unseen")}</div>
        ${check?`<small>${date(check.time)} Uhr</small>`:""}<p>${description}</p><button class="link check-run" data-task="${key}">${icon("pulse")} Jetzt prüfen</button>${command("sudo /opt/borg-toolkit/"+cmd)}</div>`;
    }).join("")}
  </section>
  <div class="side">
    ${updatePanel()}
    <aside class="card"><h2>${icon("clock")} Backup-Timer</h2><h3>${timerInfo()}</h3>
      <small>${data.timer ? "Geprüft am "+date(data.timer.recorded)+" Uhr" : "Noch keine Messung"}</small>
      <p>Überwachung · ${({active:"aktiv",inactive:"inaktiv"})[data.timer?.supervision]||"unbekannt"}</p><p>Der Server meldet den Zeitplan bei der Zielprüfung, beim Backup und beim stündlichen Healthcheck.</p>
      <button class="link check-run" data-task="${data.timer?.status==="active"?"disable":"enable"}">${data.timer?.status==="active"?"Timer pausieren":"Timer aktivieren"}</button>
      ${command("systemctl status backup.timer")}</aside>
    <aside class="card"><h2>${icon("server")} Erste Sicherung</h2>
      <ol><li>Passphrase aus /etc/borg-toolkit/env sicher offline aufbewahren.</li>
      <li>Unter <a href="#sites" class="link">Standorte</a> Quellen und Ziele anlegen. Neue Ziele auf dem Server freigeben und Schlüssel sichern.</li>
      <li>Quellen und Ziele prüfen. Dann einen ersten Lauf ohne Bereinigung starten.</li></ol>
      ${command("sudo /opt/borg-toolkit/backup.sh --no-prune")}
      <p>Eine Datei in ein leeres Verzeichnis zurückholen und mit dem Original vergleichen. Erst danach die Timer aktivieren.</p>
      ${command("sudo /opt/borg-toolkit/restore.sh")}</aside>
  </div>`;
}

function advice(c) {
  if (c.startsWith("auto,")) return "Borg prüft jeden Block mit LZ4 und nutzt Zstd nur bei erwarteter Ersparnis. "+advice(c.slice(5));
  if (c === "none") return "Neue Daten werden ohne Kompression gespeichert.";
  if (c === "lz4") return "Sehr schnell und CPU-schonend. Die Archive können größer ausfallen.";
  if (!c.startsWith("zstd,")) return "Die Kompression ist auf dem Server konfiguriert.";
  const level = Number(c.split(",")[1]);
  if (level > 9) return "Hohe CPU-Last. Probiere Zstd 3 für kürzere Sicherungsläufe.";
  if (level > 4) return "Stärkere Kompression braucht mehr Rechenzeit. Bei langen Läufen hilft Zstd 3.";
  return "Gute Balance zwischen Laufzeit und Speicherbedarf für tägliche Backups.";
}
function renderHistory(all) {
  const filters = {all:"Alle Läufe",ok:"Erfolgreich",error:"Fehler und Abbrüche",partial:"Teilauswahl"};
  const rows = data.runs.map((r,i)=>({r,i})).filter(({r})=> !all || filter==="all" ||
    r.status===filter || (filter==="ok" && r.status==="scheduled") || (filter==="error" && r.status==="interrupted")).slice(0,all?60:5);
  return `<section class="card history"><div class="card-head"><h2>${all?"Sicherungsläufe":"Letzte Sicherungen"}</h2>
    ${all ? `<select id="filter" aria-label="Status filtern">${Object.entries(filters).map(([v,t])=>`<option value="${v}" ${filter===v?"selected":""}>${t}</option>`).join("")}</select>` :
    `<a class="link" href="#history">Alle anzeigen ${icon("arrow")}</a>`}</div>
    ${rows.length?`<div class="row columns"><span>Startzeit</span><span>Status</span><span>Ziele</span><span>Dauer</span><span>Kompression</span><span title="Maximal gleichzeitig aktive Zieljobs">Parallel</span></div>`:""}
    ${rows.map(({r,i})=>`<button type="button" class="row" data-run="${i}">
      <b>${date(r.start)}</b>${badge(r.status)}<span>${count(r)} / ${r.repos.length}</span>
      <span>${elapsed(r)}</span><span>${method(r.compression)}</span><span>${r.peak??"–"}</span>${icon("next")}</button>`).join("") ||
      '<div class="empty">Keine passenden Sicherungsläufe vorhanden.</div>'}</section>`;
}
function details(run,repo) {
  const title = repo ? esc(repo.name) : "Sicherung vom " + date(run.start);
  const rows = repo ? [repo] : run?.repos || [];
  $("details").innerHTML = `<div class="card-head"><h2 id="detailTitle">${title}</h2><button aria-label="Schließen" id="close">${icon("close")}</button></div>
    <div class="body">${run?`<small>Archivname</small><code>${esc(run.archive)}</code>`:"Noch keine Sicherung für dieses Ziel."}
    ${run?.jobs ? `<p>Maximal ${run.peak} gleichzeitig aktiv · Limit ${run.jobs} · ${method(run.compression)}</p>` : ""}
    ${rows.map(r=>`<div class="facts"><div class="between"><b>${esc(r.name)}</b>${badge(r.status)}</div>
      <p>${phases[r.step]||"–"} · ${date(r.start)} · ${elapsed(r)}</p>
      ${r.compression?`<p>--compression ${esc(r.compression)} · ${chunkLabels[r.chunks]}${r.attempt>1?" · Versuch "+r.attempt:""}</p>`:""}
      ${run?.overlap?.[r.name]?`<p>Überschneidung · ${run.overlap[r.name]==="skip"?"Verworfen":"Nachlauf vorgemerkt"}</p>`:""}
      ${Object.keys(r.sources||{}).length?`<p>Quellen · ${Object.keys(r.sources).map(esc).join(", ")} · ${r.excludeCount||0} eigene Ausschlüsse</p>`:""}
      ${["drop","shrink","empty"].includes(r.step)?`<p>Dieser Lauf zählt nicht als Erfolg. Alle Archive bleiben erhalten. Prüfe Quellen und Ausschlüsse vor einer Änderung der Grenzwerte.</p>`:""}
      ${r.files!=null?`<p>${r.files.toLocaleString("de-DE")} Dateien · ${bytes(r.size)} Originalgröße · ${bytes(r.added)} neu gespeichert</p>`:""}</div>`).join("")}
    ${run?.status==="error"?`<p>Fehler bei „${phases[run.step]||"Sicherung"}“. Details auf dem Server</p><code>journalctl -u backup.service -n 100</code>`:""}</div>`;
  $("close").onclick = ()=>$("details").close();
  $("details").showModal();
}

function preferencesForm() {
  previous = {...data.overrides};
  const options = [["lz4","LZ4 · Schnell"],...Array.from({length:22},(_,i)=>
    ["zstd,"+(i+1),"Zstd "+(i+1)+(i===2?" · Empfohlen":"")]),["none","Ohne Kompression"]];
  const numeric = (key,title,hint,max,suffix)=>`<div class="field"><label for="${key}">${title}<small>${hint}</small></label>
    <div><input id="${key}" type="number" min="${key==="hours"?1:0}" max="${max}" step="1" value="${previous[key]??""}" placeholder="${data.defaults[key]??0}"> ${suffix}</div></div>`;
  return `<form id="form" class="card">
    <div class="field"><b>Danger · Standort entfernen</b><button type="button" class="outline" id="danger">Mit Passwort öffnen</button></div>
    <div class="field"><label for="theme">Darstellung<small>Gilt sofort für diesen Browser, auch bei der Anmeldung.</small></label>
      <select id="theme"><option value="auto">Wie im System</option><option value="light">Hell</option><option value="dark">Dunkel</option></select></div>
    <div class="edit-section" id="resourceForm">${resourceFields(previous.resources)}</div>
    ${jobSelector()}
    ${numeric("stagger","Startabstand","Zusätzliche Jobs zeitversetzt starten, solange andere laufen. 0 startet ohne Abstand.",120,"Minuten")}
    ${numeric("load","Lastgrenze pro CPU","Bei 100 % wartet der nächste parallele Job ab einer Ein-Minuten-Last von 1 pro CPU. 0 deaktiviert die Grenze.",300,"%")}
    <div class="field"><label for="compression">Standardkompression<small id="advice">${advice(settings.compression)}</small></label>
      <select id="compression">${[["","Serverwert · "+method(data.defaults.compression)],...options].map(([v,t])=>
        `<option value="${v}" ${v===previous.compression?.replace(/^auto,/,"")?"selected":""}>${t}</option>`).join("")}</select></div>
    <div class="edit-section">${compressionCheck("compression",previous.compression)}</div>
    ${numeric("hours","Warnung bei überfälligem Backup","Für tägliche Ziele. Wochen- und Monatsziele erhalten die Stunden über 24 als Toleranz ab Termin.",720,"Stunden")}
    ${numeric("monitorMinutes","Erreichbarkeit prüfen","Intervall für Quellen und aktivierte Ziele. 0 deaktiviert die regelmäßige Messung.",1440,"Minuten")}
    ${numeric("updateDays","Nach Updates suchen","Prüft GitHub auf einen neueren Stand. 0 schaltet die automatische Prüfung aus.",30,"Tage")}
    ${numeric("packageDays","Systemupdates prüfen","Aktualisiert die APT-Paketlisten und erstellt eine Vorschau. Installation nur nach Bestätigung. 0 deaktiviert die Prüfung.",30,"Tage")}
    <div id="mailPanel" class="field">${mailPanel()}</div>
    <div class="field"><label for="alerts">Meldungen der Überwachung<small>Ausfälle, Entwarnungen, Restore-Tests und Updates über die eingerichteten Kanäle melden.</small></label>
      <select id="alerts">${monitorOptions(previous.alerts)}</select></div>
    <div class="actions"><button type="button" class="outline" id="reset">Serverwerte übernehmen</button>
      <button class="primary" type="submit" id="save">Änderungen speichern</button></div>
  </form>
  <aside class="card"><h2>${icon("parallel")} Vorschau für alle Ziele</h2>
    <div id="preview" aria-live="polite"></div>
    <h3>Notfallarchiv</h3>
    <p>Alle Toolkit-Einstellungen und Schlüssel verschlüsselt auf einen frischen Server übertragen.</p>
    <div class="tools"><button id="fullExport" class="outline">Exportieren</button>
    <button id="fullImport" class="outline">Importieren</button></div>
    ${data.encryptedStorage?'<p>LUKS beim letzten Abgleich erkannt.</p>':'<p class="attention">LUKS-Schutz nicht bestätigt. Vor dem Import mit configctl.sh protection prüfen.</p>'}
    <h3>Aktuelle Serverlast</h3>
    <p>${data.cpu.load.toLocaleString("de-DE")} · ${data.cpu.cores} verfügbare CPUs</p>
    <button class="link" type="button" id="gentle">5 Min. Abstand und 90 % einsetzen</button>
    <h3>Ab dem nächsten Lauf</h3>
    <p>Die Auswahl gilt für neue Sicherungen. Parallele Jobs lesen die Quelle mehrfach und teilen sich die Bandbreite.</p>
    <p>Die Kompression einzelner Standorte hat Vorrang vor dem Standardwert.</p>
    <a class="link" href="#history">Zum Verlauf ${icon("arrow")}</a></aside>`;
}
function warn(message) {
  $("warning").textContent=message;
  $("warning").hidden=!message;
}
function toast(message) {
  $("toast").textContent=message;
  $("toast").hidden=false;
  clearTimeout(toastTimer);
  toastTimer=setTimeout(()=>$("toast").hidden=true,3400);
}
function formValues() {
  const next={};
  if ($("compression").value) next.compression=compressionValue("compression");
  const limits=resourceValues();
  if (Object.keys(limits).length) next.resources=limits;
  if (jobOverride!=null) next.jobs=jobOverride;
  for (const id of ["hours","stagger","load","monitorMinutes","updateDays","packageDays","alerts"]) if ($(id).value) next[id]=Number($(id).value);
  return next;
}
function changed() {
  const values=formValues();
  return JSON.stringify(values.resources)!==resourceBaseline || ["compression","jobs","hours","stagger","load","monitorMinutes","updateDays","packageDays","alerts"].some(key=>previous[key]!==values[key]);
}
window.addEventListener("beforeunload",e=>{
  if ($("form") && changed()) {
    e.preventDefault();
    e.returnValue="";
  }
});
async function save(e) {
  e.preventDefault();
  const next=formValues();
  $("save").disabled=true;
  try {
    const response=await fetch("/api/settings",{method:"POST",
      headers:{"Content-Type":"application/json","X-Borg-Toolkit":"1"},
      body:JSON.stringify({settings:next,previous})});
    const result=await response.json();
    if (!response.ok) return warn(result.error || "Speichern fehlgeschlagen.");
    data.overrides=result;
    data.invalid=false;
    render();
    toast("Gespeichert. Gilt ab dem nächsten Lauf.");
  } catch {
    warn("Server nicht erreichbar. Einstellungen bitte überprüfen.");
  } finally {
    if ($("save")) $("save").disabled=false;
  }
}
function render() {
  if (!data) return;
  settings={...data.defaults,...data.overrides};
  warn(data.invalid?"Ungültige Einstellungsdatei. Vor dem nächsten Backup auf dem Server prüfen.":"");
  const certWarning=$("certificateWarning");
  certWarning.hidden=!data.tlsExpires || data.tlsExpires-data.now>30*86400;
  if (!certWarning.hidden) {
    const expires=new Date(data.tlsExpires*1000).toLocaleDateString("de-DE");
    certWarning.textContent="HTTPS-Zertifikat gültig bis "+expires+" · Jetzt unter Zugang erneuern";
  }
  showJob(data.job);
  $("startBackup").hidden=!["overview","sites"].includes(page);
  $("startBackup").onclick=startBackup;
  $("startBackup").disabled=data.job.status==="running" || data.runs[0]?.status==="running";
  $("title").textContent=pages[page];
  $("pageHelp").innerHTML=helpLink(helpPages[page]);
  $("host").innerHTML=icon("server")+esc(data.host);
  $("time").textContent="Stand "+new Date(data.now*1000).toLocaleTimeString("de-DE");
  document.querySelectorAll("nav a").forEach(a=>a.setAttribute("aria-current",a.hash==="#"+page?"page":"false"));
  $("content").className=["history","sites","storage"].includes(page)?"":"layout";
  if (page==="settings") {
    $("content").innerHTML=preferencesForm();
    resourceBaseline=JSON.stringify(formValues().resources);
    $("resourceForm").onclick=e=>{
      if(e.target.closest("#addWindow")) $("rateWindows").insertAdjacentHTML("beforeend",rateWindow());
      e.target.closest(".removeWindow")?.closest(".window").remove();
    };
    $("danger").onclick=danger;
    $("theme").value=appearance.mode;
    $("theme").onchange=event=>appearance.set(event.target.value);
    $("fullExport").onclick=()=>recoveryDialog(false);
    $("fullImport").onclick=()=>recoveryDialog(true);
    $("form").onsubmit=save;
    $("mailPanel").onclick=e=>{
      if (e.target.closest("#configureMail")) editMail();
      if (e.target.closest("#testMail")) testMail();
    };
    chooseMode(previous.jobs);
    $("one").onclick=()=>chooseMode(1);
    $("limit").onclick=()=>chooseMode(Number($("jobs").value));
    $("all").onclick=()=>chooseMode("all");
    $("load").oninput=$("stagger").oninput=()=>chooseMode(jobOverride);
    $("gentle").onclick=()=>{
      $("stagger").value="5";
      $("load").value="90";
      chooseMode((jobOverride??data.defaults.jobs)===1?2:jobOverride);
    };
    $("inherit").onclick=()=>chooseMode();
    $("jobs").onchange=()=>chooseMode(Number($("jobs").value));
    $("compressionAuto").onchange=$("compression").onchange=()=>{
      showCompression("compression",data.defaults.compression);
      $("advice").textContent="Zstd-Stufen 1 bis 22. Ein Standort kann diesen Wert überschreiben.";
    };
    $("compression").onchange();
    $("reset").onclick=()=>{
      for (const id of ["hours","compression","stagger","load","monitorMinutes","updateDays","packageDays","alerts"]) $(id).value="";
      chooseMode();
      $("resourceForm").innerHTML=resourceFields();
      $("compression").onchange();
      toast("Zum Übernehmen bitte speichern.");
    };
  } else if (page==="storage") {
    storagePage();
  } else if (page==="restore") {
    restorePage();
  } else if (page==="sites") {
    sitesPage();
  } else if (page==="checks") {
    $("content").innerHTML=checks();
    document.querySelectorAll("[data-safetest]").forEach(b=>b.onclick=()=>confirmJob("safetest",b.dataset.safetest));
  } else if (page==="history") {
    $("content").innerHTML=renderHistory(true);
    $("filter").onchange=e=>{filter=e.target.value; render();};
  } else {
    $("content").innerHTML=hero()+operationsAlert()+resourcePanel()+repositories()+quickSettings()+renderHistory(false);
  }
}
async function refresh(manual=false,polling=false) {
  if (busy) return;
  if (manual && page==="settings" && $("form") && changed() &&
      !window.confirm("Ungespeicherte Änderungen verwerfen und neu laden?")) return;
  busy=true;
  $("refresh").disabled=true;
  try {
    const requestedPage=page;
    const res=await fetch("/api/status", polling?{headers:{"X-Borg-Poll":"1"}}:{});
    if (res.status===401) return location.reload();
    if (!res.ok) throw Error();
    const fresh=await res.json();
    if ($("editor").open) return;
    if (page==="settings" && $("form") && (page!==requestedPage || (!manual && changed()))) return;
    data=fresh;
    render();
    if (manual) toast("Status aktualisiert");
  } catch {
    warn("Status konnte nicht geladen werden. Verbindung und Dienst prüfen.");
    if (!data) $("content").textContent="";
  } finally {
    busy=false;
    $("refresh").disabled=false;
  }
}
function navigate() {
  if (location.hash==="#new-source") {
    window.history.replaceState(null,"","#sites");
    page="sites";
    refresh().then(()=>{if(data) sourceHelp();});
    return;
  }
  const id=location.hash.slice(1);
  if (page==="settings" && $("form") && changed() &&
      !window.confirm("Seite verlassen und ungespeicherte Änderungen verwerfen?")) {
    window.history.replaceState(null, "", "#settings");
    return;
  }
  page=Object.hasOwn(pages,id)?id:"overview";
  if ($("editor").open) $("editor").close();
  if ($("details").open) $("details").close();
  render();
  window.scrollTo(0,0);
  if (!data || page!=="settings") refresh();
}
$("editor").onclick=$("content").onclick=e=>{
  const button=e.target.closest("button");
  if (!button) return;
  if (button.hasAttribute("data-toolkit")) chooseToolkit();
  if (button.hasAttribute("data-toolkit-latest")) chooseToolkit(true);
  if (button.dataset.task) confirmJob(button.dataset.task);
  if (button.dataset.packageScope) reviewPackages(button.dataset.packageScope);
  if (button.hasAttribute("data-copy")) {
    const code=button.previousElementSibling;
    if (navigator.clipboard) {
      navigator.clipboard.writeText(code.textContent).then(()=>toast("Befehl kopiert"),()=>toast("Bitte den Befehl manuell kopieren."));
    } else {
      window.getSelection().selectAllChildren(code);
      toast("Befehl markiert. Jetzt kopieren.");
    }
  }
  if (button.dataset.run!=null) details(data.runs[button.dataset.run]);
  if (button.dataset.repo!=null) {
    const name=data.repos[button.dataset.repo];
    const run=data.runs.find(r=>r.repos.some(x=>x.name===name));
    const archived=data.lastResult?.[name];
    details(run||archived,run?.repos.find(x=>x.name===name)||archived||{name,status:"empty"});
  }
};
document.querySelectorAll("[data-icon]").forEach(el=>el.insertAdjacentHTML("afterbegin",icon(el.dataset.icon)));
$("logout").onclick=async()=>{
  try {
    const response=await fetch("/api/logout",{method:"POST",
      headers:{"Content-Type":"application/json","X-Borg-Toolkit":"1"},body:"{}"});
    if (!response.ok && response.status!==401) throw Error();
    location.reload();
  } catch {warn("Abmeldung fehlgeschlagen. Verbindung prüfen.");}
};
$("refresh").onclick=()=>refresh(true);
window.addEventListener("hashchange",navigate);
navigate();
setInterval(()=>{
  if (!document.hidden && page!=="restore" && page!=="settings" && !$("editor").open && !$("details").open && !$("content").contains(document.activeElement) && !window.getSelection().toString()) refresh(false,true);
},15000);
