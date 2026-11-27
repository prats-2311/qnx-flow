/*
 * eval/seeded_cases.c - Pre-registered 22-case QNX same-boot A/B evaluation suite
 *
 * Each QNX_AB_CASE entry matches one label in eval/labels.jsonl.
 *
 * Priority-inversion synchronization sequence (CPU 0 pinned: H=60, M=30, L=10):
 *   1. H sets g_pi_mode and g_pi_spin_active=1, posts g_l_go, and waits on g_l_acquired.
 *   2. L (prio 10) wakes, acquires the target lock (default mutex / sem_t / PTHREAD_PRIO_NONE
 *      mutex), and posts g_l_acquired. Because H (prio 60) > L (prio 10), H preempts L
 *      immediately while L holds the lock.
 *   3. H posts g_m_go (making M at prio 30 ready behind H) and calls lock().
 *      - With default PTHREAD_PRIO_INHERIT mutex: QNX boosts L to prio 60 (> M=30),
 *        so L runs its short critical section and unlocks before M can run; H acquires
 *        the lock immediately, sets g_pi_spin_active=0, and waits for M and L to idle.
 *      - With sem_t or PTHREAD_PRIO_NONE mutex: L stays at prio 10 (< M=30), so M
 *        preempts L and executes its fixed spin before L can finish and unlock.
 */

#include <errno.h>
#include <pthread.h>
#include <sched.h>
#include <semaphore.h>
#include <signal.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/neutrino.h>
#include <sys/netmgr.h>
#include <unistd.h>
#include "qnx_flow_agent.h"

#define EVAL_PAIRS           40
#define BASE_CPU_ITERS       20000
#define ALLOC_ITEMS          64
#define ALLOC_BYTES          256
#define KERNEL_ITEMS         64
#define IPC_BATCHES          4
#define IPC_BATCH_ITERS      1000
#define LOG_ITEMS            32
#define MEM_WORDS_64         2048  /* 2048 * 8 = 16384 bytes (16 KiB) */
#define MUTEX_ITERS          64
#define PI_SHORT_CS_ITERS    1000
#define PI_MEDIUM_SPIN_ITERS 60000

static volatile uint32_t g_sink = 0;
static volatile uint64_t g_sink64 = 0;
static void * volatile g_ptr_sink = NULL;

static uint64_t g_mem_src[MEM_WORDS_64];
static uint64_t g_mem_dst[MEM_WORDS_64];

static pthread_mutex_t g_uncontended_mtx = PTHREAD_MUTEX_INITIALIZER;

/* --- Shared CPU workload helper --- */
static void __attribute__((noinline)) cpu_work(int iters) {
    volatile uint32_t acc = 0x13572468u;
    for (int i = 0; i < iters; i++) {
        acc = (acc * 1664525u) + (uint32_t)i + 1013904223u;
    }
    g_sink = acc;
}

/* --- 1, 2, 3, 20, 21: CPU scaling cases --- */
static void cpu_base(void) { cpu_work(BASE_CPU_ITERS); }
static void cpu_125(void)  { cpu_work((BASE_CPU_ITERS * 5) / 4); }
static void cpu_150(void)  { cpu_work((BASE_CPU_ITERS * 3) / 2); }
static void cpu_2x(void)   { cpu_work(BASE_CPU_ITERS); cpu_work(BASE_CPU_ITERS); }
static void cpu_105(void)  { cpu_work((BASE_CPU_ITERS * 21) / 20); }
static void cpu_050(void)  { cpu_work(BASE_CPU_ITERS / 2); }

/* --- 4 & 22: Allocation cases --- */
static void __attribute__((noinline)) work_reuse_stack_buf(void) {
    uint8_t buf[ALLOC_BYTES];
    uint32_t acc = 0;
    for (int i = 0; i < ALLOC_ITEMS; i++) {
        g_ptr_sink = buf;
        buf[0] = (uint8_t)i;
        buf[ALLOC_BYTES - 1] = (uint8_t)(i ^ 0x5Au);
        acc += (uint32_t)buf[0] + (uint32_t)buf[ALLOC_BYTES - 1];
        g_ptr_sink = NULL;
    }
    g_sink = acc;
}

static void __attribute__((noinline)) work_malloc_per_item(void) {
    uint32_t acc = 0;
    for (int i = 0; i < ALLOC_ITEMS; i++) {
        uint8_t *buf = (uint8_t *)malloc(ALLOC_BYTES);
        if (buf) {
            g_ptr_sink = buf;
            buf[0] = (uint8_t)i;
            buf[ALLOC_BYTES - 1] = (uint8_t)(i ^ 0x5Au);
            acc += (uint32_t)buf[0] + (uint32_t)buf[ALLOC_BYTES - 1];
            g_ptr_sink = NULL;
            free(buf);
        }
    }
    g_sink = acc;
}

/* --- 5: Kernel call per item (sched_yield) --- */
static void kernel_base(void) {
    volatile uint32_t acc = 1u;
    for (int i = 0; i < KERNEL_ITEMS; i++) {
        acc = (acc * 33u) ^ (uint32_t)i;
    }
    g_sink = acc;
}

static void kernel_with_yield(void) {
    volatile uint32_t acc = 1u;
    for (int i = 0; i < KERNEL_ITEMS; i++) {
        acc = (acc * 33u) ^ (uint32_t)i;
        sched_yield();
    }
    g_sink = acc;
}

/* --- 6 & 14: MsgSend IPC server & batch workloads --- */
typedef struct {
    uint32_t seq;
} eval_ipc_req_t;

typedef struct {
    uint32_t ack;
} eval_ipc_rep_t;

static int g_ipc_chid = -1;
static int g_ipc_coid = -1;
static volatile sig_atomic_t g_ipc_stop = 0;
static sem_t g_threads_ready;

static void *ipc_server_fn(void *arg) {
    (void)arg;
    ThreadCtl(_NTO_TCTL_RUNMASK, (void *)0x1);
    sem_post(&g_threads_ready);

    eval_ipc_req_t req;
    eval_ipc_rep_t rep;
    while (!g_ipc_stop) {
        int rcvid = MsgReceive(g_ipc_chid, &req, sizeof(req), NULL);
        if (rcvid == 0) {
            continue;
        }
        if (rcvid < 0) {
            break;
        }
        if (req.seq == 0xFFFFFFFFu) {
            rep.ack = req.seq;
            MsgReply(rcvid, 0, &rep, sizeof(rep));
            break;
        }
        rep.ack = req.seq + 1u;
        MsgReply(rcvid, 0, &rep, sizeof(rep));
    }
    return NULL;
}

static void ipc_without_msgsend(void) {
    for (int b = 0; b < IPC_BATCHES; b++) {
        cpu_work(IPC_BATCH_ITERS);
    }
}

static void ipc_with_msgsend(void) {
    eval_ipc_req_t req;
    eval_ipc_rep_t rep;
    for (int b = 0; b < IPC_BATCHES; b++) {
        cpu_work(IPC_BATCH_ITERS);
        req.seq = (uint32_t)b;
        MsgSend(g_ipc_coid, &req, sizeof(req), &rep, sizeof(rep));
        g_sink = rep.ack;
    }
}

/* --- 7 & 13: Memory copy (16 KiB) cases --- */
static void mem_direct(void) {
    uint64_t acc = 0;
    for (int i = 0; i < MEM_WORDS_64; i++) {
        acc += g_mem_src[i];
    }
    g_sink64 = acc;
}

static void mem_extra_copy(void) {
    memcpy(g_mem_dst, g_mem_src, sizeof(g_mem_dst));
    uint64_t acc = 0;
    for (int i = 0; i < MEM_WORDS_64; i++) {
        acc += g_mem_dst[i];
    }
    g_sink64 = acc;
}

/* --- 8: snprintf log formatting per item --- */
static void log_base(void) {
    volatile uint32_t acc = 7u;
    for (int i = 0; i < LOG_ITEMS; i++) {
        acc = (acc * 131u) + (uint32_t)i;
    }
    g_sink = acc;
}

static void log_snprintf(void) {
    char buf[64];
    volatile uint32_t acc = 7u;
    for (int i = 0; i < LOG_ITEMS; i++) {
        acc = (acc * 131u) + (uint32_t)i;
        snprintf(buf, sizeof(buf), "item=%d acc=%u", i, (unsigned)acc);
        g_sink = (uint32_t)(unsigned char)buf[0];
    }
    g_sink ^= acc;
}

/* --- 9, 10, 18: Priority-inversion cases (CPU 0 pinned) --- */
enum {
    PI_MODE_INHERIT = 0,
    PI_MODE_SEM = 1,
    PI_MODE_NONE = 2
};

static pthread_mutex_t g_pi_inherit_mtx;
static pthread_mutex_t g_pi_none_mtx;
static sem_t g_pi_sem;

static sem_t g_l_go;
static sem_t g_l_acquired;
static sem_t g_l_done;
static sem_t g_m_go;
static sem_t g_m_done;

static volatile int g_pi_mode = PI_MODE_INHERIT;
static volatile sig_atomic_t g_pi_spin_active = 0;
static volatile sig_atomic_t g_pi_stop = 0;

static void pi_short_cs(void) {
    volatile uint32_t x = 1u;
    for (int i = 0; i < PI_SHORT_CS_ITERS; i++) {
        x = (x * 1664525u) + (uint32_t)i;
    }
    g_sink = x;
}

static void pi_medium_spin(void) {
    volatile uint32_t x = 2u;
    for (int i = 0; i < PI_MEDIUM_SPIN_ITERS; i++) {
        x = (x * 1664525u) + (uint32_t)i;
    }
    g_sink = x;
}

static void *pi_low_thread(void *arg) {
    (void)arg;
    ThreadCtl(_NTO_TCTL_RUNMASK, (void *)0x1);
    sem_post(&g_threads_ready);

    while (1) {
        sem_wait(&g_l_go);
        if (g_pi_stop) {
            break;
        }
        int mode = g_pi_mode;
        if (mode == PI_MODE_INHERIT) {
            pthread_mutex_lock(&g_pi_inherit_mtx);
        } else if (mode == PI_MODE_NONE) {
            pthread_mutex_lock(&g_pi_none_mtx);
        } else {
            sem_wait(&g_pi_sem);
        }

        sem_post(&g_l_acquired);
        pi_short_cs();

        if (mode == PI_MODE_INHERIT) {
            pthread_mutex_unlock(&g_pi_inherit_mtx);
        } else if (mode == PI_MODE_NONE) {
            pthread_mutex_unlock(&g_pi_none_mtx);
        } else {
            sem_post(&g_pi_sem);
        }
        sem_post(&g_l_done);
    }
    return NULL;
}

static void *pi_medium_thread(void *arg) {
    (void)arg;
    ThreadCtl(_NTO_TCTL_RUNMASK, (void *)0x1);
    sem_post(&g_threads_ready);

    while (1) {
        sem_wait(&g_m_go);
        if (g_pi_stop) {
            break;
        }
        if (g_pi_spin_active) {
            pi_medium_spin();
        }
        sem_post(&g_m_done);
    }
    return NULL;
}

static void pi_run_case(int mode) {
    g_pi_mode = mode;
    g_pi_spin_active = 1;
    __asm__ volatile("" ::: "memory");

    sem_post(&g_l_go);
    sem_wait(&g_l_acquired);

    sem_post(&g_m_go);
    if (mode == PI_MODE_INHERIT) {
        pthread_mutex_lock(&g_pi_inherit_mtx);
        pthread_mutex_unlock(&g_pi_inherit_mtx);
    } else if (mode == PI_MODE_NONE) {
        pthread_mutex_lock(&g_pi_none_mtx);
        pthread_mutex_unlock(&g_pi_none_mtx);
    } else {
        sem_wait(&g_pi_sem);
        sem_post(&g_pi_sem);
    }

    g_pi_spin_active = 0;
    __asm__ volatile("" ::: "memory");
    sem_wait(&g_m_done);
    sem_wait(&g_l_done);
}

static void pi_inherit(void)   { pi_run_case(PI_MODE_INHERIT); }
static void pi_sem(void)       { pi_run_case(PI_MODE_SEM); }
static void pi_noinherit(void) { pi_run_case(PI_MODE_NONE); }

/* --- 11: Tail latency spike (every 10th call ~3x) --- */
static int g_tail_calls = 0;

static void tail_cand(void) {
    g_tail_calls++;
    if ((g_tail_calls % 10) == 0) {
        cpu_work(BASE_CPU_ITERS * 3);
    } else {
        cpu_work(BASE_CPU_ITERS);
    }
}

/* --- 15: Uncontended mutex A/A --- */
static void uncontended_mutex_work(void) {
    volatile uint32_t acc = 0;
    for (int i = 0; i < MUTEX_ITERS; i++) {
        pthread_mutex_lock(&g_uncontended_mtx);
        acc += (uint32_t)i;
        pthread_mutex_unlock(&g_uncontended_mtx);
    }
    g_sink = acc;
}

/* --- 16: High-variance identical workload (same sequence for A and B) --- */
static uint32_t g_noisy_calls = 0;

static void noisy_same_seq(void) {
    uint32_t pair_idx = g_noisy_calls >> 1;
    g_noisy_calls++;
    uint32_t h = (pair_idx + 1u) * 2654435761u;
    int iters = 5000 + (int)(h % 45000u);
    cpu_work(iters);
}

/* --- 17: Code layout A/A (two textually identical functions) --- */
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

/* --- 19: Equivalent refactor (for vs while) --- */
static void __attribute__((noinline)) refactor_for(void) {
    volatile uint32_t acc = 0x13572468u;
    for (int i = 0; i < BASE_CPU_ITERS; i++) {
        acc = (acc * 1664525u) + (uint32_t)i + 1013904223u;
    }
    g_sink = acc;
}

static void __attribute__((noinline)) refactor_while(void) {
    volatile uint32_t acc = 0x13572468u;
    int i = 0;
    while (i < BASE_CPU_ITERS) {
        acc = (acc * 1664525u) + (uint32_t)i + 1013904223u;
        i++;
    }
    g_sink = acc;
}

static int spawn_pinned_fifo(pthread_t *tid, void *(*fn)(void *), int prio) {
    pthread_attr_t attr;
    struct sched_param sp;
    memset(&sp, 0, sizeof(sp));
    sp.sched_priority = prio;
    pthread_attr_init(&attr);
    pthread_attr_setinheritsched(&attr, PTHREAD_EXPLICIT_SCHED);
    pthread_attr_setschedpolicy(&attr, SCHED_FIFO);
    pthread_attr_setschedparam(&attr, &sp);
    int rc = pthread_create(tid, &attr, fn, NULL);
    pthread_attr_destroy(&attr);
    return rc;
}

int main(void) {
    for (int i = 0; i < MEM_WORDS_64; i++) {
        g_mem_src[i] = (uint64_t)(i + 1) * 0x9e3779b97f4a7c15ULL;
    }

    pthread_mutex_init(&g_pi_inherit_mtx, NULL);
    pthread_mutexattr_t none_attr;
    pthread_mutexattr_init(&none_attr);
    int proto_rc = pthread_mutexattr_setprotocol(&none_attr, PTHREAD_PRIO_NONE);
    if (proto_rc != 0) {
        fprintf(stderr, "PTHREAD_PRIO_NONE unsupported on QNX 8.0: rc=%d\n", proto_rc);
        pthread_mutexattr_destroy(&none_attr);
        return 1;
    }
    pthread_mutex_init(&g_pi_none_mtx, &none_attr);
    pthread_mutexattr_destroy(&none_attr);

    sem_init(&g_pi_sem, 0, 1);
    sem_init(&g_l_go, 0, 0);
    sem_init(&g_l_acquired, 0, 0);
    sem_init(&g_l_done, 0, 0);
    sem_init(&g_m_go, 0, 0);
    sem_init(&g_m_done, 0, 0);
    sem_init(&g_threads_ready, 0, 0);

    g_ipc_chid = ChannelCreate(0);
    if (g_ipc_chid < 0) {
        fprintf(stderr, "ChannelCreate failed: %d\n", errno);
        return 1;
    }
    g_ipc_coid = ConnectAttach(ND_LOCAL_NODE, 0, g_ipc_chid, _NTO_SIDE_CHANNEL, 0);
    if (g_ipc_coid < 0) {
        fprintf(stderr, "ConnectAttach failed: %d\n", errno);
        return 1;
    }

    pthread_t l_tid, m_tid, ipc_tid;
    if (spawn_pinned_fifo(&l_tid, pi_low_thread, 10) != 0 ||
        spawn_pinned_fifo(&m_tid, pi_medium_thread, 30) != 0 ||
        spawn_pinned_fifo(&ipc_tid, ipc_server_fn, 55) != 0) {
        fprintf(stderr, "Failed to spawn seeded helper threads\n");
        return 1;
    }
    for (int i = 0; i < 3; i++) {
        sem_wait(&g_threads_ready);
    }

    qnx_flow_suite_t s;
    qnx_flow_init(&s);

    QNX_AB_CASE(&s, reg_cpu_25pct,               cpu_base,              cpu_125,                EVAL_PAIRS);
    QNX_AB_CASE(&s, reg_cpu_50pct,               cpu_base,              cpu_150,                EVAL_PAIRS);
    QNX_AB_CASE(&s, reg_cpu_2x,                  cpu_base,              cpu_2x,                 EVAL_PAIRS);
    QNX_AB_CASE(&s, reg_malloc_in_loop,          work_reuse_stack_buf,  work_malloc_per_item,   EVAL_PAIRS);
    QNX_AB_CASE(&s, reg_kernel_call_per_item,    kernel_base,           kernel_with_yield,      EVAL_PAIRS);
    QNX_AB_CASE(&s, reg_msgsend_roundtrip,       ipc_without_msgsend,   ipc_with_msgsend,       EVAL_PAIRS);
    QNX_AB_CASE(&s, reg_memcpy_extra,            mem_direct,            mem_extra_copy,         EVAL_PAIRS);
    QNX_AB_CASE(&s, reg_log_formatting,          log_base,              log_snprintf,           EVAL_PAIRS);
    QNX_AB_CASE(&s, reg_prio_inversion_sem,      pi_inherit,            pi_sem,                 EVAL_PAIRS);
    QNX_AB_CASE(&s, reg_prio_inversion_noinherit,pi_inherit,            pi_noinherit,           EVAL_PAIRS);
    QNX_AB_CASE(&s, reg_tail_spike,              cpu_base,              tail_cand,              EVAL_PAIRS);
    QNX_AB_CASE(&s, ctl_identical_cpu,           cpu_base,              cpu_base,               EVAL_PAIRS);
    QNX_AB_CASE(&s, ctl_identical_memcpy,        mem_extra_copy,        mem_extra_copy,         EVAL_PAIRS);
    QNX_AB_CASE(&s, ctl_identical_ipc,           ipc_with_msgsend,      ipc_with_msgsend,       EVAL_PAIRS);
    QNX_AB_CASE(&s, ctl_identical_mutex,         uncontended_mutex_work,uncontended_mutex_work, EVAL_PAIRS);
    QNX_AB_CASE(&s, ctl_identical_noisy,         noisy_same_seq,        noisy_same_seq,         EVAL_PAIRS);
    QNX_AB_CASE(&s, ctl_code_layout,             layout_fn_a,           layout_fn_b,            EVAL_PAIRS);
    QNX_AB_CASE(&s, ctl_prio_inheritance_both,   pi_inherit,            pi_inherit,             EVAL_PAIRS);
    QNX_AB_CASE(&s, ctl_refactor_equivalent,     refactor_for,          refactor_while,         EVAL_PAIRS);
    QNX_AB_CASE(&s, ctl_below_threshold_5pct,    cpu_base,              cpu_105,                EVAL_PAIRS);
    QNX_AB_CASE(&s, faster_cpu_half,             cpu_base,              cpu_050,                EVAL_PAIRS);
    QNX_AB_CASE(&s, faster_remove_malloc,        work_malloc_per_item,  work_reuse_stack_buf,   EVAL_PAIRS);

    int rc = qnx_flow_run(&s);

    g_pi_stop = 1;
    g_ipc_stop = 1;
    sem_post(&g_l_go);
    sem_post(&g_m_go);
    eval_ipc_req_t stop_req = {0xFFFFFFFFu};
    eval_ipc_rep_t stop_rep;
    MsgSend(g_ipc_coid, &stop_req, sizeof(stop_req), &stop_rep, sizeof(stop_rep));

    pthread_join(l_tid, NULL);
    pthread_join(m_tid, NULL);
    pthread_join(ipc_tid, NULL);

    ConnectDetach(g_ipc_coid);
    ChannelDestroy(g_ipc_chid);
    sem_destroy(&g_pi_sem);
    sem_destroy(&g_l_go);
    sem_destroy(&g_l_acquired);
    sem_destroy(&g_l_done);
    sem_destroy(&g_m_go);
    sem_destroy(&g_m_done);
    sem_destroy(&g_threads_ready);
    pthread_mutex_destroy(&g_pi_inherit_mtx);
    pthread_mutex_destroy(&g_pi_none_mtx);
    return rc;
}
