import { createRequire } from "node:module";
import { mkdirSync } from "node:fs";
import { dirname, join } from "node:path";
import { fileURLToPath } from "node:url";

const require = createRequire("/home/felix/Documentos/lwksistemas/frontend/package.json");
const playwright = require("playwright");
const chromium = playwright.chromium || playwright.default?.chromium;
const pasta = dirname(fileURLToPath(import.meta.url));
mkdirSync(join(pasta, "cartoes-4i"), { recursive: true });

const cartoes = [
  { arquivo: "itau-mastercard.png", fundo: "#EC7000", texto: "#FFFFFF", instituicao: "ITAU", bandeira: "MASTERCARD", titular: "LUIZ FICTICIO", final: "4582", logo: "itau" },
  { arquivo: "nubank-mastercard.png", fundo: "#820AD1", texto: "#FFFFFF", instituicao: "NUBANK", bandeira: "MASTERCARD", titular: "MARINA FICTICIA", final: "7890", logo: "nubank" },
  { arquivo: "caixa-visa.png", fundo: "#0070AF", texto: "#FFFFFF", instituicao: "CAIXA", bandeira: "VISA", titular: "PAULO FICTICIO", final: "1234", logo: "caixa" },
  { arquivo: "santander-visa.png", fundo: "#EC0000", texto: "#FFFFFF", instituicao: "SANTANDER", bandeira: "VISA", titular: "ANA FICTICIA", final: "5678", logo: "santander" },
  { arquivo: "parcial.png", fundo: "#0B1F3A", texto: "#FFFFFF", instituicao: "", bandeira: "", titular: "", final: "2468", logo: "" },
  { arquivo: "vazio.png", fundo: "#334155", texto: "#334155", instituicao: "", bandeira: "", titular: "", final: "", logo: "" },
  { arquivo: "escuro.png", fundo: "#3A2208", texto: "#6B4A22", instituicao: "ITAU", bandeira: "MASTERCARD", titular: "LUIZ FICTICIO", final: "4582", logo: "itau" },
  { arquivo: "desfocado.png", fundo: "#EC7000", texto: "#FFFFFF", instituicao: "ITAU", bandeira: "MASTERCARD", titular: "LUIZ FICTICIO", final: "4582", logo: "itau", blur: 4 },
];

function html(cartao) {
  const logo = cartao.logo ? `<img src="http://localhost:3016/fe-financeiro/instituicoes/${cartao.logo}.png" width="72" height="72" />` : "";
  return `<!doctype html><html><body style="margin:0;background:#d6d3d1;display:flex;align-items:center;justify-content:center;height:100vh">
    <div style="width:640px;height:400px;border-radius:28px;background:${cartao.fundo};color:${cartao.texto};padding:36px;box-sizing:border-box;font-family:Arial,sans-serif;filter:blur(${cartao.blur || 0}px)">
      <div style="display:flex;justify-content:space-between;align-items:center">${logo}<div style="font-size:42px;font-weight:800">${cartao.instituicao}</div></div>
      <div style="margin-top:70px;font-size:40px;letter-spacing:8px">${cartao.final ? `•••• ${cartao.final}` : ""}</div>
      <div style="margin-top:48px;display:flex;justify-content:space-between;font-size:28px;font-weight:700"><span>${cartao.titular}</span><span>${cartao.bandeira}</span></div>
    </div>
  </body></html>`;
}

const browser = await chromium.launch();
const page = await browser.newPage({ viewport: { width: 800, height: 520 } });
for (const cartao of cartoes) {
  await page.setContent(html(cartao), { waitUntil: "domcontentloaded" });
  await page.locator("div").first().screenshot({ path: join(pasta, "cartoes-4i", cartao.arquivo) });
}
await browser.close();
console.log("ok", cartoes.length);
