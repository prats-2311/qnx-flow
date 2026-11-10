#ifndef QNX_TEST_H
#define QNX_TEST_H

#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <inttypes.h>
#include <sys/neutrino.h>
#include <sys/syspage.h>

#ifdef __cplusplus
extern "C" {
#endif

typedef struct {
    const char *name;
    int passed;
    uint64_t elapsed_cycles;
    double elapsed_us;
    const char *failure_msg;
} qnx_test_result_t;

typedef struct {
    int total;
    int passed;
    int failed;
    uint64_t cps; /* Cycles per second */
} qnx_test_suite_t;

static inline uint64_t qnx_test_get_cps(void) {
    /* Query QNX syspage for high-resolution timer frequency */
    return SYSPAGE_ENTRY(qtime)->cycles_per_sec;
}

static inline void qnx_test_init_suite(qnx_test_suite_t *suite) {
    suite->total = 0;
    suite->passed = 0;
    suite->failed = 0;
    suite->cps = qnx_test_get_cps();
}

static inline void qnx_test_begin_report(void) {
    printf("\n[QNX-FLOW-REPORT-START]\n");
}

static inline void qnx_test_end_report(const qnx_test_suite_t *suite) {
    printf("[QNX-FLOW-SUMMARY] total=%d passed=%d failed=%d\n",
           suite->total, suite->passed, suite->failed);
    printf("[QNX-FLOW-REPORT-END]\n");
}

#define QNX_RUN_TEST(suite, test_func, max_allowed_us) do { \
    (suite)->total++; \
    const char *_test_name = #test_func; \
    const char *_err = NULL; \
    uint64_t _start = ClockCycles(); \
    _err = test_func(); \
    uint64_t _end = ClockCycles(); \
    uint64_t _cycles = (_end >= _start) ? (_end - _start) : 0; \
    double _us = ((double)_cycles / (double)(suite)->cps) * 1000000.0; \
    int _ok = (_err == NULL); \
    if (_ok && (max_allowed_us) > 0.0 && _us > (max_allowed_us)) { \
        _ok = 0; \
        _err = "Latency budget exceeded"; \
    } \
    if (_ok) { \
        (suite)->passed++; \
        printf("[QNX-FLOW-TEST] name=\"%s\" status=PASS cycles=%" PRIu64 " us=%.2f\n", \
               _test_name, _cycles, _us); \
    } else { \
        (suite)->failed++; \
        printf("[QNX-FLOW-TEST] name=\"%s\" status=FAIL cycles=%" PRIu64 " us=%.2f reason=\"%s\"\n", \
               _test_name, _cycles, _us, _err ? _err : "Assertion failed"); \
    } \
} while(0)

#define QNX_BENCHMARK(suite, bench_func, iterations, max_mean_us) do { \
    (suite)->total++; \
    const char *_bench_name = #bench_func; \
    const char *_err = NULL; \
    uint64_t _total_cycles = 0; \
    for (int _i = 0; _i < (iterations); _i++) { \
        uint64_t _s = ClockCycles(); \
        _err = bench_func(); \
        uint64_t _e = ClockCycles(); \
        if (_err != NULL) break; \
        _total_cycles += (_e >= _s) ? (_e - _s) : 0; \
    } \
    uint64_t _avg_cycles = _total_cycles / (iterations); \
    double _avg_us = ((double)_avg_cycles / (double)(suite)->cps) * 1000000.0; \
    int _ok = (_err == NULL); \
    if (_ok && (max_mean_us) > 0.0 && _avg_us > (max_mean_us)) { \
        _ok = 0; \
        _err = "Mean benchmark latency budget exceeded"; \
    } \
    if (_ok) { \
        (suite)->passed++; \
        printf("[QNX-FLOW-TEST] name=\"%s_avg%d\" status=PASS cycles=%" PRIu64 " us=%.2f\n", \
               _bench_name, (iterations), _avg_cycles, _avg_us); \
    } else { \
        (suite)->failed++; \
        printf("[QNX-FLOW-TEST] name=\"%s_avg%d\" status=FAIL cycles=%" PRIu64 " us=%.2f reason=\"%s\"\n", \
               _bench_name, (iterations), _avg_cycles, _avg_us, _err ? _err : "Assertion failed"); \
    } \
} while(0)

#define QNX_ASSERT(cond, msg) do { \
    if (!(cond)) { \
        return (msg); \
    } \
} while(0)

#ifdef __cplusplus
}
#endif

#endif /* QNX_TEST_H */
