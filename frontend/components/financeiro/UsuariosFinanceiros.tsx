"use client";

import { useEffect, useMemo, useState } from "react";
import { Search } from "lucide-react";
import apiClient from "@/lib/api-client";
import { JanelaFinanceira } from "./JanelaFinanceira";
import { ItemMenu, MenuFlutuante } from "./MenuFlutuante";
import { SeletorLista } from "./SeletorLista";

type Permissao = { id: string; rotulo: string; grupo?: string; grupo_rotulo?: string };
type Usuario = {
  id: number;
  nome: string;
  email: string;
  celular: string;
  perfil: string;
  perfil_rotulo: string;
  ativo: boolean;
  situacao: string;
  ultimo_acesso: string;
  sessao_ativa: boolean;
  proprietario: boolean;
  permissoes: Record<string, boolean>;
};
type Resposta = {
  indicadores: { total: number; ativos: number; inativos: number; conectados: number };
  usuarios: Usuario[];
  perfis: { id: string; rotulo: string; permissoes?: Record<string, boolean> }[];
  permissoes: Permissao[];
  grupos_permissoes?: { id: string; rotulo: string }[];
  conectados_criterio?: string;
};

const VAZIO = { nome: "", email: "", celular: "", perfil: "operador", ativo: true, permissoes: {} as Record<string, boolean> };

function quando(iso: string): string {
  if (!iso) return "—";
  const data = new Date(iso);
  if (Number.isNaN(data.getTime())) return "—";
  return data.toLocaleString("pt-BR", { dateStyle: "short", timeStyle: "short" });
}

export function UsuariosFinanceiros() {
  const [dados, setDados] = useState<Resposta | null>(null);
  const [erro, setErro] = useState("");
  const [aviso, setAviso] = useState("");
  const [busca, setBusca] = useState("");
  const [filtros, setFiltros] = useState(false);
  const [perfil, setPerfil] = useState("todos");
  const [situacao, setSituacao] = useState("todos");
  const [formulario, setFormulario] = useState<typeof VAZIO | null>(null);
  const [editando, setEditando] = useState<number | null>(null);
  const [menu, setMenu] = useState<number | null>(null);

  function carregar() {
    return apiClient.get<Resposta>("/financeiro/usuarios/").then((resposta) => setDados(resposta.data));
  }

  useEffect(() => {
    carregar().catch(() => setErro("Não foi possível carregar os usuários."));
  }, []);

  const lista = useMemo(() => {
    const texto = busca.trim().toLowerCase();
    return (dados?.usuarios || []).filter((usuario) => {
      if (perfil !== "todos" && usuario.perfil !== perfil) return false;
      if (situacao === "ativos" && !usuario.ativo) return false;
      if (situacao === "inativos" && usuario.ativo) return false;
      if (situacao === "conectados" && !usuario.sessao_ativa) return false;
      if (!texto) return true;
      return `${usuario.nome} ${usuario.email}`.toLowerCase().includes(texto);
    });
  }, [busca, dados, perfil, situacao]);

  function permissoesDoPerfil(perfilEscolhido: string, atuais: Record<string, boolean> = {}) {
    if (perfilEscolhido === "personalizado") return { ...atuais };
    const perfil = dados?.perfis.find((item) => item.id === perfilEscolhido);
    const base: Record<string, boolean> = {};
    dados?.permissoes.forEach((item) => { base[item.id] = Boolean(perfil?.permissoes?.[item.id]); });
    return base;
  }

  function abrirNovo() {
    setEditando(null);
    setFormulario({ ...VAZIO, permissoes: permissoesDoPerfil("operador") });
    setErro("");
  }

  function abrirEdicao(usuario: Usuario) {
    setEditando(usuario.id);
    setFormulario({
      nome: usuario.nome,
      email: usuario.email,
      celular: usuario.celular,
      perfil: usuario.perfil === "proprietario" ? "administrador" : usuario.perfil,
      ativo: usuario.ativo,
      permissoes: usuario.perfil === "personalizado" ? { ...usuario.permissoes } : permissoesDoPerfil(usuario.perfil, usuario.permissoes),
    });
  }

  async function salvar() {
    if (!formulario) return;
    setErro("");
    const corpo = {
      nome: formulario.nome,
      celular: formulario.celular,
      perfil: formulario.perfil,
      ativo: formulario.ativo,
      permissoes: formulario.permissoes,
      ...(editando ? {} : { email: formulario.email }),
    };
    try {
      if (editando) await apiClient.patch(`/financeiro/usuarios/${editando}/`, corpo);
      else await apiClient.post("/financeiro/usuarios/", corpo);
      setFormulario(null);
      setAviso(editando ? "Usuário atualizado." : "Usuário criado. A senha provisória foi enviada ao e-mail, quando o acesso é novo.");
      await carregar();
    } catch (falha: unknown) {
      const detalhe = (falha as { response?: { data?: { detail?: string; email?: string; nome?: string } } }).response?.data;
      setErro(detalhe?.detail || detalhe?.email || detalhe?.nome || "Não foi possível salvar o usuário.");
    }
  }

  async function situacaoDe(usuario: Usuario, ativo: boolean) {
    await apiClient.post(`/financeiro/usuarios/${usuario.id}/situacao/`, { ativo });
    setAviso(ativo ? "Usuário reativado." : "Usuário inativado e sessões encerradas.");
    await carregar();
  }

  function acoes(usuario: Usuario) {
    if (usuario.proprietario) return null;
    return (
      <MenuFlutuante aberto={menu === usuario.id} onAbrir={() => setMenu(usuario.id)} onFechar={() => setMenu(null)} rotulo={`Ações de ${usuario.nome}`}>
        <ItemMenu onClick={() => { setMenu(null); abrirEdicao(usuario); }}>Editar</ItemMenu>
        <ItemMenu onClick={() => { setMenu(null); void apiClient.post(`/financeiro/usuarios/${usuario.id}/senha/`).then(() => setAviso("Senha provisória enviada.")).catch(() => setErro("Não foi possível enviar a senha.")); }}>Redefinir senha</ItemMenu>
        <ItemMenu onClick={() => { setMenu(null); void apiClient.post(`/financeiro/usuarios/${usuario.id}/sessoes/encerrar/`).then(() => carregar()); }}>Encerrar sessões</ItemMenu>
        <ItemMenu onClick={() => { setMenu(null); void situacaoDe(usuario, !usuario.ativo); }}>{usuario.ativo ? "Inativar" : "Reativar"}</ItemMenu>
      </MenuFlutuante>
    );
  }

  function selos(usuario: Usuario) {
    return (
      <>
        <span className={`rounded-full px-2 py-0.5 text-xs font-semibold ${usuario.ativo ? "bg-emerald-50 text-emerald-800" : "bg-slate-100 text-slate-600"}`}>{usuario.situacao}</span>
        {usuario.sessao_ativa ? <span className="rounded-full bg-sky-50 px-2 py-0.5 text-xs font-semibold text-sky-800">Sessão ativa</span> : null}
      </>
    );
  }

  const indicadores = dados?.indicadores;
  const vazio = perfil !== "todos" || situacao !== "todos" || busca.trim()
    ? "Nenhum usuário encontrado com esse filtro."
    : "Nenhum usuário além do proprietário.";

  return (
    <section className="space-y-4">
      <div className="flex flex-wrap items-end justify-between gap-3">
        <div>
          <h1 className="text-xl font-bold">Usuários e permissões</h1>
          <p className="text-sm text-slate-500">Cada pessoa entra com o próprio acesso, na mesma loja.</p>
        </div>
        <button type="button" disabled={!dados} className="rounded-xl bg-emerald-600 px-4 py-2 text-sm font-semibold text-white disabled:opacity-60" onClick={abrirNovo}>Novo usuário</button>
      </div>
      {aviso && <p className="rounded-xl bg-emerald-50 px-3 py-2 text-sm text-emerald-900">{aviso}</p>}
      {erro && !formulario && <p className="rounded-xl bg-rose-50 px-3 py-2 text-sm text-rose-800">{erro}</p>}
      <div className="grid grid-cols-2 gap-2 lg:grid-cols-4">
        {[
          ["Total", indicadores?.total ?? 0, "todos", "todos"],
          ["Ativos", indicadores?.ativos ?? 0, "todos", "ativos"],
          ["Inativos", indicadores?.inativos ?? 0, "todos", "inativos"],
          ["Conectados", indicadores?.conectados ?? 0, "todos", "conectados"],
        ].map(([rotulo, valor, perfilItem, situacaoItem]) => (
          <button key={String(rotulo)} type="button" onClick={() => { setPerfil(String(perfilItem)); setSituacao(String(situacaoItem)); }} className="rounded-2xl border border-slate-200 bg-white px-3 py-2 text-left">
            <p className="text-xs text-slate-500">{rotulo}</p>
            <p className="text-lg font-bold">{valor}</p>
          </button>
        ))}
      </div>
      <p className="text-xs text-slate-500">{dados?.conectados_criterio || "Conectados conta sessões válidas com atividade nos últimos 60 minutos. Não indica presença em tempo real."}</p>
      <div className="flex flex-wrap gap-2">
        <label className="relative min-w-[16rem] flex-1">
          <Search className="absolute left-3 top-2.5 h-4 w-4 text-slate-400" />
          <input value={busca} onChange={(evento) => setBusca(evento.target.value)} placeholder="Buscar nome ou e-mail" className="w-full rounded-xl border border-slate-300 py-2 pl-9 pr-3 text-sm" />
        </label>
        <button type="button" className="rounded-xl border border-slate-300 px-4 py-2 text-sm" onClick={() => setFiltros((valor) => !valor)}>Filtros</button>
        {(perfil !== "todos" || situacao !== "todos" || busca) && (
          <button type="button" className="rounded-xl px-3 py-2 text-sm text-slate-600" onClick={() => { setBusca(""); setPerfil("todos"); setSituacao("todos"); }}>Limpar filtros</button>
        )}
      </div>
      {filtros && (
        <div className="grid gap-3 rounded-2xl border border-slate-200 bg-white p-3 sm:grid-cols-2">
          <label className="text-sm">Perfil
            <select value={perfil} onChange={(evento) => setPerfil(evento.target.value)} className="mt-1 w-full rounded-xl border border-slate-300 px-3 py-2">
              <option value="todos">Todos</option>
              <option value="proprietario">Proprietário</option>
              {dados?.perfis.map((item) => <option key={item.id} value={item.id}>{item.rotulo}</option>)}
            </select>
          </label>
          <label className="text-sm">Situação
            <select value={situacao} onChange={(evento) => setSituacao(evento.target.value)} className="mt-1 w-full rounded-xl border border-slate-300 px-3 py-2">
              <option value="todos">Todas</option>
              <option value="ativos">Ativos</option>
              <option value="inativos">Inativos</option>
            </select>
          </label>
        </div>
      )}
      {lista.length === 0 ? <p className="rounded-2xl border border-dashed border-slate-300 px-4 py-8 text-center text-sm text-slate-500">{vazio}</p> : (
        <>
          <div className="space-y-2 lg:hidden">
            {lista.map((usuario) => (
              <article key={usuario.id} className="rounded-2xl border border-slate-200 bg-white p-3 text-sm">
                <div className="flex items-start justify-between gap-2">
                  <div className="min-w-0">
                    <p className="font-semibold">{usuario.nome}</p>
                    <p className="truncate text-slate-500">{usuario.email}</p>
                    <p className="text-slate-600">{usuario.perfil_rotulo}</p>
                  </div>
                  {acoes(usuario)}
                </div>
                <div className="mt-2 flex flex-wrap gap-1">{selos(usuario)}</div>
                <p className="mt-1 text-xs text-slate-500">Último acesso {quando(usuario.ultimo_acesso)}</p>
              </article>
            ))}
          </div>
          <div className="hidden overflow-x-auto rounded-2xl border border-slate-200 bg-white lg:block">
            <table className="w-full min-w-[720px] text-sm">
              <thead className="text-left text-xs text-slate-500"><tr><th className="p-3">Nome</th><th>E-mail</th><th>Perfil</th><th>Situação</th><th>Último acesso</th><th>Sessão</th><th /></tr></thead>
              <tbody>
                {lista.map((usuario) => (
                  <tr key={usuario.id} className="border-t border-slate-100">
                    <td className="p-3 font-medium">{usuario.nome}</td>
                    <td>{usuario.email}</td>
                    <td>{usuario.perfil_rotulo}</td>
                    <td><span className={`rounded-full px-2 py-0.5 text-xs font-semibold ${usuario.ativo ? "bg-emerald-50 text-emerald-800" : "bg-slate-100 text-slate-600"}`}>{usuario.situacao}</span></td>
                    <td>{quando(usuario.ultimo_acesso)}</td>
                    <td>{usuario.sessao_ativa ? <span className="rounded-full bg-sky-50 px-2 py-0.5 text-xs font-semibold text-sky-800">Sessão ativa</span> : "—"}</td>
                    <td className="p-3 text-right">{acoes(usuario)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </>
      )}
      {formulario && (
        <JanelaFinanceira
          titulo={editando ? "Editar usuário" : "Novo usuário"}
          onFechar={() => setFormulario(null)}
          rodape={(
            <div className="flex flex-col-reverse gap-2 sm:flex-row sm:justify-end">
              <button type="button" className="rounded-xl border border-slate-300 px-4 py-2 text-sm" onClick={() => setFormulario(null)}>Cancelar</button>
              <button type="button" className="rounded-xl bg-emerald-600 px-4 py-2 text-sm font-semibold text-white" onClick={() => void salvar()}>{editando ? "Salvar alterações" : "Criar usuário"}</button>
            </div>
          )}
        >
          {erro && <p className="mb-3 rounded-xl bg-rose-50 px-3 py-2 text-sm text-rose-800">{erro}</p>}
          <div className="grid gap-3 sm:grid-cols-2">
            <label className="text-sm sm:col-span-2">Nome completo
              <input value={formulario.nome} onChange={(evento) => setFormulario({ ...formulario, nome: evento.target.value })} className="mt-1 w-full rounded-xl border border-slate-300 px-3 py-2" />
            </label>
            <label className="text-sm">E-mail de acesso
              <input type="email" disabled={editando !== null} value={formulario.email} onChange={(evento) => setFormulario({ ...formulario, email: evento.target.value })} className="mt-1 w-full rounded-xl border border-slate-300 px-3 py-2 disabled:bg-slate-100" />
            </label>
            <label className="text-sm">Celular
              <input value={formulario.celular} onChange={(evento) => setFormulario({ ...formulario, celular: evento.target.value })} className="mt-1 w-full rounded-xl border border-slate-300 px-3 py-2" />
            </label>
            <SeletorLista
              rotulo="Perfil de acesso"
              valor={formulario.perfil}
              opcoes={(dados?.perfis || []).map((item) => ({ valor: item.id, rotulo: item.rotulo }))}
              onChange={(perfil) => setFormulario({ ...formulario, perfil, permissoes: permissoesDoPerfil(perfil, formulario.permissoes) })}
            />
            <SeletorLista
              rotulo="Situação"
              valor={formulario.ativo ? "ativo" : "inativo"}
              opcoes={[{ valor: "ativo", rotulo: "Ativo" }, { valor: "inativo", rotulo: "Inativo" }]}
              onChange={(situacao) => setFormulario({ ...formulario, ativo: situacao === "ativo" })}
            />
          </div>
          <fieldset className="mt-4" disabled={formulario.perfil !== "personalizado"}>
            <legend className="text-sm font-semibold">Permissões</legend>
            <div className="mt-2 space-y-3">
              {(dados?.grupos_permissoes || [{ id: "todas", rotulo: "Permissões" }]).map((grupo) => {
                const itens = (dados?.permissoes || []).filter((item) => !item.grupo || item.grupo === grupo.id || grupo.id === "todas");
                if (itens.length === 0) return null;
                return (
                  <div key={grupo.id}>
                    <p className="text-xs font-semibold uppercase tracking-wide text-slate-500">{grupo.rotulo}</p>
                    <div className="mt-2 grid gap-2 sm:grid-cols-2">
                      {itens.map((item) => (
                        <label key={item.id} className="flex items-start gap-2 text-sm">
                          <input type="checkbox" className="mt-1 accent-emerald-600" checked={Boolean(formulario.permissoes[item.id])} onChange={(evento) => setFormulario({ ...formulario, permissoes: { ...formulario.permissoes, [item.id]: evento.target.checked } })} />
                          {item.rotulo}
                        </label>
                      ))}
                    </div>
                  </div>
                );
              })}
            </div>
            {formulario.perfil !== "personalizado" && <p className="mt-2 text-xs text-slate-500">Este perfil já define as permissões. Escolha Personalizado para marcar uma a uma.</p>}
          </fieldset>
        </JanelaFinanceira>
      )}
    </section>
  );
}
