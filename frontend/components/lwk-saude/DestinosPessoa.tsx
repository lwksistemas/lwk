"use client";

import Link from "next/link";
import { useParams } from "next/navigation";
import { useEffect, useState } from "react";
import { ArrowDown, ArrowUp, BellRing, Plus, Trash2 } from "lucide-react";
import { BotaoPrimario, Cartao } from "@/components/lwk-saude/SaudeShell";
import { AlertasAPI, mensagemErro, telefoneBonito, type ContatoAlerta, type DestinoAlerta } from "@/lib/lwk-saude-api";

type Linha = Pick<DestinoAlerta, "contato_id" | "por_whatsapp" | "por_email">;

/** Quem recebe os alertas desta pessoa, em ordem de aviso. */
export function DestinosPessoa({ pessoaId }: { pessoaId: number }) {
  const { slug } = useParams<{ slug: string }>();
  const [contatos, setContatos] = useState<ContatoAlerta[]>([]);
  const [linhas, setLinhas] = useState<Linha[] | null>(null);
  const [alterado, setAlterado] = useState(false);
  const [salvando, setSalvando] = useState(false);
  const [mensagem, setMensagem] = useState("");
  const [escolha, setEscolha] = useState("");

  useEffect(() => {
    Promise.all([AlertasAPI.contatos(), AlertasAPI.destinos(pessoaId)])
      .then(([cs, ds]) => {
        setContatos(cs);
        setLinhas(ds.map((d) => ({ contato_id: d.contato_id, por_whatsapp: d.por_whatsapp, por_email: d.por_email })));
      })
      .catch((e) => setMensagem(mensagemErro(e, "Não foi possível carregar os contatos.")));
  }, [pessoaId]);

  const porId = new Map(contatos.map((c) => [c.id, c]));
  const disponiveis = contatos.filter((c) => c.ativo && !linhas?.some((l) => l.contato_id === c.id));

  function mudar(nova: Linha[]) {
    setLinhas(nova);
    setAlterado(true);
    setMensagem("");
  }

  function adicionar() {
    const id = Number(escolha);
    const c = porId.get(id);
    if (!c || !linhas) return;
    mudar([...linhas, { contato_id: id, por_whatsapp: Boolean(c.whatsapp), por_email: Boolean(c.email) }]);
    setEscolha("");
  }

  function mover(i: number, d: number) {
    if (!linhas) return;
    const nova = [...linhas];
    const [item] = nova.splice(i, 1);
    nova.splice(i + d, 0, item);
    mudar(nova);
  }

  async function salvar() {
    if (!linhas) return;
    setSalvando(true);
    try {
      await AlertasAPI.salvarDestinos(pessoaId, linhas);
      setAlterado(false);
      setMensagem("Salvo.");
    } catch (e) {
      setMensagem(mensagemErro(e));
    } finally {
      setSalvando(false);
    }
  }

  return (
    <Cartao>
      <div className="flex flex-wrap items-center justify-between gap-2">
        <h2 className="flex items-center gap-2 font-semibold"><BellRing size={18} /> Quem recebe os alertas</h2>
        <Link href={`/loja/${slug}/lwk-saude/contatos`} className="text-sm font-medium text-[#0F766E] hover:underline">Gerenciar contatos</Link>
      </div>
      <p className="mt-1 text-xs text-gray-500">
        Avisos de FC fora do limite, SpO2 baixa e celular sem enviar dados há mais de 1 hora. Repete no máximo a cada 30 minutos.
      </p>
      {linhas === null ? (
        <p className="mt-3 text-sm text-gray-500">{mensagem || "Carregando…"}</p>
      ) : (
        <>
          <ul className="mt-3 space-y-2">
            {linhas.length === 0 ? <li className="text-sm text-amber-700">Ninguém recebe os alertas desta pessoa ainda.</li> : null}
            {linhas.map((l, i) => {
              const c = porId.get(l.contato_id);
              return (
                <li key={l.contato_id} className="flex flex-wrap items-center gap-3 rounded-xl bg-[#F3F6F8] px-3 py-2 text-sm">
                  <span className="grid h-6 w-6 place-items-center rounded-full bg-white text-xs font-bold">{i + 1}</span>
                  <span className="min-w-40 flex-1">
                    <span className="font-medium">{c?.nome ?? "Contato"}</span>
                    {c && !c.ativo ? <span className="ml-1 text-xs text-gray-500">(inativo)</span> : null}
                  </span>
                  <label className={`flex items-center gap-1 ${c?.whatsapp ? "" : "opacity-40"}`} title={c?.whatsapp ? telefoneBonito(c.whatsapp) : "Sem WhatsApp cadastrado"}>
                    <input type="checkbox" disabled={!c?.whatsapp} checked={l.por_whatsapp && Boolean(c?.whatsapp)} onChange={(e) => mudar(linhas.map((x, j) => (j === i ? { ...x, por_whatsapp: e.target.checked } : x)))} />
                    WhatsApp
                  </label>
                  <label className={`flex items-center gap-1 ${c?.email ? "" : "opacity-40"}`} title={c?.email || "Sem e-mail cadastrado"}>
                    <input type="checkbox" disabled={!c?.email} checked={l.por_email && Boolean(c?.email)} onChange={(e) => mudar(linhas.map((x, j) => (j === i ? { ...x, por_email: e.target.checked } : x)))} />
                    E-mail
                  </label>
                  <span className="flex gap-1">
                    <button type="button" disabled={i === 0} onClick={() => mover(i, -1)} aria-label="Subir" className="rounded p-1 hover:bg-white disabled:opacity-30"><ArrowUp size={14} /></button>
                    <button type="button" disabled={i === linhas.length - 1} onClick={() => mover(i, 1)} aria-label="Descer" className="rounded p-1 hover:bg-white disabled:opacity-30"><ArrowDown size={14} /></button>
                    <button type="button" onClick={() => mudar(linhas.filter((_, j) => j !== i))} aria-label="Remover" className="rounded p-1 text-red-700 hover:bg-white"><Trash2 size={14} /></button>
                  </span>
                </li>
              );
            })}
          </ul>
          <div className="mt-3 flex flex-wrap items-center gap-2">
            {disponiveis.length ? (
              <>
                <select value={escolha} onChange={(e) => setEscolha(e.target.value)} className="rounded-xl border border-[#E2E8EC] px-3 py-2 text-sm">
                  <option value="">Escolher contato…</option>
                  {disponiveis.map((c) => <option key={c.id} value={c.id}>{c.nome}</option>)}
                </select>
                <button type="button" onClick={adicionar} disabled={!escolha} className="inline-flex items-center gap-1 rounded-xl border border-[#E2E8EC] bg-white px-3 py-2 text-sm disabled:opacity-50">
                  <Plus size={14} /> Adicionar
                </button>
              </>
            ) : contatos.length === 0 ? (
              <Link href={`/loja/${slug}/lwk-saude/contatos`} className="text-sm font-medium text-[#0F766E] hover:underline">Cadastre o primeiro contato</Link>
            ) : null}
            <span className="flex-1" />
            {mensagem ? <span className="text-sm text-gray-600">{mensagem}</span> : null}
            <BotaoPrimario onClick={salvar} disabled={!alterado || salvando}>{salvando ? "Salvando…" : "Salvar"}</BotaoPrimario>
          </div>
        </>
      )}
    </Cartao>
  );
}
