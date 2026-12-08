const CHAVE = "lwk.equipamento.rascunho";

export interface RascunhoEquipamento {
  modo: "novo" | "editar";
  atualId: number | null;
  form: Record<string, unknown>;
  exigeAnvisa: boolean;
  categoriasIds: number[];
  procedimentosIds: number[];
  modoVinculo: "categoria" | "individual";
  fotoDataUrl: string;
  fotoNome: string;
  anexos: { nome: string; tipo: string; dataUrl: string; locacao: boolean }[];
}

export async function guardarRascunho(dados: RascunhoEquipamento) {
  sessionStorage.setItem(CHAVE, JSON.stringify(dados));
}

export function lerRascunho(): RascunhoEquipamento | null {
  const texto = sessionStorage.getItem(CHAVE);
  if (!texto) return null;
  try {
    return JSON.parse(texto) as RascunhoEquipamento;
  } catch {
    return null;
  }
}

export function limparRascunho() {
  sessionStorage.removeItem(CHAVE);
}

export function arquivoDeDataUrl(dataUrl: string, nome: string): File | null {
  const partes = dataUrl.split(",");
  if (partes.length < 2) return null;
  const mime = /:(.*?);/.exec(partes[0])?.[1] || "application/octet-stream";
  const binario = atob(partes[1]);
  const bytes = new Uint8Array(binario.length);
  for (let indice = 0; indice < binario.length; indice += 1) bytes[indice] = binario.charCodeAt(indice);
  return new File([bytes], nome, { type: mime });
}

export function arquivoParaDataUrl(arquivo: File): Promise<string> {
  return new Promise((resolve, reject) => {
    const leitor = new FileReader();
    leitor.onload = () => resolve(String(leitor.result || ""));
    leitor.onerror = () => reject(leitor.error);
    leitor.readAsDataURL(arquivo);
  });
}
