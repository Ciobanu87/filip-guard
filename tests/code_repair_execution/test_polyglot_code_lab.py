"""Real jailed runtimes. Missing PHP is explicit locally and fatal when required.

Set FG_POLYGLOT_REQUIRE_PHP=1 in the dedicated CI job after installing PHP.
No test substitutes Python or a mocked interpreter for JavaScript/PHP execution.
"""
import os
from pathlib import Path
import shutil
import tempfile
import unittest
from unittest.mock import patch

from isolated_code_adapter import SandboxUnavailable
from polyglot_code_lab import PolyglotSandbox


class PolyglotNodeTests(unittest.TestCase):
    def test_real_node_json_function_and_independent_error_type(self):
        sandbox=PolyglotSandbox()
        self.assertEqual(sandbox.call('javascript','module.exports.sum=(a,b)=>a+b','sum',[2,3]),
                         {'sandbox_status':'completed','returned':5})
        result=sandbox.call('javascript','module.exports.fail=()=>{throw new TypeError("synthetic")}', 'fail')
        self.assertEqual(result,{'sandbox_status':'completed','error_type':'TypeError'})

    def test_node_permissions_deny_worker_and_child_process(self):
        sandbox=PolyglotSandbox()
        for statement in (
            'new (require("worker_threads").Worker)("while(true){}",{eval:true})',
            'require("child_process").execFileSync("/runtime",["-e","process.stdout.write(1)"])',
        ):
            source='module.exports.attempt=()=>{try{'+statement+';return "unsafe-success"}catch(error){return error.code}}'
            self.assertEqual(sandbox.call('javascript',source,'attempt')['returned'],'ERR_ACCESS_DENIED')

    def test_host_files_environment_and_source_mutation_are_unavailable(self):
        with tempfile.TemporaryDirectory() as directory:
            canary=Path(directory)/'private';canary.write_text('private-host-value')
            source=('module.exports.inspect=()=>{let result=[];'
                    'for(const path of ['+repr(str(canary))+',"/work/site_logic.cjs"]) {'
                    'try {require("fs").writeFileSync(path,"changed");result.push("unsafe-success")} '
                    'catch(error){result.push(error.code)}}'
                    'result.push(process.env.FG_POLYGLOT_CANARY || null);return result}')
            with patch.dict(os.environ,{'FG_POLYGLOT_CANARY':'private-host-value'}):
                result=PolyglotSandbox().call('javascript',source,'inspect')['returned']
            self.assertEqual(result,['ERR_ACCESS_DENIED','ERR_ACCESS_DENIED',None])
            self.assertEqual(canary.read_text(),'private-host-value')

    def test_node_network_native_binding_cannot_bypass_permissions(self):
        source='''module.exports.attempt=()=>{
try {
 const {TCP,constants}=process.binding('tcp_wrap');
 const handle=new TCP(constants.SOCKET);
 const status=handle.bind('127.0.0.1',0);handle.close();return status;
} catch(error) {return error.code;}
};'''
        result=PolyglotSandbox().call('javascript',source,'attempt')['returned']
        # Native binding is denied by Node permissions. If a supported future
        # runtime permits the binding, seccomp must still return a failure code.
        self.assertTrue(result=='ERR_ACCESS_DENIED' or type(result) is int and result<0)

    def test_node_wall_deadline_and_output_bound(self):
        result=PolyglotSandbox(seconds=1).call('javascript','module.exports.hang=()=>{while(true){}}','hang')
        self.assertEqual(result,{'sandbox_status':'timeout'})
        with self.assertRaises(ValueError):
            PolyglotSandbox().call('javascript','module.exports.huge=()=>"x".repeat(70000)','huge')

    def test_async_return_and_rejection_are_executed_not_reported_as_sync_success(self):
        sandbox=PolyglotSandbox()
        result=sandbox.call('javascript','module.exports.run=async()=>{await Promise.resolve();return 7}','run')
        self.assertEqual(result,{'sandbox_status':'completed','returned':7})
        result=sandbox.call('javascript','module.exports.run=async()=>{await Promise.resolve();throw new TypeError("synthetic")}','run')
        self.assertEqual(result,{'sandbox_status':'completed','error_type':'TypeError'})

    def test_unsettled_promise_is_killed_by_existing_parent_deadline(self):
        result=PolyglotSandbox(seconds=1).call('javascript','module.exports.run=()=>new Promise(()=>{})','run')
        self.assertEqual(result,{'sandbox_status':'timeout'})

    def test_missing_runtime_and_namespace_never_fall_back(self):
        sandbox=PolyglotSandbox(runtimes={'javascript':'/definitely-absent-runtime'})
        self.assertFalse(sandbox.runtime_availability()['javascript'])
        with self.assertRaises(SandboxUnavailable):sandbox.call('javascript','module.exports.x=()=>1','x')
        with patch('polyglot_code_lab.shutil.which',return_value=None):
            with self.assertRaises(SandboxUnavailable):PolyglotSandbox().call('javascript','module.exports.x=()=>1','x')


class PolyglotPHPTests(unittest.TestCase):
    def setUp(self):
        if not PolyglotSandbox().runtime_availability()['php']:
            if os.environ.get('FG_POLYGLOT_REQUIRE_PHP')=='1':
                self.fail('Required PHP runtime is missing; no alternative interpreter is admitted')
            self.skipTest('PHP runtime not installed locally; required PHP CI must set FG_POLYGLOT_REQUIRE_PHP=1')

    def test_real_php_json_function_and_error_type(self):
        self.assertEqual(PolyglotSandbox().call('php','<?php function add($a,$b){return $a+$b;}','add',[2,3]),
                         {'sandbox_status':'completed','returned':5})
        result=PolyglotSandbox().call('php','<?php function fail(){throw new TypeError("synthetic");}','fail')
        self.assertEqual(result['error_type'],'TypeError')

    def test_php_cannot_spawn_shell_or_read_host_files(self):
        result=PolyglotSandbox().call('php','<?php function attempt(){return shell_exec("echo unsafe");}','attempt')
        self.assertEqual(result['error_type'],'Error')
        source='<?php function inspect(){return array(file_exists("/workspace"),getenv("FG_POLYGLOT_CANARY"));}'
        with patch.dict(os.environ,{'FG_POLYGLOT_CANARY':'private-host-value'}):
            self.assertEqual(PolyglotSandbox().call('php',source,'inspect')['returned'],[False,False])

    def test_php_socket_calls_are_denied(self):
        source='<?php function attempt(){return @fsockopen("127.0.0.1",1)===false;}'
        self.assertIs(PolyglotSandbox().call('php',source,'attempt')['returned'],True)
