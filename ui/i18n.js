// The interface speaks Russian and English. Russian is the source text in the
// code; t() returns it, or its English translation from EN below. {name}
// marks a value filled in at run time. tests/test_i18n.py checks that every
// Russian text of the interface has an English translation here.

const RUSSIAN_SPEAKING = ["ru", "be", "kk", "ky", "tg"];

export const TRACKS = {ru: ["трек", "трека", "треков"], en: ["track", "tracks"]};
const SIZE_UNITS = {ru: ["Б", "КБ", "МБ", "ГБ"], en: ["B", "KB", "MB", "GB"]};

const EN = /* dictionary */ {
  "Студия": "Studio",
  "Очередь": "Queue",
  "История": "History",
  "Настройки": "Settings",
  "{value} кГц": "{value} kHz",
  "{value} дБ": "{value} dB",
  "{value} ГБ": "{value} GB",
  "{value} кбит/с": "{value} kbps",
  "≈ {value} кбит/с": "≈ {value} kbps",
  "{value} бит": "{value}-bit",
  "сейчас": "now",
  "{count} мин": "{count} min",
  "{count} ч": "{count} h",
  "{count} д": "{count} d",
  "Ошибка движка ({status})": "Engine error ({status})",
  "Что нового в Rewave {version}": "What’s new in Rewave {version}",
  "Коротко о главном в этой версии.": "The highlights of this version.",
  "Начать": "Get started",
  "Продолжить": "Continue",
  "Горячие клавиши": "Keyboard shortcuts",
  "Поставить звезду на GitHub": "Star on GitHub",
  "Скопировать ссылку для друга": "Copy link for a friend",
  "Ссылка на Rewave скопирована": "Link to Rewave copied",
  "Поддержать Rewave": "Support Rewave",
  "Rewave бесплатный и останется таким. Если он вам помог, можно оставить автору чаевые, поставить звезду на GitHub или рассказать друзьям.": "Rewave is free and always will be. If it helped you, you can tip the author, star the project on GitHub or tell your friends.",
  "Без рекламы, подписок и платных функций. Спасибо, что вы здесь.": "No ads, no subscriptions, no paid features. Thank you for being here.",
  "Чаевые в USDT": "Tip in USDT",
  "Сеть TRON (TRC20). Отправляйте только USDT в этой сети — другие монеты и сети не дойдут, и деньги пропадут.": "TRON network (TRC20). Send only USDT on this network — other coins or networks won’t arrive and the funds will be lost.",
  "Скопировать адрес": "Copy address",
  "Адрес скопирован": "Address copied",
  "QR-код адреса {coin} ({network})": "QR code of the {coin} ({network}) address",
  "Нравится Rewave? Его можно поддержать — по желанию.": "Enjoying Rewave? You can support it — only if you want to.",
  "Поддержать": "Support",
  "Rewave {version} — обновить": "Rewave {version} — update",
  "У вас версия {version}.": "You have version {version}.",
  "Новая вышла {date}.": "The new one came out on {date}.",
  "Запустите скачанный установщик: он закроет Rewave и обновит его. Настройки, история и движок сохранятся.": "Run the downloaded installer: it closes Rewave and updates it. Your settings, history and engine stay.",
  "Скачать": "Download",
  "Страница релиза": "Release page",
  "Пропустить эту версию": "Skip this version",
  "У вас последняя версия · {version}": "You’re up to date · {version}",
  "Не удалось проверить обновления.": "Couldn’t check for updates.",
  "Журнал": "Log",
  "Журнал пока пуст.": "The log is empty.",
  "Авторы и компоненты": "Credits and components",
  "Проверяем движок…": "Checking the engine…",
  "Очистить кэш?": "Clear the cache?",
  "В истории пропадёт возможность слушать и сравнивать обработанные треки. Файлы в папке экспорта сохранятся.": "Tracks in History will no longer play or compare. Files in your export folder stay.",
  "Очистить": "Clear",
  "Кэш очищен. Часть файлов занята другой программой — Rewave удалит их позже.": "Cache cleared. Some files are in use by another program — Rewave will remove them later.",
  "Кэш очищен": "Cache cleared",
  "Переустановить движок?": "Reinstall the engine?",
  "Движок будет собран заново, PyTorch загрузится ещё раз (для CUDA — около 2,6 ГиБ). Настройки, веса Apollo и сохранённые треки останутся.": "The engine will be rebuilt and PyTorch downloaded again (about 2.6 GiB for CUDA). Your settings, the Apollo weights and saved tracks stay.",
  "Переустановить": "Reinstall",
  "Поддерживаются непустые файлы WAV, MP3, FLAC и M4A.": "Supported: non-empty WAV, MP3, FLAC and M4A files.",
  "В очереди {tracks}": "{tracks} in the queue",
  "Открыть": "Open",
  "Apollo — пример.wav": "Apollo — example.wav",
  "фрагмент с {time}": "preview from {time}",
  "Обработать до 8 секунд с позиции плеера": "Process up to 8 seconds from the player position",
  "Повторить": "Run again",
  "Улучшить": "Enhance",
  "Останавливаем после текущего блока…": "Stopping after the current block…",
  "Передаём аудиофайл…": "Uploading the audio file…",
  "Готово к обработке": "Ready to enhance",
  "Чанк {chunk}/{chunks}": "Chunk {chunk}/{chunks}",
  "Сохранено · {name}": "Saved · {name}",
  "32 бит float": "32-bit float",
  "Изменения сигнала": "Signal changes",
  "Спектрограмма · до кодирования": "Spectrogram · before encoding",
  "Apollo восстанавливает детали": "Apollo is restoring detail",
  "Аудиоволна": "Waveform",
  "Сильнее всего изменилось · {where}": "Biggest change · {where}",
  "Заметных изменений по частотным полосам нет": "No noticeable changes across frequency bands",
  "Перейти к этому месту в плеере": "Jump to this point in the player",
  "{delta} дБ SI-SDR · {before} → {after} дБ": "{delta} dB SI-SDR · {before} → {after} dB",
  "Чистый WAV 44,1 кГц должен совпадать по началу, длительности и числу каналов.": "The clean 44.1 kHz WAV must match in start, length and channel count.",
  "Передаём аудио · {loaded} / {total}": "Uploading audio · {loaded} / {total}",
  "Ошибка передачи файла.": "The file upload failed.",
  "Связь с движком прервалась.": "Lost the connection to the engine.",
  "Обработка отменена": "Processing cancelled",
  "Готово: {tracks}": "Done: {tracks}",
  "Ждут обработки: {count}": "Waiting: {count}",
  "Добавьте файлы, чтобы обработать их по порядку": "Add files to enhance them one by one",
  "Очередь пуста": "The queue is empty",
  "Перетащите сюда несколько треков — Rewave улучшит их по очереди.": "Drop a few tracks here — Rewave enhances them one after another.",
  "Ожидает": "Waiting",
  "Передаём": "Uploading",
  "Обрабатываем": "Processing",
  "Ошибка": "Error",
  "Отменено": "Cancelled",
  "Останавливаем": "Stopping",
  "Фрагмент готов": "Preview ready",
  "Готово": "Done",
  "Отменить": "Cancel",
  "Убрать": "Remove",
  "Убрать {name} из очереди": "Remove {name} from the queue",
  "Здесь пока пусто": "Nothing here yet",
  "Полностью обработанные треки появятся в истории, и их можно будет снова сравнить.": "Fully enhanced tracks appear here, ready to compare again.",
  "Ничего не найдено": "No results",
  "Попробуйте другое название.": "Try another name.",
  "кэш очищен": "cache cleared",
  "Сравнить": "Compare",
  "Папка": "Folder",
  "Сохранение прервано.": "Saving was interrupted.",
  "Движок недоступен": "Engine unavailable",
  "Трек не выбран": "No track selected",
  "Этот файл не удалось воспроизвести.": "This file can’t be played.",
  "Пауза": "Pause",
  "Воспроизвести": "Play",

  "Быстро": "Fast",
  "Баланс": "Balanced",
  "Качество": "Quality",
  "Свой": "Custom",
  "Самый быстрый. Длинные фрагменты с коротким перекрытием, а на видеокарте — половинная точность FP16 и меньше видеопамяти.": "The fastest. Long chunks with a short overlap, plus half precision (FP16) and less video memory on the GPU.",
  "Рекомендуется. Полная точность и хорошая скорость — подходит для большинства треков.": "Recommended. Full precision at a good speed — right for most tracks.",
  "Максимальная точность: больше перекрытие и контекст, результат как при обработке трека целиком. Медленнее остальных.": "Maximum precision: more overlap and context, the same result as processing the whole track at once. Slower than the others.",
  "Ваши значения из «Параметров профиля». Профиль переключается сюда сам, когда вы меняете их вручную.": "Your own values from Profile parameters. The profile switches here by itself when you change them.",
  "Выберите веса Apollo": "Choose Apollo weights",
  "{value} ГБ видеопамяти": "{value} GB of video memory",
  "CUDA недоступна": "CUDA unavailable",
  "Видеокарта NVIDIA не найдена. Выберите «Авто» или CPU.": "No NVIDIA GPU found. Choose Auto or CPU.",
  "видеокарта не используется": "GPU not used",
  "Процессор": "Processor",
  "Обновления ещё не проверялись": "Not checked for updates yet",
  "Доступна версия {version}": "Version {version} is available",
  "Установлена последняя версия": "You’re up to date",
  "Автопроверка выключена": "Automatic checks are off",
  "Релизов на GitHub пока нет": "No releases on GitHub yet",
  "Нет связи с GitHub": "Can’t reach GitHub",
  "Проверить": "Check",
  "Переустановить…": "Reinstall…",
  "Устройство": "Device",
  "«Авто» выбирает NVIDIA CUDA, когда она доступна. На CPU те же веса работают медленнее.": "Auto uses NVIDIA CUDA when it’s available. On the CPU the same weights run slower.",
  "Авто": "Auto",
  "Модель": "Model",
  "Официальная модель восстанавливает звук после сжатия MP3. Можно подключить совместимые веса Apollo.": "The official model restores audio after MP3 compression. You can also load compatible Apollo weights.",
  "Локальный чекпоинт": "Local checkpoint",
  "Файл чекпоинта": "Checkpoint file",
  "Совместимые веса из источника, которому вы доверяете.": "Compatible weights from a source you trust.",
  "Формат": "Format",
  "WAV — для редакторов, FLAC сжимает без потерь, MP3 экономит место.": "WAV for editors, FLAC compresses losslessly, MP3 saves space.",
  "Битрейт MP3": "MP3 bitrate",
  "Выше битрейт — больше деталей сохраняет кодек и крупнее файл.": "A higher bitrate keeps more detail and makes a larger file.",
  "Битовая глубина": "Bit depth",
  "24 бит подходят для монтажа, 16 бит уменьшают файл. Float доступен для WAV.": "24-bit suits editing, 16-bit makes smaller files. Float is available for WAV.",
  "16 бит": "16-bit",
  "24 бита": "24-bit",
  "32 бита float": "32-bit float",
  "Частота дискретизации": "Sample rate",
  "Apollo работает на 44,1 кГц. Здесь задаётся частота готового файла.": "Apollo works at 44.1 kHz. This sets the rate of the finished file.",
  "Как в исходнике": "Same as source",
  "Папка сохранения": "Export folder",
  "Готовые треки сохраняются сюда автоматически. Пустое поле — сохранение вручную.": "Finished tracks are saved here automatically. Leave it empty to save by hand.",
  "Суффикс _enhanced": "_enhanced suffix",
  "Дописывается к имени файла. При совпадении имён создаётся новый файл.": "Added to the file name. If the name is taken, a new file is created.",
  "Открывать папку после экспорта": "Open the folder after export",
  "Показывает готовый файл в Проводнике.": "Shows the finished file in File Explorer.",
  "Профиль": "Profile",
  "Профиль обработки": "Processing profile",
  "Фрагмент {value} с": "Chunk {value} s",
  "Перекрытие {value} с": "Overlap {value} s",
  "Контекст {value} с": "Context {value} s",
  "≈ {need} ГБ видеопамяти": "≈ {need} GB of video memory",
  "≈ {need} из {total} ГБ видеопамяти": "≈ {need} of {total} GB of video memory",
  "Видеопамяти может не хватить — выберите «Быстро» или фрагменты короче.": "Video memory may run out — choose Fast or shorter chunks.",
  "Не выбрана": "Not set",
  "Выбрать…": "Choose…",
  "Версия {version}": "Version {version}",
  "Бесплатно и с открытым кодом. Создано Reimukhan (Wonder505).": "Free and open source. Made by Reimukhan (Wonder505).",
  "Проверить обновления": "Check for updates",
  "Что нового": "What’s new",
  "Знакомство": "Tour",
  "Сила эффекта": "Effect strength",
  "0% оставляет исходный сигнал, 100% — полный результат Apollo.": "0% keeps the original signal, 100% is the full Apollo result.",
  "Адаптивная обработка": "Adaptive processing",
  "Ослабляет эффект там, где в исходнике уже есть высокие частоты.": "Eases off where the source already has high frequencies.",
  "Защита True Peak": "True Peak protection",
  "Сдерживает межсэмпловые пики перед экспортом и снижает риск клиппинга.": "Holds back inter-sample peaks before export to lower the risk of clipping.",
  "Порог True Peak": "True Peak ceiling",
  "Максимальный уровень сигнала до кодирования файла.": "The highest signal level before the file is encoded.",
  "Длина фрагмента": "Chunk length",
  "Трек обрабатывается кусками такой длины. Длиннее — меньше повторной работы на стыках, но больше видеопамяти.": "The track is processed in pieces of this length. Longer means less repeated work at the joins, but more video memory.",
  "Перекрытие": "Overlap",
  "Соседние фрагменты плавно склеиваются на этом отрезке. Больше — незаметнее стык, но медленнее.": "Neighbouring chunks are blended over this span. More hides the joins better but takes longer.",
  "Контекст по краям": "Edge context",
  "Сколько соседнего звука модель слышит вокруг фрагмента. С 1 с результат как при обработке целиком.": "How much surrounding audio the model hears around each chunk. From 1 s the result matches processing the whole track.",
  "Фрагментов за один проход. Обычно не ускоряет, но умножает расход видеопамяти.": "Chunks per pass. Usually no faster, but it multiplies video memory use.",
  "Половинная точность FP16": "Half precision (FP16)",
  "Быстрее и почти вдвое меньше видеопамяти. Разница в звуке ничтожна.": "Faster, with almost half the video memory. The difference in sound is negligible.",
  "Работает только на видеокарте NVIDIA.": "Works only on an NVIDIA GPU.",
  " с": " s",
  "Язык": "Language",
  "«Авто» следует языку Windows.": "Auto follows the Windows display language.",
  "Тема": "Theme",
  "«Авто» следует настройкам Windows.": "Auto follows your Windows settings.",
  "Светлая": "Light",
  "Тёмная": "Dark",
  "Проверять автоматически": "Check automatically",
  "Раз в несколько часов Rewave спрашивает у GitHub, вышла ли новая версия. О вас ничего не передаётся.": "Every few hours Rewave asks GitHub whether a new version is out. Nothing about you is sent.",
  "Все версии": "All versions",
  "Список изменений и установщики на GitHub.": "Changelogs and installers on GitHub.",
  "Релизы": "Releases",
  "Кэш студии": "Studio cache",
  "Аудио и анализ для истории. Файлы в папке экспорта не затрагиваются.": "Audio and analysis for History. Files in your export folder are not affected.",
  "Лимит кэша": "Cache limit",
  "Сверх лимита удаляются самые старые сравнения. Из фрагментов хранятся три последних.": "Above the limit the oldest comparisons are removed. The last three previews are kept.",
  "Без ограничения": "No limit",
  "События и ошибки обработки — помогут разобраться, если что-то пошло не так.": "Processing events and errors — handy if something goes wrong.",
  "Модель Kai Li и Yi Luo (Look2Hear, Tsinghua University).": "A model by Kai Li and Yi Luo (Look2Hear, Tsinghua University).",
  "Проект": "Project",
  "Автор": "Author",
  "Reimukhan · Wonder505. Пишите идеи и сообщения об ошибках.": "Reimukhan · Wonder505. Ideas and bug reports are welcome.",
  "Лицензии": "Licenses",
  "Apollo — CC BY-SA 4.0. Сторонние компоненты имеют свои условия.": "Apollo is licensed under CC BY-SA 4.0. Third-party components have their own terms.",
  "Авторы": "Credits",
  "Лицензия": "License",
  "Обработка": "Processing",
  "Параметры профиля": "Profile parameters",
  "Профиль задаёт их сам. Измените любой — и профиль станет «Свой».": "The profile sets these. Change any of them and the profile becomes Custom.",
  "Движок и модель": "Engine and model",
  "Экспорт": "Export",
  "Внешний вид": "Appearance",
  "Обновления": "Updates",
  "Обслуживание": "Maintenance",
  "Авторы и лицензии": "Credits and licenses",
  "Rewave — независимый проект и не является официальным продуктом авторов Apollo.": "Rewave is an independent project and not an official product of the Apollo authors.",

  "Добро пожаловать в Rewave": "Welcome to Rewave",
  "Восстановление звука после сжатия. Бесплатно, локально, без облака.": "Audio restoration after compression. Free, local, no cloud.",
  "Перетащите трек": "Drop in a track",
  "MP3, WAV, FLAC или M4A — прямо в окно или кнопкой «+» слева.": "MP3, WAV, FLAC or M4A — drop it into the window or use the + button on the left.",
  "Нажмите «Улучшить»": "Press Enhance",
  "Apollo вернёт детали, которые срезало сжатие. Файлы не покидают ваш компьютер.": "Apollo brings back the detail that compression cut away. Your files never leave your computer.",
  "Сравните A и B": "Compare A and B",
  "Переключайтесь между оригиналом и результатом клавишами A и B без потери позиции.": "Switch between the original and the result with A and B without losing your place.",
  "Пробел, A и B, стрелки, Ctrl+O, Ctrl+Enter. Нажмите ?, чтобы увидеть все.": "Space, A and B, arrows, Ctrl+O, Ctrl+Enter. Press ? to see them all.",
  "Пробел": "Space",
  "Воспроизвести или пауза": "Play or pause",
  "Слушать оригинал": "Listen to the original",
  "Слушать результат Rewave": "Listen to the Rewave result",
  "Перемотать на 5 секунд": "Skip 5 seconds",
  "Добавить файлы": "Add files",
  "Улучшить выбранный трек": "Enhance the selected track",
  "Сохранить результат": "Save the result",
  "Студия, очередь, история, настройки": "Studio, queue, history, settings",
  "Эта подсказка": "This help",

  "Разделы Rewave": "Rewave sections",
  "Rewave — студия": "Rewave — studio",
  "Студия · Ctrl+1": "Studio · Ctrl+1",
  "Очередь · Ctrl+2": "Queue · Ctrl+2",
  "Добавить файлы · Ctrl+O": "Add files · Ctrl+O",
  "История · Ctrl+3": "History · Ctrl+3",
  "Настройки · Ctrl+4": "Settings · Ctrl+4",
  "Поддержать автора": "Support the author",
  "Горячие клавиши · ?": "Keyboard shortcuts · ?",
  "Открыть настройки движка": "Open engine settings",
  "Верните звуку детали": "Bring back the detail",
  "Перетащите MP3, WAV, FLAC или M4A. Apollo восстановит то, что срезало сжатие, — прямо на вашем компьютере.": "Drop an MP3, WAV, FLAC or M4A. Apollo restores what compression cut away — right on your computer.",
  "Выбрать файлы": "Choose files",
  "Открыть пример": "Open example",
  "добавить файлы ·": "add files ·",
  "все сочетания": "all shortcuts",
  "Режим анализа": "Analysis mode",
  "Спектр": "Spectrum",
  "Изменения": "Changes",
  "Вид спектрограммы": "Spectrogram view",
  "Шторка": "Split",
  "До": "Before",
  "После": "After",
  "Аудиоволна и спектрограмма трека": "Track waveform and spectrogram",
  "Положение шторки спектрограммы": "Spectrogram split position",
  "−12 дБ": "−12 dB",
  "Изменение энергии по частотам": "Energy change by frequency",
  "Разница в дБ показывает, где Apollo изменил сигнал. SI-SDR измеряет точность относительно чистого эталона.": "The dB difference shows where Apollo changed the signal. SI-SDR measures accuracy against a clean reference.",
  "Участки с наибольшими изменениями": "Sections with the biggest changes",
  "Сравнение с эталоном": "Compare with a reference",
  "Выберите чистый WAV с тем же началом, длиной и числом каналов, 44,1 кГц.": "Choose a clean 44.1 kHz WAV with the same start, length and channel count.",
  "Выбрать эталон": "Choose reference",
  "Частота": "Sample rate",
  "Пик сигнала": "Peak level",
  "Ход восстановления": "Restoration progress",
  "Фрагмент": "Preview",
  "Сохранить": "Save",
  "Улучшить всё": "Enhance all",
  "Поиск по истории": "Search history",
  "Плеер": "Player",
  "Позиция воспроизведения": "Playback position",
  "Сравнение A/B": "A/B comparison",
  "Оригинал · клавиша A": "Original · key A",
  "Результат Rewave · клавиша B": "Rewave result · key B",
  "Оригинал": "Original",
  "Спектр в реальном времени": "Live spectrum",
  "Отпустите, чтобы добавить": "Release to add",
  "WAV, MP3, FLAC или M4A": "WAV, MP3, FLAC or M4A",
  "Закрыть": "Close",
  "Русский": "Русский"
} /* end */;

export let language = "ru";

export function resolveLanguage(choice) {
  if (choice === "en" || choice === "ru") return choice;
  const tag = String(navigator.languages?.[0] || navigator.language || "en").toLowerCase().split("-")[0];
  return RUSSIAN_SPEAKING.includes(tag) ? "ru" : "en";
}

export const locale = () => language === "ru" ? "ru-RU" : "en-US";

export function t(text, values) {
  const template = language === "en" ? EN[text] ?? text : text;
  return values ? template.replace(/\{(\w+)\}/g, (match, key) => key in values ? String(values[key]) : match) : template;
}

// Russian has three plural forms (1 трек, 2 трека, 5 треков), English two.
export function plural(count, forms) {
  if (language === "en") return count === 1 ? forms.en[0] : forms.en[1];
  const tens = count % 100, units = count % 10;
  if (tens > 10 && tens < 20) return forms.ru[2];
  return units === 1 ? forms.ru[0] : units > 1 && units < 5 ? forms.ru[1] : forms.ru[2];
}

export const counted = (count, forms) => `${count} ${plural(count, forms)}`;

export function fileSize(bytes) {
  const units = SIZE_UNITS[language];
  if (!bytes) return `0 ${units[0]}`;
  const power = Math.min(3, Math.floor(Math.log(bytes) / Math.log(1024)));
  return `${(bytes / 1024 ** power).toLocaleString(locale(), {maximumFractionDigits: 1})} ${units[power]}`;
}

// The page itself is written in Russian: translate its text and labels in
// place, remembering the originals so the language can change back and forth.
const originalText = new WeakMap();
const originalAttributes = new WeakMap();
const ATTRIBUTES = ["title", "aria-label", "placeholder", "alt"];

function translated(original) {
  const text = original.trim();
  if (!text) return original;
  return original.replace(text, t(text));
}

export function translatePage(root = document.body) {
  const walker = document.createTreeWalker(root, NodeFilter.SHOW_TEXT);
  for (let node = walker.nextNode(); node; node = walker.nextNode()) {
    if (!originalText.has(node)) originalText.set(node, node.nodeValue);
    const next = translated(originalText.get(node));
    if (node.nodeValue !== next) node.nodeValue = next;
  }
  for (const element of root.querySelectorAll(ATTRIBUTES.map(name => `[${name}]`).join(","))) {
    if (!originalAttributes.has(element)) {
      originalAttributes.set(element, Object.fromEntries(ATTRIBUTES.filter(name => element.hasAttribute(name))
        .map(name => [name, element.getAttribute(name)])));
    }
    for (const [name, value] of Object.entries(originalAttributes.get(element))) element.setAttribute(name, translated(value));
  }
}

export function setLanguage(choice) {
  language = resolveLanguage(choice);
  document.documentElement.lang = language;
  try {
    localStorage.setItem("rewave-language", choice);
  } catch {}
  translatePage();
}

setLanguage((() => {
  try {
    return localStorage.getItem("rewave-language") || "auto";
  } catch {
    return "auto";
  }
})());
