import { describe, expect, it } from "vitest";
import { comprovanteAceito, ladoReduzido, mensagemFalhaLeitura, tipoComprovante } from "./lancamento-inteligente";

describe("comprovante inteligente", () => {
  it("aceita foto do celular e recusa arquivo acima de 5 MB", () => {
    expect(tipoComprovante({ type: "image/jpg", name: "cupom.jpg" })).toBe("image/jpeg");
    expect(comprovanteAceito({ type: "image/jpeg", name: "cupom.jpg", size: 3_200_000 })).toBe(true);
    expect(comprovanteAceito({ type: "image/heic", name: "cupom.heic", size: 2_800_000 })).toBe(true);
    expect(comprovanteAceito({ type: "application/pdf", name: "nota.pdf", size: 5_000_001 })).toBe(false);
    expect(comprovanteAceito({ type: "text/plain", name: "nota.txt", size: 1200 })).toBe(false);
  });

  it("reduz o lado maior da foto para a leitura", () => {
    expect(ladoReduzido(4032, 3024)).toEqual({ largura: 1920, altura: 1440, reduzido: true });
    expect(ladoReduzido(1280, 960)).toEqual({ largura: 1280, altura: 960, reduzido: false });
  });

  it("explica quando o envio passou do limite do servidor", () => {
    expect(mensagemFalhaLeitura({ response: { status: 400, data: { detail: "O comprovante precisa ter até 5 MB." } } }, "reserva")).toBe("O comprovante precisa ter até 5 MB.");
    expect(mensagemFalhaLeitura({ response: { status: 400, data: "Request body exceeded settings.DATA_UPLOAD_MAX_MEMORY_SIZE." } }, "reserva")).toContain("grande demais");
    expect(mensagemFalhaLeitura({ response: { status: 500, data: {} } }, "Não foi possível ler o comprovante.")).toBe("Não foi possível ler o comprovante.");
  });
});
