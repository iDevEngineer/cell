#!/usr/bin/python3
"""Internal PTY/job lifeline watchdog. No approval or execution policy lives here.

The approved worker owns the pipe's write end. Its disappearance closes the
lifeline inside the guardian, which terminates only this dedicated process
group. Never use persisted process IDs for recovery or send signals to another
job/group. A deliberately detached descendant is outside this mechanism.
"""
import os
import select
import signal
import subprocess
import sys


def main():
    fd = int(sys.argv[1])
    command = sys.argv[2:]
    os.set_inheritable(fd, False)
    # If the worker died before we started, fail closed without launching
    # the command. A death racing the launch is caught by the same lifeline.
    def lost_worker(wait):
        return bool(select.select([fd], [], [], wait)[0])
    child = None
    try:
        if lost_worker(0):
            return 125
        child = subprocess.Popen(command, stdin=subprocess.DEVNULL,
                                 close_fds=True)
        while child.poll() is None:
            if lost_worker(.1):
                # The worker creates a dedicated session/group for this
                # guardian and its command; this cannot include other jobs.
                os.killpg(os.getpgrp(), signal.SIGKILL)
        code = child.returncode
        if code < 0:
            # Preserve the original signal exit semantics for the broker.
            sig = -code
            if sig not in (signal.SIGKILL, signal.SIGSTOP):
                signal.signal(sig, signal.SIG_DFL)
            os.kill(os.getpid(), sig)
            return 128 + sig
        return code
    except BaseException:
        if child is not None and child.poll() is None:
            # Failing the guardian itself should not leave a command running.
            os.killpg(os.getpgrp(), signal.SIGKILL)
        raise
    finally:
        os.close(fd)


if __name__ == "__main__":
    # This internal helper must not kill a process group if invoked directly
    # from a user's existing terminal or process group.
    if os.getpid() != os.getpgrp() or os.getpid() != os.getsid(0):
        sys.exit(125)
    try:
        sys.exit(main())
    except (OSError, ValueError, IndexError) as exc:
        print("Cell command guardian: " + str(exc)[:300], file=sys.stderr)
        sys.exit(125)
