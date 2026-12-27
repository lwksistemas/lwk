"use client";

import { useEffect, useState } from "react";
import { AvisoWhatsApp, BotaoPrimario, Cartao, Titulo } from "@/components/lwk-saude/SaudeShell";
import {
  AlertasAPI,
  mensagemErro,
  type ConfigMensagemSaude,
  type ContatoAlerta,
  type EnvioAlerta,
  type MensagemReferenciaSaude,
} from "@/lib/lwk-saude-api";

export default function MensagensSaudePage() {
  const [cfg, setCfg] = useState<ConfigMensagemSaude | null>(null);
  const [ref, setRef] = useState<MensagemReferenciaSaude | null>(null);
  const [contatos, setContatos] = useState<ContatoAlerta[]>([]);
  const [contatoId, setContatoId] = useState("");
  const [erro, setErro] = useState("");
  const [salvando, setSalvando] = useState(false);
  const [enviando, setEnviando] = useState(false);
  const [resultado, setResultado] = useState<EnvioAlerta[] | null>(null);

  useEffect(() => {
    Promise.all([AlertasAPI.configMensagem(), AlertasAPI.mensagemReferencia(), AlertasAPI.contatos()])
      .then(([c, r, lista]) => {
        setCfg(c);
        setRef(r);
        setContatos(lista.filter((x) => x.ativo && x.whatsapp));
      })
      .catch((e) => setErro(mensagemErro(e, "Não foi possível carregar as mensagens.")));
  }, []);

  async function salvar(parcial: Partial<ConfigMensagemSaude>) {
    if (!cfg) return;
    setSalvando(true);
    setErro("");
    try {
      const novo = await AlertasAPI.salvarConfigMensagem({ ...cfg, ...parcial });
      setCfg(novo);
      setRef(await AlertasAPI.mensagemReferencia());
    } catch (e) {
      setErro(mensagemErro(e, "Não foi possível salvar."));
    } finally {
      setSalvando(false);
    }
  }

  async function testar() {
    if (!contatoId) {
      setErro("Escolha o contato que vai receber o teste.");
      return;
    }
    setEnviando(true);
    setErro("");
    setResultado(null);
    try {
      setResultado(await AlertasAPI.enviarTesteMensagem(Number(contatoId)));
    } catch (e) {
      setErro(mensagemErro(e, "Não foi possível enviar o teste."));
    } finally {
      setEnviando(false);
    }
  }

  return (
    <>
      <Titulo titulo="Mensagens do WhatsApp" subtitulo="Botões no lugar do link, banner institucional e teste do canal." />
      <AvisoWhatsApp />
      {erro ? <p className="mb-4 rounded-xl bg-red-50 px-4 py-3 text-sm text-red-700">{erro}</p> : null}
      <div className="grid gap-4 lg:grid-cols-2">
        <Cartao>
          <h2 className="font-semibold text-gray-900">Envio</h2>
          <p className="mt-1 text-sm text-gray-500">Os alertas reais continuam com o link visível até a conferência das capturas do WhatsApp.</p>
          <label className="mt-4 flex items-start gap-3 text-sm">
            <input type="checkbox" className="mt-1" checked={!!cfg?.mensagens_interativas} disabled={!cfg || salvando} onChange={(e) => salvar({ mensagens_interativas: e.target.checked })} />
            <span><b>Mensagens com botão</b><br />O link de mapa, confirmação ou relatório vira botão. Se o botão falhar, sai o texto com o link.</span>
          </label>
          <label className="mt-3 flex items-start gap-3 text-sm">
            <input type="checkbox" className="mt-1" checked={!!cfg?.banner} disabled={!cfg || salvando} onChange={(e) => salvar({ banner: e.target.checked })} />
            <span><b>Banner LWK Saúde</b><br />Faixa institucional, sem dado da pessoa. Se a imagem falhar, a mensagem sai só com o botão.</span>
          </label>
          <label className="mt-3 flex items-start gap-3 text-sm">
            <input type="checkbox" className="mt-1" checked={!!cfg?.somente_teste} disabled={!cfg || salvando} onChange={(e) => salvar({ somente_teste: e.target.checked })} />
            <span><b>Botão só nas mensagens de teste</b><br />Mantenha ligado até aprovar as capturas reais. Os alertas de verdade seguem com o link.</span>
          </label>
        </Cartao>
        <Cartao>
          <h2 className="font-semibold text-gray-900">Enviar teste</h2>
          <p className="mt-1 text-sm text-gray-500">Só para contato já cadastrado. A mensagem diz que não existe ocorrência real.</p>
          <select value={contatoId} onChange={(e) => setContatoId(e.target.value)} className="mt-4 w-full rounded-xl border border-[#E2E8EC] px-3 py-2 text-sm">
            <option value="">Escolha o contato</option>
            {contatos.map((c) => <option key={c.id} value={c.id}>{c.nome}</option>)}
          </select>
          <BotaoPrimario className="mt-3" disabled={enviando || !contatoId} onClick={testar}>{enviando ? "Enviando…" : "Enviar teste no WhatsApp"}</BotaoPrimario>
          {resultado ? (
            <ul className="mt-3 space-y-1 text-sm">
              {resultado.map((e, i) => (
                <li key={i}>{e.canal}: {e.ok ? "enviado" : e.erro || "falhou"}</li>
              ))}
            </ul>
          ) : null}
        </Cartao>
      </div>
      <Cartao className="mt-4">
        <h2 className="font-semibold text-gray-900">Mensagem de referência</h2>
        {ref?.banner ? <img src={ref.banner_url} alt="Banner LWK Saúde" className="mt-3 w-full max-w-xl rounded-xl" /> : null}
        <p className="mt-3 text-sm text-gray-500">No WhatsApp, o link some e entra o botão. O endereço continua no texto.</p>
        {ref?.botoes?.length ? (
          <div className="mt-3 flex flex-wrap gap-2">
            {ref.botoes.map((b) => (
              <span key={b.displayText} className="rounded-xl bg-[#0F766E] px-4 py-2 text-sm font-semibold text-white">{b.displayText}</span>
            ))}
          </div>
        ) : <p className="mt-3 text-sm text-amber-700">Esta prévia ainda não tem link para virar botão.</p>}
        <pre className="mt-3 overflow-x-auto whitespace-pre-wrap rounded-xl bg-[#F3F6F8] p-4 text-sm text-gray-800">{ref?.texto_botao || "Carregando…"}</pre>
      </Cartao>
    </>
  );
}
