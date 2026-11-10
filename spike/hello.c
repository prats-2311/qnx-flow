#include <stdio.h>
#include <sys/neutrino.h>
#include <inttypes.h>

int main(void) {
    uint64_t cycles = ClockCycles();
    printf("=======================================\n");
    printf(" Hello from QNX Neutrino RTOS 8.0!\n");
    printf(" Real-time ClockCycles: %" PRIu64 "\n", cycles);
    printf(" Running on microkernel architecture.\n");
    printf("=======================================\n");
    return 0;
}
