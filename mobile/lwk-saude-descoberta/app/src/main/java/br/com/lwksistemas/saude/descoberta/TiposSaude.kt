package br.com.lwksistemas.saude.descoberta

import androidx.health.connect.client.permission.HealthPermission
import androidx.health.connect.client.records.ActiveCaloriesBurnedRecord
import androidx.health.connect.client.records.BasalMetabolicRateRecord
import androidx.health.connect.client.records.BloodGlucoseRecord
import androidx.health.connect.client.records.BloodPressureRecord
import androidx.health.connect.client.records.BodyFatRecord
import androidx.health.connect.client.records.BodyTemperatureRecord
import androidx.health.connect.client.records.DistanceRecord
import androidx.health.connect.client.records.ElevationGainedRecord
import androidx.health.connect.client.records.ExerciseSessionRecord
import androidx.health.connect.client.records.FloorsClimbedRecord
import androidx.health.connect.client.records.HeartRateRecord
import androidx.health.connect.client.records.HeartRateVariabilityRmssdRecord
import androidx.health.connect.client.records.HeightRecord
import androidx.health.connect.client.records.OxygenSaturationRecord
import androidx.health.connect.client.records.Record
import androidx.health.connect.client.records.RespiratoryRateRecord
import androidx.health.connect.client.records.RestingHeartRateRecord
import androidx.health.connect.client.records.SkinTemperatureRecord
import androidx.health.connect.client.records.SleepSessionRecord
import androidx.health.connect.client.records.StepsRecord
import androidx.health.connect.client.records.TotalCaloriesBurnedRecord
import androidx.health.connect.client.records.Vo2MaxRecord
import androidx.health.connect.client.records.WeightRecord
import kotlin.reflect.KClass

/** Um tipo de dado do Health Connect que queremos medir no relógio. */
data class TipoSaude(
    val chave: String,
    val nome: String,
    val classe: KClass<out Record>,
) {
    val permissao: String get() = HealthPermission.getReadPermission(classe)
}

object TiposSaude {
    val todos: List<TipoSaude> = listOf(
        TipoSaude("frequencia_cardiaca", "Frequência cardíaca", HeartRateRecord::class),
        TipoSaude("fc_repouso", "Frequência cardíaca em repouso", RestingHeartRateRecord::class),
        TipoSaude("spo2", "Oxigenação (SpO2)", OxygenSaturationRecord::class),
        TipoSaude("pressao", "Pressão arterial", BloodPressureRecord::class),
        TipoSaude("respiracao", "Frequência respiratória", RespiratoryRateRecord::class),
        TipoSaude("hrv", "Variabilidade da FC (HRV)", HeartRateVariabilityRmssdRecord::class),
        TipoSaude("temp_pele", "Temperatura da pele", SkinTemperatureRecord::class),
        TipoSaude("temp_corporal", "Temperatura corporal", BodyTemperatureRecord::class),
        TipoSaude("passos", "Passos", StepsRecord::class),
        TipoSaude("calorias", "Calorias", TotalCaloriesBurnedRecord::class),
        TipoSaude("calorias_ativas", "Calorias ativas", ActiveCaloriesBurnedRecord::class),
        TipoSaude("distancia", "Distância", DistanceRecord::class),
        TipoSaude("andares", "Andares", FloorsClimbedRecord::class),
        TipoSaude("elevacao", "Elevação", ElevationGainedRecord::class),
        TipoSaude("vo2", "VO₂ máx", Vo2MaxRecord::class),
        TipoSaude("peso", "Peso", WeightRecord::class),
        TipoSaude("gordura", "Gordura corporal", BodyFatRecord::class),
        TipoSaude("metabolismo", "Metabolismo basal", BasalMetabolicRateRecord::class),
        TipoSaude("glicemia", "Glicemia", BloodGlucoseRecord::class),
        TipoSaude("altura", "Altura", HeightRecord::class),
        TipoSaude("sono", "Sono", SleepSessionRecord::class),
        TipoSaude("exercicio", "Exercício", ExerciseSessionRecord::class),
    )

    val permissoesLeitura: Set<String> = todos.map { it.permissao }.toSet()

    /** Leitura em segundo plano e de dados anteriores aos 30 dias da autorização. */
    val permissoesExtras: Set<String> = setOf(
        HealthPermission.PERMISSION_READ_HEALTH_DATA_IN_BACKGROUND,
        HealthPermission.PERMISSION_READ_HEALTH_DATA_HISTORY,
    )

    val todasPermissoes: Set<String> = permissoesLeitura + permissoesExtras

    fun porClasse(classe: KClass<out Record>): TipoSaude? = todos.firstOrNull { it.classe == classe }
}
