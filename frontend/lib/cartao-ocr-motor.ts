import { lerTextoCartao, sugerirNomeCartao, type LeituraCartao } from "@/lib/cartao-ocr";
import { buscarInstituicao } from "@/lib/instituicoes-financeiras";
import { liberarCanvas, prepararImagemCartao } from "@/lib/cartao-imagem";

const BASE_OCR = "/fe-financeiro/ocr";

type TrabalhadorOcr = {
  recognize: (imagem: HTMLCanvasElement) => Promise<{ data: { text: string } }>;
  terminate: () => Promise<unknown>;
};

let trabalhador: TrabalhadorOcr | null = null;
let carga: Promise<TrabalhadorOcr> | null = null;

async function obterTrabalhador(): Promise<TrabalhadorOcr> {
  if (trabalhador) return trabalhador;
  if (!carga) {
    carga = (async () => {
      const { createWorker } = await import("tesseract.js");
      const criado = await createWorker(["por", "eng"], 1, {
        workerPath: `${BASE_OCR}/worker.min.js`,
        corePath: BASE_OCR,
        langPath: `${BASE_OCR}/lang`,
        workerBlobURL: false,
        gzip: true,
        cacheMethod: "none",
        logger: () => undefined,
        errorHandler: () => undefined,
      });
      trabalhador = criado as unknown as TrabalhadorOcr;
      return trabalhador;
    })();
  }
  return carga;
}

export async function encerrarOcrCartao() {
  const atual = trabalhador;
  trabalhador = null;
  carga = null;
  if (atual) await atual.terminate().catch(() => undefined);
}

export async function reconhecerCartaoNaImagem(arquivo: Blob, cancelado: () => boolean): Promise<LeituraCartao> {
  const preparada = await prepararImagemCartao(arquivo);
  try {
    if (cancelado()) throw new Error("cancelado");
    const motor = await obterTrabalhador();
    if (cancelado()) throw new Error("cancelado");
    const resultado = await motor.recognize(preparada.ocr);
    if (cancelado()) throw new Error("cancelado");
    let texto = resultado.data.text || "";
    resultado.data.text = "";
    let leitura = lerTextoCartao(texto, preparada.corPredominante);
    if (!leitura.titular) {
      const faixa = document.createElement("canvas");
      const origemY = Math.round(preparada.ocr.height * 0.52);
      faixa.width = preparada.ocr.width;
      faixa.height = Math.max(1, preparada.ocr.height - origemY);
      faixa.getContext("2d")?.drawImage(preparada.ocr, 0, origemY, faixa.width, faixa.height, 0, 0, faixa.width, faixa.height);
      const inferior = await motor.recognize(faixa);
      texto = `${texto}\n${inferior.data.text || ""}`;
      inferior.data.text = "";
      faixa.width = 0;
      faixa.height = 0;
      leitura = lerTextoCartao(texto, preparada.corPredominante);
    }
    texto = "";
    if (!leitura.instituicao_codigo && preparada.logoConfiavel && preparada.instituicaoPorLogo) {
      const marca = buscarInstituicao(preparada.instituicaoPorLogo);
      if (marca) {
        leitura.instituicao_codigo = marca.codigo;
        leitura.instituicao = marca.nome;
        leitura.cor = marca.cor;
        leitura.confiavel.instituicao_codigo = true;
        leitura.confiavel.cor = true;
        leitura.nome = sugerirNomeCartao(marca.codigo, leitura.bandeira, leitura.final);
        leitura.confiavel.nome = Boolean(leitura.nome);
      }
    }
    return leitura;
  } finally {
    liberarCanvas(preparada.ocr);
  }
}
