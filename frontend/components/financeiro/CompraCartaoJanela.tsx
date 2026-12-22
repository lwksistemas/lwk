"use client";

import { useEffect, useMemo, useState } from "react";
import { Paperclip } from "lucide-react";
import apiClient from "@/lib/api-client";
import { dinheiro } from "@/lib/financeiro-tipos";
import { mascaraReais, reaisParaApi } from "@/lib/lancamento-financeiro";
import {
  TIPOS_COMPRA,
  competenciaBr,
  formularioCompraVazio,
  type CartaoCompraOpcao,
  type CategoriaCompra,
  type FormularioCompra,
  type LimitesCompra,
  type ParcelaPrevia,
} from "@/lib/compra-financeiro";
import { dataBr } from "@/lib/cartao-financeiro";
import { JanelaFinanceira } from "./JanelaFinanceira";
import { CampoCompetenciaFinanceira, CampoDataFinanceira } from "./CampoDataFinanceira";
import { MarcaInstituicao } from "./ContaFormulario";
import { IconeCategoria } from "./CategoriasFinanceiras";
import { SeletorLista } from "./SeletorLista";
import { CampoResponsavel } from "./CampoResponsavel";

type Anexo = FormularioCompra["comprovantes"][number];

export function CompraCartaoJanela({
  cartoes,
  categorias,
  cartaoInicial = "",
  semente,
  onFechar,
  onGravada,
}: {
  cartoes: CartaoCompraOpcao[];
  categorias: CategoriaCompra[];
  cartaoInicial?: string;
  semente?: Partial<FormularioCompra>;
  onFechar: () => void;
  onGravada: () => void;
}) {
  const [formulario, setFormulario] = useState<FormularioCompra>(() => ({ ...formularioCompraVazio(cartaoInicial), ...semente, cartao_id: semente?.cartao_id || cartaoInicial }));
  const [erros, setErros] = useState<Record<string, string>>({});
  const [erro, setErro] = useState("");
  const [salvando, setSalvando] = useState(false);
  const [previa, setPrevia] = useState<ParcelaPrevia[] | null>(null);
  const [limites, setLimites] = useState<LimitesCompra | null>(null);
  const [marcaPrevia, setMarcaPrevia] = useState("");
  const despesas = categorias.filter((item) => item.tipo === "despesa");
  const subs = despesas.find((item) => String(item.id) === formulario.categoria_id)?.subcategorias || [];
  const cartao = cartoes.find((item) => String(item.id) === formulario.cartao_id);
  const valorNumero = Number(reaisParaApi(formulario.valor) || 0);
  const assinatura = JSON.stringify({ ...formulario, comprovantes: formulario.comprovantes.map((item) => item.nome) });
  const precisaPrevia = formulario.tipo === "parcelada";
  const previaValida = Boolean(previa && marcaPrevia === assinatura);

  const limitesLocais = useMemo(() => {
    if (!cartao?.limite && !cartao?.limite_disponivel) return limites;
    const total = Number(cartao.limite || cartao.sublimite || 0);
    const usado = Number(cartao.limite_utilizado || 0);
    const disponivel = Number(cartao.limite_disponivel || total - usado);
    const compromete = formulario.tipo !== "recorrente" || formulario.data_compra <= formularioCompraVazio().data_compra;
    return {
      limite_total: total.toFixed(2),
      limite_utilizado: usado.toFixed(2),
      limite_disponivel: disponivel.toFixed(2),
      limite_apos: (disponivel - (compromete ? valorNumero : 0)).toFixed(2),
      sublimite: Boolean(cartao.sublimite),
    };
  }, [cartao, formulario.data_compra, formulario.tipo, limites, valorNumero]);

  useEffect(() => {
    if (!formulario.cartao_id || !formulario.data_compra) return;
    apiClient.post<{ sugestao?: { competencia?: string; fatura?: string } }>("/financeiro/compras-cartao/previa/", corpo(formulario, true)).then((resposta) => {
      const sugerida = (resposta.data.sugestao?.competencia || "").slice(0, 7);
      setFormulario((atual) => atual.primeira_fatura ? atual : { ...atual, primeira_fatura: sugerida });
      if ((resposta.data as { limites?: LimitesCompra }).limites) setLimites((resposta.data as { limites?: LimitesCompra }).limites || null);
    }).catch(() => undefined);
  }, [formulario.cartao_id, formulario.data_compra]);

  function corpo(atual: FormularioCompra, rascunho = false) {
    return {
      cartao_id: atual.cartao_id,
      descricao: atual.descricao || (rascunho ? "Prévia" : ""),
      estabelecimento: atual.estabelecimento,
      data_compra: atual.data_compra,
      competencia: atual.competencia,
      valor_total: reaisParaApi(atual.valor) || (rascunho ? "0.01" : ""),
      categoria_id: atual.categoria_id || null,
      subcategoria_id: atual.subcategoria_id || null,
      tipo_compra: atual.tipo,
      parcelas: atual.tipo === "parcelada" ? Number(atual.parcelas || 0) : 1,
      primeira_fatura: atual.primeira_fatura,
      observacoes: atual.observacoes,
      comprovantes: atual.comprovantes,
      chave_idempotencia: atual.chave,
      responsavel_usuario_id: atual.compartilhado ? "" : atual.responsavel_usuario_id,
      compartilhado: atual.compartilhado,
    };
  }

  async function mostrarPrevia() {
    setErro("");
    try {
      const resposta = await apiClient.post<{ parcelas: ParcelaPrevia[]; limites?: LimitesCompra }>("/financeiro/compras-cartao/previa/", corpo(formulario, true));
      setPrevia(resposta.data.parcelas);
      setMarcaPrevia(assinatura);
      if (resposta.data.limites) setLimites(resposta.data.limites);
    } catch (falha: unknown) {
      const dados = (falha as { response?: { data?: Record<string, string> & { detail?: string } } }).response?.data;
      if (dados?.detail) setErro(dados.detail);
      else setErros((dados || {}) as Record<string, string>);
    }
  }

  async function salvar() {
    if (precisaPrevia && !previaValida) {
      setErro("Confira a prévia das parcelas antes de gravar.");
      return;
    }
    setSalvando(true);
    setErro("");
    setErros({});
    try {
      await apiClient.post("/financeiro/compras-cartao/", corpo(formulario));
      onGravada();
    } catch (falha: unknown) {
      const dados = (falha as { response?: { data?: Record<string, string> & { detail?: string } } }).response?.data;
      if (dados?.detail) setErro(dados.detail);
      else setErros((dados || {}) as Record<string, string>);
    } finally {
      setSalvando(false);
    }
  }

  async function anexar(lista: FileList | null) {
    if (!lista) return;
    const lidos: Anexo[] = [];
    for (const arquivo of Array.from(lista)) {
      const tipo = arquivo.type === "image/jpg" ? "image/jpeg" : arquivo.type;
      if (!["application/pdf", "image/jpeg", "image/png"].includes(tipo) || arquivo.size > 5_000_000) {
        setErro("O comprovante precisa ser PDF, JPG ou PNG de até 5 MB.");
        continue;
      }
      const conteudo = await new Promise<string>((resolver, rejeitar) => {
        const leitor = new FileReader();
        leitor.onload = () => resolver(String(leitor.result).split(",")[1] || "");
        leitor.onerror = () => rejeitar(leitor.error);
        leitor.readAsDataURL(arquivo);
      });
      lidos.push({ nome: arquivo.name, tipo, conteudo, tamanho: arquivo.size });
    }
    setFormulario({ ...formulario, comprovantes: [...formulario.comprovantes, ...lidos].slice(0, 3) });
  }

  const visaoLimite = limitesLocais || limites;

  return (
    <JanelaFinanceira
      titulo="Nova compra"
      larga
      onFechar={onFechar}
      rodape={(
        <div className="flex justify-end gap-2">
          <button type="button" className="rounded-xl border px-4 py-2.5 text-sm font-semibold" onClick={onFechar}>Cancelar</button>
          <button type="button" disabled={salvando} className="rounded-xl bg-emerald-600 px-4 py-2.5 text-sm font-semibold text-white disabled:opacity-60" onClick={() => void salvar()}>
            {precisaPrevia && !previaValida ? "Confira a prévia" : "Salvar compra"}
          </button>
        </div>
      )}
    >
      <div className="grid gap-3 sm:grid-cols-2">
        <div className="sm:col-span-2">
          <SeletorLista
            rotulo="Cartão de crédito"
            valor={formulario.cartao_id}
            pesquisar
            rotuloBusca="Buscar cartão"
            placeholder="Selecione o cartão"
            opcoes={cartoes.filter((item) => item.ativo !== false).map((item) => ({
              valor: String(item.id),
              rotulo: `${item.nome} · ${item.final}`,
              detalhe: item.instituicao,
              busca: `${item.nome} ${item.final} ${item.instituicao}`,
              icone: <MarcaInstituicao codigo={item.instituicao_codigo} nome={item.instituicao || item.nome} />,
            }))}
            onChange={(cartao_id) => { setPrevia(null); setFormulario({ ...formulario, cartao_id, primeira_fatura: "" }); }}
          />
          {erros.cartao_id && <span className="text-xs text-rose-600">{erros.cartao_id}</span>}
        </div>
        {cartao && visaoLimite && (
          <div className="grid grid-cols-2 gap-3 rounded-2xl bg-slate-50 p-3 text-sm sm:col-span-2 sm:grid-cols-4">
            <div><p className="text-xs text-slate-500">{visaoLimite.sublimite ? "Sublimite" : "Limite total"}</p><p className="font-semibold">{dinheiro(visaoLimite.limite_total)}</p></div>
            <div><p className="text-xs text-slate-500">Utilizado</p><p className="font-semibold">{dinheiro(visaoLimite.limite_utilizado)}</p></div>
            <div><p className="text-xs text-slate-500">Disponível</p><p className="font-semibold">{dinheiro(visaoLimite.limite_disponivel)}</p></div>
            <div><p className="text-xs text-slate-500">Após a compra</p><p className="font-semibold">{dinheiro(visaoLimite.limite_apos)}</p></div>
          </div>
        )}
        <CampoResponsavel
          valor={formulario.responsavel_usuario_id}
          compartilhado={formulario.compartilhado}
          onChange={(proximo) => setFormulario({ ...formulario, responsavel_usuario_id: proximo.responsavel_usuario_id, compartilhado: proximo.compartilhado })}
        />
        <label className="text-sm">Descrição da compra
          <input value={formulario.descricao} onChange={(e) => { setPrevia(null); setFormulario({ ...formulario, descricao: e.target.value }); }} className="mt-1 w-full rounded-xl border px-3 py-2" />
          {erros.descricao && <span className="text-xs text-rose-600">{erros.descricao}</span>}
        </label>
        <label className="text-sm">Estabelecimento
          <input value={formulario.estabelecimento} onChange={(e) => setFormulario({ ...formulario, estabelecimento: e.target.value })} className="mt-1 w-full rounded-xl border px-3 py-2" />
        </label>
        <label className="text-sm">Data da compra
          <CampoDataFinanceira rotulo="Data da compra" valor={formulario.data_compra} onChange={(data_compra) => { setPrevia(null); setFormulario({ ...formulario, data_compra, competencia: formulario.competencia || data_compra.slice(0, 7), primeira_fatura: "" }); }} className="mt-1 w-full rounded-xl border px-3 py-2" />
        </label>
        <label className="text-sm">Competência
          <CampoCompetenciaFinanceira rotulo="Competência" valor={formulario.competencia} onChange={(competencia) => { setPrevia(null); setFormulario({ ...formulario, competencia }); }} className="mt-1 w-full rounded-xl border px-3 py-2" />
        </label>
        <label className="text-sm">Valor total
          <input value={formulario.valor} onChange={(e) => { setPrevia(null); setFormulario({ ...formulario, valor: mascaraReais(e.target.value) }); }} className="mt-1 w-full rounded-xl border px-3 py-2" inputMode="numeric" placeholder="R$ 0,00" />
          {erros.valor_total && <span className="text-xs text-rose-600">{erros.valor_total}</span>}
        </label>
        <SeletorLista
          rotulo="Categoria"
          valor={formulario.categoria_id}
          placeholder="Sem classificação"
          pesquisar
          rotuloBusca="Buscar categoria"
          opcoes={[{ valor: "", rotulo: "Sem classificação" }, ...despesas.map((item) => ({ valor: String(item.id), rotulo: item.nome, cor: item.cor, icone: <IconeCategoria id={item.icone} /> }))]}
          onChange={(categoria_id) => setFormulario({ ...formulario, categoria_id, subcategoria_id: "" })}
        />
        <SeletorLista
          rotulo="Subcategoria"
          valor={formulario.subcategoria_id}
          placeholder={formulario.categoria_id ? "Opcional" : "Selecione a categoria"}
          desabilitado={!formulario.categoria_id}
          opcoes={[{ valor: "", rotulo: "Opcional" }, ...subs.map((item) => ({ valor: String(item.id), rotulo: item.nome, icone: <IconeCategoria id={item.icone} /> }))]}
          onChange={(subcategoria_id) => setFormulario({ ...formulario, subcategoria_id })}
        />
        <SeletorLista
          rotulo="Tipo"
          valor={formulario.tipo}
          opcoes={TIPOS_COMPRA.map((item) => ({ valor: item.id, rotulo: item.rotulo }))}
          onChange={(tipo) => { setPrevia(null); setFormulario({ ...formulario, tipo: tipo as FormularioCompra["tipo"] }); }}
        />
        {formulario.tipo === "parcelada" && (
          <label className="text-sm">Quantidade de parcelas
            <input value={formulario.parcelas} onChange={(e) => { setPrevia(null); setFormulario({ ...formulario, parcelas: e.target.value.replace(/\D/g, "") }); }} className="mt-1 w-full rounded-xl border px-3 py-2" inputMode="numeric" />
            {erros.parcelas && <span className="text-xs text-rose-600">{erros.parcelas}</span>}
          </label>
        )}
        <label className="text-sm">Primeira fatura
          <CampoCompetenciaFinanceira rotulo="Primeira fatura" valor={formulario.primeira_fatura} onChange={(primeira_fatura) => { setPrevia(null); setFormulario({ ...formulario, primeira_fatura }); }} className="mt-1 w-full rounded-xl border px-3 py-2" />
        </label>
        <label className="text-sm sm:col-span-2">Observações
          <textarea value={formulario.observacoes} onChange={(e) => setFormulario({ ...formulario, observacoes: e.target.value })} className="mt-1 w-full rounded-xl border px-3 py-2" rows={2} />
        </label>
        <div className="space-y-2 sm:col-span-2">
          <label className="inline-flex cursor-pointer items-center gap-2 rounded-xl border border-slate-300 px-3 py-2 text-sm font-semibold">
            <Paperclip className="h-4 w-4" /> Anexar comprovante
            <input type="file" accept="application/pdf,image/jpeg,image/png" multiple className="sr-only" onChange={(e) => { void anexar(e.target.files); e.target.value = ""; }} />
          </label>
          {formulario.comprovantes.map((anexo) => (
            <p key={anexo.nome} className="text-sm text-slate-600">{anexo.nome}</p>
          ))}
        </div>
        {precisaPrevia && (
          <button type="button" className="rounded-xl border border-slate-300 px-3 py-2 text-sm font-semibold sm:col-span-2" onClick={() => void mostrarPrevia()}>
            {previaValida ? "Prévia conferida" : "Ver prévia das parcelas"}
          </button>
        )}
        {previa && (
          <div className="sm:col-span-2">
            <p className="mb-2 text-sm font-semibold">Prévia das parcelas</p>
            <ul className="space-y-2 text-sm">
              {previa.map((linha) => (
                <li key={linha.numero} className="grid grid-cols-2 gap-1 rounded-xl bg-slate-50 px-3 py-2 sm:grid-cols-5">
                  <span>Parcela {linha.rotulo}</span>
                  <span>Comp. {competenciaBr(linha.competencia)}</span>
                  <span>Fatura {linha.fatura}</span>
                  <span>Venc. {dataBr(linha.vencimento)}</span>
                  <span>{dinheiro(linha.valor)}</span>
                </li>
              ))}
            </ul>
          </div>
        )}
      </div>
      {erro && <p className="mt-3 text-sm text-rose-700">{erro}</p>}
    </JanelaFinanceira>
  );
}
