import { INSTITUICOES } from "@/lib/instituicoes-financeiras";
import { CORES_CARTAO } from "@/lib/cartao-financeiro";

export type ImagemPreparada = {
  ocr: HTMLCanvasElement;
  corPredominante: string;
  instituicaoPorLogo: string;
  logoConfiavel: boolean;
};

function hex(r: number, g: number, b: number): string {
  return `#${[r, g, b].map((valor) => valor.toString(16).padStart(2, "0")).join("")}`.toUpperCase();
}

function distancia(a: string, b: string): number {
  const pa = a.replace("#", "");
  const pb = b.replace("#", "");
  const nums = [0, 2, 4].map((i) => Number.parseInt(pa.slice(i, i + 2), 16) - Number.parseInt(pb.slice(i, i + 2), 16));
  return Math.sqrt(nums.reduce((soma, valor) => soma + valor * valor, 0));
}

export function corMaisProxima(cor: string): string {
  let melhor: string = CORES_CARTAO[0];
  let menor = Number.POSITIVE_INFINITY;
  for (const candidata of [...CORES_CARTAO, ...INSTITUICOES.map((item) => item.cor)]) {
    const atual = distancia(cor, candidata);
    if (atual < menor) {
      menor = atual;
      melhor = candidata;
    }
  }
  return melhor.toUpperCase();
}

async function carregarBitmap(arquivo: Blob): Promise<ImageBitmap | HTMLImageElement> {
  if (typeof createImageBitmap === "function") {
    try {
      return await createImageBitmap(arquivo, { imageOrientation: "from-image" });
    } catch {
      /* segue com Image */
    }
  }
  return new Promise((resolve, reject) => {
    const url = URL.createObjectURL(arquivo);
    const imagem = new Image();
    imagem.onload = () => {
      URL.revokeObjectURL(url);
      resolve(imagem);
    };
    imagem.onerror = () => {
      URL.revokeObjectURL(url);
      reject(new Error("Não foi possível ler a imagem."));
    };
    imagem.src = url;
  });
}

function desenhar(origem: ImageBitmap | HTMLImageElement, maximo: number): HTMLCanvasElement {
  const larguraOrigem = "width" in origem ? origem.width : 1;
  const alturaOrigem = "height" in origem ? origem.height : 1;
  const escala = Math.min(1, maximo / Math.max(larguraOrigem, alturaOrigem));
  const canvas = document.createElement("canvas");
  canvas.width = Math.max(1, Math.round(larguraOrigem * escala));
  canvas.height = Math.max(1, Math.round(alturaOrigem * escala));
  const ctx = canvas.getContext("2d", { willReadFrequently: true });
  if (!ctx) throw new Error("Não foi possível preparar a imagem.");
  ctx.drawImage(origem, 0, 0, canvas.width, canvas.height);
  return canvas;
}

function recortarCartao(origem: HTMLCanvasElement): HTMLCanvasElement {
  const ctx = origem.getContext("2d", { willReadFrequently: true });
  if (!ctx) return origem;
  const { width, height } = origem;
  const dados = ctx.getImageData(0, 0, width, height).data;
  let minX = width;
  let minY = height;
  let maxX = 0;
  let maxY = 0;
  for (let y = 0; y < height; y += 2) {
    for (let x = 0; x < width; x += 2) {
      const i = (y * width + x) * 4;
      const claro = dados[i] + dados[i + 1] + dados[i + 2];
      if (claro < 720) {
        if (x < minX) minX = x;
        if (y < minY) minY = y;
        if (x > maxX) maxX = x;
        if (y > maxY) maxY = y;
      }
    }
  }
  const recorteLargura = maxX - minX;
  const recorteAltura = maxY - minY;
  if (recorteLargura < width * 0.35 || recorteAltura < height * 0.25) return origem;
  const canvas = document.createElement("canvas");
  canvas.width = recorteLargura;
  canvas.height = recorteAltura;
  canvas.getContext("2d")?.drawImage(origem, minX, minY, recorteLargura, recorteAltura, 0, 0, recorteLargura, recorteAltura);
  return canvas;
}

function corMedia(canvas: HTMLCanvasElement): string {
  const ctx = canvas.getContext("2d", { willReadFrequently: true });
  if (!ctx) return "#0B1F3A";
  const margemX = Math.round(canvas.width * 0.12);
  const margemY = Math.round(canvas.height * 0.12);
  const amostra = ctx.getImageData(margemX, margemY, Math.max(1, canvas.width - margemX * 2), Math.max(1, canvas.height - margemY * 2)).data;
  let r = 0;
  let g = 0;
  let b = 0;
  let n = 0;
  for (let i = 0; i < amostra.length; i += 16) {
    r += amostra[i];
    g += amostra[i + 1];
    b += amostra[i + 2];
    n += 1;
  }
  return hex(Math.round(r / n), Math.round(g / n), Math.round(b / n));
}

function cinza(dados: Uint8ClampedArray, i: number): number {
  return Math.round(dados[i] * 0.299 + dados[i + 1] * 0.587 + dados[i + 2] * 0.114);
}

function prepararOcr(origem: HTMLCanvasElement): HTMLCanvasElement {
  const canvas = document.createElement("canvas");
  canvas.width = origem.width;
  canvas.height = origem.height;
  const ctx = canvas.getContext("2d", { willReadFrequently: true });
  if (!ctx) return origem;
  ctx.drawImage(origem, 0, 0);
  const imagem = ctx.getImageData(0, 0, canvas.width, canvas.height);
  const px = imagem.data;
  const copia = new Uint8ClampedArray(px);
  let min = 255;
  let max = 0;
  for (let i = 0; i < px.length; i += 4) {
    const valor = cinza(px, i);
    if (valor < min) min = valor;
    if (valor > max) max = valor;
  }
  const faixa = Math.max(1, max - min);
  const w = canvas.width;
  for (let y = 1; y < canvas.height - 1; y += 1) {
    for (let x = 1; x < w - 1; x += 1) {
      const i = (y * w + x) * 4;
      let soma = 0;
      for (let dy = -1; dy <= 1; dy += 1) {
        for (let dx = -1; dx <= 1; dx += 1) {
          soma += cinza(copia, ((y + dy) * w + (x + dx)) * 4);
        }
      }
      const suave = Math.round(soma / 9);
      const ajustado = Math.max(0, Math.min(255, Math.round(((suave - min) / faixa) * 255)));
      px[i] = ajustado;
      px[i + 1] = ajustado;
      px[i + 2] = ajustado;
    }
  }
  ctx.putImageData(imagem, 0, 0);
  return canvas;
}

function carregarLogo(codigo: string): Promise<HTMLImageElement | null> {
  return new Promise((resolve) => {
    const imagem = new Image();
    imagem.onload = () => resolve(imagem);
    imagem.onerror = () => resolve(null);
    imagem.src = `/fe-financeiro/instituicoes/${codigo}.png`;
  });
}

function pontuarLogo(cartao: ImageData, logo: ImageData, ox: number, oy: number): number {
  let soma = 0;
  let n = 0;
  for (let y = 0; y < logo.height; y += 2) {
    for (let x = 0; x < logo.width; x += 2) {
      const li = (y * logo.width + x) * 4;
      if (logo.data[li + 3] < 80) continue;
      const cx = ox + x;
      const cy = oy + y;
      if (cx < 0 || cy < 0 || cx >= cartao.width || cy >= cartao.height) continue;
      const ci = (cy * cartao.width + cx) * 4;
      soma += Math.abs(cartao.data[ci] - logo.data[li]) + Math.abs(cartao.data[ci + 1] - logo.data[li + 1]) + Math.abs(cartao.data[ci + 2] - logo.data[li + 2]);
      n += 1;
    }
  }
  return n < 12 ? 999 : soma / n;
}

async function detectarLogo(cartao: HTMLCanvasElement): Promise<{ codigo: string; confiavel: boolean }> {
  const ctx = cartao.getContext("2d", { willReadFrequently: true });
  if (!ctx) return { codigo: "", confiavel: false };
  const amostra = document.createElement("canvas");
  amostra.width = 240;
  amostra.height = Math.max(80, Math.round(240 * cartao.height / cartao.width));
  const actx = amostra.getContext("2d", { willReadFrequently: true });
  if (!actx) return { codigo: "", confiavel: false };
  actx.drawImage(cartao, 0, 0, amostra.width, amostra.height);
  const dadosCartao = actx.getImageData(0, 0, amostra.width, amostra.height);
  let melhor = { codigo: "", pontos: 999 };
  for (const item of INSTITUICOES) {
    if (item.codigo === "outros") continue;
    const logo = await carregarLogo(item.codigo);
    if (!logo) continue;
    const lcanvas = document.createElement("canvas");
    lcanvas.width = 36;
    lcanvas.height = 36;
    const lctx = lcanvas.getContext("2d", { willReadFrequently: true });
    if (!lctx) continue;
    lctx.drawImage(logo, 0, 0, 36, 36);
    const dadosLogo = lctx.getImageData(0, 0, 36, 36);
    for (let y = 4; y < Math.min(70, amostra.height - 36); y += 10) {
      for (let x = 4; x < amostra.width - 40; x += 12) {
        const pontos = pontuarLogo(dadosCartao, dadosLogo, x, y);
        if (pontos < melhor.pontos) melhor = { codigo: item.codigo, pontos };
      }
    }
  }
  if (melhor.pontos <= 42) return { codigo: melhor.codigo, confiavel: true };
  return { codigo: "", confiavel: false };
}

export async function prepararImagemCartao(arquivo: Blob): Promise<ImagemPreparada> {
  const bitmap = await carregarBitmap(arquivo);
  const base = recortarCartao(desenhar(bitmap, 1400));
  if ("close" in bitmap) bitmap.close();
  const corPredominante = corMaisProxima(corMedia(base));
  const logo = await detectarLogo(base);
  return {
    ocr: prepararOcr(base),
    corPredominante,
    instituicaoPorLogo: logo.codigo,
    logoConfiavel: logo.confiavel,
  };
}

export function liberarCanvas(canvas: HTMLCanvasElement | null) {
  if (!canvas) return;
  const ctx = canvas.getContext("2d");
  ctx?.clearRect(0, 0, canvas.width, canvas.height);
  canvas.width = 0;
  canvas.height = 0;
}
