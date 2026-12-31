"""Approval/registry and actual authenticated loopback SSH checks. No real host or user key."""
import importlib.machinery, importlib.util, json, os, pathlib, select, socket, subprocess, tempfile, time, unittest, threading
from unittest.mock import patch
ROOT=pathlib.Path(__file__).resolve().parents[1]
loader=importlib.machinery.SourceFileLoader('cell_remote_test', str(ROOT/'bin/cell'))
spec=importlib.util.spec_from_loader(loader.name,loader); cell=importlib.util.module_from_spec(spec);loader.exec_module(cell)
ssh=cell.ssh_support

class SSHTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory(prefix='cell-ssh-',dir='/tmp');self.addCleanup(self.tmp.cleanup)
        self.root=pathlib.Path(self.tmp.name);self.home=self.root/'home';self.home.mkdir(mode=0o700)
        self.sshdir=self.home/'.ssh';self.sshdir.mkdir(mode=0o700)
        self.client=self.sshdir/'fixture_key';self.host=self.root/'host'
        for p in (self.client,self.host):subprocess.run(['/usr/bin/ssh-keygen','-q','-t','ed25519','-N','','-f',str(p)],check=True)
        self.host_key=' '.join((self.root/'host.pub').read_text().split()[:2]);self.user=subprocess.check_output(['/usr/bin/id','-un'],text=True).strip()
        self.patcher=patch.multiple(cell,STATE=self.root/'state',JOBS=self.root/'state/jobs',WORKSPACES=self.root/'workspaces',SSH_HOME=self.home)
        self.patcher.start();self.addCleanup(self.patcher.stop)
        self.notify=patch.object(cell,'notify_approval');self.notify.start();self.addCleanup(self.notify.stop)
        for n in ('alpha','beta'):cell.workspace(n,True)

    def submit(self,func,*args,**kwargs):
        with patch.object(cell.subprocess,'Popen'):
            return func(*args,**kwargs)['id']

    def work(self,job,approved=True):
        with patch.object(cell,'approved_message',return_value=approved) as approval:
            cell.worker(job)
        return cell.get_status(job),approval

    def add(self,port=2222,approved=True):
        job=self.submit(cell.ssh_host_add,'alpha','fixture','127.0.0.1',port,self.user,self.host_key,'fixture_key')
        return self.work(job,approved)

    def server(self):
        # Bind only loopback; test key and known host are generated locally and removed after test.
        with socket.socket() as s:s.bind(('127.0.0.1',0));port=s.getsockname()[1]
        auth=self.root/'authorized_keys';auth.write_text((self.sshdir/'fixture_key.pub').read_text());auth.chmod(0o600)
        remote=self.root/'remote.py';remote.write_text(f'''#!/usr/bin/python3\nimport os,pathlib,shlex,sys\nargs=shlex.split(os.environ["SSH_ORIGINAL_COMMAND"])\nif args[0] not in ("/bin/echo","/usr/bin/false","/bin/sleep"):\n print("fixture rejects command",file=sys.stderr);sys.exit(9)\nif args[0]=="/bin/sleep": pathlib.Path({str(self.root/'remote-started')!r}).write_text("started")\nos.execv(args[0],args)\n''');remote.chmod(0o700)
        cfg=self.root/'sshd_config';cfg.write_text(f'''Port {port}\nListenAddress 127.0.0.1\nHostKey {self.host}\nPidFile {self.root}/sshd.pid\nAuthorizedKeysFile {auth}\nStrictModes no\nPasswordAuthentication no\nKbdInteractiveAuthentication no\nPubkeyAuthentication yes\nAuthenticationMethods publickey\nPermitRootLogin no\nUsePAM no\nAllowUsers {self.user}\nDisableForwarding yes\nPermitUserEnvironment no\nPermitTTY no\nForceCommand /usr/bin/python3 {remote}\n''')
        subprocess.run(['/usr/sbin/sshd','-t','-f',str(cfg)],check=True)
        log=open(self.root/'sshd.log','wb');proc=subprocess.Popen(['/usr/sbin/sshd','-D','-e','-f',str(cfg)],stdout=log,stderr=log,start_new_session=True)
        def stop():
            if proc.poll() is None:proc.terminate();proc.wait(timeout=3)
            log.close()
        self.addCleanup(stop);time.sleep(.25)
        self.assertIsNone(proc.poll(),(self.root/'sshd.log').read_text())
        return port

    def test_host_registration_denied_no_connection_and_workspace_isolation(self):
        result,approval=self.add(approved=False)
        self.assertEqual(result['state'],'denied');self.assertEqual(cell.ssh_hosts('alpha'),[])
        self.assertIn('Verify the fingerprint independently',approval.call_args.args[0]);self.assertEqual(approval.call_args.args[2],'Add host')
        self.assertIn('does not connect or allow future commands',approval.call_args.args[0])
        self.assertIn('Server: fixture',approval.call_args.args[0])
        self.assertIn('~/.ssh/fixture_key',approval.call_args.args[0])
        result,approval=self.add()
        self.assertEqual(result['state'],'completed');self.assertIn('no connection made',result['stdout'])
        self.assertEqual(len(cell.ssh_hosts('alpha')),1);self.assertEqual(cell.ssh_hosts('beta'),[])
        self.assertNotIn('host_key',cell.ssh_hosts('alpha')[0]);self.assertNotIn('identity_stamp',cell.ssh_hosts('alpha')[0])
        with self.assertRaises(ValueError):cell.ssh_start('beta','fixture',['/bin/echo','no'])
        with self.assertRaises(ValueError):self.add()
        remove=self.submit(cell.ssh_host_remove,'alpha','fixture');self.assertEqual(self.work(remove,False)[0]['state'],'denied')
        self.assertEqual(len(cell.ssh_hosts('alpha')),1)
        remove=self.submit(cell.ssh_host_remove,'alpha','fixture');self.assertEqual(self.work(remove)[0]['state'],'completed')
        self.assertEqual(cell.ssh_hosts('alpha'),[])

    def test_known_hosts_lookup_is_local_exact_and_no_unrelated_entries(self):
        path=self.sshdir/'known_hosts';different=' '.join((self.sshdir/'fixture_key.pub').read_text().split()[:2])
        path.write_text('[127.0.0.1]:2222 '+self.host_key+'\n'+'unrelated.example '+different+'\n'+'@revoked [127.0.0.1]:2222 '+different+'\n')
        found=cell.ssh_known_host_keys('alpha','127.0.0.1',2222)
        self.assertEqual(len(found),1);self.assertEqual(found[0]['host_key'],self.host_key)
        self.assertEqual(cell.ssh_known_host_keys('alpha','127.0.0.1',22),[])
        self.assertNotIn(different,str(found))
        with path.open('a') as f:f.write('@revoked [127.0.0.1]:2222 '+self.host_key+'\n')
        self.assertEqual(cell.ssh_known_host_keys('alpha','127.0.0.1',2222),[])
        with self.assertRaises(ValueError):cell.ssh_known_host_keys('alpha','127.0.0.1',2222,'-F')
        self.assertEqual(cell.ssh_hosts('alpha'),[])

    def test_invalid_inputs_and_stale_registration(self):
        for changes in ({'address':'example.org'},{'address':'127.0.0.1 -oProxyCommand=evil'},{'port':0},{'user':'-oProxyCommand=x'}, {'identity':'../escape'},{'identity':'fixture_key.pub'},{'host_key':'ssh-ed25519 not-a-key'},{'alias':'../beta'}):
            args=dict(alias='fixture',address='127.0.0.1',port=22,user=self.user,host_key=self.host_key,identity='fixture_key');args.update(changes)
            with self.assertRaises(ValueError):cell.ssh_host_add('alpha',**args)
        self.add()
        for argv in ([],['-oProxyCommand=x'],['/bin/echo','a\nb']):
            with self.assertRaises(ValueError):cell.ssh_start('alpha','fixture',argv)
        job=self.submit(cell.ssh_start,'alpha','fixture',['/bin/echo','never'])
        remove=self.submit(cell.ssh_host_remove,'alpha','fixture');self.work(remove)
        with patch.object(cell,'capture_process') as run:
            r,a=self.work(job);self.assertEqual(r['state'],'failed');run.assert_not_called();a.assert_not_called()

    def test_real_ssh_pinned_key_approval_and_quoted_argv(self):
        port=self.server();self.add(port)
        argv=['/bin/echo','safe; touch SHOULD_NOT_EXIST','spaces here',"quote'and$variable"]
        deny=self.submit(cell.ssh_start,'alpha','fixture',argv,5)
        with patch.object(cell,'capture_process') as run:
            r,a=self.work(deny,False);self.assertEqual(r['state'],'denied');run.assert_not_called()
        job=self.submit(cell.ssh_start,'alpha','fixture',argv,5)
        r,a=self.work(job);self.assertEqual(r['state'],'completed',r)
        self.assertEqual(r['stdout'], ' '.join(argv[1:])+'\n');self.assertEqual(r['exit_code'],0)
        self.assertIn(f'{self.user}@127.0.0.1:{port}',a.call_args.args[0]);self.assertIn('no remote filesystem sandbox',a.call_args.args[0]);self.assertEqual(a.call_args.args[2],'Run once')
        self.assertIn(json.dumps(argv,ensure_ascii=True),a.call_args.args[0])
        self.assertIn('Server: fixture',a.call_args.args[0])
        self.assertIn('only this command',a.call_args.args[0])
        self.assertIn('remote work may continue',a.call_args.args[0])
        failure=self.submit(cell.ssh_start,'alpha','fixture',['/usr/bin/false'],5)
        self.assertEqual(self.work(failure)[0]['exit_code'],1)
        stop=self.submit(cell.ssh_start,'alpha','fixture',['/bin/sleep','5'],1)
        timeout=self.work(stop)[0];self.assertEqual(timeout['state'],'timed_out');self.assertTrue(timeout['remote_completion_unknown'])
        # Wrong pinned host key (use the client public key as an intentionally wrong host key).
        remove=self.submit(cell.ssh_host_remove,'alpha','fixture');self.work(remove)
        original=self.host_key;self.host_key=' '.join((self.sshdir/'fixture_key.pub').read_text().split()[:2]);self.add(port);self.host_key=original
        wrong=self.submit(cell.ssh_start,'alpha','fixture',['/bin/echo','not executed'],5)
        failed=self.work(wrong)[0];self.assertEqual(failed['state'],'failed');self.assertNotIn('not executed',failed['stdout']);self.assertIn('Host key verification failed',failed['stderr']);self.assertTrue(failed['remote_completion_unknown'])

    def test_recurring_approval_is_exact_revocable_and_bound_to_registration(self):
        port=self.server();self.add(port)
        argv=['/bin/echo','status only']
        def request(args=argv,seconds=5,decision=False):
            job=self.submit(cell.ssh_start,'alpha','fixture',args,seconds)
            return self.work(job,decision)
        r,a=request(decision=True)
        self.assertEqual(r['state'],'completed');self.assertEqual(r['approval_source'],'run_once')
        grants=cell.ssh_command_approvals('alpha')
        self.assertEqual(grants.list(),[])
        r,a=request(decision='always')
        self.assertEqual(r['state'],'completed',r);self.assertEqual(r['approval_source'],'saved')
        self.assertTrue(a.call_args.kwargs['recurring'])
        self.assertIn('Always allow saves permission for this exact command',a.call_args.args[0])
        [grant]=grants.list();self.assertTrue(grant['active']);self.assertEqual(grant['argv'],argv)
        self.assertEqual((grants.directory/(grant['id']+'.json')).stat().st_mode&0o777,0o600)
        r,a=request()
        self.assertEqual(r['state'],'completed');self.assertEqual(r['stdout'],'status only\n');a.assert_not_called()
        r,a=request(['/bin/echo','changed'])
        self.assertEqual(r['state'],'denied');a.assert_called_once()
        r,a=request(seconds=6)
        self.assertEqual(r['state'],'denied');a.assert_called_once()
        self.assertEqual(cell.ssh_command_approvals('beta').list(),[])
        # Removing and re-adding even the exact same host requires consent again.
        remove=self.submit(cell.ssh_host_remove,'alpha','fixture');self.work(remove)
        self.add(port)
        self.assertFalse(grants.list()[0]['active'])
        r,a=request()
        self.assertEqual(r['state'],'denied');a.assert_called_once()
        r,a=request(decision='always');self.assertEqual(r['state'],'completed')
        for permission in grants.list():grants.revoke(permission['id'])
        r,a=request()
        self.assertEqual(r['state'],'denied');a.assert_called_once()
        self.assertEqual(grants.list(),[])

    def test_docker_status_category_allows_filters_and_formats_not_privilege_or_mutation(self):
        self.add()
        first=['/usr/bin/docker','ps','--filter','name=synced','--format','{{.Names}} | {{.Image}} | {{.Status}}']
        variants=[['/usr/bin/docker','ps','--format','{{.Names}} | {{.Status}}'],
                  ['/usr/bin/docker','ps','-a','--filter=status=running','--format','table {{.Names}} | {{.Status}}'],
                  ['/usr/bin/docker','container','ls','-q','-f','name=other']]
        sudo=lambda command: ['/usr/bin/sudo','-n']+command
        completed=dict(state='completed',exit_code=0,elapsed_ms=1,bytes={'stdout':0,'stderr':0},truncated=False)
        def request(argv,decision=False,timeout=30):
            job=self.submit(cell.ssh_start,'alpha','fixture',argv,timeout)
            with patch.object(cell,'capture_process',return_value=completed.copy()) as run:
                result,approval=self.work(job,decision)
            return result,approval,run
        r,a,run=request(first,'always')
        self.assertEqual(r['state'],'completed');self.assertEqual(r['approval_source'],'saved')
        msg=a.call_args.args[0];self.assertIn('Docker container status · normal account',msg)
        self.assertIn('List all containers',msg)
        self.assertIn('Changing the privilege level requires a new approval',msg)
        [grant]=cell.ssh_command_approvals('alpha').list()
        self.assertEqual(grant['operation'],ssh.DOCKER_STATUS_PROFILE);self.assertFalse(grant['elevated'])
        self.assertNotIn('argv',grant);self.assertIn('normal account',grant['command'])
        for argv in variants:
            r,a,run=request(argv,timeout=120)
            self.assertEqual(r['state'],'completed',argv);a.assert_not_called();run.assert_called_once()
        for argv,timeout in [(sudo(first),30),(['/usr/bin/docker','inspect','x'],30),
                             (['/usr/bin/docker','restart','x'],30),(variants[0],121),
                             (['/usr/bin/docker','ps','--format','{{json .}}'],30),
                             (['/usr/bin/docker','ps','--filter','label=secret'],30)]:
            r,a,run=request(argv,timeout=timeout)
            self.assertEqual(r['state'],'denied',argv);a.assert_called_once();run.assert_not_called()
        r,a,run=request(sudo(first),'always')
        self.assertEqual(r['state'],'completed');self.assertIn('administrator (sudo -n)',a.call_args.args[0])
        for argv in variants:
            r,a,run=request(sudo(argv),timeout=120)
            self.assertEqual(r['state'],'completed');a.assert_not_called();run.assert_called_once()
        grants=cell.ssh_command_approvals('alpha')
        self.assertEqual(len(grants.list()),2)
        grants.revoke(next(g['id'] for g in grants.list() if g['elevated']))
        r,a,run=request(sudo(variants[0]));self.assertEqual(r['state'],'denied');a.assert_called_once();run.assert_not_called()
        r,a,run=request(variants[0]);self.assertEqual(r['state'],'completed');a.assert_not_called()

    def test_operation_classifier_has_strict_argv_allowlist(self):
        docker=['/usr/bin/docker','ps']
        safe=[docker+['-q'],docker+['--all','--no-trunc','--format','{{.Names}}'],docker+['--filter=name=foo-bar','--format={{.Names}}'],
              ['/usr/bin/sudo','-n']+docker+['-n','10','--quiet'],['/usr/bin/docker','container','list','-q']]
        for argv in safe:
            self.assertEqual(ssh.operation_scope(argv,120)['operation'],ssh.DOCKER_STATUS_PROFILE,argv)
        unsafe=[docker,docker+['--no-trunc'],['docker','ps'],['/bin/sh','-c','/usr/bin/docker ps'],
                ['/usr/bin/env','DOCKER_HOST=tcp://elsewhere','/usr/bin/docker','ps'],
                ['/usr/bin/sudo','-n','-u','root']+docker,['/usr/bin/docker','--host','tcp://elsewhere','ps'],
                docker+['--filter','name=x','--host','tcp://elsewhere'],
                docker+['--format','{{.Labels}}'],docker+['--format','{{.Command}}'],
                docker+['--format','{{printf "%s" .}}'],docker+['--format','{{.Names}};id'],
                docker+['--filter','name=foo;rm'],docker+['--filter','label=password'],
                docker+['--format','{{.Names}}','--format','{{.Status}}'],
                docker+['--filter','--all'],docker+['--last','1001'],docker+['--all=false'],
                ['/usr/bin/docker','container','exec','foo','id'],['/usr/bin/docker','system','prune'],
                ['/usr/bin/df','-h','/secret'],['/usr/bin/free','-s','1']]
        for argv in unsafe:self.assertIsNone(ssh.operation_scope(argv,30),argv)
        self.assertIsNone(ssh.operation_scope(docker+['-q'],121))
        for argv in (['/usr/bin/uptime'],['/usr/bin/free','-h'],['/usr/bin/df','-h']):
            self.assertEqual(ssh.operation_scope(argv,30)['operation'],ssh.HOST_STATUS_PROFILE)
        self.assertNotEqual(ssh.operation_scope(docker+['-q'],30),ssh.operation_scope(['/usr/bin/uptime'],30))

    def test_revocation_after_saved_permission_lookup_prevents_dispatch(self):
        port=self.server();self.add(port)
        argv=['/bin/echo','safe']
        first=self.submit(cell.ssh_start,'alpha','fixture',argv,5)
        self.assertEqual(self.work(first,'always')[0]['state'],'completed')
        grants=cell.ssh_command_approvals('alpha');[grant]=grants.list()
        job=self.submit(cell.ssh_start,'alpha','fixture',argv,5)
        invoke=ssh.ssh_invocation
        def revoke_before_dispatch(*args,**kwargs):
            command=invoke(*args,**kwargs)
            grants.revoke(grant['id'])
            return command
        with patch.object(ssh,'ssh_invocation',side_effect=revoke_before_dispatch), patch.object(cell,'capture_process') as run:
            r,a=self.work(job)
            self.assertEqual(r['state'],'denied');run.assert_not_called();a.assert_not_called()

    def test_malformed_recurring_grant_fails_closed(self):
        self.add()
        grants=cell.ssh_command_approvals('alpha')
        record=cell.ssh_registry('alpha').get('fixture')
        scope=grants.scope(record,['/bin/echo','safe'],5)
        path=grants.directory/(grants.key(scope)+'.json')
        path.write_text(json.dumps(scope));path.chmod(0o644)
        self.assertFalse(grants.allows(scope))
        path.chmod(0o600);path.write_text('invalid')
        self.assertFalse(grants.allows(scope))
        path.unlink();path.symlink_to(self.root/'host.pub')
        self.assertFalse(grants.allows(scope))
        self.assertEqual(grants.list(),[])
        with self.assertRaises(ValueError):grants.revoke('../host')

    def wait_for_remote_run(self, timeout=6):
        deadline=time.monotonic()+timeout
        while time.monotonic()<deadline:
            if (self.root/"remote-started").exists():return
            time.sleep(.04)
        self.fail("Isolated OpenSSH fixture never entered the remote command")

    def test_real_running_ssh_cancellation_reports_uncertain_completion(self):
        port=self.server(); self.add(port)
        job=self.submit(cell.ssh_start,"alpha","fixture",["/bin/sleep","4"],8)
        thread=threading.Thread(target=cell.worker,args=(job,))
        with patch.object(cell,"approved_message",return_value=True):
            try:
                thread.start()
                self.wait_for_remote_run()
                self.assertEqual(cell.get_status(job)["state"],"running")
                self.assertTrue(cell.cancel(job)["cancel_requested"])
                thread.join(6)
            finally:
                if thread.is_alive():
                    cell.cancel(job);thread.join(8)
        self.assertFalse(thread.is_alive())
        result=cell.get_status(job)
        self.assertEqual(result["state"],"cancelled",result)
        self.assertTrue(result["remote_completion_unknown"])
        self.assertFalse((cell.STATE/"active-jobs"/job).exists())

    def test_real_transport_drop_during_remote_command_does_not_retry(self):
        # A loopback-only byte relay lets the test sever an authenticated SSH
        # connection after observing the fixture begin its remote command,
        # without killing an unrelated process or depending on any real host.
        upstream_port=self.server()
        relay=socket.socket()
        relay.bind(("127.0.0.1",0));relay.listen(1);relay.settimeout(6)
        port=relay.getsockname()[1]
        stop=threading.Event(); connections=[]; errors=[]
        def forward():
            try:
                with relay:
                    client,_=relay.accept()
                    connections.append(1)
                    with client, socket.create_connection(("127.0.0.1",upstream_port),timeout=3) as server:
                        client.settimeout(2);server.settimeout(2)
                        while not stop.is_set():
                            readable,_,_=select.select([client,server],[],[],.05)
                            for src in readable:
                                block=src.recv(65536)
                                if not block:return
                                dst=server if src is client else client
                                dst.sendall(block)
            except OSError as exc:
                if not stop.is_set():errors.append(str(exc))
        proxy=threading.Thread(target=forward)
        proxy.start()
        job=None;thread=None
        try:
            self.add(port)
            job=self.submit(cell.ssh_start,"alpha","fixture",["/bin/sleep","4"],8)
            thread=threading.Thread(target=cell.worker,args=(job,))
            with patch.object(cell,"approved_message",return_value=True):
                thread.start()
                self.wait_for_remote_run()
                self.assertEqual(cell.get_status(job)["state"],"running")
                stop.set()  # closes both sockets; the server-side work is not assumed stopped
                proxy.join(4)
                thread.join(6)
            self.assertFalse(proxy.is_alive());self.assertFalse(thread.is_alive())
            self.assertEqual(errors,[])
            result=cell.get_status(job)
            self.assertEqual(result["state"],"failed",result)
            self.assertEqual(result["exit_code"],255)
            self.assertTrue(result["remote_completion_unknown"])
            with patch.object(cell,"approved_message") as approval, patch.object(cell,"capture_process") as run:
                cell.worker(job)
                approval.assert_not_called();run.assert_not_called()
            self.assertEqual(connections,[1])
        finally:
            stop.set()
            if thread is not None and thread.is_alive(): cell.cancel(job);thread.join(10)
            proxy.join(7)

if __name__=='__main__':unittest.main()
