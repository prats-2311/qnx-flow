#include <stdio.h>
#include <unistd.h>
#include "qnx_test.h"

/* Fast deterministic mathematical calculation */
static const char *test_pid_lookup(void) {
    pid_t p = getpid();
    QNX_ASSERT(p > 0, "Process ID must be greater than 0");
    return NULL; /* NULL indicates pass */
}

/* Real-time memory allocation & zeroing */
static const char *test_realtime_buffer(void) {
    char *buf = (char *)malloc(1024);
    QNX_ASSERT(buf != NULL, "Memory allocation failed");
    memset(buf, 0xAA, 1024);
    QNX_ASSERT(buf[512] == (char)0xAA, "Buffer content mismatch");
    free(buf);
    return NULL;
}

/* Artificial workload with timing check */
static const char *test_fast_compute(void) {
    volatile int sum = 0;
    for (int i = 0; i < 5000; i++) {
        sum += i;
    }
    QNX_ASSERT(sum > 0, "Computation failed");
    return NULL;
}

int main(void) {
    qnx_test_suite_t suite;
    qnx_test_init_suite(&suite);

    qnx_test_begin_report();

    /* Test 1: PID check with 200us deadline */
    QNX_RUN_TEST(&suite, test_pid_lookup, 200.0);

    /* Test 2: Buffer allocation with 500us deadline */
    QNX_RUN_TEST(&suite, test_realtime_buffer, 500.0);

    /* Test 3: Compute with 1000us deadline */
    QNX_RUN_TEST(&suite, test_fast_compute, 1000.0);

    qnx_test_end_report(&suite);

    return (suite.failed == 0) ? 0 : 1;
}

