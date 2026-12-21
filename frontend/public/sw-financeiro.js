// Service worker só do LWK Financeiro. Não guarda páginas nem arquivos.
// O escopo fica em /loja/lwk/ ou /loja/lwkfinanceiro/, separado dos outros apps.

self.addEventListener("install", (event) => {
  self.skipWaiting();
});

self.addEventListener("activate", (event) => {
  event.waitUntil(self.clients.claim());
});

self.addEventListener("fetch", () => {
  return;
});
