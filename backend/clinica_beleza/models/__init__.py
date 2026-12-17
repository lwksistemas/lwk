"""Models da Clínica da Beleza.

Importe via ``from clinica_beleza.models import X``.
"""
from .agendamento_online import (
    AgendamentoOnlineConfig,
    AgendamentoOnlineHorario,
    AgendamentoOnlineProcedimento,
    AgendamentoOnlineProfissional,
)
from .novidades import Novidade, NovidadeConfig
from .appointments import Appointment, AppointmentProcedure, BloqueioHorario
from .consultas import (
    Consulta,
    ConsultaAssinaturaTermo,
    ConsultaEvolucao,
    ConsultaTermoDocumento,
    ConsultaTermoDocumentoProcedimento,
    ConsultaTermoInteracao,
    ConsultaTermoProcedimento,
    MemedTimbrado,
    PrescricaoMemed,
)
from .convenios import Convenio, ConvenioProcedimentoPreco, LocalAtendimento, NomeAgenda
from .documentos import DocumentoClinico, DocumentTemplate
from .estoque import (
    CategoriaEstoque,
    CompraFornecedorEstoque,
    ConsultaProdutoUtilizado,
    ComprovanteEnvio,
    EquipamentoAnexo,
    EquipamentoCategoria,
    EquipamentoClinica,
    EquipamentoProcedimento,
    FechamentoLocacao,
    FechamentoRevisao,
    LocacaoEquipamento,
    LoteProdutoEstoque,
    MovimentacaoEstoque,
    NfeDistribuicaoEstado,
    NotaEntradaNfe,
    ProdutoEstoque,
    SessaoCaixa,
    UsoEquipamento,
    VendaBalcao,
    VendaBalcaoItem,
    VinculoProdutoFornecedor,
)
from .financeiro import (
    CampanhaPromocao,
    CategoriaDespesa,
    Despesa,
    Payment,
    ProcedimentoAnterior,
    ProcedimentoAnteriorRecebimento,
    ReciboAssinatura,
)
from .fornecedores import (
    Fornecedor,
    FornecedorProduto,
    PedidoCompra,
    PedidoCompraAssinatura,
    PedidoCompraItem,
    PedidoCompraPaciente,
)
from .fotos import PacienteFotoAcompanhamento
from .nfce import NfceConfig, NfceCupom
from .nfse_config import ClinicaBelezaNFSeConfig
from .orcamento import OrcamentoConsulta, OrcamentoItem
from .cadastro_config import ClinicaCadastroConfig
from .unificacao import PermissaoUnificacao, UnificacaoCadastro
from .patients import Patient, PatientAnamnese, PrazoPagamentoClinica
from .procedures import CategoriaProcedimento, Procedure, ProcedureProtocol
from .professionals import HorarioTrabalhoProfissional, Professional, ProfessionalCommission
from .protocolo import (
    ProtocoloContrato,
    ProtocoloContratoProcedimento,
    ProtocoloContratoProduto,
    ProtocoloContratoProdutoSessao,
    ProtocoloContratoSessaoProcedimento,
    ProtocoloProcedimento,
    ProtocoloProduto,
)
from .resultado_exame import ResultadoExamePaciente
from .retorno import AgendaRetornoConfig, RetornoProcedimentoRegra
from .simulacao_estetica import SimulacaoConsulta, SimulacaoEsteticaConfig
from .termos_consentimento import (
    TermoConsentimentoConfig,
    TermoConsentimentoTemplate,
    TermoConsentimentoTemplateVersion,
)

__all__ = [
    "AgendaRetornoConfig",
    "AgendamentoOnlineConfig",
    "AgendamentoOnlineHorario",
    "AgendamentoOnlineProcedimento",
    "AgendamentoOnlineProfissional",
    "Novidade",
    "NovidadeConfig",
    "Appointment",
    "AppointmentProcedure",
    "BloqueioHorario",
    "CampanhaPromocao",
    "CategoriaDespesa",
    "CategoriaEstoque",
    "CompraFornecedorEstoque",
    "CategoriaProcedimento",
    "ClinicaBelezaNFSeConfig",
    "ClinicaCadastroConfig",
    "Consulta",
    "ConsultaAssinaturaTermo",
    "ConsultaEvolucao",
    "ConsultaProdutoUtilizado",
    "ConsultaTermoDocumento",
    "ConsultaTermoDocumentoProcedimento",
    "ConsultaTermoInteracao",
    "ConsultaTermoProcedimento",
    "Convenio",
    "ConvenioProcedimentoPreco",
    "Despesa",
    "ComprovanteEnvio",
    "EquipamentoAnexo",
    "EquipamentoCategoria",
    "EquipamentoClinica",
    "EquipamentoProcedimento",
    "FechamentoLocacao",
    "FechamentoRevisao",
    "LocacaoEquipamento",
    "DocumentTemplate",
    "DocumentoClinico",
    "Fornecedor",
    "FornecedorProduto",
    "PedidoCompra",
    "PedidoCompraAssinatura",
    "PedidoCompraItem",
    "PedidoCompraPaciente",
    "HorarioTrabalhoProfissional",
    "LocalAtendimento",
    "LoteProdutoEstoque",
    "MemedTimbrado",
    "MovimentacaoEstoque",
    "NfceConfig",
    "NfceCupom",
    "NfeDistribuicaoEstado",
    "NotaEntradaNfe",
    "NomeAgenda",
    "OrcamentoConsulta",
    "OrcamentoItem",
    "PacienteFotoAcompanhamento",
    "Patient",
    "PatientAnamnese",
    "Payment",
    "PrazoPagamentoClinica",
    "ProcedimentoAnterior",
    "ProcedimentoAnteriorRecebimento",
    "ReciboAssinatura",
    "PrescricaoMemed",
    "Procedure",
    "ProcedureProtocol",
    "ProtocoloContrato",
    "ProtocoloContratoProcedimento",
    "ProtocoloContratoProduto",
    "ProtocoloContratoProdutoSessao",
    "ProtocoloContratoSessaoProcedimento",
    "ProtocoloProcedimento",
    "ProtocoloProduto",
    "TermoConsentimentoConfig",
    "TermoConsentimentoTemplate",
    "TermoConsentimentoTemplateVersion",
    "UsoEquipamento",
    "ProdutoEstoque",
    "SessaoCaixa",
    "VendaBalcao",
    "VendaBalcaoItem",
    "VinculoProdutoFornecedor",
    "Professional",
    "ProfessionalCommission",
    "ResultadoExamePaciente",
    "RetornoProcedimentoRegra",
    "SimulacaoConsulta",
    "SimulacaoEsteticaConfig",
]
