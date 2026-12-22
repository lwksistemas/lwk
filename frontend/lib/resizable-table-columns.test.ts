import { describe, expect, it } from "vitest";
import {
  applyIntendedColumnWidths,
  splitPairWidths,
} from "@/lib/resizable-table-columns";

function tableWithParent(parentWidth: number): {
  table: HTMLTableElement;
  cols: HTMLElement[];
} {
  const cols = [0, 1, 2].map(() => ({ style: { width: "" } }));
  const table = {
    parentElement: { clientWidth: parentWidth },
    style: { tableLayout: "", minWidth: "", maxWidth: "", width: "" },
    dataset: {} as Record<string, string>,
  };
  return {
    table: table as unknown as HTMLTableElement,
    cols: cols as unknown as HTMLElement[],
  };
}

describe("applyIntendedColumnWidths", () => {
  it("preenche o container rateando o espaço em todas as colunas", () => {
    const { table, cols } = tableWithParent(800);
    applyIntendedColumnWidths(table, cols, [200, 100, 80]);
    expect(table.style.width).toBe("100%");
    const w0 = Number.parseFloat(cols[0].style.width);
    const w1 = Number.parseFloat(cols[1].style.width);
    const w2 = Number.parseFloat(cols[2].style.width);
    expect(w0 + w1 + w2).toBeCloseTo(800, 0);
    expect(w0).toBeGreaterThan(w1);
    expect(w1).toBeGreaterThan(w2);
    expect(w0).toBeLessThan(500);
  });

  it("no celular não espreme as colunas para caber na tela", () => {
    const { table, cols } = tableWithParent(360);
    applyIntendedColumnWidths(table, cols, [220, 180, 140]);
    expect(table.style.width).toBe("max-content");
    expect(table.style.tableLayout).toBe("auto");
    expect(cols[0].style.width).toBe("");
  });

  it("quando a tabela pede o conteúdo inteiro, mantém a largura e deixa a lista rolar", () => {
    const { table, cols } = tableWithParent(800);
    table.dataset.colAjuste = "conteudo";
    applyIntendedColumnWidths(table, cols, [400, 300, 280]);
    expect(table.style.width).toBe("980px");
    expect(table.style.minWidth).toBe("980px");
    expect(cols[0].style.width).toBe("400px");
    expect(cols[1].style.width).toBe("300px");
    expect(cols[2].style.width).toBe("280px");
  });
});

describe("splitPairWidths", () => {
  it("ao arrastar a borda, a esquerda encolhe e a direita cresce", () => {
    const next = splitPairWidths([400, 120, 80], 0, -100);
    expect(next[0]).toBe(300);
    expect(next[1]).toBe(220);
    expect(next[2]).toBe(80);
  });

  it("não deixa coluna abaixo do mínimo", () => {
    const next = splitPairWidths([80, 200], 0, -50);
    expect(next[0]).toBe(72);
    expect(next[1]).toBe(208);
  });

  it("respeita o mínimo informado para a coluna de valor", () => {
    const next = splitPairWidths([180, 200], 0, -50, [168, 72]);
    expect(next[0]).toBe(168);
    expect(next[1]).toBe(212);
  });
});
