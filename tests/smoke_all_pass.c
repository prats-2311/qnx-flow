#include <unistd.h>
#include "qnx_test.h"

static const char *test_smoke_pid(void) {
    pid_t pid = getpid();
    QNX_ASSERT(pid > 0, "Expected positive QNX pid");
    return NULL;
}

int main(void) {
    qnx_test_suite_t suite;
    qnx_test_init_suite(&suite);

    qnx_test_begin_report();
    QNX_RUN_TEST(&suite, test_smoke_pid, 0.0);
    qnx_test_end_report(&suite);

    return (suite.failed == 0) ? 0 : 1;
}
