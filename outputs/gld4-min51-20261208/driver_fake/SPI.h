#pragma once
#include <cstdint>
constexpr int MSBFIRST=1, SPI_MODE1=1;
struct SPISettings { SPISettings(int,int,int){} };
class SPIClass {
public:
    uint8_t regs[16]{};
    bool corruptAdconRead=false;
    int step=0; uint8_t command=0;
    void begin(int,int,int){}
    void beginTransaction(SPISettings){step=0; command=0;}
    void endTransaction(){}
    uint8_t transfer(uint8_t v){
        if(step++==0){command=v; return 0;}
        if((command&0xF0)==0x50 && step==3){regs[command&15]=v;return 0;}
        if((command&0xF0)==0x10 && step==3)
            return corruptAdconRead && (command&15)==2 ? 0 : regs[command&15];
        return 0;
    }
};
