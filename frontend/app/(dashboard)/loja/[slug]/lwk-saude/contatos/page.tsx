"use client";

import { useEffect, useMemo, useState } from "react";
import { Link2, Mail, MessageCircle, Pencil, Plus, Search, Send, Trash2, X } from "lucide-react";
import { EscolherPessoa, usePessoas } from "@/components/lwk-saude/EscolherPessoa";
import { AvisoWhatsApp, BotaoPrimario, Cartao, Titulo } from "@/components/lwk-saude/SaudeShell";
import {
  AlertasAPI,
  mensagemErro,
  telefoneBonito,
  type ContatoAlerta,
  type DadosContato,
  type EnvioAlerta,
} from "@/lib/lwk-saude-api";

const ENTRADA = "w-full rounded-xl border border-[#E2E8EC] px-3 py-2 text-sm outline-none focus:border-[#0F766E]";

function FormContato({ inicial, aoSalvar, aoCancelar }: { inicial: ContatoAlerta | null; aoSalvar: (d: DadosContato) => Promise<string | null>; aoCancelar: () => void }) {
  const [nome, setNome] = useState(inicial?.nome ?? "");
  const [whatsapp, setWhatsapp] = useState(inicial ? telefoneBonito(inicial.whatsapp) : "");
  const [email, setEmail] = useState(inicial?.email ?? "");
  const [observacoes, setObservacoes] = useState(inicial?.observacoes ?? "");
  const [ativo, setAtivo] = useState(inicial?.ativo ?? true);
  const [salvando, setSalvando] = useState(false);
  const [erro, setErro] = useState("");

  async function enviar(e: React.FormEvent) {
    e.preventDefault();
    setSalvando(true);
    setErro("");
    // Lê direto dos campos: o preenchimento automático do navegador nem sempre avisa o React.
    const f = new FormData(e.currentTarget as HTMLFormElement);
    const campo = (n: string) => String(f.get(n) ?? "");
    const falha = await aoSalvar({
      nome: campo("nome"),
      whatsapp: campo("whatsapp"),
      email: campo("email"),
      observacoes: campo("observacoes"),
      ...(inicial ? { ativo } : {}),
    });
    if (falha) setErro(falha);
    setSalvando(false);
  }

  return (
    <form onSubmit={enviar}>
      <Cartao className="space-y-4">
        <div className="flex items-center justify-between">
          <h2 className="font-semibold">{inicial ? "Editar contato" : "Novo contato"}</h2>
          <button type="button" onClick={aoCancelar} aria-label="Fechar" className="rounded-lg p-1 hover:bg-gray-100">
            <X size={18} />
          </button>
        </div>
        <div className="grid grid-cols-1 gap-4 [&>*]:min-w-0 sm:grid-cols-2 xl:grid-cols-4">
          <label className="block text-sm">
            <span className="font-medium text-gray-700">Nome</span>
            <input className={`${ENTRADA} mt-1`} name="nome" value={nome} onChange={(e) => setNome(e.target.value)} maxLength={120} required />
          </label>
          <label className="block text-sm">
            <span className="font-medium text-gray-700">WhatsApp</span>
            <input className={`${ENTRADA} mt-1`} name="whatsapp" value={whatsapp} onChange={(e) => setWhatsapp(e.target.value)} placeholder="(16) 98140-2966" inputMode="tel" />
          </label>
          <label className="block text-sm">
            <span className="font-medium text-gray-700">E-mail</span>
            <input type="email" className={`${ENTRADA} mt-1`} name="email" value={email} onChange={(e) => setEmail(e.target.value)} />
          </label>
          <label className="block text-sm">
            <span className="font-medium text-gray-700">Observação</span>
            <input className={`${ENTRADA} mt-1`} name="observacoes" value={observacoes} onChange={(e) => setObservacoes(e.target.value)} maxLength={200} placeholder="Ex.: filha, vizinho" />
          </label>
        </div>
        <p className="text-xs text-gray-500">Informe pelo menos o WhatsApp ou o e-mail. O contato passa a receber os alertas desta pessoa.</p>
        {inicial ? (
          <label className="flex items-center gap-2 text-sm">
            <input type="checkbox" checked={ativo} onChange={(e) => setAtivo(e.target.checked)} /> Contato ativo
          </label>
        ) : null}
        {erro ? <p className="rounded-xl bg-red-50 p-3 text-sm text-red-700">{erro}</p> : null}
        <div className="flex justify-end gap-2">
          <button type="button" onClick={aoCancelar} className="rounded-xl px-4 py-2.5 text-sm text-gray-600 hover:bg-gray-100">Cancelar</button>
          <BotaoPrimario type="submit" disabled={salvando}>{salvando ? "Salvando…" : "Salvar"}</BotaoPrimario>
        </div>
      </Cartao>
    </form>
  );
}

function ResultadoEnvios({ envios }: { envios: EnvioAlerta[] }) {
  if (!envios.length) return <span className="text-xs text-gray-500">Nada enviado (sem canal ativo).</span>;
  return (
    <span className="flex flex-wrap gap-2">
      {envios.map((e, i) => (
        <span key={i} className={`rounded-full px-2 py-0.5 text-xs ${e.ok ? "bg-emerald-50 text-emerald-700" : "bg-red-50 text-red-700"}`} title={e.erro}>
          {e.canal === "whatsapp" ? "WhatsApp" : "E-mail"}: {e.ok ? "enviado" : e.erro || "falhou"}
        </span>
      ))}
    </span>
  );
}

export default function ContatosSaudePage() {
  const { pessoas, escolhida, escolher } = usePessoas();
  const pessoa = pessoas?.find((p) => p.id === escolhida) ?? null;
  const [contatos, setContatos] = useState<ContatoAlerta[] | null>(null);
  const [erro, setErro] = useState("");
  const [busca, setBusca] = useState("");
  const [editando, setEditando] = useState<ContatoAlerta | "novo" | null>(null);
  const [testes, setTestes] = useState<Record<number, EnvioAlerta[] | "enviando">>({});

  const carregar = () =>
    AlertasAPI.contatos()
      .then(setContatos)
      .catch((e) => setErro(mensagemErro(e, "Não foi possível carregar os contatos.")));

  useEffect(() => {
    carregar();
  }, []);

  // Cada pessoa monitorada tem os seus contatos: só aparecem os ligados à pessoa escolhida.
  const daPessoa = useMemo(() => (contatos ?? []).filter((c) => c.vinculos.some((v) => v.pessoa_id === escolhida)), [contatos, escolhida]);
  const outros = useMemo(() => (contatos ?? []).filter((c) => !c.vinculos.some((v) => v.pessoa_id === escolhida)), [contatos, escolhida]);
  const filtrados = useMemo(() => {
    const t = busca.trim().toLowerCase();
    return daPessoa.filter((c) => !t || c.nome.toLowerCase().includes(t) || c.email.includes(t) || c.whatsapp.includes(t.replace(/\D/g, "") || "§"));
  }, [daPessoa, busca]);

  /** Liga (ou desliga) o contato à pessoa escolhida, mantendo os outros destinos dela. */
  async function ligar(contatoId: number, ligado: boolean) {
    if (!escolhida) return;
    const atuais = await AlertasAPI.destinos(escolhida);
    const resto = atuais.filter((d) => d.contato_id !== contatoId).map(({ contato_id, por_whatsapp, por_email }) => ({ contato_id, por_whatsapp, por_email }));
    await AlertasAPI.salvarDestinos(escolhida, ligado ? [...resto, { contato_id: contatoId, por_whatsapp: true, por_email: true }] : resto);
  }

  async function usarExistente(c: ContatoAlerta) {
    try {
      await ligar(c.id, true);
      await carregar();
    } catch (e) {
      setErro(mensagemErro(e));
    }
  }

  async function salvar(dados: DadosContato): Promise<string | null> {
    try {
      if (editando === "novo") {
        const novo = await AlertasAPI.criarContato(dados);
        await ligar(novo.id, true);
      } else if (editando) await AlertasAPI.salvarContato(editando.id, dados);
      setEditando(null);
      await carregar();
      return null;
    } catch (e) {
      return mensagemErro(e);
    }
  }

  async function excluir(c: ContatoAlerta) {
    const outrasPessoas = c.vinculos.filter((v) => v.pessoa_id !== escolhida);
    const texto = outrasPessoas.length
      ? `Tirar ${c.nome} dos contatos de ${pessoa?.nome ?? "esta pessoa"}? Ele continua recebendo os alertas de ${outrasPessoas.map((v) => v.pessoa).join(", ")}.`
      : `Excluir ${c.nome}? Ele deixa de receber os alertas de ${pessoa?.nome ?? "esta pessoa"}.`;
    if (!window.confirm(texto)) return;
    try {
      if (outrasPessoas.length) await ligar(c.id, false);
      else await AlertasAPI.excluirContato(c.id);
      carregar();
    } catch (e) {
      setErro(mensagemErro(e));
    }
  }

  async function testar(c: ContatoAlerta, canal: "whatsapp" | "email" | "ambos") {
    setTestes((t) => ({ ...t, [c.id]: "enviando" }));
    try {
      const envios = await AlertasAPI.testarContato(c.id, canal);
      setTestes((t) => ({ ...t, [c.id]: envios }));
    } catch (e) {
      setTestes((t) => ({ ...t, [c.id]: [{ contato: c.nome, canal: "whatsapp", ok: false, erro: mensagemErro(e) }] }));
    }
  }

  return (
    <>
      <Titulo
        titulo="Contatos de alerta"
        subtitulo={`Quem recebe os alertas de ${pessoa?.nome ?? "cada pessoa"} por WhatsApp e e-mail. Eles não têm acesso ao painel.`}
        acao={
          <div className="flex flex-wrap items-center gap-2">
            {pessoas ? <EscolherPessoa pessoas={pessoas} escolhida={escolhida} aoEscolher={escolher} /> : null}
            <BotaoPrimario onClick={() => setEditando("novo")} disabled={!escolhida}>
              <Plus size={16} /> Cadastrar contato
            </BotaoPrimario>
          </div>
        }
      />
      <AvisoWhatsApp />
      {erro ? <p className="mb-4 rounded-xl bg-red-50 p-3 text-sm text-red-700">{erro}</p> : null}
      {editando ? (
        <div className="mb-4">
          <FormContato key={editando === "novo" ? "novo" : editando.id} inicial={editando === "novo" ? null : editando} aoSalvar={salvar} aoCancelar={() => setEditando(null)} />
        </div>
      ) : null}
      <Cartao>
        <label className="flex items-center gap-2 rounded-xl border border-[#E2E8EC] px-3 py-2">
          <Search size={16} className="text-gray-400" />
          <input value={busca} onChange={(e) => setBusca(e.target.value)} placeholder="Buscar por nome, telefone ou e-mail" className="w-full bg-transparent text-sm outline-none" />
        </label>
        <div className="mt-2 divide-y divide-[#E2E8EC]">
          {contatos === null && !erro ? <p className="py-3 text-sm text-gray-500">Carregando…</p> : null}
          {contatos !== null && filtrados.length === 0 ? <p className="py-3 text-sm text-gray-500">Nenhum contato para esta pessoa.</p> : null}
          {filtrados.map((c) => {
            const teste = testes[c.id];
            return (
              <div key={c.id} className="flex flex-col gap-3 py-4 lg:flex-row lg:items-start">
                <div className="min-w-0 lg:w-56">
                  <p className="font-semibold text-gray-900">
                    {c.nome} {!c.ativo ? <span className="text-xs font-normal text-gray-500">(inativo)</span> : null}
                  </p>
                  {c.observacoes ? <p className="text-xs text-gray-500">{c.observacoes}</p> : null}
                </div>
                <div className="flex flex-wrap gap-2 text-xs lg:w-64 lg:flex-col">
                  <span className={`inline-flex w-fit items-center gap-1 rounded-full px-2.5 py-1 ${c.whatsapp ? "bg-emerald-50 text-emerald-800" : "bg-gray-100 text-gray-400"}`}>
                    <MessageCircle size={14} /> {c.whatsapp ? telefoneBonito(c.whatsapp) : "Sem WhatsApp"}
                  </span>
                  <span className={`inline-flex w-fit max-w-full items-center gap-1 truncate rounded-full px-2.5 py-1 ${c.email ? "bg-sky-50 text-sky-800" : "bg-gray-100 text-gray-400"}`}>
                    <Mail size={14} /> {c.email || "Sem e-mail"}
                  </span>
                </div>
                <div className="min-w-0 flex-1 text-xs">
                  <p className="mb-1 font-medium text-gray-600">Recebe alertas de</p>
                  {c.vinculos.length ? (
                    <ul className="flex flex-wrap gap-2">
                      {c.vinculos.map((v) => (
                        <li key={v.pessoa_id} className="inline-flex items-center gap-2 rounded-xl bg-[#F3F6F8] px-2.5 py-1">
                          <b>{v.pessoa}</b>
                          <span className={v.whatsapp ? "text-emerald-700" : "text-gray-300"} title="WhatsApp"><MessageCircle size={13} /></span>
                          <span className={v.email ? "text-sky-700" : "text-gray-300"} title="E-mail"><Mail size={13} /></span>
                          <span className="text-gray-400">{v.ordem}º</span>
                        </li>
                      ))}
                    </ul>
                  ) : (
                    <span className="text-amber-700">Ainda não ligado a nenhuma pessoa (escolha na página da pessoa).</span>
                  )}
                  {teste && teste !== "enviando" ? <div className="mt-2"><ResultadoEnvios envios={teste} /></div> : null}
                </div>
                <div className="flex gap-2 lg:justify-end">
                  {/* Testar um canal de cada vez ou os dois (a mensagem diz que não há emergência). */}
                  <label className="relative inline-flex min-h-[44px] items-center gap-1 rounded-xl border border-[#E2E8EC] px-3 text-sm has-[:disabled]:opacity-50">
                    <Send size={14} aria-hidden />
                    <span>{teste === "enviando" ? "Enviando…" : "Testar"}</span>
                    <select
                      aria-label={`Testar envio para ${c.nome}`}
                      value=""
                      disabled={teste === "enviando" || !c.ativo}
                      onChange={(e) => {
                        const canal = e.target.value as "whatsapp" | "email" | "ambos";
                        if (canal) testar(c, canal);
                      }}
                      className="absolute inset-0 cursor-pointer opacity-0"
                    >
                      <option value="">Testar…</option>
                      {c.whatsapp ? <option value="whatsapp">Só WhatsApp</option> : null}
                      {c.email ? <option value="email">Só e-mail</option> : null}
                      {c.whatsapp && c.email ? <option value="ambos">WhatsApp e e-mail</option> : null}
                    </select>
                  </label>
                  <button type="button" onClick={() => setEditando(c)} aria-label="Editar" className="grid h-11 w-11 place-items-center rounded-xl border border-[#E2E8EC]"><Pencil size={16} /></button>
                  <button type="button" onClick={() => excluir(c)} aria-label="Excluir" className="grid h-11 w-11 place-items-center rounded-xl border border-[#E2E8EC] text-red-700"><Trash2 size={16} /></button>
                </div>
              </div>
            );
          })}
        </div>
      </Cartao>
      {outros.length && escolhida ? (
        <Cartao className="mt-4">
          <p className="text-sm font-semibold text-gray-700">Contatos de outras pessoas</p>
          <p className="mb-2 text-xs text-gray-500">Já cadastrados. Toque para também receberem os alertas de {pessoa?.nome ?? "esta pessoa"}.</p>
          <div className="flex flex-wrap gap-2">
            {outros.map((c) => (
              <button key={c.id} type="button" onClick={() => usarExistente(c)} className="inline-flex min-h-[44px] items-center gap-2 rounded-xl border border-[#E2E8EC] px-3 text-sm hover:border-[#0F766E]">
                <Link2 size={14} className="text-[#0F766E]" /> {c.nome}
              </button>
            ))}
          </div>
        </Cartao>
      ) : null}
    </>
  );
}
