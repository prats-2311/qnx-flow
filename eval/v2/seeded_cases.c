/*
 * eval/v2/seeded_cases.c - Pre-registered 18-case v2 sensitivity & tail suite
 *
 * Each QNX_AB_CASE entry matches one label in eval/v2/labels.jsonl and runs
 * 200 interleaved pairs (plus 1 unrecorded warm-up pair, < QNX_FLOW_MAX_SAMPLES=256).
 * CPU cases scale the shared ~60k-cycle cpu_work baseline; memory cases scale
 * the byte count of the 16 KiB memcpy workload; each tail case uses its own counter.
 */

#include <stdint.h>
#include <stdlib.h>
#include <string.h>
#include "qnx_flow_agent.h"

#define V2_PAIRS        200
#define BASE_CPU_ITERS  20000
#define MEM_BASE_BYTES  16384u
#define MEM_108_BYTES   17696u
#define MEM_115_BYTES   18848u
#define MEM_125_BYTES   20480u
#define MEM_BUF_WORDS   4096u  /* 32 KiB backing buffer */

static volatile uint32_t g_sink = 0;
static volatile uint64_t g_sink64 = 0;

static uint64_t g_mem_src[MEM_BUF_WORDS];
static uint64_t g_mem_dst[MEM_BUF_WORDS];

/* --- Shared ~60k-cycle CPU workload --- */
static void __attribute__((noinline)) cpu_work(int iters) {
    volatile uint32_t acc = 0x13572468u;
    for (int i = 0; i < iters; i++) {
        acc = (acc * 1664525u) + (uint32_t)i + 1013904223u;
    }
    g_sink = acc;
}

static void cpu_base(void) { cpu_work(BASE_CPU_ITERS); }
static void cpu_085(void)  { cpu_work((BASE_CPU_ITERS * 17) / 20); }
static void cpu_105(void)  { cpu_work((BASE_CPU_ITERS * 21) / 20); }
static void cpu_108(void)  { cpu_work((BASE_CPU_ITERS * 27) / 25); }
static void cpu_112(void)  { cpu_work((BASE_CPU_ITERS * 28) / 25); }
static void cpu_115(void)  { cpu_work((BASE_CPU_ITERS * 23) / 20); }
static void cpu_120(void)  { cpu_work((BASE_CPU_ITERS * 6) / 5); }
static void cpu_125(void)  { cpu_work((BASE_CPU_ITERS * 5) / 4); }

/* --- Shared 16 KiB memcpy workload --- */
static void __attribute__((noinline)) mem_work(size_t bytes) {
    memcpy(g_mem_dst, g_mem_src, bytes);
    __asm__ volatile("" :: "r"(g_mem_dst), "r"(bytes) : "memory");
    size_t nwords = bytes / sizeof(uint64_t);
    uint64_t acc = 0;
    for (size_t i = 0; i < nwords; i++) {
        acc += g_mem_dst[i];
    }
    g_sink64 = acc;
}

static void mem_base(void) { mem_work(MEM_BASE_BYTES); }
static void mem_108(void)  { mem_work(MEM_108_BYTES); }
static void mem_115(void)  { mem_work(MEM_115_BYTES); }
static void mem_125(void)  { mem_work(MEM_125_BYTES); }

/* --- Tail spike cases (separate counter per case and per arm) --- */
static int g_tail_10pct_calls = 0;
static int g_tail_20pct_calls = 0;
static int g_tail_2pct_calls = 0;
static int g_ctl_tail_a_calls = 0;
static int g_ctl_tail_b_calls = 0;

static void tail_10pct_3x(void) {
    g_tail_10pct_calls++;
    if ((g_tail_10pct_calls % 10) == 0) {
        cpu_work(BASE_CPU_ITERS * 3);
    } else {
        cpu_work(BASE_CPU_ITERS);
    }
}

static void tail_20pct_2x(void) {
    g_tail_20pct_calls++;
    if ((g_tail_20pct_calls % 5) == 0) {
        cpu_work(BASE_CPU_ITERS * 2);
    } else {
        cpu_work(BASE_CPU_ITERS);
    }
}

static void tail_2pct_3x(void) {
    g_tail_2pct_calls++;
    if ((g_tail_2pct_calls % 50) == 0) {
        cpu_work(BASE_CPU_ITERS * 3);
    } else {
        cpu_work(BASE_CPU_ITERS);
    }
}

static void ctl_tail_a(void) {
    g_ctl_tail_a_calls++;
    if ((g_ctl_tail_a_calls % 10) == 0) {
        cpu_work(BASE_CPU_ITERS * 3);
    } else {
        cpu_work(BASE_CPU_ITERS);
    }
}

static void ctl_tail_b(void) {
    g_ctl_tail_b_calls++;
    if ((g_ctl_tail_b_calls % 10) == 0) {
        cpu_work(BASE_CPU_ITERS * 3);
    } else {
        cpu_work(BASE_CPU_ITERS);
    }
}

/* --- High-variance identical workload (same input sequence for A and B) --- */
static uint32_t g_noisy_calls = 0;

static void noisy_same_seq(void) {
    uint32_t pair_idx = g_noisy_calls >> 1;
    g_noisy_calls++;
    uint32_t h = (pair_idx + 1u) * 2654435761u;
    int iters = 5000 + (int)(h % 45000u);
    cpu_work(iters);
}

/* --- Code layout A/A (two textually identical functions at distinct addresses) --- */
static void __attribute__((noinline)) layout_fn_a(void) {
    volatile uint32_t acc = 0x13572468u;
    for (int i = 0; i < BASE_CPU_ITERS; i++) {
        acc = (acc * 1664525u) + (uint32_t)i + 1013904223u;
    }
    g_sink = acc;
}

static void __attribute__((noinline)) layout_fn_b(void) {
    volatile uint32_t acc = 0x13572468u;
    for (int i = 0; i < BASE_CPU_ITERS; i++) {
        acc = (acc * 1664525u) + (uint32_t)i + 1013904223u;
    }
    g_sink = acc;
}

int main(void) {
    for (size_t i = 0; i < MEM_BUF_WORDS; i++) {
        g_mem_src[i] = (uint64_t)(i + 1u) * 0x9e3779b97f4a7c15ULL;
    }

    qnx_flow_suite_t s;
    qnx_flow_init(&s);

    QNX_AB_CASE(&s, v2_cpu_12pct,           cpu_base,       cpu_112,        V2_PAIRS);
    QNX_AB_CASE(&s, v2_cpu_15pct,           cpu_base,       cpu_115,        V2_PAIRS);
    QNX_AB_CASE(&s, v2_cpu_20pct,           cpu_base,       cpu_120,        V2_PAIRS);
    QNX_AB_CASE(&s, v2_cpu_25pct,           cpu_base,       cpu_125,        V2_PAIRS);
    QNX_AB_CASE(&s, v2_mem_15pct,           mem_base,       mem_115,        V2_PAIRS);
    QNX_AB_CASE(&s, v2_mem_25pct,           mem_base,       mem_125,        V2_PAIRS);
    QNX_AB_CASE(&s, v2_tail_10pct_3x,       cpu_base,       tail_10pct_3x,  V2_PAIRS);
    QNX_AB_CASE(&s, v2_tail_20pct_2x,       cpu_base,       tail_20pct_2x,  V2_PAIRS);
    QNX_AB_CASE(&s, v2_tail_2pct_3x,        cpu_base,       tail_2pct_3x,   V2_PAIRS);
    QNX_AB_CASE(&s, v2_cpu_5pct,            cpu_base,       cpu_105,        V2_PAIRS);
    QNX_AB_CASE(&s, v2_cpu_8pct,            cpu_base,       cpu_108,        V2_PAIRS);
    QNX_AB_CASE(&s, v2_mem_8pct,            mem_base,       mem_108,        V2_PAIRS);
    QNX_AB_CASE(&s, v2_ctl_identical_cpu,   cpu_base,       cpu_base,       V2_PAIRS);
    QNX_AB_CASE(&s, v2_ctl_identical_mem,   mem_base,       mem_base,       V2_PAIRS);
    QNX_AB_CASE(&s, v2_ctl_identical_noisy, noisy_same_seq, noisy_same_seq, V2_PAIRS);
    QNX_AB_CASE(&s, v2_ctl_code_layout,     layout_fn_a,    layout_fn_b,    V2_PAIRS);
    QNX_AB_CASE(&s, v2_ctl_tail_both,       ctl_tail_a,     ctl_tail_b,     V2_PAIRS);
    QNX_AB_CASE(&s, v2_faster_cpu_15pct,    cpu_base,       cpu_085,        V2_PAIRS);

    return qnx_flow_run(&s);
}
