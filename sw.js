const CACHE='ceh-v35';
const ASSETS=[
  './',
  './index.html',
  './styles.css?v=25',
  './app.js?v=21',
  './manifest.webmanifest',
  './data/source-questions/NEW-CEH-312-50v13-Q740.json',
  './data/source-questions/NEW-312-50V13-1112Q.json',
  './icons/icon-192.png',
  './icons/icon-512.png'
];
self.addEventListener('install',event=>event.waitUntil(caches.open(CACHE).then(cache=>cache.addAll(ASSETS)).then(()=>self.skipWaiting())));
self.addEventListener('activate',event=>event.waitUntil(caches.keys().then(keys=>Promise.all(keys.filter(key=>key!==CACHE).map(key=>caches.delete(key)))).then(()=>self.clients.claim())));
self.addEventListener('fetch',event=>{if(event.request.method!=='GET')return;event.respondWith(fetch(event.request).then(response=>{const copy=response.clone();caches.open(CACHE).then(cache=>cache.put(event.request,copy));return response}).catch(()=>caches.match(event.request).then(cached=>cached||caches.match('./index.html'))))});
