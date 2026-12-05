// One line icon set, drawn on a 24 px grid with round caps and joins.
const solid = 'fill="currentColor" stroke="none"';
const paths = {
  // The wave of the app icon (assets/rewave-icon-source.png), traced from it, in its cyan-blue-violet gradient.
  logo: '<defs><linearGradient id="logo-gradient" gradientUnits="userSpaceOnUse" x1="1.4" y1="0" x2="22.6" y2="0">' +
    '<stop offset="0" stop-color="#00f5f9"/><stop offset=".16" stop-color="#00eafc"/><stop offset=".29" stop-color="#00bcfc"/>' +
    '<stop offset=".41" stop-color="#0391fb"/><stop offset=".58" stop-color="#1d64fc"/><stop offset=".71" stop-color="#575dfb"/>' +
    '<stop offset=".85" stop-color="#9450fc"/><stop offset="1" stop-color="#a451fb"/></linearGradient></defs>' +
    '<path stroke="url(#logo-gradient)" d="M2 12H3.63C4.51 12 5.37 9.18 5.84 9.18C6.96 9.18 7.89 15.95 8.57 15.95C9.6 15.95 10.95 6.51 11.86 6.51C13.07 6.51 14.28 15.99 14.99 15.99C15.94 15.99 17 9.44 17.81 9.44C18.49 9.44 19.54 12 20.28 12H22"/>',
  wave: '<path d="M4 10v4M8 7v10M12 4v16M16 7v10M20 10v4"/>',
  stack: '<path d="m12 3.5 8.5 4.5-8.5 4.5L3.5 8z"/><path d="m3.5 12.5 8.5 4.5 8.5-4.5"/><path d="m3.5 16.5 8.5 4.5 8.5-4.5" opacity=".55"/>',
  plus: '<path d="M12 5v14M5 12h14"/>',
  clock: '<circle cx="12" cy="12" r="8.5"/><path d="M12 7.5V12l3 2"/>',
  settings: '<path d="M4 7.5h9M18.5 7.5H20M4 16.5h1.5M11 16.5h9"/><circle cx="15.8" cy="7.5" r="2.4"/><circle cx="8.2" cy="16.5" r="2.4"/>',
  heart: '<path d="M12 20s-7.5-4.6-7.5-10.4A4.1 4.1 0 0 1 12 7.2a4.1 4.1 0 0 1 7.5 2.4C19.5 15.4 12 20 12 20z"/>',
  "heart-fill": `<path d="M12 20s-7.5-4.6-7.5-10.4A4.1 4.1 0 0 1 12 7.2a4.1 4.1 0 0 1 7.5 2.4C19.5 15.4 12 20 12 20z" ${solid}/>`,
  keyboard: '<rect x="2.5" y="6" width="19" height="12" rx="3"/><path d="M6.5 10h.01M10 10h.01M14 10h.01M17.5 10h.01M8 14h8"/>',
  sparkle: '<path d="M11 4c.7 4.6 2.9 6.8 7.5 7.5-4.6.7-6.8 2.9-7.5 7.5-.7-4.6-2.9-6.8-7.5-7.5C8.1 10.8 10.3 8.6 11 4z"/><path d="M19 2.5v3.5M17.25 4.25h3.5"/>',
  play: `<path d="M8 5.6v12.8a1.1 1.1 0 0 0 1.7.95l10.3-6.4a1.1 1.1 0 0 0 0-1.9L9.7 4.65A1.1 1.1 0 0 0 8 5.6z" ${solid}/>`,
  pause: `<rect x="6.5" y="5" width="4" height="14" rx="1.3" ${solid}/><rect x="13.5" y="5" width="4" height="14" rx="1.3" ${solid}/>`,
  close: '<path d="M6.5 6.5l11 11M17.5 6.5l-11 11"/>',
  forward: '<path d="m9.5 6 6 6-6 6"/>',
  split: '<path d="m8 8-4 4 4 4m8-8 4 4-4 4"/>',
  download: '<path d="M12 4v11m-4.5-4.5L12 15l4.5-4.5M5 19.5h14"/>',
  folder: '<path d="M3.5 7.5A2.5 2.5 0 0 1 6 5h3.2l2 2.2H18a2.5 2.5 0 0 1 2.5 2.5v6.8A2.5 2.5 0 0 1 18 19H6a2.5 2.5 0 0 1-2.5-2.5z"/>',
  search: '<circle cx="11" cy="11" r="6.5"/><path d="m20 20-4.3-4.3"/>',
  "arrow-up": '<path d="M12 19V5.5m-6 6 6-6 6 6"/>',
  star: '<path d="m12 3.8 2.5 5.2 5.7.8-4.1 4 1 5.6L12 16.7l-5.1 2.7 1-5.6-4.1-4 5.7-.8z"/>',
  link: '<path d="M10 14a4 4 0 0 0 5.7 0l3-3a4 4 0 0 0-5.7-5.7l-1 1"/><path d="M14 10a4 4 0 0 0-5.7 0l-3 3a4 4 0 0 0 5.7 5.7l1-1"/>',
  check: '<path d="m5 12.5 4.5 4.5L19 7.5"/>',
  shield: '<path d="M12 3.2 5 6v5.6c0 4.3 2.9 7.7 7 9.2 4.1-1.5 7-4.9 7-9.2V6z"/><path d="m9 12 2.1 2.1L15.2 10"/>',
  refresh: '<path d="M19.5 11A7.5 7.5 0 0 0 6 6.6M4.5 4v4h4M4.5 13A7.5 7.5 0 0 0 18 17.4M19.5 20v-4h-4"/>',
  info: '<circle cx="12" cy="12" r="8.5"/><path d="M12 11v5M12 8h.01"/>',
  music: '<path d="M9 18V6l10.5-2v12"/><circle cx="6.5" cy="18" r="2.5"/><circle cx="17" cy="16" r="2.5"/>',
  coffee: '<path d="M4.5 9h11v4.5a5 5 0 0 1-5 5h-1a5 5 0 0 1-5-5z"/><path d="M15.5 10h1.3a2.6 2.6 0 0 1 0 5.2h-1.6M8 3.5v2.5M11 3.5v2.5"/>',
  external: '<path d="M14 4.5h5.5V10M19.5 4.5 11 13M18 14v3.5a2 2 0 0 1-2 2H6.5a2 2 0 0 1-2-2V8a2 2 0 0 1 2-2H10"/>',
  telegram: '<path d="M20.5 4.5 3.5 11.2l6 2.1 2.3 6.2 3-4.2 4.2 3z"/><path d="m9.5 13.3 7-5.3-4.7 7.3"/>',
  github: '<path d="M9 19c-4 .9-4-2-6-2.5M15 21v-3.4c0-1 .1-1.5-.5-2.1 2.7-.3 5.5-1.3 5.5-6A4.7 4.7 0 0 0 18.7 6c.1-.4.6-2-.1-3.5 0 0-1-.3-3.6 1.4a12.5 12.5 0 0 0-6 0C6.4 2.2 5.4 2.5 5.4 2.5 4.7 4 5.2 5.6 5.3 6A4.7 4.7 0 0 0 4 9.5c0 4.7 2.8 5.7 5.5 6-.5.5-.6 1-.5 2.1V21"/>',
  moon: '<path d="M19.5 14.5A7.5 7.5 0 0 1 9.5 4.5a7.5 7.5 0 1 0 10 10z"/>',
  sun: '<circle cx="12" cy="12" r="4"/><path d="M12 2.5v2M12 19.5v2M2.5 12h2M19.5 12h2M5.3 5.3l1.4 1.4M17.3 17.3l1.4 1.4M5.3 18.7l1.4-1.4M17.3 6.7l1.4-1.4"/>',
};

export function icon(name, className = "icon") {
  return `<svg class="${className}" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">${paths[name] || ""}</svg>`;
}

export function paintIcons(root = document) {
  for (const node of root.querySelectorAll("[data-icon]")) node.innerHTML = icon(node.dataset.icon);
}
