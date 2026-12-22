export interface InstituicaoFinanceira {
  codigo: string;
  nome: string;
  cor: string;
  texto: string;
  sigla: string;
}

export const INSTITUICOES: InstituicaoFinanceira[] = [
  { codigo: "bb", nome: "Banco do Brasil", cor: "#FEDF00", texto: "#003882", sigla: "BB" },
  { codigo: "caixa", nome: "Caixa Econômica Federal", cor: "#0070AF", texto: "#FFFFFF", sigla: "CX" },
  { codigo: "itau", nome: "Itaú", cor: "#EC7000", texto: "#FFFFFF", sigla: "IT" },
  { codigo: "bradesco", nome: "Bradesco", cor: "#CC092F", texto: "#FFFFFF", sigla: "BR" },
  { codigo: "santander", nome: "Santander", cor: "#EC0000", texto: "#FFFFFF", sigla: "SA" },
  { codigo: "nubank", nome: "Nubank", cor: "#820AD1", texto: "#FFFFFF", sigla: "NU" },
  { codigo: "inter", nome: "Inter", cor: "#FF7A00", texto: "#FFFFFF", sigla: "IN" },
  { codigo: "sicredi", nome: "Sicredi", cor: "#3FA110", texto: "#FFFFFF", sigla: "SI" },
  { codigo: "sicoob", nome: "Sicoob", cor: "#003641", texto: "#FFFFFF", sigla: "SC" },
  { codigo: "c6", nome: "C6 Bank", cor: "#242424", texto: "#FFFFFF", sigla: "C6" },
  { codigo: "btg", nome: "BTG Pactual", cor: "#001E4D", texto: "#FFFFFF", sigla: "BT" },
  { codigo: "xp", nome: "XP Investimentos", cor: "#111111", texto: "#FFC709", sigla: "XP" },
  { codigo: "mercadopago", nome: "Mercado Pago", cor: "#009EE3", texto: "#FFFFFF", sigla: "MP" },
  { codigo: "picpay", nome: "PicPay", cor: "#11C76F", texto: "#FFFFFF", sigla: "PP" },
  { codigo: "outros", nome: "Outros", cor: "#64748B", texto: "#FFFFFF", sigla: "••" },
];

export const CODIGOS_COM_LOGO = new Set(["bb", "caixa", "itau", "bradesco", "santander", "nubank", "inter", "sicoob", "c6", "btg", "mercadopago", "picpay"]);

export function buscarInstituicao(codigo: string): InstituicaoFinanceira | undefined {
  return INSTITUICOES.find((item) => item.codigo === codigo);
}

export function filtrarInstituicoes(termo: string): InstituicaoFinanceira[] {
  const consulta = termo.normalize("NFD").replace(/[\u0300-\u036f]/g, "").toLowerCase().trim();
  if (!consulta) return INSTITUICOES;
  return INSTITUICOES.filter((item) => {
    const nome = item.nome.normalize("NFD").replace(/[\u0300-\u036f]/g, "").toLowerCase();
    return nome.includes(consulta) || item.sigla.toLowerCase().includes(consulta);
  });
}
