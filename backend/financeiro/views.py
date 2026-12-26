from datetime import date, datetime
from io import BytesIO

from django.http import FileResponse
from django.utils import timezone
from rest_framework import status
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from core.api_support import GetObjectMixin
from core.tenant_access import user_can_access_loja

from .categoria_service import (
    CategoriaInvalida,
    CategoriaProtegida,
)
from .categoria_service import apresentar as apresentar_categoria
from .categoria_service import atualizar as atualizar_categoria
from .categoria_service import criar as criar_categoria
from .categoria_service import excluir as excluir_categoria
from .categoria_service import importar as importar_categorias
from .categoria_service import listar as listar_categorias
from .categoria_service import situacao as situacao_categoria
from .categoria_service import sugestoes as sugestoes_categoria
from .conta_service import (
    AjustePendente,
    ContaInvalida,
    ContaProtegida,
    apresentar,
    atualizar,
    criar,
    excluir,
    extrato,
    historico,
    listar,
    situacao,
    vinculos,
)
from .eu_service import montar_eu
from .instituicoes import INSTITUICOES
from .lancamento_service import (
    LancamentoInvalido,
    LancamentoProtegido,
    atualizar as atualizar_lancamento,
    cancelar,
    confirmar,
    criar as criar_lancamento,
    detalhar,
    duplicar,
    estornar,
    estornar_baixa,
    listar as listar_lancamentos,
    previsao,
)
from .serie_service import (
    apresentar as apresentar_serie,
    criar_serie,
    editar as editar_ocorrencia,
    encerrar as encerrar_serie,
    listar_series,
    pausar as pausar_serie,
    prever_situacao,
    previa as previa_serie,
    reativar as reativar_serie,
)
from .aviso_service import listar_avisos, marcar_lido, salvar_preferencia
from .models import Baixa, Categoria, Comprovante, Conta, Lancamento, Serie
from .painel_service import _partes, montar_painel, saldo_calculado
from .permissao import loja_e_financeira, pode
from .sessao_service import encerrar_outras, encerrar_sessao, listar_sessoes
from .visao_service import VisaoNegada, autorizado, combina, exigir_atribuicao, filtrar_contas, filtrar_lancamentos, ler_responsavel, resolver


def _exigir_sessao_da_loja(request, loja):
    from core.auth_cookies import get_session_id_from_request

    from .sessao_service import validar_sessao

    resultado = validar_sessao(request.user.id, get_session_id_from_request(request), loja.id)
    if not resultado["valid"]:
        return Response(
            {"detail": resultado.get("message") or "Sessão inválida para esta loja."},
            status=403,
        )
    return None


def _loja_atual():
    from superadmin.models import Loja
    from tenants.middleware import get_current_loja_id

    loja_id = get_current_loja_id()
    if not loja_id:
        return None
    return Loja.objects.using("default").select_related("tipo_loja").filter(pk=loja_id).first()


def _data(valor: str | None):
    if not valor:
        return None
    try:
        return datetime.strptime(valor[:10], "%Y-%m-%d").date()
    except ValueError:
        return None


class EuView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request):
        loja = _loja_atual()
        if loja is None or not loja_e_financeira(loja):
            return Response({"detail": "Esta loja não usa o LWK Financeiro."}, status=404)
        negada = _exigir_sessao_da_loja(request, loja)
        if negada is not None:
            return negada
        if not user_can_access_loja(request.user, loja):
            return Response({"detail": "Sem permissão para esta loja."}, status=403)
        return Response(montar_eu(request.user, loja))


class SessoesView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request):
        loja = _loja_atual()
        if loja is None or not loja_e_financeira(loja):
            return Response({"detail": "Esta loja não usa o LWK Financeiro."}, status=404)
        negada = _exigir_sessao_da_loja(request, loja)
        if negada is not None:
            return negada
        if not user_can_access_loja(request.user, loja):
            return Response({"detail": "Sem permissão para esta loja."}, status=403)
        from core.auth_cookies import get_session_id_from_request

        return Response(listar_sessoes(request.user.id, loja.id, get_session_id_from_request(request) or ""))


class EncerrarSessaoView(APIView):
    permission_classes = [IsAuthenticated]

    def post(self, request, session_id: str):
        loja = _loja_atual()
        if loja is None or not loja_e_financeira(loja):
            return Response({"detail": "Esta loja não usa o LWK Financeiro."}, status=404)
        negada = _exigir_sessao_da_loja(request, loja)
        if negada is not None:
            return negada
        if not encerrar_sessao(request.user.id, loja.id, session_id):
            return Response({"detail": "Sessão não encontrada."}, status=404)
        return Response({"ok": True})


class EncerrarOutrasSessoesView(APIView):
    permission_classes = [IsAuthenticated]

    def post(self, request):
        loja = _loja_atual()
        if loja is None or not loja_e_financeira(loja):
            return Response({"detail": "Esta loja não usa o LWK Financeiro."}, status=404)
        negada = _exigir_sessao_da_loja(request, loja)
        if negada is not None:
            return negada
        from core.auth_cookies import get_session_id_from_request

        atual = get_session_id_from_request(request) or ""
        return Response({"encerradas": encerrar_outras(request.user.id, loja.id, atual)})


def _serial_painel(item) -> dict:
    return {
        "id": item.id,
        "tipo": item.tipo,
        "status": item.status,
        "suspensa": item.suspensa,
        "valor": item.valor,
        "valor_pago": item.valor_pago,
        "pagamento": item.data_pagamento,
        "vencimento": item.data_vencimento,
        "categoria": item.categoria.nome if item.categoria_id else (item.categoria_nome or ""),
        "categoria_id": item.categoria_id,
        "subcategoria": item.subcategoria.nome if item.subcategoria_id else "",
        "subcategoria_id": item.subcategoria_id,
        "descricao": item.descricao,
        "conta_id": item.conta_id,
        "conta_destino_id": item.conta_destino_id,
        "responsavel_usuario_id": item.responsavel_usuario_id,
        "compartilhado": item.compartilhado,
        "forma": item.forma,
        "baixas": [
            {
                "id": baixa.id,
                "valor": baixa.valor,
                "pagamento": baixa.data_efetiva,
                "conta_id": baixa.conta_id,
                "estornada": baixa.estornada,
                "forma": baixa.forma,
            }
            for baixa in item.baixas.all()
        ],
    }


def _lancamentos_painel() -> list[dict]:
    return [
        _serial_painel(item)
        for item in Lancamento.objects.select_related("categoria", "subcategoria").prefetch_related("baixas")
    ]


class PainelView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request):
        loja = _loja_atual()
        if loja is None or not loja_e_financeira(loja):
            return Response({"detail": "Esta loja não usa o LWK Financeiro."}, status=404)
        negada = _exigir_sessao_da_loja(request, loja)
        if negada is not None:
            return negada
        if not pode(request.user, loja, "ver_dashboard"):
            return Response({"detail": "Sem permissão para ver o painel financeiro."}, status=403)
        hoje = _data(request.query_params.get("hoje")) or datetime.now().date()
        from .recorrencia_service import preparar_leitura

        visao, recusa = _visao(request, loja)
        if recusa is not None:
            return recusa
        preparar_leitura(hoje)
        contas_loja = filtrar_contas(Conta.objects.all(), visao)
        ids_contas = {conta.id for conta in contas_loja}
        consulta = Lancamento.objects.select_related("categoria", "subcategoria").prefetch_related("baixas")
        todos = [_serial_painel(item) for item in consulta]
        lancamentos = [_serial_painel(item) for item in filtrar_lancamentos(consulta, visao, ids_contas)]
        fluxo_itens = []
        for item in todos:
            if item["tipo"] == "transferencia":
                if item["conta_id"] in ids_contas or item["conta_destino_id"] in ids_contas:
                    fluxo_itens.append(item)
                continue
            if item["conta_id"] in ids_contas:
                fluxo_itens.append(item)
                continue
            if not item["conta_id"] and combina(visao, item["responsavel_usuario_id"], item["compartilhado"]):
                fluxo_itens.append(item)
        contas = [
            {
                "id": conta.id,
                "nome": conta.nome,
                "instituicao": conta.instituicao,
                "instituicao_codigo": conta.instituicao_codigo,
                "tipo": conta.tipo,
                "saldo_inicial": conta.saldo_inicial,
                "data_saldo": conta.data_saldo,
                "ativa": conta.ativa,
                "considerar_disponivel": conta.considerar_disponivel,
                "responsavel_usuario_id": conta.responsavel_usuario_id,
                "compartilhada": conta.compartilhada,
            }
            for conta in contas_loja
        ]
        from financeiro.fatura_service import faturas_fluxo

        corpo = montar_painel(
            hoje,
            (request.query_params.get("periodo") or "mes_atual").strip(),
            lancamentos,
            contas,
            _data(request.query_params.get("inicio")),
            _data(request.query_params.get("fim")),
            faturas_fluxo(hoje, visao),
            fluxo_dias=request.query_params.get("fluxo_dias"),
            fluxo_inicio=_data(request.query_params.get("fluxo_inicio")),
            fluxo_fim=_data(request.query_params.get("fluxo_fim")),
            lancamentos_saldo=todos,
            lancamentos_fluxo=fluxo_itens,
        )
        corpo["visao"] = visao
        if not pode(request.user, loja, "ver_saldos"):
            corpo["saldo"] = None
            corpo["saldo_investimentos"] = None
            corpo["patrimonio"] = None
            corpo["saldos"] = []
            corpo["fluxo"] = {
                **corpo["fluxo"],
                "saldo_atual": None,
                "saldo_projetado": None,
                "menor_saldo": None,
                "pontos": [],
            }
        return Response(corpo)


def _codigo_confirmacao(item, dados) -> str:
    if item.tipo == "transferencia":
        return "transferir"
    from financeiro.painel_service import dinheiro

    restante = dinheiro(item.valor) - dinheiro(item.valor_pago)
    bruto = (dados or {}).get("valor_efetivo")
    if bruto not in (None, ""):
        texto = str(bruto).strip()
        if "," in texto:
            texto = texto.replace(".", "").replace(",", ".")
        efetivo = dinheiro(texto)
        if efetivo < restante:
            return "baixas_parciais"
    return "confirmar_recebimentos" if item.tipo == "receita" else "confirmar_pagamentos"


def _visao(request, loja):
    try:
        return resolver(request.user, loja, request.query_params), None
    except VisaoNegada as exc:
        return None, Response(exc.detalhe, status=exc.codigo)


def _atribuir(request, loja):
    try:
        responsavel_id, compartilhado = ler_responsavel(request.data, request.user.id)
        exigir_atribuicao(request.user, loja, responsavel_id, compartilhado)
        return None
    except VisaoNegada as exc:
        return Response(exc.detalhe, status=exc.codigo)


def _pode_ver(request, loja, usuario_id, compartilhado, mensagem: str):
    if autorizado(request.user, loja, usuario_id, compartilhado):
        return None
    return Response({"detail": mensagem}, status=404)


def _acesso(request, codigos: tuple[str, ...]):
    loja = _loja_atual()
    if loja is None or not loja_e_financeira(loja):
        return None, Response({"detail": "Esta loja não usa o LWK Financeiro."}, status=404)
    negada = _exigir_sessao_da_loja(request, loja)
    if negada is not None:
        return None, negada
    if not any(pode(request.user, loja, codigo) for codigo in codigos):
        return None, Response({"detail": "Sem permissão para esta operação."}, status=403)
    return loja, None


def _recusar_anexo(request, loja):
    if (request.data or {}).get("comprovantes") and not pode(request.user, loja, "anexar_comprovantes"):
        return Response({"detail": "Sem permissão para anexar comprovantes."}, status=403)
    return None


def _ocultar_consulta(request, loja, corpo: dict) -> dict:
    if not pode(request.user, loja, "ver_comprovantes"):
        corpo["comprovantes"] = []
        for baixa in corpo.get("baixas") or []:
            baixa["comprovantes"] = []
    if not pode(request.user, loja, "ver_saldos"):
        corpo["saldo_origem"] = None
        corpo["saldo_destino"] = None
    return corpo


def _resposta_conta(conta: Conta):
    entradas, saidas = _partes(_lancamentos_painel())
    saldo = saldo_calculado(
        {
            "id": conta.id,
            "saldo_inicial": conta.saldo_inicial,
            "tipo": conta.tipo,
            "ativa": conta.ativa,
            "considerar_disponivel": conta.considerar_disponivel,
        },
        entradas,
        saidas,
    )
    return apresentar(conta, saldo, vinculos(conta), historico(conta))


class InstituicoesView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request):
        _, erro = _acesso(request, ("ver_saldos", "gerenciar_contas"))
        if erro is not None:
            return erro
        return Response({"instituicoes": list(INSTITUICOES)})


class ContasView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request):
        loja, erro = _acesso(request, ("ver_saldos",))
        if erro is not None:
            return erro
        visao, recusa = _visao(request, loja)
        if recusa is not None:
            return recusa
        return Response(listar(visao))

    def post(self, request):
        loja, erro = _acesso(request, ("gerenciar_contas",))
        if erro is not None:
            return erro
        recusa = _atribuir(request, loja)
        if recusa is not None:
            return recusa
        try:
            conta = criar(request.data, date.today(), request.user.id)
        except ContaInvalida as exc:
            return Response(exc.erros, status=400)
        return Response(_resposta_conta(conta), status=status.HTTP_201_CREATED)


class ContaView(GetObjectMixin, APIView):
    permission_classes = [IsAuthenticated]
    model_class = Conta
    not_found_message = "Conta não encontrada."

    def recusar_objeto(self, obj):
        if obj.tipo == Conta.CARTAO:
            return Response({"detail": "Conta não encontrada."}, status=404)
        return None

    def get(self, request, pk):
        loja, erro = _acesso(request, ("ver_saldos",))
        if erro is not None:
            return erro
        conta, bloqueio = self.object_or_404(pk)
        if bloqueio is not None:
            return bloqueio
        recusa = _pode_ver(request, loja, conta.responsavel_usuario_id, conta.compartilhada, "Conta não encontrada.")
        if recusa is not None:
            return recusa
        return Response(_resposta_conta(conta))

    def patch(self, request, pk):
        loja, erro = _acesso(request, ("gerenciar_contas",))
        if erro is not None:
            return erro
        conta, bloqueio = self.object_or_404(pk)
        if bloqueio is not None:
            return bloqueio
        recusa = _pode_ver(request, loja, conta.responsavel_usuario_id, conta.compartilhada, "Conta não encontrada.")
        if recusa is not None:
            return recusa
        if any(campo in (request.data or {}) for campo in ("responsavel_usuario_id", "compartilhada", "responsavel")):
            recusa = _atribuir(request, loja)
            if recusa is not None:
                return recusa
        try:
            conta = atualizar(conta, request.data, date.today(), request.user.id)
        except ContaInvalida as exc:
            return Response(exc.erros, status=400)
        except AjustePendente:
            return Response(
                {
                    "detail": "Esta conta já tem movimentações. Confirme o ajuste para alterar o saldo inicial, a data, o tipo ou a participação no saldo disponível.",
                    "exige_confirmacao": True,
                },
                status=409,
            )
        return Response(_resposta_conta(conta))

    def delete(self, request, pk):
        _, erro = _acesso(request, ("gerenciar_contas",))
        if erro is not None:
            return erro
        conta, bloqueio = self.object_or_404(pk)
        if bloqueio is not None:
            return bloqueio
        try:
            excluir(conta, request.user.id, (request.data or {}).get("conta_substituta_id"))
        except ContaInvalida as exc:
            return Response(exc.erros, status=400)
        except ContaProtegida as exc:
            return Response({"detail": exc.mensagem}, status=409)
        return Response(status=status.HTTP_204_NO_CONTENT)


class ContaSituacaoView(GetObjectMixin, APIView):
    permission_classes = [IsAuthenticated]
    model_class = Conta
    not_found_message = "Conta não encontrada."

    def post(self, request, pk):
        _, erro = _acesso(request, ("gerenciar_contas",))
        if erro is not None:
            return erro
        conta, bloqueio = self.object_or_404(pk)
        if bloqueio is not None:
            return bloqueio
        conta = situacao(conta, bool(request.data.get("ativa")), request.user.id)
        return Response(_resposta_conta(conta))


class ContaExtratoView(GetObjectMixin, APIView):
    permission_classes = [IsAuthenticated]
    model_class = Conta
    not_found_message = "Conta não encontrada."

    def get(self, request, pk):
        loja, erro = _acesso(request, ("ver_saldos",))
        if erro is not None:
            return erro
        conta, bloqueio = self.object_or_404(pk)
        if bloqueio is not None:
            return bloqueio
        recusa = _pode_ver(request, loja, conta.responsavel_usuario_id, conta.compartilhada, "Conta não encontrada.")
        if recusa is not None:
            return recusa
        return Response(extrato(conta, _data(request.query_params.get("inicio")), _data(request.query_params.get("fim"))))


def _perfil(loja) -> str:
    return (getattr(loja, "perfil_financeiro", "") or "").strip().lower()


class CategoriasView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request):
        _, erro = _acesso(request, ("ver_lancamentos", "gerenciar_categorias", "cadastrar_receitas", "cadastrar_despesas", "registrar_compras"))
        if erro is not None:
            return erro
        return Response(listar_categorias())

    def post(self, request):
        _, erro = _acesso(request, ("gerenciar_categorias",))
        if erro is not None:
            return erro
        try:
            categoria = criar_categoria(request.data, request.user.id)
        except CategoriaInvalida as exc:
            return Response(exc.erros, status=400)
        return Response(apresentar_categoria(categoria), status=status.HTTP_201_CREATED)


class CategoriaView(GetObjectMixin, APIView):
    permission_classes = [IsAuthenticated]
    model_class = Categoria
    not_found_message = "Categoria não encontrada."

    def get(self, request, pk):
        _, erro = _acesso(request, ("ver_lancamentos", "gerenciar_categorias", "cadastrar_receitas", "cadastrar_despesas"))
        if erro is not None:
            return erro
        categoria, bloqueio = self.object_or_404(pk)
        if bloqueio is not None:
            return bloqueio
        return Response(apresentar_categoria(categoria))

    def patch(self, request, pk):
        _, erro = _acesso(request, ("gerenciar_categorias",))
        if erro is not None:
            return erro
        categoria, bloqueio = self.object_or_404(pk)
        if bloqueio is not None:
            return bloqueio
        try:
            categoria = atualizar_categoria(categoria, request.data, request.user.id)
        except CategoriaInvalida as exc:
            return Response(exc.erros, status=400)
        except CategoriaProtegida as exc:
            return Response({"detail": exc.mensagem}, status=409)
        return Response(apresentar_categoria(categoria))

    def delete(self, request, pk):
        _, erro = _acesso(request, ("gerenciar_categorias",))
        if erro is not None:
            return erro
        categoria, bloqueio = self.object_or_404(pk)
        if bloqueio is not None:
            return bloqueio
        try:
            excluir_categoria(categoria, request.user.id)
        except CategoriaProtegida as exc:
            return Response({"detail": exc.mensagem}, status=409)
        return Response(status=status.HTTP_204_NO_CONTENT)


class CategoriaSituacaoView(GetObjectMixin, APIView):
    permission_classes = [IsAuthenticated]
    model_class = Categoria
    not_found_message = "Categoria não encontrada."

    def post(self, request, pk):
        _, erro = _acesso(request, ("gerenciar_categorias",))
        if erro is not None:
            return erro
        categoria, bloqueio = self.object_or_404(pk)
        if bloqueio is not None:
            return bloqueio
        categoria = situacao_categoria(categoria, bool(request.data.get("ativa")), request.user.id)
        return Response(apresentar_categoria(categoria))


class CategoriasSugestoesView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request):
        loja, erro = _acesso(request, ("ver_lancamentos", "gerenciar_categorias"))
        if erro is not None:
            return erro
        return Response(sugestoes_categoria(_perfil(loja)))


class CategoriasImportarView(APIView):
    permission_classes = [IsAuthenticated]

    def post(self, request):
        loja, erro = _acesso(request, ("gerenciar_categorias",))
        if erro is not None:
            return erro
        try:
            resumo = importar_categorias(
                _perfil(loja),
                request.data.get("selecao"),
                request.user.id,
                bool(request.data.get("confirmar")),
            )
        except CategoriaInvalida as exc:
            return Response(exc.erros, status=400)
        return Response(resumo)


def _tratar_lancamento(funcao):
    try:
        return funcao()
    except LancamentoInvalido as exc:
        return Response(exc.erros, status=400)
    except LancamentoProtegido as exc:
        return Response(exc.detalhe, status=exc.codigo)
    except VisaoNegada as exc:
        return Response(exc.detalhe, status=exc.codigo)


class LancamentosView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request):
        loja, erro = _acesso(request, ("ver_lancamentos", "ver_calendario"))
        if erro is not None:
            return erro
        visao, recusa = _visao(request, loja)
        if recusa is not None:
            return recusa
        return Response(listar_lancamentos(timezone.localdate(), request.query_params, visao))

    def post(self, request):
        tipo = str(request.data.get("tipo") or "")
        codigo = {"receita": "cadastrar_receitas", "despesa": "cadastrar_despesas", "transferencia": "transferir"}.get(tipo, "lancar")
        loja, erro = _acesso(request, (codigo,))
        if erro is not None:
            return erro
        recusa = _recusar_anexo(request, loja)
        if recusa is not None:
            return recusa
        recusa = _atribuir(request, loja)
        if recusa is not None:
            return recusa

        def gravar():
            item, repetido = criar_lancamento(request.data, date.today(), request.user.id)
            corpo = _ocultar_consulta(request, loja, detalhar(item))
            corpo["repetida"] = repetido
            return Response(corpo, status=200 if repetido else 201)

        return _tratar_lancamento(gravar)


class LancamentoPrevisaoView(APIView):
    permission_classes = [IsAuthenticated]

    def post(self, request):
        tipo = str(request.data.get("tipo") or "")
        codigo = {"receita": "cadastrar_receitas", "despesa": "cadastrar_despesas", "transferencia": "transferir"}.get(tipo, "lancar")
        _, erro = _acesso(request, (codigo,))
        if erro is not None:
            return erro
        return _tratar_lancamento(lambda: Response(previsao(request.data, date.today())))


class LancamentoView(GetObjectMixin, APIView):
    permission_classes = [IsAuthenticated]
    model_class = Lancamento
    not_found_message = "Lançamento não encontrado."

    def get(self, request, pk):
        loja, erro = _acesso(request, ("ver_lancamentos",))
        if erro is not None:
            return erro
        item, bloqueio = self.object_or_404(pk)
        if bloqueio is not None:
            return bloqueio
        if not autorizado(request.user, loja, item.responsavel_usuario_id, item.compartilhado) and item.tipo != "transferencia":
            return Response({"detail": "Lançamento não encontrado."}, status=404)
        return Response(_ocultar_consulta(request, loja, detalhar(item)))

    def patch(self, request, pk):
        loja, erro = _acesso(request, ("editar_lancamentos",))
        if erro is not None:
            return erro
        recusa = _recusar_anexo(request, loja)
        if recusa is not None:
            return recusa
        item, bloqueio = self.object_or_404(pk)
        if bloqueio is not None:
            return bloqueio
        if not autorizado(request.user, loja, item.responsavel_usuario_id, item.compartilhado) and item.tipo != "transferencia":
            return Response({"detail": "Lançamento não encontrado."}, status=404)
        if any(campo in (request.data or {}) for campo in ("responsavel_usuario_id", "compartilhado", "responsavel")):
            recusa = _atribuir(request, loja)
            if recusa is not None:
                return recusa
        return _tratar_lancamento(lambda: Response(_ocultar_consulta(request, loja, detalhar(editar_ocorrencia(item, request.data, date.today(), request.user.id)))))


class LancamentoConfirmarView(GetObjectMixin, APIView):
    permission_classes = [IsAuthenticated]
    model_class = Lancamento
    not_found_message = "Lançamento não encontrado."

    def post(self, request, pk):
        loja, erro = _acesso(request, ("confirmar_pagamentos", "confirmar_recebimentos", "baixas_parciais", "transferir", "lancar"))
        if erro is not None:
            return erro
        recusa = _recusar_anexo(request, loja)
        if recusa is not None:
            return recusa
        item, bloqueio = self.object_or_404(pk)
        if bloqueio is not None:
            return bloqueio
        if not autorizado(request.user, loja, item.responsavel_usuario_id, item.compartilhado) and item.tipo != "transferencia":
            return Response({"detail": "Lançamento não encontrado."}, status=404)
        _, erro = _acesso(request, (_codigo_confirmacao(item, request.data),))
        if erro is not None:
            return erro
        return _tratar_lancamento(lambda: Response(_ocultar_consulta(request, loja, detalhar(confirmar(item, request.data, date.today(), request.user.id)))))


class LancamentoCancelarView(GetObjectMixin, APIView):
    permission_classes = [IsAuthenticated]
    model_class = Lancamento
    not_found_message = "Lançamento não encontrado."

    def post(self, request, pk):
        _, erro = _acesso(request, ("cancelar",))
        if erro is not None:
            return erro
        item, bloqueio = self.object_or_404(pk)
        if bloqueio is not None:
            return bloqueio
        return _tratar_lancamento(lambda: Response(detalhar(cancelar(item, request.data, request.user.id))))


class LancamentoEstornarView(GetObjectMixin, APIView):
    permission_classes = [IsAuthenticated]
    model_class = Lancamento
    not_found_message = "Lançamento não encontrado."

    def post(self, request, pk):
        _, erro = _acesso(request, ("estornar",))
        if erro is not None:
            return erro
        item, bloqueio = self.object_or_404(pk)
        if bloqueio is not None:
            return bloqueio
        return _tratar_lancamento(lambda: Response(detalhar(estornar(item, request.data, date.today(), request.user.id))))


class LancamentoDuplicarView(GetObjectMixin, APIView):
    permission_classes = [IsAuthenticated]
    model_class = Lancamento
    not_found_message = "Lançamento não encontrado."

    def post(self, request, pk):
        _, erro = _acesso(request, ("cadastrar_receitas", "cadastrar_despesas", "transferir", "lancar"))
        if erro is not None:
            return erro
        item, bloqueio = self.object_or_404(pk)
        if bloqueio is not None:
            return bloqueio
        codigo = {"receita": "cadastrar_receitas", "despesa": "cadastrar_despesas"}.get(item.tipo, "transferir")
        _, erro = _acesso(request, (codigo,))
        if erro is not None:
            return erro
        return _tratar_lancamento(lambda: Response(detalhar(duplicar(item, date.today(), request.user.id)), status=201))


class ComprovanteView(GetObjectMixin, APIView):
    permission_classes = [IsAuthenticated]
    model_class = Comprovante
    not_found_message = "Comprovante não encontrado."

    def get(self, request, pk):
        _, erro = _acesso(request, ("ver_comprovantes",))
        if erro is not None:
            return erro
        anexo, bloqueio = self.object_or_404(pk)
        if bloqueio is not None:
            return bloqueio
        baixar = request.query_params.get("baixar") == "1"
        from financeiro.arquivo_service import ler

        resposta = FileResponse(BytesIO(ler(anexo.arquivo_url, anexo.conteudo)), content_type=anexo.tipo, as_attachment=baixar, filename=anexo.nome)
        resposta["Cache-Control"] = "private, no-store"
        return resposta


class SeriesView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request):
        loja, erro = _acesso(request, ("ver_lancamentos", "gerenciar_series"))
        if erro is not None:
            return erro
        visao, recusa = _visao(request, loja)
        if recusa is not None:
            return recusa
        return Response(listar_series(date.today(), visao))

    def post(self, request):
        loja, erro = _acesso(request, ("gerenciar_series",))
        if erro is not None:
            return erro
        recusa = _atribuir(request, loja)
        if recusa is not None:
            return recusa
        return _tratar_lancamento(lambda: Response(criar_serie(request.data, date.today(), request.user.id), status=201))


class SeriePreviaView(APIView):
    permission_classes = [IsAuthenticated]

    def post(self, request):
        _, erro = _acesso(request, ("gerenciar_series",))
        if erro is not None:
            return erro
        return _tratar_lancamento(lambda: Response(previa_serie(request.data, date.today())))


class SerieView(GetObjectMixin, APIView):
    permission_classes = [IsAuthenticated]
    model_class = Serie
    not_found_message = "Série não encontrada."

    def get(self, request, pk):
        loja, erro = _acesso(request, ("ver_lancamentos", "gerenciar_series"))
        if erro is not None:
            return erro
        serie, bloqueio = self.object_or_404(pk)
        if bloqueio is not None:
            return bloqueio
        recusa = _pode_ver(request, loja, serie.responsavel_usuario_id, serie.compartilhado, "Série não encontrada.")
        if recusa is not None:
            return recusa
        from .serie_service import historico_serie

        corpo = apresentar_serie(serie, date.today())
        corpo["afetadas"] = prever_situacao(serie, date.today())
        corpo["historico"] = historico_serie(serie)
        return Response(corpo)


class SeriePausarView(GetObjectMixin, APIView):
    permission_classes = [IsAuthenticated]
    model_class = Serie
    not_found_message = "Série não encontrada."

    def post(self, request, pk):
        _, erro = _acesso(request, ("gerenciar_series",))
        if erro is not None:
            return erro
        serie, bloqueio = self.object_or_404(pk)
        if bloqueio is not None:
            return bloqueio
        if not request.data.get("confirmar"):
            return Response({"afetadas": prever_situacao(serie, date.today()), "exige_confirmacao": True})
        return Response(apresentar_serie(pausar_serie(serie, date.today(), request.user.id), date.today()))


class SerieReativarView(GetObjectMixin, APIView):
    permission_classes = [IsAuthenticated]
    model_class = Serie
    not_found_message = "Série não encontrada."

    def post(self, request, pk):
        _, erro = _acesso(request, ("gerenciar_series",))
        if erro is not None:
            return erro
        serie, bloqueio = self.object_or_404(pk)
        if bloqueio is not None:
            return bloqueio
        return _tratar_lancamento(lambda: Response(apresentar_serie(reativar_serie(serie, request.data, date.today(), request.user.id), date.today())))


class SerieEncerrarView(GetObjectMixin, APIView):
    permission_classes = [IsAuthenticated]
    model_class = Serie
    not_found_message = "Série não encontrada."

    def post(self, request, pk):
        _, erro = _acesso(request, ("gerenciar_series",))
        if erro is not None:
            return erro
        serie, bloqueio = self.object_or_404(pk)
        if bloqueio is not None:
            return bloqueio
        if not request.data.get("confirmar"):
            return Response({"afetadas": prever_situacao(serie, date.today()), "exige_confirmacao": True})
        return _tratar_lancamento(lambda: Response(apresentar_serie(encerrar_serie(serie, date.today(), request.user.id), date.today())))


class BaixaEstornarView(GetObjectMixin, APIView):
    permission_classes = [IsAuthenticated]
    model_class = Baixa
    not_found_message = "Baixa não encontrada."

    def post(self, request, pk):
        _, erro = _acesso(request, ("estornar",))
        if erro is not None:
            return erro
        baixa, bloqueio = self.object_or_404(pk)
        if bloqueio is not None:
            return bloqueio
        return _tratar_lancamento(lambda: Response(detalhar(estornar_baixa(baixa.lancamento, baixa.id, request.data, date.today(), request.user.id))))


class AvisosView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request):
        loja, erro = _acesso(request, ("ver_dashboard", "ver_lancamentos"))
        if erro is not None:
            return erro
        return Response(listar_avisos(date.today(), request.user, loja))

    def post(self, request):
        codigo = "ver_lancamentos" if request.data.get("lido") else "acessar_configuracoes"
        loja, erro = _acesso(request, (codigo,))
        if erro is not None:
            return erro
        if request.data.get("lido"):
            marcar_lido(int(request.data.get("id") or 0), request.user.id)
            return Response(listar_avisos(date.today(), request.user, loja))
        return Response(salvar_preferencia(request.data, request.user.id))


class UsuariosView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request):
        loja, erro = _acesso(request, ("gerenciar_usuarios",))
        if erro is not None:
            return erro
        from financeiro.usuario_service import listar
        return Response(listar(loja))

    def post(self, request):
        loja, erro = _acesso(request, ("gerenciar_usuarios",))
        if erro is not None:
            return erro
        from financeiro.usuario_service import UsuarioInvalido, UsuarioProtegido, criar
        try:
            return Response(criar(loja, request.data, request.user, request.user.id), status=201)
        except UsuarioInvalido as exc:
            return Response(exc.erros, status=400)
        except UsuarioProtegido as exc:
            return Response(exc.detalhe, status=exc.codigo)


class UsuarioView(APIView):
    permission_classes = [IsAuthenticated]

    def patch(self, request, pk):
        loja, erro = _acesso(request, ("gerenciar_usuarios",))
        if erro is not None:
            return erro
        from financeiro.usuario_service import UsuarioInvalido, UsuarioProtegido, atualizar
        try:
            return Response(atualizar(loja, int(pk), request.data, request.user, request.user.id))
        except UsuarioInvalido as exc:
            return Response(exc.erros, status=400)
        except UsuarioProtegido as exc:
            return Response(exc.detalhe, status=exc.codigo)


class UsuarioSituacaoView(APIView):
    permission_classes = [IsAuthenticated]

    def post(self, request, pk):
        loja, erro = _acesso(request, ("gerenciar_usuarios",))
        if erro is not None:
            return erro
        from financeiro.usuario_service import UsuarioProtegido, situacao
        try:
            return Response(situacao(loja, int(pk), bool(request.data.get("ativo")), request.user.id))
        except UsuarioProtegido as exc:
            return Response(exc.detalhe, status=exc.codigo)


class UsuarioSenhaView(APIView):
    permission_classes = [IsAuthenticated]

    def post(self, request, pk):
        loja, erro = _acesso(request, ("gerenciar_usuarios",))
        if erro is not None:
            return erro
        from financeiro.usuario_service import UsuarioInvalido, UsuarioProtegido, redefinir_senha
        try:
            return Response(redefinir_senha(loja, int(pk), request.user.id))
        except UsuarioInvalido as exc:
            return Response(exc.erros, status=400)
        except UsuarioProtegido as exc:
            return Response(exc.detalhe, status=exc.codigo)


class UsuarioSessoesView(APIView):
    permission_classes = [IsAuthenticated]

    def post(self, request, pk):
        loja, erro = _acesso(request, ("gerenciar_usuarios",))
        if erro is not None:
            return erro
        from financeiro.usuario_service import UsuarioProtegido, encerrar_sessoes
        try:
            return Response(encerrar_sessoes(loja, int(pk), request.user.id))
        except UsuarioProtegido as exc:
            return Response(exc.detalhe, status=exc.codigo)


def _tratar_cartao(acao):
    from financeiro.cartao_service import CartaoInvalido, CartaoProtegido

    try:
        return acao()
    except CartaoInvalido as exc:
        return Response(exc.erros, status=400)
    except CartaoProtegido as exc:
        return Response(exc.detalhe, status=exc.codigo)


class CartoesView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request):
        loja, erro = _acesso(request, ("ver_cartoes",))
        if erro is not None:
            return erro
        from financeiro.cartao_service import listar

        visao, recusa = _visao(request, loja)
        if recusa is not None:
            return recusa
        return Response(listar(date.today(), loja, pode(request.user, loja, "ver_limites"), visao))

    def post(self, request):
        loja, erro = _acesso(request, ("gerenciar_cartoes",))
        if erro is not None:
            return erro
        recusa = _atribuir(request, loja)
        if recusa is not None:
            return recusa
        from financeiro.cartao_service import apresentar, criar

        return _tratar_cartao(lambda: Response(apresentar(criar(request.data, date.today(), request.user.id), date.today()), status=201))


class CartaoView(GetObjectMixin, APIView):
    permission_classes = [IsAuthenticated]
    not_found_message = "Cartão não encontrado."

    @property
    def model_class(self):
        from financeiro.models import Cartao
        return Cartao

    def get(self, request, pk):
        loja, erro = _acesso(request, ("ver_cartoes",))
        if erro is not None:
            return erro
        from financeiro.cartao_service import apresentar, historico
        cartao, bloqueio = self.object_or_404(pk)
        if bloqueio is not None:
            return bloqueio
        recusa = _pode_ver(request, loja, cartao.responsavel_usuario_id, cartao.compartilhado, "Cartão não encontrado.")
        if recusa is not None:
            return recusa
        corpo = apresentar(cartao, date.today(), pode(request.user, loja, "ver_limites"))
        if pode(request.user, loja, "ver_historico_cartoes"):
            corpo["historico"] = historico(cartao)
        return Response(corpo)

    def patch(self, request, pk):
        loja, erro = _acesso(request, ("gerenciar_cartoes",))
        if erro is not None:
            return erro
        from financeiro.cartao_service import apresentar, atualizar

        cartao, bloqueio = self.object_or_404(pk)
        if bloqueio is not None:
            return bloqueio
        return _tratar_cartao(lambda: Response(apresentar(atualizar(cartao, request.data, date.today(), request.user.id), date.today(), pode(request.user, loja, "ver_limites"))))

    def delete(self, request, pk):
        _, erro = _acesso(request, ("gerenciar_cartoes",))
        if erro is not None:
            return erro
        from financeiro.cartao_service import excluir

        cartao, bloqueio = self.object_or_404(pk)
        if bloqueio is not None:
            return bloqueio
        return _tratar_cartao(lambda: (excluir(cartao, request.user.id), Response(status=204))[1])


def _tratar_compra(acao):
    from financeiro.compra_service import CompraInvalida, CompraProtegida

    try:
        return acao()
    except CompraInvalida as exc:
        return Response(exc.erros, status=400)
    except CompraProtegida as exc:
        return Response(exc.detalhe, status=exc.codigo)


class ComprasCartaoView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request):
        loja, erro = _acesso(request, ("ver_cartoes", "ver_lancamentos"))
        if erro is not None:
            return erro
        from financeiro.compra_service import listar

        visao, recusa = _visao(request, loja)
        if recusa is not None:
            return recusa
        return Response(listar(request.query_params.get("cartao_id"), visao))

    def post(self, request):
        loja, erro = _acesso(request, ("registrar_compras", "cadastrar_despesas"))
        if erro is not None:
            return erro
        recusa = _recusar_anexo(request, loja)
        if recusa is not None:
            return recusa
        from financeiro.compra_service import criar, detalhar
        from financeiro.models import Cartao

        cartao = Cartao.objects.filter(pk=request.data.get("cartao_id") or request.data.get("cartao")).first()
        informado = any(campo in (request.data or {}) for campo in ("responsavel_usuario_id", "compartilhado", "responsavel"))
        if informado:
            recusa = _atribuir(request, loja)
        elif cartao is not None and (cartao.responsavel_usuario_id or cartao.compartilhado):
            try:
                exigir_atribuicao(request.user, loja, cartao.responsavel_usuario_id, cartao.compartilhado)
                recusa = None
            except VisaoNegada as exc:
                recusa = Response(exc.detalhe, status=exc.codigo)
        else:
            recusa = _atribuir(request, loja)
        if recusa is not None:
            return recusa

        def gravar():
            if not request.data.get("confirmar_duplicidade") and not request.data.get("importacao"):
                from financeiro.conciliacao_service import procurar_compras
                possiveis = procurar_compras(request.data)
                if possiveis:
                    return Response({
                        "detail": "Há compra parecida já cadastrada. Confira antes de salvar.",
                        "possiveis": possiveis,
                        "exige_confirmacao": True,
                    }, status=409)
            compra, repetida = criar(request.data, date.today(), request.user.id)
            corpo = detalhar(compra)
            corpo["repetida"] = repetida
            return Response(corpo, status=200 if repetida else 201)

        return _tratar_compra(gravar)


class ComprasCartaoPreviaView(APIView):
    permission_classes = [IsAuthenticated]

    def post(self, request):
        _, erro = _acesso(request, ("registrar_compras", "cadastrar_despesas", "ver_cartoes"))
        if erro is not None:
            return erro
        from financeiro.compra_service import previa

        def montar():
            corpo = previa(request.data, date.today())
            if not pode(request.user, _loja_atual(), "ver_limites"):
                corpo.pop("limites", None)
            return Response(corpo)

        return _tratar_compra(montar)


class CompraCartaoView(GetObjectMixin, APIView):
    permission_classes = [IsAuthenticated]
    not_found_message = "Compra não encontrada."

    @property
    def model_class(self):
        from financeiro.models import CompraCartao
        return CompraCartao

    def get(self, request, pk):
        loja, erro = _acesso(request, ("ver_cartoes", "ver_lancamentos"))
        if erro is not None:
            return erro
        from financeiro.compra_service import detalhar

        compra, bloqueio = self.object_or_404(pk)
        if bloqueio is not None:
            return bloqueio
        recusa = _pode_ver(request, loja, compra.responsavel_usuario_id, compra.compartilhado, "Compra não encontrada.")
        if recusa is not None:
            return recusa
        corpo = detalhar(compra)
        if not pode(request.user, loja, "ver_comprovantes"):
            corpo["comprovantes"] = []
        if not pode(request.user, loja, "ver_limites"):
            corpo.pop("limites", None)
        return Response(corpo)


class CartaoSituacaoView(GetObjectMixin, APIView):
    permission_classes = [IsAuthenticated]
    not_found_message = "Cartão não encontrado."

    @property
    def model_class(self):
        from financeiro.models import Cartao
        return Cartao

    def post(self, request, pk):
        _, erro = _acesso(request, ("gerenciar_cartoes",))
        if erro is not None:
            return erro
        from financeiro.cartao_service import apresentar, situacao

        cartao, bloqueio = self.object_or_404(pk)
        if bloqueio is not None:
            return bloqueio
        return _tratar_cartao(lambda: Response(apresentar(situacao(cartao, bool(request.data.get("ativo")), request.user.id), date.today())))


def _tratar_fatura(acao):
    from financeiro.fatura_service import FaturaInvalida, FaturaProtegida

    try:
        return acao()
    except FaturaInvalida as exc:
        return Response(exc.erros, status=400)
    except FaturaProtegida as exc:
        return Response(exc.detalhe, status=exc.codigo)


class FaturasView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request):
        loja, erro = _acesso(request, ("ver_faturas", "ver_cartoes"))
        if erro is not None:
            return erro
        from financeiro.fatura_service import listar

        visao, recusa = _visao(request, loja)
        if recusa is not None:
            return recusa
        return _tratar_fatura(lambda: Response(listar(timezone.localdate(), request.query_params, pode(request.user, loja, "ver_limites"), visao)))


class FaturaView(GetObjectMixin, APIView):
    permission_classes = [IsAuthenticated]
    not_found_message = "Fatura não encontrada."

    @property
    def model_class(self):
        from financeiro.models import FaturaCartao
        return FaturaCartao

    def get(self, request, pk):
        loja, erro = _acesso(request, ("ver_faturas", "ver_cartoes"))
        if erro is not None:
            return erro
        from financeiro.fatura_service import detalhar

        fatura, bloqueio = self.object_or_404(pk)
        if bloqueio is not None:
            return bloqueio
        from financeiro.fatura_service import _fatura_na_visao

        visao, recusa = _visao(request, loja)
        if recusa is not None:
            return recusa
        if not _fatura_na_visao(fatura, visao) and not autorizado(request.user, loja, fatura.cartao.responsavel_usuario_id, fatura.cartao.compartilhado):
            return Response({"detail": "Fatura não encontrada."}, status=404)
        return _tratar_fatura(lambda: Response(detalhar(fatura, timezone.localdate(), pode(request.user, loja, "ver_limites"))))


class FaturaFecharView(GetObjectMixin, APIView):
    permission_classes = [IsAuthenticated]
    not_found_message = "Fatura não encontrada."

    @property
    def model_class(self):
        from financeiro.models import FaturaCartao
        return FaturaCartao

    def post(self, request, pk):
        _, erro = _acesso(request, ("fechar_faturas",))
        if erro is not None:
            return erro
        from financeiro.fatura_service import detalhar, fechar

        fatura, bloqueio = self.object_or_404(pk)
        if bloqueio is not None:
            return bloqueio

        def gravar():
            hoje = timezone.localdate()
            fechar(
                fatura, hoje, request.user.id, automatico=False,
                confirmar=bool(request.data.get("confirmar")),
                confirmar_antecipado=bool(request.data.get("confirmar_antecipado")),
            )
            fatura.refresh_from_db()
            return Response(detalhar(fatura, hoje))

        return _tratar_fatura(gravar)


def _tratar_importacao(acao):
    from financeiro.importacao_service import ImportacaoInvalida, ImportacaoProtegida

    try:
        return acao()
    except ImportacaoInvalida as exc:
        return Response(exc.erros, status=400)
    except ImportacaoProtegida as exc:
        return Response(exc.detalhe, status=exc.codigo)


class FaturaImportarPreviaView(APIView):
    permission_classes = [IsAuthenticated]

    def post(self, request):
        loja, erro = _acesso(request, ("registrar_compras",))
        if erro is not None:
            return erro
        from financeiro.importacao_service import previa

        visao, recusa = _visao(request, loja)
        if recusa is not None:
            return recusa
        arquivo = request.FILES.get("arquivo")
        if arquivo is None:
            return Response({"arquivo": "Envie o arquivo da fatura."}, status=400)
        dados = {
            "cartao_id": request.data.get("cartao_id"),
            "fatura_id": request.data.get("fatura_id"),
            "competencia": request.data.get("competencia"),
            "fechamento": request.data.get("fechamento"),
            "vencimento": request.data.get("vencimento"),
            "valor_informado": request.data.get("valor_informado"),
            "mapeamento": request.data.get("mapeamento"),
            "salvar_mapeamento": request.data.get("salvar_mapeamento") in {True, "true", "1", "True"},
        }
        return _tratar_importacao(lambda: Response(previa(arquivo, dados, timezone.localdate(), request.user.id, visao)))


class FaturaImportacoesView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request):
        _, erro = _acesso(request, ("ver_faturas", "registrar_compras"))
        if erro is not None:
            return erro
        from financeiro.importacao_service import listar

        return Response(listar())


class FaturaImportacaoView(GetObjectMixin, APIView):
    permission_classes = [IsAuthenticated]
    not_found_message = "Importação não encontrada."

    @property
    def model_class(self):
        from financeiro.models import ImportacaoFatura
        return ImportacaoFatura

    def get(self, request, pk):
        _, erro = _acesso(request, ("ver_faturas", "registrar_compras"))
        if erro is not None:
            return erro
        from financeiro.importacao_service import apresentar

        importacao, bloqueio = self.object_or_404(pk)
        if bloqueio is not None:
            return bloqueio
        return Response(apresentar(importacao))


class FaturaImportacaoConfirmarView(GetObjectMixin, APIView):
    permission_classes = [IsAuthenticated]
    not_found_message = "Importação não encontrada."

    @property
    def model_class(self):
        from financeiro.models import ImportacaoFatura
        return ImportacaoFatura

    def post(self, request, pk):
        _, erro = _acesso(request, ("registrar_compras",))
        if erro is not None:
            return erro
        from financeiro.importacao_service import confirmar

        importacao, bloqueio = self.object_or_404(pk)
        if bloqueio is not None:
            return bloqueio
        return _tratar_importacao(lambda: Response(confirmar(importacao, request.data, timezone.localdate(), request.user.id)))


class FaturaImportacaoDesfazerView(GetObjectMixin, APIView):
    permission_classes = [IsAuthenticated]
    not_found_message = "Importação não encontrada."

    @property
    def model_class(self):
        from financeiro.models import ImportacaoFatura
        return ImportacaoFatura

    def post(self, request, pk):
        _, erro = _acesso(request, ("registrar_compras", "editar_compras"))
        if erro is not None:
            return erro
        from financeiro.importacao_service import desfazer

        importacao, bloqueio = self.object_or_404(pk)
        if bloqueio is not None:
            return bloqueio
        return _tratar_importacao(lambda: Response(desfazer(importacao, request.data, request.user.id)))


class FaturaImportacaoArquivoView(GetObjectMixin, APIView):
    permission_classes = [IsAuthenticated]
    not_found_message = "Importação não encontrada."

    @property
    def model_class(self):
        from financeiro.models import ImportacaoFatura
        return ImportacaoFatura

    def delete(self, request, pk):
        _, erro = _acesso(request, ("registrar_compras", "editar_compras"))
        if erro is not None:
            return erro
        from financeiro.importacao_service import excluir_arquivo

        importacao, bloqueio = self.object_or_404(pk)
        if bloqueio is not None:
            return bloqueio
        return Response(excluir_arquivo(importacao))


ADEQUACAO_ADMIN = ("gerenciar_adequacao",)


class AdequacaoView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request):
        loja, erro = _acesso(request, ADEQUACAO_ADMIN)
        if erro is not None:
            return erro
        from financeiro.adequacao_service import listar

        return Response(listar())

    def post(self, request):
        loja, erro = _acesso(request, ADEQUACAO_ADMIN)
        if erro is not None:
            return erro
        from financeiro.adequacao_service import aplicar

        try:
            return Response(aplicar(request.user, loja, request.data, bool(request.data.get("confirmar"))))
        except VisaoNegada as exc:
            return Response(exc.detalhe, status=exc.codigo)


class AdequacaoHistoricoView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request):
        loja, erro = _acesso(request, ADEQUACAO_ADMIN)
        if erro is not None:
            return erro
        from financeiro.adequacao_service import historico

        return Response(historico())


def _tipo_ia(request):
    tipo = str((request.data or {}).get("tipo") or "").strip().lower()
    if tipo not in {"receita", "despesa"}:
        return None, Response({"tipo": "Informe se o lançamento é receita ou despesa."}, status=400)
    return tipo, None


class IaEstadoView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request):
        loja, erro = _acesso(request, ("cadastrar_receitas", "cadastrar_despesas"))
        if erro is not None:
            return erro
        from financeiro.ia_service import ia_disponivel

        return Response({
            "disponivel": ia_disponivel(),
            "aviso": "Os dados do comprovante ou da fala são processados por um serviço externo de IA. Confira e confirme antes de salvar.",
        })


class IaComprovanteView(APIView):
    permission_classes = [IsAuthenticated]

    def post(self, request):
        tipo, recusa_tipo = _tipo_ia(request)
        if recusa_tipo is not None:
            return recusa_tipo
        codigo = "cadastrar_despesas" if tipo == "despesa" else "cadastrar_receitas"
        loja, erro = _acesso(request, (codigo,))
        if erro is not None:
            return erro
        if not pode(request.user, loja, "anexar_comprovantes"):
            return Response({"detail": "Sem permissão para anexar comprovantes."}, status=403)
        from financeiro.ia_service import IaFinanceiraErro, IaFinanceiraIndisponivel, IaFinanceiraLimite, ler_comprovante

        try:
            return Response(ler_comprovante(request.data.get("comprovante") or request.data, tipo, request.user.id))
        except IaFinanceiraIndisponivel as exc:
            return Response({"detail": exc.mensagem, "manual": True}, status=503)
        except IaFinanceiraLimite as exc:
            return Response({"detail": exc.mensagem, "manual": True}, status=429)
        except IaFinanceiraErro as exc:
            return Response({"detail": exc.mensagem, "manual": True}, status=400)


class IaVozView(APIView):
    permission_classes = [IsAuthenticated]

    def post(self, request):
        tipo, recusa_tipo = _tipo_ia(request)
        if recusa_tipo is not None:
            return recusa_tipo
        codigo = "cadastrar_despesas" if tipo == "despesa" else "cadastrar_receitas"
        _, erro = _acesso(request, (codigo,))
        if erro is not None:
            return erro
        from financeiro.ia_service import IaFinanceiraErro, IaFinanceiraIndisponivel, IaFinanceiraLimite, ler_voz

        try:
            return Response(ler_voz(request.data.get("audio") or request.data, tipo, request.user.id))
        except IaFinanceiraIndisponivel as exc:
            return Response({"detail": exc.mensagem, "manual": True}, status=503)
        except IaFinanceiraLimite as exc:
            return Response({"detail": exc.mensagem, "manual": True}, status=429)
        except IaFinanceiraErro as exc:
            return Response({"detail": exc.mensagem, "manual": True}, status=400)


class IaInterpretarView(APIView):
    permission_classes = [IsAuthenticated]

    def post(self, request):
        tipo, recusa_tipo = _tipo_ia(request)
        if recusa_tipo is not None:
            return recusa_tipo
        codigo = "cadastrar_despesas" if tipo == "despesa" else "cadastrar_receitas"
        _, erro = _acesso(request, (codigo,))
        if erro is not None:
            return erro
        from financeiro.ia_service import IaFinanceiraErro, IaFinanceiraIndisponivel, interpretar_fala

        try:
            return Response(interpretar_fala(request.data.get("texto") or "", tipo, request.user.id))
        except IaFinanceiraIndisponivel as exc:
            return Response({"detail": exc.mensagem, "manual": True}, status=503)
        except IaFinanceiraErro as exc:
            return Response({"detail": exc.mensagem, "manual": True}, status=400)


class IaDuplicidadeView(APIView):
    permission_classes = [IsAuthenticated]

    def post(self, request):
        tipo = str((request.data or {}).get("tipo") or "")
        codigo = {"receita": "cadastrar_receitas", "despesa": "cadastrar_despesas"}.get(tipo, "ver_lancamentos")
        loja, erro = _acesso(request, (codigo, "ver_lancamentos"))
        if erro is not None:
            return erro
        visao, recusa = _visao(request, loja)
        if recusa is not None:
            return recusa
        from financeiro.duplicidade_service import procurar

        return Response({"possiveis": procurar(request.data, visao)})
