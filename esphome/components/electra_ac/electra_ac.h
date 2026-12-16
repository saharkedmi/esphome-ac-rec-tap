#pragma once

#include "esphome/components/climate_ir/climate_ir.h"

namespace esphome::electra_ac {

// Electra / YKR-style 104-bit AC protocol, as seen on the REC line of a Changzhou OEM
// indoor unit (display PCB SX-FA1-D-V3). Timings are the demodulated ones measured on REC.
const float ELECTRA_TEMP_MIN = 16.0f;
const float ELECTRA_TEMP_MAX = 30.0f;

class ElectraAcClimate : public climate_ir::ClimateIR {
 public:
  ElectraAcClimate()
      : climate_ir::ClimateIR(ELECTRA_TEMP_MIN, ELECTRA_TEMP_MAX, 0.5f, true, true,
                              {climate::CLIMATE_FAN_AUTO, climate::CLIMATE_FAN_LOW, climate::CLIMATE_FAN_MEDIUM,
                               climate::CLIMATE_FAN_HIGH}) {}

 protected:
  void transmit_state() override;
  bool on_receive(remote_base::RemoteReceiveData data) override;

  // Last state sent or received, used to fill the "key pressed" byte like the real remote does.
  climate::ClimateMode last_mode_{climate::CLIMATE_MODE_OFF};
  // Last mode other than off: an "off" frame still carries the mode, and "on" goes back to it.
  climate::ClimateMode last_active_mode_{climate::CLIMATE_MODE_HEAT};
  float last_temp_{0};
  optional<climate::ClimateFanMode> last_fan_{};
};

}  // namespace esphome::electra_ac
