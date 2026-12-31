#!/usr/bin/env python3
"""Run real CLI/TUI smoke checks through a disposable native Cell PTY.

No real AI calls or existing terminal sessions, repositories, credentials, SSH
known hosts, or shell configuration. The temporary SSH service binds loopback
only, uses ephemeral keys and runs just a fixed tty/size check. All scratch
files and processes are owned by this invocation. Requires macOS WindowServer.
"""
import argparse
import curses
import fcntl
import json
import os
from pathlib import Path
import re
import select
import shlex
import shutil
import signal
import socket
import struct
import subprocess
import sys
import tempfile
import termios
import time
import tty

HERE = Path(__file__).resolve()
DSR = re.compile(rb'\x1b\[(\d+);(\d+)R')


def query_cursor(expected):
    old = termios.tcgetattr(0)
    tty.setraw(0)
    try:
        os.write(1, b'\x1b[6n')
        deadline = time.monotonic() + 4
        data = b''
        while time.monotonic() < deadline:
            if not select.select([0], [], [], max(0, deadline-time.monotonic()))[0]:
                break
            data += os.read(0, 1024)
            match = DSR.search(data)
            if match:
                result = tuple(map(int, match.groups()))
                assert result == expected, (result, expected)
                return list(result)
        raise AssertionError('VT cursor response absent')
    finally:
        termios.tcsetattr(0, termios.TCSANOW, old)


def command(argv, cwd, expected=0, capture=False, timeout=20):
    r = subprocess.run(argv, cwd=cwd, stdout=subprocess.PIPE if capture else None,
                       stderr=subprocess.STDOUT if capture else None, timeout=timeout)
    assert r.returncode == expected, (argv[0], r.returncode, expected,
                                     r.stdout.decode(errors='replace')[-600:] if r.stdout else '')
    return r.stdout.decode(errors='replace') if capture else ''


def producer(root):
    root = Path(root)
    options = json.loads((root/'options.json').read_text())
    checks = []
    def check(name, fn):
        try:
            detail = fn()
            checks.append({'test': name, 'status': 'pass', 'detail': detail})
        except Exception as exc:
            checks.append({'test': name, 'status': 'fail', 'detail': str(exc)})
        (root/'results.tmp').write_text(json.dumps(checks, indent=2))
        (root/'results.tmp').replace(root/'results.json')
    def pty_contract():
        assert all(os.isatty(n) for n in range(3))
        rows, cols, *_ = struct.unpack('HHHH', fcntl.ioctl(1, termios.TIOCGWINSZ, b'\0'*8))
        assert (rows, cols) == (30, 100), (rows, cols)
        curses.setupterm(fd=1)
        assert curses.tigetnum('colors') >= 256
        return {'term': os.environ.get('TERM'), 'rows': rows, 'cols': cols,
                'colours': curses.tigetnum('colors')}
    check('real PTY and terminfo', pty_contract)
    def vt():
        os.write(1, b'\x1b[2J\x1b[3;5H\x1b[32mOK\x1b[0m')
        a = query_cursor((3,7))
        os.write(1, '界'.encode())
        b = query_cursor((3,9))
        os.write(1, b'\x1b[?1049h\x1b[6;11H')
        c = query_cursor((6,11))
        os.write(1, b'\x1b[?1049l')
        d = query_cursor((3,9))
        return {'SGR': a, 'CJK wide glyph': b, 'alternate screen': c, 'restored cursor': d}
    check('VT SGR, wide Unicode and alternate screen', vt)
    def tui():
        def draw(screen):
            screen.keypad(True)
            curses.start_color()
            curses.init_pair(1, curses.COLOR_GREEN, curses.COLOR_BLACK)
            screen.addstr(2, 4, 'Cell curses smoke', curses.color_pair(1))
            screen.move(7, 12)
            screen.refresh()
            return query_cursor((8,13))
        cursor = curses.wrapper(draw)
        return {'curses display cursor': cursor}
    check('interactive curses TUI rendering', tui)
    def git_pager():
        r = root/'repo'; r.mkdir()
        command(['/usr/bin/git','init','-q'], r)
        (r/'notes.txt').write_text('before\n')
        command(['/usr/bin/git','add','notes.txt'], r)
        command(['/usr/bin/git','-c','user.name=Cell smoke','-c','user.email=smoke@example.invalid','-c','commit.gpgsign=false','commit','-qm','initial'],r)
        (r/'notes.txt').write_text('after\n')
        status = command(['/usr/bin/git','status','--short'],r,capture=True)
        assert status.strip() == 'M notes.txt', status
        # Force a real one-screen less pager; no simulated keyboard input.
        os.environ['GIT_PAGER'] = '/usr/bin/less -FRX'
        command(['/usr/bin/git','--paginate','-c','color.ui=always','diff','--exit-code'],r,expected=1)
        return 'scratch repo commit/status/coloured diff and real less pager; expected diff exit 1'
    check('Git and less pager',git_pager)
    def editor():
        p = root/'edit.txt'; p.write_text('before\n')
        command(['/usr/bin/vim','-Nu','NONE','-i','NONE','-n','-N','-c','call setline(1,"Cell vim smoke")','-c','wq',str(p)],root)
        assert p.read_text() == 'Cell vim smoke\n'
        return 'native Vim alternate-screen edit and save'
    check('Vim full-screen editor',editor)
    def shell():
        output = command(['/bin/zsh','-f','-c','printf "%s\\n" "Cell shell smoke"; exit 7'],root,expected=7,capture=True)
        assert output.strip() == 'Cell shell smoke'
        return 'Zsh output and non-zero exit 7'
    check('Zsh command/exit status',shell)
    def ssh():
        p = options['ssh']
        output = command(['/usr/bin/ssh','-F','/dev/null','-tt','-p',str(p['port']),
          '-o','IdentitiesOnly=yes','-o','IdentityAgent=none','-o','BatchMode=yes',
          '-o','GlobalKnownHostsFile=/dev/null','-o',f'UserKnownHostsFile={root}/known_hosts',
          '-o','StrictHostKeyChecking=yes','-o','HostKeyAlias=cell-smoke',
          '-o','ClearAllForwardings=yes','-o','LogLevel=ERROR','-o','ConnectTimeout=4',
          '-i',str(root/'client'),'127.0.0.1','ignored-by-forced-command'], root, capture=True)
        assert re.search(r'30\s+100', output) and 'CELL_SSH_OK' in output, repr(output)
        return 'real loopback OpenSSH authentication, remote PTY size 30x100, pinned temporary host key'
    check('SSH authenticated PTY',ssh)
    for client, path in options['clients'].items():
        def cli(p=path):
            version = command([p,'--version'],root,capture=True).strip().splitlines()[0]
            command([p,'--help'],root,timeout=30)
            return version + '; interactive PTY help exited 0 (no model invocation)'
        check(client+' installed CLI',cli)
    os.write(1,b'\x1b[0m\x1b[2J\x1b[H')
    check('terminal responsive after all applications',lambda: (os.write(1,b'\x1b[5;8H'),query_cursor((5,8)))[1])
    (root/'complete').touch()
    return 0 if all(c['status']=='pass' for c in checks) else 1


def ssh_server(root):
    with socket.socket() as s:
        s.bind(('127.0.0.1',0)); port = s.getsockname()[1]
    for name in ('host','client'):
        subprocess.run(['/usr/bin/ssh-keygen','-q','-t','ed25519','-N','','-f',str(root/name)],check=True)
    shutil.copyfile(root/'client.pub',root/'authorized_keys')
    (root/'authorized_keys').chmod(0o600)
    pub = (root/'host.pub').read_text().split()[:2]
    (root/'known_hosts').write_text('cell-smoke '+' '.join(pub)+'\n')
    username = subprocess.check_output(['/usr/bin/id','-un'],text=True).strip()
    conf = root/'sshd_config'
    conf.write_text(f'''Port {port}
ListenAddress 127.0.0.1
HostKey {root}/host
PidFile {root}/sshd.pid
AuthorizedKeysFile {root}/authorized_keys
StrictModes no
PasswordAuthentication no
KbdInteractiveAuthentication no
PubkeyAuthentication yes
AuthenticationMethods publickey
PermitRootLogin no
UsePAM no
AllowUsers {username}
DisableForwarding yes
PermitUserEnvironment no
PermitTTY yes
ForceCommand /bin/stty size; /bin/echo CELL_SSH_OK
''')
    subprocess.run(['/usr/sbin/sshd','-t','-f',str(conf)],check=True)
    out = open(root/'sshd.log','wb')
    p = subprocess.Popen(['/usr/sbin/sshd','-D','-e','-f',str(conf)],stdout=out,stderr=out,start_new_session=True)
    time.sleep(.3)
    if p.poll() is not None:
        out.close(); raise RuntimeError((root/'sshd.log').read_text())
    return p, out, port


def stop(p):
    if p and p.poll() is None:
        os.killpg(p.pid,signal.SIGTERM)
        try: p.wait(timeout=3)
        except subprocess.TimeoutExpired:
            os.killpg(p.pid,signal.SIGKILL); p.wait()


def run(app, output):
    exe = Path(app).resolve()/'Contents/MacOS/Cell'
    if not exe.is_file() or str(exe).startswith('/Applications/'):
        raise SystemExit('Use a separate candidate app, not the installed app')
    # Resolve exact installed clients before replacing HOME; no credentials copied.
    clients = {name: shutil.which(name) for name in ('codex','claude')}
    if not all(clients.values()): raise SystemExit('Both actual installed client CLIs are required')
    with tempfile.TemporaryDirectory(prefix='cell-compat-',dir='/tmp') as tmp:
        root = Path(tmp); root.chmod(0o700)
        home = root/'home'; home.mkdir(mode=0o700)
        for subdir in ('codex','claude','config'):
            (home/subdir).mkdir(mode=0o700)
        config = root/'cell.toml'
        config.write_text('font_family = "Menlo"\nfont_size = 13.0\nshell_integration = false\nconfirm_close = false\npadding_x = 0.0\npadding_y = 0.0\nglass = false\n')
        env = {'HOME':str(home),'ZDOTDIR':str(home),'XDG_CONFIG_HOME':str(home/'config'),
               'CODEX_HOME':str(home/'codex'),'CLAUDE_CONFIG_DIR':str(home/'claude'),
               'DISABLE_AUTOUPDATER':'1','CLAUDE_CODE_DISABLE_NONESSENTIAL_TRAFFIC':'1',
               'SHELL':'/bin/zsh','LANG':'en_GB.UTF-8','PATH':'/opt/homebrew/bin:/usr/bin:/bin:/usr/sbin:/sbin',
               'TMPDIR':str(root),'CELL_NO_RESTORE':'1','USER':os.environ['USER']}
        server=app_proc=log=None
        try:
            server, log, port = ssh_server(root)
            (root/'options.json').write_text(json.dumps({'ssh':{'port':port},'clients':clients}))
            args = [str(exe),'--config',str(config),'--cols','100','--rows','30','--dir',str(root),
                    '--cmd',shlex.join(['/usr/bin/python3',str(HERE),'--producer',str(root)])]
            with open(root/'app.log','wb') as app_log:
                app_proc=subprocess.Popen(args,env=env,stdout=app_log,stderr=app_log,start_new_session=True)
                deadline=time.monotonic()+150
                while not (root/'complete').exists() and time.monotonic()<deadline:
                    if app_proc.poll() is not None: break
                    time.sleep(.1)
                if not (root/'complete').exists():
                    print((root/'app.log').read_text(errors='replace')[-3000:])
                results=json.loads((root/'results.json').read_text()) if (root/'results.json').exists() else []
                report={'app':str(Path(app).resolve()),'checks':results,'completed':(root/'complete').exists()}
                Path(output).write_text(json.dumps(report,indent=2)+'\n')
                for row in results: print(f"{row['status'].upper()} {row['test']}: {row['detail']}")
                return 0 if report['completed'] and len(results)==10 and all(x['status']=='pass' for x in results) else 1
        finally:
            stop(app_proc); stop(server)
            if log: log.close()


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--producer'); p.add_argument('--app'); p.add_argument('--output')
    a=p.parse_args()
    if a.producer: sys.exit(producer(a.producer))
    if not a.app or not a.output: p.error('--app and --output required')
    sys.exit(run(a.app,a.output))
