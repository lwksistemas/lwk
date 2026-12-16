"use client";

import type { DestinoAlerta, NivelBateria } from "@/lib/lwk-saude-api";

export const ROTULO_NIVEL: Record<NivelBateria["nome"], { titulo: string; dica: string }> = {
  preventivo: { titulo: "Aviso preventivo", dica: "Recomenda programar o carregamento." },
  baixa: { titulo: "Bateria baixa", dica: "Recomenda carregar assim que possível." },
  critica: { titulo: "Bateria crítica", dica: "Carregar agora: o monitoramento pode parar." },
  desligamento: { titulo: "Risco de desligamento", dica: "O aparelho pode desligar a qualquer momento." },
};

const ENTRADA = "w-20 rounded-xl border border-[#E2E8EC] px-2 py-2 text-sm outline-none focus:border-[#0F766E]";

function Chip({ ativo, desabilitado, aoClicar, children }: { ativo: boolean; desabilitado?: boolean; aoClicar: () => void; children: React.ReactNode }) {
  return (
    <button
      type="button"
      onClick={aoClicar}
      disabled={desabilitado}
      aria-pressed={ativo}
      className={`min-h-[36px] rounded-full px-3 text-xs font-semibold disabled:opacity-40 ${ativo ? "bg-[#CCFBF1] text-[#0F766E]" : "bg-gray-100 text-gray-400"}`}
    >
      {children}
    </button>
  );
}

/** Níveis de aviso de bateria da pessoa (relógio e celular). Cartões no celular, linhas no computador. */
export function NiveisBateria({ valor, aoMudar, contatos }: { valor: NivelBateria[]; aoMudar: (v: NivelBateria[]) => void; contatos: DestinoAlerta[] }) {
  function mudar(nome: NivelBateria["nome"], parte: Partial<NivelBateria>) {
    aoMudar(valor.map((n) => (n.nome === nome ? { ...n, ...parte } : n)));
  }
  function alternarCanal(n: NivelBateria, canal: "whatsapp" | "email") {
    const canais = n.canais.includes(canal) ? n.canais.filter((c) => c !== canal) : [...n.canais, canal];
    mudar(n.nome, { canais });
  }
  function alternarContato(n: NivelBateria, id: number) {
    const atuais = n.contato_ids ?? contatos.map((c) => c.contato_id);
    const novos = atuais.includes(id) ? atuais.filter((x) => x !== id) : [...atuais, id];
    mudar(n.nome, { contato_ids: novos.length === contatos.length ? null : novos });
  }

  return (
    <div className="space-y-2">
      <div>
        <p className="text-sm font-medium text-gray-700">Avisos de bateria (relógio e celular)</p>
        <p className="text-xs text-gray-500">
          Um aviso por nível. Se a bateria cair direto para um nível mais grave, sai só o mais grave. Considerada recuperada 5% acima do maior nível que avisa os
          contatos. Conectar o carregador não conta como recuperada.
        </p>
      </div>
      <div className="hidden grid-cols-[1.3fr_0.6fr_0.8fr_1fr_1.3fr] gap-3 px-1 text-xs font-semibold text-gray-500 md:grid">
        <span>Nível</span>
        <span>Bateria</span>
        <span>Avisar contatos</span>
        <span>Canais</span>
        <span>Quem recebe</span>
      </div>
      {valor.map((n) => {
        const rot = ROTULO_NIVEL[n.nome];
        const ids = n.contato_ids ?? contatos.map((c) => c.contato_id);
        return (
          <div key={n.nome} className="grid grid-cols-1 gap-2 rounded-xl border border-[#E2E8EC] p-3 [&>*]:min-w-0 md:grid-cols-[1.3fr_0.6fr_0.8fr_1fr_1.3fr] md:items-center md:gap-3">
            <div>
              <p className="text-sm font-semibold text-gray-900">{rot.titulo}</p>
              <p className="text-xs text-gray-500">{n.contatos ? rot.dica : "Só na tela do relógio e do celular da pessoa."}</p>
            </div>
            <label className="flex items-center gap-1 text-sm">
              <span className="text-xs text-gray-500 md:hidden">Bateria</span>
              <input
                type="number"
                min={1}
                max={60}
                className={ENTRADA}
                value={n.pct}
                onChange={(e) => mudar(n.nome, { pct: Number(e.target.value) })}
                aria-label={`${rot.titulo}: percentual`}
              />
              <span className="text-gray-600">%</span>
            </label>
            <label className="flex items-center gap-2 text-sm">
              <input type="checkbox" checked={n.contatos} onChange={(e) => mudar(n.nome, { contatos: e.target.checked })} />
              <span className="md:hidden">Avisar contatos</span>
              <span className="hidden md:inline">{n.contatos ? "Sim" : "Não"}</span>
            </label>
            <div className="flex flex-wrap gap-1.5">
              <Chip ativo={n.contatos && n.canais.includes("whatsapp")} desabilitado={!n.contatos} aoClicar={() => alternarCanal(n, "whatsapp")}>WhatsApp</Chip>
              <Chip ativo={n.contatos && n.canais.includes("email")} desabilitado={!n.contatos} aoClicar={() => alternarCanal(n, "email")}>E-mail</Chip>
            </div>
            <details className={`text-sm ${n.contatos ? "" : "pointer-events-none opacity-40"}`}>
              <summary className="cursor-pointer rounded-xl border border-[#E2E8EC] px-3 py-2 text-gray-700">
                {!contatos.length ? "Todos os contatos" : n.contato_ids == null ? "Todos os contatos" : `${ids.length} de ${contatos.length} contato(s)`}
              </summary>
              {contatos.length ? (
                <div className="mt-2 space-y-1 rounded-xl border border-[#E2E8EC] p-2">
                  {contatos.map((c) => (
                    <label key={c.contato_id} className="flex items-center gap-2 text-sm">
                      <input type="checkbox" checked={ids.includes(c.contato_id)} onChange={() => alternarContato(n, c.contato_id)} />
                      {c.nome}
                    </label>
                  ))}
                </div>
              ) : (
                <p className="mt-1 text-xs text-gray-500">Os contatos aparecem aqui depois de vinculados à pessoa.</p>
              )}
            </details>
          </div>
        );
      })}
      <p className="text-xs text-gray-500">Os canais respeitam o que cada contato já aceita receber (WhatsApp e/ou e-mail).</p>
    </div>
  );
}
