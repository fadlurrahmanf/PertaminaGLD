#pragma once
#include <cstdint>
namespace pgl { namespace gld { namespace board {
constexpr int SENSOR_COUNT=8;
constexpr uint8_t SENSOR_TO_ADS_CH[8]={0,1,2,3,4,5,6,7};
constexpr int PIN_ADS1256_DRDY=1, PIN_ADS1256_CS=2, PIN_LORA_CS=3;
constexpr int PIN_ADS1256_PDOWN=-1, PIN_ADS1256_RESET=-1;
constexpr int PIN_SPI_SCK=4, PIN_SPI_MISO=5, PIN_SPI_MOSI=6;
}}}
