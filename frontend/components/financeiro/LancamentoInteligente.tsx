"use client";

import { useEffect, useRef, useState } from "react";
import { Camera, Image as ImageIcon, Mic, Paperclip, Sparkles } from "lucide-react";
import apiClient from "@/lib/api-client";
import { arquivoParaAnexo, type PerguntaIa, type SugestaoIa } from "@/lib/lancamento-inteligente";

type Anexo = { nome: string; tipo: string; conteudo: string; tamanho: number; hash_arquivo?: string };

export function LancamentoInteligente({
  tipo,
  anexos,
  onAnexos,
  onSugestao,
  onErro,
}: {
  tipo: "receita" | "despesa";
  anexos: Anexo[];
  onAnexos: (anexos: Anexo[]) => void;
  onSugestao: (sugestao: SugestaoIa) => void;
  onErro: (mensagem: string) => void;
}) {
  const cameraRef = useRef<HTMLInputElement>(null);
  const galeriaRef = useRef<HTMLInputElement>(null);
  const arquivoRef = useRef<HTMLInputElement>(null);
  const semIaRef = useRef<HTMLInputElement>(null);
  const gravador = useRef<MediaRecorder | null>(null);
  const pedacos = useRef<Blob[]>([]);
  const fluxo = useRef<MediaStream | null>(null);
  const [ processando, setProcessando ] = useState("");
  const [ leituraOk, setLeituraOk ] = useState(false);
  const [ perguntas, setPerguntas ] = useState<PerguntaIa[]>([]);
  const [ gravando, setGravando ] = useState(false);
  const [ segundos, setSegundos ] = useState(0);
  const [ transcricao, setTranscricao ] = useState("");
  const [ vozAberta, setVozAberta ] = useState(false);
  const [ escolherAnexo, setEscolherAnexo ] = useState(false);

  useEffect(() => {
    if (!gravando) return;
    const relogio = window.setInterval(() => setSegundos((atual) => atual + 1), 1000);
    return () => window.clearInterval(relogio);
  }, [gravando]);

  useEffect(() => () => {
    fluxo.current?.getTracks().forEach((faixa) => faixa.stop());
  }, []);

  async function incluir(arquivo: File | undefined, usarIa: boolean) {
    if (!arquivo) return;
    const tipoArquivo = arquivo.type === "image/jpg" ? "image/jpeg" : arquivo.type;
    if (!["application/pdf", "image/jpeg", "image/png"].includes(tipoArquivo) || arquivo.size > 5_000_000) {
      onErro("O comprovante precisa ser PDF, JPG ou PNG de até 5 MB.");
      return;
    }
    if (anexos.length >= 3) {
      onErro("Um lançamento aceita até 3 comprovantes.");
      return;
    }
    const anexo = await arquivoParaAnexo(arquivo);
    const proximos = [...anexos, anexo].slice(0, 3);
    onAnexos(proximos);
    setEscolherAnexo(false);
    if (!usarIa) return;
    setProcessando("Lendo o comprovante com IA...");
    setLeituraOk(false);
    try {
      const resposta = await apiClient.post<SugestaoIa>("/financeiro/ia/comprovante/", { tipo, comprovante: anexo });
      if (resposta.data.hash_arquivo) {
        onAnexos(proximos.map((item, indice) => indice === proximos.length - 1 ? { ...item, hash_arquivo: resposta.data.hash_arquivo } : item));
      }
      setPerguntas(resposta.data.perguntas || []);
      setLeituraOk(true);
      onSugestao(resposta.data);
    } catch (falha: unknown) {
      const detalhe = (falha as { response?: { data?: { detail?: string } } }).response?.data?.detail;
      onErro(detalhe || "Não foi possível ler o comprovante. O arquivo ficou anexado e você pode preencher manualmente.");
    } finally {
      setProcessando("");
    }
  }

  async function iniciarVoz() {
    onErro("");
    setVozAberta(true);
    setTranscricao("");
    setSegundos(0);
    if (!navigator.mediaDevices?.getUserMedia || typeof MediaRecorder === "undefined") {
      onErro("O microfone não está disponível neste aparelho. Preencha o lançamento manualmente.");
      return;
    }
    try {
      const midia = await navigator.mediaDevices.getUserMedia({ audio: true });
      fluxo.current = midia;
      pedacos.current = [];
      const gravacao = new MediaRecorder(midia);
      gravador.current = gravacao;
      gravacao.ondataavailable = (evento) => { if (evento.data.size) pedacos.current.push(evento.data); };
      gravacao.start();
      setGravando(true);
    } catch {
      onErro("Não foi possível usar o microfone. Permita o acesso ou preencha manualmente.");
    }
  }

  function encerrarFluxo() {
    fluxo.current?.getTracks().forEach((faixa) => faixa.stop());
    fluxo.current = null;
    gravador.current = null;
    setGravando(false);
  }

  function cancelarVoz() {
    if (gravador.current && gravador.current.state !== "inactive") gravador.current.stop();
    encerrarFluxo();
    setVozAberta(false);
    setTranscricao("");
    pedacos.current = [];
  }

  async function pararVoz() {
    const atual = gravador.current;
    if (!atual) return;
    const blob = await new Promise<Blob>((resolver) => {
      atual.onstop = () => resolver(new Blob(pedacos.current, { type: atual.mimeType || "audio/webm" }));
      atual.stop();
    });
    encerrarFluxo();
    setProcessando("Transcrevendo e interpretando a fala...");
    try {
      const conteudo = await new Promise<string>((resolver, rejeitar) => {
        const leitor = new FileReader();
        leitor.onload = () => resolver(String(leitor.result).split(",")[1] || "");
        leitor.onerror = () => rejeitar(leitor.error);
        leitor.readAsDataURL(blob);
      });
      const resposta = await apiClient.post<SugestaoIa>("/financeiro/ia/voz/", {
        tipo,
        audio: { nome: "fala.webm", tipo: blob.type || "audio/webm", conteudo },
      });
      setTranscricao(resposta.data.transcricao || "");
      setPerguntas(resposta.data.perguntas || []);
      onSugestao(resposta.data);
    } catch (falha: unknown) {
      const detalhe = (falha as { response?: { data?: { detail?: string } } }).response?.data?.detail;
      onErro(detalhe || "Não foi possível interpretar a fala. Preencha o lançamento manualmente.");
    } finally {
      setProcessando("");
    }
  }

  async function reinterpretar() {
    if (!transcricao.trim()) return;
    setProcessando("Interpretando o texto corrigido...");
    try {
      const resposta = await apiClient.post<SugestaoIa>("/financeiro/ia/interpretar/", { tipo, texto: transcricao });
      setPerguntas(resposta.data.perguntas || []);
      onSugestao({ ...resposta.data, transcricao });
    } catch (falha: unknown) {
      const detalhe = (falha as { response?: { data?: { detail?: string } } }).response?.data?.detail;
      onErro(detalhe || "Não foi possível interpretar o texto. Preencha manualmente.");
    } finally {
      setProcessando("");
    }
  }

  const tempo = `${String(Math.floor(segundos / 60)).padStart(2, "0")}:${String(segundos % 60).padStart(2, "0")}`;

  return (
    <section className="mb-4 space-y-3">
      <div className="grid gap-2 sm:grid-cols-2">
        <button type="button" className="rounded-2xl border border-rose-200 bg-rose-50 px-3 py-3 text-left" onClick={() => setEscolherAnexo((atual) => !atual)}>
          <span className="flex items-center gap-2 text-sm font-semibold text-slate-900"><Camera className="h-5 w-5 text-rose-600" /> Anexar e ler comprovante com IA</span>
          <span className="mt-1 block text-xs text-slate-600">Envie uma foto ou PDF e o sistema preenche os dados.</span>
        </button>
        <button type="button" className="rounded-2xl border border-sky-200 bg-sky-50 px-3 py-3 text-left" onClick={() => void iniciarVoz()}>
          <span className="flex items-center gap-2 text-sm font-semibold text-slate-900"><Mic className="h-5 w-5 text-sky-700" /> Lançar por voz</span>
          <span className="mt-1 block text-xs text-slate-600">Fale a descrição, valor e demais informações.</span>
        </button>
      </div>
      {escolherAnexo && (
        <div className="flex flex-wrap gap-2 rounded-2xl border border-slate-200 bg-slate-50 p-3">
          <button type="button" className="inline-flex items-center gap-2 rounded-xl bg-slate-900 px-3 py-2 text-sm font-semibold text-white" onClick={() => cameraRef.current?.click()}><Camera className="h-4 w-4" /> Fotografar</button>
          <button type="button" className="inline-flex items-center gap-2 rounded-xl border border-slate-300 bg-white px-3 py-2 text-sm font-semibold" onClick={() => galeriaRef.current?.click()}><ImageIcon className="h-4 w-4" /> Galeria</button>
          <button type="button" className="inline-flex items-center gap-2 rounded-xl border border-slate-300 bg-white px-3 py-2 text-sm font-semibold" onClick={() => arquivoRef.current?.click()}><Paperclip className="h-4 w-4" /> Arquivo</button>
          <button type="button" className="rounded-xl px-3 py-2 text-sm font-semibold text-slate-700" onClick={() => semIaRef.current?.click()}>Anexar sem IA</button>
          <input ref={cameraRef} type="file" accept="image/*" capture="environment" className="sr-only" onChange={(evento) => { void incluir(evento.target.files?.[0], true); evento.target.value = ""; }} />
          <input ref={galeriaRef} type="file" accept="image/jpeg,image/png" className="sr-only" onChange={(evento) => { void incluir(evento.target.files?.[0], true); evento.target.value = ""; }} />
          <input ref={arquivoRef} type="file" accept="application/pdf,image/jpeg,image/png" className="sr-only" onChange={(evento) => { void incluir(evento.target.files?.[0], true); evento.target.value = ""; }} />
          <input ref={semIaRef} type="file" accept="application/pdf,image/jpeg,image/png" className="sr-only" onChange={(evento) => { void incluir(evento.target.files?.[0], false); evento.target.value = ""; }} />
        </div>
      )}
      <p className="rounded-2xl bg-violet-50 px-3 py-2 text-xs text-violet-950">
        <span className="inline-flex items-center gap-1 font-semibold"><Sparkles className="h-3.5 w-3.5" /> Preenchimento inteligente</span>
        <span className="mt-1 block">A IA identifica os dados, sugere a categoria e preenche os campos. Você confere e confirma. O comprovante ou a fala é processado por um serviço externo de IA.</span>
      </p>
      {processando && <p className="text-sm font-medium text-slate-700">{processando}</p>}
      {leituraOk && <p className="rounded-xl bg-emerald-50 px-3 py-2 text-sm font-semibold text-emerald-800">Leitura concluída pela IA. Dados extraídos e preenchidos. Confira antes de salvar.</p>}
      {perguntas.length > 0 && (
        <div className="rounded-xl border border-amber-200 bg-amber-50 px-3 py-2 text-sm text-amber-950">
          <p className="font-semibold">Confirme o que faltou ou ficou em dúvida</p>
          <ul className="mt-1 list-disc pl-5">{perguntas.map((item) => <li key={item.campo}>{item.texto}</li>)}</ul>
        </div>
      )}
      {vozAberta && (
        <div className="rounded-2xl border border-slate-200 p-3">
          {gravando ? (
            <div className="space-y-3">
              <p className="text-sm font-semibold text-rose-700">Gravação ativa · {tempo}</p>
              <div className="flex h-10 items-end gap-1" aria-hidden="true">
                {[8, 16, 10, 22, 14, 18, 9, 20, 12, 17].map((altura, indice) => (
                  <span key={indice} className="w-1.5 animate-pulse rounded-full bg-sky-500" style={{ height: altura }} />
                ))}
              </div>
              <div className="flex flex-wrap gap-2">
                <button type="button" className="rounded-xl bg-slate-900 px-3 py-2 text-sm font-semibold text-white" onClick={() => void pararVoz()}>Parar gravação</button>
                <button type="button" className="rounded-xl border border-slate-300 px-3 py-2 text-sm font-semibold" onClick={cancelarVoz}>Cancelar</button>
              </div>
            </div>
          ) : (
            <div className="space-y-2">
              <label className="block text-xs font-medium text-slate-600">Texto transcrito
                <textarea value={transcricao} onChange={(evento) => setTranscricao(evento.target.value)} rows={3} className="mt-1 w-full rounded-xl border border-slate-300 px-3 py-2 text-sm" />
              </label>
              <div className="flex flex-wrap gap-2">
                <button type="button" className="rounded-xl bg-slate-900 px-3 py-2 text-sm font-semibold text-white" onClick={() => void reinterpretar()}>Usar texto corrigido</button>
                <button type="button" className="rounded-xl border border-slate-300 px-3 py-2 text-sm font-semibold" onClick={() => void iniciarVoz()}>Gravar novamente</button>
                <button type="button" className="rounded-xl border border-slate-300 px-3 py-2 text-sm font-semibold" onClick={() => void iniciarVoz()}>Complementar por voz</button>
                <button type="button" className="rounded-xl px-3 py-2 text-sm font-semibold text-slate-600" onClick={cancelarVoz}>Fechar</button>
              </div>
            </div>
          )}
        </div>
      )}
    </section>
  );
}

export function ComprovantesAnexados({
  anexos,
  onChange,
  onInvalido,
}: {
  anexos: Anexo[];
  onChange: (anexos: Anexo[]) => void;
  onInvalido?: (mensagem: string) => void;
}) {
  const troca = useRef<HTMLInputElement>(null);
  const indiceTroca = useRef<number | null>(null);
  async function substituir(lista: FileList | null) {
    const arquivo = lista?.[0];
    const indice = indiceTroca.current;
    indiceTroca.current = null;
    if (!arquivo || indice === null) return;
    const tipo = arquivo.type === "image/jpg" ? "image/jpeg" : arquivo.type;
    if (!["application/pdf", "image/jpeg", "image/png"].includes(tipo) || arquivo.size > 5_000_000) {
      onInvalido?.("O comprovante precisa ser PDF, JPG ou PNG de até 5 MB.");
      return;
    }
    const anexo = await arquivoParaAnexo(arquivo);
    onChange(anexos.map((item, posicao) => posicao === indice ? anexo : item));
  }
  function ver(anexo: Anexo) {
    const binario = Uint8Array.from(atob(anexo.conteudo), (caractere) => caractere.charCodeAt(0));
    window.open(URL.createObjectURL(new Blob([binario], { type: anexo.tipo })), "_blank", "noopener");
  }
  return (
    <div className="space-y-2 sm:col-span-2 lg:col-span-3">
      <p className="text-sm font-semibold text-slate-800">Comprovantes anexados</p>
      <p className="text-xs text-slate-500">PDF, JPG ou PNG, até 5 MB. Até 3 comprovantes por lançamento.</p>
      {anexos.map((anexo, indice) => (
        <article key={`${anexo.nome}-${indice}`} className="flex flex-wrap items-center gap-2 rounded-xl border border-slate-200 px-3 py-2 text-sm">
          <Paperclip className="h-4 w-4 text-slate-500" />
          <div className="min-w-0 flex-1">
            <p className="truncate font-semibold">{anexo.nome}</p>
            <p className="text-xs text-slate-500">{anexo.tipo.includes("pdf") ? "PDF" : anexo.tipo.includes("png") ? "PNG" : "JPG"}</p>
          </div>
          <button type="button" className="font-semibold text-emerald-700" onClick={() => ver(anexo)}>Visualizar</button>
          <button type="button" className="font-semibold text-slate-700" onClick={() => { indiceTroca.current = indice; troca.current?.click(); }}>Substituir</button>
          <button type="button" className="font-semibold text-rose-700" onClick={() => onChange(anexos.filter((_, posicao) => posicao !== indice))}>Remover</button>
        </article>
      ))}
      <input ref={troca} type="file" accept="application/pdf,image/jpeg,image/png" className="sr-only" onChange={(evento) => { void substituir(evento.target.files); evento.target.value = ""; }} />
    </div>
  );
}
