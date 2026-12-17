"""Reusable release runner. No credentials or per-release Python files are written.

prepare/build/local-audit are local; probe/transfer/deploy/verify require explicit SSH.
Database migration is deliberately a separate, reviewed operation; deploy fails
closed while the production ledger/schema differs from the frozen release.
"""
from __future__ import annotations

import argparse
import contextlib
import getpass
import gzip
import hashlib
import json
import os
from pathlib import Path
import re
import shlex
import shutil
import subprocess
import sys
import tarfile

TOOLS = Path(__file__).resolve().parent
ROOT = TOOLS.parents[1]
WORKSPACE = ROOT / '_workspace'
HELPERS = ('audit.py', 'canonical_schema.py', 'compare_release.py')
SAFE_TAG = re.compile(r'[a-z0-9][a-z0-9._-]*-20\d{6}\Z')
SAFE_IMAGE = re.compile(r'dreamcatch-(?:api|web):[a-zA-Z0-9][a-zA-Z0-9._-]*\Z')
CONFIGS = {
    'compose.before': '/opt/dreamcatch/compose.yaml',
    'nginx.before': '/opt/dreamcatch/nginx.conf.template',
    'chatbot.before': '/opt/dreamcatch/compose.chatbot.yaml',
    'sync.before': '/opt/dreamcatch/sync/sync.env',
    'runner.before': '/opt/dreamcatch/sync/run.sh',
    'registry.before': '/opt/dreamcatch/sync/test-students.json',
    'cron.before': '/etc/cron.d/dreamcatch-sync',
}


def require(condition, message):
    if not condition:
        raise RuntimeError(message)


def sha(path):
    with Path(path).open('rb') as f:
        return hashlib.file_digest(f, 'sha256').hexdigest()


def read(path):
    return json.loads(Path(path).read_text(encoding='utf-8-sig'))


def write(path, value):
    path = Path(path)
    tmp = path.with_name(path.name + '.tmp')
    tmp.write_text(json.dumps(value, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    tmp.replace(path)


def command(args, *, cwd=ROOT, capture=False, log=None):
    if log:
        with Path(log).open('w', encoding='utf-8') as f:
            subprocess.run(args, cwd=cwd, stdout=f, stderr=subprocess.STDOUT, check=True)
        return ''
    p = subprocess.run(args, cwd=cwd, check=True, text=True, encoding='utf-8',
                       stdout=subprocess.PIPE if capture else None)
    return p.stdout.strip() if capture else ''


def bundle(tag):
    require(bool(SAFE_TAG.fullmatch(tag)), 'Use a lowercase name ending in YYYYMMDD.')
    path = WORKSPACE / ('deploy-' + tag)
    # Refuse junctions/symlinks at every level, including the workspace itself.
    for p in (WORKSPACE, path):
        require(not p.is_symlink() and p.resolve() == p.absolute(), 'Linked bundle path refused.')
    require(path.resolve().parent == WORKSPACE.resolve(), 'Bundle outside workspace.')
    return path


@contextlib.contextmanager
def lock_bundle(path):
    lock = path / '.release.lock'
    fd = os.open(lock, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
    try:
        os.write(fd, str(os.getpid()).encode())
        yield
    finally:
        os.close(fd)
        lock.unlink()


def file_hashes(folder, pattern):
    return {p.name: hashlib.sha256(p.read_text(encoding='utf-8').encode()).hexdigest()
            for p in sorted(folder.glob(pattern))}


def tree_hash(folder):
    h = hashlib.sha256()
    for p in sorted(folder.rglob('*')):
        if p.is_file():
            h.update(p.relative_to(folder).as_posix().encode() + b'\0' + sha(p).encode() + b'\n')
    return h.hexdigest()


def check_source(snapshot, manifest, *, api=True):
    require(snapshot['migration_files'] == manifest['migrations'], 'SQL source drift.')
    require(snapshot['applied'] == manifest['migrations'],
            'Pending/different migrations: complete Astra-approved migration and data audit first.')
    if api:
        require(snapshot['app'] == manifest['apiFiles'], 'API source drift.')


def prepare(args, path):
    require(not path.exists(), 'Bundle already exists; use its existing manifest.')
    for kind, image in [('api', args.api_base), ('web', args.web_base)]:
        require(bool(SAFE_IMAGE.fullmatch(image)) and image.startswith('dreamcatch-' + kind + ':'),
                'Explicit, valid API/web base images are required.')
    ref = command(['git', 'rev-parse', '--verify', args.ref + '^{commit}'], capture=True)
    path.mkdir(parents=True)
    archive = path / 'source.tar'
    command(['git', 'archive', '--format=tar', '--output=' + str(archive), ref])
    with tarfile.open(archive) as t:
        t.extractall(path / 'source', filter='data')
    source = path / 'source'
    manifest = {
        'format': 1, 'name': args.name, 'commit': ref,
        'components': args.components.split(','),
        'base': {'api': args.api_base, 'web': args.web_base},
        'sourceHash': tree_hash(source),
        'apiFiles': file_hashes(source / 'backend/app', '*.py'),
        'migrations': file_hashes(source / 'backend/migrations', '*.sql'),
        'tools': {p.name: sha(p) for p in TOOLS.iterdir()
                  if p.suffix == '.py' or p.name == 'Dockerfile.api'},
        'archives': {}, 'stages': [],
    }
    write(path / 'release.json', manifest)
    print('Prepared frozen commit', ref)


def build(path, manifest):
    require('built' not in manifest['stages'], 'Release already built; use a new name to rebuild.')
    tag = manifest['name']
    source = path / 'source'
    require(tree_hash(source) == manifest['sourceHash'], 'Frozen source changed after prepare.')
    if 'web' in manifest['components']:
        image = 'dreamcatch-web:verify-' + tag
        command(['docker', 'build', '-f', 'deploy/frontend/Dockerfile', '-t', image, '.'],
                cwd=source, log=path / 'web-build.log')
        ctx = path / 'artifact'
        ctx.mkdir()
        cid = command(['docker', 'create', image], capture=True)
        try:
            command(['docker', 'cp', cid + ':/usr/share/nginx/html', str(ctx / 'html')])
        finally:
            command(['docker', 'rm', cid], capture=True)
        shutil.copyfile(source / 'deploy/frontend/company.conf.template', ctx / 'company.conf.template')
        (ctx / 'Dockerfile').write_text('FROM ' + manifest['base']['web'] +
            '\nCOPY html/ /usr/share/nginx/html/\nCOPY company.conf.template /etc/nginx/templates/default.conf.template\n', encoding='utf-8')
        (ctx / 'assets.sha256').write_text(''.join(sha(p) + '  ' + p.relative_to(ctx).as_posix() + '\n'
            for p in sorted((ctx / 'html').rglob('*')) if p.is_file()), encoding='utf-8', newline='\n')
        with tarfile.open(path / 'web-artifact.tar.gz', 'w:gz', compresslevel=1) as t:
            for p in sorted(ctx.iterdir()):
                t.add(p, arcname=p.name)
        manifest['html'] = {n: sha(ctx / 'html' / n) for n in ('admin.html', 'v2.html', 'plus.html')}
        manifest['archives']['web-artifact.tar.gz'] = sha(path / 'web-artifact.tar.gz')
    if 'api' in manifest['components']:
        image = 'dreamcatch-api:' + tag
        command(['docker', 'build', '--build-arg', 'COMPANY_API_BASE=' + manifest['base']['api'],
                 '-f', str(TOOLS / 'Dockerfile.api'), '-t', image, 'backend'],
                cwd=source, log=path / 'api-build.log')
        raw = path / 'api.tar'
        command(['docker', 'save', '-o', str(raw), image])
        with raw.open('rb') as i, gzip.open(path / 'api.tar.gz', 'wb', compresslevel=1) as o:
            shutil.copyfileobj(i, o, 1024 * 1024)
        manifest['archives']['api.tar.gz'] = sha(path / 'api.tar.gz')
        raw.unlink()
    manifest['stages'].append('built')
    write(path / 'release.json', manifest)
    print('Build/artifact PASS')


def local_audit(path, args):
    require(bool(SAFE_IMAGE.fullmatch(args.audit_image)), 'Invalid audit image.')
    command(['docker', 'run', '--rm', '--user', '0', '--network', 'dreamcatch-local_default',
             '--volumes-from', 'dreamcatch-dev-db:ro', '-e', 'DC_DB_HOST=db', '-e', 'DC_DB_PORT=5432',
             '-e', 'DC_DB_NAME=dreamcatch', '-e', 'DC_DB_USER=postgres',
             '-e', 'DC_DB_PASSWORD_FILE=/run/secrets/postgres_password',
             '-v', str(path) + ':/audit', '-v', str(TOOLS) + ':/release-tools:ro',
             '-v', str(ROOT / 'backend/scripts/release_parity.py') + ':/app/scripts/release_parity.py:ro',
             args.audit_image, 'python', '/release-tools/audit.py', '/audit/local-structure.json'])


class Server:
    def __init__(self, args, path, manifest):
        import paramiko
        self.path, self.m = path, manifest
        self.remote = '/opt/dreamcatch/ai/' + manifest['name']
        self.client = paramiko.SSHClient()
        self.client.load_host_keys(str(Path(args.known_hosts).expanduser()))
        self.client.set_missing_host_key_policy(paramiko.RejectPolicy())
        password = sys.stdin.readline().rstrip('\r\n') if args.password_stdin else None
        if args.password_prompt:
            password = getpass.getpass('SSH password: ')
        self.client.connect(args.host, port=args.port, username=args.user, password=password,
                            look_for_keys=password is None, allow_agent=password is None, timeout=20)
        self.sftp = self.client.open_sftp()

    def close(self):
        self.sftp.close()
        self.client.close()

    def run(self, command):
        # Stream both pipes: Docker progress must not deadlock the SSH channel.
        channel = self.client.get_transport().open_session(timeout=20)
        channel.settimeout(900)
        channel.exec_command(command + ' 2>&1')
        data = bytearray()
        with channel.makefile('rb') as stream:
            while chunk := stream.read(32768):
                data.extend(chunk)
        require(channel.recv_exit_status() == 0, 'Remote operation failed; inspect server release logs.')
        channel.close()
        return data.decode('utf-8', errors='replace')

    def upload(self, local, name):
        target = self.remote + '/' + name
        self.sftp.put(str(local), target)
        self.sftp.chmod(target, 0o600)
        require(self.run('sha256sum ' + shlex.quote(target)).split()[0] == sha(local), 'Upload SHA mismatch.')

    def text(self, path):
        with self.sftp.open(path) as f:
            return f.read().decode('utf-8')

    def image(self, service):
        return self.run('docker inspect dreamcatch-company-' + service +
                        '-1 --format "{{.Config.Image}}"').strip()

    def audit(self, filename, *, candidate=False, data=False):
        image = ('dreamcatch-api:' + self.m['name']) if candidate else self.m['base']['api']
        self.run('docker run --rm --user 0 --network dreamcatch-company_default '
            '--volumes-from dreamcatch-company-db-1:ro -e DC_DB_HOST=db -e DC_DB_PORT=5432 '
            '-e DC_DB_NAME=dreamcatch -e DC_DB_USER=postgres '
            '-e DC_DB_PASSWORD_FILE=/run/secrets/postgres_password -v ' + self.remote + ':/audit ' +
            image + ' python /audit/tools/audit.py /audit/' + filename + (' --data' if data else ''))
        self.sftp.get(self.remote + '/' + filename, str(self.path / filename))
        return read(self.path / filename)

    def probe(self):
        self.run('mkdir -p ' + self.remote + ' && chmod 700 ' + self.remote +
                 ' && test ! -e ' + self.remote + '/compose.before && mkdir -p ' + self.remote + '/tools')
        for name, source in CONFIGS.items():
            self.run('cp -p ' + source + ' ' + self.remote + '/' + name +
                     ' && chmod 600 ' + self.remote + '/' + name)
        for name in HELPERS:
            self.upload(TOOLS / name, 'tools/' + name)
        for kind in ('api', 'web'):
            require(self.image(kind) == self.m['base'][kind], 'Current server base differs; re-prepare.')
        before = self.audit('preflight.json')
        # If API changes are selected, allow only API source drift, never ledger drift.
        check_source(before, self.m, api='api' not in self.m['components'])
        self.path.joinpath('configs.sha256.json').write_text(json.dumps({name:
            self.run('sha256sum ' + source).split()[0] for name, source in CONFIGS.items()}))
        print('Preflight PASS; exact migration ledger checked')

    def transfer(self):
        for name, expected in self.m['archives'].items():
            require(sha(self.path / name) == expected, 'Local archive changed.')
            self.upload(self.path / name, name)
        if 'api' in self.m['components']:
            self.run('docker load -i ' + self.remote + '/api.tar.gz')
        if 'web' in self.m['components']:
            self.run('mkdir -p ' + self.remote + '/web && tar -xzf ' + self.remote +
                '/web-artifact.tar.gz -C ' + self.remote + '/web && cd ' + self.remote +
                '/web && sha256sum -c assets.sha256 --quiet && DOCKER_BUILDKIT=0 docker build -t dreamcatch-web:' + self.m['name'] + ' .')
        print('Archive transfer/build PASS')

    def deploy(self):
        local = read(self.path / 'local-structure.json')
        check_source(local, self.m)
        # Fresh audit immediately before mutation; reject changed schema/ledger.
        before = self.audit('activate-before.json')
        check_source(before, self.m, api='api' not in self.m['components'])
        require(before['schema_hash'] == local['schema_hash'], 'Local/server raw schema mismatch.')
        p = '/opt/dreamcatch/compose.yaml'
        body = self.text(p)
        require(body == self.text(self.remote + '/compose.before'), 'Concurrent compose update.')
        for kind in self.m['components']:
            require(self.image(kind) == self.m['base'][kind], 'Concurrent image change.')
            require(body.count(self.m['base'][kind]) == 1, 'Ambiguous compose image.')
            body = body.replace(self.m['base'][kind], 'dreamcatch-' + kind + ':' + self.m['name'])
        if 'api' in self.m['components']:
            # No DB writes here. Migrations require their own approved operation.
            candidate = self.audit('candidate.json', candidate=True)
            check_source(candidate, self.m)
            require(candidate['schema_hash'] == before['schema_hash'], 'Candidate schema mismatch.')
        temp = p + '.release-tmp'
        with self.sftp.open(temp, 'w') as f:
            f.write(body)
        # Validate candidate compose before replacing the active file.
        self.run('chmod --reference=' + p + ' ' + temp + ' && cd /opt/dreamcatch && docker compose -f ' +
            temp + ' -f compose.chatbot.yaml config --quiet && mv ' + temp + ' ' + p +
            ' && docker compose -f compose.yaml -f compose.chatbot.yaml up -d --no-deps --wait --wait-timeout 300 ' +
            ' '.join(self.m['components']))
        print('Services switched and healthy')

    def verify(self):
        for service in ('api', 'web', 'db', 'rag', 'llm-tunnel'):
            require(self.run('docker inspect dreamcatch-company-' + service +
                '-1 --format "{{.State.Health.Status}}"').strip() == 'healthy', service + ' unhealthy')
        for kind in ('api', 'web'):
            expected = 'dreamcatch-' + kind + ':' + self.m['name'] if kind in self.m['components'] else self.m['base'][kind]
            require(self.image(kind) == expected, 'Image drift: ' + kind)
        for name, source in CONFIGS.items():
            if name != 'compose.before':
                self.run('cmp ' + source + ' ' + self.remote + '/' + name)
        self.run('docker exec dreamcatch-company-web-1 nginx -t')
        routes = self.run("docker exec dreamcatch-company-web-1 sh -c 'grep \"location.*plus\" /etc/nginx/conf.d/default.conf'")
        require('location = /plus' in routes and 'location /plus/' in routes, 'Missing Plus routes.')
        for name, expected in self.m.get('html', {}).items():
            require(self.run('docker exec dreamcatch-company-web-1 sha256sum /usr/share/nginx/html/' + name).split()[0] == expected, 'HTML mismatch.')
        final = self.audit('final-structure.json', candidate='api' in self.m['components'])
        check_source(final, self.m)
        require(final['schema_hash'] == read(self.path / 'activate-before.json')['schema_hash'], 'Schema changed.')
        self.run('systemctl is-active crond')
        print('PASS: sources, migrations, schema, health, Plus HTML/routes and preserved configuration')


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('stage', choices=('prepare', 'build', 'local-audit', 'probe', 'transfer', 'deploy', 'verify'))
    p.add_argument('--name', required=True)
    p.add_argument('--ref', default='origin/dev')
    p.add_argument('--components', choices=('web', 'api', 'web,api'), default='web')
    p.add_argument('--api-base', default='')
    p.add_argument('--web-base', default='')
    p.add_argument('--audit-image', default='dreamcatch-api:local')
    p.add_argument('--host', default='192.168.0.250')
    p.add_argument('--port', type=int, default=3499)
    p.add_argument('--user', default='root')
    p.add_argument('--known-hosts', default=str(Path.home() / '.ssh/known_hosts'))
    auth = p.add_mutually_exclusive_group()
    auth.add_argument('--password-stdin', action='store_true')
    auth.add_argument('--password-prompt', action='store_true')
    args = p.parse_args()
    path = bundle(args.name)
    if args.stage == 'prepare':
        prepare(args, path)
        return
    manifest = read(path / 'release.json')
    require(manifest['name'] == args.name and manifest['format'] == 1, 'Invalid manifest.')
    require(manifest['components'] in (['web'], ['api'], ['web', 'api']), 'Invalid components.')
    for kind in ('api', 'web'):
        require(bool(SAFE_IMAGE.fullmatch(manifest['base'][kind])) and
                manifest['base'][kind].startswith('dreamcatch-' + kind + ':'), 'Invalid base image.')
    require(all(sha(TOOLS / n) == h for n, h in manifest['tools'].items()), 'Shared tool changed since prepare; use a new bundle.')
    prerequisites = {'transfer': 'probe', 'deploy': 'transfer', 'verify': 'deploy'}
    if args.stage in prerequisites:
        require(prerequisites[args.stage] in manifest['stages'], 'Previous stage incomplete.')
    if args.stage in ('transfer', 'deploy'):
        require('built' in manifest['stages'], 'Build incomplete.')
    require(args.stage not in manifest['stages'], 'Stage already completed; inspect existing evidence.')
    with lock_bundle(path):
        if args.stage == 'build':
            build(path, manifest)
            return
        if args.stage == 'local-audit':
            local_audit(path, args)
        else:
            server = Server(args, path, manifest)
            try:
                getattr(server, args.stage)()
                manifest['stages'].append(args.stage)
                write(path / 'release.json', manifest)
                server.upload(path / 'release.json', 'release.json')
            finally:
                server.close()
            return
        manifest['stages'].append(args.stage)
        write(path / 'release.json', manifest)


if __name__ == '__main__':
    main()
