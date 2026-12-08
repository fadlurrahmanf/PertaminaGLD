#include <cassert>
#include <cstdio>
#define private public
#include "GldAds1256Reader.h"
#undef private
uint32_t fakeMs=0;
bool fakeDrdyTimeout=false;
int main(){
    using namespace pgl::gld;
    SPIClass spi; GldAds1256Reader ads;
    ads.spi_=&spi; ads.initialized_=true; ads.activePgaIndex_=2; ads.pgaIndex_[0]=2;
    auto r=ads.readChannelFixedGain64(0);
    assert(r.status==GldAds1256Status::Ok && r.gain==64);
    assert((spi.regs[2]&7)==6 && ads.pgaIndex_[0]==0);
    spi.corruptAdconRead=true;
    r=ads.readChannelFixedGain64(0);
    assert(r.status==GldAds1256Status::GainMismatch && ads.activePgaIndex_==0xFF);
    spi.corruptAdconRead=false; fakeDrdyTimeout=true;
    r=ads.readChannelFixedGain64(0);
    assert(r.status==GldAds1256Status::DrdyTimeout);
    std::puts("PASS: fixed PGA64 write, ADCON readback mismatch, DRDY timeout");
}
