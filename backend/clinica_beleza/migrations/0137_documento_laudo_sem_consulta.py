"""Documento clínico e laudo podem nascer no prontuário, sem consulta.

Não regrava documentos, laudos, atendimentos nem cobranças já existentes.
"""

from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ("clinica_beleza", "0136_taxa_tipo_agenda"),
    ]

    operations = [
        migrations.AlterField(
            model_name="documentoclinico",
            name="consulta",
            field=models.ForeignKey(
                blank=True,
                help_text="Vazio quando o documento foi emitido no prontuário, sem atendimento.",
                null=True,
                on_delete=models.SET_NULL,
                related_name="documentos",
                to="clinica_beleza.consulta",
                verbose_name="Consulta",
            ),
        ),
        migrations.AlterField(
            model_name="resultadoexamepaciente",
            name="consulta",
            field=models.ForeignKey(
                blank=True,
                help_text="Consulta em que o PDF foi importado. Vazio quando a importação partiu do prontuário.",
                null=True,
                on_delete=models.SET_NULL,
                related_name="resultados_exame",
                to="clinica_beleza.consulta",
                verbose_name="Consulta do retorno",
            ),
        ),
        migrations.AddField(
            model_name="resultadoexamepaciente",
            name="professional",
            field=models.ForeignKey(
                blank=True,
                null=True,
                on_delete=models.SET_NULL,
                related_name="resultados_exame_importados",
                to="clinica_beleza.professional",
                verbose_name="Profissional que importou",
            ),
        ),
    ]
