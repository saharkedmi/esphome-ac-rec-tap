#include "electra_ac.h"
#include "esphome/core/helpers.h"
#include "esphome/core/log.h"

#include <cmath>

namespace esphome::electra_ac {

static const char *const TAG = "electra_ac.climate";

// Frame: 13 bytes, LSB first, byte 12 = sum(bytes 0..11).
//  [0]  0xC3 constant
//  [1]  bits 7..3 = temperature - 8 (whole degrees), bits 2..0 = vertical swing (not used yet)
//  [3]  bit 7 = +0.5 degree
//  [4]  bits 7..5 = fan
//  [6]  bits 7..5 = mode
//  [9]  0x20 = power on, 0x10 = set together with power while heating
//  [11] key the user pressed (00 temp up, 01 temp down, 04 fan, 05 power, 06 mode)
static const uint8_t STATE_LENGTH = 13;

static const uint8_t MODE_AUTO = 0b000;  // Electra protocol value, not verified on this unit
static const uint8_t MODE_COOL = 0b001;  // verified
static const uint8_t MODE_DRY = 0b010;   // Electra protocol value, not verified on this unit
static const uint8_t MODE_HEAT = 0b100;  // verified
static const uint8_t MODE_FAN = 0b110;   // Electra protocol value, not verified on this unit

static const uint8_t FAN_HIGH = 0b001;
static const uint8_t FAN_MED = 0b010;
static const uint8_t FAN_LOW = 0b011;
static const uint8_t FAN_AUTO = 0b101;

static const uint8_t POWER_ON = 0x20;
static const uint8_t HEAT_FLAG = 0x10;
static const uint8_t HALF_DEGREE = 0x80;

static const uint8_t KEY_TEMP_UP = 0x00;
static const uint8_t KEY_TEMP_DOWN = 0x01;
static const uint8_t KEY_FAN = 0x04;
static const uint8_t KEY_POWER = 0x05;
static const uint8_t KEY_MODE = 0x06;

static const uint32_t HEADER_MARK = 9100;
static const uint32_t HEADER_SPACE = 4600;
static const uint32_t BIT_MARK = 530;
static const uint32_t ONE_SPACE = 1760;
static const uint32_t ZERO_SPACE = 650;
static const uint32_t GAP = 30000;

static uint8_t mode_to_bits(climate::ClimateMode m) {
  switch (m) {
    case climate::CLIMATE_MODE_COOL:
      return MODE_COOL;
    case climate::CLIMATE_MODE_DRY:
      return MODE_DRY;
    case climate::CLIMATE_MODE_FAN_ONLY:
      return MODE_FAN;
    case climate::CLIMATE_MODE_HEAT_COOL:
      return MODE_AUTO;
    case climate::CLIMATE_MODE_HEAT:
    default:
      return MODE_HEAT;
  }
}

static climate::ClimateMode bits_to_mode(uint8_t b) {
  switch (b) {
    case MODE_COOL:
      return climate::CLIMATE_MODE_COOL;
    case MODE_DRY:
      return climate::CLIMATE_MODE_DRY;
    case MODE_FAN:
      return climate::CLIMATE_MODE_FAN_ONLY;
    case MODE_AUTO:
      return climate::CLIMATE_MODE_HEAT_COOL;
    case MODE_HEAT:
    default:
      return climate::CLIMATE_MODE_HEAT;
  }
}

void ElectraAcClimate::transmit_state() {
  uint8_t s[STATE_LENGTH] = {0};
  s[0] = 0xC3;

  const bool on = this->mode != climate::CLIMATE_MODE_OFF;
  const climate::ClimateMode m = on ? this->mode : this->last_active_mode_;
  s[6] = mode_to_bits(m) << 5;

  float t = this->target_temperature;
  if (std::isnan(t))
    t = 23.0f;
  t = clamp(t, ELECTRA_TEMP_MIN, ELECTRA_TEMP_MAX);
  const uint8_t halves = (uint8_t) lroundf(t * 2.0f);
  s[1] = (uint8_t) (((halves / 2) - 8) << 3);
  if (halves & 1)
    s[3] |= HALF_DEGREE;

  uint8_t fan_bits;
  switch (this->fan_mode.value_or(climate::CLIMATE_FAN_AUTO)) {
    case climate::CLIMATE_FAN_HIGH:
      fan_bits = FAN_HIGH;
      break;
    case climate::CLIMATE_FAN_MEDIUM:
      fan_bits = FAN_MED;
      break;
    case climate::CLIMATE_FAN_LOW:
      fan_bits = FAN_LOW;
      break;
    case climate::CLIMATE_FAN_AUTO:
    default:
      fan_bits = FAN_AUTO;
      break;
  }
  s[4] = fan_bits << 5;

  if (on) {
    s[9] = POWER_ON;
    if (m == climate::CLIMATE_MODE_HEAT)
      s[9] |= HEAT_FLAG;
  }

  // Which key the real remote would have reported for this change.
  const bool was_on = this->last_mode_ != climate::CLIMATE_MODE_OFF;
  if (on != was_on) {
    s[11] = KEY_POWER;
  } else if (on && this->mode != this->last_mode_) {
    s[11] = KEY_MODE;
  } else if (this->fan_mode != this->last_fan_) {
    s[11] = KEY_FAN;
  } else if (t < this->last_temp_) {
    s[11] = KEY_TEMP_DOWN;
  } else {
    s[11] = KEY_TEMP_UP;
  }

  for (uint8_t i = 0; i < STATE_LENGTH - 1; i++)
    s[STATE_LENGTH - 1] += s[i];

  ESP_LOGD(TAG, "Sending: %02X %02X %02X %02X %02X %02X %02X %02X %02X %02X %02X %02X %02X", s[0], s[1], s[2], s[3],
           s[4], s[5], s[6], s[7], s[8], s[9], s[10], s[11], s[12]);

  auto transmit = this->transmitter_->transmit();
  auto *data = transmit.get_data();
  data->set_carrier_frequency(0);  // injected after the IR receiver: plain baseband pulses
  data->mark(HEADER_MARK);
  data->space(HEADER_SPACE);
  for (uint8_t byte : s) {
    for (uint8_t j = 0; j < 8; j++) {
      data->mark(BIT_MARK);
      data->space(((byte >> j) & 1) ? ONE_SPACE : ZERO_SPACE);
    }
  }
  data->mark(BIT_MARK);
  data->space(GAP);
  transmit.perform();

  this->last_mode_ = this->mode;
  if (on)
    this->last_active_mode_ = this->mode;
  this->last_temp_ = t;
  this->last_fan_ = this->fan_mode;
}

bool ElectraAcClimate::on_receive(remote_base::RemoteReceiveData data) {
  if (!data.expect_item(HEADER_MARK, HEADER_SPACE))
    return false;

  uint8_t s[STATE_LENGTH] = {0};
  for (uint8_t i = 0; i < STATE_LENGTH; i++) {
    for (uint8_t j = 0; j < 8; j++) {
      if (data.expect_item(BIT_MARK, ONE_SPACE)) {
        s[i] |= 1 << j;
      } else if (!data.expect_item(BIT_MARK, ZERO_SPACE)) {
        ESP_LOGV(TAG, "Byte %u bit %u fail", i, j);
        return false;
      }
    }
  }
  if (!data.expect_mark(BIT_MARK))
    return false;

  uint8_t sum = 0;
  for (uint8_t i = 0; i < STATE_LENGTH - 1; i++)
    sum += s[i];
  if (s[0] != 0xC3 || sum != s[STATE_LENGTH - 1]) {
    ESP_LOGV(TAG, "Bad first byte or checksum");
    return false;
  }

  ESP_LOGD(TAG, "Received: %02X %02X %02X %02X %02X %02X %02X %02X %02X %02X %02X %02X %02X", s[0], s[1], s[2], s[3],
           s[4], s[5], s[6], s[7], s[8], s[9], s[10], s[11], s[12]);

  const climate::ClimateMode m = bits_to_mode(s[6] >> 5);
  this->mode = (s[9] & POWER_ON) ? m : climate::CLIMATE_MODE_OFF;
  this->target_temperature = (float) ((s[1] >> 3) + 8) + ((s[3] & HALF_DEGREE) ? 0.5f : 0.0f);

  switch (s[4] >> 5) {
    case FAN_HIGH:
      this->fan_mode = climate::CLIMATE_FAN_HIGH;
      break;
    case FAN_MED:
      this->fan_mode = climate::CLIMATE_FAN_MEDIUM;
      break;
    case FAN_LOW:
      this->fan_mode = climate::CLIMATE_FAN_LOW;
      break;
    default:
      this->fan_mode = climate::CLIMATE_FAN_AUTO;
      break;
  }

  this->last_mode_ = this->mode;
  this->last_active_mode_ = m;
  this->last_temp_ = this->target_temperature;
  this->last_fan_ = this->fan_mode;

  this->publish_state();
  return true;
}

}  // namespace esphome::electra_ac
