"use client";

import Link from "next/link";
import { useParams } from "next/navigation";
import { useCallback, useEffect, useState } from "react";
import { ExternalLink, MapPin, Pencil, Plus, Search, ShieldCheck, Trash2, Watch } from "lucide-react";
import { EscolherPessoa, usePessoas } from "@/components/lwk-saude/EscolherPessoa";
import { quando } from "@/components/lwk-saude/pessoa/situacao";
import { BotaoPrimario, Cartao, Titulo } from "@/components/lwk-saude/SaudeShell";
import { consultaCep, formatarCep } from "@/lib/consulta-cep";
import { mensagemErro, SaudeAPI, type AreaSegura, type EnderecoEncontrado, type LocalizacaoPessoa } from "@/lib/lwk-saude-api";

const CAMPO = "min-h-[44px] w-full rounded-xl border border-[#CBD5E1] bg-white px-3 text-sm focus:border-[#0F766E] focus:outline-none";

function distancia(m: number) {
  return m < 1000 ? `${Math.round(m / 10) * 10} m` : `${(m / 1000).toFixed(1).replace(".0", "").replace(".", ",")} km`;
}

/** "-21.17, -47.81" colado do Google Maps. */
function lerCoordenadas(texto: string): { latitude: number; longitude: number } | null {
  const m = texto.trim().match(/^(-?\d{1,2}(?:\.\d+)?)\s*[,;\s]\s*(-?\d{1,3}(?:\.\d+)?)$/);
  if (!m) return null;
  const latitude = Number(m[1]);
  const longitude = Number(m[2]);
  return Math.abs(latitude) <= 90 && Math.abs(longitude) <= 180 ? { latitude, longitude } : null;
}

function FormArea({
  pessoaId,
  area,
  raios,
  posicaoRelogio,
  aoSalvar,
  aoCancelar,
}: {
  pessoaId: number;
  area: AreaSegura | null;
  raios: number[];
  posicaoRelogio: { latitude: number; longitude: number; endereco: string } | null;
  aoSalvar: () => void;
  aoCancelar: () => void;
}) {
  const [nome, setNome] = useState(area?.nome ?? "");
  const [busca, setBusca] = useState("");
  const [resultados, setResultados] = useState<EnderecoEncontrado[] | null>(null);
  const [escolhido, setEscolhido] = useState<EnderecoEncontrado | null>(
    area ? { endereco: area.endereco, latitude: area.latitude, longitude: area.longitude } : null,
  );
  const [cep, setCep] = useState("");
  const [numero, setNumero] = useState("");
  const [raio, setRaio] = useState(area?.raio_m ?? 1000);
  const [erro, setErro] = useState("");
  const [ocupado, setOcupado] = useState(false);

  async function buscar(e?: React.FormEvent) {
    e?.preventDefault();
    const coord = lerCoordenadas(busca);
    if (coord) {
      setEscolhido({ endereco: `Coordenadas ${coord.latitude}, ${coord.longitude}`, ...coord });
      setResultados(null);
      return;
    }
    setOcupado(true);
    setErro("");
    try {
      const lista = await SaudeAPI.buscarEndereco(busca);
      setResultados(lista);
      if (!lista.length) setErro("Endereço não encontrado. Confira rua, número e cidade, ou cole as coordenadas do Google Maps.");
    } catch (falha) {
      setErro(mensagemErro(falha, "A busca de endereço não respondeu."));
    } finally {
      setOcupado(false);
    }
  }

  /** CEP (consulta já usada no CRM e na clínica) + número -> rua certa -> coordenadas. */
  async function buscarPorCep() {
    setOcupado(true);
    setErro("");
    try {
      const end = await consultaCep(cep);
      if (!end || !end.logradouro) {
        setErro("CEP não encontrado ou sem rua. Digite o endereço no campo abaixo.");
        return;
      }
      const consulta = [`${end.logradouro}${numero.trim() ? `, ${numero.trim()}` : ""}`, end.bairro, `${end.cidade} - ${end.uf}`]
        .filter(Boolean)
        .join(", ");
      setBusca(consulta);
      let lista = await SaudeAPI.buscarEndereco(consulta);
      if (!lista.length && numero.trim()) {
        // Sem o número o mapa nem sempre acha; tenta só a rua.
        lista = await SaudeAPI.buscarEndereco(`${end.logradouro}, ${end.bairro}, ${end.cidade} - ${end.uf}`);
      }
      setResultados(lista);
      if (!lista.length) setErro("Não achei esse endereço no mapa. Confira o número ou cole as coordenadas do Google Maps.");
    } catch (falha) {
      setErro(mensagemErro(falha, "A busca de endereço não respondeu."));
    } finally {
      setOcupado(false);
    }
  }

  async function salvar() {
    if (!escolhido) {
      setErro("Escolha o endereço da área.");
      return;
    }
    setOcupado(true);
    setErro("");
    const dados = { nome, endereco: escolhido.endereco, latitude: escolhido.latitude, longitude: escolhido.longitude, raio_m: raio };
    try {
      if (area) await SaudeAPI.salvarArea(area.id, dados);
      else await SaudeAPI.criarArea(pessoaId, dados);
      aoSalvar();
    } catch (falha) {
      setErro(mensagemErro(falha, "Não foi possível salvar a área."));
    } finally {
      setOcupado(false);
    }
  }

  return (
    <div className="space-y-3 rounded-2xl border border-[#99F6E4] bg-[#F0FDFA] p-4">
      <h3 className="font-semibold text-[#0F766E]">{area ? `Editar ${area.nome}` : "Nova área segura"}</h3>
      <label className="block text-sm">
        <span className="text-gray-700">Nome</span>
        <input className={`${CAMPO} mt-1`} value={nome} onChange={(e) => setNome(e.target.value)} placeholder="Casa, Escola, Casa da avó…" maxLength={60} />
      </label>
      <div className="text-sm">
        <span className="text-gray-700">CEP e número (mais preciso)</span>
        <div className="mt-1 flex gap-2">
          <input
            className={CAMPO}
            value={cep}
            onChange={(e) => setCep(formatarCep(e.target.value))}
            placeholder="00000-000"
            inputMode="numeric"
            maxLength={9}
          />
          <input className={`${CAMPO} max-w-[110px]`} value={numero} onChange={(e) => setNumero(e.target.value)} placeholder="Número" maxLength={10} />
          <button
            type="button"
            onClick={buscarPorCep}
            disabled={ocupado || cep.replace(/\D/g, "").length !== 8}
            className="inline-flex min-h-[44px] shrink-0 items-center gap-1 rounded-xl border border-[#0F766E] px-3 font-semibold text-[#0F766E] disabled:opacity-50"
          >
            <Search size={16} /> CEP
          </button>
        </div>
      </div>
      <form onSubmit={buscar} className="text-sm">
        <span className="text-gray-700">Ou digite o endereço</span>
        <div className="mt-1 flex gap-2">
          <input className={CAMPO} value={busca} onChange={(e) => setBusca(e.target.value)} placeholder="Rua, número, bairro e cidade" />
          <button type="submit" disabled={ocupado || busca.trim().length < 5} className="inline-flex min-h-[44px] shrink-0 items-center gap-1 rounded-xl border border-[#0F766E] px-3 font-semibold text-[#0F766E] disabled:opacity-50">
            <Search size={16} /> Buscar
          </button>
        </div>
        <p className="mt-1 text-xs text-gray-500">Também aceita as coordenadas copiadas do Google Maps (ex.: -21.1700, -47.8100).</p>
      </form>
      {posicaoRelogio ? (
        <button
          type="button"
          onClick={() => {
            setEscolhido({ endereco: posicaoRelogio.endereco || "Posição atual do relógio", latitude: posicaoRelogio.latitude, longitude: posicaoRelogio.longitude });
            setResultados(null);
          }}
          className="inline-flex min-h-[40px] items-center gap-1 rounded-xl bg-white px-3 text-sm ring-1 ring-[#E2E8EC]"
        >
          <Watch size={15} /> Usar a posição atual do relógio
        </button>
      ) : null}
      {resultados?.length ? (
        <div className="space-y-1">
          <p className="text-xs text-gray-600">Escolha o endereço certo:</p>
          {resultados.map((r) => (
            <button
              key={`${r.latitude},${r.longitude}`}
              type="button"
              onClick={() => {
                setEscolhido(r);
                setResultados(null);
              }}
              className="block w-full rounded-xl bg-white p-3 text-left text-sm ring-1 ring-[#E2E8EC] hover:ring-[#0F766E]"
            >
              {r.endereco}
            </button>
          ))}
        </div>
      ) : null}
      {escolhido ? (
        <p className="flex flex-wrap items-center gap-2 rounded-xl bg-white p-3 text-sm ring-1 ring-[#E2E8EC]">
          <MapPin size={16} className="shrink-0 text-[#0F766E]" />
          <span className="min-w-0 flex-1">{escolhido.endereco}</span>
          <a
            href={`https://www.openstreetmap.org/?mlat=${escolhido.latitude}&mlon=${escolhido.longitude}#map=17/${escolhido.latitude}/${escolhido.longitude}`}
            target="_blank"
            rel="noopener noreferrer"
            className="inline-flex items-center gap-1 text-xs font-semibold text-[#0F766E] underline"
          >
            Conferir no mapa <ExternalLink size={12} />
          </a>
        </p>
      ) : null}
      <label className="block text-sm">
        <span className="text-gray-700">Avisar quando se afastar mais de</span>
        <select className={`${CAMPO} mt-1`} value={raio} onChange={(e) => setRaio(Number(e.target.value))}>
          {raios.map((r) => (
            <option key={r} value={r}>{distancia(r)}</option>
          ))}
        </select>
      </label>
      {erro ? <p className="rounded-lg bg-red-50 p-2 text-sm text-red-700">{erro}</p> : null}
      <div className="flex justify-end gap-2">
        <button type="button" onClick={aoCancelar} className="min-h-[44px] rounded-xl px-4 text-sm hover:bg-white">Cancelar</button>
        <BotaoPrimario onClick={salvar} disabled={ocupado || !nome.trim() || !escolhido}>{ocupado ? "Salvando…" : "Salvar área"}</BotaoPrimario>
      </div>
    </div>
  );
}

export default function LocalizacaoSaudePage() {
  const { slug } = useParams<{ slug: string }>();
  const { pessoas, escolhida, escolher } = usePessoas();
  const [dados, setDados] = useState<LocalizacaoPessoa | null>(null);
  const [erro, setErro] = useState("");
  const [aceite, setAceite] = useState(false);
  const [editando, setEditando] = useState<AreaSegura | "nova" | null>(null);

  // Vindo da página da pessoa (?pessoa=ID).
  useEffect(() => {
    const id = Number(new URL(window.location.href).searchParams.get("pessoa") || 0);
    if (id) escolher(id);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  const carregar = useCallback(() => {
    if (!escolhida) return;
    SaudeAPI.localizacao(escolhida)
      .then((d) => {
        setDados(d);
        setErro("");
      })
      .catch((e) => setErro(mensagemErro(e, "Não foi possível carregar a localização.")));
  }, [escolhida]);

  useEffect(() => {
    setDados(null);
    setEditando(null);
    setAceite(false);
    carregar();
    const timer = window.setInterval(carregar, 60_000);
    return () => window.clearInterval(timer);
  }, [carregar]);

  async function ligar(ativa: boolean) {
    if (!escolhida) return;
    if (!ativa && !window.confirm("Desligar a localização? O histórico de posições desta pessoa será apagado e os avisos de área param.")) return;
    try {
      setDados(await SaudeAPI.autorizarLocalizacao(escolhida, ativa, aceite));
    } catch (e) {
      setErro(mensagemErro(e));
    }
  }

  async function alternarArea(area: AreaSegura) {
    try {
      await SaudeAPI.salvarArea(area.id, { ativo: !area.ativo });
      carregar();
    } catch (e) {
      setErro(mensagemErro(e));
    }
  }

  async function excluirArea(area: AreaSegura) {
    if (!window.confirm(`Excluir a área ${area.nome}?`)) return;
    try {
      await SaudeAPI.excluirArea(area.id);
      carregar();
    } catch (e) {
      setErro(mensagemErro(e));
    }
  }

  const pessoa = pessoas?.find((p) => p.id === escolhida);
  const ultima = dados?.ultima;
  const posicaoAntiga = ultima ? Date.now() - new Date(ultima.em).getTime() > 40 * 60 * 1000 : false;

  return (
    <>
      <Titulo
        titulo="Localização"
        subtitulo="Área segura: avisa por WhatsApp e e-mail quando a pessoa se afasta do endereço combinado. A posição vem do app LWK Saúde no relógio."
        acao={pessoas ? <EscolherPessoa pessoas={pessoas} escolhida={escolhida} aoEscolher={escolher} /> : null}
      />
      {erro ? <p className="mb-4 rounded-xl bg-red-50 p-3 text-sm text-red-700">{erro}</p> : null}
      {pessoas?.length === 0 ? <Cartao><p className="text-sm text-gray-500">Cadastre uma pessoa primeiro.</p></Cartao> : null}
      {escolhida && !dados && !erro ? <p className="text-sm text-gray-500">Carregando…</p> : null}

      {dados && pessoa ? (
        <div className="grid grid-cols-1 gap-4 [&>*]:min-w-0 lg:grid-cols-2">
          {/* Autorização */}
          <Cartao>
            <h2 className="mb-2 flex items-center gap-2 font-semibold"><ShieldCheck size={18} className="text-[#0F766E]" /> Autorização</h2>
            {dados.ativa ? (
              <>
                <p className="text-sm text-gray-700">
                  Localização <b className="text-emerald-700">ligada</b> desde {quando(dados.autorizada_em)}
                  {dados.autorizada_por ? ` por ${dados.autorizada_por}` : ""}.
                </p>
                <p className="mt-1 text-xs text-gray-500">As posições ficam guardadas por {dados.dias_guardados} dias e só os contatos de alerta recebem o link do mapa.</p>
                <button type="button" onClick={() => ligar(false)} className="mt-3 min-h-[40px] rounded-lg px-3 text-sm font-medium text-red-700 hover:bg-red-50">
                  Desligar e apagar o histórico
                </button>
              </>
            ) : (
              <>
                <p className="text-sm text-gray-700">A localização de {pessoa.nome} está <b>desligada</b>. O relógio não envia nenhuma posição.</p>
                <label className="mt-3 flex items-start gap-2 text-sm text-gray-700">
                  <input type="checkbox" checked={aceite} onChange={(e) => setAceite(e.target.checked)} className="mt-1 h-5 w-5 shrink-0" />
                  <span>{dados.termo}</span>
                </label>
                <BotaoPrimario className="mt-3" onClick={() => ligar(true)} disabled={!aceite}>
                  <MapPin size={16} /> Ligar localização
                </BotaoPrimario>
              </>
            )}
            {!dados.tem_relogio_direto ? (
              <p className="mt-3 rounded-xl bg-amber-50 p-3 text-sm text-amber-800">
                A posição vem do app LWK Saúde instalado no relógio.{" "}
                <Link href={`/loja/${slug}/lwk-saude/pessoas/${pessoa.id}`} className="font-semibold underline">Pareie o relógio</Link> na página da pessoa.
              </p>
            ) : dados.ativa && dados.relogio_permite === true ? (
              <p className="mt-3 rounded-xl bg-emerald-50 p-3 text-sm text-emerald-800">
                O relógio liberou a localização. Ele envia a posição a cada 15 minutos (último envio {quando(dados.relogio_ultimo_envio)}).
              </p>
            ) : dados.ativa && dados.relogio_permite === false ? (
              <p className="mt-3 rounded-xl bg-amber-50 p-3 text-sm text-amber-800">
                <b>Falta liberar no relógio.</b> O relógio mostra um aviso do LWK Saúde: toque nele (ou abra o app LWK Saúde) e escolha <b>Permitir</b> e depois <b>Permitir o tempo todo</b> na localização.
              </p>
            ) : dados.ativa ? (
              <p className="mt-3 rounded-xl bg-sky-50 p-3 text-sm text-sky-900">
                Aguardando o relógio confirmar (próximo envio em até 15 min; último {quando(dados.relogio_ultimo_envio)}). Para agilizar, abra o app LWK Saúde no relógio e toque em <b>Permitir</b> na localização.
              </p>
            ) : null}
          </Cartao>

          {/* Última posição */}
          <Cartao>
            <h2 className="mb-2 flex items-center gap-2 font-semibold"><MapPin size={18} className="text-[#0F766E]" /> Última posição</h2>
            {!dados.ativa ? (
              <p className="text-sm text-gray-500">Ligue a localização para ver a posição.</p>
            ) : !ultima ? (
              <p className="text-sm text-gray-500">Nenhuma posição recebida ainda. O relógio envia a cada 15 minutos, com Wi-Fi ou 4G.</p>
            ) : (
              <div className="space-y-2 text-sm">
                <p className="text-base font-semibold text-gray-900">
                  {ultima.endereco || `${ultima.latitude.toFixed(5)}, ${ultima.longitude.toFixed(5)}`}
                </p>
                {ultima.endereco ? <p className="text-xs text-gray-500">Endereço aproximado pela posição do relógio.</p> : null}
                <p className={posicaoAntiga ? "text-amber-700" : "text-gray-800"}>
                  {quando(ultima.em)}
                  {posicaoAntiga ? " · posição antiga, pode não ser a atual" : ""}
                  {ultima.precisao_m != null ? ` · erro de até ${distancia(ultima.precisao_m)}` : ""}
                </p>
                {ultima.area_mais_proxima ? (
                  <p
                    className={`w-fit rounded-full px-3 py-1 text-xs font-semibold ${ultima.area_mais_proxima.dentro ? "bg-emerald-50 text-emerald-800" : "bg-red-50 text-red-700"}`}
                  >
                    {ultima.area_mais_proxima.dentro
                      ? `Dentro de ${ultima.area_mais_proxima.nome}`
                      : `A ${distancia(ultima.area_mais_proxima.distancia_m)} de ${ultima.area_mais_proxima.nome}`}
                  </p>
                ) : null}
                <a href={ultima.mapa} target="_blank" rel="noopener noreferrer" className="inline-flex min-h-[44px] items-center gap-2 rounded-xl border border-[#0F766E] px-4 font-semibold text-[#0F766E]">
                  Abrir no mapa <ExternalLink size={14} />
                </a>
              </div>
            )}
          </Cartao>

          {/* Áreas */}
          <Cartao className="lg:col-span-2">
            <div className="mb-3 flex flex-wrap items-center justify-between gap-2">
              <h2 className="font-semibold">Áreas seguras</h2>
              {editando === null ? (
                <BotaoPrimario onClick={() => setEditando("nova")}><Plus size={16} /> Nova área</BotaoPrimario>
              ) : null}
            </div>
            <p className="mb-3 text-xs text-gray-500">
              Saiu de todas as áreas ativas: os contatos recebem o aviso com o link do mapa. Ao voltar para alguma, recebem outro aviso. A posição tem erro de alguns metros; o aviso só sai quando o relógio está claramente fora.
            </p>
            {editando !== null ? (
              <div className="mb-3">
                <FormArea
                  pessoaId={pessoa.id}
                  area={editando === "nova" ? null : editando}
                  raios={dados.raios}
                  posicaoRelogio={ultima ? { latitude: ultima.latitude, longitude: ultima.longitude, endereco: ultima.endereco } : null}
                  aoSalvar={() => {
                    setEditando(null);
                    carregar();
                  }}
                  aoCancelar={() => setEditando(null)}
                />
              </div>
            ) : null}
            {dados.areas.length === 0 && editando === null ? <p className="text-sm text-gray-500">Nenhuma área cadastrada.</p> : null}
            <ul className="grid grid-cols-1 gap-2 [&>*]:min-w-0 md:grid-cols-2">
              {dados.areas.map((a) => (
                <li key={a.id} className={`flex flex-col gap-2 rounded-xl p-3 ring-1 ring-[#E2E8EC] ${a.ativo ? "bg-white" : "bg-gray-50 opacity-70"}`}>
                  <div className="flex items-start gap-2">
                    <MapPin size={18} className="mt-0.5 shrink-0 text-[#0F766E]" />
                    <div className="min-w-0 flex-1">
                      <p className="font-semibold">{a.nome} <span className="font-normal text-gray-500">· até {distancia(a.raio_m)}</span></p>
                      <p className="truncate text-xs text-gray-500">{a.endereco || `${a.latitude.toFixed(5)}, ${a.longitude.toFixed(5)}`}</p>
                    </div>
                  </div>
                  <div className="flex flex-wrap gap-1">
                    <button type="button" onClick={() => alternarArea(a)} className="min-h-[36px] rounded-lg px-2 text-xs ring-1 ring-[#E2E8EC]">
                      {a.ativo ? "Pausar" : "Ativar"}
                    </button>
                    <button type="button" onClick={() => setEditando(a)} className="inline-flex min-h-[36px] items-center gap-1 rounded-lg px-2 text-xs ring-1 ring-[#E2E8EC]">
                      <Pencil size={13} /> Editar
                    </button>
                    <button type="button" onClick={() => excluirArea(a)} className="inline-flex min-h-[36px] items-center gap-1 rounded-lg px-2 text-xs text-red-700 hover:bg-red-50">
                      <Trash2 size={13} /> Excluir
                    </button>
                  </div>
                </li>
              ))}
            </ul>
          </Cartao>
        </div>
      ) : null}
    </>
  );
}
