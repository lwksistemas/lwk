import { describe, expect, it } from "vitest";
import { sortTiposAgenda } from "@/lib/clinica-beleza-tipo-agenda";

describe("sortTiposAgenda", () => {
  it("ordena Consulta, Retorno, Protocolo e Pacote", () => {
    const itens = [
      { id: 4, nome: "Pacote" },
      { id: 3, nome: "Protocolo" },
      { id: 2, nome: "Retorno" },
      { id: 1, nome: "Consulta" },
      { id: 5, nome: "Avaliação" },
    ];
    expect(sortTiposAgenda(itens).map((item) => item.nome)).toEqual([
      "Consulta",
      "Retorno",
      "Protocolo",
      "Pacote",
      "Avaliação",
    ]);
  });
});
