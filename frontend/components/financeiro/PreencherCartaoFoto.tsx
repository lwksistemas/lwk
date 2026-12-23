"use client";

import { useEffect, useRef, useState } from "react";
import { Camera, Image as ImageIcon } from "lucide-react";
import type { LeituraCartao } from "@/lib/cartao-ocr";
import { encerrarOcrCartao, reconhecerCartaoNaImagem } from "@/lib/cartao-ocr-motor";

const TIPOS = ["image/jpeg", "image/jpg", "image/png", "image/webp"];

function pararFluxo(fluxo: MediaStream | null) {
  fluxo?.getTracks().forEach((faixa) => faixa.stop());
}

export function PreencherCartaoFoto({
  onLeitura,
}: {
  onLeitura: (leitura: LeituraCartao) => void;
}) {
  const videoRef = useRef<HTMLVideoElement | null>(null);
  const arquivoRef = useRef<HTMLInputElement | null>(null);
  const fluxoRef = useRef<MediaStream | null>(null);
  const urlRef = useRef<string>("");
  const canceladoRef = useRef(false);
  const [camera, setCamera] = useState(false);
  const [previa, setPrevia] = useState("");
  const [processando, setProcessando] = useState(false);
  const [aviso, setAviso] = useState("");
  const [arquivoAtual, setArquivoAtual] = useState<Blob | null>(null);
  const [cameraPronta, setCameraPronta] = useState(false);

  function limparUrl() {
    if (urlRef.current) URL.revokeObjectURL(urlRef.current);
    urlRef.current = "";
  }

  function encerrarCamera() {
    pararFluxo(fluxoRef.current);
    fluxoRef.current = null;
    if (videoRef.current) videoRef.current.srcObject = null;
    setCamera(false);
  }

  function descartarTudo() {
    canceladoRef.current = true;
    encerrarCamera();
    limparUrl();
    setPrevia("");
    setArquivoAtual(null);
    setProcessando(false);
    void encerrarOcrCartao();
  }

  useEffect(() => () => {
    canceladoRef.current = true;
    pararFluxo(fluxoRef.current);
    if (urlRef.current) URL.revokeObjectURL(urlRef.current);
    void encerrarOcrCartao();
  }, []);

  useEffect(() => {
    if (!camera) return;
    const relogio = window.setInterval(() => {
      if (videoRef.current && (videoRef.current.videoWidth || videoRef.current.readyState >= 2)) setCameraPronta(true);
    }, 200);
    return () => window.clearInterval(relogio);
  }, [camera]);

  async function abrirCamera() {
    setAviso("");
    if (!navigator.mediaDevices?.getUserMedia) {
      setAviso("A câmera não está disponível neste aparelho. Selecione uma foto ou preencha o cadastro manualmente.");
      return;
    }
    try {
      const fluxo = await navigator.mediaDevices.getUserMedia({
        audio: false,
        video: { facingMode: { ideal: "environment" }, width: { ideal: 1280 }, height: { ideal: 720 } },
      });
      fluxoRef.current = fluxo;
      setCameraPronta(false);
      setCamera(true);
      setPrevia("");
      setArquivoAtual(null);
    } catch {
      setAviso("Não foi possível usar a câmera. Selecione uma foto ou preencha o cadastro manualmente.");
    }
  }

  function capturar() {
    const video = videoRef.current;
    const largura = video?.videoWidth || video?.clientWidth || 0;
    const altura = video?.videoHeight || video?.clientHeight || 0;
    if (!video || !largura || !altura) {
      setAviso("Aguarde a imagem da câmera aparecer e toque em Capturar foto.");
      return;
    }
    const canvas = document.createElement("canvas");
    canvas.width = largura;
    canvas.height = altura;
    canvas.getContext("2d")?.drawImage(video, 0, 0);
    canvas.toBlob((blob) => {
      canvas.width = 0;
      canvas.height = 0;
      if (!blob) return;
      encerrarCamera();
      limparUrl();
      urlRef.current = URL.createObjectURL(blob);
      setArquivoAtual(blob);
      setPrevia(urlRef.current);
    }, "image/jpeg", 0.92);
  }

  function escolherArquivo(arquivo: File | undefined) {
    setAviso("");
    if (!arquivo) return;
    if (!TIPOS.includes(arquivo.type) && !/\.(jpe?g|png|webp)$/i.test(arquivo.name)) {
      setAviso("Selecione uma imagem JPG, JPEG, PNG ou WebP.");
      return;
    }
    encerrarCamera();
    limparUrl();
    urlRef.current = URL.createObjectURL(arquivo);
    setArquivoAtual(arquivo);
    setPrevia(urlRef.current);
  }

  async function usarFoto() {
    if (!arquivoAtual) return;
    canceladoRef.current = false;
    setProcessando(true);
    setAviso("");
    try {
      const leitura = await reconhecerCartaoNaImagem(arquivoAtual, () => canceladoRef.current);
      if (canceladoRef.current) return;
      onLeitura(leitura);
      limparUrl();
      setPrevia("");
      setArquivoAtual(null);
    } catch (falha) {
      if ((falha as Error).message !== "cancelado") {
        setAviso("Não foi possível identificar os dados com segurança. Preencha o cadastro manualmente.");
      }
    } finally {
      setProcessando(false);
      void encerrarOcrCartao();
    }
  }

  return (
    <section className="mb-4 rounded-2xl border border-slate-200 bg-slate-50 p-3 sm:p-4" aria-labelledby="foto-cartao-titulo">
      <h3 id="foto-cartao-titulo" className="text-sm font-semibold text-slate-800">Preencher dados pela foto do cartão</h3>
      <p className="mt-1 text-sm text-slate-600">Fotografe seu cartão para preencher automaticamente os dados de cadastro.</p>
      <div className="mt-3 flex flex-wrap gap-2">
        <button type="button" className="inline-flex items-center gap-2 rounded-xl bg-slate-900 px-3 py-2 text-sm font-semibold text-white" onClick={() => void abrirCamera()}>
          <Camera className="h-4 w-4" /> Tirar foto
        </button>
        <button type="button" className="inline-flex items-center gap-2 rounded-xl border border-slate-300 bg-white px-3 py-2 text-sm font-semibold text-slate-800" onClick={() => arquivoRef.current?.click()}>
          <ImageIcon className="h-4 w-4" /> Selecionar foto
        </button>
        <input
          ref={arquivoRef}
          type="file"
          accept="image/jpeg,image/jpg,image/png,image/webp,.jpg,.jpeg,.png,.webp"
          className="hidden"
          aria-label="Selecionar foto do cartão"
          onChange={(evento) => {
            escolherArquivo(evento.target.files?.[0]);
            evento.target.value = "";
          }}
        />
      </div>
      <p className="mt-3 text-xs font-medium text-slate-600">Processamento seguro no seu dispositivo. A fotografia não será enviada nem armazenada em nossos servidores.</p>
      {aviso && <p className="mt-2 text-sm text-amber-800">{aviso}</p>}
      {processando && (
        <div className="mt-3 flex items-center justify-between gap-2 rounded-xl bg-white px-3 py-2 text-sm text-slate-700 ring-1 ring-slate-200">
          <span>Identificando os dados do cartão...</span>
          <button type="button" className="text-sm font-semibold text-slate-600" onClick={descartarTudo}>Cancelar</button>
        </div>
      )}
      {camera && (
        <div className="mt-3 space-y-3">
          <div className="relative overflow-hidden rounded-2xl bg-black">
            <video
              ref={(elemento) => {
                videoRef.current = elemento;
                if (elemento && fluxoRef.current && elemento.srcObject !== fluxoRef.current) {
                  elemento.srcObject = fluxoRef.current;
                  void elemento.play().catch(() => undefined);
                }
              }}
              className="aspect-[4/3] w-full object-cover"
              playsInline
              muted
              autoPlay
              onLoadedData={() => setCameraPronta(true)}
            />
            <div className="pointer-events-none absolute inset-6 rounded-2xl border-2 border-white/90 shadow-[0_0_0_999px_rgba(0,0,0,0.35)]" />
          </div>
          <div className="flex flex-wrap gap-2">
            <button type="button" className="rounded-xl bg-emerald-600 px-3 py-2 text-sm font-semibold text-white disabled:opacity-60" disabled={!cameraPronta} onClick={capturar}>Capturar foto</button>
            <button type="button" className="rounded-xl border px-3 py-2 text-sm font-semibold" onClick={() => { encerrarCamera(); setAviso(""); }}>Cancelar câmera</button>
          </div>
          <ul className="list-disc space-y-1 pl-5 text-xs text-slate-600">
            <li>Posicione o cartão dentro da área indicada.</li>
            <li>Utilize um ambiente bem iluminado.</li>
            <li>Evite reflexos sobre o cartão.</li>
            <li>Cubra os números, deixando visíveis somente os últimos quatro dígitos.</li>
            <li>Não fotografe o código de segurança.</li>
          </ul>
        </div>
      )}
      {previa && !camera && (
        <div className="mt-3 space-y-3">
          <img src={previa} alt="Prévia temporária da foto do cartão" className="max-h-48 w-full rounded-2xl object-contain bg-white" />
          <div className="flex flex-wrap gap-2">
            <button type="button" className="rounded-xl border px-3 py-2 text-sm font-semibold" onClick={() => { limparUrl(); setPrevia(""); setArquivoAtual(null); void abrirCamera(); }}>Tirar novamente</button>
            <button type="button" className="rounded-xl bg-emerald-600 px-3 py-2 text-sm font-semibold text-white" disabled={processando} onClick={() => void usarFoto()}>Utilizar foto</button>
            <button type="button" className="rounded-xl border px-3 py-2 text-sm font-semibold" onClick={() => { limparUrl(); setPrevia(""); setArquivoAtual(null); }}>Descartar foto</button>
          </div>
        </div>
      )}
    </section>
  );
}
