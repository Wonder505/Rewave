import {decodeWave, formatTime, paintSpectrogram, paintWave, Player} from "./player.js";
import {engineStatus, Settings} from "./settings.js";
import {counted, fileSize, language, locale, setLanguage, t, TRACKS, translatePage} from "./i18n.js";
import {icon, paintIcons} from "./icons.js";
import {RELEASE_NOTES, SHORTCUTS, WELCOME} from "./whatsnew.js";

const $ = id => document.getElementById(id);
const native = window.chrome?.webview;
const titles = {studio: "Студия", queue: "Очередь", history: "История", settings: "Настройки"};
paintIcons();

const HEADER = {"X-Rewave-Request": "restore"};
const UPDATE_INTERVAL = 6 * 3600 * 1000;
const queue = [];
let selected, active, runningQueue = false, records = [], config, options, update, saving = Promise.resolve();
let view = "studio", currentSplit = "split", analysisMode = "spectrum", nextId = 0, toastTimer, taskbarState = "";
const systemTheme = matchMedia("(prefers-color-scheme: dark)");
const reduceMotion = matchMedia("(prefers-reduced-motion: reduce)");
const number = (value, digits = 1) => Number(value).toLocaleString(locale(), {maximumFractionDigits: digits});
const signed = value => `${value > 0 ? "+" : ""}${number(value, 2)}`;
const sampleRate = value => value ? t("{value} кГц", {value: number(value / 1000, 2)}) : "—";
const peakLevel = value => value == null ? "−∞ dBFS" : `${number(value, 2)} dBFS`;
const jobPath = id => `/api/jobs/${id}`;
const busy = item => ["uploading", "running", "cancelling"].includes(item?.status);
const waiting = item => item.file && ["queued", "error", "cancelled"].includes(item.status);
const wait = duration => new Promise(resolve => setTimeout(resolve, duration));
const shortVersion = version => String(version).replace(/\.0$/, "");

// Every track gets its own colour, like an avatar in a feed.
function artwork(name = "") {
  let hash = 2166136261;
  for (const char of name) hash = Math.imul(hash ^ char.codePointAt(0), 16777619);
  const hue = (hash >>> 0) % 360, shift = 35 + (hash >>> 9) % 90;
  return `linear-gradient(140deg, hsl(${hue} 85% 64%), hsl(${(hue + shift) % 360} 78% 46%))`;
}

function timeAgo(value) {
  const date = new Date(value), seconds = (Date.now() - date) / 1000;
  if (!Number.isFinite(seconds)) return "";
  if (seconds < 60) return t("сейчас");
  if (seconds < 3600) return t("{count} мин", {count: Math.floor(seconds / 60)});
  if (seconds < 86400) return t("{count} ч", {count: Math.floor(seconds / 3600)});
  if (seconds < 7 * 86400) return t("{count} д", {count: Math.floor(seconds / 86400)});
  return date.toLocaleDateString(locale(), {day: "numeric", month: "short"});
}

function element(tag, className, content) {
  const node = document.createElement(tag);
  if (className) node.className = className;
  if (content !== undefined) node.textContent = content;
  return node;
}

function withIcon(node, name) {
  node.insertAdjacentHTML("afterbegin", icon(name));
  return node;
}

function hideToast() {
  clearTimeout(toastTimer);
  $("toast").hidden = true;
}

function notify(message, action) {
  if (!message) return;
  clearTimeout(toastTimer);
  const toast = $("toast"), button = $("toast-action");
  $("toast-text").textContent = message;
  button.hidden = !action;
  if (action) {
    button.textContent = action.label;
    button.onclick = () => { hideToast(); action.run(); };
  }
  toast.hidden = false;
  toast.style.animation = "none";
  void toast.offsetWidth;  // Restart the entrance for a new message.
  toast.style.animation = "";
  toastTimer = setTimeout(hideToast, action ? 12000 : 4500);
}

// Every request names the interface language, so the engine answers in it.
async function api(path, options = {}) {
  const response = await fetch(path, {cache: "no-store", ...options, headers: {"X-Rewave-Lang": language, ...options.headers}});
  if (!response.ok) {
    const error = await response.json().catch(() => ({}));
    throw new Error(error.message || t("Ошибка движка ({status})", {status: response.status}));
  }
  return response;
}

const read = async path => (await api(path)).json();
const post = async (path, data) => (await api(path, {method: "POST",
  headers: data === undefined ? HEADER : {...HEADER, "Content-Type": "application/json"},
  body: data === undefined ? undefined : JSON.stringify(data)})).json();

const player = new Player(notify, () => {
  if (!busy(selected) && !selected?.analysis) drawGraph();
});
const settings = new Settings($("settings-content"), native, saveSettings, settingsAction);

function applyTheme() {
  const choice = options?.theme || "system";
  const theme = choice === "system" ? (systemTheme.matches ? "dark" : "light") : choice;
  document.documentElement.dataset.theme = theme;
  native?.postMessage(`theme-${theme}`);
  player.refresh();
  drawGraph();
}
applyTheme();

// The studio stays quiet about the engine: it lives in Settings, and the
// top bar shows it only when something is wrong.
function renderEngine(problem) {
  if (!config && !problem) return;
  const engine = problem ? {ready: false, short: problem} : engineStatus(options, config);
  $("engine-chip").hidden = engine.ready;
  $("engine-device").textContent = engine.short;
}
$("engine-chip").onclick = () => {
  show("settings");
  $("engine-settings")?.scrollIntoView({behavior: "smooth", block: "start"});
};

function relocalize() {
  setLanguage(options.language);
  $("view-title").textContent = t(titles[view]);
  updateStudio();
  renderQueue();
  renderEngine();
  renderUpdate();
  player.refresh();
  drawGraph();
  if (view === "history") void updateHistory();
}

function saveSettings(patch, rebuild = false) {
  if (!options) return;
  options = {...options, ...patch};
  const snapshot = options;
  if ("language" in patch) relocalize();
  settings.sync(options, config, rebuild);
  renderEngine();
  renderUpdate();
  if (patch.theme) applyTheme();
  saving = saving.catch(() => {}).then(() => post("/api/settings", snapshot)).catch(error => notify(error.message));
}

/* Sheets */

function actionControl(action, content) {
  const className = `pill${action.primary ? " ink" : ""}${action.plain ? " plain" : ""}`;
  if (action.href) {
    const anchor = element("a", className, action.label);
    Object.assign(anchor, {href: action.href, target: "_blank", rel: "noreferrer"});
    if (action.icon) withIcon(anchor, action.icon);
    anchor.addEventListener("click", () => { if (action.close) $("dialog").close(); });
    return anchor;
  }
  const button = element("button", className, action.label);
  if (action.icon) withIcon(button, action.icon);
  button.onclick = async () => {
    button.disabled = true;
    content.querySelector(".sheet-error")?.remove();
    try {
      await action.run?.();
      if (!action.keepOpen) $("dialog").close();
    } catch (error) {
      content.append(element("p", "sheet-note sheet-error", error.message));
    } finally {
      button.disabled = false;
    }
  };
  return button;
}

function sheet({title = "", body = [], actions = [], hero, className = ""}) {
  const box = $("dialog");
  box.className = `sheet ${className}`.trim();
  box.querySelector(".sheet-hero")?.remove();
  if (hero) box.insertBefore(hero, $("dialog-title"));
  $("dialog-title").textContent = title;
  const content = $("dialog-body");
  content.replaceChildren(...body);
  if (actions.length) {
    const row = element("div", "sheet-actions");
    row.append(...actions.map(action => actionControl(action, content)));
    content.append(row);
  }
  if (!box.open) box.showModal();
  box.scrollTop = 0;
}

function dialog(title, body, actionLabel, action) {
  sheet({title, body: [body], actions: action ? [{label: actionLabel, primary: true, run: action}] : []});
}

function iconHero(name, variant = "") {
  const hero = element("div", `sheet-hero ${variant}`.trim());
  hero.innerHTML = icon(name);
  return hero;
}

function appHero() {
  const hero = element("div", "sheet-hero");
  const image = element("img");
  image.src = "/favicon.ico";
  image.alt = "";
  hero.append(image);
  return hero;
}

function features(items) {
  const list = element("div", "feature-list");
  for (const [name, title, text] of items) {
    const row = element("div", "feature");
    const mark = element("span", "feature-icon");
    mark.innerHTML = icon(name);
    const copy = element("div");
    copy.append(element("strong", "", t(title)), element("p", "", t(text)));
    row.append(mark, copy);
    list.append(row);
  }
  return list;
}

function showIntro(first) {
  const notes = RELEASE_NOTES[config.version];
  const data = first || !notes ? WELCOME : {title: t("Что нового в Rewave {version}", {version: shortVersion(config.version)}),
    text: "Коротко о главном в этой версии.", items: notes};
  sheet({className: "centered", hero: appHero(), title: t(data.title),
    body: [element("p", "lead", t(data.text)), features(data.items)],
    actions: [{label: t(first ? "Начать" : "Продолжить"), primary: true}]});
}

function showShortcuts() {
  const list = element("div", "shortcut-list");
  for (const [keys, description] of SHORTCUTS) {
    const row = element("div", "shortcut");
    const combo = element("span");
    combo.append(...keys.map(key => element("kbd", "", t(key))));
    row.append(element("span", "", t(description)), combo);
    list.append(row);
  }
  sheet({title: t("Горячие клавиши"), body: [list]});
}

function showSupport() {
  const links = config?.links || {};
  const actions = (links.support || []).map((tip, index) => ({label: tip.label, href: tip.url, icon: "coffee", primary: index === 0}));
  if (links.repository) {
    actions.push({label: t("Поставить звезду на GitHub"), href: links.repository, icon: "star", primary: !actions.length});
    actions.push({label: t("Скопировать ссылку для друга"), icon: "link", run: async () => {
      await navigator.clipboard.writeText(links.repository);
      notify(t("Ссылка на Rewave скопирована"));
    }});
  }
  sheet({className: "centered", hero: iconHero("heart-fill", "love"), title: t("Поддержать Rewave"), body: [
    element("p", "lead", t("Rewave бесплатный и останется таким. Если он вам помог, можно оставить автору чаевые, поставить звезду на GitHub или рассказать друзьям.")),
    ...(links.wallets || []).map(walletCard),
    element("p", "sheet-note", t("Без рекламы, подписок и платных функций. Спасибо, что вы здесь.")),
  ], actions});
}

// A tip address with its QR code: copy it, or scan it with a wallet app.
function walletCard(wallet) {
  const card = element("div", "wallet");
  const code = element("img", "wallet-qr");
  code.src = wallet.qr;
  code.alt = t("QR-код адреса {coin} ({network})", wallet);
  const copy = element("div", "wallet-copy");
  const title = element("strong", "", t("Чаевые в USDT"));
  title.prepend(element("span", "wallet-network", wallet.network));
  const address = element("code", "wallet-address", wallet.address);
  const button = withIcon(element("button", "pill small", t("Скопировать адрес")), "link");
  button.onclick = async () => {
    await navigator.clipboard.writeText(wallet.address);
    button.classList.add("done");
    notify(t("Адрес скопирован"));
  };
  copy.append(title, address, element("p", "wallet-warning", t("Сеть TRON (TRC20). Отправляйте только USDT в этой сети — другие монеты и сети не дойдут, и деньги пропадут.")), button);
  card.append(code, copy);
  return card;
}

async function maybeAskForSupport() {
  if (options.support_seen) return;
  try {
    if ((await read("/api/history")).length < 5) return;
  } catch {
    return;
  }
  saveSettings({support_seen: true});
  notify(t("Нравится Rewave? Его можно поддержать — по желанию."), {label: t("Поддержать"), run: showSupport});
}

/* Updates from GitHub releases */

function renderNotes(text) {
  const lines = String(text || "").replaceAll("\r", "").split("\n");
  if (!lines.some(line => line.trim())) return null;
  const box = element("div", "release-notes");
  const clean = line => line.replace(/!\[[^\]]*\]\([^)]*\)/g, "").replace(/\[([^\]]+)\]\([^)]*\)/g, "$1")
    .replace(/<[^>]+>/g, "").replace(/\*\*|__|`/g, "").trim();
  let list = null;
  for (const raw of lines) {
    const line = raw.trim();
    const heading = line.match(/^#{1,6}\s+(.*)$/);
    const item = line.match(/^(?:[-*+]|\d+[.)])\s+(.*)$/);
    if (!line) list = null;
    else if (heading) {
      list = null;
      box.append(element("h4", "", clean(heading[1])));
    } else if (item) {
      if (!list) box.append(list = element("ul"));
      list.append(element("li", "", clean(item[1])));
    } else {
      list = null;
      box.append(element("p", "", clean(line)));
    }
  }
  return box;
}

function renderUpdate() {
  const fresh = Boolean(update?.available && update.latest !== options?.skipped_update);
  $("update-pill").hidden = !fresh;
  $("settings-dot").hidden = !update?.available;
  if (fresh) $("update-pill-text").textContent = t("Rewave {version} — обновить", {version: shortVersion(update.latest)});
}

function showUpdate() {
  if (!update?.available) return;
  const published = update.published ? new Date(update.published).toLocaleDateString(locale(), {day: "numeric", month: "long"}) : "";
  const body = [element("p", "lead", [t("У вас версия {version}.", {version: update.current}), published ? t("Новая вышла {date}.", {date: published}) : ""].join(" ").trim())];
  const notes = renderNotes(update.notes);
  if (notes) body.push(notes);
  body.push(element("p", "sheet-note", t("Запустите скачанный установщик: он закроет Rewave и обновит его. Настройки, история и движок сохранятся.")));
  sheet({className: "centered", hero: iconHero("arrow-up", "brand"), title: `Rewave ${shortVersion(update.latest)}`, body, actions: [
    {label: `${t("Скачать")}${update.size ? ` · ${fileSize(update.size)}` : ""}`, href: update.download, icon: "download", primary: true, close: true},
    {label: t("Страница релиза"), href: update.url, icon: "external"},
    {label: t("Пропустить эту версию"), plain: true, run: () => saveSettings({skipped_update: update.latest})},
  ]});
}

async function checkUpdates(force = false) {
  try {
    update = await read(`/api/update${force ? "?force=1" : ""}`);
  } catch (error) {
    if (force) notify(error.message);
    return;
  }
  config.update = update;
  settings.setUpdate(update);
  renderUpdate();
  if (!force) return;
  if (update.available) showUpdate();
  else notify(update.status === "ok" ? t("У вас последняя версия · {version}", {version: update.current}) : update.message || t("Не удалось проверить обновления."));
}
$("update-pill").onclick = showUpdate;

async function settingsAction(action) {
  try {
    if (action === "choose-folder" || action === "choose-checkpoint") native?.postMessage(action);
    if (action === "check-update") await checkUpdates(true);
    if (action === "whats-new") showIntro(false);
    if (action === "support") showSupport();
    if (action === "logs") {
      const result = await read("/api/logs");
      dialog(t("Журнал"), element("pre", "", result.text || t("Журнал пока пуст.")));
    }
    if (action === "license") {
      sheet({title: "CC BY-SA 4.0", className: "wide", body: [element("pre", "", await (await api("/license")).text())]});
    }
    if (action === "notices") {
      sheet({title: t("Авторы и компоненты"), className: "wide", body: [element("pre", "", await (await api("/notices")).text())]});
    }
    if (action === "check") {
      notify(t("Проверяем движок…"));
      notify((await post("/api/engine/check")).message);
    }
    if (action === "clear-cache") {
      dialog(t("Очистить кэш?"), element("p", "", t("В истории пропадёт возможность слушать и сравнивать обработанные треки. Файлы в папке экспорта сохранятся.")), t("Очистить"), async () => {
        player.release();
        let result;
        try {
          result = await post("/api/cache/clear");
        } catch (error) {
          updateStudio();  // Nothing was deleted: reconnect the player.
          throw error;
        }
        config.cache_bytes = result.cache_bytes;
        // A completed selected track is no longer in the queue, but its source
        // is still available and can be processed again after clearing cache.
        if (selected?.file && selected.status === "ready" && !queue.includes(selected)) queue.push(selected);
        for (const item of queue) {
          if (item.status !== "ready") continue;
          Object.assign(item, {status: "queued", job: null, analysis: null, id: null});
        }
        if (selected && !selected.file) selectTrack(null);
        else updateStudio();
        settings.sync(options, config, true);
        await updateHistory();
        renderQueue();
        notify(t(result.locked ? "Кэш очищен. Часть файлов занята другой программой — Rewave удалит их позже." : "Кэш очищен"));
      });
    }
    if (action === "reinstall") {
      dialog(t("Переустановить движок?"), element("p", "", t("Движок будет собран заново, PyTorch загрузится ещё раз (для CUDA — около 2,6 ГиБ). Настройки, веса Apollo и сохранённые треки останутся.")), t("Переустановить"), async () => {
        notify((await post("/api/engine/reinstall")).message);
      });
    }
  } catch (error) {
    notify(error.message);
  }
}

/* Navigation and files */

function show(name) {
  if (!titles[name]) return;
  view = name;
  for (const button of document.querySelectorAll(".rail-button[data-view]")) {
    if (button.dataset.view === name) button.setAttribute("aria-current", "page");
    else button.removeAttribute("aria-current");
  }
  for (const section of Object.keys(titles)) $(section).hidden = section !== name;
  $("view-title").textContent = t(titles[name]);
  history.replaceState(null, "", `#${name}`);
  if (name === "history") void updateHistory();
  if (name === "settings" && config) void refreshCache();
  if (name === "queue") renderQueue();
  if (name === "studio") {
    updateStudio();
    requestAnimationFrame(drawGraph);
  }
}

for (const button of document.querySelectorAll("[data-view]")) button.onclick = () => show(button.dataset.view);
const filePicker = $("file-picker");
for (const id of ["add-files", "choose-files"]) $(id).onclick = () => filePicker.click();
filePicker.onchange = () => { addFiles(filePicker.files); filePicker.value = ""; };
$("support-open").onclick = showSupport;
$("shortcuts-open").onclick = showShortcuts;

let dragDepth = 0;
const shell = $("app-shell");
window.addEventListener("dragenter", event => {
  if (!event.dataTransfer.types.includes("Files")) return;
  dragDepth++;
  shell.classList.add("dragging");
});
window.addEventListener("dragleave", () => {
  dragDepth = Math.max(0, dragDepth - 1);
  if (!dragDepth) shell.classList.remove("dragging");
});
window.addEventListener("dragover", event => {
  if (event.dataTransfer.types.includes("Files")) {
    event.preventDefault();
    event.dataTransfer.dropEffect = "copy";
  }
});
window.addEventListener("drop", event => {
  dragDepth = 0;
  shell.classList.remove("dragging");
  if (!event.dataTransfer.files.length) return;
  event.preventDefault();
  addFiles(event.dataTransfer.files);
});

function addFiles(files) {
  const items = Array.from(files).filter(file => /\.(wav|flac|m4a|mp3)$/i.test(file.name) && file.size > 0);
  if (items.length < files.length) notify(t("Поддерживаются непустые файлы WAV, MP3, FLAC и M4A."));
  let first;
  for (const file of items) {
    const item = {localId: ++nextId, name: file.name, file, url: URL.createObjectURL(file), status: "queued",
      meta: {format: file.name.split(".").pop().toUpperCase()}, originalDuration: 0, art: artwork(file.name)};
    first ??= item;
    queue.push(item);
  }
  if (first) {
    selectTrack(first);
    show("studio");
    if (items.length > 1) notify(t("В очереди {tracks}", {tracks: counted(queue.length, TRACKS)}), {label: t("Открыть"), run: () => show("queue")});
  }
  renderQueue();
}

$("use-example").onclick = async () => {
  const button = $("use-example");
  button.disabled = true;
  try {
    const contents = await (await api("/example.wav")).blob();
    addFiles([new File([contents], t("Apollo — пример.wav"), {type: "audio/wav"})]);
  } catch (error) {
    notify(error.message);
  } finally {
    button.disabled = false;
  }
};

function releaseSource(item) {
  if (!item?.url) return;
  URL.revokeObjectURL(item.url);
  item.url = null;
}

function selectTrack(item) {
  const changed = item !== selected;
  if (changed && selected && !queue.includes(selected)) releaseSource(selected);
  selected = item;
  if (changed) {
    currentSplit = "split";
    analysisMode = "spectrum";
    $("split-position").value = 50;
    for (const button of document.querySelectorAll("[data-analysis]")) button.setAttribute("aria-pressed", String(button.dataset.analysis === analysisMode));
    for (const button of document.querySelectorAll("[data-split]")) button.setAttribute("aria-pressed", String(button.dataset.split === currentSplit));
  }
  updateStudio(changed);
  if (item?.job?.analysis && !item.analysis) void getAnalysis(item);
  if (item?.file && !item.decode && !item.job?.wave) {
    item.decode = decodeWave(item.file).then(decoded => {
      if (!decoded) return;
      Object.assign(item, {wave: decoded.peaks, originalDuration: decoded.duration});
      if (selected === item) updateStudio();
      renderQueue();
    }).catch(() => {});
  }
}

$("original-audio").addEventListener("loadedmetadata", () => {
  if (selected?.file && selected.job?.status !== "ready" && Number.isFinite(player.media[0].duration)) {
    selected.originalDuration = player.media[0].duration;
    updateStudio();
  }
});

function syncMedia(reset) {
  const item = selected;
  const job = item?.job;
  const ready = job?.status === "ready";
  const meta = job?.source_meta || item?.meta;
  const duration = ready ? job.duration : item?.originalDuration || job?.source_meta?.duration;
  const label = [meta?.format, duration ? formatTime(duration) : null].filter(Boolean).join(" · ");
  player.set((ready ? job.input : item?.url) || null, ready ? job.output : null, item ? {
    name: item.name, meta: label, duration, art: item.art || artwork(item.name),
    wave: ready ? job.wave : item.wave || job?.wave, outputWave: job?.output_wave
  } : null, reset);
}

/* Taskbar progress and attention in the desktop window */

function taskbar(state) {
  if (state === taskbarState) return;
  taskbarState = state;
  native?.postMessage(`progress:${state}`);
  if (!native) document.title = /^\d+$/.test(state) ? `${state}% · Rewave` : "Rewave";
}
window.addEventListener("focus", () => { if (!active && taskbarState === "error") taskbar("off"); });

function flashPlot() {
  if (reduceMotion.matches) return;
  const plot = $("plot");
  plot.classList.remove("flash");
  void plot.offsetWidth;
  plot.classList.add("flash");
  setTimeout(() => plot.classList.remove("flash"), 1300);
}

function updateStudio(reset = false) {
  const item = selected;
  const job = item?.job;
  const running = busy(item);
  const ready = job?.status === "ready";
  const meta = job?.source_meta || item?.meta;
  $("drop-empty").hidden = Boolean(item);
  $("track-work").hidden = !item;
  syncMedia(reset);
  if (!item) return;
  const duration = ready ? job.duration : meta?.duration || item.originalDuration || player.length;
  const bitrate = meta?.bitrate || (item.file && duration ? Math.round(item.file.size * 8 / duration / 1000) : 0);
  $("track-art").style.setProperty("--art", item.art || artwork(item.name));
  $("track-name").textContent = item.name;
  $("track-name").title = item.name;
  $("track-meta").textContent = [meta?.format, duration ? formatTime(duration) : null,
    bitrate ? t("≈ {value} кбит/с", {value: bitrate}) : null, meta?.rate ? sampleRate(meta.rate) : null,
    ready && job.mode === "preview" ? t("фрагмент с {time}", {time: formatTime(job.start)}) : null].filter(Boolean).join(" · ");
  const fullResult = ready && job.mode === "full";
  $("graph").classList.toggle("working", running);
  $("preview").hidden = running || !item.file || fullResult;
  $("preview").title = t("Обработать до 8 секунд с позиции плеера");
  $("restore").hidden = running || !item.file;
  $("restore").className = fullResult ? "pill" : "pill ink";
  $("restore-label").textContent = t(fullResult ? "Повторить" : "Улучшить");
  $("restore").title = "Ctrl+Enter";
  $("restore").disabled = !config || Boolean(active);
  $("preview").disabled = !config || Boolean(active);
  $("cancel").hidden = !running;
  $("cancel").disabled = item.status === "cancelling";
  $("download").hidden = !ready;
  $("download").className = fullResult ? "pill ink" : "pill";
  if (ready) {
    $("download").href = job.download;
    $("download").download = job.filename;
    $("download").title = `${job.filename} · Ctrl+S`;
  }
  $("job-label").textContent = item.status === "cancelling" ? t("Останавливаем после текущего блока…") :
    job?.message || t(item.status === "uploading" ? "Передаём аудиофайл…" : "Готово к обработке");
  $("job-label").title = $("job-label").textContent;
  $("job-percent").textContent = running ? `${job?.progress || 0}%` : "";
  $("job-meter").hidden = !running;
  if (running) $("job-meter").value = job?.progress || 0;
  $("telemetry").hidden = !running || job?.fraction == null;
  $("job-chunk").textContent = job?.chunks ? t("Чанк {chunk}/{chunks}", job) : "";
  $("job-speed").textContent = job?.speed != null ? `${number(job.speed, 2)}× RT` : "";
  $("job-vram").textContent = job?.vram_total ? `VRAM ${fileSize(job.vram)} / ${fileSize(job.vram_total)}` : "";
  $("job-eta").textContent = job?.eta > 0.1 ? `≈ ${formatTime(Math.ceil(job.eta))}` : "";
  const detail = job?.saved ? t("Сохранено · {name}", {name: job.saved}) : ready ? `${job.device.toUpperCase()} · ${job.filename}` : "";
  $("job-detail").textContent = detail;
  $("job-detail").title = detail;
  $("job-detail").hidden = !detail;
  $("metrics").hidden = !ready;
  if (ready) {
    const exported = job.export_meta;
    const outQuality = exported.bitrate ? t("{value} кбит/с", {value: exported.bitrate}) : exported.depth === "float" ? t("32 бит float") : t("{value} бит", {value: exported.depth});
    $("metric-format").textContent = `${meta.format}${bitrate ? ` · ${t("≈ {value} кбит/с", {value: bitrate})}` : ""} → ${exported.format} · ${outQuality}`;
    $("metric-rate").textContent = `${sampleRate(meta.rate)} → ${sampleRate(exported.rate)}`;
    $("metric-peak").textContent = `${peakLevel(job.input_peak)} → ${peakLevel(job.output_peak)}`;
    for (const id of ["metric-format", "metric-rate", "metric-peak"]) $(id).title = $(id).textContent;
  }
  renderAnalysis();
}

let graphAnimation, displayedFraction = 0;
const observed = new ResizeObserver(() => drawGraph());
observed.observe($("plot"));

function axis(id, labels) {
  $(id).replaceChildren(...labels.map(label => element("span", "", label)));
}

function renderAnalysis() {
  const data = selected?.analysis;
  const insights = data && analysisMode === "changes";
  const split = data && currentSplit === "split" && !insights;
  $("analysis-tabs").hidden = !data;
  $("split-modes").hidden = !data || Boolean(insights);
  $("graph-content").hidden = Boolean(insights);
  $("insights").hidden = !insights;
  $("db-scale").hidden = !data;
  $("analysis-summary").hidden = !data || Boolean(insights);
  $("plot-labels").hidden = !split;
  $("split-line").hidden = !split;
  $("split-position").hidden = !split;
  $("plot-label").textContent = t(insights ? "Изменения сигнала" : data ? "Спектрограмма · до кодирования" : busy(selected) ? "Apollo восстанавливает детали" : "Аудиоволна");
  $("plot").classList.toggle("seekable", !data && !busy(selected) && Boolean(player.length));
  const duration = selected?.job?.duration || selected?.originalDuration || player.length;
  const offset = selected?.job?.start || 0;
  if (data) {
    const largest = data.changes[0];
    $("analysis-summary-text").textContent = largest
      ? t("Сильнее всего изменилось · {where}", {where: `${formatTime(offset + largest.start)}–${formatTime(offset + largest.end)} · ${bandLabel(data.bands[largest.band])} · ${t("{value} дБ", {value: signed(largest.delta)})}`})
      : t("Заметных изменений по частотным полосам нет");
  }
  axis("y-axis", data ? [t("{value} кГц", {value: 22}), number(16.5), "11", number(5.5), "0"] : ["1", "0", "−1"]);
  axis("x-axis", [0, .25, .5, .75, 1].map(tick => formatTime(offset + duration * tick)));
  if (insights) renderChanges(data);
  if (!busy(selected)) displayedFraction = 0;
  drawGraph();
}

function drawGraph() {
  if (view !== "studio" || !selected || $("graph-content").hidden) return;
  const canvas = $("studio-canvas"), data = selected.analysis;
  if (data) {
    const split = Number($("split-position").value);
    $("plot").style.setProperty("--split", `${split}%`);
    paintSpectrogram(canvas, data, currentSplit, split / 100);
    return;
  }
  const running = busy(selected);
  const job = selected.job;
  const target = job?.fraction || 0;
  if (running) {
    displayedFraction = reduceMotion.matches || Math.abs(target - displayedFraction) < .003 ?
      target : displayedFraction + (target - displayedFraction) * .16;
  }
  paintWave(canvas, running ? job?.wave || selected.wave : selected.wave || job?.wave,
    running ? displayedFraction : player.position / (player.length || 1), true, running);
  if (running && !reduceMotion.matches && !graphAnimation) graphAnimation = requestAnimationFrame(() => {
    graphAnimation = null;
    drawGraph();
  });
}

$("plot").addEventListener("pointerdown", event => {
  if (!$("plot").classList.contains("seekable") || event.button !== 0) return;
  const box = $("plot").getBoundingClientRect();
  player.seek((event.clientX - box.left) / box.width * player.length);
});

for (const button of document.querySelectorAll("[data-analysis], [data-split]")) {
  button.onclick = () => {
    const value = button.dataset.analysis || button.dataset.split;
    const key = button.dataset.analysis ? "analysis" : "split";
    if (key === "analysis") analysisMode = value;
    else currentSplit = value;
    for (const other of document.querySelectorAll(`[data-${key}]`)) other.setAttribute("aria-pressed", String(other === button));
    renderAnalysis();
  };
}
$("split-position").oninput = drawGraph;
$("analysis-summary").onclick = () => document.querySelector("[data-analysis=changes]").click();

const bandLabel = band => t("{value} кГц", {value: `${number(band.low / 1000)}–${number(band.high / 1000)}`});
function renderChanges(data) {
  $("bands").replaceChildren(...data.bands.map(band => {
    const card = element("div");
    card.title = t("{value} дБ", {value: `${number(band.before)} → ${number(band.after)}`});
    card.append(element("span", "", bandLabel(band)), element("strong", "", t("{value} дБ", {value: signed(band.delta)})));
    return card;
  }));
  $("changes").replaceChildren(...data.changes.map(change => {
    const offset = selected?.job?.start || 0;
    const button = element("button", "change",
      `${formatTime(offset + change.start)}–${formatTime(offset + change.end)} · ${bandLabel(data.bands[change.band])} · ${t("{value} дБ", {value: signed(change.delta)})}`);
    button.onclick = () => player.seek(change.start);
    button.title = t("Перейти к этому месту в плеере");
    return button;
  }));
  if (!data.changes.length) $("changes").append(element("small", "muted", `${t("Заметных изменений по частотным полосам нет")}.`));
  const score = data.reference;
  $("reference-detail").textContent = score ? t("{delta} дБ SI-SDR · {before} → {after} дБ", {delta: signed(score.delta), before: number(score.before, 2), after: number(score.after, 2)}) :
    t("Чистый WAV 44,1 кГц должен совпадать по началу, длительности и числу каналов.");
}

async function getAnalysis(item) {
  try {
    item.analysis = await read(item.job.analysis);
    if (item === selected) renderAnalysis();
  } catch (error) {
    notify(error.message);
  }
}

$("reference-button").onclick = () => $("reference-picker").click();
$("reference-picker").onchange = async event => {
  const item = selected;
  const reference = event.target.files[0];
  event.target.value = "";
  if (!item?.analysis || !reference) return;
  $("reference-button").disabled = true;
  try {
    const response = await api(`${jobPath(item.id)}/reference`, {method: "POST", headers: HEADER, body: reference});
    item.analysis.reference = await response.json();
    if (item === selected) renderChanges(item.analysis);
  } catch (error) {
    notify(error.message);
  } finally {
    $("reference-button").disabled = false;
  }
};

/* Processing */

function upload(item, mode, position, snapshot) {
  return new Promise((resolve, reject) => {
    const params = new URLSearchParams({name: item.name, mode, position, settings: JSON.stringify(snapshot)});
    const request = new XMLHttpRequest();
    item.request = request;
    request.open("POST", `/api/restore?${params}`);
    request.setRequestHeader("X-Rewave-Request", "restore");
    request.setRequestHeader("X-Rewave-Lang", language);
    request.responseType = "json";
    request.upload.onload = () => { item.uploadSent = true; };
    request.upload.onprogress = event => {
      if (!event.lengthComputable) return;
      item.job = {progress: Math.round(4 * event.loaded / event.total), message: t("Передаём аудио · {loaded} / {total}", {loaded: fileSize(event.loaded), total: fileSize(event.total)})};
      taskbar(String(item.job.progress));
      if (item === selected) updateStudio();
    };
    request.onload = () => {
      item.request = null;
      if (request.status === 202) resolve(request.response.id);
      else reject(new Error(request.response?.message || t("Ошибка передачи файла.")));
    };
    request.onerror = () => { item.request = null; reject(new Error(t("Связь с движком прервалась."))); };
    request.onabort = () => { item.request = null; reject(new DOMException(t("Отменено"), "AbortError")); };
    request.send(item.file);
  });
}

async function run(item, mode = "full") {
  if (!item?.file || !config || active) return;
  const previous = item.job;
  const position = item === selected ? player.position + (previous?.start || 0) : 0;
  const snapshot = {...options};
  active = item;
  displayedFraction = 0;
  Object.assign(item, {id: null, status: "uploading", job: null, analysis: null, cancelRequested: false, uploadSent: false});
  taskbar("0");
  renderQueue();
  updateStudio();
  try {
    item.id = await upload(item, mode, position, snapshot);
    if (item.cancelRequested) await post(`${jobPath(item.id)}/cancel`);
    let failures = 0;
    do {
      try {
        item.job = await read(jobPath(item.id));
        failures = 0;
      } catch (error) {
        if (++failures >= 3) throw error;
        await wait(350);
        continue;
      }
      const state = item.job.status;
      item.status = item.cancelRequested && ["uploading", "running"].includes(state) ? "cancelling" : state;
      if (busy(item)) taskbar(String(item.job.progress || 0));
      if (item === selected) updateStudio();
      renderQueue();
      if (busy(item)) await wait(260);
    } while (busy(item));
    if (item.status === "ready") {
      if (item.job.mode === "full") {
        const index = queue.indexOf(item);
        if (index !== -1) queue.splice(index, 1);
        if (item !== selected) releaseSource(item);
        renderQueue();
      }
      if (item === selected) flashPlot();
      await getAnalysis(item);
    }
    if (item.status === "error") notify(item.job.message);
  } catch (error) {
    const cancelled = error.name === "AbortError";
    item.status = cancelled ? "cancelled" : "error";
    item.job = {status: item.status, message: cancelled ? t("Обработка отменена") : error.message};
    if (!cancelled) notify(error.message);
  } finally {
    active = null;
    taskbar(item.status === "error" && !document.hasFocus() ? "error" : "off");
    if (["ready", "error"].includes(item.status) && !document.hasFocus()) native?.postMessage("attention");
    updateStudio();
    renderQueue();
    if (view === "history") void updateHistory();
    if (item.status === "ready" && item.job?.mode === "full" && !runningQueue) void maybeAskForSupport();
  }
}

async function cancel(item) {
  if (!item || !busy(item) || item.cancelRequested) return;
  const previous = item.status;
  item.status = "cancelling";
  item.cancelRequested = true;
  updateStudio();
  renderQueue();
  if (item.request && item.request.upload && !item.uploadSent) {
    item.request.abort();
  } else if (item.id) {
    try {
      await post(`${jobPath(item.id)}/cancel`);
    } catch (error) {
      item.status = previous;
      item.cancelRequested = false;
      updateStudio();
      renderQueue();
      notify(error.message);
    }
  }
}

$("restore").onclick = () => run(selected);
$("preview").onclick = () => run(selected, "preview");
$("cancel").onclick = () => cancel(selected);
$("run-queue").onclick = async () => {
  if (active || runningQueue) return;
  const items = queue.filter(item => waiting(item) || (item.file && item.job?.mode === "preview"));
  runningQueue = true;
  renderQueue();
  let done = 0;
  try {
    for (const item of items) {
      if (queue.includes(item)) await run(item);
      if (item.status === "ready") done++;
      if (item.status === "cancelled") break;
    }
  } finally {
    runningQueue = false;
    renderQueue();
  }
  if (done) {
    notify(t("Готово: {tracks}", {tracks: counted(done, TRACKS)}), {label: t("История"), run: () => show("history")});
    void maybeAskForSupport();
  }
};

/* Feed: queue and history */

function smallButton(label, handler, iconName, className = "pill small") {
  const button = element("button", className, label);
  if (iconName) withIcon(button, iconName);
  button.onclick = handler;
  return button;
}

function emptyList(iconName, title, description) {
  const empty = element("div", "list-empty");
  const mark = element("span", "empty-icon");
  mark.innerHTML = icon(iconName);
  empty.append(mark, element("strong", "", title), element("p", "", description));
  return empty;
}

function feedPost({name, meta, time, timeTitle, art, state}) {
  const node = element("article", "post");
  const mark = element("span", "art");
  mark.style.setProperty("--art", art || artwork(name));
  const top = element("div", "post-top");
  const title = element("strong", "", name);
  title.title = name;
  top.append(title);
  if (time) {
    const stamp = element("span", "post-time", time);
    if (timeTitle) stamp.title = timeTitle;
    top.append(stamp);
  }
  const description = element("div", `post-meta${state ? ` state-${state}` : ""}`, meta);
  description.title = meta;
  node.append(mark, top, description);
  return node;
}

function renderQueue() {
  const pending = queue.filter(item => waiting(item) || item.job?.mode === "preview").length;
  $("queue-count").textContent = queue.length;
  $("queue-count").hidden = !queue.length;
  $("queue-title").textContent = queue.length ? counted(queue.length, TRACKS) : t("Очередь");
  $("queue-info").textContent = queue.length ? t("Ждут обработки: {count}", {count: pending}) : t("Добавьте файлы, чтобы обработать их по порядку");
  $("run-queue").disabled = !pending || Boolean(active) || runningQueue || !config;
  if (view !== "queue") return;
  const list = $("queue-list");
  if (!queue.length) {
    list.replaceChildren(emptyList("stack", t("Очередь пуста"), t("Перетащите сюда несколько треков — Rewave улучшит их по очереди.")));
    return;
  }
  const focus = document.activeElement?.dataset.queue;
  const statuses = {queued: "Ожидает", uploading: "Передаём", running: "Обрабатываем", error: "Ошибка",
    cancelled: "Отменено", cancelling: "Останавливаем"};
  list.replaceChildren(...queue.map(item => {
    const status = t(item.status === "ready" ? (item.job?.mode === "preview" ? "Фрагмент готов" : "Готово") : statuses[item.status]);
    const meta = [item.meta.format, item.originalDuration ? formatTime(item.originalDuration) : null,
      item.status === "error" && item.job?.message ? `${status}: ${item.job.message}` : status].filter(Boolean).join(" · ");
    const node = feedPost({name: item.name, meta, art: item.art, state: item.status === "error" ? "error" : ""});
    node.dataset.selected = String(item === selected);
    if (busy(item)) {
      const bar = element("div", "post-progress");
      const fill = element("i");
      fill.style.setProperty("--value", `${item.job?.progress || 0}%`);
      bar.append(fill);
      node.append(bar);
    }
    const actions = element("div", "post-actions");
    const open = smallButton(t("Открыть"), () => { selectTrack(item); show("studio"); }, "wave");
    open.dataset.queue = `open-${item.localId}`;
    actions.append(open);
    if (busy(item)) {
      const button = smallButton(t("Отменить"), () => cancel(item), null, "pill small plain");
      button.disabled = item.status === "cancelling";
      button.dataset.queue = `cancel-${item.localId}`;
      actions.append(button);
    } else {
      const button = smallButton(t("Убрать"), () => {
        queue.splice(queue.indexOf(item), 1);
        if (selected === item) selectTrack(queue[0] || null);
        releaseSource(item);
        renderQueue();
      }, "close", "pill small plain");
      button.setAttribute("aria-label", t("Убрать {name} из очереди", {name: item.name}));
      button.dataset.queue = `remove-${item.localId}`;
      actions.append(button);
    }
    node.append(actions);
    return node;
  }));
  if (focus) list.querySelector(`[data-queue="${focus}"]`)?.focus({preventScroll: true});
}

function renderHistory() {
  const list = $("history-list");
  if (!records.length) {
    list.replaceChildren(emptyList("clock", t("Здесь пока пусто"), t("Полностью обработанные треки появятся в истории, и их можно будет снова сравнить.")));
    return;
  }
  const query = $("history-search").value.trim().toLocaleLowerCase();
  const found = query ? records.filter(record => record.name.toLocaleLowerCase().includes(query)) : records;
  if (!found.length) {
    list.replaceChildren(emptyList("search", t("Ничего не найдено"), t("Попробуйте другое название.")));
    return;
  }
  list.replaceChildren(...found.map((record, index) => {
    const date = new Date(record.date);
    const node = feedPost({name: record.name, time: timeAgo(record.date),
      timeTitle: date.toLocaleString(locale(), {dateStyle: "long", timeStyle: "short"}),
      meta: [formatTime(record.duration), record.format, record.device.toUpperCase(), record.cached ? null : t("кэш очищен")].filter(Boolean).join(" · ")});
    if (index > 12) node.style.animation = "none";
    const actions = element("div", "post-actions");
    if (record.cached) actions.append(smallButton(t("Сравнить"), async () => {
      try {
        const job = await read(jobPath(record.id));
        selectTrack({id: record.id, name: record.name, status: "ready", job, art: artwork(record.name)});
        show("studio");
      } catch (error) { notify(error.message); }
    }, "wave"));
    if (record.saved) actions.append(smallButton(t("Папка"), async () => {
      try { await post(`${jobPath(record.id)}/folder`); }
      catch (error) { notify(error.message); }
    }, "folder", "pill small plain"));
    if (actions.childElementCount) node.append(actions);
    return node;
  }));
}

async function updateHistory() {
  try {
    records = await read("/api/history");
    renderHistory();
  } catch (error) {
    notify(error.message);
  }
}
$("history-search").addEventListener("input", renderHistory);

async function refreshCache() {
  try {
    config.cache_bytes = (await read("/api/config")).cache_bytes;
    if ($("cache-size")) $("cache-size").textContent = fileSize(config.cache_bytes);
  } catch (error) {
    notify(error.message);
  }
}

/* Keyboard */

document.addEventListener("keydown", event => {
  if ($("dialog").open || event.altKey) return;
  const target = event.target instanceof Element ? event.target : document.body;
  const ctrl = event.ctrlKey || event.metaKey;
  if (ctrl) {
    const views = ["Digit1", "Digit2", "Digit3", "Digit4"].indexOf(event.code);
    if (event.code === "KeyO") filePicker.click();
    else if (event.code === "Enter") { if (!$("restore").hidden && !$("restore").disabled) void run(selected); }
    else if (event.code === "KeyS") { if (!$("download").hidden) $("download").click(); }
    else if (event.code === "Comma") show("settings");
    else if (views !== -1) show(Object.keys(titles)[views]);
    else return;
    event.preventDefault();
    return;
  }
  if (target.closest("input, select, textarea") && !target.classList.contains("invisible-range")) return;
  if (event.key === "?" || event.code === "F1") showShortcuts();
  else if (event.code === "Space" && !target.closest("button, a")) player.toggle();
  else if (event.code === "KeyA") player.switch(0);
  else if (event.code === "KeyB") player.switch(1);
  else if ((event.code === "ArrowLeft" || event.code === "ArrowRight") && target.type !== "range") {
    player.seek(player.position + (event.code === "ArrowLeft" ? -5 : 5));
  } else return;
  event.preventDefault();
});

native?.addEventListener("message", event => {
  if (typeof event.data !== "string") return;
  if (event.data.startsWith("folder:")) saveSettings({folder: event.data.slice(7)}, true);
  if (event.data.startsWith("checkpoint:")) saveSettings({checkpoint: event.data.slice(11)}, true);
  if (event.data.startsWith("saved:")) notify(t("Сохранено · {name}", {name: event.data.slice(6)}));
  if (event.data === "save-error") notify(t("Сохранение прервано."));
});
systemTheme.addEventListener("change", () => { if (!options || options.theme === "system") applyTheme(); });
// The queue lives only in this page. In a browser tab, ask before losing it.
if (!native) addEventListener("beforeunload", event => { if (active || queue.length) event.preventDefault(); });

async function initialize() {
  const start = location.hash.slice(1);
  try {
    config = await read("/api/config");
    options = config.settings;
    setLanguage(options.language);
    $("view-title").textContent = t(titles[view]);
    $("use-example").hidden = !config.example;
    settings.sync(options, config, true);
    applyTheme();
    renderEngine();
    updateStudio();
    renderQueue();
    if (titles[start]) show(start);
    if (options.seen_version !== config.version) {
      const returning = Boolean(options.seen_version) || (await read("/api/history").catch(() => [])).length > 0;
      if (!returning) showIntro(true);
      else if (RELEASE_NOTES[config.version]) showIntro(false);
      saveSettings({seen_version: config.version});
    }
    setTimeout(checkUpdates, 2500);
    setInterval(checkUpdates, UPDATE_INTERVAL);
  } catch (error) {
    renderEngine("Движок недоступен");
    notify(error.message);
  }
}
void initialize();
