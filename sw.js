const CACHE_NAME = 'tutor360-cache-v5';
const ASSETS = [
  './',
  './index.html',
  './manifest.json',
  './Dic26/comunicacion_3grado.html',
  './Dic26/matematica_3grado.html',
  './Dic26/ciencia_tecnologia_3grado.html',
  './Dic26/personal_social_3grado.html',
  './Dic26/repaso_quirurgico.html'
];

self.addEventListener('install', (event) => {
  event.waitUntil(
    caches.open(CACHE_NAME).then((cache) => cache.addAll(ASSETS)).catch(() => {})
  );
  self.skipWaiting();
});

self.addEventListener('activate', (event) => {
  event.waitUntil(
    caches.keys().then((keys) =>
      Promise.all(keys.filter((k) => k !== CACHE_NAME).map((k) => caches.delete(k)))
    ).then(() => clients.claim())
  );
});

self.addEventListener('fetch', (event) => {
  event.respondWith(
    fetch(event.request).catch(() => caches.match(event.request))
  );
});
