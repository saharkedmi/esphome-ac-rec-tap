import esphome.codegen as cg
from esphome.components import climate_ir

AUTO_LOAD = ["climate_ir"]

electra_ac_ns = cg.esphome_ns.namespace("electra_ac")
ElectraAcClimate = electra_ac_ns.class_("ElectraAcClimate", climate_ir.ClimateIR)

CONFIG_SCHEMA = climate_ir.climate_ir_with_receiver_schema(ElectraAcClimate)


async def to_code(config):
    await climate_ir.new_climate_ir(config)
