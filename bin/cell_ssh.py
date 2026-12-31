"""Private per-workspace SSH registry and fixed, pinned OpenSSH invocation.

No network operation on host registration. No agent-supplied SSH flags,
private key contents, shell executable, forwarding, config or proxy commands.
The broker owns approval and output capture. This module has no automation
or approval bypass surface.
"""
import base64
import hashlib
import ipaddress
import json
import os
import pathlib
import re
import shlex
import stat
import struct
import subprocess
import uuid

NAME = re.compile(r'[a-z0-9][a-z0-9_-]{0,63}\Z')
USER = re.compile(r'[A-Za-z_][A-Za-z0-9_.-]{0,63}\Z')
IDENTITY = re.compile(r'[A-Za-z0-9][A-Za-z0-9_.-]{0,95}\Z')
KEY_TYPES = {'ssh-ed25519', 'ssh-rsa', 'ecdsa-sha2-nistp256', 'ecdsa-sha2-nistp384', 'ecdsa-sha2-nistp521'}
FIELDS = {'alias','address','port','user','host_key','identity','fingerprint','identity_stamp'}


def checked_name(value):
    if not isinstance(value,str) or not NAME.fullmatch(value):
        raise ValueError('Invalid SSH host alias or workspace name')
    return value


def identity_file(home, name):
    if not isinstance(name,str) or not IDENTITY.fullmatch(name) or name.endswith('.pub'):
        raise ValueError('Identity must be an existing private-key filename in ~/.ssh (no paths or public-key files)')
    ssh=pathlib.Path(home)/'.ssh'
    if ssh.is_symlink() or not ssh.is_dir(): raise ValueError('No safe local ~/.ssh directory')
    path=ssh/name
    try: st=path.lstat()
    except OSError: raise ValueError('Approved SSH identity is not available') from None
    if not stat.S_ISREG(st.st_mode) or st.st_uid!=os.getuid() or st.st_mode&0o077:
        raise ValueError('SSH identity must be a regular, user-owned private file with no group/other access')
    # Never open/read/return key bytes. Bind approval to this exact file metadata.
    return path.resolve(), [st.st_dev, st.st_ino, st.st_size, st.st_mtime_ns, st.st_ctime_ns]


def key_info(raw):
    if not isinstance(raw,str) or len(raw)>4096 or any(c in raw for c in '\r\n\x00'):
        raise ValueError('Supply one independently verified OpenSSH public host key')
    parts=raw.strip().split()
    if len(parts) not in (2,3) or parts[0] not in KEY_TYPES:
        raise ValueError('Supported SSH host keys: Ed25519, RSA, ECDSA; supply key type and base64')
    algo, encoded=parts[:2]
    try:
        binary=base64.b64decode(encoded,validate=True)
        offset=0
        def field():
            nonlocal offset
            n=struct.unpack('>I',binary[offset:offset+4])[0];offset+=4
            if n>4096 or offset+n>len(binary):raise ValueError()
            value=binary[offset:offset+n];offset+=n
            return value
        if field().decode('ascii')!=algo:raise ValueError()
        if algo=='ssh-ed25519':
            if len(field())!=32:raise ValueError()
        elif algo=='ssh-rsa':
            e,n=field(),field()
            if not e or not n or e[0]&128 or n[0]&128:raise ValueError()
            exponent=int.from_bytes(e,'big');modulus=int.from_bytes(n,'big')
            if exponent<3 or exponent%2==0 or modulus.bit_length()<2048 or modulus%2==0:raise ValueError()
        else:
            curve=algo.removeprefix('ecdsa-sha2-');point_size={'nistp256':65,'nistp384':97,'nistp521':133}[curve]
            if field().decode('ascii')!=curve:raise ValueError()
            point=field()
            if len(point)!=point_size or point[0]!=4:raise ValueError()
        if offset!=len(binary):raise ValueError()
    except (ValueError,UnicodeError,struct.error,KeyError):raise ValueError('Malformed or unsupported SSH public host key (RSA must be at least 2048 bits)') from None
    digest=base64.b64encode(hashlib.sha256(binary).digest()).decode().rstrip('=')
    return algo+' '+base64.b64encode(binary).decode(), 'SHA256:'+digest


def known_host_keys(home, address, port=22, hostname=None):
    """Find only a specified existing local known_hosts entry; no SSH/network.

    Discovery is not verification. A human still approves the host fingerprint.
    Optional hostname is a lookup hint only, never a connection destination.
    """
    if not isinstance(address,str):raise ValueError('Use the proposed literal remote IPv4 address')
    try:ip=ipaddress.IPv4Address(address)
    except (ValueError,TypeError):raise ValueError('Use the proposed literal remote IPv4 address') from None
    if type(port) is not int or not 1<=port<=65535:raise ValueError('Invalid SSH port')
    targets=[str(ip)]
    if hostname is not None:
        if not isinstance(hostname,str) or len(hostname)>253 or not all(re.fullmatch(r'[A-Za-z0-9](?:[A-Za-z0-9-]{0,61}[A-Za-z0-9])?',x) for x in hostname.rstrip('.').split('.')):
            raise ValueError('Invalid known-host lookup hostname')
        targets.append(hostname.rstrip('.').lower())
    parent=pathlib.Path(home)/'.ssh';path=parent/'known_hosts'
    if parent.is_symlink() or path.is_symlink():raise ValueError('Unsafe local known_hosts path')
    try: st=path.lstat()
    except FileNotFoundError:return []
    if not stat.S_ISREG(st.st_mode) or st.st_uid!=os.getuid() or st.st_mode&0o022 or st.st_size>2*1024*1024:
        raise ValueError('Unsafe or oversized local known_hosts')
    found=[];seen=set();revoked=set()
    for target in targets:
        lookup=target if port==22 else f'[{target}]:{port}'
        r=subprocess.run(['/usr/bin/ssh-keygen','-F',lookup,'-f',str(path.resolve())],env={'PATH':'/usr/bin:/bin','HOME':str(home)},capture_output=True,text=True,timeout=3)
        if r.returncode not in (0,1):raise ValueError('Local known_hosts lookup failed')
        for line in r.stdout.splitlines():
            if line.startswith('#'):continue
            parts=line.split()
            if parts and parts[0]=='@revoked':
                try:revoked.add(key_info(' '.join(parts[2:4]))[0])
                except ValueError:pass
                continue
            if not parts or parts[0].startswith('@') or len(parts)<3:continue # skip CA records
            try:key,fingerprint=key_info(' '.join(parts[1:3]))
            except ValueError:continue
            if key not in seen:
                seen.add(key);found.append({'lookup':lookup,'host_key':key,'fingerprint':fingerprint,'source':'local known_hosts; verify independently before approval'})
                if len(found)>128:continue
    return [x for x in found if x["host_key"] not in revoked][:16]


def validate_host(home, alias, address, port, user, host_key, identity):
    alias=checked_name(alias)
    if not isinstance(address,str) or len(address)>45: raise ValueError('Use a verified literal remote IPv4 address')
    try: ip=ipaddress.IPv4Address(address)
    except (ipaddress.AddressValueError,ValueError): raise ValueError('Use a literal IPv4 address; DNS names and IPv6 require a separately verified endpoint') from None
    if ip.is_unspecified or ip.is_multicast or str(ip)=='255.255.255.255': raise ValueError('Unsupported SSH address')
    if type(port) is not int or not 1<=port<=65535: raise ValueError('Invalid SSH port')
    if not isinstance(user,str) or not USER.fullmatch(user): raise ValueError('Invalid SSH account')
    key,fingerprint=key_info(host_key)
    _,stamp=identity_file(home,identity)
    return {'alias':alias,'address':str(ip),'port':port,'user':user,'host_key':key,
            'identity':identity,'fingerprint':fingerprint,'identity_stamp':stamp}


def revalidate(home, record):
    if not isinstance(record,dict) or set(record)!=FIELDS: raise ValueError('Invalid SSH host record')
    current=validate_host(home,*(record[k] for k in ('alias','address','port','user','host_key','identity')))
    if current!=record: raise ValueError('Host or local identity changed; remove and re-register with approval')
    return current


def private_dir(path):
    path.mkdir(mode=0o700,exist_ok=True)
    st=path.lstat()
    if not stat.S_ISDIR(st.st_mode) or st.st_uid!=os.getuid() or stat.S_IMODE(st.st_mode)!=0o700:
        raise ValueError('Unsafe SSH registry directory')
    return path


class Registry:
    def __init__(self, state, workspace, home):
        self.home=pathlib.Path(home)
        self.directory=private_dir(private_dir(pathlib.Path(state)/'ssh-hosts')/checked_name(workspace))

    def path(self, alias): return self.directory/(checked_name(alias)+'.json')

    def get(self, alias):
        path=self.path(alias)
        try:
            fd=os.open(path,os.O_RDONLY|os.O_NOFOLLOW|os.O_NONBLOCK)
        except OSError: raise ValueError('Unknown SSH host in this workspace') from None
        try:
            st=os.fstat(fd)
            if not stat.S_ISREG(st.st_mode) or st.st_uid!=os.getuid() or stat.S_IMODE(st.st_mode)!=0o600 or st.st_size>8192:
                raise ValueError('Unsafe SSH host record')
            with os.fdopen(fd,encoding='utf-8') as f:
                fd=None; result=json.loads(f.read(8193))
        finally:
            if fd is not None:os.close(fd)
        if not isinstance(result,dict) or set(result)!=FIELDS or result.get('alias')!=alias: raise ValueError('Invalid SSH host record')
        try:
            ip=ipaddress.IPv4Address(result['address'])
            key,fp=key_info(result['host_key'])
            stamp=result['identity_stamp']
            valid=(str(ip)==result['address'] and not ip.is_unspecified and not ip.is_multicast and str(ip)!='255.255.255.255'
                   and type(result['port']) is int and 1<=result['port']<=65535 and isinstance(result['user'],str) and USER.fullmatch(result['user'])
                   and isinstance(result['identity'],str) and IDENTITY.fullmatch(result['identity']) and not result['identity'].endswith('.pub')
                   and isinstance(stamp,list) and len(stamp)==5 and all(type(v) is int for v in stamp)
                   and key==result['host_key'] and fp==result['fingerprint'])
        except (ValueError,KeyError,TypeError):valid=False
        if not valid:raise ValueError('Invalid SSH host record')
        return result

    def list(self):
        records=[]
        for path in sorted(self.directory.glob('*.json'))[:128]:
            try:
                record=self.get(path.stem)
                # Only selected public fields. No private key metadata or bytes.
                records.append({k:record[k] for k in ('alias','address','port','user','fingerprint','identity')})
            except (ValueError,KeyError,OSError):continue
        return records

    def add(self, record):
        revalidate(self.home,record)
        # Publishing via a no-replacement hardlink makes concurrent add requests atomic.
        target=self.path(record['alias'])
        if len(list(self.directory.glob('*.json')))>=128:raise ValueError('Workspace SSH host limit reached')
        tmp=self.directory/('.'+uuid.uuid4().hex+'.tmp')
        fd=os.open(tmp,os.O_CREAT|os.O_EXCL|os.O_WRONLY|os.O_NOFOLLOW,0o600)
        try:
            with os.fdopen(fd,'w',encoding='utf-8') as f:
                json.dump(record,f,ensure_ascii=True); f.flush(); os.fsync(f.fileno())
            try:os.link(tmp,target,follow_symlinks=False)
            except FileExistsError:raise ValueError('Host alias already exists; remove it before re-registering') from None
        finally:tmp.unlink(missing_ok=True)

    def remove(self, record):
        # Called under approval/registry lock; refuse stale replacement.
        if self.get(record['alias'])!=record:raise ValueError('Host changed before removal')
        self.path(record['alias']).unlink()


# Saved permissions cover one exact command or an explicitly described,
# versioned read-only operation. Bind to workspace and registration identity.
# The same-account host adapter is not an adversarial OS security boundary.
GRANT_ID = re.compile(r'[0-9a-f]{64}\Z')


# Built-in operation categories are an allowlist, never a command prefix.
# Widening a category requires a new version identifier and fresh consent.
DOCKER_STATUS_PROFILE = 'docker-container-status-v1'
HOST_STATUS_PROFILE = 'host-status-v1'
HOST_STATUS_COMMANDS = {('/usr/bin/uptime',),('/usr/bin/uptime','-p'),('/usr/bin/free','-h'),('/usr/bin/free','-m'),('/usr/bin/df','-h'),('/bin/df','-h')}
STATUS_TIMEOUT = 120
DOCKER_FILTER = re.compile(r'(?:name|id|status|health|ancestor|before|since)=[A-Za-z0-9_.:/@+^$-]{1,128}\Z')
DOCKER_FORMAT = re.compile(r'(?:table )?(?:(?:\{\{\.(?:ID|Names|Image|Status|State|RunningFor|CreatedAt|Ports|Networks)\}\})|[ ,:|/_-])+\Z')


def operation_scope(argv,timeout):
    # Classify only exact absolute executables. In particular, approving a
    # normal-account status check cannot grant sudo, and vice versa.
    if timeout>STATUS_TIMEOUT:return None
    elevated=argv[:2]==['/usr/bin/sudo','-n']
    args=argv[2:] if elevated else argv
    if tuple(args) in HOST_STATUS_COMMANDS:
        return {'operation':HOST_STATUS_PROFILE,'elevated':elevated,'timeout':STATUS_TIMEOUT}
    if args[:2]==['/usr/bin/docker','ps']:
        options=args[2:]
    elif args[:3] in (['/usr/bin/docker','container','ls'],['/usr/bin/docker','container','list'],['/usr/bin/docker','container','ps']):
        options=args[3:]
    else:return None
    i=0;seen=set()
    while i<len(options):
        flag,sep,value=options[i].partition('=')
        i+=1
        if flag in ('-a','--all','-q','--quiet','--no-trunc','-l','--latest'):
            if sep:return None
            if flag in ('-q','--quiet'):seen.add('quiet')
            continue
        if flag not in ('-f','--filter','--format','-n','--last'):
            return None
        if not sep:
            if i>=len(options):return None
            value=options[i];i+=1
        if flag in ('-f','--filter'):
            if not DOCKER_FILTER.fullmatch(value):return None
        elif flag=='--format':
            if flag in seen or not DOCKER_FORMAT.fullmatch(value) or '{{.' not in value:return None
            seen.add(flag)
        elif not re.fullmatch(r'[1-9][0-9]{0,2}|1000',value):
            return None
    # A default docker ps listing includes the COMMAND column, which may
    # contain secrets. Recurring permission requires explicit safe fields or
    # quiet IDs. The unmodified default remains an individually reviewed request.
    if not seen.intersection({'--format','quiet'}):return None
    return {'operation':DOCKER_STATUS_PROFILE,'elevated':elevated,'timeout':STATUS_TIMEOUT}


def operation_label(scope):
    label={DOCKER_STATUS_PROFILE:'Docker container status',HOST_STATUS_PROFILE:'Host status (uptime, memory, disk)'}.get(scope.get('operation'))
    if label is None or type(scope.get('elevated')) is not bool:
        raise ValueError('Unknown recurring operation category')
    return label+' · '+('administrator (sudo -n)' if scope['elevated'] else 'normal account')


def operation_example(scope):
    operation_label(scope)
    command=['/usr/bin/docker','ps','--format','{{.Names}} | {{.Status}}'] if scope['operation']==DOCKER_STATUS_PROFILE else ['/usr/bin/uptime']
    return (['/usr/bin/sudo','-n'] if scope['elevated'] else [])+command


def file_stamp(path):
    st=path.lstat()
    return [st.st_dev,st.st_ino,st.st_ctime_ns]


class CommandApprovals:
    def __init__(self,state,workspace,cwd,registry):
        self.workspace=checked_name(workspace)
        self.cwd=pathlib.Path(cwd)
        self.registry=registry
        self.directory=private_dir(private_dir(pathlib.Path(state)/'ssh-command-approvals')/self.workspace)

    def scope(self,record,argv,timeout):
        validate_argv(argv,timeout)
        if self.registry.get(record['alias'])!=record:
            raise ValueError('SSH registration changed; request again')
        revalidate(self.registry.home,record)
        # Directory ctime changes when workspaces receive ordinary files, so
        # bind workspace to its inode, and host registration to inode+ctime.
        st=self.cwd.lstat()
        if not stat.S_ISDIR(st.st_mode) or st.st_uid!=os.getuid():
            raise ValueError('Unsafe workspace')
        return {'workspace':self.workspace,'workspace_inode':[st.st_dev,st.st_ino],
                'remote':record,'registration':file_stamp(self.registry.path(record['alias'])),
                **(operation_scope(argv,timeout) or {'argv':argv,'timeout':timeout})}

    @staticmethod
    def key(scope):
        return hashlib.sha256(json.dumps(scope,sort_keys=True,separators=(',',':'),ensure_ascii=True).encode()).hexdigest()

    def read(self,key):
        if not GRANT_ID.fullmatch(key):raise ValueError('Invalid command approval ID')
        try:fd=os.open(self.directory/(key+'.json'),os.O_RDONLY|os.O_NOFOLLOW|os.O_NONBLOCK)
        except OSError:return None
        try:
            st=os.fstat(fd)
            if not stat.S_ISREG(st.st_mode) or st.st_uid!=os.getuid() or stat.S_IMODE(st.st_mode)!=0o600 or st.st_size>16384:
                return None
            with os.fdopen(fd,encoding='utf-8') as f:
                fd=None;data=json.loads(f.read(16385))
            if not isinstance(data,dict) or self.key(data)!=key or data.get('workspace')!=self.workspace:return None
            return data
        except (ValueError,TypeError,OSError):return None
        finally:
            if fd is not None:os.close(fd)

    def allows(self,scope):
        return self.read(self.key(scope))==scope

    def save(self,scope,argv,timeout):
        # Only called after the native dialog returns its explicit recurring choice.
        # Recompute scope before saving; do not persist permission for a changed target.
        if self.scope(scope['remote'],argv,timeout)!=scope:
            raise ValueError('SSH registration or workspace changed; request again')
        key=self.key(scope);target=self.directory/(key+'.json')
        if self.allows(scope):return key
        if len(list(self.directory.glob('*.json')))>=128:raise ValueError('Workspace recurring approval limit reached; revoke an old permission first')
        tmp=self.directory/('.'+uuid.uuid4().hex+'.tmp')
        fd=os.open(tmp,os.O_CREAT|os.O_EXCL|os.O_WRONLY|os.O_NOFOLLOW,0o600)
        try:
            with os.fdopen(fd,'w',encoding='utf-8') as f:
                json.dump(scope,f,ensure_ascii=True);f.flush();os.fsync(f.fileno())
            try:os.link(tmp,target,follow_symlinks=False)
            except FileExistsError:
                if not self.allows(scope):raise ValueError('Unsafe stored approval; revoke it before retrying')
        finally:tmp.unlink(missing_ok=True)
        return key

    def revoke(self,key):
        if not isinstance(key,str) or not GRANT_ID.fullmatch(key):raise ValueError('Invalid command approval ID')
        path=self.directory/(key+'.json')
        path.unlink(missing_ok=True)
        return {'id':key,'revoked':True}

    def list(self):
        grants=[]
        for path in sorted(self.directory.glob('*.json'))[:128]:
            try:
                data=self.read(path.stem)
                if not data:continue
                # Stale permissions remain revocable but can never match a new registration.
                profile='operation' in data
                if profile:
                    try:
                        argv=operation_example(data)
                        display={'operation':data['operation'],'elevated':data['elevated'],'command':operation_label(data)}
                    except (ValueError,KeyError,TypeError):
                        # A retired category cannot match a future command, but
                        # still appears so the user can revoke its stored grant.
                        argv=None
                        display={'operation':data.get('operation'),'command':'Inactive operation (unsupported version)'}
                else:
                    argv=data['argv']
                    display={'argv':argv,'command':json.dumps(argv,ensure_ascii=True)}
                try:active=argv is not None and self.scope(data['remote'],argv,data['timeout'])==data
                except (ValueError,OSError,KeyError,TypeError):active=False
                grants.append({'id':path.stem,'workspace':self.workspace,'alias':data['remote']['alias'],
                               'timeout':data['timeout'],'active':active,**display})
            except (ValueError,OSError,KeyError,TypeError):continue
        return grants


def validate_argv(argv, timeout):
    if type(timeout) is not int or not 1<=timeout<=600: raise ValueError('Timeout must be 1–600 seconds')
    if not isinstance(argv,list) or not 1<=len(argv)<=64 or any(not isinstance(x,str) or '\0' in x or any(ord(c)<32 or ord(c)==127 for c in x) for x in argv):
        raise ValueError('Remote command must be 1–64 printable, exact argv strings')
    if not argv[0] or argv[0].startswith('-') or len(json.dumps(argv,ensure_ascii=True))>1800:
        raise ValueError('Invalid remote command or approval display would be too long')
    return argv


def approval_text(kind, workspace, record, argv, timeout):
    target=f"{record['user']}@{record['address']}:{record['port']}"
    shared=(f"Workspace: {workspace}\nServer: {record['alias']}\nConnection: {target}\n"
            f"Server identity (pinned fingerprint): {record['fingerprint']}\n"
            f"SSH key on this Mac: ~/.ssh/{record['identity']}\n\n")
    if kind=='ssh_host_add':
        return ("An AI agent would like to add a server to this workspace. Is that OK?\n\n"
                +shared+"Verify the fingerprint independently before approving. "
                "Adding the server only saves its connection details. It does not connect or allow future commands.")
    if kind=='ssh_host_remove':
        return ("An AI agent would like to remove this saved server. Is that OK?\n\n"
                +shared+"Removing this server blocks future requests. Commands already running remotely may continue. "
                "Its recurring command approvals become invalid. No remote connection is made.")
    op=operation_scope(argv,timeout)
    if op:
        details=("List all containers with supported status filters and explicit safe output fields or IDs; names, filters and formats may vary. No deploy, exec, inspect, restart, or arbitrary flags. " if op['operation']==DOCKER_STATUS_PROFILE else
                 "Read uptime, memory usage and filesystem capacity using the listed read-only commands. No arbitrary paths, scripts or service changes. ")
        recurring_text=(f"Always allow remembers {operation_label(op)} on this workspace and pinned server, for up to {STATUS_TIMEOUT} seconds per request until revoked. "+details+"Changing the privilege level requires a new approval. ")
    else:
        recurring_text="Always allow saves permission for this exact command, workspace, server, SSH identity and time limit until you revoke it. It may run again even if remote data changes. Only save well-understood commands; avoid commands that use secrets or run mutable scripts. "

    return ("An AI agent would like to run a command on this server. Is that OK?\n\n"
            +shared+"Command and arguments:\n"+json.dumps(argv,ensure_ascii=True)
            +f"\n\nWhat happens next: this command runs with the remote account's permissions "
             f"(no remote filesystem sandbox) for up to {timeout} seconds. Run once permits only this command. "
             +recurring_text+"No local shell, forwarding or network access for other tools. "
             "Cancelling closes SSH; remote work may continue. Output is saved locally. "
             "Only allow it if you recognise the request.")


def ssh_invocation(home, record, argv, timeout, logs, system_paths):
    revalidate(home,record); validate_argv(argv,timeout)
    identity,_=identity_file(home,record['identity'])
    known=pathlib.Path(logs)/'ssh-known-hosts'
    # Pin only this key to a synthetic exact alias. No global SSH configuration is read.
    alias='cell-pinned'
    fd=os.open(known,os.O_CREAT|os.O_EXCL|os.O_WRONLY|os.O_NOFOLLOW,0o600)
    with os.fdopen(fd,'w',encoding='utf-8') as f:f.write(alias+' '+record['host_key']+'\n')
    known=known.resolve()
    opts={'BatchMode':'yes','StrictHostKeyChecking':'yes','UserKnownHostsFile':str(known),
          'GlobalKnownHostsFile':'/dev/null','HostKeyAlias':alias,'CheckHostIP':'no','UpdateHostKeys':'no',
          'IdentitiesOnly':'yes','IdentityAgent':'none','IdentityFile':str(identity),'CertificateFile':'none',
          'PreferredAuthentications':'publickey','PasswordAuthentication':'no','KbdInteractiveAuthentication':'no',
          'ForwardAgent':'no','ForwardX11':'no','ClearAllForwardings':'yes','PermitLocalCommand':'no',
          'ProxyCommand':'none','ProxyJump':'none','ControlMaster':'no','ControlPath':'none',
          'ConnectTimeout':str(min(timeout,10)),'ServerAliveInterval':'10','ServerAliveCountMax':'2',
          'CanonicalizeHostname':'no','LogLevel':'ERROR','EscapeChar':'none','StdinNull':'yes',
          'GSSAPIAuthentication':'no','RequestTTY':'no'}
    command=['/usr/bin/ssh','-F','/dev/null','-T','-4','-p',str(record['port']),'-l',record['user']]
    for option,value in opts.items():command+=['-o',option+'='+value]
    # SSH passes one command string to the remote POSIX shell. Quote each argv
    # exactly once; user-controlled strings never form a local shell command.
    command += ['--',record['address'],shlex.join(argv)]
    lit=lambda p:json.dumps(str(p),ensure_ascii=False)
    reads=' '.join('(subpath '+lit(p)+')' for p in system_paths)
    fixed=' '.join('(literal '+lit(p)+')' for p in (identity,known,'/','/dev/null','/dev/urandom','/dev/random','/private/etc/hosts','/private/etc/localtime','/private/etc/passwd','/private/etc/group'))
    # Seatbelt supports port filters, not arbitrary numeric IP filters. The
    # fixed OpenSSH argv (literal approved address and no proxy) binds the IP;
    # the sandbox allows outbound connections only on the approved port.
    remote=('localhost' if ipaddress.IPv4Address(record['address']).is_loopback else '*')+':'+str(record['port'])
    profile=f'''(version 1)
(deny default)
(allow process-exec (literal "/usr/bin/ssh"))
(allow process-info* (target self))
(allow sysctl-read)
(allow file-read* {reads} {fixed})
(allow file-read-metadata)
(allow file-map-executable {reads})
(allow file-write* (literal "/dev/null"))
(allow network-outbound (remote ip {lit(remote)}))
(allow mach-lookup (global-name "com.apple.system.logger") (global-name "com.apple.logd") (global-name "com.apple.system.notification_center") (global-name "com.apple.system.opendirectoryd.libinfo") (global-name "com.apple.system.opendirectoryd.api") (global-name "com.apple.system.opendirectoryd.membership"))
'''
    return ['/usr/bin/sandbox-exec','-p',profile,*command]
