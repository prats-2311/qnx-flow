#ifndef QNX_FLOW_AGENT_H
#define QNX_FLOW_AGENT_H

/*
 * qnx_flow_agent.h - In-guest QNX Neutrino 8.0 same-boot A/B measurement agent
 *
 * Why each QNX primitive is used:
 *  - SCHED_FIFO priority (default 60) + CPU 0 pinning keep ClockCycles()
 *    measurements stable and free from low-priority preemption or cross-core skew.
 *  - QNX_AB_CASE_HOOKS runs untimed setup_fn() / teardown_fn() hooks immediately
 *    before and after each timed call so setup/worker synchronization never
 *    enters the ClockCycles() window (NULL hooks behave identically to QNX_AB_CASE).
 *  - ChannelCreate / ConnectAttach / MsgSend / MsgReceive / MsgReply separate
 *    cycle-accurate measurement from slow serial printf formatting and I/O.
 *  - resmgr_attach + iofunc expose live progress at /dev/qnxflow the QNX way
 *    (inspectable via `cat /dev/qnxflow` and self-verified after the run).
 */

#include <sys/iofunc.h>
#include <sys/dispatch.h>
#include <sys/iomsg.h>
#include <sys/neutrino.h>
#include <sys/netmgr.h>
#include <sys/syspage.h>
#include <sys/utsname.h>
#include <errno.h>
#include <fcntl.h>
#include <inttypes.h>
#include <pthread.h>
#include <sched.h>
#include <signal.h>
#include <stdio.h>
#include <string.h>
#include <unistd.h>

#ifdef __cplusplus
extern "C" {
#endif

#ifndef QNX_FLOW_MEASURE_PRIO
#define QNX_FLOW_MEASURE_PRIO 60
#endif

#ifndef QNX_FLOW_REPORTER_PRIO
#define QNX_FLOW_REPORTER_PRIO 10
#endif

#ifndef QNX_FLOW_RESMGR_PRIO
#define QNX_FLOW_RESMGR_PRIO 5
#endif

#ifndef QNX_FLOW_MAX_CASES
#define QNX_FLOW_MAX_CASES 32
#endif

#ifndef QNX_FLOW_MAX_SAMPLES
#define QNX_FLOW_MAX_SAMPLES 256
#endif

#define QNX_FLOW_RESMGR_PATH "/dev/qnxflow"

typedef void (*qnx_flow_ab_fn_t)(void);

typedef struct {
    const char *name;
    qnx_flow_ab_fn_t setup_fn;
    qnx_flow_ab_fn_t base_fn;
    qnx_flow_ab_fn_t cand_fn;
    qnx_flow_ab_fn_t teardown_fn;
    int pairs;
} qnx_flow_case_t;

typedef struct {
    qnx_flow_case_t cases[QNX_FLOW_MAX_CASES];
    int num_cases;
} qnx_flow_suite_t;

typedef struct {
    int case_idx;
} _qnx_flow_msg_t;

typedef struct {
    int ack;
} _qnx_flow_reply_t;

typedef struct {
    qnx_flow_suite_t *suite;
    int chid;
    int actual_measure_policy;
    int actual_measure_prio;
    int actual_reporter_prio;
    unsigned int runmask;
    int msgsend_batches;
} _qnx_flow_run_ctx_t;

typedef struct {
    dispatch_t *dpp;
    int resmgr_id;
    int stop_pulse_code;
    volatile int ready;
    volatile int stop;
    pthread_mutex_t ready_lock;
    pthread_cond_t ready_cond;
} _qnx_flow_resmgr_ctx_t;

static uint64_t _qnx_flow_samples_a[QNX_FLOW_MAX_CASES][QNX_FLOW_MAX_SAMPLES];
static uint64_t _qnx_flow_samples_b[QNX_FLOW_MAX_CASES][QNX_FLOW_MAX_SAMPLES];
static char _qnx_flow_status_text[256] = "idle\n";
static pthread_mutex_t _qnx_flow_status_lock = PTHREAD_MUTEX_INITIALIZER;

static inline void qnx_flow_init(qnx_flow_suite_t *suite) {
    memset(suite, 0, sizeof(*suite));
    memset(_qnx_flow_samples_a, 0, sizeof(_qnx_flow_samples_a));
    memset(_qnx_flow_samples_b, 0, sizeof(_qnx_flow_samples_b));
}

#define QNX_AB_CASE_HOOKS(suite, case_name, setup, baseline_fn, candidate_fn, teardown, n_pairs) do { \
    if ((suite)->num_cases < QNX_FLOW_MAX_CASES) { \
        qnx_flow_case_t *_qc = &(suite)->cases[(suite)->num_cases++]; \
        _qc->name = #case_name; \
        _qc->setup_fn = (setup); \
        _qc->base_fn = (baseline_fn); \
        _qc->cand_fn = (candidate_fn); \
        _qc->teardown_fn = (teardown); \
        _qc->pairs = ((n_pairs) > QNX_FLOW_MAX_SAMPLES) ? QNX_FLOW_MAX_SAMPLES : (n_pairs); \
    } \
} while (0)

#define QNX_AB_CASE(suite, case_name, baseline_fn, candidate_fn, n_pairs) \
    QNX_AB_CASE_HOOKS(suite, case_name, NULL, baseline_fn, candidate_fn, NULL, n_pairs)

static inline void _qnx_flow_set_status(const char *msg) {
    pthread_mutex_lock(&_qnx_flow_status_lock);
    snprintf(_qnx_flow_status_text, sizeof(_qnx_flow_status_text), "%s", msg);
    pthread_mutex_unlock(&_qnx_flow_status_lock);
}

static inline const char *_qnx_flow_policy_name(int policy) {
    if (policy == SCHED_FIFO) return "FIFO";
    if (policy == SCHED_RR) return "RR";
    return "OTHER";
}

static int _qnx_flow_resmgr_read(resmgr_context_t *ctp, io_read_t *msg, RESMGR_OCB_T *ocb) {
    int status = iofunc_read_verify(ctp, msg, ocb, NULL);
    if (status != EOK) {
        return status;
    }
    if ((msg->i.xtype & _IO_XTYPE_MASK) != _IO_XTYPE_NONE) {
        return ENOSYS;
    }

    char buf[256];
    pthread_mutex_lock(&_qnx_flow_status_lock);
    int len = snprintf(buf, sizeof(buf), "%s", _qnx_flow_status_text);
    pthread_mutex_unlock(&_qnx_flow_status_lock);
    if (len < 0) len = 0;
    if (len >= (int)sizeof(buf)) len = (int)sizeof(buf) - 1;

    off_t off = ocb->offset;
    if (off >= (off_t)len) {
        MsgReply(ctp->rcvid, 0, NULL, 0);
        return _RESMGR_NOREPLY;
    }

    size_t avail = (size_t)((off_t)len - off);
    size_t req = (size_t)_IO_READ_GET_NBYTES(msg);
    size_t nbytes = (req < avail) ? req : avail;

    MsgReply(ctp->rcvid, (int)nbytes, buf + off, nbytes);
    ocb->offset += (off_t)nbytes;
    return _RESMGR_NOREPLY;
}

static int _qnx_flow_stop_pulse_cb(message_context_t *ctp, int code, unsigned flags, void *handle) {
    (void)ctp;
    (void)code;
    (void)flags;
    _qnx_flow_resmgr_ctx_t *rctx = (_qnx_flow_resmgr_ctx_t *)handle;
    rctx->stop = 1;
    return 0;
}

static void *_qnx_flow_resmgr_thread(void *arg) {
    _qnx_flow_resmgr_ctx_t *rctx = (_qnx_flow_resmgr_ctx_t *)arg;
    resmgr_connect_funcs_t connect_funcs;
    resmgr_io_funcs_t io_funcs;
    iofunc_attr_t attr;
    resmgr_attr_t resmgr_attr;

    rctx->dpp = dispatch_create();
    if (!rctx->dpp) {
        pthread_mutex_lock(&rctx->ready_lock);
        rctx->ready = -1;
        pthread_cond_signal(&rctx->ready_cond);
        pthread_mutex_unlock(&rctx->ready_lock);
        return NULL;
    }

    iofunc_func_init(_RESMGR_CONNECT_NFUNCS, &connect_funcs, _RESMGR_IO_NFUNCS, &io_funcs);
    io_funcs.read = _qnx_flow_resmgr_read;
    iofunc_attr_init(&attr, S_IFNAM | 0444, NULL, NULL);
    attr.nbytes = (off_t)sizeof(_qnx_flow_status_text);

    memset(&resmgr_attr, 0, sizeof(resmgr_attr));
    resmgr_attr.nparts_max = 1;
    resmgr_attr.msg_max_size = 2048;

    rctx->resmgr_id = resmgr_attach(
        rctx->dpp, &resmgr_attr, QNX_FLOW_RESMGR_PATH, _FTYPE_ANY, _RESMGR_FLAG_SELF,
        &connect_funcs, &io_funcs, &attr
    );
    rctx->stop_pulse_code = pulse_attach(
        rctx->dpp, MSG_FLAG_ALLOC_PULSE, 0, _qnx_flow_stop_pulse_cb, rctx
    );

    dispatch_context_t *ctp = NULL;
    if (rctx->resmgr_id >= 0) {
        ctp = dispatch_context_alloc(rctx->dpp);
    }

    pthread_mutex_lock(&rctx->ready_lock);
    rctx->ready = (rctx->resmgr_id >= 0 && ctp != NULL) ? 1 : -1;
    pthread_cond_signal(&rctx->ready_cond);
    pthread_mutex_unlock(&rctx->ready_lock);

    if (rctx->resmgr_id < 0 || ctp == NULL) {
        return NULL;
    }

    while (!rctx->stop) {
        dispatch_context_t *ready_ctp = dispatch_block(ctp);
        if (!ready_ctp) {
            break;
        }
        ctp = ready_ctp;
        dispatch_handler(ctp);
    }

    dispatch_context_free(ctp);
    return NULL;
}

static inline void _qnx_flow_print_arm_samples(const char *name, char arm,
                                               const uint64_t *samples, int count) {
    const int chunk = 64;
    for (int start = 0; start < count; start += chunk) {
        int end = start + chunk;
        if (end > count) {
            end = count;
        }
        printf("[QNX-FLOW-AB-SAMPLES] name=\"%s\" arm=%c cycles=", name, arm);
        for (int i = start; i < end; i++) {
            printf("%s%" PRIu64, (i == start) ? "" : ",", samples[i]);
        }
        printf("\n");
    }
}

static void *_qnx_flow_reporter_thread(void *arg) {
    _qnx_flow_run_ctx_t *ctx = (_qnx_flow_run_ctx_t *)arg;
    int policy = 0;
    struct sched_param sp;
    memset(&sp, 0, sizeof(sp));
    if (pthread_getschedparam(pthread_self(), &policy, &sp) == 0) {
        ctx->actual_reporter_prio = sp.sched_priority;
    }

    _qnx_flow_msg_t msg;
    _qnx_flow_reply_t rep;
    rep.ack = 0;

    while (1) {
        int rcvid = MsgReceive(ctx->chid, &msg, sizeof(msg), NULL);
        if (rcvid == 0) {
            continue;
        }
        if (rcvid < 0) {
            break;
        }
        if (msg.case_idx < 0) {
            _qnx_flow_set_status("all cases complete\n");
            MsgReply(rcvid, 0, &rep, sizeof(rep));
            break;
        }
        if (msg.case_idx < ctx->suite->num_cases) {
            const qnx_flow_case_t *c = &ctx->suite->cases[msg.case_idx];
            _qnx_flow_print_arm_samples(c->name, 'A', _qnx_flow_samples_a[msg.case_idx], c->pairs);
            _qnx_flow_print_arm_samples(c->name, 'B', _qnx_flow_samples_b[msg.case_idx], c->pairs);

            char status_buf[256];
            snprintf(status_buf, sizeof(status_buf), "case %d/%d %s done\n",
                     msg.case_idx + 1, ctx->suite->num_cases, c->name);
            _qnx_flow_set_status(status_buf);
        }
        MsgReply(rcvid, 0, &rep, sizeof(rep));
    }
    return NULL;
}

static inline void _qnx_flow_measure_case(const qnx_flow_case_t *c,
                                          uint64_t *a_out,
                                          uint64_t *b_out) {
    /* QNX_FLOW_MEASURE_BEGIN */
    if (c->base_fn && c->cand_fn && c->pairs > 0) {
        if (c->setup_fn) c->setup_fn();
        c->base_fn();
        if (c->teardown_fn) c->teardown_fn();

        if (c->setup_fn) c->setup_fn();
        c->cand_fn();
        if (c->teardown_fn) c->teardown_fn();

        for (int p = 0; p < c->pairs; p++) {
            if ((p & 1) == 0) {
                if (c->setup_fn) c->setup_fn();
                uint64_t a0 = ClockCycles();
                c->base_fn();
                uint64_t a1 = ClockCycles();
                if (c->teardown_fn) c->teardown_fn();

                if (c->setup_fn) c->setup_fn();
                uint64_t b0 = ClockCycles();
                c->cand_fn();
                uint64_t b1 = ClockCycles();
                if (c->teardown_fn) c->teardown_fn();

                a_out[p] = (a1 >= a0) ? (a1 - a0) : 0;
                b_out[p] = (b1 >= b0) ? (b1 - b0) : 0;
            } else {
                if (c->setup_fn) c->setup_fn();
                uint64_t b0 = ClockCycles();
                c->cand_fn();
                uint64_t b1 = ClockCycles();
                if (c->teardown_fn) c->teardown_fn();

                if (c->setup_fn) c->setup_fn();
                uint64_t a0 = ClockCycles();
                c->base_fn();
                uint64_t a1 = ClockCycles();
                if (c->teardown_fn) c->teardown_fn();

                b_out[p] = (b1 >= b0) ? (b1 - b0) : 0;
                a_out[p] = (a1 >= a0) ? (a1 - a0) : 0;
            }
        }
    }
    /* QNX_FLOW_MEASURE_END */
}

static void *_qnx_flow_measure_thread(void *arg) {
    _qnx_flow_run_ctx_t *ctx = (_qnx_flow_run_ctx_t *)arg;

    unsigned int mask_set = 0x1u;
    unsigned int mask_readback = 0x1u;
    int runmask_rc1 = ThreadCtl(_NTO_TCTL_RUNMASK_GET_AND_SET, &mask_set);
    int runmask_rc2 = (runmask_rc1 == 0) ? ThreadCtl(_NTO_TCTL_RUNMASK_GET_AND_SET, &mask_readback) : -1;
    ctx->runmask = (runmask_rc1 == 0 && runmask_rc2 == 0) ? mask_readback : 0x0u;

    int policy = 0;
    struct sched_param sp;
    memset(&sp, 0, sizeof(sp));
    if (pthread_getschedparam(pthread_self(), &policy, &sp) == 0) {
        ctx->actual_measure_policy = policy;
        ctx->actual_measure_prio = sp.sched_priority;
    }

    int coid = ConnectAttach(ND_LOCAL_NODE, 0, ctx->chid, _NTO_SIDE_CHANNEL, 0);
    if (coid < 0) {
        return NULL;
    }

    _qnx_flow_msg_t msg;
    _qnx_flow_reply_t rep;

    for (int i = 0; i < ctx->suite->num_cases; i++) {
        _qnx_flow_measure_case(
            &ctx->suite->cases[i],
            _qnx_flow_samples_a[i],
            _qnx_flow_samples_b[i]
        );
        msg.case_idx = i;
        if (MsgSend(coid, &msg, sizeof(msg), &rep, sizeof(rep)) == 0) {
            ctx->msgsend_batches++;
        }
    }

    msg.case_idx = -1;
    MsgSend(coid, &msg, sizeof(msg), &rep, sizeof(rep));
    ConnectDetach(coid);
    return NULL;
}

static inline int _qnx_flow_spawn_rt(pthread_t *tid, void *(*fn)(void *), void *arg, int prio) {
    pthread_attr_t attr;
    struct sched_param sp;
    memset(&sp, 0, sizeof(sp));
    sp.sched_priority = prio;

    pthread_attr_init(&attr);
    pthread_attr_setinheritsched(&attr, PTHREAD_EXPLICIT_SCHED);
    pthread_attr_setschedpolicy(&attr, SCHED_FIFO);
    pthread_attr_setschedparam(&attr, &sp);

    int rc = pthread_create(tid, &attr, fn, arg);
    pthread_attr_destroy(&attr);
    return rc;
}

static inline int qnx_flow_run(qnx_flow_suite_t *suite) {
    _qnx_flow_set_status("starting\n");

    _qnx_flow_resmgr_ctx_t rctx;
    memset(&rctx, 0, sizeof(rctx));
    rctx.resmgr_id = -1;
    rctx.stop_pulse_code = -1;
    pthread_mutex_init(&rctx.ready_lock, NULL);
    pthread_cond_init(&rctx.ready_cond, NULL);

    pthread_t resmgr_tid;
    int resmgr_started = (_qnx_flow_spawn_rt(&resmgr_tid, _qnx_flow_resmgr_thread, &rctx, QNX_FLOW_RESMGR_PRIO) == 0);
    if (resmgr_started) {
        pthread_mutex_lock(&rctx.ready_lock);
        while (rctx.ready == 0) {
            pthread_cond_wait(&rctx.ready_cond, &rctx.ready_lock);
        }
        pthread_mutex_unlock(&rctx.ready_lock);
    }

    int chid = ChannelCreate(0);
    if (chid < 0) {
        if (resmgr_started) {
            if (rctx.dpp && rctx.stop_pulse_code >= 0) {
                int sc = message_connect(rctx.dpp, MSG_FLAG_SIDE_CHANNEL);
                if (sc >= 0) {
                    MsgSendPulse(sc, -1, rctx.stop_pulse_code, 0);
                    ConnectDetach(sc);
                }
            }
            pthread_join(resmgr_tid, NULL);
            if (rctx.dpp) {
                if (rctx.resmgr_id >= 0) resmgr_detach(rctx.dpp, rctx.resmgr_id, _RESMGR_DETACH_ALL);
                dispatch_destroy(rctx.dpp);
            }
        }
        return 1;
    }

    _qnx_flow_run_ctx_t ctx;
    memset(&ctx, 0, sizeof(ctx));
    ctx.suite = suite;
    ctx.chid = chid;

    printf("\n[QNX-FLOW-REPORT-START]\n");
    fflush(stdout);

    pthread_t rep_tid;
    pthread_t meas_tid;
    if (_qnx_flow_spawn_rt(&rep_tid, _qnx_flow_reporter_thread, &ctx, QNX_FLOW_REPORTER_PRIO) != 0) {
        ChannelDestroy(chid);
        return 1;
    }
    if (_qnx_flow_spawn_rt(&meas_tid, _qnx_flow_measure_thread, &ctx, QNX_FLOW_MEASURE_PRIO) != 0) {
        _qnx_flow_msg_t stop_msg;
        _qnx_flow_reply_t stop_rep;
        int sc = ConnectAttach(ND_LOCAL_NODE, 0, chid, _NTO_SIDE_CHANNEL, 0);
        if (sc >= 0) {
            stop_msg.case_idx = -1;
            MsgSend(sc, &stop_msg, sizeof(stop_msg), &stop_rep, sizeof(stop_rep));
            ConnectDetach(sc);
        }
        pthread_join(rep_tid, NULL);
        ChannelDestroy(chid);
        return 1;
    }

    pthread_join(meas_tid, NULL);
    pthread_join(rep_tid, NULL);
    ChannelDestroy(chid);

    int resmgr_read_ok = 0;
    int fd = open(QNX_FLOW_RESMGR_PATH, O_RDONLY);
    if (fd >= 0) {
        char rbuf[256];
        ssize_t n = read(fd, rbuf, sizeof(rbuf) - 1);
        if (n > 0) {
            resmgr_read_ok = 1;
        }
        close(fd);
    }

    if (resmgr_started) {
        if (rctx.dpp && rctx.stop_pulse_code >= 0) {
            int sc = message_connect(rctx.dpp, MSG_FLAG_SIDE_CHANNEL);
            if (sc >= 0) {
                MsgSendPulse(sc, -1, rctx.stop_pulse_code, 0);
                ConnectDetach(sc);
            }
        }
        pthread_join(resmgr_tid, NULL);
        if (rctx.dpp) {
            if (rctx.resmgr_id >= 0) {
                resmgr_detach(rctx.dpp, rctx.resmgr_id, _RESMGR_DETACH_ALL);
            }
            dispatch_destroy(rctx.dpp);
        }
    }
    pthread_cond_destroy(&rctx.ready_cond);
    pthread_mutex_destroy(&rctx.ready_lock);

    printf("[QNX-FLOW-AGENT] measure_policy=%s measure_prio=%d reporter_prio=%d runmask=0x%x\n",
           _qnx_flow_policy_name(ctx.actual_measure_policy),
           ctx.actual_measure_prio,
           ctx.actual_reporter_prio,
           ctx.runmask);
    printf("[QNX-FLOW-AGENT] resmgr=%s resmgr_read_ok=%d\n",
           QNX_FLOW_RESMGR_PATH, resmgr_read_ok);
    printf("[QNX-FLOW-AGENT] msgsend_batches=%d cps=%" PRIu64 "\n",
           ctx.msgsend_batches, (uint64_t)SYSPAGE_ENTRY(qtime)->cycles_per_sec);
    {
        struct utsname uts;
        if (uname(&uts) == 0) {
            printf("[QNX-FLOW-AGENT] sysname=%s release=%s machine=%s\n",
                   uts.sysname, uts.release, uts.machine);
        } else {
            printf("[QNX-FLOW-AGENT] sysname=unknown release=unknown machine=unknown\n");
        }
    }
    printf("[QNX-FLOW-SUMMARY] total=0 passed=0 failed=0\n");
    printf("[QNX-FLOW-REPORT-END]\n");
    fflush(stdout);
    return 0;
}

#ifdef __cplusplus
}
#endif

#endif /* QNX_FLOW_AGENT_H */
