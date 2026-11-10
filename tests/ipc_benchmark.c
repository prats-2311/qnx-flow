#include <stdio.h>
#include <stdlib.h>
#include <unistd.h>
#include <pthread.h>
#include <sys/neutrino.h>
#include <sys/netmgr.h>
#include "qnx_test.h"

#define IPC_MSG_TYPE 0x100
#define IPC_PULSE_CODE 0x55

typedef struct {
    uint16_t type;
    uint32_t seq;
    char payload[64];
} ipc_msg_t;

typedef struct {
    uint16_t status;
    uint32_t ack_seq;
} ipc_reply_t;

static int g_chid = -1;
static int g_coid = -1;
static volatile int g_server_running = 1;

/* Server worker thread: receives and replies to synchronous QNX messages */
static void *ipc_server_thread(void *arg) {
    (void)arg;
    ipc_msg_t msg;
    ipc_reply_t reply;
    struct _msg_info info;

    while (g_server_running) {
        int rcvid = MsgReceive(g_chid, &msg, sizeof(msg), &info);
        if (rcvid < 0) {
            break;
        }
        /* Pulse detection (negative rcvid on 0-length pulses) */
        if (rcvid == 0) {
            continue;
        }

        /* Reply to synchronous client */
        reply.status = 200;
        reply.ack_seq = msg.seq;
        MsgReply(rcvid, 0, &reply, sizeof(reply));
    }
    return NULL;
}

/* Benchmark: Synchronous roundtrip MsgSend -> MsgReceive -> MsgReply */
static const char *bench_qnx_msg_send(void) {
    static uint32_t counter = 0;
    ipc_msg_t req;
    ipc_reply_t rep;

    req.type = IPC_MSG_TYPE;
    req.seq = ++counter;
    memset(req.payload, 0x5A, sizeof(req.payload));

    int ret = MsgSend(g_coid, &req, sizeof(req), &rep, sizeof(rep));
    QNX_ASSERT(ret == 0, "MsgSend failed");
    QNX_ASSERT(rep.status == 200, "Invalid server reply status");
    QNX_ASSERT(rep.ack_seq == counter, "Mismatched reply sequence");
    return NULL;
}

/* Benchmark: Asynchronous QNX Kernel Pulse Dispatch */
static const char *bench_qnx_pulse(void) {
    int ret = MsgSendPulse(g_coid, 10, IPC_PULSE_CODE, 0x1234);
    QNX_ASSERT(ret == 0, "MsgSendPulse failed");
    return NULL;
}

int main(void) {
    qnx_test_suite_t suite;
    qnx_test_init_suite(&suite);

    /* 1. Setup QNX Channel and Connection */
    g_chid = ChannelCreate(0);
    if (g_chid < 0) {
        printf("Error: ChannelCreate failed\n");
        return 1;
    }

    g_coid = ConnectAttach(ND_LOCAL_NODE, 0, g_chid, _NTO_SIDE_CHANNEL, 0);
    if (g_coid < 0) {
        printf("Error: ConnectAttach failed\n");
        return 1;
    }

    /* 2. Spawn server thread */
    pthread_t th;
    pthread_create(&th, NULL, ipc_server_thread, NULL);
    usleep(5000); /* Allow server thread to enter MsgReceive */

    qnx_test_begin_report();

    /* 3. Benchmark 100 synchronous IPC roundtrips (budget: mean < 100us) */
    QNX_BENCHMARK(&suite, bench_qnx_msg_send, 100, 100.0);

    /* 4. Benchmark 100 non-blocking kernel pulses (budget: mean < 50us) */
    QNX_BENCHMARK(&suite, bench_qnx_pulse, 100, 50.0);

    qnx_test_end_report(&suite);

    /* 5. Cleanup */
    g_server_running = 0;
    MsgSendPulse(g_coid, 10, 0, 0); /* Wake server to exit */
    pthread_join(th, NULL);
    ConnectDetach(g_coid);
    ChannelDestroy(g_chid);

    return (suite.failed == 0) ? 0 : 1;
}

