from sqlalchemy import (
    Column, Date, DateTime, Float, ForeignKey, ForeignKeyConstraint, Index, Integer, MetaData,
    String, Table, Text,
)
from sqlalchemy.dialects.postgresql import JSONB

metadata = MetaData()
timestamp = DateTime(timezone=True)


def key(name, kind=String, *args):
    return Column(name, kind, *args, primary_key=True)


def required(name, kind, *args):
    return Column(name, kind, *args, nullable=False)


species = Table("species", metadata, key("name"))
farms = Table("farms", metadata, key("id"), required("species", String, ForeignKey("species.name")),
              required("identity", JSONB))
stations = Table("monitoring_stations", metadata, key("catalog"), key("code"),
                 required("identity", JSONB))
source_status = Table("marine_source_status", metadata, key("source"),
                      required("collected_at", timestamp), required("status", JSONB))
observations = Table(
    "marine_observations", metadata, key("source"), key("catalog"), key("station_code"),
    key("metric"), key("observed_at", timestamp), key("depth_key"), key("kind"),
    required("collected_at", timestamp), required("value", Float), required("unit", Text),
    required("precision", String), Column("depth_m", Float),
    ForeignKeyConstraint(["catalog", "station_code"], ["monitoring_stations.catalog", "monitoring_stations.code"]),
    Index("ix_marine_station_time", "catalog", "station_code", "observed_at"),
)
redtide = Table("redtide_records", metadata, key("source"), key("code"), key("report_date", Date),
                required("collected_at", timestamp), required("notice", JSONB))
thresholds = Table("species_thresholds", metadata, key("id"),
                   required("species", String, ForeignKey("species.name")), required("rule", JSONB))
risks = Table("risk_assessments", metadata, key("farm_id", String, ForeignKey("farms.id")),
              key("species", String, ForeignKey("species.name")), key("fingerprint"),
              required("analyzed_at", timestamp), required("result", JSONB),
              Index("ix_risk_farm_time", "farm_id", "analyzed_at"))
history = Table("temperature_history", metadata, key("source"), key("catalog"), key("station_code"),
                key("day", Date), required("observed_at", timestamp), required("collected_at", timestamp),
                required("temperature_c", Float), required("sample_count", Integer),
                ForeignKeyConstraint(["catalog", "station_code"], ["monitoring_stations.catalog", "monitoring_stations.code"]),
                Index("ix_temperature_catalog_station_day", "catalog", "station_code", "day"))
runs = Table("model_runs", metadata, key("id"), required("catalog", String),
             required("station_code", String), required("generated_at", timestamp),
             required("data_start", Date), required("data_end", Date), Column("model", String),
             required("evaluation", JSONB),
             ForeignKeyConstraint(["catalog", "station_code"], ["monitoring_stations.catalog", "monitoring_stations.code"]),
             Index("ix_model_station_time", "catalog", "station_code", "generated_at"))
forecasts = Table("temperature_forecasts", metadata, key("run_id", String, ForeignKey("model_runs.id")),
                  key("day", Date), required("temperature_c", Float), required("prediction", JSONB))
metrics = Table("model_metrics", metadata, key("run_id", String, ForeignKey("model_runs.id")),
                key("model"), key("horizon", Integer), required("mae", Float),
                required("rmse", Float), required("samples", Integer))
alerts = Table("alerts", metadata, key("id"), required("farm_id", String, ForeignKey("farms.id")),
               required("happened_at", timestamp), required("alert", JSONB),
               Index("ix_alert_farm_time", "farm_id", "happened_at"))
knowledge = Table("knowledge_documents", metadata, key("id"), required("document", JSONB))

