/** Posição do menu de ações para ele caber na tela, inclusive na última linha. */

export const MENU_ACOES_LARGURA = 240;
export const MENU_ACOES_TOPO_SEGURO = 72;

export interface CaixaBotaoMenu {
  top: number;
  bottom: number;
  right: number;
}

export interface PosicaoMenuAcoes {
  top: number;
  left: number;
  flipUp: boolean;
  maxHeight: number;
}

export function calcularPosicaoMenuAcoes(
  botao: CaixaBotaoMenu,
  viewport: { width: number; height: number },
  alturaDesejada: number,
): PosicaoMenuAcoes {
  const folga = 8;
  const abaixo = Math.max(0, viewport.height - botao.bottom - folga);
  const acima = Math.max(0, botao.top - MENU_ACOES_TOPO_SEGURO - folga);
  const flipUp = abaixo < alturaDesejada && acima > abaixo;
  const disponivel = flipUp ? acima : abaixo;
  const maxHeight = Math.min(alturaDesejada, Math.max(disponivel, 1));
  let top = flipUp ? botao.top - folga : botao.bottom + folga;
  if (flipUp && top - maxHeight < MENU_ACOES_TOPO_SEGURO) {
    top = MENU_ACOES_TOPO_SEGURO + maxHeight;
  } else if (!flipUp && top + maxHeight > viewport.height - folga) {
    top = Math.max(MENU_ACOES_TOPO_SEGURO, viewport.height - folga - maxHeight);
  }
  const left = Math.min(
    Math.max(folga, botao.right - MENU_ACOES_LARGURA),
    Math.max(folga, viewport.width - MENU_ACOES_LARGURA - folga),
  );
  return { top, left, flipUp, maxHeight };
}
