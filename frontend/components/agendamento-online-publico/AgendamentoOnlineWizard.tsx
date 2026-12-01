"use client";

import {
  forwardRef,
  useCallback,
  useEffect,
  useMemo,
  useRef,
  useState,
  type CSSProperties,
  type ReactNode,
} from "react";
import { useRouter, useSearchParams } from "next/navigation";
import {
  AlertCircle,
  ArrowLeft,
  Award,
  CalendarCheck,
  CalendarClock,
  CalendarDays,
  CalendarX2,
  Check,
  CheckCircle2,
  ChevronRight,
  Clock,
  ClipboardList,
  Copy,
  FileDown,
  Home,
  Info,
  Loader2,
  Lock,
  MapPin,
  Megaphone,
  Phone,
  Search,
  Share2,
  ShieldCheck,
  Sparkles,
  Stethoscope,
  User,
  XCircle,
} from "lucide-react";
import {
  agendamentoOnlinePublicoApi as api,
  mensagemErroAgendamentoOnline,
  type PublicoCategoria,
  type PublicoCriarResultado,
  type PublicoInfo,
  type PublicoProcedimento,
  type PublicoProfissional,
} from "@/lib/clinica-beleza-api/agendamento-online";
import {
  novidadesPublico,
  type Novidade,
} from "@/lib/clinica-beleza-api/novidades";
import {
  formatarDuracao,
  formatarPrecoBRL,
  mascaraCelular,
  telefoneParaWhatsApp,
} from "@/lib/agendamento-online-format";
import { apenasDigitos, cpfValido, formatCpfCnpj, telefoneInternacionalBr } from "@/lib/format-br";
import {
  isDominioCustomizadoHost,
  pathAgendamentoOnline,
  urlComprovanteAgendamento,
} from "@/lib/dominio-customizado";
import { Calendario, parseYmd } from "./Calendario";
import { HorariosPorPeriodo } from "./HorariosPorPeriodo";
import { NovidadesCarousel } from "./NovidadesCarousel";
import { NOVIDADE_BANNER_ASPECT } from "./novidade-banner";
import { AoDialogo, AoDialogoAtencao, AoDialogoResumo } from "./AoDialogo";

type DialogoAo =
  | { tipo: "cancelar" }
  | { tipo: "reagendar" }
  | { tipo: "prazo" }
  | { tipo: "promocao" }
  | { tipo: "erro"; mensagem: string };

type Step = 0 | 1 | 2 | 3 | 4 | 5 | 6 | 7;

const ROTULOS_PASSOS = [
  { titulo: "Categoria", desc: "Escolha a categoria", icon: Sparkles },
  { titulo: "Procedimento", desc: "Escolha o procedimento", icon: ClipboardList },
  { titulo: "Profissional", desc: "Selecione o profissional", icon: Stethoscope },
  { titulo: "Data e hora", desc: "Escolha a data e o horário", icon: CalendarDays },
  { titulo: "Seus dados", desc: "Informe seus dados", icon: User },
  { titulo: "Confirmação", desc: "Confirme o agendamento", icon: CheckCircle2 },
] as const;

const BENEFICIOS = [
  { icon: ShieldCheck, texto: "Agendamento rápido e seguro" },
  { icon: Lock, texto: "Seus dados protegidos (LGPD)" },
  { icon: Award, texto: "Atendimento com profissionais qualificados" },
] as const;

const HEX = /^#[0-9a-fA-F]{6}$/;

const AVALIACAO_ID = -1;

/** Procedimento sintético para avaliação sem procedimento (sem procedure_id no backend). */
function procedimentoAvaliacao(info?: PublicoInfo | null): PublicoProcedimento {
  const exibir = Boolean(info?.avaliacao_exibir_valor && info?.avaliacao_preco);
  return {
    id: AVALIACAO_ID,
    nome: "Avaliação",
    descricao: "Só a avaliação, sem procedimento — ideal se você ainda não sabe o que precisa.",
    categoria: "",
    duracao_minutos: 0,
    exibir_valor: exibir,
    preco: exibir ? (info?.avaliacao_preco ?? null) : null,
    preco_rotulo: exibir ? undefined : (info?.avaliacao_preco_rotulo || "Sob consulta"),
  };
}

function ehConsultaAvaliacao(p: PublicoProcedimento | null | undefined) {
  return p?.id === AVALIACAO_ID;
}

function rotuloValorAvaliacao(info?: PublicoInfo | null) {
  const p = procedimentoAvaliacao(info);
  if (p.exibir_valor && p.preco) return formatarPrecoBRL(p.preco);
  return p.preco_rotulo || "Sob consulta";
}

function paramProcedimento(p: PublicoProcedimento): number | "avaliacao" {
  return ehConsultaAvaliacao(p) ? "avaliacao" : p.id;
}

function corValida(c: string | undefined, fallback: string) {
  return c && HEX.test(c) ? c : fallback;
}

function iniciais(nome: string) {
  return nome
    .split(/\s+/)
    .filter(Boolean)
    .slice(0, 2)
    .map((p) => p[0]?.toUpperCase())
    .join("");
}

function dataExtenso(ymdStr: string) {
  if (!ymdStr) return "";
  const d = parseYmd(ymdStr);
  const raw = d.toLocaleDateString("pt-BR", {
    weekday: "long",
    day: "numeric",
    month: "long",
    year: "numeric",
  });
  // "sexta-feira, 11 de dezembro de 2026" → "Sexta-feira, 11 de dezembro de 2026"
  // (evita capitalize CSS, que vira "Sexta-Feira")
  if (!raw) return "";
  return raw.charAt(0).toUpperCase() + raw.slice(1);
}

function rotuloPrazoAlteracoes(horas: number) {
  const n = Math.max(0, Math.floor(horas));
  const unidade = n === 1 ? "hora" : "horas";
  return `Alterações permitidas até ${n} ${unidade} antes do atendimento.`;
}

/** Remove traços/artefatos e espaços vazios no início de textos exibidos. */
function textoExibicao(valor?: string | null) {
  const limpo = String(valor || "")
    .replace(/^[\s\-–—_|•·.]+/u, "")
    .replace(/\s+/g, " ")
    .trim();
  return limpo;
}

const primaryBg: CSSProperties = { backgroundColor: "var(--ao-primary)" };
const primaryText: CSSProperties = { color: "var(--ao-primary)" };
const softBg: CSSProperties = { backgroundColor: "color-mix(in srgb, var(--ao-primary) 10%, white)" };

function Card({ children, className = "" }: { children: ReactNode; className?: string }) {
  return <div className={`rounded-3xl border border-pink-100 bg-white p-4 shadow-sm sm:p-5 ${className}`}>{children}</div>;
}

function BotaoPrimario({
  children,
  onClick,
  disabled,
  loading,
  className = "",
  type = "button",
  form,
  style,
}: {
  children: ReactNode;
  onClick?: () => void;
  disabled?: boolean;
  loading?: boolean;
  className?: string;
  type?: "button" | "submit";
  form?: string;
  style?: CSSProperties;
}) {
  return (
    <button
      type={type}
      form={form}
      onClick={onClick}
      disabled={disabled || loading}
      className={`inline-flex min-h-12 w-full items-center justify-center gap-2 rounded-full px-6 text-base font-semibold text-white shadow-md transition hover:opacity-90 disabled:cursor-not-allowed disabled:opacity-50 ${className}`}
      style={{ ...primaryBg, ...style }}
    >
      {loading ? <Loader2 className="h-5 w-5 animate-spin" /> : null}
      {children}
    </button>
  );
}

function Carregando({ texto = "Carregando…" }: { texto?: string }) {
  return (
    <div className="flex items-center justify-center gap-2 py-12 text-sm text-gray-500" role="status">
      <Loader2 className="h-5 w-5 animate-spin" style={primaryText} /> {texto}
    </div>
  );
}

function Aviso({ children, onRetry }: { children: ReactNode; onRetry?: () => void }) {
  return (
    <div className="flex items-start gap-2 rounded-2xl border border-red-200 bg-red-50 p-3 text-sm text-red-700" role="alert">
      <AlertCircle className="mt-0.5 h-4 w-4 shrink-0" />
      <div>
        {children}
        {onRetry ? (
          <button type="button" onClick={onRetry} className="ml-2 font-semibold underline">
            Tentar novamente
          </button>
        ) : null}
      </div>
    </div>
  );
}

export function AgendamentoOnlineWizard({ slug }: { slug: string }) {
  const router = useRouter();
  const searchParams = useSearchParams();
  const tokenConfirmacaoUrl = (searchParams.get("c") || "").trim();
  const [info, setInfo] = useState<PublicoInfo | null>(null);
  const [infoErro, setInfoErro] = useState("");
  const [confirmacaoErro, setConfirmacaoErro] = useState("");
  const [step, setStep] = useState<Step>(0);
  const [protocoloCopiado, setProtocoloCopiado] = useState(false);
  const [baixandoPdf, setBaixandoPdf] = useState(false);
  const confirmacaoTokenRef = useRef("");

  // Dados carregados
  const [categorias, setCategorias] = useState<PublicoCategoria[]>([]);
  const [procs, setProcs] = useState<{ chave: string; itens: PublicoProcedimento[] } | null>(null);
  const [profs, setProfs] = useState<{ procId: number; itens: PublicoProfissional[] } | null>(null);
  const [dias, setDias] = useState<{ chave: string; itens: string[] } | null>(null);
  const [slots, setSlots] = useState<{ chave: string; itens: string[] } | null>(null);
  const [erroPasso, setErroPasso] = useState("");

  // Seleções (preservadas ao voltar)
  const [categoria, setCategoria] = useState<PublicoCategoria | null>(null);
  const [procedimento, setProcedimento] = useState<PublicoProcedimento | null>(null);
  const [profissional, setProfissional] = useState<PublicoProfissional | null>(null);
  const [dia, setDia] = useState("");
  const [hora, setHora] = useState("");
  const [busca, setBusca] = useState("");

  const [cpf, setCpf] = useState("");
  const [nome, setNome] = useState("");
  const [telefone, setTelefone] = useState("");
  const [email, setEmail] = useState("");
  const [nascimento, setNascimento] = useState("");
  const [observacoes, setObservacoes] = useState("");
  const [aceite, setAceite] = useState(false);
  const [errosForm, setErrosForm] = useState<Record<string, string>>({});
  const [buscandoPaciente, setBuscandoPaciente] = useState(false);
  const [statusPaciente, setStatusPaciente] = useState("");
  const [pacienteEncontrado, setPacienteEncontrado] = useState(false);
  const ultimaConsultaRef = useRef("");

  const [enviando, setEnviando] = useState(false);
  const [erroEnvio, setErroEnvio] = useState("");
  const [resultado, setResultado] = useState<PublicoCriarResultado | null>(null);
  const [cancelando, setCancelando] = useState(false);
  const [reagendando, setReagendando] = useState(false);
  const [modoReagendar, setModoReagendar] = useState(false);
  const [erroAcao, setErroAcao] = useState("");
  const [dialogo, setDialogo] = useState<DialogoAo | null>(null);
  const [feedbackAcao, setFeedbackAcao] = useState<"cancelado" | "reagendado" | null>(null);
  const promocaoPendenteRef = useRef<Novidade | undefined>(undefined);
  const [diasReagendar, setDiasReagendar] = useState<string[] | null>(null);
  const [slotsReagendar, setSlotsReagendar] = useState<{ dia: string; itens: string[] } | null>(null);
  const [diaReagendar, setDiaReagendar] = useState("");
  const [horaReagendar, setHoraReagendar] = useState("");
  const [novidades, setNovidades] = useState<Novidade[]>([]);
  const [novidadesIntervalo, setNovidadesIntervalo] = useState(5);
  const [novidadesAtivo, setNovidadesAtivo] = useState(false);
  const [desktop, setDesktop] = useState(false);
  /** Dimensões dos quadros (desktop + novidades), preservando 1,28:1 e preenchendo a janela. */
  const [quadroH, setQuadroH] = useState<number | null>(null);
  const [quadroMaxW, setQuadroMaxW] = useState<number | null>(null);
  const [espacoTopo, setEspacoTopo] = useState(0);
  /** Altura real da janela (px) — evita faixa branca no PWA quando 100dvh subestima. */
  const [viewportPx, setViewportPx] = useState<number | null>(null);

  const topoRef = useRef<HTMLDivElement>(null);
  const headerRef = useRef<HTMLElement>(null);
  const confiancaRef = useRef<HTMLUListElement>(null);
  const mainRef = useRef<HTMLElement>(null);
  const conteudoScrollRef = useRef<HTMLDivElement>(null);
  const horariosRef = useRef<HTMLDivElement>(null);

  const temCategorias = categorias.length > 0;
  const mostrarAvaliacao = Boolean(info?.permitir_consulta_avaliacao);
  const duracaoSelecionada = ehConsultaAvaliacao(procedimento)
    ? (profissional?.tempo_consulta_minutos || procedimento?.duracao_minutos || 0)
    : (procedimento?.duracao_minutos ?? 0);

  /* ----------------------------- Carregamentos ----------------------------- */

  useEffect(() => {
    let vivo = true;
    (async () => {
      try {
        const data = await api.info(slug);
        if (!vivo) return;
        // No domínio próprio o path curto já é /agendamento-online — redirect CNPJ→atalho virava loop.
        const isNumericSlug = /^\d{11,14}$/.test(slug);
        const noHostProprio =
          typeof window !== "undefined" && isDominioCustomizadoHost(window.location.hostname);
        if (isNumericSlug && data.atalho && !noHostProprio) {
          const qs = tokenConfirmacaoUrl ? `?c=${encodeURIComponent(tokenConfirmacaoUrl)}` : "";
          router.replace(
            pathAgendamentoOnline(data.atalho, {
              confirmacaoToken: tokenConfirmacaoUrl || undefined,
            }) || `/loja/${data.atalho}/agendamento-online${qs}`,
          );
          return;
        }
        setInfo(data);
        if (tokenConfirmacaoUrl) {
          try {
            const conf = await api.confirmacao(slug, tokenConfirmacaoUrl);
            if (!vivo) return;
            confirmacaoTokenRef.current = conf.confirmacao_token || tokenConfirmacaoUrl;
            setConfirmacaoErro("");
            setResultado(conf);
            if (conf.date_ymd) setDia(conf.date_ymd);
            if (conf.time) setHora(conf.time);
            setStep(7);
          } catch (err) {
            if (!vivo) return;
            setConfirmacaoErro(
              mensagemErroAgendamentoOnline(
                err,
                "Não foi possível carregar o comprovante deste agendamento.",
              ),
            );
            return;
          }
        }
        if (data.disponivel && !tokenConfirmacaoUrl) {
          try {
            const cats = await api.categorias(slug);
            if (vivo) setCategorias(cats);
          } catch {
            /* sem categorias: vai direto para procedimentos */
          }
          try {
            const nov = await novidadesPublico(slug);
            if (!vivo) return;
            setNovidadesAtivo(Boolean(nov.ativo && nov.itens?.length));
            setNovidades(nov.itens || []);
            setNovidadesIntervalo(nov.intervalo_carrossel || 5);
          } catch {
            /* novidades opcionais */
          }
        }
      } catch (err) {
        if (!vivo) return;
        setInfoErro(mensagemErroAgendamentoOnline(err, "Não foi possível carregar a página de agendamento."));
      }
    })();
    return () => {
      vivo = false;
    };
  }, [router, slug, tokenConfirmacaoUrl]);

  useEffect(() => {
    const mq = window.matchMedia("(min-width: 1024px)");
    const sync = () => setDesktop(mq.matches);
    sync();
    mq.addEventListener("change", sync);
    return () => mq.removeEventListener("change", sync);
  }, []);

  useEffect(() => {
    const digits = apenasDigitos(cpf);
    if (digits.length < 11) {
      ultimaConsultaRef.current = "";
      setPacienteEncontrado(false);
      setStatusPaciente("");
    }
  }, [cpf]);

  const mostrarNovidadesLayout = novidadesAtivo && novidades.length > 0 && step < 7;

  useEffect(() => {
    if (!desktop || !mostrarNovidadesLayout) {
      setQuadroH(null);
      setQuadroMaxW(null);
      setEspacoTopo(0);
      setViewportPx(null);
      return;
    }

    const PAD_TOP = 4;
    const PAD_BOTTOM = 4;
    const GAP_CONFIANCA = 8; // mt-2 da barra de confiança no layout viewport
    const GAP_COLS = 20; // lg:gap-5 — mantém cada quadro em ~1,28:1

    const viewportH = () => {
      // Standalone PWA: 100dvh às vezes fica ~70px menor que a janela real.
      // Preferir o maior valor estável entre innerHeight, visualViewport e clientHeight.
      const vv = window.visualViewport?.height ?? 0;
      const ih = window.innerHeight || 0;
      const ch = document.documentElement?.clientHeight ?? 0;
      return Math.max(260, Math.round(Math.max(vv, ih, ch)));
    };

    const medir = () => {
      const vh = viewportH();
      setViewportPx(vh);

      const headerH = headerRef.current?.getBoundingClientRect().height
        ?? headerRef.current?.offsetHeight
        ?? 72;
      const trustH = confiancaRef.current?.getBoundingClientRect().height
        ?? confiancaRef.current?.offsetHeight
        ?? 44;
      const mainPadX = (() => {
        const w = window.innerWidth;
        if (w >= 1280) return 32;
        if (w >= 1024) return 24;
        return 20;
      })();
      const availW = Math.max(320, window.innerWidth - mainPadX * 2);

      // Área dos quadros = altura útil; largura ideal ≈ 1,28:1 por coluna.
      // Banner: object-fit cover (preenche sem faixas / sem fundo desfocado).
      let h = Math.floor(vh - headerH - PAD_TOP - PAD_BOTTOM - trustH - GAP_CONFIANCA);

      const main = mainRef.current;
      if (main && main.clientHeight > 80) {
        const fromMain = Math.floor(main.clientHeight - trustH - GAP_CONFIANCA - PAD_BOTTOM);
        if (fromMain > 200) h = fromMain;
      }

      h = Math.max(260, h);
      const idealW = h * NOVIDADE_BANNER_ASPECT * 2 + GAP_COLS;
      const maxW = Math.min(availW, Math.round(idealW));
      setQuadroH(h);
      setQuadroMaxW(maxW);
      setEspacoTopo(PAD_TOP);
    };

    medir();
    const t = window.setTimeout(medir, 50);
    const t2 = window.setTimeout(medir, 300);
    const t3 = window.setTimeout(medir, 600);
    const ro = typeof ResizeObserver !== "undefined" ? new ResizeObserver(medir) : null;
    if (headerRef.current) ro?.observe(headerRef.current);
    if (confiancaRef.current) ro?.observe(confiancaRef.current);
    if (mainRef.current) ro?.observe(mainRef.current);
    window.addEventListener("resize", medir);
    window.visualViewport?.addEventListener("resize", medir);
    window.visualViewport?.addEventListener("scroll", medir);
    const mqStandalone = window.matchMedia("(display-mode: standalone)");
    mqStandalone.addEventListener("change", medir);
    return () => {
      window.clearTimeout(t);
      window.clearTimeout(t2);
      window.clearTimeout(t3);
      ro?.disconnect();
      window.removeEventListener("resize", medir);
      window.visualViewport?.removeEventListener("resize", medir);
      window.visualViewport?.removeEventListener("scroll", medir);
      mqStandalone.removeEventListener("change", medir);
    };
  }, [desktop, mostrarNovidadesLayout, step]);

  const chaveProcs = categoria?.slug ?? "";

  const carregarProcs = useCallback(async () => {
    setErroPasso("");
    setProcs(null);
    try {
      const itens = await api.procedimentos(slug, chaveProcs || undefined);
      setProcs({ chave: chaveProcs, itens });
    } catch (err) {
      setErroPasso(mensagemErroAgendamentoOnline(err, "Não foi possível carregar os procedimentos."));
    }
  }, [slug, chaveProcs]);

  useEffect(() => {
    if (step === 2 && (!procs || procs.chave !== chaveProcs)) void carregarProcs();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [step, chaveProcs]);

  const carregarProfs = useCallback(async () => {
    if (!procedimento) return;
    setErroPasso("");
    setProfs(null);
    try {
      const itens = await api.profissionais(slug, paramProcedimento(procedimento));
      setProfs({ procId: procedimento.id, itens });
    } catch (err) {
      setErroPasso(mensagemErroAgendamentoOnline(err, "Não foi possível carregar os profissionais."));
    }
  }, [slug, procedimento]);

  useEffect(() => {
    if (step === 3 && procedimento && (!profs || profs.procId !== procedimento.id)) void carregarProfs();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [step, procedimento?.id]);

  const chaveDias = profissional && procedimento
    ? `${profissional.id}:${paramProcedimento(procedimento)}`
    : "";

  const carregarDias = useCallback(async () => {
    if (!profissional || !procedimento) return;
    setErroPasso("");
    setDias(null);
    try {
      const r = await api.dias(slug, profissional.id, paramProcedimento(procedimento));
      setDias({ chave: chaveDias, itens: r.dias });
    } catch (err) {
      setErroPasso(mensagemErroAgendamentoOnline(err, "Não foi possível carregar as datas."));
    }
  }, [slug, profissional, procedimento, chaveDias]);

  useEffect(() => {
    if (step === 4 && chaveDias && (!dias || dias.chave !== chaveDias)) void carregarDias();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [step, chaveDias]);

  const carregarSlots = useCallback(
    async (diaSel: string) => {
      if (!profissional || !procedimento || !diaSel) return;
      setSlots(null);
      setErroPasso("");
      try {
        const r = await api.slots(slug, profissional.id, paramProcedimento(procedimento), diaSel);
        setSlots({ chave: `${chaveDias}:${diaSel}`, itens: r.slots });
      } catch (err) {
        setErroPasso(mensagemErroAgendamentoOnline(err, "Não foi possível carregar os horários."));
      }
    },
    [slug, profissional, procedimento, chaveDias],
  );

  // Ao voltar ao passo 4 com dia já escolhido, garante os horários carregados.
  useEffect(() => {
    if (step === 4 && dia && (!slots || slots.chave !== `${chaveDias}:${dia}`)) void carregarSlots(dia);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [step, dia, chaveDias]);

  /* ------------------------------- Navegação ------------------------------- */

  const irPara = useCallback((s: Step) => {
    setErroPasso("");
    setStep(s);
    requestAnimationFrame(() => {
      if (conteudoScrollRef.current) {
        conteudoScrollRef.current.scrollTop = 0;
      }
      topoRef.current?.scrollIntoView({ behavior: "smooth", block: "start" });
    });
  }, []);

  const voltar = () => {
    if (step === 3 && ehConsultaAvaliacao(procedimento)) {
      return irPara(temCategorias ? 1 : 2);
    }
    if (step === 2 && !temCategorias) return irPara(0);
    if (step > 0 && step < 7) irPara((step - 1) as Step);
  };

  const escolherCategoria = (c: PublicoCategoria | null) => {
    if ((c?.slug ?? "") !== (categoria?.slug ?? "")) {
      setProcedimento(null);
      setProfissional(null);
      setDia("");
      setHora("");
    }
    setCategoria(c);
    setBusca("");
    irPara(2);
  };

  const escolherConsultaAvaliacao = () => {
    if (!ehConsultaAvaliacao(procedimento)) {
      setProfissional(null);
      setDia("");
      setHora("");
    }
    setCategoria(null);
    setBusca("");
    setProcedimento(procedimentoAvaliacao(info));
    irPara(3);
  };

  const escolherProcedimento = (p: PublicoProcedimento) => {
    if (p.id !== procedimento?.id) {
      setProfissional(null);
      setDia("");
      setHora("");
    }
    setProcedimento(p);
    irPara(3);
  };

  const escolherProfissional = (p: PublicoProfissional) => {
    if (p.id !== profissional?.id) {
      setDia("");
      setHora("");
    }
    setProfissional(p);
    irPara(4);
  };

  const escolherDia = (d: string) => {
    setDia(d);
    setHora("");
    requestAnimationFrame(() => {
      horariosRef.current?.scrollIntoView({ behavior: "smooth", block: "nearest" });
    });
  };

  const buscarCadastroPaciente = useCallback(async (forcar = false) => {
    const cpfDigits = apenasDigitos(cpf);
    const telDigits = apenasDigitos(telefone);
    const temCpf = cpfDigits.length === 11 && cpfValido(cpfDigits);
    const temTel = telDigits.length >= 10;
    const emailLimpo = email.trim();
    // Busca principal por CPF; telefone/e-mail reforçam se o CPF ainda não estiver completo.
    if (!temCpf && !temTel && !emailLimpo) return;

    const chave = `${cpfDigits}|${telDigits}|${emailLimpo.toLowerCase()}`;
    if (!forcar && ultimaConsultaRef.current === chave) return;

    setBuscandoPaciente(true);
    setStatusPaciente("");
    try {
      const paciente = await api.buscarPaciente(slug, {
        ...(temCpf ? { cpf: cpfDigits } : {}),
        ...(temTel ? { telefone: telefoneInternacionalBr(telefone) } : {}),
        ...(emailLimpo ? { email: emailLimpo } : {}),
      });
      ultimaConsultaRef.current = chave;
      if (paciente.found) {
        setPacienteEncontrado(true);
        if (paciente.cpf) setCpf(formatCpfCnpj(paciente.cpf));
        if (paciente.nome) setNome(paciente.nome);
        if (paciente.telefone) setTelefone(mascaraCelular(paciente.telefone));
        if (paciente.email) setEmail(paciente.email);
        if (paciente.data_nascimento) setNascimento(paciente.data_nascimento);
        setStatusPaciente(
          `Cadastro encontrado na clínica: ${paciente.nome || "paciente"}. Confira os dados antes de continuar.`,
        );
      } else {
        setPacienteEncontrado(false);
        setStatusPaciente(
          temCpf
            ? "Cadastro não encontrado com este CPF. Preencha todos os dados para continuar."
            : "Cadastro não encontrado. Informe o CPF ou preencha todos os dados para continuar.",
        );
      }
    } catch (err) {
      setPacienteEncontrado(false);
      setStatusPaciente(mensagemErroAgendamentoOnline(err, "Não foi possível consultar seu cadastro agora."));
    } finally {
      setBuscandoPaciente(false);
    }
  }, [cpf, email, slug, telefone]);

  useEffect(() => {
    const cpfDigits = apenasDigitos(cpf);
    const temCpf = cpfDigits.length === 11 && cpfValido(cpfDigits);
    if (!temCpf) return;
    if (pacienteEncontrado) return;
    const t = window.setTimeout(() => {
      void buscarCadastroPaciente();
    }, 400);
    return () => window.clearTimeout(t);
  }, [buscarCadastroPaciente, cpf, pacienteEncontrado]);

  const validarForm = () => {
    const e: Record<string, string> = {};
    const cpfDigits = apenasDigitos(cpf);
    if (cpfDigits.length !== 11 || !cpfValido(cpfDigits)) e.cpf = "Informe um CPF válido.";
    if (nome.trim().split(/\s+/).filter(Boolean).length < 2) e.nome = "Informe nome e sobrenome.";
    const digitos = apenasDigitos(telefone);
    if (digitos.length < 10) e.telefone = "Informe um celular válido com DDD.";
    if (!email.trim() || !/^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(email.trim())) {
      e.email = "Informe um e-mail válido.";
    }
    if (!nascimento) e.nascimento = "Informe a data de nascimento.";
    if (!aceite) e.aceite = "Aceite os termos para continuar.";
    setErrosForm(e);
    return Object.keys(e).length === 0;
  };

  const confirmar = async () => {
    if (!procedimento || !profissional || !dia || !hora) return;
    setEnviando(true);
    setErroEnvio("");
    try {
      const soAvaliacao = ehConsultaAvaliacao(procedimento);
      const r = await api.criar(slug, {
        cpf: apenasDigitos(cpf),
        nome: nome.trim(),
        telefone: telefoneInternacionalBr(telefone),
        email: email.trim(),
        data_nascimento: nascimento,
        observacoes: observacoes.trim() || undefined,
        professional: profissional.id,
        ...(soAvaliacao
          ? { consulta_avaliacao: true }
          : { procedure: procedimento.id }),
        date_ymd: dia,
        time: hora,
      });
      setFeedbackAcao(null);
      setResultado(r);
      confirmacaoTokenRef.current = r.confirmacao_token || "";
      if (r.confirmacao_token) {
        router.replace(pathAgendamentoOnline(slug, { confirmacaoToken: r.confirmacao_token }));
      }
      irPara(7);
    } catch (err) {
      setErroEnvio(mensagemErroAgendamentoOnline(err, "Não foi possível concluir o agendamento."));
      // O horário pode ter sido ocupado: recarrega para o cliente escolher outro.
      setSlots(null);
      setDias(null);
    } finally {
      setEnviando(false);
    }
  };

  const urlConfirmacao = useMemo(() => {
    const curto = (resultado?.confirmacao_url || "").trim();
    if (curto) return curto;
    const token = confirmacaoTokenRef.current || resultado?.confirmacao_token || "";
    if (typeof window === "undefined" || !token) return "";
    return urlComprovanteAgendamento(slug, token);
  }, [resultado?.confirmacao_token, resultado?.confirmacao_url, slug, step]);

  const textoCompartilharConfirmacao = useMemo(() => {
    if (!resultado) return "";
    const clinica = textoExibicao(resultado.clinica_nome || info?.nome) || "clínica";
    const procedimentoNome = textoExibicao(resultado.procedure_nome || procedimento?.nome) || "—";
    const profissionalNome = textoExibicao(resultado.professional_nome || profissional?.nome) || "—";
    const quando = dia && hora ? textoExibicao(`${dataExtenso(dia)} às ${hora}`) || "—" : "—";
    const rotuloAtendimento = ehConsultaAvaliacao(procedimento)
      || procedimentoNome === "Avaliação"
      || procedimentoNome === "Consulta de avaliação"
      ? "Atendimento"
      : "Procedimento";
    const linhas = [
      `*Agendamento confirmado — ${clinica}*`,
      `${rotuloAtendimento}: ${procedimentoNome}`,
      `Profissional: ${profissionalNome}`,
      `Data e horário: ${quando}`,
      `Protocolo nº ${resultado.numero}`,
    ];
    if (urlConfirmacao) linhas.push("", `Consultar confirmação: ${urlConfirmacao}`);
    return linhas.join("\n");
  }, [dia, hora, info?.nome, procedimento?.nome, profissional?.nome, resultado, urlConfirmacao]);

  const copiarProtocolo = async () => {
    if (!resultado) return;
    const texto = String(resultado.numero);
    let ok = false;
    try {
      await navigator.clipboard.writeText(texto);
      ok = true;
    } catch {
      try {
        const area = document.createElement("textarea");
        area.value = texto;
        area.setAttribute("readonly", "");
        area.style.position = "fixed";
        area.style.left = "-9999px";
        document.body.appendChild(area);
        area.select();
        ok = document.execCommand("copy");
        document.body.removeChild(area);
      } catch {
        ok = false;
      }
    }
    setProtocoloCopiado(ok);
    if (ok) window.setTimeout(() => setProtocoloCopiado(false), 2000);
  };

  const compartilharWhatsAppHref = useMemo(() => {
    if (!textoCompartilharConfirmacao) return "";
    return `https://wa.me/?text=${encodeURIComponent(textoCompartilharConfirmacao)}`;
  }, [textoCompartilharConfirmacao]);

  const aplicarResultadoComprovante = useCallback(
    (r: PublicoCriarResultado) => {
      setResultado(r);
      confirmacaoTokenRef.current = r.confirmacao_token || confirmacaoTokenRef.current;
      if (r.date_ymd) setDia(r.date_ymd);
      if (r.time) setHora(r.time);
      if (r.confirmacao_token) {
        router.replace(pathAgendamentoOnline(slug, { confirmacaoToken: r.confirmacao_token }));
      }
    },
    [router, slug],
  );

  const paramProcReagendar = useMemo((): number | "avaliacao" | null => {
    if (!resultado) return null;
    if (resultado.procedure_id) return resultado.procedure_id;
    if (!resultado.procedure_id && resultado.procedure_nome) return "avaliacao";
    return null;
  }, [resultado]);

  const carregarDiasReagendar = useCallback(async () => {
    if (!resultado?.professional_id || paramProcReagendar == null) return;
    setErroAcao("");
    setDiasReagendar(null);
    setSlotsReagendar(null);
    setDiaReagendar("");
    setHoraReagendar("");
    try {
      const r = await api.dias(slug, resultado.professional_id, paramProcReagendar, resultado.id);
      setDiasReagendar(r.dias);
    } catch (err) {
      setErroAcao(mensagemErroAgendamentoOnline(err, "Não foi possível carregar as datas."));
    }
  }, [paramProcReagendar, resultado, slug]);

  const carregarSlotsReagendar = useCallback(
    async (diaSel: string) => {
      if (!resultado?.professional_id || paramProcReagendar == null || !diaSel) return;
      setSlotsReagendar(null);
      setErroAcao("");
      try {
        const r = await api.slots(
          slug,
          resultado.professional_id,
          paramProcReagendar,
          diaSel,
          resultado.id,
        );
        setSlotsReagendar({ dia: diaSel, itens: r.slots });
      } catch (err) {
        setErroAcao(mensagemErroAgendamentoOnline(err, "Não foi possível carregar os horários."));
      }
    },
    [paramProcReagendar, resultado, slug],
  );

  const abrirReagendar = () => {
    if (!resultado) return;
    if (!resultado.pode_reagendar) {
      setDialogo({ tipo: "prazo" });
      return;
    }
    setModoReagendar(true);
    setErroAcao("");
    void carregarDiasReagendar();
  };

  const solicitarCancelamento = () => {
    if (!resultado || resultado.status === "CANCELLED" || cancelando) return;
    if (!resultado.pode_cancelar) {
      setDialogo({ tipo: "prazo" });
      return;
    }
    setDialogo({ tipo: "cancelar" });
  };

  const executarCancelamento = async () => {
    const token = confirmacaoTokenRef.current || resultado?.confirmacao_token || "";
    if (!token || !resultado?.pode_cancelar || cancelando) return;
    setCancelando(true);
    setErroAcao("");
    try {
      const r = await api.cancelar(slug, token);
      setModoReagendar(false);
      setDialogo(null);
      setFeedbackAcao("cancelado");
      aplicarResultadoComprovante(r);
    } catch (err) {
      setDialogo({
        tipo: "erro",
        mensagem: mensagemErroAgendamentoOnline(err, "Não foi possível cancelar. Seu agendamento permanece ativo."),
      });
    } finally {
      setCancelando(false);
    }
  };

  const baixarComprovantePdf = async () => {
    const token = confirmacaoTokenRef.current || resultado?.confirmacao_token || "";
    if (!token || !resultado || resultado.status === "CANCELLED") return;
    setBaixandoPdf(true);
    setErroAcao("");
    try {
      const blob = await api.baixarComprovantePdf(slug, token);
      const url = URL.createObjectURL(blob);
      const a = document.createElement("a");
      a.href = url;
      a.download = `comprovante-agendamento-${resultado.numero}.pdf`;
      document.body.appendChild(a);
      a.click();
      a.remove();
      URL.revokeObjectURL(url);
    } catch (err) {
      setErroAcao(mensagemErroAgendamentoOnline(err, "Não foi possível baixar o comprovante em PDF."));
    } finally {
      setBaixandoPdf(false);
    }
  };

  const solicitarConfirmacaoReagendamento = () => {
    if (!resultado?.pode_reagendar || !diaReagendar || !horaReagendar || reagendando) return;
    setDialogo({ tipo: "reagendar" });
  };

  const executarReagendamento = async () => {
    const token = confirmacaoTokenRef.current || resultado?.confirmacao_token || "";
    if (!token || !diaReagendar || !horaReagendar || reagendando) return;
    setReagendando(true);
    setErroAcao("");
    try {
      const r = await api.reagendar(slug, token, { date_ymd: diaReagendar, time: horaReagendar });
      setModoReagendar(false);
      setDialogo(null);
      setFeedbackAcao("reagendado");
      setDiaReagendar("");
      setHoraReagendar("");
      setDiasReagendar(null);
      setSlotsReagendar(null);
      aplicarResultadoComprovante(r);
    } catch (err) {
      setDialogo({
        tipo: "erro",
        mensagem: mensagemErroAgendamentoOnline(
          err,
          "Não foi possível reagendar. Seu horário original foi mantido.",
        ),
      });
    } finally {
      setReagendando(false);
    }
  };

  const reiniciar = () => {
    setCategoria(null);
    setProcedimento(null);
    setProfissional(null);
    setDia("");
    setHora("");
    setBusca("");
    setCpf("");
    setNome("");
    setTelefone("");
    setEmail("");
    setNascimento("");
    setAceite(false);
    setStatusPaciente("");
    setPacienteEncontrado(false);
    ultimaConsultaRef.current = "";
    confirmacaoTokenRef.current = "";
    setProtocoloCopiado(false);
    setBaixandoPdf(false);
    setObservacoes("");
    setResultado(null);
    setErroEnvio("");
    setErroAcao("");
    setDialogo(null);
    setFeedbackAcao(null);
    promocaoPendenteRef.current = undefined;
    setModoReagendar(false);
    setDiasReagendar(null);
    setSlotsReagendar(null);
    setDiaReagendar("");
    setHoraReagendar("");
    setDias(null);
    setSlots(null);
    router.replace(pathAgendamentoOnline(slug));
    irPara(0);
  };

  /* -------------------------------- Derivados ------------------------------- */

  const primaria = corValida(info?.cor_primaria, "#EC4899");
  const secundaria = corValida(info?.cor_secundaria, "#DB2777");

  const rootStyle = {
    "--ao-primary": primaria,
    "--ao-secondary": secundaria,
  } as CSSProperties;

  const procsFiltrados = useMemo(() => {
    const q = busca.trim().toLowerCase();
    const itens = procs?.itens ?? [];
    return q ? itens.filter((p) => p.nome.toLowerCase().includes(q) || p.descricao?.toLowerCase().includes(q)) : itens;
  }, [procs, busca]);

  const whatsappNumero =
    info?.botao_whatsapp_ativo === false
      ? ""
      : telefoneParaWhatsApp(info?.whatsapp || info?.telefone);
  const whatsappHref = whatsappNumero
    ? `https://wa.me/${whatsappNumero}?text=${encodeURIComponent(`Olá! Preciso de ajuda com o agendamento online de ${info?.nome ?? "sua clínica"}.`)}`
    : "";

  /* --------------------------------- Estados -------------------------------- */

  if (!info && !infoErro) {
    return (
      <div className="flex min-h-[100dvh] items-center justify-center bg-pink-50/50">
        <Carregando texto="Carregando agendamento…" />
      </div>
    );
  }

  if (confirmacaoErro && info?.disponivel) {
    const whatsappContato =
      info.botao_whatsapp_ativo === false
        ? ""
        : telefoneParaWhatsApp(info.whatsapp || info.telefone);
    return (
      <TelaEstadoPublico
        info={info}
        rootStyle={rootStyle}
        icon={AlertCircle}
        titulo="Agendamento indisponível"
        mensagem={confirmacaoErro}
        acoes={
          <>
            {whatsappContato ? (
              <a
                href={`https://wa.me/${whatsappContato}?text=${encodeURIComponent(`Olá! Abri o link do agendamento em ${info.nome || "sua clínica"}, mas ele não está mais disponível.`)}`}
                target="_blank"
                rel="noopener noreferrer"
                className="inline-flex min-h-12 items-center justify-center gap-2 rounded-full px-6 text-sm font-semibold text-white"
                style={primaryBg}
              >
                <Phone className="h-4 w-4" /> Falar com a clínica
              </a>
            ) : null}
            <button
              type="button"
              onClick={() => {
                setConfirmacaoErro("");
                confirmacaoTokenRef.current = "";
                setResultado(null);
                router.replace(pathAgendamentoOnline(slug));
                setStep(0);
              }}
              className="inline-flex min-h-12 items-center justify-center gap-2 rounded-full border border-pink-200 bg-white px-6 text-sm font-semibold text-gray-700"
            >
              Fazer novo agendamento
            </button>
          </>
        }
      />
    );
  }

  if (infoErro || !info?.disponivel) {
    const contatoIndisponivel =
      info?.botao_whatsapp_ativo === false
        ? ""
        : telefoneParaWhatsApp(info?.whatsapp || info?.telefone);
    return (
      <TelaEstadoPublico
        info={info}
        rootStyle={rootStyle}
        icon={CalendarDays}
        titulo="Agendamento indisponível"
        mensagem={infoErro || info?.error || "O agendamento online está temporariamente indisponível."}
        acoes={
          contatoIndisponivel ? (
            <a
              href={`https://wa.me/${contatoIndisponivel}`}
              className="inline-flex min-h-12 items-center justify-center gap-2 rounded-full px-6 text-sm font-semibold text-white"
              style={primaryBg}
            >
              <Phone className="h-4 w-4" /> Falar com a clínica
            </a>
          ) : null
        }
      />
    );
  }

  const nomeClinica = info.nome || "Clínica";

  /* --------------------------------- Layout --------------------------------- */

  const iniciar = () => irPara(temCategorias ? 1 : 2);

  const aplicarPromocaoNovidade = (item?: Novidade) => {
    if (!item || item.botao_url) {
      iniciar();
      return;
    }
    const destinoProcId = item.procedure_id || null;
    const destinoCat = (item.categoria_slug || "").trim();
    if (!destinoProcId && !destinoCat) {
      iniciar();
      return;
    }
    const mudaria =
      (destinoProcId && procedimento?.id !== destinoProcId) ||
      (!destinoProcId && destinoCat && (categoria?.slug || "") !== destinoCat);
    if (step > 0 && mudaria) {
      promocaoPendenteRef.current = item;
      setDialogo({ tipo: "promocao" });
      return;
    }
    void executarPromocaoNovidade(item);
  };

  const executarPromocaoNovidade = async (item: Novidade) => {
    const destinoProcId = item.procedure_id || null;
    const destinoCat = (item.categoria_slug || "").trim();
    if (!destinoProcId && !destinoCat) {
      iniciar();
      return;
    }

    setErroPasso("");
    try {
      if (destinoProcId) {
        const lista = await api.procedimentos(slug, undefined);
        const proc = lista.find((p) => p.id === destinoProcId);
        if (!proc) {
          iniciar();
          return;
        }
        const cat =
          categorias.find((c) => c.slug === proc.categoria) ||
          (proc.categoria
            ? ({ slug: proc.categoria, nome: proc.categoria, cor: "", quantidade: 0 } as PublicoCategoria)
            : null);
        setCategoria(cat);
        setProcedimento(proc);
        setProfissional(null);
        setDia("");
        setHora("");
        setBusca("");
        setProcs({
          chave: cat?.slug ?? "",
          itens: lista.filter((p) => !cat || p.categoria === cat.slug),
        });
        irPara(3);
        return;
      }
      const cat = categorias.find((c) => c.slug === destinoCat);
      if (!cat) {
        iniciar();
        return;
      }
      setCategoria(cat);
      setProcedimento(null);
      setProfissional(null);
      setDia("");
      setHora("");
      setBusca("");
      irPara(2);
    } catch {
      iniciar();
    }
  };

  const mostrarNovidades = mostrarNovidadesLayout;
  const layoutViewport = Boolean(desktop && mostrarNovidades && quadroH);
  const quadroStyle: CSSProperties | undefined = layoutViewport
    ? { height: quadroH! }
    : mostrarNovidades && desktop
      ? { aspectRatio: `${NOVIDADE_BANNER_ASPECT} / 1` }
      : undefined;

  return (
    <div
      className={`relative flex flex-col overflow-x-hidden bg-[radial-gradient(120%_80%_at_10%_-10%,#fce7f3_0%,#fff5f8_35%,#ffffff_70%)] text-gray-900 ${
        layoutViewport ? "overflow-y-hidden" : "min-h-dvh"
      }`}
      style={{
        ...rootStyle,
        ...(layoutViewport
          ? {
              height: viewportPx ? `${viewportPx}px` : "100dvh",
              maxHeight: viewportPx ? `${viewportPx}px` : "100dvh",
              minHeight: viewportPx ? `${viewportPx}px` : "100dvh",
            }
          : undefined),
      }}
    >
      <FundoOndas />
      <div ref={topoRef} />
      <CabecalhoPublico
        ref={headerRef}
        info={info}
        nome={nomeClinica}
        whatsappHref={whatsappHref}
        step={step}
        hasNovidades={novidadesAtivo && novidades.length > 0}
        onInicio={() => irPara(0)}
        onAgendar={iniciar}
        onVoltar={voltar}
      />

      <main
        ref={mainRef}
        className={`relative z-[1] flex w-full min-h-0 flex-1 flex-col px-3 sm:px-5 lg:px-6 xl:px-8 ${
          layoutViewport
            ? "justify-between pb-1"
            : step === 7
              ? "pb-3 pt-1 sm:pb-4 sm:pt-2"
              : "pb-8 pt-2 sm:pt-3"
        }`}
        style={layoutViewport ? { paddingTop: espacoTopo || 4 } : undefined}
      >
        {step >= 0 && step <= 6 ? (
          <div
            className={`grid gap-4 lg:items-stretch lg:gap-5 ${
              mostrarNovidades ? "lg:grid-cols-2" : "mx-auto max-w-4xl"
            } ${layoutViewport ? "mx-auto min-h-0 w-full flex-1" : ""}`}
            style={
              layoutViewport && quadroH
                ? { height: quadroH, maxHeight: quadroH, maxWidth: quadroMaxW ?? undefined }
                : undefined
            }
          >
            <div className="order-1 flex min-w-0 flex-col" style={quadroStyle}>
              {step === 0 ? (
                <Boas info={info} onIniciar={iniciar} />
              ) : (
                <div className="flex h-full min-h-0 flex-col overflow-hidden rounded-[1.5rem] border border-pink-100 bg-white/95 shadow-sm">
                  <div className="shrink-0 border-b border-pink-50 px-4 pt-4 sm:px-5 sm:pt-5">
                    <StepperPassos step={step} />
                  </div>
                  <div
                    ref={conteudoScrollRef}
                    className="min-h-0 flex-1 overflow-y-auto px-4 py-3 pb-5 sm:px-5 [scrollbar-width:thin]"
                  >
                  {step === 1 && (
          <Secao titulo="Escolha uma categoria" desc="Que tipo de atendimento você procura?">
            {mostrarAvaliacao ? (
              <button
                type="button"
                onClick={escolherConsultaAvaliacao}
                className={`mb-3 flex w-full items-center gap-3 rounded-3xl border bg-white p-4 text-left shadow-sm transition hover:shadow-md ${
                  ehConsultaAvaliacao(procedimento) ? "border-2" : "border-pink-100"
                }`}
                style={ehConsultaAvaliacao(procedimento) ? { borderColor: "var(--ao-primary)" } : undefined}
              >
                <span className="flex h-12 w-12 shrink-0 items-center justify-center rounded-2xl" style={softBg}>
                  <Stethoscope className="h-6 w-6" style={primaryText} />
                </span>
                <span className="min-w-0 flex-1">
                  <span className="block font-semibold">Avaliação</span>
                  <span className="text-xs text-gray-500">Sem procedimento — só a avaliação</span>
                </span>
                <span className="shrink-0 text-sm font-bold" style={primaryText}>
                  {rotuloValorAvaliacao(info)}
                </span>
              </button>
            ) : null}
            <div className="grid gap-3 sm:grid-cols-2">
              {categorias.map((c) => {
                const ativo = categoria?.slug === c.slug;
                return (
                  <button
                    key={c.slug}
                    type="button"
                    onClick={() => escolherCategoria(c)}
                    className={`group flex items-center gap-3 rounded-3xl border bg-white p-4 text-left shadow-sm transition hover:shadow-md ${
                      ativo ? "border-2" : "border-pink-100"
                    }`}
                    style={ativo ? { borderColor: "var(--ao-primary)" } : undefined}
                  >
                    <span className="flex h-12 w-12 shrink-0 items-center justify-center rounded-2xl" style={softBg}>
                      <Sparkles className="h-6 w-6" style={primaryText} />
                    </span>
                    <span className="min-w-0 flex-1">
                      <span className="block truncate font-semibold">{c.nome}</span>
                      <span className="text-xs text-gray-500">
                        {c.quantidade} {c.quantidade === 1 ? "procedimento" : "procedimentos"}
                      </span>
                    </span>
                    <ChevronRight className="h-5 w-5 text-gray-400 group-hover:translate-x-0.5" />
                  </button>
                );
              })}
            </div>
            <button
              type="button"
              onClick={() => escolherCategoria(null)}
              className="mt-4 w-full rounded-full border border-pink-200 bg-white py-3 text-sm font-semibold"
              style={primaryText}
            >
              Ver todos os procedimentos
            </button>
          </Secao>
        )}

        {step === 2 && (
          <Secao
            titulo="Escolha o procedimento"
            desc={categoria ? `Categoria: ${categoria.nome}` : "Todos os procedimentos disponíveis"}
          >
            {mostrarAvaliacao && !categoria ? (
              <button
                type="button"
                onClick={escolherConsultaAvaliacao}
                className={`mb-3 w-full rounded-3xl border bg-white p-4 text-left shadow-sm transition hover:shadow-md ${
                  ehConsultaAvaliacao(procedimento) ? "border-2" : "border-pink-100"
                }`}
                style={ehConsultaAvaliacao(procedimento) ? { borderColor: "var(--ao-primary)" } : undefined}
              >
                <div className="flex items-start justify-between gap-3">
                  <div className="min-w-0">
                    <p className="font-semibold">Avaliação</p>
                    <p className="mt-0.5 line-clamp-2 text-xs text-gray-500">
                      {procedimentoAvaliacao(info).descricao}
                    </p>
                  </div>
                  <p className="shrink-0 text-sm font-bold" style={primaryText}>
                    {rotuloValorAvaliacao(info)}
                  </p>
                </div>
              </button>
            ) : null}
            <div className="relative mb-4">
              <Search className="pointer-events-none absolute left-3.5 top-1/2 h-4 w-4 -translate-y-1/2 text-gray-400" />
              <input
                value={busca}
                onChange={(e) => setBusca(e.target.value)}
                placeholder="Buscar procedimento…"
                aria-label="Buscar procedimento"
                className="w-full rounded-full border border-pink-100 bg-white py-3 pl-10 pr-4 text-sm shadow-sm outline-none focus:ring-2 focus:ring-pink-200"
              />
            </div>
            {erroPasso ? (
              <Aviso onRetry={carregarProcs}>{erroPasso}</Aviso>
            ) : !procs ? (
              <Carregando />
            ) : procsFiltrados.length === 0 ? (
              <p className="py-10 text-center text-sm text-gray-500">Nenhum procedimento encontrado.</p>
            ) : (
              <ul className="space-y-3">
                {procsFiltrados.map((p) => {
                  const ativo = procedimento?.id === p.id;
                  return (
                    <li key={p.id}>
                      <button
                        type="button"
                        onClick={() => escolherProcedimento(p)}
                        className={`w-full rounded-3xl border bg-white p-4 text-left shadow-sm transition hover:shadow-md ${
                          ativo ? "border-2" : "border-pink-100"
                        }`}
                        style={ativo ? { borderColor: "var(--ao-primary)" } : undefined}
                      >
                        <div className="flex items-start justify-between gap-3">
                          <div className="min-w-0">
                            <p className="font-semibold">{p.nome}</p>
                            {p.descricao ? <p className="mt-0.5 line-clamp-2 text-xs text-gray-500">{p.descricao}</p> : null}
                            <p className="mt-2 inline-flex items-center gap-1 text-xs text-gray-600">
                              <Clock className="h-3.5 w-3.5" /> {formatarDuracao(p.duracao_minutos)}
                            </p>
                          </div>
                          <p className="shrink-0 text-sm font-bold" style={primaryText}>
                            {p.exibir_valor && p.preco ? formatarPrecoBRL(p.preco) : p.preco_rotulo || "Sob consulta"}
                          </p>
                        </div>
                      </button>
                    </li>
                  );
                })}
              </ul>
            )}
          </Secao>
        )}

        {step === 3 && (
          <Secao titulo="Escolha o profissional" desc={procedimento?.nome}>
            {erroPasso ? (
              <Aviso onRetry={carregarProfs}>{erroPasso}</Aviso>
            ) : !profs ? (
              <Carregando />
            ) : profs.itens.length === 0 ? (
              <p className="py-10 text-center text-sm text-gray-500">
                {ehConsultaAvaliacao(procedimento)
                  ? "Nenhum profissional liberado para agendamento online no momento."
                  : "Nenhum profissional disponível para este procedimento no momento."}
              </p>
            ) : (
              <ul className="grid gap-3 sm:grid-cols-2">
                {profs.itens.map((p) => {
                  const ativo = profissional?.id === p.id;
                  return (
                    <li key={p.id}>
                      <button
                        type="button"
                        onClick={() => escolherProfissional(p)}
                        className={`flex w-full items-center gap-4 rounded-3xl border bg-white p-4 text-left shadow-sm transition hover:shadow-md ${
                          ativo ? "border-2" : "border-pink-100"
                        }`}
                        style={ativo ? { borderColor: "var(--ao-primary)" } : undefined}
                      >
                        <Avatar nome={p.nome} url={p.foto_url} size={64} />
                        <span className="min-w-0">
                          <span className="block font-semibold">{p.nome}</span>
                          {p.especialidade ? <span className="block text-xs text-gray-500">{p.especialidade}</span> : null}
                        </span>
                      </button>
                    </li>
                  );
                })}
              </ul>
            )}
          </Secao>
        )}

        {step === 4 && (
          <Secao titulo="Escolha data e horário" desc={`${procedimento?.nome ?? ""} · ${profissional?.nome ?? ""}`}>
            {erroPasso && !dias ? (
              <Aviso onRetry={carregarDias}>{erroPasso}</Aviso>
            ) : !dias ? (
              <Carregando />
            ) : dias.itens.length === 0 ? (
              <p className="py-8 text-center text-sm text-gray-500">
                Não há horários livres para este profissional no período. Tente outro profissional.
              </p>
            ) : (
              <div className="space-y-4">
                <Calendario diasDisponiveis={dias.itens} selecionado={dia} onSelect={escolherDia} />
                {dia ? (
                  <div
                    ref={horariosRef}
                    className="overflow-hidden rounded-3xl border border-pink-100 bg-white shadow-[0_10px_28px_-16px_rgba(190,24,93,0.22)]"
                  >
                    <div
                      className="flex flex-wrap items-center justify-between gap-2 border-b border-pink-50 px-4 py-3 sm:px-5"
                      style={{
                        background:
                          "linear-gradient(135deg, color-mix(in srgb, var(--ao-primary) 8%, white) 0%, white 100%)",
                      }}
                    >
                      <div className="min-w-0">
                        <p className="text-[11px] font-semibold uppercase tracking-wide text-gray-400">
                          Dia selecionado
                        </p>
                        <p className="truncate text-sm font-bold capitalize text-gray-900 sm:text-base">
                          {dataExtenso(dia)}
                        </p>
                      </div>
                      {slots && slots.chave === `${chaveDias}:${dia}` && slots.itens.length > 0 ? (
                        <span
                          className="shrink-0 rounded-full px-3 py-1 text-xs font-semibold"
                          style={{ ...softBg, ...primaryText }}
                        >
                          {slots.itens.length}{" "}
                          {slots.itens.length === 1 ? "horário" : "horários"}
                        </span>
                      ) : null}
                    </div>
                    <div className="p-4 sm:p-5">
                      {erroPasso ? (
                        <Aviso onRetry={() => carregarSlots(dia)}>{erroPasso}</Aviso>
                      ) : !slots || slots.chave !== `${chaveDias}:${dia}` ? (
                        <Carregando texto="Buscando horários…" />
                      ) : slots.itens.length === 0 ? (
                        <p className="text-sm text-gray-500">
                          Sem horários livres neste dia. Escolha outra data.
                        </p>
                      ) : (
                        <HorariosPorPeriodo
                          itens={slots.itens}
                          selecionado={hora}
                          onSelect={setHora}
                          primaryBg={primaryBg}
                          primaryText={primaryText}
                          softBg={softBg}
                        />
                      )}
                    </div>
                    {dia && hora ? (
                      <div className="border-t border-pink-50 px-4 py-3 sm:px-5">
                        <p className="text-center text-sm text-gray-600">
                          <span className="font-semibold text-gray-900 capitalize">
                            {dataExtenso(dia)}
                          </span>
                          {" · "}
                          <span className="font-bold" style={primaryText}>
                            {hora}
                          </span>
                        </p>
                      </div>
                    ) : null}
                  </div>
                ) : (
                  <p className="rounded-2xl border border-dashed border-pink-200 bg-pink-50/40 px-4 py-6 text-center text-sm text-gray-500">
                    Toque em um dia destacado no calendário para ver os horários.
                  </p>
                )}
              </div>
            )}
          </Secao>
        )}

        {step === 5 && (
          <Secao titulo="Seus dados" desc="Usaremos para confirmar seu agendamento.">
            <form
              id="ao-form-dados"
              noValidate
              onSubmit={(e) => {
                e.preventDefault();
                if (validarForm()) irPara(6);
              }}
              className="space-y-4"
            >
              <Card className="space-y-4">
                <div className="grid gap-4 md:grid-cols-2">
                  <Campo label="CPF *" erro={errosForm.cpf}>
                    <input
                      value={cpf}
                      onChange={(e) => {
                        setPacienteEncontrado(false);
                        setCpf(formatCpfCnpj(e.target.value));
                      }}
                      onBlur={() => void buscarCadastroPaciente(true)}
                      inputMode="numeric"
                      autoComplete="off"
                      className={inputCls}
                      placeholder="000.000.000-00"
                    />
                  </Campo>
                  <Campo label="Data de nascimento *" erro={errosForm.nascimento}>
                    <input
                      type="date"
                      value={nascimento}
                      max={new Date().toISOString().slice(0, 10)}
                      onChange={(e) => setNascimento(e.target.value)}
                      autoComplete="bday"
                      className={inputCls}
                    />
                  </Campo>
                  <div className="md:col-span-2">
                    <Campo label="Nome completo *" erro={errosForm.nome}>
                      <input
                        value={nome}
                        onChange={(e) => setNome(e.target.value)}
                        onBlur={() => void buscarCadastroPaciente()}
                        autoComplete="name"
                        className={inputCls}
                        placeholder="Maria Silva"
                      />
                    </Campo>
                  </div>
                  <Campo label="Celular (WhatsApp) *" erro={errosForm.telefone}>
                    <input
                      value={telefone}
                      onChange={(e) => setTelefone(mascaraCelular(e.target.value))}
                      onBlur={() => void buscarCadastroPaciente()}
                      inputMode="tel"
                      autoComplete="tel"
                      className={inputCls}
                      placeholder="(11) 99999-8888"
                    />
                  </Campo>
                  <Campo label="E-mail *" erro={errosForm.email}>
                    <input
                      type="email"
                      value={email}
                      onChange={(e) => setEmail(e.target.value)}
                      onBlur={() => void buscarCadastroPaciente()}
                      autoComplete="email"
                      className={inputCls}
                      placeholder="voce@email.com"
                    />
                  </Campo>
                  <div className="md:col-span-2">
                    <p className="text-xs text-gray-500">
                      Informe o CPF para localizar seu cadastro na clínica. Todos os campos com * são
                      obrigatórios para concluir o agendamento.
                    </p>
                    {buscandoPaciente ? (
                      <p className="mt-1 text-xs text-gray-500">Consultando cadastro na clínica...</p>
                    ) : null}
                    {!buscandoPaciente && statusPaciente ? (
                      <p
                        className={`mt-1 text-xs ${
                          statusPaciente.startsWith("Cadastro encontrado")
                            ? "font-medium text-emerald-700"
                            : "text-gray-600"
                        }`}
                      >
                        {statusPaciente}
                      </p>
                    ) : null}
                  </div>
                  <div className="md:col-span-2">
                    <Campo label="Observações (opcional)">
                      <textarea
                        rows={3}
                        value={observacoes}
                        onChange={(e) => setObservacoes(e.target.value)}
                        className={inputCls}
                        placeholder="Alguma informação que devemos saber?"
                      />
                    </Campo>
                  </div>
                </div>
              </Card>

              <Card>
                <label className="flex cursor-pointer items-start gap-3 text-sm text-gray-700">
                  <input
                    type="checkbox"
                    checked={aceite}
                    onChange={(e) => setAceite(e.target.checked)}
                    className="mt-0.5 h-4 w-4"
                    style={{ accentColor: "var(--ao-primary)" }}
                  />
                  <span>
                    Autorizo o uso dos meus dados para fins de agendamento e contato pela clínica.
                  </span>
                </label>
                {errosForm.aceite ? <p className="mt-1 text-xs text-red-600">{errosForm.aceite}</p> : null}
                {info.politica_privacidade ? (
                  <details className="mt-3 text-xs text-gray-600">
                    <summary className="cursor-pointer font-medium" style={primaryText}>
                      Política de privacidade
                    </summary>
                    <p className="mt-2 whitespace-pre-line">{info.politica_privacidade}</p>
                  </details>
                ) : null}
              </Card>

            </form>
          </Secao>
        )}

        {step === 6 && (
          <Secao titulo="Revise e confirme" desc="Confira se está tudo certo antes de finalizar.">
            <Card className="space-y-4">
              <Linha
                icon={Sparkles}
                rotulo={ehConsultaAvaliacao(procedimento) ? "Atendimento" : "Procedimento"}
                valor={procedimento?.nome}
                extra={duracaoSelecionada ? formatarDuracao(duracaoSelecionada) : undefined}
              />
              <Linha icon={Stethoscope} rotulo="Profissional" valor={profissional?.nome} extra={profissional?.especialidade} />
              <Linha icon={CalendarCheck} rotulo="Data e horário" valor={`${dataExtenso(dia)} às ${hora}`} capitalize />
              {procedimento?.exibir_valor && procedimento.preco ? (
                <Linha icon={ClipboardList} rotulo="Valor" valor={formatarPrecoBRL(procedimento.preco)} />
              ) : null}
              <hr className="border-pink-100" />
              <Linha icon={User} rotulo="Paciente" valor={nome} extra={[telefone, email].filter(Boolean).join(" · ")} />
              {info.endereco ? <Linha icon={MapPin} rotulo="Local" valor={info.endereco} /> : null}
            </Card>
            {info.modo_confirmacao === "secretaria" ? (
              <p className="mt-3 rounded-2xl bg-amber-50 p-3 text-xs text-amber-800">
                Seu pedido será analisado pela clínica. Você receberá a confirmação em breve.
              </p>
            ) : null}
            {erroEnvio ? (
              <div className="mt-3 space-y-2">
                <Aviso>{erroEnvio}</Aviso>
                <button
                  type="button"
                  onClick={() => {
                    setHora("");
                    setErroEnvio("");
                    irPara(4);
                  }}
                  className="w-full rounded-full border border-pink-200 bg-white py-3 text-sm font-semibold"
                  style={primaryText}
                >
                  Escolher outro horário
                </button>
              </div>
            ) : null}
          </Secao>
        )}
                  </div>
                  <div className="shrink-0 bg-white/95 px-4 pb-4 pt-3 sm:px-5 sm:pb-5">
                    {step >= 1 && step <= 3 ? <NavEtapa onVoltar={voltar} /> : null}
                    {step === 4 ? (
                      <NavEtapa onVoltar={voltar}>
                        <BotaoPrimario disabled={!dia || !hora} onClick={() => irPara(5)}>
                          Continuar
                        </BotaoPrimario>
                      </NavEtapa>
                    ) : null}
                    {step === 5 ? (
                      <NavEtapa onVoltar={voltar}>
                        <BotaoPrimario type="submit" form="ao-form-dados">
                          Revisar agendamento
                        </BotaoPrimario>
                      </NavEtapa>
                    ) : null}
                    {step === 6 ? (
                      <NavEtapa onVoltar={voltar}>
                        <BotaoPrimario onClick={confirmar} loading={enviando}>
                          Confirmar agendamento
                        </BotaoPrimario>
                      </NavEtapa>
                    ) : null}
                  </div>
                </div>
              )}
            </div>
            {mostrarNovidades && desktop ? (
              <div
                className="order-2 relative hidden min-w-0 overflow-hidden rounded-[1.5rem] shadow-[0_16px_44px_-20px_rgba(0,0,0,0.35)] ring-1 ring-black/5 lg:block"
                style={quadroStyle ?? { aspectRatio: `${NOVIDADE_BANNER_ASPECT} / 1` }}
              >
                <div className="absolute inset-0">
                  <NovidadesCarousel
                    itens={novidades}
                    intervaloSegundos={novidadesIntervalo}
                    primary={primaria}
                    onAgendar={(item) => void aplicarPromocaoNovidade(item)}
                    fillHeight
                    className="h-full w-full"
                    framed
                  />
                </div>
              </div>
            ) : null}
          </div>
        ) : null}

        {mostrarNovidades && !desktop ? (
          <div className="mx-auto mt-3 w-full max-w-4xl lg:hidden">
            <NovidadesCarousel
              itens={novidades}
              intervaloSegundos={novidadesIntervalo}
              primary={primaria}
              onAgendar={(item) => void aplicarPromocaoNovidade(item)}
              className="w-full"
            />
          </div>
        ) : null}

        {step < 7 ? (
          <BarraConfianca
            ref={confiancaRef}
            className={layoutViewport ? "mt-2 shrink-0" : undefined}
          />
        ) : null}

        {step === 7 && resultado && (
          <div className="flex min-h-0 flex-1 flex-col">
            <div className="mx-auto flex w-full max-w-5xl min-h-0 flex-1 flex-col justify-center gap-2 py-2 sm:gap-2.5 sm:py-2.5">
            <div className="overflow-hidden rounded-[1.5rem] border border-pink-100 bg-white/95 shadow-[0_14px_40px_-18px_rgba(190,24,93,0.22)]">
              <div
                className="px-4 py-3 text-center sm:px-6 sm:py-3.5"
                style={{
                  background: `linear-gradient(165deg, #fff 0%, color-mix(in srgb, var(--ao-primary) 10%, #fff) 55%, color-mix(in srgb, var(--ao-primary) 16%, #fff) 100%)`,
                }}
              >
                <div
                  className="mx-auto flex h-10 w-10 items-center justify-center rounded-full text-white shadow-md sm:h-11 sm:w-11"
                  style={
                    resultado.status === "CANCELLED"
                      ? { backgroundColor: "#059669" }
                      : primaryBg
                  }
                >
                  {resultado.status === "CANCELLED" ? (
                    <CheckCircle2 className="h-5 w-5 sm:h-6 sm:w-6" strokeWidth={2.5} />
                  ) : (
                    <Check className="h-5 w-5 sm:h-6 sm:w-6" strokeWidth={3} />
                  )}
                </div>
                <h1 className="mt-2 text-xl font-bold tracking-tight text-gray-900 sm:text-2xl">
                  {resultado.status === "CANCELLED"
                    ? "Agendamento cancelado!"
                    : feedbackAcao === "reagendado"
                      ? "Agendamento reagendado com sucesso!"
                      : resultado.pendente_aprovacao
                        ? "Solicitação enviada!"
                        : "Agendamento confirmado!"}
                </h1>
                {resultado.status === "CANCELLED" ? (
                  <p className="mx-auto mt-1 max-w-2xl text-sm text-gray-600">
                    Seu agendamento foi cancelado com sucesso.
                  </p>
                ) : resultado.mensagem
                  && resultado.mensagem !== "Agendamento realizado com sucesso!"
                  && resultado.mensagem !== "Agendamento reagendado com sucesso." ? (
                  <p className="mx-auto mt-1 max-w-2xl text-sm text-gray-600">
                    {resultado.mensagem}
                  </p>
                ) : null}
                <button
                  type="button"
                  onClick={() => void copiarProtocolo()}
                  className="mx-auto mt-2 inline-flex items-center gap-2 rounded-full px-3.5 py-1.5 text-sm font-semibold text-white shadow-sm transition hover:opacity-95"
                  style={primaryBg}
                  title="Copiar número do protocolo"
                >
                  Protocolo nº {resultado.numero}
                  <Copy className="h-3.5 w-3.5" />
                </button>
                <p className="mt-1 text-[11px] text-gray-500">
                  {protocoloCopiado ? "Protocolo copiado!" : "Toque para copiar o protocolo"}
                </p>
              </div>

              <div className="grid gap-2 border-t border-pink-50 p-3 sm:grid-cols-2 sm:gap-3 sm:p-4">
                <div className="rounded-2xl border border-pink-100 bg-[#fffafb] p-3 sm:p-3.5">
                  <Linha
                    icon={ClipboardList}
                    rotulo={
                      ehConsultaAvaliacao(procedimento)
                      || ["Avaliação", "Consulta de avaliação"].includes(textoExibicao(resultado.procedure_nome) || "")
                        ? "Atendimento"
                        : "Procedimento"
                    }
                    valor={textoExibicao(resultado.procedure_nome || procedimento?.nome)}
                  />
                </div>
                <div className="rounded-2xl border border-pink-100 bg-[#fffafb] p-3 sm:p-3.5">
                  <Linha
                    icon={Stethoscope}
                    rotulo="Profissional"
                    valor={textoExibicao(resultado.professional_nome || profissional?.nome)}
                    extra={textoExibicao(resultado.professional_especialidade || profissional?.especialidade) || undefined}
                  />
                </div>
                <div
                  className="rounded-2xl border-2 p-3 sm:col-span-2 sm:p-3.5"
                  style={{
                    borderColor: "color-mix(in srgb, var(--ao-primary) 35%, white)",
                    background:
                      "linear-gradient(135deg, color-mix(in srgb, var(--ao-primary) 8%, white) 0%, #fff 100%)",
                  }}
                >
                  <div className="flex items-center gap-3">
                    <span
                      className="flex h-10 w-10 shrink-0 items-center justify-center rounded-2xl text-white shadow-sm"
                      style={primaryBg}
                    >
                      <CalendarCheck className="h-5 w-5" strokeWidth={2.25} />
                    </span>
                    <div className="min-w-0 flex-1">
                      <p className="text-[11px] font-semibold uppercase tracking-wide text-gray-500">
                        Data e horário
                      </p>
                      <p
                        className="mt-0.5 text-base font-bold leading-snug sm:text-lg"
                        style={primaryText}
                      >
                        {textoExibicao(
                          dia && hora
                            ? `${dataExtenso(dia)} às ${hora}`
                            : resultado.date_ymd && resultado.time
                              ? `${dataExtenso(resultado.date_ymd)} às ${resultado.time}`
                              : "",
                        ) || "—"}
                      </p>
                    </div>
                  </div>
                </div>
                {textoExibicao(resultado.clinica_endereco || info.endereco) ? (
                  <div className="rounded-2xl border border-pink-100 bg-[#fffafb] p-3 sm:col-span-2 sm:p-3.5">
                    <Linha
                      icon={MapPin}
                      rotulo="Local"
                      valor={textoExibicao(resultado.clinica_endereco || info.endereco)}
                    />
                  </div>
                ) : null}
                {resultado.status === "CANCELLED" ? (
                  <div className="rounded-2xl border border-emerald-100 bg-emerald-50/70 p-3 sm:col-span-2 sm:p-3.5">
                    <p className="text-center text-sm text-emerald-800">
                      Esperamos receber você em uma próxima oportunidade.
                    </p>
                  </div>
                ) : null}
              </div>

              <div className="flex flex-col gap-2 border-t border-pink-50 bg-[#fffafb]/80 px-3 py-3 sm:px-5 sm:py-3.5">
                {resultado.status !== "CANCELLED" ? (
                  <div className="grid gap-2 sm:grid-cols-2">
                    <button
                      type="button"
                      onClick={() => (modoReagendar ? setModoReagendar(false) : abrirReagendar())}
                      className="inline-flex min-h-10 items-center justify-center gap-2 rounded-full border border-pink-200 bg-white px-4 text-sm font-semibold"
                      style={primaryText}
                    >
                      <CalendarClock className="h-4 w-4" />
                      {modoReagendar ? "Fechar reagendamento" : "Reagendar"}
                    </button>
                    <button
                      type="button"
                      onClick={solicitarCancelamento}
                      disabled={cancelando}
                      className="inline-flex min-h-10 items-center justify-center gap-2 rounded-full border border-red-200 bg-white px-4 text-sm font-semibold text-red-600 disabled:opacity-60"
                    >
                      {cancelando ? <Loader2 className="h-4 w-4 animate-spin" /> : <XCircle className="h-4 w-4" />}
                      Cancelar agendamento
                    </button>

                    <button
                      type="button"
                      onClick={() => void baixarComprovantePdf()}
                      disabled={baixandoPdf}
                      className="inline-flex min-h-10 items-center justify-center gap-2 rounded-full border border-pink-200 bg-white px-4 text-sm font-semibold disabled:opacity-60"
                      style={primaryText}
                    >
                      {baixandoPdf ? <Loader2 className="h-4 w-4 animate-spin" /> : <FileDown className="h-4 w-4" />}
                      Baixar comprovante em PDF
                    </button>
                    {compartilharWhatsAppHref ? (
                      <a
                        href={compartilharWhatsAppHref}
                        target="_blank"
                        rel="noopener noreferrer"
                        className="inline-flex min-h-10 items-center justify-center gap-2 rounded-full border border-dashed border-pink-200 bg-white px-4 text-sm font-semibold text-gray-700 transition hover:bg-pink-50"
                        aria-label="Compartilhar confirmação no WhatsApp"
                      >
                        <Share2 className="h-4 w-4" style={primaryText} />
                        Compartilhar no WhatsApp
                      </a>
                    ) : null}
                  </div>
                ) : null}

                {resultado.status !== "CANCELLED"
                  && (resultado.pode_cancelar || resultado.pode_reagendar)
                  && resultado.prazo_horas != null ? (
                  <p className="text-center text-[11px] text-gray-500">
                    {rotuloPrazoAlteracoes(Number(resultado.prazo_horas))}
                  </p>
                ) : null}
                {resultado.status !== "CANCELLED"
                  && !resultado.pode_cancelar
                  && !resultado.pode_reagendar ? (
                  <button
                    type="button"
                    onClick={() => setDialogo({ tipo: "prazo" })}
                    className="rounded-2xl bg-amber-50 px-3 py-2 text-center text-xs font-medium text-amber-800 transition hover:bg-amber-100"
                  >
                    {resultado.motivo_bloqueio_acao
                      || "O prazo para alterações online foi encerrado. Toque para ver opções."}
                  </button>
                ) : null}

                {modoReagendar && resultado.pode_reagendar ? (
                  <div className="rounded-2xl border border-pink-100 bg-white p-3 shadow-sm sm:p-4">
                    <p className="mb-3 text-sm font-semibold text-gray-900">Escolha a nova data e horário</p>
                    {erroAcao ? <Aviso>{erroAcao}</Aviso> : null}
                    {!diasReagendar ? (
                      <Carregando texto="Buscando datas…" />
                    ) : diasReagendar.length === 0 ? (
                      <p className="py-4 text-center text-sm text-gray-500">
                        Não há horários livres no período. Fale com a clínica.
                      </p>
                    ) : (
                      <div className="space-y-4">
                        <Calendario
                          diasDisponiveis={diasReagendar}
                          selecionado={diaReagendar}
                          onSelect={(d) => {
                            setDiaReagendar(d);
                            setHoraReagendar("");
                            void carregarSlotsReagendar(d);
                          }}
                        />
                        {diaReagendar ? (
                          <div className="overflow-hidden rounded-3xl border border-pink-100 bg-white shadow-sm">
                            <div className="border-b border-pink-50 px-4 py-3">
                              <p className="text-[11px] font-semibold uppercase tracking-wide text-gray-400">
                                Dia selecionado
                              </p>
                              <p className="text-sm font-bold text-gray-900">
                                {dataExtenso(diaReagendar)}
                              </p>
                            </div>
                            <div className="p-4">
                              {!slotsReagendar || slotsReagendar.dia !== diaReagendar ? (
                                <Carregando texto="Buscando horários…" />
                              ) : slotsReagendar.itens.length === 0 ? (
                                <p className="text-sm text-gray-500">Sem horários neste dia.</p>
                              ) : (
                                <HorariosPorPeriodo
                                  itens={slotsReagendar.itens}
                                  selecionado={horaReagendar}
                                  onSelect={setHoraReagendar}
                                  primaryBg={primaryBg}
                                  primaryText={primaryText}
                                  softBg={softBg}
                                />
                              )}
                            </div>
                            {diaReagendar && horaReagendar ? (
                              <div className="border-t border-pink-50 px-4 py-3">
                                <p className="text-center text-sm text-gray-600">
                                  <span className="font-semibold text-gray-900">
                                    {dataExtenso(diaReagendar)}
                                  </span>
                                  {" · "}
                                  <span className="font-bold" style={primaryText}>
                                    {horaReagendar}
                                  </span>
                                </p>
                              </div>
                            ) : null}
                          </div>
                        ) : (
                          <p className="rounded-2xl border border-dashed border-pink-200 bg-pink-50/40 px-4 py-5 text-center text-sm text-gray-500">
                            Toque em um dia destacado no calendário para ver os horários.
                          </p>
                        )}
                        <BotaoPrimario
                          disabled={!diaReagendar || !horaReagendar || reagendando}
                          loading={reagendando}
                          onClick={solicitarConfirmacaoReagendamento}
                        >
                          Confirmar novo horário
                        </BotaoPrimario>
                      </div>
                    )}
                  </div>
                ) : null}

                {erroAcao && !modoReagendar ? <Aviso>{erroAcao}</Aviso> : null}

                <BotaoPrimario onClick={reiniciar} className="w-full !min-h-10">
                  Fazer novo agendamento
                </BotaoPrimario>
                {resultado.status === "CANCELLED" ? (
                  <button
                    type="button"
                    onClick={reiniciar}
                    className="inline-flex min-h-10 w-full items-center justify-center gap-2 rounded-full border border-pink-200 bg-white px-6 text-sm font-semibold"
                    style={primaryText}
                  >
                    <Home className="h-4 w-4" />
                    Voltar para o início
                  </button>
                ) : null}
                {whatsappHref ? (
                  <a
                    href={whatsappHref}
                    target="_blank"
                    rel="noopener noreferrer"
                    className="inline-flex min-h-10 w-full items-center justify-center gap-2 rounded-full border border-pink-200 bg-white px-6 text-sm font-semibold"
                    style={primaryText}
                    aria-label="Falar com a clínica pelo WhatsApp"
                  >
                    <IconeWhatsApp className="h-5 w-5" />
                    Falar com a clínica pelo WhatsApp
                  </a>
                ) : null}
              </div>
            </div>
            </div>

            <BarraConfianca className="mt-2 w-full shrink-0" />
          </div>
        )}
      </main>

      {dialogo?.tipo === "cancelar" && resultado ? (
        <AoDialogo
          aberto
          variante="danger"
          icone={CalendarX2}
          titulo="Cancelar agendamento?"
          mensagem="Tem certeza de que deseja cancelar seu atendimento?"
          bloqueado={cancelando}
          onFechar={() => {
            if (!cancelando) setDialogo(null);
          }}
          acoes={[
            {
              label: "Confirmar cancelamento",
              variante: "danger",
              loading: cancelando,
              onClick: () => void executarCancelamento(),
            },
            {
              label: "Manter meu agendamento",
              variante: "secondary",
              disabled: cancelando,
              autoFocus: true,
              onClick: () => setDialogo(null),
            },
          ]}
        >
          <AoDialogoResumo
            itens={[
              { rotulo: "Protocolo", valor: `nº ${resultado.numero}` },
              {
                rotulo: "Procedimento",
                valor: textoExibicao(resultado.procedure_nome || procedimento?.nome) || "—",
              },
              {
                rotulo: "Profissional",
                valor: textoExibicao(resultado.professional_nome || profissional?.nome) || "—",
              },
              {
                rotulo: "Data e horário",
                valor:
                  textoExibicao(
                    dia && hora
                      ? `${dataExtenso(dia)} às ${hora}`
                      : resultado.date_ymd && resultado.time
                        ? `${dataExtenso(resultado.date_ymd)} às ${resultado.time}`
                        : "",
                  ) || "—",
              },
            ]}
          />
          <AoDialogoAtencao>
            Após o cancelamento, seu horário será liberado e esta ação não poderá ser desfeita.
          </AoDialogoAtencao>
        </AoDialogo>
      ) : null}

      {dialogo?.tipo === "reagendar" && resultado ? (
        <AoDialogo
          aberto
          variante="confirm"
          icone={CalendarClock}
          titulo="Confirmar reagendamento?"
          mensagem="Seu horário atual será liberado e substituído pelo novo."
          bloqueado={reagendando}
          onFechar={() => {
            if (!reagendando) setDialogo(null);
          }}
          acoes={[
            {
              label: "Confirmar novo horário",
              variante: "primary",
              loading: reagendando,
              onClick: () => void executarReagendamento(),
            },
            {
              label: "Voltar",
              variante: "secondary",
              disabled: reagendando,
              onClick: () => setDialogo(null),
            },
          ]}
        >
          <AoDialogoResumo
            itens={[
              { rotulo: "Protocolo", valor: `nº ${resultado.numero}` },
              {
                rotulo: "Procedimento",
                valor: textoExibicao(resultado.procedure_nome || procedimento?.nome) || "—",
              },
              {
                rotulo: "Profissional",
                valor: textoExibicao(resultado.professional_nome || profissional?.nome) || "—",
              },
              {
                rotulo: "Nova data e horário",
                valor:
                  diaReagendar && horaReagendar
                    ? `${dataExtenso(diaReagendar)} às ${horaReagendar}`
                    : "—",
              },
            ]}
          />
        </AoDialogo>
      ) : null}

      {dialogo?.tipo === "prazo" ? (
        <AoDialogo
          aberto
          variante="warning"
          titulo="Prazo para alterações encerrado"
          mensagem={
            resultado?.motivo_bloqueio_acao
            || "O prazo permitido para cancelar ou reagendar seu atendimento online foi encerrado. Entre em contato com a clínica para obter ajuda."
          }
          onFechar={() => setDialogo(null)}
          acoes={[
            ...(whatsappHref
              ? [{
                  label: "Falar com a clínica pelo WhatsApp",
                  variante: "whatsapp" as const,
                  href: whatsappHref,
                  onClick: () => setDialogo(null),
                }]
              : []),
            {
              label: "Fechar",
              variante: "secondary",
              autoFocus: true,
              onClick: () => setDialogo(null),
            },
          ]}
        >
          {resultado?.prazo_horas != null ? (
            <AoDialogoAtencao>
              {rotuloPrazoAlteracoes(Number(resultado.prazo_horas))}
            </AoDialogoAtencao>
          ) : null}
        </AoDialogo>
      ) : null}

      {dialogo?.tipo === "promocao" ? (
        <AoDialogo
          aberto
          variante="confirm"
          titulo="Trocar procedimento?"
          mensagem="Você já iniciou um agendamento. Deseja trocar pelo procedimento ou categoria desta promoção?"
          onFechar={() => {
            promocaoPendenteRef.current = undefined;
            setDialogo(null);
          }}
          acoes={[
            {
              label: "Sim, trocar",
              variante: "primary",
              onClick: () => {
                const item = promocaoPendenteRef.current;
                promocaoPendenteRef.current = undefined;
                setDialogo(null);
                if (item) void executarPromocaoNovidade(item);
              },
            },
            {
              label: "Manter o atual",
              variante: "secondary",
              autoFocus: true,
              onClick: () => {
                promocaoPendenteRef.current = undefined;
                setDialogo(null);
              },
            },
          ]}
        />
      ) : null}

      {dialogo?.tipo === "erro" ? (
        <AoDialogo
          aberto
          variante="error"
          titulo="Não foi possível concluir"
          mensagem={dialogo.mensagem}
          onFechar={() => setDialogo(null)}
          acoes={[
            {
              label: "Entendi",
              variante: "secondary",
              autoFocus: true,
              onClick: () => setDialogo(null),
            },
            ...(whatsappHref
              ? [{
                  label: "Falar com a clínica",
                  variante: "whatsapp" as const,
                  href: whatsappHref,
                  onClick: () => setDialogo(null),
                }]
              : []),
          ]}
        />
      ) : null}
    </div>
  );
}

/* ------------------------------ Sub-componentes ----------------------------- */

const inputCls =
  "w-full rounded-2xl border border-pink-100 bg-white px-4 py-3 text-base outline-none focus:border-pink-300 focus:ring-2 focus:ring-pink-100";

function Secao({ titulo, desc, children }: { titulo: string; desc?: string; children: ReactNode }) {
  return (
    <section>
      <h1 className="text-xl font-bold sm:text-2xl">{titulo}</h1>
      {desc ? <p className="mb-4 mt-1 text-sm text-gray-500">{desc}</p> : <div className="mb-4" />}
      {children}
    </section>
  );
}

function Campo({ label, erro, children }: { label: string; erro?: string; children: ReactNode }) {
  return (
    <label className="block">
      <span className="mb-1.5 block text-sm font-medium text-gray-700">{label}</span>
      {children}
      {erro ? <span className="mt-1 block text-xs text-red-600">{erro}</span> : null}
    </label>
  );
}

function Linha({
  icon: Icon,
  rotulo,
  valor,
  extra,
  capitalize,
}: {
  icon: typeof User;
  rotulo: string;
  valor?: string;
  extra?: string;
  capitalize?: boolean;
}) {
  const valorLimpo = textoExibicao(valor);
  const extraLimpo = textoExibicao(extra);
  return (
    <div className="flex items-start gap-3">
      <span className="flex h-9 w-9 shrink-0 items-center justify-center rounded-full" style={softBg}>
        <Icon className="h-4 w-4" style={primaryText} />
      </span>
      <div className="min-w-0">
        <p className="text-xs text-gray-500">{rotulo}</p>
        <p className={`text-sm font-semibold ${capitalize ? "first-letter:uppercase" : ""}`}>
          {valorLimpo || "—"}
        </p>
        {extraLimpo ? <p className="text-xs text-gray-500">{extraLimpo}</p> : null}
      </div>
    </div>
  );
}

function NavEtapa({
  onVoltar,
  children,
}: {
  onVoltar?: () => void;
  children?: ReactNode;
}) {
  return (
    <div className="flex items-center gap-3 border-t border-pink-100 pt-3">
      {onVoltar ? (
        <button
          type="button"
          onClick={onVoltar}
          className="inline-flex min-h-11 shrink-0 items-center gap-1.5 rounded-full border border-pink-200 bg-white px-4 text-sm font-semibold text-gray-700 transition hover:bg-pink-50"
        >
          <ArrowLeft className="h-4 w-4" />
          Voltar
        </button>
      ) : null}
      {children ? <div className="min-w-0 flex-1">{children}</div> : <div className="flex-1" />}
    </div>
  );
}

function IconeWhatsApp({ className = "h-5 w-5" }: { className?: string }) {
  return (
    <svg className={className} viewBox="0 0 24 24" aria-hidden fill="currentColor">
      <path d="M17.472 14.382c-.297-.139-1.633-.807-1.887-.899-.253-.093-.437-.139-.62.139-.184.279-.713.899-.873 1.085-.16.186-.32.209-.593.07-.272-.14-1.452-.535-2.767-1.706-1.024-.93-1.714-2.078-1.914-2.43-.2-.351-.021-.542.15-.714.154-.153.343-.4.515-.6.172-.2.229-.343.343-.572.114-.229.057-.429-.029-.6-.086-.171-.62-1.495-.85-2.047-.224-.54-.451-.466-.62-.475l-.528-.01c-.186 0-.486.07-.74.343-.253.279-.966.943-.966 2.3 0 1.357.99 2.67 1.127 2.856.137.186 2.055 3.14 4.979 4.405.696.268 1.24.428 1.664.549.699.222 1.336.191 1.839.116.561-.084 1.633-.668 1.863-1.313.23-.645.23-1.197.161-1.312-.069-.114-.253-.186-.53-.325z" />
      <path d="M12.04 2C6.58 2 2.15 6.43 2.15 11.89c0 1.75.46 3.45 1.33 4.95L2 22l5.3-1.39c1.44.79 3.07 1.2 4.74 1.2h.01c5.46 0 9.89-4.43 9.89-9.89C21.94 6.43 17.5 2 12.04 2zm0 18.11h-.01c-1.48 0-2.93-.4-4.2-1.15l-.3-.18-3.12.82.83-3.04-.2-.31a8.22 8.22 0 0 1-1.26-4.36c0-4.54 3.7-8.24 8.25-8.24 4.54 0 8.24 3.7 8.24 8.24 0 4.55-3.7 8.24-8.23 8.24z" />
    </svg>
  );
}

function FundoOndas() {
  return (
    <div className="pointer-events-none absolute inset-x-0 top-0 h-[420px] overflow-hidden" aria-hidden>
      <svg className="absolute -top-16 left-0 h-[360px] w-[140%] opacity-40" viewBox="0 0 1440 320" preserveAspectRatio="none">
        <path
          fill="var(--ao-primary)"
          fillOpacity="0.12"
          d="M0,96L80,112C160,128,320,160,480,154.7C640,149,800,107,960,101.3C1120,96,1280,128,1360,144L1440,160L1440,0L1360,0C1280,0,1120,0,960,0C800,0,640,0,480,0C320,0,160,0,80,0L0,0Z"
        />
      </svg>
      <svg className="absolute top-10 left-[-10%] h-[300px] w-[130%] opacity-50" viewBox="0 0 1440 320" preserveAspectRatio="none">
        <path
          fill="var(--ao-secondary)"
          fillOpacity="0.1"
          d="M0,192L60,170.7C120,149,240,107,360,112C480,117,600,171,720,186.7C840,203,960,181,1080,154.7C1200,128,1320,96,1380,80L1440,64L1440,0L1380,0C1320,0,1200,0,1080,0C960,0,840,0,720,0C600,0,480,0,360,0C240,0,120,0,60,0L0,0Z"
        />
      </svg>
    </div>
  );
}

function Avatar({ nome, url, size }: { nome: string; url?: string; size: number }) {
  if (url) {
    // eslint-disable-next-line @next/next/no-img-element
    return <img src={url} alt={nome} width={size} height={size} className="shrink-0 rounded-full object-cover" style={{ width: size, height: size }} />;
  }
  return (
    <span
      className="flex shrink-0 items-center justify-center rounded-full font-bold text-white"
      style={{ ...primaryBg, width: size, height: size, fontSize: size / 3 }}
      aria-hidden
    >
      {iniciais(nome)}
    </span>
  );
}

function TelaEstadoPublico({
  info,
  rootStyle,
  icon: Icon,
  titulo,
  mensagem,
  acoes,
}: {
  info: PublicoInfo | null;
  rootStyle: CSSProperties;
  icon: typeof AlertCircle;
  titulo: string;
  mensagem: string;
  acoes?: ReactNode;
}) {
  return (
    <div className="relative flex min-h-[100dvh] flex-col bg-[#fff7fa]" style={rootStyle}>
      <FundoOndas />
      <div className="relative z-10 flex flex-1 flex-col items-center justify-center px-4 py-8 sm:px-6 sm:py-12">
        <div className="w-full max-w-xl overflow-hidden rounded-[1.5rem] border border-pink-100 bg-white/95 shadow-[0_14px_40px_-18px_rgba(190,24,93,0.22)] sm:max-w-2xl">
          <div
            className="px-5 py-8 text-center sm:px-10 sm:py-12"
            style={{
              background: `linear-gradient(165deg, #fff 0%, color-mix(in srgb, var(--ao-primary) 10%, #fff) 55%, color-mix(in srgb, var(--ao-primary) 16%, #fff) 100%)`,
            }}
          >
            {info ? (
              <div className="mb-5 flex justify-center">
                <LogoClinica info={info} height={48} className="mx-auto object-center" />
              </div>
            ) : null}
            <div
              className="mx-auto flex h-14 w-14 items-center justify-center rounded-full text-white shadow-lg sm:h-16 sm:w-16"
              style={primaryBg}
            >
              <Icon className="h-7 w-7 sm:h-8 sm:w-8" strokeWidth={2.5} />
            </div>
            <h1 className="mt-4 text-2xl font-bold tracking-tight text-gray-900 sm:text-3xl">{titulo}</h1>
            <p className="mx-auto mt-2 max-w-lg text-sm text-gray-600 sm:text-[15px]">{mensagem}</p>
            {acoes ? (
              <div className="mt-6 flex flex-col gap-3 sm:mt-8 sm:flex-row sm:justify-center">{acoes}</div>
            ) : null}
          </div>
        </div>
      </div>
    </div>
  );
}

function LogoClinica({
  info,
  height = 48,
  className = "",
}: {
  info: PublicoInfo;
  height?: number;
  className?: string;
}) {
  if (info.logo_url) {
    // eslint-disable-next-line @next/next/no-img-element
    return (
      <img
        src={info.logo_url}
        alt={info.nome || "Logo"}
        className={`shrink-0 object-contain ${className.includes("object-center") ? "object-center" : "object-left"} ${className}`}
        style={{ height, width: "auto", maxWidth: height * 3.2 }}
      />
    );
  }
  return <Avatar nome={info.nome || "C"} size={height} />;
}

const CabecalhoPublico = forwardRef<
  HTMLElement,
  {
    info: PublicoInfo;
    nome: string;
    whatsappHref: string;
    step: Step;
    hasNovidades: boolean;
    onInicio: () => void;
    onAgendar: () => void;
    onVoltar: () => void;
  }
>(function CabecalhoPublico(
  { info, nome, whatsappHref, step, hasNovidades, onInicio, onAgendar },
  ref,
) {
  const nav = [
    { id: "inicio", label: "Início", icon: Home, onClick: onInicio },
    { id: "agenda", label: "Agendamento Online", icon: CalendarDays, onClick: onAgendar },
    {
      id: "novidades",
      label: "Novidades",
      icon: Megaphone,
      onClick: () => document.getElementById("ao-novidades")?.scrollIntoView({ behavior: "smooth" }),
    },
    {
      id: "sobre",
      label: "Sobre a Clínica",
      icon: Info,
      onClick: () => document.getElementById("ao-sobre")?.scrollIntoView({ behavior: "smooth" }),
    },
    {
      id: "contato",
      label: "Contato",
      icon: MapPin,
      onClick: () => document.getElementById("ao-contato")?.scrollIntoView({ behavior: "smooth" }),
    },
  ] as const;

  return (
    <header
      ref={ref}
      className="sticky top-0 z-30 shrink-0 border-b border-pink-100/80 bg-white/95 shadow-sm backdrop-blur"
    >
      <div className="flex w-full flex-wrap items-center gap-3 px-3 py-3 sm:px-5 lg:px-6">
        <button type="button" onClick={onInicio} className="flex min-w-0 max-w-[min(100%,22rem)] items-center gap-2.5 sm:max-w-sm">
          <LogoClinica info={info} height={52} />
          {info.logo_url ? (
            <span className="sr-only">{nome}</span>
          ) : (
            <span className="truncate text-base font-bold tracking-tight text-gray-900 sm:text-lg">{nome}</span>
          )}
        </button>
        <nav className="order-3 flex w-full gap-1 overflow-x-auto pb-1 lg:order-none lg:mx-auto lg:w-auto lg:justify-center [scrollbar-width:none] [&::-webkit-scrollbar]:hidden">
          {nav.map((n) => {
            const Icon = n.icon;
            const ativo =
              (n.id === "inicio" && step === 0) ||
              (n.id === "agenda" && step > 0 && step < 7);
            return (
              <button
                key={n.id}
                type="button"
                onClick={n.onClick}
                className={`inline-flex shrink-0 items-center gap-2 rounded-full px-3.5 py-2 text-[15px] font-medium transition ${
                  ativo ? "text-[var(--ao-primary)]" : "text-gray-600 hover:bg-pink-50"
                }`}
                style={ativo ? { boxShadow: "inset 0 -2px 0 var(--ao-primary)" } : undefined}
              >
                <Icon className="h-[18px] w-[18px]" />
                {n.label}
                {n.id === "novidades" && hasNovidades ? (
                  <span className="rounded-full bg-rose-600 px-1.5 py-0.5 text-[10px] font-bold uppercase leading-none text-white">
                    Novo
                  </span>
                ) : null}
              </button>
            );
          })}
        </nav>
        {whatsappHref ? (
          <a
            href={whatsappHref}
            target="_blank"
            rel="noopener noreferrer"
            className="ml-auto inline-flex items-center gap-2 rounded-full px-4 py-2.5 text-[15px] font-semibold text-white shadow-md transition hover:opacity-95 sm:px-5"
            style={{ background: "#25D366" }}
            aria-label="Ajuda pelo WhatsApp"
          >
            <IconeWhatsApp className="h-5 w-5" />
            Ajuda
          </a>
        ) : null}
      </div>
      {step > 0 && step < 7 ? (
        <div className="h-1 w-full bg-pink-100" aria-hidden>
          <div className="h-full transition-all" style={{ ...primaryBg, width: `${(step / 6) * 100}%` }} />
        </div>
      ) : null}
    </header>
  );
});

function StepperPassos({ step }: { step: number }) {
  return (
    <ol className="mb-3 flex gap-1 overflow-x-auto pb-1 [scrollbar-width:none] [&::-webkit-scrollbar]:hidden">
      {ROTULOS_PASSOS.map((p, i) => {
        const n = i + 1;
        const feito = step > n;
        const atual = step === n;
        return (
          <li
            key={p.titulo}
            className={`flex min-w-[5.5rem] flex-1 flex-col items-center gap-1 rounded-xl px-1 py-2 text-center ${
              atual ? "bg-pink-50" : ""
            }`}
          >
            <span
              className={`flex h-7 w-7 items-center justify-center rounded-full text-xs font-bold ${
                feito || atual ? "text-white" : "bg-pink-100 text-pink-400"
              }`}
              style={feito || atual ? primaryBg : undefined}
            >
              {feito ? <Check className="h-3.5 w-3.5" strokeWidth={3} /> : n}
            </span>
            <span className={`text-[11px] font-medium ${atual ? "text-[var(--ao-primary)]" : "text-gray-500"}`}>
              {p.titulo}
            </span>
          </li>
        );
      })}
    </ol>
  );
}

const BarraConfianca = forwardRef<HTMLUListElement, { className?: string }>(
  function BarraConfianca({ className = "" }, ref) {
    const marginClass = className.includes("mt-") ? "" : "mt-3 sm:mt-4";
    return (
      <ul
        ref={ref}
        id="ao-sobre"
        className={`${marginClass} grid w-full shrink-0 gap-0 overflow-hidden rounded-xl sm:grid-cols-3 ${className}`}
        style={{ backgroundColor: "color-mix(in srgb, var(--ao-primary) 10%, white)" }}
      >
        {BENEFICIOS.map((b) => {
          const Icon = b.icon;
          return (
            <li
              key={b.texto}
              className="flex items-center justify-center gap-2 border-black/5 px-3 py-2.5 text-xs font-medium text-gray-600 sm:border-r sm:last:border-r-0 sm:text-[13px]"
            >
              <span
                className="flex h-8 w-8 shrink-0 items-center justify-center rounded-full bg-white/90 shadow-sm"
                style={primaryText}
              >
                <Icon className="h-4 w-4" strokeWidth={2.25} />
              </span>
              {b.texto}
            </li>
          );
        })}
      </ul>
    );
  },
);

function Boas({
  info,
  onIniciar,
}: {
  info: PublicoInfo;
  onIniciar: () => void;
}) {
  const apresentacao =
    info.texto_apresentacao?.trim() || "Agende seu atendimento de forma prática, rápida e segura.";
  const banner = (info.banner_url || "").trim();

  return (
    <div className="flex h-full min-h-0 flex-col">
      <section className="relative flex h-full min-h-0 flex-col overflow-hidden rounded-[1.5rem] border border-pink-100/70 shadow-[0_14px_40px_-18px_rgba(190,24,93,0.28)] lg:flex-row">
        {banner ? (
          <div className="relative h-40 w-full shrink-0 overflow-hidden sm:h-52 lg:h-auto lg:w-[42%]">
            {/* eslint-disable-next-line @next/next/no-img-element */}
            <img
              src={banner}
              alt=""
              className="absolute inset-0 h-full w-full object-cover object-center"
            />
            <div
              className="absolute inset-0"
              style={{
                background:
                  "linear-gradient(180deg, transparent 35%, color-mix(in srgb, var(--ao-primary) 35%, transparent) 100%)",
              }}
              aria-hidden
            />
          </div>
        ) : null}

        <div
          className="relative flex min-h-0 min-w-0 flex-1 flex-col"
          style={{
            background: `linear-gradient(165deg, #fff 0%, color-mix(in srgb, var(--ao-primary) 10%, #fff) 48%, color-mix(in srgb, var(--ao-primary) 18%, #fff) 100%)`,
          }}
        >
          {!banner ? (
            <svg
              className="pointer-events-none absolute inset-0 h-full w-full opacity-40"
              viewBox="0 0 600 700"
              preserveAspectRatio="none"
              aria-hidden
            >
              <path
                d="M0 120 C140 40 260 200 420 90 C520 20 600 80 600 80 L600 0 L0 0 Z"
                fill="color-mix(in srgb, var(--ao-primary) 16%, white)"
              />
              <path
                d="M0 700 C180 560 320 640 600 520 L600 700 Z"
                fill="color-mix(in srgb, var(--ao-secondary) 14%, white)"
              />
            </svg>
          ) : null}

          <div className="relative z-[1] flex h-full min-h-0 flex-col justify-between gap-4 overflow-y-auto p-5 sm:gap-5 sm:p-6 lg:gap-6 lg:p-7">
            <div className="min-w-0 shrink-0">
              <h1
                className="text-[1.85rem] font-bold leading-[1.08] tracking-tight text-gray-900 sm:text-4xl lg:text-[2.35rem]"
                style={primaryText}
              >
                Agendamento Online
              </h1>
              <p className="mt-2.5 max-w-xl text-[14px] leading-snug text-gray-600 sm:mt-3 sm:text-[15px]">
                {apresentacao}
              </p>
            </div>

            <div className="flex min-h-0 flex-1 flex-col justify-center">
              <div className="rounded-[1.35rem] border border-white/80 bg-white/92 p-4 shadow-sm backdrop-blur-sm sm:p-5 lg:p-6">
                <h2 className="mb-4 text-center text-xl font-bold text-gray-900 sm:mb-5 sm:text-2xl">
                  Como agendar?
                </h2>
                <ol className="flex flex-wrap items-start justify-between gap-y-4 sm:flex-nowrap sm:gap-0">
                  {ROTULOS_PASSOS.map((p, i) => {
                    const Icon = p.icon;
                    const ultimo = i === ROTULOS_PASSOS.length - 1;
                    return (
                      <li key={p.titulo} className="flex flex-1 items-start justify-center">
                        <div className="flex w-[6.5rem] flex-col items-center px-0.5 text-center sm:w-auto sm:max-w-[7.2rem]">
                          <span
                            className="mb-2 flex h-12 w-12 items-center justify-center rounded-full shadow-sm ring-1 ring-black/5 sm:h-14 sm:w-14"
                            style={softBg}
                          >
                            <Icon className="h-5 w-5 sm:h-6 sm:w-6" style={primaryText} strokeWidth={2.1} />
                          </span>
                          <span className="text-[11px] font-bold uppercase tracking-wide" style={primaryText}>
                            {String(i + 1).padStart(2, "0")}
                          </span>
                          <span className="mt-1 text-xs font-semibold leading-snug text-gray-800 sm:text-[13px]">
                            {p.desc}
                          </span>
                        </div>
                        {!ultimo ? (
                          <ChevronRight
                            className="mt-4 hidden h-5 w-5 shrink-0 text-pink-300 lg:block"
                            aria-hidden
                          />
                        ) : null}
                      </li>
                    );
                  })}
                </ol>
              </div>
            </div>

            <div className="mx-auto flex w-full max-w-lg shrink-0 justify-center">
              <BotaoPrimario
                onClick={onIniciar}
                className="!min-h-14 !w-full !rounded-full px-8 text-lg shadow-lg sm:!max-w-md"
                style={{
                  background: `linear-gradient(135deg, var(--ao-primary) 0%, var(--ao-secondary) 100%)`,
                }}
              >
                <CalendarCheck className="h-6 w-6" /> Iniciar Agendamento
                <ChevronRight className="h-6 w-6" />
              </BotaoPrimario>
            </div>
          </div>
        </div>
      </section>

      {/* Âncora de contato do menu — endereço opcional, sem telefone visível */}
      <div id="ao-contato" className="sr-only">
        {info.endereco || "Contato"}
      </div>
    </div>
  );
}
