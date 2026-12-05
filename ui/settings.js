import {icon} from "./icons.js";
import {RELEASE_NOTES} from "./whatsnew.js";
import {fileSize, locale, t} from "./i18n.js";

// The values of each profile come from the server (PRESETS in studio_state.py).
const profiles = [
  ["fast", "Быстро", "Самый быстрый. Длинные фрагменты с коротким перекрытием, а на видеокарте — половинная точность FP16 и меньше видеопамяти."],
  ["balanced", "Баланс", "Рекомендуется. Полная точность и хорошая скорость — подходит для большинства треков."],
  ["quality", "Качество", "Максимальная точность: больше перекрытие и контекст, результат как при обработке трека целиком. Медленнее остальных."],
  ["custom", "Свой", "Ваши значения из «Параметров профиля». Профиль переключается сюда сам, когда вы меняете их вручную."],
];
const customFields = new Set(["chunk", "overlap", "context", "batch", "fp16"]);
const number = value => Number(value).toLocaleString(locale());

export function engineStatus(options, config) {
  const chosen = options.device === "auto" ? config.device : options.device;
  const ready = chosen !== "cuda" || config.device === "cuda";
  const model = options.model === "local" ? options.checkpoint.split(/[\\/]/).pop() || t("Выберите веса Apollo") : config.model;
  if (chosen === "cuda" && ready) {
    const memory = config.vram ? ` · ${t("{value} ГБ видеопамяти", {value: Math.round(config.vram / 2 ** 30)})}` : "";
    return {ready, title: config.gpu, short: `CUDA · ${config.gpu.replace(/^NVIDIA (GeForce )?/, "")}`, detail: `CUDA${memory} · ${model}`};
  }
  if (chosen === "cuda") return {ready, title: t("CUDA недоступна"), short: t("CUDA недоступна"), detail: t("Видеокарта NVIDIA не найдена. Выберите «Авто» или CPU.")};
  const idle = config.device === "cuda" ? ` · ${t("видеокарта не используется")}` : "";
  return {ready, title: t("Процессор"), short: "CPU", detail: `CPU${idle} · ${model}`};
}
// Changing these adds, removes or limits other rows.
const structural = new Set(["language", "format", "model", "device", "chunk", "limiter", "folder"]);
const select = (key, label, hint, options) => ({key, label, hint, options});
const choice = (key, label, hint, options) => ({key, label, hint, options, type: "choice"});
const toggle = (key, label, hint) => ({key, label, hint, type: "checkbox"});
const slider = (key, label, hint, min, max, step, unit) => ({key, label, hint, type: "range", min, max, step, unit});
const pair = (value, label) => [String(value), label ?? String(value)];
export const escape = value => String(value).replaceAll("&", "&amp;").replaceAll("<", "&lt;")
  .replaceAll(">", "&gt;").replaceAll('"', "&quot;");
const link = (href, label, name) => `<a class="pill small" href="${escape(href)}" target="_blank" rel="noreferrer">${icon(name)}${t(label)}</a>`;

export function updateStatus(update) {
  if (!update) return ["unknown", t("Обновления ещё не проверялись")];
  if (update.available) return ["available", t("Доступна версия {version}", {version: update.latest})];
  if (update.status === "ok") return ["latest", t("Установлена последняя версия")];
  if (update.status === "disabled") return ["unknown", t("Автопроверка выключена")];
  if (update.status === "none") return ["unknown", t("Релизов на GitHub пока нет")];
  return ["unknown", t("Нет связи с GitHub")];
}

function engineRows(options, config) {
  const cuda = config.device === "cuda";
  const engine = engineStatus(options, config);
  return [
    {key: "engine", label: `<span class="engine-dot" data-ready="${engine.ready}"></span>${escape(engine.title)}`, hint: escape(engine.detail),
      html: `<button class="pill small" data-action="check">${t("Проверить")}</button>${config.managed ? `<button class="pill small plain" data-action="reinstall">${t("Переустановить…")}</button>` : ""}`},
    select("device", "Устройство", "«Авто» выбирает NVIDIA CUDA, когда она доступна. На CPU те же веса работают медленнее.",
      [pair("auto", "Авто"), ["cuda", "CUDA · NVIDIA", !cuda], pair("cpu", "CPU")]),
    select("model", "Модель", "Официальная модель восстанавливает звук после сжатия MP3. Можно подключить совместимые веса Apollo.",
      [pair("apollo", "Apollo · MP3 Restore"), pair("local", "Локальный чекпоинт")]),
    ...(options.model === "local" ? [{key: "checkpoint", type: "path", label: "Файл чекпоинта",
      hint: "Совместимые веса из источника, которому вы доверяете.", pick: "choose-checkpoint"}] : []),
  ];
}

function exportRows(options) {
  const flac = options.format === "flac";
  return [
    choice("format", "Формат", "WAV — для редакторов, FLAC сжимает без потерь, MP3 экономит место.",
      [pair("wav", "WAV"), pair("flac", "FLAC"), pair("mp3", "MP3")]),
    ...(options.format === "mp3" ? [
      select("bitrate", "Битрейт MP3", "Выше битрейт — больше деталей сохраняет кодек и крупнее файл.",
        [192, 256, 320].map(value => pair(value, t("{value} кбит/с", {value}))))
    ] : [
      select("depth", "Битовая глубина", "24 бит подходят для монтажа, 16 бит уменьшают файл. Float доступен для WAV.",
        [pair(16, "16 бит"), pair(24, "24 бита"), ...(flac ? [] : [pair("float", "32 бита float")])])
    ]),
    select("rate", "Частота дискретизации", "Apollo работает на 44,1 кГц. Здесь задаётся частота готового файла.",
      [pair("source", "Как в исходнике"), pair(44100, t("{value} кГц", {value: number(44.1)})), pair(48000, t("{value} кГц", {value: 48}))]),
    {key: "folder", type: "path", label: "Папка сохранения",
      hint: "Готовые треки сохраняются сюда автоматически. Пустое поле — сохранение вручную.", pick: "choose-folder"},
    toggle("suffix", "Суффикс _enhanced", "Дописывается к имени файла. При совпадении имён создаётся новый файл."),
    {...toggle("open_folder", "Открывать папку после экспорта", "Показывает готовый файл в Проводнике."), disabled: !options.folder}
  ];
}

export class Settings {
  constructor(container, native, update, action) {
    this.container = container;
    this.native = native;
    this.update = update;
    this.action = action;
    container.addEventListener("input", event => {
      const control = event.target;
      if (control.type !== "range") return;
      control.nextElementSibling.textContent = this.readRange(control);
      control.style.setProperty("--value", this.percent(control));
    });
    container.addEventListener("change", event => this.change(event.target));
    container.addEventListener("click", event => {
      const button = event.target.closest("button");
      if (!button) return;
      if (button.dataset.preset) this.pick(button.dataset.preset);
      if (button.dataset.choice) this.apply(button.dataset.choice, button.dataset.value);
      if (button.dataset.action) this.action(button.dataset.action);
    });
  }

  // A profile sets its parameters; the rows that changed light up so it is
  // visible what the choice did. "Свой" keeps the values and leads to them.
  pick(preset) {
    const values = this.config.presets?.[preset];
    if (!values) {
      if (this.options.preset !== "custom") this.update({preset: "custom"});
      this.container.querySelector("#profile-params")?.scrollIntoView({behavior: "smooth", block: "start"});
      return;
    }
    this.changed = new Set(Object.keys(values).filter(key => this.options[key] !== values[key]));
    this.update({...values, preset}, true);
  }

  profileRow() {
    const label = t("Профиль обработки");
    return `<div class="row profile">
      <div class="row-copy"><strong>${t("Профиль")}</strong><p id="profile-text"></p></div>
      <div class="segmented" role="group" aria-label="${label}">${profiles.map(([key, label]) =>
        `<button type="button" data-preset="${key}" aria-pressed="false">${t(label)}</button>`).join("")}</div>
      <div class="profile-facts" id="profile-facts" aria-live="polite"></div>
    </div>`;
  }

  renderProfile() {
    const options = this.options;
    for (const button of this.container.querySelectorAll("[data-preset]")) {
      button.setAttribute("aria-pressed", String(options.preset === button.dataset.preset));
    }
    const text = this.container.querySelector("#profile-text");
    const facts = this.container.querySelector("#profile-facts");
    if (!text || !facts) return;
    text.textContent = t((profiles.find(([key]) => key === options.preset) || profiles[3])[2]);
    const items = [[t("Фрагмент {value} с", {value: number(options.chunk)})], [t("Перекрытие {value} с", {value: number(options.overlap)})],
      [t("Контекст {value} с", {value: number(options.context)})]];
    if (options.batch > 1) items.push([`Batch ${options.batch}`]);
    if (this.cuda && options.device !== "cpu") {
      items.push([options.fp16 ? "FP16" : "FP32"]);
      // Measured peak of the model: about 0.4 GB per second of fragment with
      // its context, half of it with FP16 (see PRESETS in studio_state.py).
      const need = (options.fp16 ? .213 : .397) * (options.chunk + 2 * options.context) * options.batch + .07;
      const total = this.config.vram ? this.config.vram / 2 ** 30 : 0;
      const tight = total && need > total * .8;
      const memory = {need: number(need.toFixed(1)), total: Math.round(total)};
      items.push([t(total ? "≈ {need} из {total} ГБ видеопамяти" : "≈ {need} ГБ видеопамяти", memory), tight ? "warn" : ""]);
      if (tight) text.textContent += ` ${t("Видеопамяти может не хватить — выберите «Быстро» или фрагменты короче.")}`;
    }
    facts.replaceChildren(...items.map(([label, className]) => {
      const item = document.createElement("span");
      item.textContent = label;
      if (className) item.className = className;
      return item;
    }));
  }

  readRange(control) {
    return `${Number(control.value).toLocaleString(locale())}${control.dataset.unit}`;
  }

  percent(control) {
    const min = Number(control.min), max = Number(control.max);
    return `${max > min ? (Number(control.value) - min) / (max - min) * 100 : 0}%`;
  }

  apply(key, value) {
    const patch = {[key]: value};
    if (customFields.has(key)) patch.preset = "custom";
    if (key === "format" && value === "flac" && this.options.depth === "float") patch.depth = "24";
    if (key === "chunk") patch.overlap = Math.min(this.options.overlap, value / 2);
    if (key === "folder" && !String(value).trim()) patch.open_folder = false;
    this.update(patch, structural.has(key));
  }

  change(control) {
    const key = control.dataset.setting;
    if (!key) return;
    this.apply(key, control.type === "checkbox" ? control.checked : control.dataset.number ? Number(control.value) : control.value);
  }

  row(spec) {
    const id = `setting-${spec.key}`;
    const current = this.options[spec.key];
    const attrs = `id="${id}" data-setting="${spec.key}" aria-describedby="${id}-hint"${spec.disabled ? " disabled" : ""}`;
    let control = spec.html;
    if (spec.type === "choice") {
      control = `<div class="segmented" role="group" aria-label="${escape(spec.label)}">${spec.options.map(([value, label]) =>
        `<button type="button" data-choice="${spec.key}" data-value="${escape(value)}" aria-pressed="${String(current) === value}">${t(label)}</button>`).join("")}</div>`;
    } else if (spec.options) {
      control = `<span class="select"><select ${attrs}${spec.number ? ' data-number="true"' : ""}>${spec.options.map(([value, label, disabled]) =>
        `<option value="${escape(value)}"${String(current) === value ? " selected" : ""}${disabled ? " disabled" : ""}>${t(label)}</option>`).join("")}</select></span>`;
    } else if (spec.type === "checkbox") {
      control = `<input ${attrs} class="toggle" type="checkbox" role="switch"${current ? " checked" : ""}>`;
    } else if (spec.type === "range") {
      control = `<input ${attrs} type="range" data-number="true" min="${spec.min}" max="${spec.max}" step="${spec.step}" value="${current}" data-unit="${t(spec.unit)}"><output for="${id}">${current.toLocaleString(locale())}${t(spec.unit)}</output>`;
    } else if (spec.type === "path") {
      const empty = t("Не выбрана");
      control = `<input ${attrs} type="text" value="${escape(current)}" placeholder="${empty}" spellcheck="false">${this.native ? `<button class="pill small" data-action="${spec.pick}">${t("Выбрать…")}</button>` : ""}`;
    }
    const label = spec.html || spec.type === "choice" ? `<strong>${t(spec.label)}</strong>` : `<label for="${id}">${t(spec.label)}</label>`;
    const changed = this.changed?.has(spec.key) ? " changed" : "";
    return `<div class="row${changed}"><div class="row-copy">${label}<p id="${id}-hint">${t(spec.hint)}</p></div><div class="row-control">${control}</div></div>`;
  }

  group(title, rows, foot = "", id = "") {
    return `<section class="group"${id ? ` id="${id}"` : ""}><h2 class="group-title">${t(title)}</h2><div class="group-body">${rows.map(row => typeof row === "string" ? row : this.row(row)).join("")}</div>${foot ? `<p class="group-foot">${t(foot)}</p>` : ""}</section>`;
  }

  setUpdate(update) {
    const status = this.container.querySelector("#about-status");
    if (!status) return;
    const [state, text] = updateStatus(update);
    status.dataset.state = state;
    status.textContent = text;
  }

  sync(options, config, rebuild = false) {
    this.options = options;
    this.config = config;
    this.cuda = config.device === "cuda";
    if (!rebuild && this.container.firstElementChild) {
      this.renderProfile();
      for (const button of this.container.querySelectorAll("[data-choice]")) {
        button.setAttribute("aria-pressed", String(String(options[button.dataset.choice]) === button.dataset.value));
      }
      return;
    }
    const focus = this.container.contains(document.activeElement) ? document.activeElement.id : null;
    const position = this.container.scrollTop;
    const links = config.links || {};
    const [state, status] = updateStatus(config.update);
    const about = `<section class="about">
      <img src="/favicon.ico" alt="">
      <div class="about-copy">
        <h2>Rewave</h2>
        <p>${t("Версия {version}", {version: escape(config.version)})} · <span class="about-status" id="about-status" data-state="${state}">${status}</span></p>
        <p>${t("Бесплатно и с открытым кодом. Создано Reimukhan (Wonder505).")}</p>
        <div class="about-actions">
          <button class="pill small" data-action="check-update">${icon("refresh")}${t("Проверить обновления")}</button>
          <button class="pill small" data-action="whats-new">${t(RELEASE_NOTES[config.version] ? "Что нового" : "Знакомство")}</button>
          <button class="pill small love" data-action="support">${icon("heart-fill")}${t("Поддержать")}</button>
        </div>
      </div>
    </section>`;
    const gpu = this.cuda && options.device !== "cpu";
    const processing = [
      this.profileRow(),
      slider("strength", "Сила эффекта", "0% оставляет исходный сигнал, 100% — полный результат Apollo.", 0, 100, 1, "%"),
      toggle("adaptive", "Адаптивная обработка", "Ослабляет эффект там, где в исходнике уже есть высокие частоты."),
      toggle("limiter", "Защита True Peak", "Сдерживает межсэмпловые пики перед экспортом и снижает риск клиппинга."),
      {...slider("ceiling", "Порог True Peak", "Максимальный уровень сигнала до кодирования файла.", -12, 0, .1, " dBTP"), disabled: !options.limiter}
    ];
    const parameters = [
      slider("chunk", "Длина фрагмента", "Трек обрабатывается кусками такой длины. Длиннее — меньше повторной работы на стыках, но больше видеопамяти.", 1, 20, .5, " с"),
      slider("overlap", "Перекрытие", "Соседние фрагменты плавно склеиваются на этом отрезке. Больше — незаметнее стык, но медленнее.", 0, options.chunk / 2, .25, " с"),
      slider("context", "Контекст по краям", "Сколько соседнего звука модель слышит вокруг фрагмента. С 1 с результат как при обработке целиком.", 0, 2, .25, " с"),
      {...select("batch", "Batch Size", "Фрагментов за один проход. Обычно не ускоряет, но умножает расход видеопамяти.", [1, 2, 3, 4].map(value => pair(value))), number: true},
      {...toggle("fp16", "Половинная точность FP16", gpu ? "Быстрее и почти вдвое меньше видеопамяти. Разница в звуке ничтожна." : "Работает только на видеокарте NVIDIA."),
        disabled: !gpu}
    ];
    const appearance = [
      choice("language", "Язык", "«Авто» следует языку Windows.", [pair("auto", "Авто"), pair("en", "English"), pair("ru", "Русский")]),
      choice("theme", "Тема", "«Авто» следует настройкам Windows.", [pair("light", "Светлая"), pair("dark", "Тёмная"), pair("system", "Авто")])
    ];
    const updates = [
      toggle("update_check", "Проверять автоматически", "Раз в несколько часов Rewave спрашивает у GitHub, вышла ли новая версия. О вас ничего не передаётся."),
      {key: "releases", label: "Все версии", hint: "Список изменений и установщики на GitHub.",
        html: links.releases ? link(links.releases, "Релизы", "external") : ""}
    ];
    const maintenance = [
      {key: "cache", label: "Кэш студии", hint: "Аудио и анализ для истории. Файлы в папке экспорта не затрагиваются.",
        html: `<output id="cache-size">${fileSize(config.cache_bytes)}</output><button class="pill small" data-action="clear-cache">${t("Очистить")}</button>`},
      select("cache_limit", "Лимит кэша", "Сверх лимита удаляются самые старые сравнения. Из фрагментов хранятся три последних.",
        [...["2", "5", "10", "20"].map(value => pair(value, t("{value} ГБ", {value}))), pair("0", "Без ограничения")]),
      {key: "logs", label: "Журнал", hint: "События и ошибки обработки — помогут разобраться, если что-то пошло не так.",
        html: `<button class="pill small" data-action="logs">${t("Открыть")}</button>`}
    ];
    const credits = [
      {key: "apollo", label: "Apollo", hint: "Модель Kai Li и Yi Luo (Look2Hear, Tsinghua University).",
        html: link("https://github.com/JusperLee/Apollo", "Проект", "github")},
      {key: "author", label: "Автор", hint: "Reimukhan · Wonder505. Пишите идеи и сообщения об ошибках.",
        html: `<div class="links">${links.telegram ? link(links.telegram, "Telegram", "telegram") : ""}${links.github ? link(links.github, "GitHub", "github") : ""}</div>`},
      {key: "license", label: "Лицензии", hint: "Apollo — CC BY-SA 4.0. Сторонние компоненты имеют свои условия.",
        html: `<button class="pill small" data-action="notices">${t("Авторы")}</button><button class="pill small" data-action="license">${t("Лицензия")}</button>`}
    ];
    this.container.innerHTML = about + this.group("Обработка", processing) +
      this.group("Параметры профиля", parameters, "Профиль задаёт их сам. Измените любой — и профиль станет «Свой».", "profile-params") +
      this.group("Движок и модель", engineRows(options, config), "", "engine-settings") + this.group("Экспорт", exportRows(options)) +
      this.group("Внешний вид", appearance) + this.group("Обновления", updates) +
      this.group("Обслуживание", maintenance) + this.group("Авторы и лицензии", credits,
        "Rewave — независимый проект и не является официальным продуктом авторов Apollo.");
    // The page's policy refuses style attributes in markup; set the fill here.
    for (const range of this.container.querySelectorAll('input[type="range"]')) range.style.setProperty("--value", this.percent(range));
    this.renderProfile();
    this.changed = null;
    this.container.scrollTop = position;
    if (focus) document.getElementById(focus)?.focus({preventScroll: true});
  }
}
