"use client";

import { useEffect, useMemo, useState } from "react";
import { User, Users } from "lucide-react";
import apiClient from "@/lib/api-client";
import {
  iniciaisResponsavel,
  opcoesCadastroResponsavel,
  type EuVisao,
} from "@/lib/financeiro-visao";
import { SeletorLista } from "./SeletorLista";

type EuResposta = {
  id?: number;
  nome?: string;
  permissoes?: Record<string, boolean>;
  visao?: EuVisao;
};

export function CampoResponsavel({
  valor,
  compartilhado,
  onChange,
  preservarVazio = false,
}: {
  valor: string;
  compartilhado: boolean;
  onChange: (proximo: { responsavel_usuario_id: string; compartilhado: boolean; nome?: string }) => void;
  preservarVazio?: boolean;
}) {
  const [eu, setEu] = useState<EuResposta | null>(null);
  useEffect(() => {
    apiClient.get<EuResposta>("/financeiro/eu/").then((resposta) => setEu(resposta.data)).catch(() => setEu(null));
  }, []);
  const usuarioId = eu?.id || eu?.visao?.usuario_id || 0;
  const permissoes = eu?.permissoes || eu?.visao?.permissoes || {};
  const pessoas = eu?.visao?.responsaveis || [];
  const opcoes = useMemo(() => {
    if (!usuarioId) return [];
    return opcoesCadastroResponsavel({
      usuarioId,
      nomeUsuario: eu?.nome || "",
      pessoas,
      permissoes,
      atualId: valor,
      atualCompartilhado: compartilhado,
    });
  }, [compartilhado, eu?.nome, permissoes, pessoas, usuarioId, valor]);
  const escolha = compartilhado ? "compartilhada" : (valor || (preservarVazio ? "" : String(usuarioId || "")));

  return (
    <SeletorLista
      rotulo="Responsável financeiro"
      valor={escolha}
      placeholder={preservarVazio && !escolha ? "Sem responsável" : "Selecione"}
      pesquisar={opcoes.length > 6}
      rotuloBusca="Buscar responsável"
      opcoes={opcoes.map((opcao) => ({
        valor: opcao.valor,
        rotulo: opcao.rotulo,
        icone: opcao.compartilhado
          ? <Users className="h-4 w-4 text-emerald-700" />
          : (
            <span className="inline-flex h-7 w-7 items-center justify-center rounded-full bg-slate-100 text-[10px] font-bold text-slate-700">
              {opcao.eu ? <User className="h-3.5 w-3.5" /> : iniciaisResponsavel(opcao.nome)}
            </span>
          ),
      }))}
      onChange={(proximo) => {
        if (proximo === "compartilhada") onChange({ responsavel_usuario_id: "", compartilhado: true, nome: "" });
        else {
          const pessoa = opcoes.find((opcao) => opcao.valor === proximo);
          onChange({ responsavel_usuario_id: proximo, compartilhado: false, nome: pessoa?.nome || "" });
        }
      }}
    />
  );
}
