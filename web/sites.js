"use strict";

const siteKinds = {local:"Lokale Festplatte",ssh:"SSH / Borg-Host",nfs:"NFS",smb:"SMB",s3:"S3 über rclone",native:"Serverkonfiguration"};
const weekdays = ["Montag","Dienstag","Mittwoch","Donnerstag","Freitag","Samstag","Sonntag"];
const addresses = {
  local:["/srv/backups/borg","Absoluter Pfad zu einem eigenen Repository. Bei Wechselmedien den Mount separat absichern."],
  ssh:["ssh://user@host:22/./borg/repo","Ohne Passwort. Bei der Freigabe erhältst du den öffentlichen SSH-Schlüssel für den Hoster."],
  smb:["//nas/backups","Nur //Server/Freigabe angeben. Das Toolkit legt dort einen Unterordner mit der Standortkennung an."],
  nfs:["nas:/export/backups","Das Toolkit verwendet einen eigenen Unterordner mit dem Namen des Ziels."],
  s3:["remote:bucket/repo","Experimentell. rclone auf dem Server einrichten. Nur als zusätzliche Kopie verwenden."],
  native:["","Die Verbindung wird über die Konfigurationsdatei auf dem Server verwaltet."]
};
const defaultSite = {kind:"local", address:"", location:"", offsite:false, append:false, enabled:true,
  cadence:"daily", day:1, at:"02:30", compression:"", chunks:"standard", keep:0, upload:0, io:"", network:"internet", sources:[], capacity:0, retries:3, delay:5,
  overlap:"queue",checkpoint:5,monitor:true,protect:false,externalDays:0,integrityDays:0,restoreTest:"off",testDays:7,sampleMiB:64,
  days:[],excludes:[],minFiles:1,maxDrop:50,maxSizeDrop:0,keepDaily:0,keepWeekly:0,keepMonthly:0,keepYearly:0};
const retention={keep:"Letzte",keepDaily:"Täglich",keepWeekly:"Wöchentlich",keepMonthly:"Monatlich",keepYearly:"Jährlich"};
function retentionSummary(site) {
  return Object.keys(retention).filter(k=>site[k]).map(k=>retention[k]+" "+site[k]).join(" · ")||"Alle Archive";
}
const chunkLabels = {standard:"Standard · 2 MiB",fine:"Fein · 512 KiB",extra:"Sehr fein · 128 KiB"};
function options(items, selected) {
  return Object.entries(items).map(([v,t])=>`<option value="${esc(v)}" ${String(selected)===v?"selected":""}>${esc(t)}</option>`).join("");
}
function siteSchedule(s) {
  if (!s.enabled) return "Pausiert";
  if (s.cadence==="hourly") return "Stündlich · Minute "+s.at.slice(3);
  if (s.cadence==="weekdays") return s.days.map(day=>weekdays[day-1].slice(0,2)).join(", ")+" · "+s.at;
  const terms={daily:"Täglich", weekly:weekdays[s.day-1], monthly:"Monatlich am "+s.day+"."};
  return s.cadence==="manual" ? "Nur manuell" : terms[s.cadence]+" · "+s.at;
}
function siteNames() {
  return [...new Set([...(data.repos||[]), ...Object.keys(data.overrides.sites||{})])].sort();
}
function siteProfile(name) {
  return Object.hasOwn(data.overrides.sites||{},name) ? {...defaultSite,...data.overrides.sites[name]} : {...defaultSite, kind:"native"};
}
function siteCommand(cmd) {
  return `<div class="command"><code>${esc(cmd)}</code><button type="button" data-copy title="Kopieren" aria-label="Befehl kopieren">${icon("copy")}</button></div>`;
}
function siteBox(name) {
  const s=siteProfile(name), info=data.targets?.[name]||{};
  const ready=info.ready, draft=!ready && s.kind!=="native";
  const kind=s.kind==="native"? "Server":kinds[s.kind];
  const latest=data.lastGood?.[name] || data.runs.flatMap(r=>r.repos).find(r=>r.name===name && r.status==="ok") || data.lastResult?.[name];
  const level=s.compression || settings.compression;
  const status=!ready?"Freigabe fehlt":!s.enabled?"Pausiert":info.exhausted?"Fehler":info.retry?"Neuer Versuch":info.late?"Überfällig":info.due?"Fällig":"Aktiv";
  const badgeColor=!ready||!s.enabled?"pending":info.exhausted||info.late?"error":info.due?"running":"ok";
  const keep=s.append||data.inventory?.[name]?.protected?"Nur anhängen":s.protect?"Löschschutz":retentionSummary(s);
  const next=!info.exhausted && (info.due||info.retry) ?
    (info.retry>data.now?info.retryText:"Beim nächsten Timer") : info.nextText||"–";
  const tile=s.kind==="local"?"disk":s.kind==="s3"?"cloud":"server";
  return `<article class="card sitebox">
    <div class="site-title"><span class="tile ${tile}">${icon(tile)}</span>
      <div><h2>${esc(name)}</h2><small>${kind}${s.location?" · "+esc(s.location):""}${s.offsite?" · Extern":""}</small></div>
      <span class="badge ${badgeColor}">${status}</span>
    </div>
    <dl class="plan">
      <div><dt>${icon("clock")}Zeitplan</dt><dd>${siteSchedule(s)}</dd></div>
      <div><dt>${icon("compress")}Kompression</dt><dd>${method(level)}</dd></div>
      <div><dt>${icon("grid")}Blockgröße</dt><dd>${chunkLabels[s.chunks].split(" · ")[1]}</dd></div>
      <div><dt>${icon("box")}Aufbewahrung</dt><dd>${data.overrides.sites?.[name]||data.inventory?.[name]?.protected?keep:"Serverregel"}</dd></div>
    </dl>
    <div class="site-status">${ready?`<small>${info.retry?"Wiederholung "+info.attempts+" von "+s.retries:"Nächster Termin"}</small><b>${esc(next)}</b>
      <small>Zuletzt neu gespeichert · ${bytes(latest?.added)}</small>
      <small>${info.queued?"Nachlauf vorgemerkt":info.skipped?"Überlappenden Termin verworfen":""}</small>
      <small>${reachLabel("repo",name)} · ${s.restoreTest==="off"?"Test aus":testLabel(name)}</small>`:
      draft && data.webSetup && s.kind!=="s3"?`<small>${esc(s.address)}</small><button class="primary" data-activate="${esc(name)}">Standort freigeben</button>`:
      draft?`<small>Einmal auf dem Server freischalten</small>${s.kind==="smb"?siteCommand("sudo /opt/borg-toolkit/bin/smb-credentials.sh "+name):""}${siteCommand("sudo /opt/borg-toolkit/bin/activate.sh "+name)}`:
      "<small>Die Serverkonfiguration für dieses Ziel fehlt.</small>"}
    </div>
    <div class="site-actions">
      <button class="link" data-edit="${esc(name)}">${icon("settings")} Bearbeiten</button>
      ${draft && !Object.hasOwn(data.inventory||{},name)?`<button data-discard="${esc(name)}">Entwurf löschen</button>`:`<button data-clone="${esc(name)}">${icon("copy")} Duplizieren</button>`}
    </div>
  </article>`;
}
function sitesPage() {
  const names=siteNames();
  const timerActive=data.timer?.status==="active";
  const active=names.filter(name=>data.targets?.[name]?.ready && siteProfile(name).enabled);
  const external=active.filter(name=>siteProfile(name).offsite);
  const markup=`<section class="site-toolbar">
      <div><b>${active.length} aktive Ziele</b> · ${external.length} als extern markiert
        <small>Zeitpläne in Serverzeit (${esc(data.timezone||"lokal")}). „Aktiv“ zeigt die Konfiguration, keine geprüfte Kopie.</small></div>
      <div class="tools"><button id="fullExport" class="link">Notfallarchiv</button><button id="import" class="outline">Profile importieren</button>
        <input id="file" type="file" accept=".json,application/json" hidden>
        <button id="export" class="outline">Profile exportieren</button>
        <button id="addSite" class="primary">＋ Standort anlegen</button></div>
    </section>
    <div class="timer-line"><span>${icon("clock")} ${timerActive?"Automatik aktiv":"Automatik prüfen"} · ${timerInfo()}</span>
      <button class="link" data-task="${timerActive?"disable":"enable"}">${timerActive?"Timer pausieren":"Timer aktivieren"}</button></div>
    ${names.length?`<div class="site-grid">${names.map(siteBox).join("")}</div>`:
    `<div class="card start-sites"><h2>Dein erstes Backup-Ziel</h2><p>Lege einen Standort an und wähle, welche Daten er wie oft sichern soll. Mit dem Profil „Monatsarchiv“ kannst du teuren Speicher gezielt nutzen.</p><button class="primary" data-new>Ersten Standort anlegen</button></div>`}
    <div class="card sourcepanel"><div class="card-head"><h2>Quellen und Kopien</h2>
      <button class="link" id="sourceHelp">＋ Quelle einrichten</button></div>
    ${(data.sources||[]).map(id=>{
      const assigned=active.filter(n=>!siteProfile(n).sources.length||siteProfile(n).sources.includes(id));
      const seen=new Set(), copies=[];
      const lines=assigned.map(n=>{
        const good=data.lastGood?.[n], info=data.targets[n];
        const newer=good?.sources?.[id] && good.sources[id]===data.sourceVersions?.[id] && good.end>=data.inventory[n].since;
        const reason=!newer?"Nachweis fehlt":info.late?"überfällig":data.failedByRepo?.[n]?"Fehler":
          !good.repoId?"ID fehlt":seen.has(good.repoId)?"gleiches Repository":"";
        if (!reason) {copies.push(n); seen.add(good.repoId);}
        return esc(n)+" · "+(reason||date(good.end))+(good?.excludeCount?" · mit Filtern":"");
      });
      return `<div class="source-row"><b>${esc(id)}</b><span>${copies.length} von ${assigned.length} erfolgreich · ${copies.filter(n=>external.includes(n)).length} extern</span>
        <small>${lines.join("<br>")||"Keinem aktiven Ziel zugeordnet"}</small></div>`;
    }).join("")||'<p>Richte eine Quelle ein oder verwende die lokalen Pfade aus der Serverkonfiguration.</p>'}
    <p>Gezählt werden erfolgreiche Läufe mit der aktuellen Quelle je unterschiedlicher Repository-ID. Filter können einzelne Dateien ausschließen. Plane getrennte Medien, eine räumlich getrennte Kopie und eine zusätzliche Offline-Kopie. Teste regelmäßig eine Wiederherstellung. Die Zuordnung allein belegt keine 3-2-1-Sicherung.</p></div>
    <p class="site-note">JSON enthält Standortadressen, Zielregeln und Webeinstellungen. Passphrasen, Schlüssel, Quellpfade und Hooks gehören in den separaten, geschützten Recovery-Export.</p>`;
  $("content").innerHTML=markup;
  $("addSite").onclick=()=>editSite();
  $("content").querySelector("[data-new]")?.addEventListener("click",()=>editSite());
  $("content").querySelectorAll("[data-edit]").forEach(b=>b.onclick=()=>editSite(b.dataset.edit));
  $("content").querySelectorAll("[data-clone]").forEach(b=>b.onclick=()=>editSite(b.dataset.clone,true));
  $("content").querySelectorAll("[data-discard]").forEach(b=>b.onclick=async()=>{
    if (!confirm("Diesen noch nicht eingerichteten Standort aus dem Entwurf entfernen?")) return;
    const updated=structuredClone(data.overrides);
    delete updated.sites[b.dataset.discard];
    await submitSites("/api/sites",{settings:updated});
  });
  $("content").querySelectorAll("[data-activate]").forEach(b=>b.onclick=()=>activateSite(b.dataset.activate));

  $("sourceHelp").onclick=sourceHelp;
  $("fullExport").onclick=()=>recoveryDialog(false);
  $("export").onclick=exportSites;
  $("import").onclick=()=>$("file").click();
  $("file").onchange=importSites;
}
function openEditor(title, body) {
  const modal=$("editor");
  modal.innerHTML=`<div class="card-head"><h2 id="editorTitle">${title}</h2><button id="cancelEdit" aria-label="Schließen">${icon("close")}</button></div>
    ${body}<div id="siteError" role="alert" hidden></div>`;
  modal.onclose=()=>{if (!modal.open) modal.querySelectorAll('input[type="password"],.smb-fields input').forEach(input=>input.value="");};
  $("cancelEdit").onclick=()=>modal.close();
  if (!modal.open) modal.showModal();
}
function siteError(message) {
  if (!$("editor").open) return warn(message);
  $("siteError").textContent=message;
  $("siteError").hidden=false;
  $("siteError").scrollIntoView({block:"nearest"});
}
function danger() {
  openEditor("Danger · Verwaltung entsperren",`<form id="unlock" class="edit-section">
    ${helpLink("entfernen","Was wird entfernt?")}
    ${confirmPassword}<button class="primary">Entsperren</button></form>`);
  $("unlock").onsubmit=async event=>{
    event.preventDefault();
    const form=event.target;
    try {
      const response=await fetch("/api/danger",{method:"POST",headers:{"X-Borg-Toolkit":"1","Content-Type":"application/json"},
        body:JSON.stringify({current:$("approvePassword").value})});
      if (!form.isConnected || !$("editor").open) return;
      if (!response.ok) return siteError((await response.json()).error||"Zugang prüfen.");
      const names=Object.keys(data.inventory||{});
      openEditor("Danger · Standorte",`<div class="edit-section">${names.map(n=>
        `<button class="outline" data-remove-site="${esc(n)}">${esc(n)} entfernen</button>`).join("")||"Keine freigegebenen Standorte."}</div>`);
      for(const b of $("editor").querySelectorAll("[data-remove-site]")) b.onclick=()=>removeSite(b.dataset.removeSite);
    } catch {siteError("Verbindung prüfen.");}
  };
}
function removeSite(name) {
  openEditor("Standort entfernen",`<form id="removeSiteForm" class="edit-section">
    <p>Der Standort <b>${esc(name)}</b> wird aus dem Toolkit entfernt. Die Daten im Repository bleiben auf dem Speicher erhalten. Bei einem lokalen Ziel bleibt auch der Ordner unverändert.</p>
    <p>Der Standort wird aus Zeitplänen, Statusanzeige und Konfiguration entfernt. Du kannst dieselbe Adresse später erneut einrichten.</p>
    ${confirmPassword}
    <button class="primary">Standort aus Toolkit entfernen</button>
  </form>`);
  $("removeSiteForm").onsubmit=e=>{
    e.preventDefault();
    if (!confirm(`Standort ${name} wirklich aus dem Toolkit entfernen? Repository-Daten bleiben erhalten.`)) return;
    runJob({action:"targetRemove",name,current:$("approvePassword").value},()=>toast("Standort entfernt. Repository-Daten wurden beibehalten."));
  };
}
const sshProviders={
  hetzner:{label:"Hetzner Storage Box",suffix:".your-storagebox.de",user:"u769126",port:"23",path:"./borg/borg-toolkit/repo",
    hint:"Benutzer und Host mit der Storage Box abgleichen. Für Borg den SSH-Zugang auf Port 23 aktivieren.",
    key:"Hinterlege den öffentlichen Schlüssel bei deiner Hetzner Storage Box."},
  borgbase:{label:"BorgBase",suffix:".repo.borgbase.com",urlOnly:true,
    hint:"Kopiere die vollständige SSH-URL deines Repositorys bei BorgBase und füge sie hier ein.",
    key:"Füge den Schlüssel bei BorgBase hinzu und weise ihn dem Repository mit den gewünschten Rechten zu."},
  rsync:{label:"rsync.net",suffix:".rsync.net",user:"",host:"",port:"22",path:"",
    hint:"Zugewiesenen Host und Pfad im Home-Verzeichnis angeben oder Benutzer@Host:Pfad ins Feld „Benutzer“ einfügen. Das Toolkit nutzt auf rsync.net automatisch borg14.",
    key:"Nach dem Speichern mit dem rsync.net-Passwort anmelden. Das Toolkit hinterlegt den Schlüssel automatisch. Halte den vom Anbieter bestätigten SSH-Hostfingerabdruck bereit."}
};

function connectionHelp(kind,provider="custom",address="") {
  if (kind!=="ssh") return helpLink(({native:"standorte",local:"lokaler-speicher"})[kind]||kind,"Hilfe zu "+siteKinds[kind]);
  if (address) {
    const host=address.split("/")[2]?.split("@").pop().split(":")[0].toLowerCase();
    provider=Object.keys(sshProviders).find(id=>host?.endsWith(sshProviders[id].suffix))||"custom";
  }
  return helpLink(({custom:"ssh",rsync:"rsyncnet"})[provider]||provider,"Hilfe zu "+(sshProviders[provider]?.label||"SSH")+" und Zugriffsrechten");
}

// Keep the original URL as the only stored connection field, including for JSON profiles.
function sshEditor(locked,site,draft) {
  const rsyncHost=/^(?:[a-z0-9][a-z0-9-]*\.)+rsync\.net\.?$/i;
  const provider=$("sshProvider"), address=$("address"), user=$("sshUser"), host=$("sshHost");
  const port=$("sshPort"), path=$("sshPath"), fields=$("sshFields");
  const saved=draft?.endpoints||{};
  let active="";
  if (draft) address.value=saved.custom??address.value;
  if (!draft && !locked && site.kind==="ssh") {
    if (/^ssh:\/\/[^@]+@[^/:]+\.repo\.borgbase\.com(?::\d+)?\//i.test(site.address)) provider.value="borgbase";
    const match=site.address.match(/^ssh:\/\/([^@]+)@([^:]+):(\d+)\/(\.\/.+)$/);
    if (match) {
      const preset=Object.keys(sshProviders).find(id=>!sshProviders[id].urlOnly && match[2].toLowerCase().endsWith(sshProviders[id].suffix));
      if (preset) {
        provider.value=preset;
        saved[preset]={user:match[1],host:match[2],port:match[3],path:match[4]};
      }
    }
  }
  function remember() {
    if (active) saved[active]={user:user.value,host:host.value,port:port.value,path:path.value};
    else saved.custom=address.value;
    return saved;
  }
  function compose() {
    const name=user.value.trim(), server=host.value.trim(), folder=path.value.trim();
    const fullPath=folder.startsWith("/")?folder:folder.startsWith("./")?"/"+folder:"/./"+folder;
    user.setCustomValidity(/^\w[\w.-]*$/.test(name)?"":"SSH-Benutzernamen ohne @ eintragen.");
    host.setCustomValidity(/^[a-zA-Z0-9][a-zA-Z0-9.-]*$/.test(server)?"":"Nur den Hostnamen ohne Benutzer, Port oder Pfad eintragen.");
    if (active==="rsync" && !rsyncHost.test(server)) host.setCustomValidity("Zugewiesenen Host unter rsync.net eintragen. Für andere Hosts Custom wählen.");
    port.setCustomValidity(/^[1-9]\d{0,4}$/.test(port.value)?"":"Port als Zahl von 1 bis 65535 eingeben.");
    const url=`ssh://${name}@${server}:${port.value}${fullPath}`;
    const valid=/^[\w./~-]+$/.test(folder) && !folder.split("/").includes("..") && /[^./]/.test(folder);
    path.setCustomValidity(!valid?"Repository-Pfad ohne Leerzeichen und ohne .. eintragen.":url.length>512?"Zieladresse zu lang.":"");
    if (active==="rsync" && folder.startsWith("/")) path.setCustomValidity("Relativen Pfad im Home-Verzeichnis angeben, z. B. backup-server01.");
    address.value=name && server && port.value && folder?url:"";
  }
  function show() {
    const kind=$("kind").value, ssh=kind==="ssh";
    $("sshProviderLabel").hidden=!ssh || locked;
    const selected=ssh && !locked?sshProviders[provider.value]:null;
    $("targetHelp").innerHTML=connectionHelp(kind,provider.value,locked?site.address:"");
    const next=selected && !selected.urlOnly?provider.value:"";
    const preset=sshProviders[next];
    if (active!==next) {
      remember();
      active=next;
      if (preset) {
        const values=saved[next]||preset;
        user.value=values.user;
        host.value=values.host??(user.value?user.value+preset.suffix:"");
        port.value=values.port;
        path.value=values.path;
      } else address.value=saved.custom;
    }
    fields.hidden=fields.disabled=!preset;
    address.readOnly=locked || Boolean(preset);
    address.placeholder=selected?.urlOnly?"ssh://ID@ID.repo.borgbase.com/./repo":preset?"Wird aus den Angaben oben erstellt":addresses[kind][0];
    $("borgbaseAccess").hidden=selected!==sshProviders.borgbase;
    $("addressHelp").textContent=selected?.hint || (data.webSetup && kind==="local"?localHint:addresses[kind][1]);
    $("getSshKey").hidden=selected===sshProviders.rsync || (locked && isRsyncSite(site));
    $("keyHint").textContent=selected?.key || "Hinterlege den öffentlichen Schlüssel beim SSH-Anbieter, bevor du den Standort freigibst.";
    if (selected===sshProviders.rsync && !data.webSetup) $("keyHint").textContent="Automatische Einrichtung erfordert die Webfreigabe. Verwende sonst den SSH-Assistenten auf der VM.";
    if (preset) {
      const rsync=active==="rsync";
      user.placeholder=rsync?"12345":"";
      host.placeholder=rsync?"ch-s011.rsync.net":"";
      path.placeholder=rsync?"backup-server01":"";
      let generated=user.value?user.value+preset.suffix:"";
      user.onpaste=rsync?event=>{
        const parts=event.clipboardData.getData("text/plain").trim().match(/^([\w.-]+)@([\w.-]+):([\w./~-]+)$/);
        if (!parts || !rsyncHost.test(parts[2])) return;
        event.preventDefault();
        user.value=parts[1];
        host.value=parts[2];
        path.value=parts[3];
        compose();
      }:null;
      user.oninput=rsync?null:()=>{
        const updated=user.value.trim()?user.value.trim()+preset.suffix:"";
        if (!host.value || host.value===generated) host.value=updated;
        generated=updated;
      };
      compose();
    }
  }
  fields.oninput=compose;
  provider.onchange=show;
  return {show,remember};
}

function editSite(name="",clone=false,pane="target",draft=null) {
  const existing=name&&!clone;
  const s=name?{...siteProfile(name)}:{...defaultSite};
  if (clone) {s.address=""; if(s.kind==="native") s.kind="local";}
  const locked=existing && Object.hasOwn(data.inventory||{},name);
  const types=locked||s.kind==="native"?{[s.kind]:siteKinds[s.kind]}:Object.fromEntries(Object.entries(siteKinds).filter(([k])=>k!=="native"));
  const levels={"":"Global übernehmen","none":"Ohne","lz4":"LZ4 · Schnell"};
  for(let n=1;n<=22;n++) levels["zstd,"+n]="Zstd "+n+(n===3?" · Ausgewogen":n===19?" · Kompakt":"");
  const sourceNames=[...new Set([...(data.sources||[]),...s.sources])];
  openEditor(existing?"Standort bearbeiten":clone?"Standort duplizieren":"Standort anlegen",`
    <form id="siteForm">
    <div class="profile-tabs" role="group" aria-label="Standort-Einstellungen">
      ${Object.entries({target:"Ziel",sources:"Quellen",plan:"Zeitplan",retention:"Aufbewahrung",storage:"Betrieb",guard:"Schutz & Tests"}).map(([k,v])=>`<button type="button" data-pane="${k}">${v}</button>`).join("")}
    </div>
    <div class="edit-section" data-section="target">
      <div class="edit-row"><label>Kennung<input required id="siteName" maxlength="96" placeholder="z. B. archiv-berlin" value="${existing?esc(name):""}" ${existing?"readonly":""}></label>
        <label>Zieltyp<select id="kind">${options(types,s.kind)}</select></label></div>
      <label id="sshProviderLabel" hidden>SSH-Endpunkt<select id="sshProvider">
        <option value="custom">Custom</option>
        ${Object.entries(sshProviders).map(([id,p])=>`<option value="${id}">${esc(p.label)}</option>`).join("")}
      </select></label>
      <fieldset id="sshFields" class="edit-row" hidden disabled>
        <label>Benutzer<input id="sshUser" autocomplete="off" maxlength="128" required></label>
        <label>Host<input id="sshHost" autocomplete="off" maxlength="253" required></label>
        <label>SSH-Port<input id="sshPort" type="number" min="1" max="65535" required></label>
        <label>Repository-Pfad<input id="sshPath" maxlength="512" required></label>
      </fieldset>
      <label id="addrLabel">Zieladresse<input id="address" maxlength="512" value="${esc(s.address)}" ${locked?"readonly":""}></label>
      <small id="addressHelp"></small>
      <div id="targetHelp"></div>
      <div id="targetAuth" hidden></div>
      <div id="borgbaseAccess" hidden>
        <label class="tick"><input id="borgbaseAppend" type="checkbox"> Append-Only Access</label>
        <small>These keys can't clean up old data. Aktiviere dieses Recht auch für den Schlüssel bei BorgBase. Im Toolkit entfällt die Archivbereinigung.</small>
      </div>
      <div id="sshKeyHelp" class="info" hidden><b>SSH-Schlüssel</b>
        <p id="keyHint"></p>
        <button type="button" class="outline" id="getSshKey">Öffentlichen SSH-Schlüssel abrufen</button>
      </div>
      <div class="edit-row"><label>Standort oder Anbieter<input id="location" maxlength="64" placeholder="z. B. Frankfurt" value="${esc(s.location)}"></label>
        <label class="tick"><input type="checkbox" id="offsite" ${s.offsite?"checked":""}> Räumlich getrennte Kopie</label></div>
      <label class="tick"><input type="checkbox" id="enabled" ${s.enabled?"checked":""}> Ziel aktivieren, sobald es freigegeben ist</label>
    </div>
    <div class="edit-section" data-section="plan">
      ${helpLink("zeitplan","Hilfe zu Zeitplan, Kompression und Upload")}
      <div class="between"><h3>Sicherungsprofil</h3><select id="preset" aria-label="Voreinstellung">
        <option value="">Eigene Werte</option><option value="local">Täglich · Schnell</option>
        <option value="remote">Wöchentlich · Ausgewogen</option><option value="cold">Monatsarchiv · Kompakt</option></select></div>
      <div class="edit-row timing"><label>Rhythmus<select id="cadence">${options({hourly:"Stündlich",daily:"Täglich",weekly:"Wöchentlich",weekdays:"Wochentage",monthly:"Monatlich",manual:"Nur manuell"},s.cadence)}</select></label>
        <label id="dayLabel">Tag<select id="day"></select></label>
        <label id="timeLabel">Uhrzeit (${esc(data.timezone||"Server")})<input type="time" required step="900" id="at" value="${s.at}"></label>
        <label id="minuteLabel">Minute<select id="minute">${options({"00":"00",15:"15",30:"30",45:"45"},s.at.slice(3))}</select></label></div>
      <div id="weekdays">${weekdays.map((day,i)=>`<label class="tick"><input type="checkbox" id="weekday${i+1}" value="${i+1}" ${s.days.includes(i+1)?"checked":""}>${day.slice(0,2)}</label>`).join("")}</div>
      <small id="whenHelp"></small>
      <label>Wenn der vorherige Lauf noch aktiv ist<select id="overlap">${options({queue:"Einen Lauf direkt danach nachholen",skip:"Verpassten Termin verwerfen"},s.overlap)}</select></label>
      <small>Mehrere verpasste Termine werden zu einem Nachlauf zusammengefasst. Ein laufendes Backup wird nie abgebrochen.</small>
      <div class="edit-row"><label>Kompression<select id="level">${options(levels,s.compression.replace(/^auto,/,""))}</select></label>
        <label>Deduplizierung · Blockgröße<select id="chunks">${options(chunkLabels,s.chunks)}</select></label></div>
      ${compressionCheck("level",s.compression)}
      <small id="chunkHelp"></small>
      <label>I/O-Priorität<select id="siteIo">${options({"":"Global übernehmen",...ioLabels},s.io)}</select></label>
      <div id="rateLabel" class="smb-fields">
        <label>Netzwerk<select id="network">${options(networkLabels,s.network)}</select></label>
        <div class="edit-row"><label>Upload-Limit<input id="upload" type="number" step="any" min="0" value="${s.upload}" required></label>
        <label>Einheit<select id="uploadUnit">${options({"KiB/s":"KiB/s",...units},"KiB/s")}</select></label></div>
        <small id="uploadHint"></small></div>
    </div>
    <div class="edit-section" data-section="retention">
      ${helpLink("aufbewahrung","Hilfe zu Aufbewahrung und Löschschutz")}
      <h3>Welche Archive sollen bleiben?</h3>
      <div class="rule-grid">${Object.entries(retention).map(([k,v])=>`<label>${v}<input id="${k}" type="number" min="0" max="9999" value="${s[k]}" required></label>`).join("")}</div>
      <small>Alle Werte auf 0 behalten alles. Jede aktive Regel schützt weitere Archive dieses Hosts. Borg behält pro Zeitraum die letzte passende Sicherung. Ältere Archive außerhalb der Regeln können gelöscht werden.</small>
      <button id="previewRules" type="button" class="outline" ${data.targets?.[name]?.ready&&existing?"":"hidden"}>Löschvorschau laden</button>
      <div id="retentionPreview" role="status" hidden></div>
      <label class="tick"><input type="checkbox" id="protect" ${s.protect?"checked":""}> Löschschutz im Toolkit · alle Archive behalten</label>
      <label class="tick"><input type="checkbox" id="append" ${s.append?"checked":""} ${locked?"disabled":""}> Bei Einrichtung als Append-only anlegen</label>
      <small>Gegen Löschungen außerhalb des Toolkits hilft eine Beschränkung beim Anbieter oder eine unveränderliche Kopie. Append-only ist nach Freigabe gesperrt.</small>
    </div>
    <div class="edit-section" data-section="storage"><h3>Speicher und Wiederholungen</h3>
      ${helpLink("betrieb","Hilfe zu Kapazität und Wiederholungen")}
      <label>Maximale Kapazität in GB<input id="capacity" type="number" min="0" max="10000000" value="${s.capacity}" required></label>
      <small>0 verwendet die Servervorgabe oder das Dateisystem. Bei einem Hoster die gebuchte Quote in GB eintragen. Das ist eine Anzeige- und Warngrenze.</small>
      <div class="edit-row"><label>Weitere Versuche<input id="retries" type="number" min="0" max="8" value="${s.retries}" required></label>
        <label>Abstand in Minuten<input id="delay" type="number" min="1" max="1440" value="${s.delay}" required></label></div>
      <label>Borg-Checkpoint in Minuten<input id="checkpoint" type="number" min="1" max="60" value="${s.checkpoint}" required></label>
      <small>Ein neuer Versuch kann bereits gespeicherte Blöcke wiederverwenden. Borg durchsucht die Quellen erneut.</small>
      <small>Bei Fehlern nur dieses Ziel erneut sichern, ohne Bereinigung. Der Backup-Timer muss aktiv sein. 0 Versuche schaltet Wiederholungen ab.</small>
    </div>
    <div class="edit-section" data-section="guard">
      ${helpLink("schutz","Hilfe zu Grenzwerten und Tests")}
      <h3>Schutz vor unvollständigen Backups</h3>
      <div class="edit-row timing">
        <label>Mindestens Dateien<input type="number" id="minFiles" required min="0" max="1000000000" value="${s.minFiles}"></label>
        <label>Weniger Dateien (%)<input type="number" id="maxDrop" required min="0" max="100" value="${s.maxDrop}"></label>
        <label>Weniger Daten (%)<input type="number" id="maxSizeDrop" required min="0" max="100" value="${s.maxSizeDrop}"></label></div>
      <small>„Mindestens Dateien“ ist eine feste Untergrenze. Die Prozentwerte vergleichen Dateizahl und Originalgröße vor Kompression und Deduplizierung mit dem letzten erfolgreichen Lauf dieses Ziels. 0 deaktiviert die jeweilige Prüfung.</small>
      <small>Beispiel mit 50 % Rückgang und zuletzt 1.000 Dateien. Bei 500 oder weniger Dateien zählt der Lauf als Fehler. Das neue Archiv bleibt erhalten und die Bereinigung entfällt.</small>
      <h3>Überwachung und Wiederherstellung</h3>
      <label class="tick"><input type="checkbox" id="monitor" ${s.monitor?"checked":""}> Erreichbarkeit regelmäßig prüfen</label>
      <h3>Zusätzliche Prüfungen</h3>
      <div class="edit-row">
        <label>Externer Restore alle X Tage<input id="externalDays" type="number" min="0" max="365" required value="${s.externalDays}"></label>
        <label>Borg-Datenprüfung alle X Tage<input id="integrityDays" type="number" min="0" max="365" required value="${s.integrityDays}"></label>
      </div>
      <small>0 deaktiviert die jeweilige Prüfung. Empfehlung 30 und 90 Tage. Für den externen Test zuerst die Freigabe auf dem Server einrichten. Während der Prüfung warten Backups.</small>
      <label>Automatischer Restore-Test<select id="restoreTest">${options({off:"Aus",sample:"Eine Datei wiederherstellen und prüfen",full:"Ganzes Archiv probelesen und eine Datei prüfen"},s.restoreTest)}</select></label>
      <div class="edit-row" id="testOptions">
        <label>Abstand in Tagen<input id="testDays" type="number" min="0" max="90" value="${s.testDays}" required></label>
        <label>Max. Dateigröße in MiB<input id="sampleMiB" type="number" min="1" max="2048" value="${s.sampleMiB}" required></label>
      </div>
      <small>0 Tage prüft das letzte erfolgreiche Archiv nach jedem Lauf. Die Stichprobe landet nur im temporären Speicher des Servers. Die Automatik muss aktiv sein.</small>
    </div>
    <div class="edit-section" data-section="sources"><h3>Quellen</h3>
      ${helpLink("quellen","Hilfe zu Quellen und Ausschlüssen")}
      <label class="tick"><input id="allSources" type="checkbox" ${s.sources.length?"":"checked"}> Alle konfigurierten Quellen, auch zukünftige</label>
      <div id="sourceList">${sourceNames.map(id=>`<label class="tick"><input type="checkbox" value="${esc(id)}" ${s.sources.includes(id)?"checked":""}>${esc(id)}${data.sources?.includes(id)?"":" (fehlt)"}</label>`).join("")||"Zuerst eine Quelle anlegen."}</div>
      <label>Ausschlüsse für dieses Ziel<textarea rows="5" id="excludes" placeholder="*.tmp&#10;Cache&#10;Downloads/*.iso">${esc(s.excludes.join("\n"))}</textarea></label>
      <small>Ein Muster je Zeile, maximal 64. Gilt unter allen Quellpfaden zusätzlich zu den Serverfiltern. * steht für beliebige Zeichen im Namen, ? für ein Zeichen. Ordnernamen schließen auch Unterordner aus.</small>
    </div>
    <div class="actions"><small>${locked?"Gilt ab dem nächsten Lauf.":"Neue Ziele erfordern eine einmalige Freigabe auf dem Server."}</small><button class="primary" id="saveSite">Standort speichern</button></div>
    </form>`);
  const form=$("siteForm");
  function selectPane(key) {
    for (const section of form.querySelectorAll("[data-section]")) section.hidden=key!==section.dataset.section;
    for (const button of form.querySelectorAll("[data-pane]")) button.setAttribute("aria-pressed",key===button.dataset.pane);
    $("editor").scrollTop=0;
  }
  form.querySelectorAll("[data-pane]").forEach(b=>b.onclick=()=>selectPane(b.dataset.pane));
  form.addEventListener("invalid",()=>{
    const first=form.querySelector("input:invalid,select:invalid,textarea:invalid");
    if (first) selectPane(first.closest("[data-section]").dataset.section);
  },true);
  selectPane(pane);
  if (draft) {
    for (const [id,value] of Object.entries(draft.fields)) {
      const field=$(id);
      if (field) field.type==="checkbox"?field.checked=value:field.value=value;
    }
    for (const field of $("sourceList").querySelectorAll("input[type=checkbox]"))
      field.checked=draft.sources.includes(field.value);
  }
  const ssh=sshEditor(locked,s,draft);
  $("getSshKey").onclick=()=>{
    const id=$("siteName").value.trim();
    const keyHint=esc($("keyHint").textContent);
    const keyHelp=connectionHelp("ssh",$("sshProvider").value,s.kind==="ssh" && locked?s.address:"");
    const saved={endpoints:ssh.remember(),fields:Object.fromEntries([...form.querySelectorAll("input[id],select[id],textarea[id]")].filter(field=>!field.closest("#targetAuth")).map(field=>
      [field.id,field.type==="checkbox"?field.checked:field.value])),
      sources:[...$("sourceList").querySelectorAll("input:checked")].map(field=>field.value)};
    if (!/^[\w][\w.-]{0,95}$/.test(id) || id==="__proto__")
      return siteError("Zuerst eine gültige Standortkennung eintragen.");
    openEditor("SSH-Schlüssel abrufen",`<form id="sshKeyForm" class="edit-section">
      ${keyHelp}
      <p>Der Schlüssel gehört zur Standortkennung ${esc(id)}. ${keyHint}</p>
      ${confirmPassword}
      <button class="primary">Schlüssel anzeigen</button>
      </form>`);
    $("sshKeyForm").onsubmit=e=>{
      e.preventDefault();
      runJob({action:"sshKey",kind:"ssh",name:id,current:$("approvePassword").value},job=>{
        openEditor("Öffentlicher SSH-Schlüssel",`<div class="edit-section">
          ${keyHelp}
          <p>${keyHint}</p>
          ${siteCommand(job.publicKey)}
          <button type="button" class="primary" id="backSite">Zurück zum Standort</button>
          </div>`);
        $("backSite").onclick=()=>editSite(name,clone,"target",saved);
      });
    };
  };
  function schedule(day) {
    const rate=$("cadence").value;
    $("timeLabel").hidden=["manual","hourly"].includes(rate);
    $("minuteLabel").hidden=rate!=="hourly";
    $("weekdays").hidden=rate!=="weekdays";
    $("dayLabel").hidden=!["weekly","monthly"].includes(rate);
    const days=rate==="weekly"?weekdays:Array.from({length:31},(_,i)=>(i+1)+".");
    $("day").innerHTML=options(Object.fromEntries(days.map((d,i)=>[i+1,d])),day);
    $("whenHelp").textContent=rate==="hourly"?"Einmal pro Stunde zur gewählten Minute.":rate==="manual"?"Nur bei manuellem Start.": "Uhrzeit in 15-Minuten-Schritten."+(rate==="monthly"?" Fehlende Monatstage fallen auf den letzten Tag des Monats.":"");
  }
  function connection() {
    const kind=$("kind").value;
    ssh.show();
    $("address").required=kind!=="native";
    $("addrLabel").hidden=kind==="native";
    $("rateLabel").hidden=!["ssh","native"].includes(kind);
    $("sshKeyHelp").hidden=kind!=="ssh";
    $("upload").disabled=$("rateLabel").hidden;
    uploadLimit();
    const auth=$("targetAuth");
    auth.hidden=kind!=="smb";
    auth.replaceChildren();
    $("saveSite").textContent="Standort speichern";
    if (kind==="smb") {
      if (locked) auth.innerHTML="<small>Gespeicherte Zugangsdaten bleiben auf dem Server. Zum Ändern siehe SMB-Hilfe.</small>";
      else if (!data.webSetup) auth.innerHTML=smbServerHint;
      else {
        auth.innerHTML=smbFields("draft");
        auth.oninput=()=>{
          const filled=Boolean(smbValues());
          $("smbUser").required=$("smbPassword").required=filled;
          $("saveSite").textContent=filled?"Speichern und weiter":"Standort speichern";
        };
      }
    }
  }
  function uploadLimit() {
    const n=Number($("upload").value), factor={"KiB/s":1,"Mbit/s":125000/1024,"MiB/s":1024}[$("uploadUnit").value];
    const kib=Math.floor(n*factor);
    $("upload").setCustomValidity(!$("rateLabel").hidden && (kib>10000000 || n>0 && kib<1)?"Zwischen 1 und 10.000.000 KiB/s oder 0 eingeben.":"");
    $("uploadHint").textContent=(kib?"--upload-ratelimit "+kib+" KiB/s":"Kein eigenes Limit")+" · "+($("network").value==="local"?"Vom gemeinsamen Limit ausgenommen.":"Zusätzlich gilt das gemeinsame externe Limit.");
    return kib;
  }
  $("upload").oninput=$("uploadUnit").onchange=$("network").onchange=uploadLimit;
  function packing() {
    showCompression("level",settings.compression);
    const chunk=$("chunks").value;
    $("chunkHelp").textContent=(chunk==="standard"?"Borg erkennt gleiche Blöcke automatisch.":"Kleinere Blöcke können bei kleinen Änderungen helfen. Sie benötigen mehr RAM und Metadaten.")+" Ein Wechsel kann vorübergehend mehr Platz belegen.";
  }
  $("kind").onchange=connection;
  $("cadence").onchange=()=>schedule(1);
  $("levelAuto").onchange=$("chunks").onchange=$("level").onchange=packing;
  $("allSources").onchange=()=>$("sourceList").hidden=$("allSources").checked;
  const ruleKeys=Object.keys(retention);
  const readRules=()=>Object.fromEntries(ruleKeys.map(k=>[k,Number($(k).value)]));
  const result=$("retentionPreview"), preview=$("previewRules");
  let generation=0;
  function clearPreview() {generation++; result.hidden=true;}
  ruleKeys.forEach(k=>$(k).oninput=clearPreview);
  $("borgbaseAppend").onchange=()=>{
    $("append").checked=$("borgbaseAppend").checked;
    $("append").onchange();
  };
  $("append").onchange=$("protect").onchange=()=>{
    $("borgbaseAppend").checked=$("append").checked;
    clearPreview();
    const protectedRepo=$("append").checked||$("protect").checked||Boolean(locked&&data.inventory[name].protected);
    for(const k of ruleKeys) {
      $(k).disabled=protectedRepo;
      if (protectedRepo) $(k).value=0;
    }
    preview.disabled=protectedRepo;
  };
  preview.onclick=async()=>{
    for (const k of ruleKeys) if (!$(k).reportValidity()) return;
    const rules=readRules(), started=++generation;
    result.hidden=false;
    $("siteError").hidden=true;
    if (!Object.values(rules).some(Boolean)) {result.textContent="Alle Archive bleiben erhalten."; return;}
    result.textContent="Borg prüft die vorhandenen Archive …";
    let received=false;
    await runJob({action:"preview",name,rules},status=>{
      if (started!==generation) return;
      received=true;
      const p=status.preview;
      result.innerHTML=p.protected?"Löschschutz auf dem Server aktiv.":`<b>${p.kept} bleiben · ${p.removed} würden gelöscht</b>
        <p>Stand jetzt, vor dem nächsten Backup. Es wurde nichts gelöscht.</p>
        ${p.removed?`<details><summary>Betroffene Archive${p.removed>100?" (erste 100)":""}</summary>${p.archives.map(esc).join("<br>")}</details>`:""}`;
    });
    if (!received) result.hidden=true;
  };
  $("restoreTest").onchange=()=>$("testOptions").hidden=$("restoreTest").value==="off";
  $("restoreTest").onchange();
  $("preset").onchange=()=>{
    const preset=$("preset").value;
    if (!preset) return;
    $("cadence").value={local:"daily",remote:"weekly",cold:"monthly"}[preset];
    $("levelAuto").checked=false;
    $("level").value={local:"lz4",remote:"zstd,3",cold:"zstd,19"}[preset];
    $("chunks").value="standard";
    schedule(preset==="remote"?7:1);
    packing();
  };
  schedule(draft?.fields.day||s.day); connection(); packing(); $("append").onchange(); $("allSources").onchange();
  $("siteForm").onsubmit=async e=>{
    e.preventDefault();
    const id=$("siteName").value.trim();
    if (!existing && siteNames().includes(id)) return siteError("Kennung bereits vergeben.");
    const sources=$("allSources").checked?[]:[...$("sourceList").querySelectorAll(":checked")].map(cb=>cb.value);
    if (!$("allSources").checked && !sources.length) return siteError("Mindestens eine Quelle auswählen.");
    const days=[...$("weekdays").querySelectorAll(":checked")].map(cb=>Number(cb.value));
    if ($("cadence").value==="weekdays" && !days.length) {
      selectPane("plan");
      return siteError("Mindestens einen Wochentag auswählen.");
    }
    const excludes=$("excludes").value.split("\n").map(p=>p.trim()).filter(Boolean);
    const profile={days,excludes,...readRules(),minFiles:Number($("minFiles").value),
      maxDrop:Number($("maxDrop").value),maxSizeDrop:Number($("maxSizeDrop").value),kind:$("kind").value,address:$("address").value.trim(),location:$("location").value.trim(),
      offsite:$("offsite").checked,append:$("append").checked,enabled:$("enabled").checked,
      cadence:$("cadence").value,day:Number($("day").value),at:$("cadence").value==="hourly"?"00:"+$("minute").value:$("at").value,compression:compressionValue("level"),
      protect:$("protect").checked,monitor:$("monitor").checked,overlap:$("overlap").value,
      externalDays:Number($("externalDays").value),integrityDays:Number($("integrityDays").value),
      checkpoint:Number($("checkpoint").value),restoreTest:$("restoreTest").value,
      testDays:Number($("testDays").value),sampleMiB:Number($("sampleMiB").value),
      capacity:Number($("capacity").value), retries:Number($("retries").value), delay:Number($("delay").value),
      chunks:$("chunks").value,upload:$("rateLabel").hidden?0:uploadLimit(),io:$("siteIo").value,network:$("network").value,sources};
    if (ruleKeys.some(k=>profile[k]) && (!existing || ruleKeys.some(k=>profile[k]!==s[k])) &&
        !confirm("Diese Regeln erlauben das Löschen älterer Archive ab der nächsten regulären Sicherung. "+retentionSummary(profile)+". Speichern?")) return;
    const next={...data.overrides,sites:{...data.overrides.sites,[id]:profile}};
    // Only the profile goes to /api/sites. Credentials pass to the separate
    // approval form and leave the browser only with the confirmed targetAdd.
    const smb=profile.kind==="smb" && smbValues();
    if (smb || (data.webSetup && !locked && isRsyncSite(profile))) {
      if (smb && (!smb.user || !smb.password)) {
        selectPane("target");
        return siteError("SMB-Benutzer und SMB-Passwort gemeinsam angeben.");
      }
      const save=$("saveSite");
      if (save.disabled) return;
      save.disabled=true;
      form.inert=true;
      try {
        const saved=await siteRequest("/api/sites",{settings:next});
        if (!form.isConnected || !$("editor").open) return refresh();
        data.overrides=saved;
        render();
        activateSite(id);
        if (!smb) return;
        $("smbUser").value=smb.user;
        $("smbDomain").value=smb.domain;
        $("smbPassword").value=smb.password;
        $("editor").scrollTop=0;
      } catch (error) {
        if (form.isConnected) siteError(error.message);
      } finally {
        form.inert=false;
        save.disabled=false;
      }
      return;
    }
    await submitSites("/api/sites",{settings:next});
  };
}

async function siteRequest(url, body) {
  const response=await fetch(url, {method:"POST",
    headers:{"Content-Type":"application/json","X-Borg-Toolkit":"1"},
    body:JSON.stringify({previous:data.overrides,...body})});
  const result=await response.json();
  if (!response.ok) throw Error(result.error||"Bitte Datei und Verbindung prüfen.");
  return result;
}
async function submitSites(url,body) {
  try {
    await siteRequest(url,body);
    $("editor").close();
    await refresh();
    toast(data.webSetup?"Gespeichert. Gib neue Ziele auf der Standortkarte frei.":"Standorte gespeichert. Neue Ziele auf dem Server freigeben.");
  } catch (e) { siteError(e.message); }
}
async function exportSites() {
  try {
    const response=await fetch("/api/export");
    if (!response.ok) throw Error();
    const file=URL.createObjectURL(await response.blob());
    const link=document.createElement("a");
    link.href=file;
    link.download="borg-standorte.json";
    link.click();
    setTimeout(()=>URL.revokeObjectURL(file),10000);
  } catch { warn("Export fehlgeschlagen. Einstellungen und Verbindung prüfen."); }
}
async function importSites(event) {
  const file=event.target.files[0];
  event.target.value="";
  if (!file) return;
  if (file.size>524288) return warn("Die Datei ist größer als 512 KiB.");
  openEditor("Import prüfen",'<div id="review" class="edit-section">Datei wird geprüft …</div>');
  const review=$("review");
  try {
    const doc=JSON.parse(await file.text());
    const next=await siteRequest("/api/import",{document:doc,confirm:false});
    if (review!==$("review") || !$("editor").open) return;
    const globals={monitorMinutes:"Erreichbarkeit (Min.)",alerts:"Meldungen",updateDays:"Toolkit-Prüfung (Tage)",packageDays:"APT-Prüfung (Tage)",load:"Lastgrenze (%)",stagger:"Startabstand (Min.)",jobs:"Parallele Jobs",compression:"Standardkompression",hours:"Warnschwelle in Stunden"};
    const changes=Object.keys(globals).filter(k=>Object.hasOwn(doc.settings,k)).map(k=>
      `<div>${globals[k]} · ${esc(next[k])}</div>`).join("");
    const rows=Object.keys(doc.settings.sites||{}).map(name=>{
      const s=next.sites[name];
      return `<div class="import-row"><b>${esc(name)} · ${siteNames().includes(name)?"Aktualisieren":"Neu"}</b>
        <small>${esc(s.address||"Serverkonfiguration")} · ${siteSchedule(s)} · ${method(s.compression||next.compression||data.defaults.compression)} · ${chunkLabels[s.chunks]}</small>
        <small>Quellen · ${s.sources.map(esc).join(", ")||"Alle"} · ${retentionSummary(s)} · ${s.excludes.length} Ausschlüsse · Minimum ${s.minFiles} Dateien</small></div>`;
    }).join("");
    review.innerHTML=`<p>Die angegebenen Profile und Einstellungen werden übernommen. Alle übrigen Standorte bleiben erhalten. Prüfe insbesondere Quellen und Löschregeln.</p>
      ${changes}${rows}${changes||rows?'<button class="primary" id="accept">Import bestätigen</button>':"Keine Einstellungen in dieser Datei."}`;
    if ($("accept")) $("accept").onclick=()=>submitSites("/api/import",{document:doc,confirm:true});
  } catch (e) {
    review.textContent="Import abgebrochen.";
    siteError(e instanceof SyntaxError?"Keine gültige JSON-Datei.":e.message);
  }
}
function sourceHelp() {
  openEditor("Quelle einrichten",`<form id="sourceForm" class="edit-section">
    <p>${data.webSetup?"Die Quelle wird auf dem Backup-Server angelegt. Ziele mit der Auswahl „Alle Quellen“ sichern sie beim nächsten Lauf mit.":"Erstelle den Befehl für deinen Backup-Server. Er wird hier nur angezeigt. Zugangsdaten bleiben auf dem Server."}</p>
    <div class="edit-row"><label>Kennung<input required id="sourceName" maxlength="96" placeholder="fotos"></label>
      <label>Typ<select id="sourceKind"><option value="local">Lokaler Ordner</option><option value="nfs">NFS</option><option value="smb">SMB</option></select></label></div>
    <label>Quellpfad<input required id="sourcePath" placeholder="/srv/fotos"></label>
    <div id="sourceGuide"></div>
    <div id="sourceAuth"></div>${data.webSetup?confirmPassword:""}
    <button class="primary">${data.webSetup?"Quelle hinzufügen":"Befehle anzeigen"}</button>
    <div id="sourceCommands"></div></form>`);
  $("sourceKind").onchange=()=>{
    $("sourcePath").placeholder={local:"/srv/fotos",smb:"//nas/fotos",nfs:"nas:/export/fotos"}[$("sourceKind").value];
    $("sourcePath").value="";
    const kind=$("sourceKind").value;
    $("sourceGuide").innerHTML=connectionHelp(kind);
    $("sourceAuth").innerHTML=kind==="smb"?(data.webSetup?smbFields():smbServerHint):
      `<small>${kind==="local"?localHint:"NFS wird nur lesbar eingebunden."}</small>`;
  };
  $("sourceKind").onchange();
  $("sourceForm").oninput=()=>{ $("sourceCommands").textContent=""; $("siteError").hidden=true; };
  $("sourceForm").onsubmit=e=>{
    e.preventDefault();
    const id=$("sourceName").value.trim(), kind=$("sourceKind").value, path=$("sourcePath").value.trim();
    const valid={local:/^\/[\w ./-]+$/,nfs:/^[\w.-]+:\/[\w./-]+$/,smb:/^\/\/[\w.-]+\/[\p{L}\p{N}_ .$-]+$/u};
    if (!/^[\w][\w.-]{0,95}$/.test(id)||id==="__proto__"||!valid[kind].test(path)||path.split("/").includes(".."))
      return siteError("Kennung und Pfad prüfen. Beispiel für den Pfad: "+$("sourcePath").placeholder);
    if (data.webSetup) return runJob({action:"sourceAdd",name:id,kind,address:path,...approval()},
      ()=>toast("Quelle angelegt. Wähle jetzt den Standort für deine Sicherung."));
    const verb={local:"add-local",smb:"add",nfs:"add-nfs"}[kind];
    const command="sudo /opt/borg-toolkit/bin/sourcectl.sh "+verb+" "+id+" '"+path+"'"+(kind!=="local"?" /mnt/src/"+id:"");
    $("sourceCommands").innerHTML=(kind==="smb"?siteCommand("sudo /opt/borg-toolkit/bin/smb-credentials.sh "+id):"")+
      siteCommand(command)+siteCommand("sudo /opt/borg-toolkit/bin/doctor.sh")+
      "<small>Danach die Ansicht aktualisieren. Beim ersten Systemcheck fehlen eventuell noch Ziele.</small>";
  };
}

const localHint="Unterordner auf der VM, standardmäßig in /srv, /media oder /mnt. Die übergeordneten Ordner müssen vorhanden und gegen fremde Änderungen geschützt sein. Für Ziele einen neuen oder leeren Ordner wählen.";
const confirmPassword='<label>Mit dem Webpasswort bestätigen<input id="approvePassword" type="password" autocomplete="current-password" maxlength="128" required></label>';
const smbServerHint=`<small>Webfreigabe deaktiviert. Benutzer und Passwort direkt auf der VM mit <code>sudo /opt/borg-toolkit/bin/smb-credentials.sh KENNUNG</code> hinterlegen. KENNUNG durch den gewählten Namen ersetzen.</small>`;
function smbFields(mode="required") {
  const required=mode==="required"?"required":"";
  const hint=mode==="draft"?"Mit NAS-Zugangsdaten geht es nach dem Speichern zur Freigabe per Webpasswort. Alle drei Felder leer lassen, um nur einen Entwurf zu speichern.":
    mode==="retry"?"Bei bereits gespeicherten SMB-Zugangsdaten alle drei Felder leer lassen.":
    "Verwende das Konto für die NAS-Freigabe. Das Webpasswort bestätigst du separat.";
  return `<div class="smb-fields"><b>SMB-Zugangsdaten</b><small>${hint}</small>
    <div class="edit-row"><label>SMB-Benutzer<input id="smbUser" pattern=".*\\S.*" title="SMB-Benutzernamen eintragen" maxlength="256" autocomplete="off" ${required}></label>
    <label>Domäne (optional)<input id="smbDomain" maxlength="256" autocomplete="off"></label></div>
    <label>SMB-Passwort<input type="password" maxlength="256" id="smbPassword" autocomplete="off" ${required}></label></div>`;
}
function smbValues() {
  if (!$("smbUser")) return null;
  const user=$("smbUser").value.trim(), domain=$("smbDomain").value.trim(), password=$("smbPassword").value;
  return user||domain||password?{user,domain,password}:null;
}
function approval() {
  const values={current:$("approvePassword").value};
  const smb=smbValues();
  if (smb) values.smb=smb;
  return values;
}
function isRsyncSite(site) {
  return site.kind==="ssh" && /^ssh:\/\/[^@/]+@(?:[a-z0-9-]+\.)+rsync\.net(?::\d+)?\//i.test(site.address);
}
function activateSite(name,publicKey="") {
  const {kind,address,append}=siteProfile(name);
  const target={name,kind,address,append};
  const automatic=isRsyncSite(target);
  const getKey=kind==="ssh" && !automatic && !publicKey;
  openEditor("Standort freigeben",`<form id="approveSite" class="edit-section">
    <h3>${esc(name)} · ${siteKinds[kind]}</h3>
    <code>${esc(address)}</code>
    ${kind==="local"?`<small>${localHint}</small>`:""}
    ${connectionHelp(kind,"custom",address)}
    ${kind==="smb"?smbFields(data.inventory?.[name]?.pending?"retry":"required"):""}
    ${automatic?`<p>Das Profil ist gespeichert. Prüfe den Benutzer in der Adresse. Das Konto benötigt zur Einrichtung Passwortanmeldung und Schreibrechte für .ssh.</p>
      <label>rsync.net-Passwort<input type="password" maxlength="512" id="rsyncPassword" required autocomplete="off"></label>
      <label>Bestätigter SSH-Hostfingerabdruck<input id="rsyncFingerprint" placeholder="SHA256:…" required autocomplete="off"></label>
      <small>Vom Anbieter unabhängig bestätigen lassen. Das Passwort wird nur zur Einrichtung verwendet. Der private Schlüssel bleibt auf der VM.</small>
      <button type="button" class="outline" id="inspectKeys">Vorhandene Schlüssel prüfen</button>
      <div id="keyReport" role="status"></div>`:kind==="ssh"?`<p>Hinterlege den öffentlichen Schlüssel beim Hoster und prüfe dessen SSH-Hostschlüssel vor der Freigabe. Die erste unbekannte Hostkennung wird automatisch gespeichert.</p>
      ${publicKey?siteCommand(publicKey):""}`:""}
    ${getKey?"":`<p>Prüfe die Adresse. Das Toolkit erstellt dort ein neues verschlüsseltes Repository${append?" im Append-only-Modus":""}. Bei laufender Automatik kann das Ziel ab dem nächsten Termin gesichert werden.</p>`}
    ${confirmPassword}
    <button class="primary">${getKey?"Öffentlichen Schlüssel abrufen":"Repository erstellen"}</button>
  </form>`);
  function request(inspect=false) {
    const payload={action:getKey?"sshKey":"targetAdd",...target,...approval()};
    if (automatic) payload.rsync={password:$("rsyncPassword").value,fingerprint:$("rsyncFingerprint").value.trim(),inspect};
    return payload;
  }
  if (automatic) $("inspectKeys").onclick=()=>{
    if (!$("approveSite").reportValidity()) return;
    const report=$("keyReport");
    report.textContent="Schlüssel werden geprüft …";
    runJob(request(true),job=>{report.innerHTML=keySummary(job.sshKeys);});
  };
  $("approveSite").onsubmit=e=>{
    e.preventDefault();
    runJob(request(),
      job=>getKey?activateSite(name,job.publicKey):toast("Standort aktiv. Sichere den Repository-Schlüssel separat und teste einen Restore."));
  };
}

// The browser never receives the recovery passphrase or decrypted files.
function recoveryDialog(upload) {
  const cmd = "sudo /opt/borg-toolkit/bin/configctl.sh ";
  openEditor(upload?"Notfallarchiv importieren":"Notfallarchiv exportieren",`
    <form class="edit-section" id="recoveryForm">
      ${helpLink("notfallarchiv","Hilfe zu Export und Import")}
      ${upload?`<p>Nur auf einem frisch eingerichteten Server. Dieses Paket kann ausführbare Hooks enthalten. Verwende ausschließlich dein eigenes, geprüftes Archiv.</p>
        <label>Verschlüsseltes Notfallarchiv · maximal 16 MiB<input id="recoveryFile" type="file" accept=".btk" required></label>
        <p>Der Upload legt nur die verschlüsselte Datei ab. Du bestätigst die Installation danach über SSH.</p>`:
        `<p>Enthält Profile, Zeitpläne, Zugangsdaten und private Schlüssel. Die Sicherungsdaten bleiben in deinen Repositories.</p>
        <p>Führe diesen Befehl über SSH aus und wähle eine eigene, lange Wiederherstellungsphrase. Verwahre sie getrennt vom Paket.</p>
        <div class="command"><code>${cmd}export-web</code></div>
        <p>Danach hast du zehn Minuten für einen einmaligen Download.</p>`}
      ${confirmPassword}
      <button class="primary">${upload?"Paket hochladen":"Verschlüsselt herunterladen"}</button>
    </form>`);
  $("recoveryForm").onsubmit=async event=>{
    event.preventDefault();
    const form=event.target;
    const button=form.querySelector("button");
    const file=$("recoveryFile")?.files[0];
    if (upload && (!file || file.size>16777216)) return siteError("Bitte ein Paket bis 16 MiB wählen.");
    const credentials=JSON.stringify({current:$("approvePassword").value});
    $("approvePassword").value="";
    button.disabled=true;
    try {
      const response=await fetch(upload?"/api/recovery-upload":"/api/recovery-download",{
        method:"POST",headers:{"X-Borg-Toolkit":"1","Content-Type":upload?"application/octet-stream":"application/json"},
        body:upload?new Blob([credentials,"\n",file]):credentials
      });
      if (!response.ok) throw Error((await response.json()).error||"Zugang und Paket prüfen.");
      if (upload) {
        const {sha256}=await response.json();
        if (!form.isConnected) return;
        openEditor("Paket auf dem Server freigeben",`<div class="edit-section">
          <p>Vergleiche SHA-256 mit dem Wert beim Export. Bei Übereinstimmung diesen Befehl über SSH ausführen und die Wiederherstellungsphrase eingeben.</p>
          <div class="command"><code>${cmd}import-web ${esc(sha256)}</code></div>
          <p>Der neue Webzugang bleibt erhalten. Der Webdienst startet neu. Melde dich anschließend erneut an und teste eine Wiederherstellung vor dem Aktivieren der Timer.</p></div>`);
      } else {
        const link=document.createElement("a");
        link.href=URL.createObjectURL(await response.blob());
        link.download="borg-notfall-"+new Date().toISOString().slice(0,10)+".btk";
        link.click();
        setTimeout(()=>URL.revokeObjectURL(link.href),30000);
        if (form.isConnected) $("editor").close();
      }
    } catch (error) { if (form.isConnected) siteError(error.message); }
    finally {button.disabled=false;}
  };
}
