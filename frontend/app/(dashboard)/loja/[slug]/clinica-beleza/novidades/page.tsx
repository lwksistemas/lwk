"use client";

import { useCallback, useEffect, useMemo, useState } from "react";
import Link from "next/link";
import { useParams } from "next/navigation";
import {
  ArrowDown,
  ArrowUp,
  ExternalLink,
  Eye,
  Loader2,
  Newspaper,
  Plus,
  Search,
  Trash2,
} from "lucide-react";
import { ClinicaBelezaPageContent } from "@/components/clinica-beleza/ClinicaBelezaPageContent";
import { ClinicaBelezaStandardPageHeader } from "@/components/clinica-beleza/ClinicaBelezaPageHeaderContext";
import { useClinicaBelezaTheme } from "@/components/clinica-beleza/ClinicaBelezaThemeContext";
import { NovidadesCarousel } from "@/components/agendamento-online-publico/NovidadesCarousel";
import {
  NOVIDADE_BANNER_LABEL,
} from "@/components/agendamento-online-publico/novidade-banner";
import { BannerEnquadramento } from "@/components/clinica-beleza/BannerEnquadramento";
import { ImageUploadMedia } from "@/components/ImageUploadMedia";
import { useToast } from "@/components/ui/Toast";
import { ClinicaBelezaAPI } from "@/lib/clinica-beleza-api/client";
import {
  mensagemErroNovidade,
  novidadesAdminApi,
  type Novidade,
  type NovidadeConfig,
  type NovidadeModo,
  type NovidadePayload,
} from "@/lib/clinica-beleza-api/novidades";

const VAZIO: NovidadePayload = {
  titulo: "",
  descricao: "",
  imagem_url: "",
  modo_exibicao: "banner",
  procedure_id: null,
  categoria_slug: "",
  selo: "Novidades",
  condicao_especial: "",
  preco_de: null,
  preco_por: null,
  botao_texto: "Agende agora",
  botao_url: "",
  beneficios: [],
  ativo: true,
  data_inicio: null,
  data_fim: null,
};

type ProcOpt = { id: number; nome: string; categoria?: string };
type CatOpt = { slug: string; nome: string };

export default function ClinicaBelezaNovidadesPage() {
  const slug = (useParams()?.slug as string) ?? "";
  const { primary } = useClinicaBelezaTheme();
  const toast = useToast();
  const [cfg, setCfg] = useState<NovidadeConfig | null>(null);
  const [itens, setItens] = useState<Novidade[]>([]);
  const [procs, setProcs] = useState<ProcOpt[]>([]);
  const [cats, setCats] = useState<CatOpt[]>([]);
  const [busca, setBusca] = useState("");
  const [filtro, setFiltro] = useState<"all" | "ativo" | "inativo">("all");
  const [loading, setLoading] = useState(true);
  const [saving, setSaving] = useState(false);
  const [modal, setModal] = useState<null | { mode: "novo" | "editar"; item?: Novidade }>(null);
  const [form, setForm] = useState<NovidadePayload>(VAZIO);
  const [beneficiosTxt, setBeneficiosTxt] = useState("");
  const [previewAberto, setPreviewAberto] = useState(false);

  const linkPublico = `/loja/${slug}/agendamento-online`;

  const carregar = useCallback(async () => {
    setLoading(true);
    try {
      const [c, lista, procedimentos, categorias] = await Promise.all([
        novidadesAdminApi.getConfig(),
        novidadesAdminApi.list(),
        ClinicaBelezaAPI.procedures.list({ page_size: 200 }).catch(() => ({ results: [] as { id: number; nome: string; categoria?: string }[] })),
        ClinicaBelezaAPI.procedures.categorias.list().catch(() => [] as { id: number; nome: string; slug?: string }[]),
      ]);
      setCfg(c);
      setItens(lista);
      const rows = Array.isArray(procedimentos)
        ? procedimentos
        : (procedimentos as { results?: { id: number; nome: string; categoria?: string }[] }).results || [];
      setProcs(rows.map((p) => ({ id: p.id, nome: p.nome, categoria: p.categoria })));
      const catRows = Array.isArray(categorias) ? categorias : [];
      setCats(
        catRows.map((cat) => ({
          slug: (cat as { slug?: string }).slug || String(cat.id),
          nome: cat.nome,
        })),
      );
    } catch (err) {
      toast.error(mensagemErroNovidade(err, "Não foi possível carregar as novidades."));
    } finally {
      setLoading(false);
    }
  }, [toast]);

  useEffect(() => {
    void carregar();
  }, [carregar]);

  const filtrados = useMemo(() => {
    const q = busca.trim().toLowerCase();
    return itens.filter((n) => {
      if (filtro === "ativo" && !n.ativo) return false;
      if (filtro === "inativo" && n.ativo) return false;
      if (q && !n.titulo.toLowerCase().includes(q) && !n.descricao.toLowerCase().includes(q)) return false;
      return true;
    });
  }, [itens, busca, filtro]);

  const abrirNovo = () => {
    setForm(VAZIO);
    setBeneficiosTxt("");
    setPreviewAberto(false);
    setModal({ mode: "novo" });
  };

  const abrirEditar = (item: Novidade) => {
    setForm({
      titulo: item.titulo,
      descricao: item.descricao,
      imagem_url: item.imagem_url,
      modo_exibicao: item.modo_exibicao || "info",
      procedure_id: item.procedure_id,
      categoria_slug: item.categoria_slug || "",
      selo: item.selo,
      condicao_especial: item.condicao_especial,
      preco_de: item.preco_de,
      preco_por: item.preco_por,
      botao_texto: item.botao_texto,
      botao_url: item.botao_url,
      beneficios: item.beneficios,
      ativo: item.ativo,
      data_inicio: item.data_inicio,
      data_fim: item.data_fim,
      ordem: item.ordem,
    });
    setBeneficiosTxt((item.beneficios || []).join("\n"));
    setPreviewAberto(false);
    setModal({ mode: "editar", item });
  };

  const previewItem = useMemo((): Novidade => {
    return {
      id: modal?.item?.id || 0,
      titulo: form.titulo || "Título da novidade",
      descricao: form.descricao || "",
      imagem_url: form.imagem_url || "",
      modo_exibicao: (form.modo_exibicao as NovidadeModo) || "info",
      procedure_id: form.procedure_id ?? null,
      categoria_slug: form.categoria_slug || "",
      selo: form.selo || "Novidades",
      condicao_especial: form.condicao_especial || "",
      preco_de: form.preco_de ?? null,
      preco_por: form.preco_por ?? null,
      botao_texto: form.botao_texto || "Agende agora",
      botao_url: form.botao_url || "",
      beneficios: beneficiosTxt
        .split("\n")
        .map((l) => l.trim())
        .filter(Boolean),
      ordem: form.ordem || 0,
      ativo: Boolean(form.ativo),
      data_inicio: form.data_inicio ?? null,
      data_fim: form.data_fim ?? null,
    };
  }, [form, beneficiosTxt, modal?.item?.id]);

  const salvar = async () => {
    const modoAtual = (form.modo_exibicao as NovidadeModo) || "info";
    const tituloFinal =
      form.titulo?.trim() ||
      (modoAtual === "banner" ? "Banner promocional" : "");
    if (!tituloFinal) {
      toast.error("Informe o título da novidade.");
      return;
    }
    if (!form.imagem_url?.trim()) {
      toast.error(
        modoAtual === "banner"
          ? "No modo Banner completo, envie a imagem."
          : "Envie a foto da propaganda.",
      );
      return;
    }
    if (form.preco_de && form.preco_por && Number(form.preco_por) >= Number(form.preco_de)) {
      toast.error("O preço promocional deve ser menor que o preço original.");
      return;
    }
    setSaving(true);
    try {
      const payload: NovidadePayload = {
        ...form,
        titulo: tituloFinal,
        modo_exibicao: modoAtual,
        beneficios: beneficiosTxt
          .split("\n")
          .map((l) => l.trim())
          .filter(Boolean),
      };
      if (modal?.mode === "editar" && modal.item) {
        await novidadesAdminApi.update(modal.item.id, payload);
        toast.success("Novidade atualizada.");
      } else {
        await novidadesAdminApi.create(payload);
        toast.success("Novidade criada.");
      }
      setModal(null);
      await carregar();
    } catch (err) {
      toast.error(mensagemErroNovidade(err, "Não foi possível salvar."));
    } finally {
      setSaving(false);
    }
  };

  const excluir = async (item: Novidade) => {
    if (!confirm(`Excluir “${item.titulo}”?`)) return;
    try {
      await novidadesAdminApi.remove(item.id);
      toast.success("Novidade excluída.");
      await carregar();
    } catch (err) {
      toast.error(mensagemErroNovidade(err, "Não foi possível excluir."));
    }
  };

  const alternarAtivo = async (item: Novidade) => {
    try {
      await novidadesAdminApi.update(item.id, { ativo: !item.ativo });
      await carregar();
    } catch (err) {
      toast.error(mensagemErroNovidade(err, "Não foi possível alterar o status."));
    }
  };

  const mover = async (item: Novidade, dir: "up" | "down") => {
    const idx = itens.findIndex((n) => n.id === item.id);
    const swapIdx = dir === "up" ? idx - 1 : idx + 1;
    if (swapIdx < 0 || swapIdx >= itens.length) return;
    const outro = itens[swapIdx];
    try {
      await Promise.all([
        novidadesAdminApi.update(item.id, { ordem: outro.ordem }),
        novidadesAdminApi.update(outro.id, { ordem: item.ordem }),
      ]);
      await carregar();
    } catch (err) {
      toast.error(mensagemErroNovidade(err, "Não foi possível reordenar."));
    }
  };

  const salvarConfig = async (patch: Partial<NovidadeConfig>) => {
    try {
      const next = await novidadesAdminApi.patchConfig(patch);
      setCfg(next);
      toast.success("Configuração salva.");
    } catch (err) {
      toast.error(mensagemErroNovidade(err, "Não foi possível salvar a configuração."));
    }
  };

  const modo = (form.modo_exibicao as NovidadeModo) || "info";

  return (
    <>
      <ClinicaBelezaStandardPageHeader
        title="Novidades"
        subtitle="Campanhas e promoções do Agendamento Online"
        showOffline={false}
        icon={Newspaper}
      />
      <ClinicaBelezaPageContent>
        {loading || !cfg ? (
          <div className="flex items-center gap-2 py-12 text-sm text-[#8a6e74]">
            <Loader2 className="h-4 w-4 animate-spin" /> Carregando…
          </div>
        ) : (
          <div className="space-y-4">
            <section className="rounded-3xl border border-[#f0e4e6] bg-white p-4 dark:border-gray-700 dark:bg-gray-800 sm:p-5">
              <div className="flex flex-wrap items-start justify-between gap-3">
                <div>
                  <h2 className="text-base font-semibold text-gray-900 dark:text-gray-100">Carrossel público</h2>
                  <p className="mt-0.5 text-sm text-[#8a6e74]">
                    As novidades ativas aparecem ao lado do fluxo de agendamento online.
                  </p>
                </div>
                <Link
                  href={linkPublico}
                  target="_blank"
                  className="inline-flex items-center gap-1.5 rounded-full border border-[#e8d9dc] px-3 py-1.5 text-sm font-medium"
                  style={{ color: primary }}
                >
                  <ExternalLink className="h-4 w-4" /> Ver página pública
                </Link>
              </div>
              <div className="mt-4 flex flex-wrap items-center gap-4">
                <label className="flex items-center gap-2 text-sm font-medium">
                  <input
                    type="checkbox"
                    checked={cfg.ativo}
                    onChange={(e) => void salvarConfig({ ativo: e.target.checked })}
                    className="rounded border-gray-300"
                    style={{ accentColor: primary }}
                  />
                  Exibir novidades na página pública
                </label>
                <label className="flex items-center gap-2 text-sm">
                  Intervalo (segundos)
                  <input
                    type="number"
                    min={3}
                    max={30}
                    value={cfg.intervalo_carrossel}
                    onChange={(e) =>
                      setCfg({ ...cfg, intervalo_carrossel: Number(e.target.value) || 5 })
                    }
                    onBlur={() => void salvarConfig({ intervalo_carrossel: cfg.intervalo_carrossel })}
                    className="w-20 rounded-xl border border-[#e8d9dc] px-3 py-1.5 text-sm"
                  />
                </label>
              </div>
              <p className="mt-3 text-xs text-[#8a6e74]">
                Dimensão recomendada: <strong>{NOVIDADE_BANNER_LABEL}</strong> (PNG/JPG até 5 MB).
                No modo Banner, a arte já deve trazer textos, preços e botões. Use o{" "}
                <strong>enquadramento + pré-visualização</strong> antes de salvar. A página pública
                preenche o quadro com a imagem (<code className="text-[11px]">object-fit: cover</code>
                ), sem faixas e sem fundo desfocado — mantenha textos importantes afastados das bordas.
              </p>
            </section>

            <section className="rounded-3xl border border-[#f0e4e6] bg-white p-4 dark:border-gray-700 dark:bg-gray-800 sm:p-5">
              <div className="mb-4 flex flex-wrap items-center justify-between gap-3">
                <h2 className="text-base font-semibold">Publicações</h2>
                <button
                  type="button"
                  onClick={abrirNovo}
                  className="inline-flex items-center gap-1.5 rounded-full px-4 py-2 text-sm font-semibold text-white"
                  style={{ backgroundColor: primary }}
                >
                  <Plus className="h-4 w-4" /> Nova novidade
                </button>
              </div>

              <div className="mb-4 flex flex-wrap gap-2">
                <div className="relative min-w-[220px] flex-1">
                  <Search className="pointer-events-none absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-gray-400" />
                  <input
                    value={busca}
                    onChange={(e) => setBusca(e.target.value)}
                    placeholder="Buscar por título…"
                    className="w-full rounded-full border border-[#e8d9dc] py-2 pl-9 pr-3 text-sm"
                  />
                </div>
                <select
                  value={filtro}
                  onChange={(e) => setFiltro(e.target.value as typeof filtro)}
                  className="rounded-full border border-[#e8d9dc] px-3 py-2 text-sm"
                >
                  <option value="all">Todas</option>
                  <option value="ativo">Ativas</option>
                  <option value="inativo">Inativas</option>
                </select>
              </div>

              {filtrados.length === 0 ? (
                <p className="py-8 text-center text-sm text-[#8a6e74]">Nenhuma novidade encontrada.</p>
              ) : (
                <ul className="space-y-3">
                  {filtrados.map((n, idx) => (
                    <li
                      key={n.id}
                      className="flex flex-wrap items-center gap-3 rounded-2xl border border-[#f0e4e6] p-3 dark:border-gray-700"
                    >
                      {n.imagem_url ? (
                        // eslint-disable-next-line @next/next/no-img-element
                        <img src={n.imagem_url} alt="" className="h-16 w-24 rounded-xl object-contain bg-[#f7f2f4]" />
                      ) : (
                        <div className="flex h-16 w-24 items-center justify-center rounded-xl bg-pink-50 text-xs text-pink-400">
                          Sem imagem
                        </div>
                      )}
                      <div className="min-w-0 flex-1">
                        <p className="font-semibold text-gray-900 dark:text-gray-100">{n.titulo}</p>
                        <p className="truncate text-xs text-[#8a6e74]">
                          {n.modo_exibicao === "banner" ? "Banner completo" : "Propaganda personalizada"}
                          {" · "}
                          {n.ativo ? "Ativa" : "Inativa"}
                          {(() => {
                            if (n.procedure_id) {
                              const nome = procs.find((p) => p.id === n.procedure_id)?.nome;
                              return ` · ${nome || `Procedimento #${n.procedure_id}`}`;
                            }
                            if (n.categoria_slug) {
                              const nome = cats.find((c) => c.slug === n.categoria_slug)?.nome;
                              return ` · ${nome || n.categoria_slug}`;
                            }
                            return "";
                          })()}
                          {n.data_inicio || n.data_fim
                            ? ` · ${n.data_inicio || "…"} → ${n.data_fim || "…"}`
                            : ""}
                        </p>
                      </div>
                      <div className="flex flex-wrap items-center gap-1">
                        <button
                          type="button"
                          onClick={() => void alternarAtivo(n)}
                          className="rounded-full px-3 py-1.5 text-xs font-semibold"
                          style={{
                            backgroundColor: n.ativo ? `${primary}18` : "#f3f4f6",
                            color: n.ativo ? primary : "#6b7280",
                          }}
                        >
                          {n.ativo ? "Desativar" : "Ativar"}
                        </button>
                        <button
                          type="button"
                          aria-label="Subir"
                          disabled={idx === 0}
                          onClick={() => void mover(n, "up")}
                          className="rounded-lg p-2 text-gray-500 hover:bg-gray-100 disabled:opacity-30"
                        >
                          <ArrowUp className="h-4 w-4" />
                        </button>
                        <button
                          type="button"
                          aria-label="Descer"
                          disabled={idx === filtrados.length - 1}
                          onClick={() => void mover(n, "down")}
                          className="rounded-lg p-2 text-gray-500 hover:bg-gray-100 disabled:opacity-30"
                        >
                          <ArrowDown className="h-4 w-4" />
                        </button>
                        <button
                          type="button"
                          onClick={() => abrirEditar(n)}
                          className="rounded-full px-3 py-1.5 text-sm font-medium"
                          style={{ color: primary }}
                        >
                          Editar
                        </button>
                        <button
                          type="button"
                          aria-label="Excluir"
                          onClick={() => void excluir(n)}
                          className="rounded-lg p-2 text-red-500 hover:bg-red-50"
                        >
                          <Trash2 className="h-4 w-4" />
                        </button>
                      </div>
                    </li>
                  ))}
                </ul>
              )}
            </section>
          </div>
        )}
      </ClinicaBelezaPageContent>

      {modal ? (
        <div className="fixed inset-0 z-50 flex items-end justify-center bg-black/40 p-0 sm:items-center sm:p-4">
          <div className="max-h-[94dvh] w-full max-w-5xl overflow-y-auto rounded-t-3xl bg-white p-5 shadow-xl dark:bg-gray-800 sm:rounded-3xl">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <h3 className="text-lg font-semibold">
                {modal.mode === "novo" ? "Nova novidade" : "Editar novidade"}
              </h3>
              <button
                type="button"
                onClick={() => setPreviewAberto((v) => !v)}
                className="inline-flex items-center gap-1.5 rounded-full border border-[#e8d9dc] px-3 py-1.5 text-sm font-medium"
                style={{ color: primary }}
              >
                <Eye className="h-4 w-4" /> {previewAberto ? "Ocultar prévia" : "Pré-visualizar"}
              </button>
            </div>

            <div className={`mt-4 grid gap-5 ${previewAberto ? "lg:grid-cols-2" : ""}`}>
              <div className="grid gap-3 sm:grid-cols-2">
                <label className="block text-sm sm:col-span-2">
                  <span className="mb-1 block font-medium">Modo de exibição</span>
                  <select
                    value={modo}
                    onChange={(e) => setForm({ ...form, modo_exibicao: e.target.value as NovidadeModo })}
                    className="w-full rounded-xl border border-[#e8d9dc] px-3 py-2"
                  >
                    <option value="banner">Banner completo — só a arte importada</option>
                    <option value="info">Banner personalizado — foto + textos do sistema</option>
                  </select>
                  <p className="mt-1 text-xs text-[#8a6e74]">
                    {modo === "banner"
                      ? `Exibe somente a imagem (sem textos/botões do sistema). Tamanho ideal: ${NOVIDADE_BANNER_LABEL}. A mesma arte vale para navegador e PWA.`
                      : "Foto sem textos promocionais. Título, descrição, preços, benefícios e botão vêm dos campos abaixo."}
                  </p>
                </label>

                <label className="block text-sm sm:col-span-2">
                  <span className="mb-1 block font-medium">
                    {modo === "banner" ? "Título (nome interno)" : "Título"}
                  </span>
                  <input
                    value={form.titulo || ""}
                    onChange={(e) => setForm({ ...form, titulo: e.target.value })}
                    className="w-full rounded-xl border border-[#e8d9dc] px-3 py-2"
                    placeholder={
                      modo === "banner"
                        ? "Ex.: Limpeza de Pele — março"
                        : "Ex.: Bioestimulador de Colágeno"
                    }
                  />
                  {modo === "banner" ? (
                    <p className="mt-1 text-xs text-[#8a6e74]">
                      No banner completo o título não aparece na arte; serve para identificar a publicação na lista.
                      Se deixar em branco, será salvo como “Banner promocional”.
                    </p>
                  ) : null}
                </label>

                <div className="sm:col-span-2 space-y-3">
                  <ImageUploadMedia
                    label={modo === "banner" ? "Banner completo" : "Foto da modelo (sem textos)"}
                    description={
                      modo === "banner"
                        ? `Antes de importar: prepare a arte em ${NOVIDADE_BANNER_LABEL}. Depois ajuste o enquadramento e use Pré-visualizar.`
                        : "Foto sem textos promocionais. O sistema sobrepõe título, preços e botão. Ajuste o enquadramento na proporção do quadro."
                    }
                    folder="fotos"
                    maxSize={5}
                    value={form.imagem_url || ""}
                    onChange={(url) => {
                      setForm({ ...form, imagem_url: url });
                      if (url) setPreviewAberto(true);
                    }}
                  />
                  {form.imagem_url ? (
                    <BannerEnquadramento
                      imagemUrl={form.imagem_url}
                      primary={primary}
                      onAplicado={(url) => setForm({ ...form, imagem_url: url })}
                    />
                  ) : null}
                </div>

                <label className="block text-sm sm:col-span-2">
                  <span className="mb-1 block font-medium">Link externo ao clicar (opcional)</span>
                  <input
                    value={form.botao_url || ""}
                    onChange={(e) => setForm({ ...form, botao_url: e.target.value })}
                    className="w-full rounded-xl border border-[#e8d9dc] px-3 py-2"
                    placeholder="Vazio = usa o procedimento/categoria vinculados ou inicia o agendamento"
                  />
                  <span className="mt-1 block text-xs text-[#8a6e74]">
                    Se preenchido, abre a URL em nova aba. Se vazio, o clique inicia o agendamento
                    (com procedimento/categoria vinculados, quando houver).
                  </span>
                </label>

                {modo === "info" ? (
                  <>
                    <label className="block text-sm sm:col-span-2">
                      <span className="mb-1 block font-medium">Descrição</span>
                      <textarea
                        rows={3}
                        value={form.descricao || ""}
                        onChange={(e) => setForm({ ...form, descricao: e.target.value })}
                        className="w-full rounded-xl border border-[#e8d9dc] px-3 py-2"
                      />
                    </label>
                    <label className="block text-sm">
                      <span className="mb-1 block font-medium">Selo</span>
                      <input
                        value={form.selo || ""}
                        onChange={(e) => setForm({ ...form, selo: e.target.value })}
                        className="w-full rounded-xl border border-[#e8d9dc] px-3 py-2"
                      />
                    </label>
                    <label className="block text-sm">
                      <span className="mb-1 block font-medium">Condição especial</span>
                      <input
                        value={form.condicao_especial || ""}
                        onChange={(e) => setForm({ ...form, condicao_especial: e.target.value })}
                        className="w-full rounded-xl border border-[#e8d9dc] px-3 py-2"
                        placeholder="Ex.: 10% OFF na primeira sessão"
                      />
                    </label>
                    <label className="block text-sm">
                      <span className="mb-1 block font-medium">Preço original</span>
                      <input
                        value={form.preco_de || ""}
                        onChange={(e) => setForm({ ...form, preco_de: e.target.value || null })}
                        className="w-full rounded-xl border border-[#e8d9dc] px-3 py-2"
                      />
                    </label>
                    <label className="block text-sm">
                      <span className="mb-1 block font-medium">Preço promocional</span>
                      <input
                        value={form.preco_por || ""}
                        onChange={(e) => setForm({ ...form, preco_por: e.target.value || null })}
                        className="w-full rounded-xl border border-[#e8d9dc] px-3 py-2"
                      />
                    </label>
                    <label className="block text-sm sm:col-span-2">
                      <span className="mb-1 block font-medium">Texto do botão</span>
                      <input
                        value={form.botao_texto || ""}
                        onChange={(e) => setForm({ ...form, botao_texto: e.target.value })}
                        className="w-full rounded-xl border border-[#e8d9dc] px-3 py-2"
                      />
                    </label>
                    <label className="block text-sm sm:col-span-2">
                      <span className="mb-1 block font-medium">Benefícios (um por linha)</span>
                      <textarea
                        rows={3}
                        value={beneficiosTxt}
                        onChange={(e) => setBeneficiosTxt(e.target.value)}
                        className="w-full rounded-xl border border-[#e8d9dc] px-3 py-2"
                      />
                    </label>
                  </>
                ) : null}

                <label className="block text-sm">
                  <span className="mb-1 block font-medium">Início da publicação</span>
                  <input
                    type="date"
                    value={form.data_inicio || ""}
                    onChange={(e) => setForm({ ...form, data_inicio: e.target.value || null })}
                    className="w-full rounded-xl border border-[#e8d9dc] px-3 py-2"
                  />
                </label>
                <label className="block text-sm">
                  <span className="mb-1 block font-medium">Término da publicação</span>
                  <input
                    type="date"
                    value={form.data_fim || ""}
                    onChange={(e) => setForm({ ...form, data_fim: e.target.value || null })}
                    className="w-full rounded-xl border border-[#e8d9dc] px-3 py-2"
                  />
                </label>
                <label className="block text-sm">
                  <span className="mb-1 block font-medium">Categoria vinculada (opcional)</span>
                  <select
                    value={form.categoria_slug || ""}
                    onChange={(e) =>
                      setForm({
                        ...form,
                        categoria_slug: e.target.value,
                        procedure_id: e.target.value ? null : form.procedure_id,
                      })
                    }
                    className="w-full rounded-xl border border-[#e8d9dc] px-3 py-2"
                  >
                    <option value="">Nenhuma</option>
                    {cats.map((c) => (
                      <option key={c.slug} value={c.slug}>
                        {c.nome}
                      </option>
                    ))}
                  </select>
                </label>
                <label className="block text-sm">
                  <span className="mb-1 block font-medium">Procedimento vinculado (opcional)</span>
                  <select
                    value={form.procedure_id ?? ""}
                    onChange={(e) =>
                      setForm({
                        ...form,
                        procedure_id: e.target.value ? Number(e.target.value) : null,
                        categoria_slug: e.target.value ? "" : form.categoria_slug,
                      })
                    }
                    className="w-full rounded-xl border border-[#e8d9dc] px-3 py-2"
                  >
                    <option value="">Nenhum</option>
                    {procs.map((p) => (
                      <option key={p.id} value={p.id}>
                        {p.nome}
                      </option>
                    ))}
                  </select>
                  <span className="mt-1 block text-xs text-[#8a6e74]">
                    Com procedimento vinculado, o clique no banner inicia o agendamento já na escolha
                    do profissional. Só categoria: vai para a lista de procedimentos. Sem vínculo:
                    fluxo normal. Se o cliente já estiver agendando, pedimos confirmação. Procedimento
                    tem prioridade se ambos estiverem preenchidos.
                  </span>
                </label>
                <label className="flex items-center gap-2 text-sm sm:col-span-2">
                  <input
                    type="checkbox"
                    checked={Boolean(form.ativo)}
                    onChange={(e) => setForm({ ...form, ativo: e.target.checked })}
                    style={{ accentColor: primary }}
                  />
                  Publicação ativa
                </label>
              </div>

              {previewAberto ? (
                <div>
                  <p className="mb-2 text-sm font-medium text-[#8a6e74]">
                    Pré-visualização no quadro público ({NOVIDADE_BANNER_LABEL})
                  </p>
                  <div className="aspect-[1.28/1] w-full">
                    <NovidadesCarousel
                      itens={[previewItem]}
                      intervaloSegundos={8}
                      primary={primary}
                      fillHeight
                      className="h-full w-full"
                    />
                  </div>
                </div>
              ) : null}
            </div>

            <div className="mt-5 flex justify-end gap-2">
              <button
                type="button"
                onClick={() => setModal(null)}
                className="rounded-full border border-[#e8d9dc] px-4 py-2 text-sm font-medium"
              >
                Cancelar
              </button>
              <button
                type="button"
                disabled={saving}
                onClick={() => void salvar()}
                className="inline-flex items-center gap-2 rounded-full px-5 py-2 text-sm font-semibold text-white disabled:opacity-60"
                style={{ backgroundColor: primary }}
              >
                {saving ? <Loader2 className="h-4 w-4 animate-spin" /> : null}
                Salvar
              </button>
            </div>
          </div>
        </div>
      ) : null}
    </>
  );
}
