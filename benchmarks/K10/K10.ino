// Generate pyana_sample.h with python benchmark_pyana.py --export-k10.
// This same file can also be compiled as C++ on the workstation.
#include "benchmark.h"

#ifdef ARDUINO
void setup() {
    Serial.begin(115200);
    delay(2000);
    pyana::run("internal SRAM", 512u * 1024, MALLOC_CAP_INTERNAL | MALLOC_CAP_8BIT);
    pyana::run("flash index + SRAM", 512u * 1024, MALLOC_CAP_INTERNAL | MALLOC_CAP_8BIT, true);
    pyana::run("PSRAM with 1 MiB cap", 1024u * 1024, MALLOC_CAP_SPIRAM | MALLOC_CAP_8BIT);
    pyana::run("PSRAM with 8 MiB cap", 8192u * 1024, MALLOC_CAP_SPIRAM | MALLOC_CAP_8BIT);
}

void loop() { delay(1000); }
#else
int main() {
    const bool copied = pyana::run("host CPU, copied index", 1024u * 1024, 0);
    const bool direct = pyana::run("host CPU, direct index", 512u * 1024, 0, true);
    return copied && direct ? 0 : 1;
}
#endif
