#include <stdint.h>
#include "qnx_flow_agent.h"

static volatile uint32_t g_smoke_sink = 0;

static void __attribute__((noinline)) smoke_work_once(void) {
    volatile uint32_t acc = 0x12345678u;
    for (int i = 0; i < 10000; i++) {
        acc = (acc * 1664525u) + (uint32_t)i + 1013904223u;
    }
    g_smoke_sink = acc;
}

static void smoke_work_twice(void) {
    smoke_work_once();
    smoke_work_once();
}

int main(void) {
    qnx_flow_suite_t s;
    qnx_flow_init(&s);
    QNX_AB_CASE(&s, ctl_same, smoke_work_once, smoke_work_once, 30);
    QNX_AB_CASE(&s, reg_double, smoke_work_once, smoke_work_twice, 30);
    return qnx_flow_run(&s);
}
