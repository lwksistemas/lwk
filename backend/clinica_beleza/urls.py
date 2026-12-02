"""URLs para Clínica da Beleza
"""
from django.urls import path

from .nfce.views import NfceConfigView, VendaNfceView
from .views_venda_produto import (
    CaixaFechamentoHtmlView,
    CaixaFechamentosView,
    CaixaFecharView,
    CaixaSessaoView,
    VendaProdutoCancelarView,
    VendaProdutoListView,
)
from .views import (
    AgendaCreateView,
    AgendaDeleteView,
    AgendaReenviarMensagemView,
    AgendaUpdateView,
    AgendaVerificarDisponibilidadeView,
    AgendaView,
    BloqueioHorarioDetailView,
    BloqueioHorarioListView,
    CampanhaPromocaoDetailView,
    CampanhaPromocaoEnviarView,
    CampanhaPromocaoListView,
    CategoriaDespesaListView,
    CategoriaProcedimentoDetailView,
    CategoriaProcedimentoListView,
    DashboardView,
    DespesaDetailView,
    DespesaListView,
    FinanceiroResumoView,
    HorarioTrabalhoProfissionalView,
    LojaInfoView,
    MeView,
    PatientDetailView,
    PatientFinanceiroResumoView,
    PatientListView,
    PatientPrazoPagamentoView,
    PatientReativarView,
    PatientResumoView,
    PrazoPagamentoClinicaDetailView,
    PrazoPagamentoClinicaListView,
    ProcedimentoAnteriorDetailView,
    ProcedimentoAnteriorListView,
    ProcedimentoAnteriorReceberView,
    PaymentCobrarView,
    PaymentCobrarWhatsAppView,
    PaymentDetailView,
    PaymentEnviarReciboView,
    PaymentFormaView,
    PaymentListView,
    PaymentParcelaDetailView,
    PaymentParcelaView,
    PaymentReciboHtmlView,
    ProcedimentoConvenioPrecosMatrixView,
    ProcedimentosRealizadosView,
    ProcedureDetailView,
    ProcedureListView,
    ProcedurePrecosConvenioView,
    ProfessionalCommissionView,
    ProfessionalDetailView,
    ProfessionalListView,
    ReciboImagemPublicView,
    ReciboPdfPublicView,
)
from .views_admin_professional import AdminProfessionalStatusView, AdminProfessionalToggleView
from .views_simulacao_consulta import (
    ConsultaSimulacaoCienciaView,
    ConsultaSimulacaoDetailView,
    ConsultaSimulacaoListView,
)
from .views_simulacao_estetica import SimulacaoEsteticaConfigView
from .views_dominio_proprio import DominioProprioConfigView, DominioProprioStatusView
from .views_agenda_confirmacao import ConfirmarAgendamentoPublicaView
from .views_asaas_webhook import clinica_beleza_asaas_webhook
from .views_assinatura_consentimento import (
    ConsultaAssinaturaPdfPublicaView,
    ConsultaAssinaturaPublicaView,
    ConsultaDownloadTermoPdfView,
    ConsultaEnviarTermoAssinaturaView,
    ConsultaEnviarTermoPdfWhatsappView,
    ConsultaEsclarecimentoTermoView,
    ConsultaLinkAssinaturaProfissionalView,
    ConsultaReenviarTermoAssinaturaView,
    ConsultaTermoConsentimentoStatusView,
    TermoConsentimentoPdfPublicView,
)
from .views_assinatura_recibo import (
    ReciboAssinaturaEnviarView,
    ReciboAssinaturaPdfPublicaView,
    ReciboAssinaturaPdfView,
    ReciboAssinaturaPublicaView,
    ReciboAssinaturaStatusView,
)
from .views_consultas import (
    ConsultaAplicarProtocoloView,
    ConsultaDetailView,
    ConsultaEmitirNfseView,
    ConsultaEstornarPagamentoView,
    ConsultaEvolucaoListView,
    ConsultaFinalizarView,
    ConsultaIniciarView,
    ConsultaListView,
    ConsultaPrescricaoDeleteView,
    ConsultaPrescricaoView,
    ConsultaProcedimentoDetailView,
    ConsultaProcedimentoListView,
    ConsultaProdutoDetailView,
    ConsultaProdutoListView,
    ConsultaReabrirView,
    ConsultaReceberView,
    ConsultaReciboPdfView,
    ConsultaResumoFinanceiroView,
    ConsultaSecaoPDFView,
    ConsultaTrocarProfissionalView,
    PatientAnamneseView,
    PatientHistoricoConsultasView,
    PatientPrescricaoView,
    PrescricaoMemedPdfView,
)
from .views_convenios import (
    ConvenioDetailView,
    ConvenioListView,
    ConvenioPrecosView,
)
from .views_documentos import (
    ConsultaDocumentoDeleteView,
    ConsultaDocumentoListView,
    DocumentTemplateDetailView,
    DocumentTemplateListView,
    PatientDocumentosView,
)
from .views_estoque import (
    CategoriaEstoqueDetailView,
    CategoriaEstoqueListView,
    EstoqueImportarXmlView,
    EstoqueNfePendenteConfirmarView,
    EstoqueNfeFinanceiroView,
    EstoqueNfePendenteIgnorarView,
    EstoqueNfePendentePreviewView,
    EstoqueNfePendentesView,
    EstoqueNfeSincronizarView,
    EstoqueResumoView,
    EstoqueProdutoComprasView,
    MovimentacaoEstoqueView,
    ProdutoEstoqueDetailView,
    ProdutoEstoqueListView,
    ProdutoEstoqueMoverView,
)
from .views_fornecedores import (
    FornecedorCatalogoImportarView,
    FornecedorCatalogoPreviewView,
    FornecedorCatalogoView,
    FornecedorDetailView,
    FornecedorListView,
    FornecedorProdutoListView,
)
from .views_resultado_exame import ConsultaResultadoExameDetailView, ConsultaResultadoExameView
from .views_foto_paciente import (
    ConsultaFotoDeleteView,
    ConsultaFotoQrView,
    ConsultaFotosPacienteView,
    EnviarFotoPublicaView,
)
from .views_locais_atendimento import (
    LocalAtendimentoDetailView,
    LocalAtendimentoListView,
)
from .views_memed import (
    MemedStatusView,
    MemedTimbradoView,
    MemedTokenView,
    MemedVerificarCpfPacienteView,
)
from .views_agendamento_online import (
    AgendamentoOnlineConfigView,
    AgendamentoOnlineProcedimentoDetailView,
    AgendamentoOnlineProcedimentosView,
    AgendamentoOnlinePublicoCancelarView,
    AgendamentoOnlinePublicoComprovantePdfView,
    AgendamentoOnlinePublicoConfirmacaoView,
    AgendamentoOnlinePublicoPacienteLookupView,
    AgendamentoOnlineProfissionaisView,
    AgendamentoOnlinePublicoCategoriasView,
    AgendamentoOnlinePublicoCriarView,
    AgendamentoOnlinePublicoDisponibilidadeView,
    AgendamentoOnlinePublicoInfoView,
    AgendamentoOnlinePublicoProcedimentosView,
    AgendamentoOnlinePublicoProfissionaisView,
    AgendamentoOnlinePublicoReagendarView,
    AgendamentoOnlineQrView,
)
from .views_novidades import (
    NovidadeBulkView,
    NovidadeConfigView,
    NovidadeDetailView,
    NovidadeListView,
    NovidadePublicoView,
)
from .views_login_config import LoginConfigView
from .views_nfse_config import NFSeConfigTestISSNetView, NFSeConfigView
from .views_nomes_agenda import (
    NomeAgendaDetailView,
    NomeAgendaListView,
)
from .views_orcamento import (
    OrcamentoConsultaView,
    OrcamentoDetalheView,
    OrcamentoEnviarView,
    OrcamentoImagemPublicView,
    OrcamentoPDFPublicView,
    OrcamentoPDFView,
)
from .views_pedido_compra import (
    PedidoCompraAssinantesView,
    PedidoCompraAssinarClinicaView,
    PedidoCompraBuscarPacientesView,
    PedidoCompraCancelarView,
    PedidoCompraDetailView,
    PedidoCompraEnviarView,
    PedidoCompraImagemPublicView,
    PedidoCompraListView,
    PedidoCompraPdfPublicView,
    PedidoCompraPdfView,
)
from .views_prontuario import (
    ComparacaoFotosPDFView,
    DocumentoPDFView,
    ProntuarioPDFView,
    ProntuarioView,
)
from .views_protocolos import (
    ProtocolAgendarView,
    ProtocolDetailView,
    ProtocolListView,
    ProtocoloPersonalizadoAgendarView,
    ProtocoloPersonalizadoCreateView,
    ProtocoloPersonalizadoDetailView,
    ProtocoloPersonalizadoOpcoesView,
    ProtocoloPersonalizadoPendentesView,
    ProtocolProdutosOpcoesView,
)
from .views_relatorios import (
    RelatorioComissoesPdfView,
    RelatorioComissoesView,
    RelatorioDescontosPdfView,
    RelatorioDescontosView,
    RelatorioFaturamentoPdfView,
    RelatorioFaturamentoView,
    RelatorioFolgasBloqueiosPdfView,
    RelatorioFolgasBloqueiosView,
    RelatorioInadimplentesPdfView,
    RelatorioInadimplentesView,
    RelatorioLancamentosPdfView,
    RelatorioLancamentosView,
    RelatorioRepasseConsultaPdfView,
    RelatorioRepasseConsultaView,
    RelatorioVendaPrazoPdfView,
    RelatorioVendaPrazoView,
)
from .views_retorno import (
    RetornoConfigView,
    RetornoProcedimentoRegraDetailView,
    RetornoProcedimentoRegraListView,
    RetornoVerificarView,
)
from .views_termos_consentimento import (
    TermoConsentimentoArquivarView,
    TermoConsentimentoConfigView,
    TermoConsentimentoDuplicarView,
    TermoConsentimentoPreviewPdfView,
    TermoConsentimentoReativarView,
    TermoConsentimentoResumoView,
    TermoConsentimentoTemplateDetailView,
    TermoConsentimentoTemplateListView,
    TermoConsentimentoVersaoDetailView,
    TermoConsentimentoVersaoPdfView,
    TermoConsentimentoVersoesView,
)
from .views_texto import RevisarTextoClinicoView

app_name = "clinica_beleza"

urlpatterns = [
    # Dashboard
    path("dashboard/", DashboardView.as_view(), name="dashboard"),
    path(
        "dashboard/procedimentos-realizados/",
        ProcedimentosRealizadosView.as_view(),
        name="dashboard-procedimentos-realizados",
    ),
    # Dados do administrador da loja (nome, email, telefone)
    path("loja-info/", LojaInfoView.as_view(), name="loja-info"),
    path("login-config/", LoginConfigView.as_view(), name="login-config"),
    path("dominio-proprio/", DominioProprioConfigView.as_view(), name="dominio-proprio"),
    path(
        "dominio-proprio/verificar/",
        DominioProprioStatusView.as_view(),
        name="dominio-proprio-verificar",
    ),
    path("me/", MeView.as_view(), name="me"),

    # Pacientes
    path("patients/resumo/", PatientResumoView.as_view(), name="patients-resumo"),
    path("patients/", PatientListView.as_view(), name="patients-list"),
    path("patients/<int:pk>/", PatientDetailView.as_view(), name="patients-detail"),
    path("patients/<int:pk>/reativar/", PatientReativarView.as_view(), name="patients-reativar"),
    path("patients/<int:pk>/prazo-pagamento/", PatientPrazoPagamentoView.as_view(), name="patient-prazo-pagamento"),
    path(
        "patients/<int:pk>/financeiro-resumo/",
        PatientFinanceiroResumoView.as_view(),
        name="patient-financeiro-resumo",
    ),
    path("prazos-pagamento/", PrazoPagamentoClinicaListView.as_view(), name="prazos-pagamento"),
    path("prazos-pagamento/<int:pk>/", PrazoPagamentoClinicaDetailView.as_view(), name="prazos-pagamento-detail"),
    path(
        "patients/<int:patient_id>/procedimentos-anteriores/",
        ProcedimentoAnteriorListView.as_view(),
        name="procedimentos-anteriores",
    ),
    path(
        "patients/<int:patient_id>/procedimentos-anteriores/<int:pk>/",
        ProcedimentoAnteriorDetailView.as_view(),
        name="procedimentos-anteriores-detail",
    ),
    path(
        "patients/<int:patient_id>/procedimentos-anteriores/<int:pk>/receber/",
        ProcedimentoAnteriorReceberView.as_view(),
        name="procedimentos-anteriores-receber",
    ),
    path("patients/<int:patient_id>/anamnese/", PatientAnamneseView.as_view(), name="patient-anamnese"),
    path("texto/revisar/", RevisarTextoClinicoView.as_view(), name="texto-revisar"),
    path("patients/<int:patient_id>/consultas/", PatientHistoricoConsultasView.as_view(), name="patient-consultas-historico"),
    path("patients/<int:patient_id>/prescricoes/", PatientPrescricaoView.as_view(), name="patient-prescricoes"),
    path("patients/<int:patient_id>/documentos/", PatientDocumentosView.as_view(), name="patient-documentos"),

    # Consultas (criadas via agenda)
    path("consultas/", ConsultaListView.as_view(), name="consultas-list"),
    path("consultas/resumo-financeiro/", ConsultaResumoFinanceiroView.as_view(), name="consultas-resumo-financeiro"),
    path("consultas/<int:pk>/", ConsultaDetailView.as_view(), name="consultas-detail"),
    path("consultas/<int:pk>/iniciar/", ConsultaIniciarView.as_view(), name="consultas-iniciar"),
    path("consultas/<int:pk>/trocar-profissional/", ConsultaTrocarProfissionalView.as_view(), name="consultas-trocar-profissional"),
    path("consultas/<int:pk>/receber/", ConsultaReceberView.as_view(), name="consultas-receber"),
    path("consultas/<int:pk>/estornar-pagamento/", ConsultaEstornarPagamentoView.as_view(), name="consultas-estornar-pagamento"),
    path("consultas/<int:pk>/emitir-nfse/", ConsultaEmitirNfseView.as_view(), name="consultas-emitir-nfse"),
    path("consultas/<int:pk>/finalizar/", ConsultaFinalizarView.as_view(), name="consultas-finalizar"),
    path("consultas/<int:pk>/reabrir/", ConsultaReabrirView.as_view(), name="consultas-reabrir"),
    path("consultas/<int:pk>/aplicar-protocolo/", ConsultaAplicarProtocoloView.as_view(), name="consultas-aplicar-protocolo"),
    path("consultas/<int:consulta_id>/evolucoes/", ConsultaEvolucaoListView.as_view(), name="consultas-evolucoes"),
    path("consultas/<int:consulta_id>/prescricoes/", ConsultaPrescricaoView.as_view(), name="consultas-prescricoes"),
    path("consultas/<int:consulta_id>/prescricoes/<int:pk>/", ConsultaPrescricaoDeleteView.as_view(), name="consultas-prescricao-delete"),
    path("prescricoes-memed/<int:pk>/pdf/", PrescricaoMemedPdfView.as_view(), name="prescricoes-memed-pdf"),
    path("consultas/<int:consulta_id>/produtos/", ConsultaProdutoListView.as_view(), name="consultas-produtos"),
    path("consultas/<int:consulta_id>/produtos/<int:pk>/", ConsultaProdutoDetailView.as_view(), name="consultas-produtos-detail"),
    path("consultas/<int:consulta_id>/procedimentos/", ConsultaProcedimentoListView.as_view(), name="consultas-procedimentos"),
    path("consultas/<int:consulta_id>/procedimentos/<int:pk>/", ConsultaProcedimentoDetailView.as_view(), name="consultas-procedimentos-detail"),
    path("consultas/<int:pk>/recibo-pdf/", ConsultaReciboPdfView.as_view(), name="consultas-recibo-pdf"),
    path("consultas/<int:consulta_id>/pdf/", ConsultaSecaoPDFView.as_view(), name="consultas-secao-pdf"),
    path("consultas/<int:pk>/termo-consentimento/", ConsultaTermoConsentimentoStatusView.as_view(), name="consultas-termo-status"),
    path("consultas/<int:pk>/termo-consentimento/enviar/", ConsultaEnviarTermoAssinaturaView.as_view(), name="consultas-termo-enviar"),
    path("consultas/<int:pk>/termo-consentimento/reenviar/", ConsultaReenviarTermoAssinaturaView.as_view(), name="consultas-termo-reenviar"),
    path(
        "consultas/<int:pk>/termo-consentimento/esclarecimento/",
        ConsultaEsclarecimentoTermoView.as_view(),
        name="consultas-termo-esclarecimento",
    ),
    path(
        "consultas/<int:pk>/termo-consentimento/link-profissional/",
        ConsultaLinkAssinaturaProfissionalView.as_view(),
        name="consultas-termo-link-profissional",
    ),
    path("consultas/<int:pk>/termo-consentimento/pdf/", ConsultaDownloadTermoPdfView.as_view(), name="consultas-termo-pdf"),
    path(
        "consultas/<int:pk>/termo-consentimento/enviar-pdf-whatsapp/",
        ConsultaEnviarTermoPdfWhatsappView.as_view(),
        name="consultas-termo-enviar-pdf-whatsapp",
    ),
    path(
        "termo-consentimento-pdf/<int:consulta_id>/<int:procedure_id>/<str:token>/",
        TermoConsentimentoPdfPublicView.as_view(),
        name="termo-consentimento-pdf-publico",
    ),
    path("assinar-consentimento/<path:token>/pdf/", ConsultaAssinaturaPdfPublicaView.as_view(), name="assinar-consentimento-pdf"),
    path("assinar-consentimento/<path:token>/", ConsultaAssinaturaPublicaView.as_view(), name="assinar-consentimento"),
    path("assinar-recibo/<path:token>/pdf/", ReciboAssinaturaPdfPublicaView.as_view(), name="assinar-recibo-pdf"),
    path("assinar-recibo/<path:token>/", ReciboAssinaturaPublicaView.as_view(), name="assinar-recibo"),
    path("consultas/<int:pk>/fotos/", ConsultaFotosPacienteView.as_view(), name="consultas-fotos"),
    path("consultas/<int:pk>/resultados-exame/", ConsultaResultadoExameView.as_view(), name="consultas-resultados-exame"),
    path(
        "consultas/<int:pk>/resultados-exame/<int:resultado_id>/",
        ConsultaResultadoExameDetailView.as_view(),
        name="consultas-resultados-exame-detail",
    ),
    path("consultas/<int:pk>/simulacao/", ConsultaSimulacaoListView.as_view(), name="consultas-simulacao"),
    path(
        "consultas/<int:pk>/simulacao/<int:simulacao_id>/",
        ConsultaSimulacaoDetailView.as_view(),
        name="consultas-simulacao-detail",
    ),
    path(
        "consultas/<int:pk>/simulacao/<int:simulacao_id>/ciencia/",
        ConsultaSimulacaoCienciaView.as_view(),
        name="consultas-simulacao-ciencia",
    ),
    path("consultas/<int:pk>/fotos/qr/", ConsultaFotoQrView.as_view(), name="consultas-fotos-qr"),
    path("consultas/<int:pk>/fotos/<int:foto_id>/", ConsultaFotoDeleteView.as_view(), name="consultas-fotos-delete"),
    path("enviar-foto/", EnviarFotoPublicaView.as_view(), name="enviar-foto-query"),
    path("enviar-foto/<path:token>/", EnviarFotoPublicaView.as_view(), name="enviar-foto"),

    # Locais de atendimento
    path("locais-atendimento/", LocalAtendimentoListView.as_view(), name="locais-atendimento-list"),
    path("locais-atendimento/<int:pk>/", LocalAtendimentoDetailView.as_view(), name="locais-atendimento-detail"),

    # Nomes de agenda
    path("nomes-agenda/", NomeAgendaListView.as_view(), name="nomes-agenda-list"),
    path("nomes-agenda/<int:pk>/", NomeAgendaDetailView.as_view(), name="nomes-agenda-detail"),

    # Retorno gratuito (taxa de consulta)
    path("retorno/config/", RetornoConfigView.as_view(), name="retorno-config"),
    path("retorno/procedimentos/", RetornoProcedimentoRegraListView.as_view(), name="retorno-procedimentos-list"),
    path("retorno/procedimentos/<int:pk>/", RetornoProcedimentoRegraDetailView.as_view(), name="retorno-procedimentos-detail"),
    path("retorno/verificar/", RetornoVerificarView.as_view(), name="retorno-verificar"),

    # Convênios
    path("convenios/", ConvenioListView.as_view(), name="convenios-list"),
    path("convenios/<int:pk>/", ConvenioDetailView.as_view(), name="convenios-detail"),
    path("convenios/<int:pk>/precos/", ConvenioPrecosView.as_view(), name="convenios-precos"),

    path("simulacao-estetica/config/", SimulacaoEsteticaConfigView.as_view(), name="simulacao-estetica-config"),

    # Memed — prescrição digital (receituário e exames)
    path("memed/token/", MemedTokenView.as_view(), name="memed-token"),
    path("memed/status/", MemedStatusView.as_view(), name="memed-status"),
    path("memed/timbrado/", MemedTimbradoView.as_view(), name="memed-timbrado"),
    path(
        "memed/verificar-cpf-paciente/",
        MemedVerificarCpfPacienteView.as_view(),
        name="memed-verificar-cpf-paciente",
    ),

    # Profissionais
    path("professionals/", ProfessionalListView.as_view(), name="professionals-list"),
    path("professionals/admin-status/", AdminProfessionalStatusView.as_view(), name="professionals-admin-status"),
    path("professionals/toggle-admin/", AdminProfessionalToggleView.as_view(), name="professionals-toggle-admin"),
    path("professionals/<int:pk>/", ProfessionalDetailView.as_view(), name="professionals-detail"),
    path("professionals/<int:pk>/horarios-trabalho/", HorarioTrabalhoProfissionalView.as_view(), name="horarios-trabalho"),
    path("professionals/<int:pk>/comissoes/", ProfessionalCommissionView.as_view(), name="professional-comissoes"),

    # Procedimentos
    path(
        "procedures/convenio-precos-matrix/",
        ProcedimentoConvenioPrecosMatrixView.as_view(),
        name="procedures-convenio-precos-matrix",
    ),
    path("procedures/categorias/", CategoriaProcedimentoListView.as_view(), name="procedures-categorias"),
    path(
        "procedures/categorias/<int:pk>/",
        CategoriaProcedimentoDetailView.as_view(),
        name="procedures-categorias-detail",
    ),
    path("procedures/", ProcedureListView.as_view(), name="procedures-list"),
    path(
        "procedures/<int:pk>/precos-convenio/",
        ProcedurePrecosConvenioView.as_view(),
        name="procedures-precos-convenio",
    ),
    path("procedures/<int:pk>/", ProcedureDetailView.as_view(), name="procedures-detail"),
    # Protocolos de procedimentos
    path("protocolos/", ProtocolListView.as_view(), name="protocolos-list"),
    path("protocolos/produtos/", ProtocolProdutosOpcoesView.as_view(), name="protocolos-produtos"),
    path(
        "protocolos/personalizados/opcoes/",
        ProtocoloPersonalizadoOpcoesView.as_view(),
        name="protocolos-personalizados-opcoes",
    ),
    path(
        "protocolos/personalizados/",
        ProtocoloPersonalizadoCreateView.as_view(),
        name="protocolos-personalizados-criar",
    ),
    path(
        "protocolos/personalizados/pendentes/",
        ProtocoloPersonalizadoPendentesView.as_view(),
        name="protocolos-personalizados-pendentes",
    ),
    path(
        "protocolos/personalizados/<int:pk>/agendar/",
        ProtocoloPersonalizadoAgendarView.as_view(),
        name="protocolos-personalizados-agendar",
    ),
    path(
        "protocolos/personalizados/<int:pk>/",
        ProtocoloPersonalizadoDetailView.as_view(),
        name="protocolos-personalizados-detail",
    ),
    path("protocolos/<int:pk>/", ProtocolDetailView.as_view(), name="protocolos-detail"),
    path("protocolos/<int:pk>/agendar/", ProtocolAgendarView.as_view(), name="protocolos-agendar"),

    # Pagamentos / Financeiro
    path("payments/", PaymentListView.as_view(), name="payments-list"),
    path("payments/<int:pk>/", PaymentDetailView.as_view(), name="payments-detail"),
    path("payments/<int:pk>/parcelas/", PaymentParcelaView.as_view(), name="payments-parcelas"),
    path(
        "payments/<int:pk>/parcelas/<int:parcela_id>/",
        PaymentParcelaDetailView.as_view(),
        name="payments-parcela-detail",
    ),
    path("payments/<int:pk>/forma/", PaymentFormaView.as_view(), name="payments-forma"),
    path("payments/<int:pk>/enviar-recibo/", PaymentEnviarReciboView.as_view(), name="payments-enviar-recibo"),
    path("payments/<int:pk>/recibo-html/", PaymentReciboHtmlView.as_view(), name="payments-recibo-html"),
    path("payments/<int:pk>/cobrar/", PaymentCobrarView.as_view(), name="payments-cobrar"),
    path("payments/<int:pk>/cobrar-whatsapp/", PaymentCobrarWhatsAppView.as_view(), name="payments-cobrar-whatsapp"),
    path("payments/<int:pk>/recibo-pdf/<str:token>/", ReciboPdfPublicView.as_view(), name="payments-recibo-pdf"),
    path("payments/<int:pk>/recibo-img/<str:token>/", ReciboImagemPublicView.as_view(), name="payments-recibo-img"),
    path("payments/<int:pk>/assinatura-recibo/enviar/", ReciboAssinaturaEnviarView.as_view(), name="payments-assinatura-recibo-enviar"),
    path("payments/<int:pk>/assinatura-recibo/pdf/", ReciboAssinaturaPdfView.as_view(), name="payments-assinatura-recibo-pdf"),
    path("payments/<int:pk>/assinatura-recibo/", ReciboAssinaturaStatusView.as_view(), name="payments-assinatura-recibo"),
    path("financeiro/resumo/", FinanceiroResumoView.as_view(), name="financeiro-resumo"),
    path("despesas/categorias/", CategoriaDespesaListView.as_view(), name="despesas-categorias"),
    path("despesas/", DespesaListView.as_view(), name="despesas-list"),
    path("despesas/<int:pk>/", DespesaDetailView.as_view(), name="despesas-detail"),

    # Agenda/Calendário
    path("agenda/", AgendaView.as_view(), name="agenda"),
    path("agenda/create/", AgendaCreateView.as_view(), name="agenda-create"),
    path(
        "agenda/verificar-disponibilidade/",
        AgendaVerificarDisponibilidadeView.as_view(),
        name="agenda-verificar-disponibilidade",
    ),
    path("agendamento-online/config/", AgendamentoOnlineConfigView.as_view(), name="agendamento-online-config"),
    path("agendamento-online/qr/", AgendamentoOnlineQrView.as_view(), name="agendamento-online-qr"),
    path("agendamento-online/profissionais/", AgendamentoOnlineProfissionaisView.as_view(), name="agendamento-online-profissionais"),
    path("agendamento-online/procedimentos/", AgendamentoOnlineProcedimentosView.as_view(), name="agendamento-online-procedimentos"),
    path("agendamento-online/procedimentos/<int:pk>/", AgendamentoOnlineProcedimentoDetailView.as_view(), name="agendamento-online-procedimento-detail"),
    path("agendamento-online/publico/<slug:slug>/", AgendamentoOnlinePublicoInfoView.as_view(), name="agendamento-online-publico-info"),
    path("agendamento-online/publico/<slug:slug>/categorias/", AgendamentoOnlinePublicoCategoriasView.as_view(), name="agendamento-online-publico-categorias"),
    path("agendamento-online/publico/<slug:slug>/procedimentos/", AgendamentoOnlinePublicoProcedimentosView.as_view(), name="agendamento-online-publico-procedimentos"),
    path("agendamento-online/publico/<slug:slug>/profissionais/", AgendamentoOnlinePublicoProfissionaisView.as_view(), name="agendamento-online-publico-profissionais"),
    path("agendamento-online/publico/<slug:slug>/disponibilidade/", AgendamentoOnlinePublicoDisponibilidadeView.as_view(), name="agendamento-online-publico-disponibilidade"),
    path("agendamento-online/publico/<slug:slug>/paciente/lookup/", AgendamentoOnlinePublicoPacienteLookupView.as_view(), name="agendamento-online-publico-paciente-lookup"),
    path("agendamento-online/publico/<slug:slug>/criar/", AgendamentoOnlinePublicoCriarView.as_view(), name="agendamento-online-publico-criar"),
    path(
        "agendamento-online/publico/<slug:slug>/confirmacao/<path:token>/cancelar/",
        AgendamentoOnlinePublicoCancelarView.as_view(),
        name="agendamento-online-publico-cancelar",
    ),
    path(
        "agendamento-online/publico/<slug:slug>/confirmacao/<path:token>/reagendar/",
        AgendamentoOnlinePublicoReagendarView.as_view(),
        name="agendamento-online-publico-reagendar",
    ),
    path(
        "agendamento-online/publico/<slug:slug>/confirmacao/<path:token>/comprovante.pdf/",
        AgendamentoOnlinePublicoComprovantePdfView.as_view(),
        name="agendamento-online-publico-comprovante-pdf",
    ),
    path(
        "agendamento-online/publico/<slug:slug>/confirmacao/<path:token>/",
        AgendamentoOnlinePublicoConfirmacaoView.as_view(),
        name="agendamento-online-publico-confirmacao",
    ),
    path("agenda/<int:pk>/update/", AgendaUpdateView.as_view(), name="agenda-update"),
    path("agenda/<int:pk>/delete/", AgendaDeleteView.as_view(), name="agenda-delete"),
    path("agenda/<int:pk>/reenviar-mensagem/", AgendaReenviarMensagemView.as_view(), name="agenda-reenviar-mensagem"),
    path("confirmar-agendamento/<path:token>/", ConfirmarAgendamentoPublicaView.as_view(), name="confirmar-agendamento"),
    # Bloqueio de Horários
    path("bloqueios/", BloqueioHorarioListView.as_view(), name="bloqueios-list"),
    path("bloqueios/<int:pk>/", BloqueioHorarioDetailView.as_view(), name="bloqueios-detail"),
    # Campanhas de promoções
    path("campanhas/", CampanhaPromocaoListView.as_view(), name="campanhas-list"),
    path("campanhas/<int:pk>/", CampanhaPromocaoDetailView.as_view(), name="campanhas-detail"),
    path("campanhas/<int:pk>/enviar/", CampanhaPromocaoEnviarView.as_view(), name="campanhas-enviar"),
    # Novidades / promoções na página pública
    path("novidades/config/", NovidadeConfigView.as_view(), name="novidades-config"),
    path("novidades/", NovidadeListView.as_view(), name="novidades-list"),
    path("novidades/bulk/", NovidadeBulkView.as_view(), name="novidades-bulk"),
    path("novidades/<int:pk>/", NovidadeDetailView.as_view(), name="novidades-detail"),
    path("novidades/publico/<slug:slug>/", NovidadePublicoView.as_view(), name="novidades-publico"),
    # Estoque
    path("estoque/", ProdutoEstoqueListView.as_view(), name="estoque-list"),
    path("estoque/resumo/", EstoqueResumoView.as_view(), name="estoque-resumo"),
    path("estoque/categorias/", CategoriaEstoqueListView.as_view(), name="estoque-categorias"),
    path("estoque/categorias/<int:pk>/", CategoriaEstoqueDetailView.as_view(), name="estoque-categorias-detail"),
    path("estoque/mover/", ProdutoEstoqueMoverView.as_view(), name="estoque-mover"),
    path("estoque/importar-xml/", EstoqueImportarXmlView.as_view(), name="estoque-importar-xml"),
    path("estoque/nfe-financeiro/", EstoqueNfeFinanceiroView.as_view(), name="estoque-nfe-financeiro"),
    path("estoque/nfe-pendentes/", EstoqueNfePendentesView.as_view(), name="estoque-nfe-pendentes"),
    path("estoque/nfe-pendentes/sincronizar/", EstoqueNfeSincronizarView.as_view(), name="estoque-nfe-sincronizar"),
    path("estoque/nfe-pendentes/<int:pk>/", EstoqueNfePendentePreviewView.as_view(), name="estoque-nfe-pendente"),
    path("estoque/nfe-pendentes/<int:pk>/confirmar/", EstoqueNfePendenteConfirmarView.as_view(), name="estoque-nfe-confirmar"),
    path("estoque/nfe-pendentes/<int:pk>/ignorar/", EstoqueNfePendenteIgnorarView.as_view(), name="estoque-nfe-ignorar"),
    path("estoque/fornecedores/", FornecedorListView.as_view(), name="estoque-fornecedores"),
    path("estoque/fornecedores/<int:pk>/", FornecedorDetailView.as_view(), name="estoque-fornecedores-detail"),
    path("estoque/fornecedores/<int:pk>/produtos/", FornecedorProdutoListView.as_view(), name="estoque-fornecedores-produtos"),
    path("estoque/fornecedores/<int:pk>/catalogo/", FornecedorCatalogoView.as_view(), name="estoque-fornecedores-catalogo"),
    path("estoque/fornecedores/<int:pk>/catalogo/preview/", FornecedorCatalogoPreviewView.as_view(), name="estoque-fornecedores-catalogo-preview"),
    path("estoque/fornecedores/<int:pk>/catalogo/importar/", FornecedorCatalogoImportarView.as_view(), name="estoque-fornecedores-catalogo-importar"),
    path("estoque/caixa/", CaixaSessaoView.as_view(), name="estoque-caixa"),
    path("estoque/caixa/fechamentos/", CaixaFechamentosView.as_view(), name="estoque-caixa-fechamentos"),
    path("estoque/caixa/fechamentos/<int:pk>/html/", CaixaFechamentoHtmlView.as_view(), name="estoque-caixa-fechamento-html"),
    path("estoque/caixa/fechar/", CaixaFecharView.as_view(), name="estoque-caixa-fechar"),
    path("estoque/vendas/", VendaProdutoListView.as_view(), name="estoque-vendas"),
    path("estoque/vendas/<int:pk>/cancelar/", VendaProdutoCancelarView.as_view(), name="estoque-vendas-cancelar"),
    path("estoque/vendas/<int:pk>/nfce/", VendaNfceView.as_view(), name="estoque-vendas-nfce"),
    path("estoque/pedidos/", PedidoCompraListView.as_view(), name="estoque-pedidos"),
    path("estoque/pedidos/assinantes/", PedidoCompraAssinantesView.as_view(), name="estoque-pedidos-assinantes"),
    path("estoque/pedidos/buscar-pacientes/", PedidoCompraBuscarPacientesView.as_view(), name="estoque-pedidos-buscar-pacientes"),
    path("estoque/pedidos/<int:pk>/", PedidoCompraDetailView.as_view(), name="estoque-pedidos-detail"),
    path("estoque/pedidos/<int:pk>/cancelar/", PedidoCompraCancelarView.as_view(), name="estoque-pedidos-cancelar"),
    path("estoque/pedidos/<int:pk>/assinar-clinica/", PedidoCompraAssinarClinicaView.as_view(), name="estoque-pedidos-assinar-clinica"),
    path("estoque/pedidos/<int:pk>/enviar/", PedidoCompraEnviarView.as_view(), name="estoque-pedidos-enviar"),
    path("estoque/pedidos/<int:pk>/pdf/", PedidoCompraPdfView.as_view(), name="estoque-pedidos-pdf"),
    path("estoque/pedidos/<int:pk>/pdf-public/<str:token>/", PedidoCompraPdfPublicView.as_view(), name="estoque-pedidos-pdf-public"),
    path("estoque/pedidos/<int:pk>/img-public/<str:token>/", PedidoCompraImagemPublicView.as_view(), name="estoque-pedidos-img-public"),
    path("estoque/<int:pk>/", ProdutoEstoqueDetailView.as_view(), name="estoque-detail"),
    path("estoque/<int:pk>/movimentar/", MovimentacaoEstoqueView.as_view(), name="estoque-movimentar"),
    path("estoque/<int:pk>/compras/", EstoqueProdutoComprasView.as_view(), name="estoque-compras"),
    # Templates de documentos clínicos
    path("templates/", DocumentTemplateListView.as_view(), name="templates-list"),
    path("templates/<int:pk>/", DocumentTemplateDetailView.as_view(), name="templates-detail"),
    path("termos-consentimento/", TermoConsentimentoTemplateListView.as_view(), name="termos-consentimento-list"),
    path("termos-consentimento/config/", TermoConsentimentoConfigView.as_view(), name="termos-consentimento-config"),
    path("termos-consentimento/resumo/", TermoConsentimentoResumoView.as_view(), name="termos-consentimento-resumo"),
    path("termos-consentimento/preview-pdf/", TermoConsentimentoPreviewPdfView.as_view(), name="termos-consentimento-preview-pdf"),
    path("termos-consentimento/<int:pk>/versoes/", TermoConsentimentoVersoesView.as_view(), name="termos-consentimento-versoes"),
    path(
        "termos-consentimento/<int:pk>/versoes/<int:versao>/",
        TermoConsentimentoVersaoDetailView.as_view(),
        name="termos-consentimento-versao-detail",
    ),
    path(
        "termos-consentimento/<int:pk>/versoes/<int:versao>/pdf/",
        TermoConsentimentoVersaoPdfView.as_view(),
        name="termos-consentimento-versao-pdf",
    ),
    path("termos-consentimento/<int:pk>/arquivar/", TermoConsentimentoArquivarView.as_view(), name="termos-consentimento-arquivar"),
    path("termos-consentimento/<int:pk>/reativar/", TermoConsentimentoReativarView.as_view(), name="termos-consentimento-reativar"),
    path("termos-consentimento/<int:pk>/duplicar/", TermoConsentimentoDuplicarView.as_view(), name="termos-consentimento-duplicar"),
    path("termos-consentimento/<int:pk>/", TermoConsentimentoTemplateDetailView.as_view(), name="termos-consentimento-detail"),
    # Documentos da consulta
    path("consultas/<int:consulta_id>/documentos/", ConsultaDocumentoListView.as_view(), name="consulta-documentos-list"),
    path("consultas/<int:consulta_id>/documentos/<int:doc_id>/", ConsultaDocumentoDeleteView.as_view(), name="consulta-documentos-delete"),
    # Prontuário do paciente
    path("patients/<int:patient_id>/prontuario/", ProntuarioView.as_view(), name="prontuario"),
    path("patients/<int:patient_id>/prontuario/pdf/", ProntuarioPDFView.as_view(), name="prontuario-pdf"),
    path("fotos/comparacao/pdf/", ComparacaoFotosPDFView.as_view(), name="fotos-comparacao-pdf"),
    # PDF de documento individual
    path("documentos/<int:doc_id>/pdf/", DocumentoPDFView.as_view(), name="documento-pdf"),
    # Relatórios
    path("relatorios/comissoes/", RelatorioComissoesView.as_view(), name="relatorio-comissoes"),
    path("relatorios/comissoes/pdf/", RelatorioComissoesPdfView.as_view(), name="relatorio-comissoes-pdf"),
    path("relatorios/faturamento/", RelatorioFaturamentoView.as_view(), name="relatorio-faturamento"),
    path("relatorios/faturamento/pdf/", RelatorioFaturamentoPdfView.as_view(), name="relatorio-faturamento-pdf"),
    path("relatorios/lancamentos/", RelatorioLancamentosView.as_view(), name="relatorio-lancamentos"),
    path("relatorios/lancamentos/pdf/", RelatorioLancamentosPdfView.as_view(), name="relatorio-lancamentos-pdf"),
    path("relatorios/descontos/", RelatorioDescontosView.as_view(), name="relatorio-descontos"),
    path("relatorios/descontos/pdf/", RelatorioDescontosPdfView.as_view(), name="relatorio-descontos-pdf"),
    path("relatorios/venda-prazo/", RelatorioVendaPrazoView.as_view(), name="relatorio-venda-prazo"),
    path("relatorios/venda-prazo/pdf/", RelatorioVendaPrazoPdfView.as_view(), name="relatorio-venda-prazo-pdf"),
    path("relatorios/inadimplentes/", RelatorioInadimplentesView.as_view(), name="relatorio-inadimplentes"),
    path("relatorios/inadimplentes/pdf/", RelatorioInadimplentesPdfView.as_view(), name="relatorio-inadimplentes-pdf"),
    path("relatorios/repasse-consultas/", RelatorioRepasseConsultaView.as_view(), name="relatorio-repasse-consultas"),
    path("relatorios/repasse-consultas/pdf/", RelatorioRepasseConsultaPdfView.as_view(), name="relatorio-repasse-consultas-pdf"),
    path("relatorios/folgas-bloqueios/", RelatorioFolgasBloqueiosView.as_view(), name="relatorio-folgas-bloqueios"),
    path(
        "relatorios/folgas-bloqueios/pdf/",
        RelatorioFolgasBloqueiosPdfView.as_view(),
        name="relatorio-folgas-bloqueios-pdf",
    ),

    # Configuração NFS-e (individual por loja)
    path("nfse-config/", NFSeConfigView.as_view(), name="nfse-config"),
    path("nfse-config/test-issnet/", NFSeConfigTestISSNetView.as_view(), name="nfse-config-test-issnet"),
    path("nfce-config/", NfceConfigView.as_view(), name="nfce-config"),

    # Webhook Asaas da loja (conta própria — configurar URL no painel Asaas)
    path("webhooks/asaas/<str:loja_slug>/", clinica_beleza_asaas_webhook, name="asaas-webhook"),

    # Orçamentos
    path("orcamentos/", OrcamentoConsultaView.as_view(), name="orcamentos"),
    path("orcamentos/<int:orcamento_id>/", OrcamentoDetalheView.as_view(), name="orcamento-detalhe"),
    path("orcamentos/<int:orcamento_id>/pdf/", OrcamentoPDFView.as_view(), name="orcamento-pdf"),
    path("orcamentos/<int:orcamento_id>/pdf-public/<str:token>/", OrcamentoPDFPublicView.as_view(), name="orcamento-pdf-public"),
    path("orcamentos/<int:orcamento_id>/img-public/<str:token>/", OrcamentoImagemPublicView.as_view(), name="orcamento-img-public"),
    path("orcamentos/<int:orcamento_id>/enviar/", OrcamentoEnviarView.as_view(), name="orcamento-enviar"),
]
