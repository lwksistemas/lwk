"""Locação separada da ficha da máquina.

Copia a locação já gravada na ficha para um registro próprio.
Não apaga equipamento, anexo, uso nem despesa.
"""

from decimal import Decimal

from django.db import migrations, models


def copiar_locacoes_existentes(apps, schema_editor):
    Equipamento = apps.get_model("clinica_beleza", "EquipamentoClinica")
    Locacao = apps.get_model("clinica_beleza", "LocacaoEquipamento")
    mapa = {
        "mensal": ("valor_fixo", "mensal"),
        "periodo": ("valor_fixo", "personalizado"),
        "por_uso": ("por_utilizacao", "por_utilizacao"),
    }
    for equipamento in Equipamento.objects.all().iterator():
        if equipamento.registro_anvisa and not equipamento.exige_anvisa:
            equipamento.exige_anvisa = True
            equipamento.save(update_fields=["exige_anvisa"])
        if equipamento.propriedade == "proprio":
            continue
        if Locacao.objects.filter(equipamento_id=equipamento.id).exists():
            continue
        modalidade, periodo = mapa.get(equipamento.modalidade_locacao or "", ("", "diario"))
        valor = equipamento.valor or Decimal("0")
        Locacao.objects.create(
            loja_id=equipamento.loja_id,
            equipamento_id=equipamento.id,
            numero=1,
            fornecedor_id=equipamento.fornecedor_id,
            proprietario_nome=equipamento.proprietario_nome or "",
            proprietario_documento=equipamento.proprietario_documento or "",
            data_inicio=equipamento.data_entrada,
            previsao_devolucao=equipamento.previsao_devolucao,
            modalidade=modalidade,
            periodo=periodo,
            valor_fixo=valor if modalidade == "valor_fixo" else Decimal("0"),
            valor_utilizacao=valor if modalidade == "por_utilizacao" else Decimal("0"),
            numero_nota=equipamento.numero_nota or "",
            chave_nfe=equipamento.chave_nfe or "",
            numero_remessa=equipamento.numero_remessa or "",
            numero_contrato=equipamento.numero_contrato or "",
            observacoes=equipamento.observacoes or "",
            situacao="finalizada" if equipamento.situacao == "devolvido" else "em_andamento",
            situacao_devolucao="devolvida" if equipamento.situacao == "devolvido" else "",
        )


class Migration(migrations.Migration):

    dependencies = [
        ("clinica_beleza", "0137_documento_laudo_sem_consulta"),
    ]

    operations = [
        migrations.AddField(
            model_name="equipamentoclinica",
            name="exige_anvisa",
            field=models.BooleanField(default=False),
        ),
        migrations.AddField(
            model_name="equipamentoclinica",
            name="foto",
            field=models.FileField(blank=True, null=True, upload_to="clinica/equipamentos/fotos/%Y/%m/"),
        ),
        migrations.CreateModel(
            name="LocacaoEquipamento",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("loja_id", models.IntegerField(db_index=True, help_text="ID da loja proprietária deste registro")),
                ("numero", models.PositiveIntegerField(default=1)),
                ("proprietario_nome", models.CharField(blank=True, default="", max_length=200)),
                ("proprietario_documento", models.CharField(blank=True, default="", max_length=20)),
                ("data_inicio", models.DateField(blank=True, null=True)),
                ("previsao_devolucao", models.DateField(blank=True, null=True)),
                ("data_encerramento", models.DateField(blank=True, null=True)),
                ("modalidade", models.CharField(blank=True, default="", max_length=20)),
                ("periodo", models.CharField(blank=True, default="diario", max_length=20)),
                ("valor_fixo", models.DecimalField(decimal_places=2, default=0, max_digits=12)),
                ("minimo_disparos", models.PositiveIntegerField(default=0)),
                ("valor_disparo", models.DecimalField(decimal_places=2, default=0, max_digits=12)),
                ("valor_disparo_abaixo", models.DecimalField(decimal_places=2, default=0, max_digits=12)),
                ("valor_hora", models.DecimalField(decimal_places=2, default=0, max_digits=12)),
                ("valor_utilizacao", models.DecimalField(decimal_places=2, default=0, max_digits=12)),
                ("isencao_por_periodo", models.BooleanField(default=True)),
                ("numero_nota", models.CharField(blank=True, default="", max_length=20)),
                ("chave_nfe", models.CharField(blank=True, default="", max_length=44)),
                ("numero_remessa", models.CharField(blank=True, default="", max_length=40)),
                ("numero_contrato", models.CharField(blank=True, default="", max_length=40)),
                ("observacoes", models.TextField(blank=True, default="")),
                ("situacao", models.CharField(default="em_andamento", max_length=20)),
                ("situacao_conferencia", models.CharField(blank=True, default="", max_length=20)),
                ("situacao_devolucao", models.CharField(blank=True, default="", max_length=20)),
                ("devolucao_em", models.DateTimeField(blank=True, null=True)),
                ("devolucao_responsavel", models.CharField(blank=True, default="", max_length=200)),
                ("devolucao_representante", models.CharField(blank=True, default="", max_length=200)),
                ("devolucao_observacao", models.TextField(blank=True, default="")),
                ("created_at", models.DateTimeField(auto_now_add=True)),
                ("updated_at", models.DateTimeField(auto_now=True)),
                ("equipamento", models.ForeignKey(on_delete=models.deletion.CASCADE, related_name="locacoes", to="clinica_beleza.equipamentoclinica")),
                ("fornecedor", models.ForeignKey(blank=True, null=True, on_delete=models.deletion.SET_NULL, related_name="locacoes_equipamento", to="clinica_beleza.fornecedor")),
            ],
            options={"ordering": ["-numero", "-id"]},
        ),
        migrations.AddConstraint(
            model_name="locacaoequipamento",
            constraint=models.UniqueConstraint(fields=("equipamento", "numero"), name="cb_locacao_numero_uniq"),
        ),
        migrations.AddConstraint(
            model_name="locacaoequipamento",
            constraint=models.UniqueConstraint(condition=models.Q(situacao="em_andamento"), fields=("equipamento",), name="cb_locacao_aberta_uniq"),
        ),
        migrations.CreateModel(
            name="FechamentoLocacao",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("loja_id", models.IntegerField(db_index=True, help_text="ID da loja proprietária deste registro")),
                ("numero_comprovante", models.CharField(blank=True, default="", max_length=30)),
                ("revisao", models.PositiveIntegerField(default=1)),
                ("quantidade", models.PositiveIntegerField(default=1)),
                ("total_disparos", models.PositiveIntegerField(blank=True, null=True)),
                ("leitura_inicial", models.PositiveIntegerField(blank=True, null=True)),
                ("leitura_final", models.PositiveIntegerField(blank=True, null=True)),
                ("dias", models.JSONField(blank=True, default=list)),
                ("condicoes", models.JSONField(blank=True, default=dict)),
                ("diaria_isenta", models.BooleanField(default=False)),
                ("valor_periodo", models.DecimalField(decimal_places=2, default=0, max_digits=12)),
                ("valor_disparos", models.DecimalField(decimal_places=2, default=0, max_digits=12)),
                ("valor_total", models.DecimalField(decimal_places=2, default=0, max_digits=12)),
                ("valor_unitario_disparo", models.DecimalField(decimal_places=2, default=0, max_digits=12)),
                ("foto_visor", models.FileField(blank=True, null=True, upload_to="clinica/equipamentos/visores/%Y/%m/")),
                ("observacoes", models.TextField(blank=True, default="")),
                ("responsavel_id", models.PositiveIntegerField(blank=True, null=True)),
                ("responsavel_nome", models.CharField(blank=True, default="", max_length=200)),
                ("confirmado_em", models.DateTimeField(auto_now_add=True)),
                ("conferencia_representante", models.CharField(blank=True, default="", max_length=200)),
                ("conferencia_em", models.DateTimeField(blank=True, null=True)),
                ("conferencia_responsavel", models.CharField(blank=True, default="", max_length=200)),
                ("conferencia_observacao", models.TextField(blank=True, default="")),
                ("conferencia_motivo", models.TextField(blank=True, default="")),
                ("locacao", models.OneToOneField(on_delete=models.deletion.PROTECT, related_name="fechamento", to="clinica_beleza.locacaoequipamento")),
            ],
        ),
        migrations.CreateModel(
            name="FechamentoRevisao",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("loja_id", models.IntegerField(db_index=True, help_text="ID da loja proprietária deste registro")),
                ("revisao", models.PositiveIntegerField()),
                ("quantidade_anterior", models.PositiveIntegerField(default=0)),
                ("disparos_anteriores", models.PositiveIntegerField(blank=True, null=True)),
                ("valor_anterior", models.DecimalField(decimal_places=2, default=0, max_digits=12)),
                ("quantidade_nova", models.PositiveIntegerField(default=0)),
                ("disparos_novos", models.PositiveIntegerField(blank=True, null=True)),
                ("valor_novo", models.DecimalField(decimal_places=2, default=0, max_digits=12)),
                ("motivo", models.TextField()),
                ("responsavel_id", models.PositiveIntegerField(blank=True, null=True)),
                ("responsavel_nome", models.CharField(blank=True, default="", max_length=200)),
                ("created_at", models.DateTimeField(auto_now_add=True)),
                ("fechamento", models.ForeignKey(on_delete=models.deletion.CASCADE, related_name="revisoes", to="clinica_beleza.fechamentolocacao")),
            ],
            options={"ordering": ["-revisao", "-id"]},
        ),
        migrations.CreateModel(
            name="ComprovanteEnvio",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("loja_id", models.IntegerField(db_index=True, help_text="ID da loja proprietária deste registro")),
                ("canal", models.CharField(max_length=20)),
                ("destinatario", models.CharField(blank=True, default="", max_length=200)),
                ("situacao", models.CharField(default="enviado", max_length=20)),
                ("detalhe", models.CharField(blank=True, default="", max_length=300)),
                ("responsavel_id", models.PositiveIntegerField(blank=True, null=True)),
                ("responsavel_nome", models.CharField(blank=True, default="", max_length=200)),
                ("created_at", models.DateTimeField(auto_now_add=True)),
                ("fechamento", models.ForeignKey(on_delete=models.deletion.CASCADE, related_name="envios", to="clinica_beleza.fechamentolocacao")),
            ],
            options={"ordering": ["-created_at"]},
        ),
        migrations.CreateModel(
            name="EquipamentoCategoria",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("loja_id", models.IntegerField(db_index=True, help_text="ID da loja proprietária deste registro")),
                ("categoria", models.ForeignKey(on_delete=models.deletion.CASCADE, related_name="equipamentos", to="clinica_beleza.categoriaprocedimento")),
                ("equipamento", models.ForeignKey(on_delete=models.deletion.CASCADE, related_name="categorias", to="clinica_beleza.equipamentoclinica")),
            ],
        ),
        migrations.AddConstraint(
            model_name="equipamentocategoria",
            constraint=models.UniqueConstraint(fields=("equipamento", "categoria"), name="cb_equip_categoria_uniq"),
        ),
        migrations.CreateModel(
            name="EquipamentoProcedimento",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("loja_id", models.IntegerField(db_index=True, help_text="ID da loja proprietária deste registro")),
                ("equipamento", models.ForeignKey(on_delete=models.deletion.CASCADE, related_name="procedimentos", to="clinica_beleza.equipamentoclinica")),
                ("procedure", models.ForeignKey(on_delete=models.deletion.CASCADE, related_name="equipamentos", to="clinica_beleza.procedure")),
            ],
        ),
        migrations.AddConstraint(
            model_name="equipamentoprocedimento",
            constraint=models.UniqueConstraint(fields=("equipamento", "procedure"), name="cb_equip_procedimento_uniq"),
        ),
        migrations.AddField(
            model_name="equipamentoanexo",
            name="locacao",
            field=models.ForeignKey(blank=True, null=True, on_delete=models.deletion.CASCADE, related_name="anexos", to="clinica_beleza.locacaoequipamento"),
        ),
        migrations.AddField(
            model_name="appointmentprocedure",
            name="equipamento",
            field=models.ForeignKey(blank=True, null=True, on_delete=models.deletion.SET_NULL, related_name="procedimentos_atendimento", to="clinica_beleza.equipamentoclinica", verbose_name="Máquina utilizada"),
        ),
        migrations.RunPython(copiar_locacoes_existentes, migrations.RunPython.noop),
    ]
