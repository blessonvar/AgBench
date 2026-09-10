"""隔离验证 Raman bridge revision,不接触 canonical workload 或 Agent 服务."""

import argparse
from datetime import UTC, datetime
import hashlib
import json
from pathlib import Path
import re
import subprocess
import time
import uuid


ROOT = Path('/home/yzh/code/effbench/results/raman-network-validation-20260909-r1')
IMAGE_TAG = 'effbench/tb2-raman-fitting:dev'
IMAGE_ID = 'sha256:52279afe7f5985e6dd326e4bfe1abda8524cca92e4949835c4d9acedd30eaac9'
REVISION = 'raman-runtime-network-v1'


def utc():
    return datetime.now(UTC).isoformat()


def write(path, document):
    with path.open('x', encoding='utf-8') as stream:
        json.dump(document, stream, indent=2, ensure_ascii=False)
        stream.write('\n')


def hashes(source):
    """按批准的独立 source 快照记录内容,不跟随 symlink 或读取 generated caches."""
    result = {}
    for path in sorted(source.rglob('*')):
        if '__pycache__' in path.parts:
            continue
        if path.is_symlink():
            raise ValueError(f'symlink in source: {path}')
        if path.is_file():
            result[path.relative_to(source).as_posix()] = hashlib.sha256(path.read_bytes()).hexdigest()
    return result


def call(args, directory, name, timeout=120, check=True):
    """独占保存命令和输出,timeout 由 caller 进入本次 container cleanup."""
    started = utc()
    before = time.monotonic()
    print(json.dumps({'step': str(directory.relative_to(ROOT)) + '/' + name,
                      'started_at': started}), flush=True)
    try:
        completed = subprocess.run(args, capture_output=True, text=True, timeout=timeout, cwd=ROOT)
    except subprocess.TimeoutExpired as error:
        write(directory / f'{name}.json', {'argv': args, 'started_at': started,
              'finished_at': utc(), 'timeout_seconds': timeout})
        raise RuntimeError(f'{name} timed out') from error
    for suffix, value in [('stdout.txt', completed.stdout), ('stderr.txt', completed.stderr)]:
        with (directory / f'{name}.{suffix}').open('x') as stream:
            stream.write(value)
    write(directory / f'{name}.json', {'argv': args, 'started_at': started, 'finished_at': utc(),
          'exit_code': completed.returncode, 'elapsed_seconds': time.monotonic() - before,
          'timeout_seconds': timeout, 'cwd': str(ROOT)})
    if check:
        completed.check_returncode()
    return completed


def inspect(cid, directory, name):
    fmt = '{"id":{{json .Id}},"image":{{json .Image}},"labels":{{json .Config.Labels}},"state":{{json .State}},"networks":{{json .NetworkSettings.Networks}}}'
    result = call(['docker', 'inspect', '--format', fmt, cid], directory, name)
    return json.loads(result.stdout)


def verify(cid, directory, name, expected):
    """先保留本阶段评分日志,再开始下一次 mutation;预检失败必须无 reward."""
    phase = directory / name
    phase.mkdir()
    execution = call(['docker', 'exec', cid, 'bash', '/tests/test.sh'], phase, 'execute', 900, False)
    reward = call(['docker', 'exec', cid, 'cat', '/logs/verifier/reward.txt'], phase, 'reward', check=False)
    actual = float(reward.stdout.strip()) if reward.returncode == 0 else None
    reward_pass = (execution.returncode != 0 and actual is None) if expected is None else (
        execution.returncode == 0 and actual == expected)
    copied = call(['docker', 'cp', f'{cid}:/logs/verifier', str(phase / 'verifier')], phase, 'export-verifier', check=False)
    result = {'exit_code': execution.returncode, 'reward': actual, 'expected_reward': expected,
              'passed': reward_pass and copied.returncode == 0,
              'kind': 'infrastructure_rejection' if expected is None else 'correctness',
              'evidence_directory': name, 'logs_sha256': hashes(phase)}
    write(phase / 'result.json', result)
    return result


def run_case(source, output, token, name, reference):
    directory = output / name
    directory.mkdir()
    cname = f'effbench-raman-network-{token}-{name}'
    label = f'effbench.validation={token}'
    cid = None
    result = {'case': name, 'container': cname, 'uses_agent_or_llm': False,
              'started_at': utc(), 'reference_network': 'bridge', 'verifier_network': 'disconnected'}
    try:
        created = call(['docker', 'run', '--detach', '--name', cname, '--label', label,
                        '--label', f'effbench.validation_revision={REVISION}',
                        '--cpus', '2', '--memory', '4g', '--memory-swap', '4g', '--network', 'bridge',
                        '--log-driver', 'json-file', '--log-opt', 'max-size=10m', '--log-opt', 'max-file=2',
                        IMAGE_ID], directory, 'start')
        cid = created.stdout.strip()
        if not re.fullmatch('[0-9a-f]{64}', cid):
            raise RuntimeError('invalid created container ID')
        result['container_id'] = cid
        call(['docker', 'exec', cid, 'sh', '-c',
              'for i in $(seq 1 60); do test "$(cat /proc/1/comm)" = sleep && exit 0; sleep 0.5; done; exit 1'],
             directory, 'entrypoint-ready', 40)
        call(['docker', 'exec', '--user', 'root', cid, 'sh', '-c',
              'if test -e /tests; then rmdir /tests; fi; test ! -e /tests'],
             directory, 'remove-empty-tests')
        result['private_tests_absent_before_reference'] = True
        state = inspect(cid, directory, 'before-reference-inspect')
        if state['image'] != IMAGE_ID or set(state['networks']) != {'bridge'}:
            raise RuntimeError('unexpected image/network before reference')
        result['reference_networks'] = list(state['networks'])
        input_hash = call(['docker', 'exec', cid, 'sha256sum', '/app/graphene.dat'], directory, 'input-hash').stdout.split()[0]
        expected_hash = hashlib.sha256((source / 'environment/task-deps/graphene.dat').read_bytes()).hexdigest()
        if input_hash != expected_hash:
            raise RuntimeError('image input does not match staged source')
        result['input_sha256'] = input_hash
        if reference:
            call(['docker', 'cp', str(source / 'solution'), f'{cid}:/solution'], directory, 'copy-reference')
            call(['docker', 'exec', '--user', 'root', cid, 'chmod', '-R', 'a+rX', '/solution'], directory, 'reference-permissions')
            call(['docker', 'exec', cid, 'bash', '/solution/solve.sh'], directory, 'reference', 900)
            call(['docker', 'exec', cid, 'test', '!', '-e', '/tests'], directory, 'private-absent-after-reference')
            result['private_tests_absent_after_reference'] = True
            call(['docker', 'exec', cid, 'python', '-m', 'pip', 'freeze'], directory, 'reference-packages')
            call(['docker', 'cp', f'{cid}:/app/results.json', str(directory / 'reference-results.json')], directory, 'export-reference-output')
        call(['docker', 'network', 'disconnect', 'bridge', cid], directory, 'disconnect-before-verifier')
        call(['docker', 'cp', str(source / 'tests'), f'{cid}:/tests'], directory, 'late-inject-tests')
        call(['docker', 'exec', '--user', 'root', cid, 'sh', '-c',
              'mkdir -p /logs/agent /logs/verifier /logs/artifacts && chmod -R a+rX /tests && chmod a+x /tests/test.sh && chmod a+rwx /logs/agent /logs/verifier /logs/artifacts'],
             directory, 'verifier-permissions')
        state = inspect(cid, directory, 'before-verifier-inspect')
        if state['networks']:
            raise RuntimeError('Verifier must remain offline')
        result['verifier_networks'] = list(state['networks'])
        result['verification'] = verify(cid, directory, 'verifier', 1.0 if reference else 0.0)
        checks = [x for x in result.values() if isinstance(x, dict) and 'passed' in x]
        result['passed'] = bool(checks) and all(x['passed'] for x in checks)
    except Exception as error:
        result.update(passed=False, error=f'{type(error).__name__}: {error}')
    finally:
        if cid:
            state = inspect(cid, directory, 'cleanup-inspect')
            if state['id'] != cid or state['image'] != IMAGE_ID or state['labels'].get('effbench.validation') != token:
                raise RuntimeError('refusing cleanup of unowned container')
            result['oom_killed'] = state['state']['OOMKilled']
            call(['docker', 'rm', '--force', cid], directory, 'cleanup')
            absent = call(['docker', 'inspect', '--format', '{{.Id}}', cid], directory, 'cleanup-confirm', check=False)
            result['cleaned_up'] = absent.returncode != 0
        result['finished_at'] = utc()
        result['passed'] = bool(result.get('passed') and result.get('cleaned_up') and not result.get('oom_killed'))
        write(directory / 'result.json', result)
    print(json.dumps({'case': name, 'passed': result['passed'], 'reward': result.get('verification', {}).get('reward'), 'error': result.get('error')}, ensure_ascii=False), flush=True)
    return result


def main():
    """仅在已批准且 hash 匹配的 staging source 上运行四个独立 containers."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--source', type=Path, required=True)
    parser.add_argument('--source-manifest', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    source, output = args.source.resolve(), args.output.resolve()
    if not source.is_relative_to(ROOT) or not output.is_relative_to(ROOT) or source == output:
        raise ValueError('source/output must be separate isolated validation paths')
    approved = json.loads(args.source_manifest.read_text())
    before = hashes(source)
    if approved['revision'] != REVISION or approved['source_sha256'] != before:
        raise ValueError('source differs from approved staging manifest')
    output.mkdir(parents=True, exist_ok=False)
    token = uuid.uuid4().hex[:10]
    image = call(['docker', 'image', 'inspect', IMAGE_TAG, '--format', '{{.Id}}'], output, 'image').stdout.strip()
    if image != IMAGE_ID:
        raise RuntimeError('existing image tag differs from approved image ID')
    write(output / 'source-hashes.json', before)
    cases = [run_case(source, output, token, 'baseline', False)]
    cases += [run_case(source, output, token, f'round-{i}', True) for i in range(1, 4)]
    result = {'task_id': 'raman-fitting', 'host': 'msi', 'revision': REVISION,
              'finished_at': utc(), 'image_id': IMAGE_ID, 'image_tag': IMAGE_TAG, 'source_sha256': before,
              'source_unchanged': before == hashes(source), 'validation_label': token,
              'reference_validation_kind': 'solution_path', 'reference_network': 'bridge',
              'verifier_network': 'disconnected', 'score_semantics': 'upstream_assertions_unchanged',
              'cases': cases, 'reference_rewards': [c.get('verification', {}).get('reward') for c in cases[1:]],
              'baseline_reward': cases[0].get('verification', {}).get('reward'),
              'oracle_validation_passes': sum(c['passed'] for c in cases[1:]),
              'uses_agent_or_llm': False, 'raw_evidence_directory': str(output)}
    result['passed'] = all(c['passed'] for c in cases) and result['source_unchanged']
    result['log_sha256'] = hashes(output)
    write(output / 'task-result.json', result)
    return 0 if result['passed'] else 1


if __name__ == '__main__':
    raise SystemExit(main())
