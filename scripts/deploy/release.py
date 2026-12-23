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
import io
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
HELPERS = ('audit.py', 'canonical_schema.py', 'compare_release.py', 'release_parity.py')
SAFE_TAG = re.compile(r'[a-z0-9][a-z0-9._-]*-20\d{6}\Z')
SAFE_IMAGE = re.compile(r'dreamcatch-(?:api|web|rag):[a-zA-Z0-9][a-zA-Z0-9._-]*\Z')
COMPONENTS = ('web', 'api', 'web,api', 'rag', 'api,rag', 'web,api,rag')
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


def image_runtime_hash(info):
    # Docker Desktop's containerd store may report a manifest ID while classic
    # CentOS Docker reports the config ID for the SAME docker-save archive.
    return hashlib.sha256(json.dumps({'config': info['Config'], 'rootfs': info['RootFS']},
                                    sort_keys=True, separators=(',', ':')).encode()).hexdigest()


def flattened_archive(rootfs, info, image, target):
    """A classic Docker archive: exact exported filesystem and original runtime config."""
    layer_hash = sha(rootfs)
    config = {'architecture': info['Architecture'], 'os': info['Os'],
              'created': info['Created'], 'config': info['Config'],
              'rootfs': {'type': 'layers', 'diff_ids': ['sha256:' + layer_hash]},
              'history': [{'created': info['Created'], 'created_by': 'verified company runtime flatten'}]}
    payload = json.dumps(config, sort_keys=True, separators=(',', ':')).encode()
    config_name = hashlib.sha256(payload).hexdigest() + '.json'
    layer_name = layer_hash + '/layer.tar'
    manifest = [{'Config': config_name, 'RepoTags': [image], 'Layers': [layer_name]}]
    with tarfile.open(target, 'w') as archive:
        for name, data in ((config_name, payload), ('manifest.json', json.dumps(manifest).encode())):
            entry = tarfile.TarInfo(name)
            entry.size = len(data)
            archive.addfile(entry, io.BytesIO(data))
        archive.add(rootfs, arcname=layer_name, recursive=False)
    return layer_hash


def api_build_base(path, manifest):
    base = manifest['base']['api']
    info = json.loads(command(['docker', 'image', 'inspect', base], capture=True))[0]
    if len(info['RootFS']['Layers']) < 100:
        return base
    require(not info['Config'].get('Volumes'), 'Flattening an image with declared volumes requires explicit review.')
    flat = 'dreamcatch-api:runtime-' + manifest['name']
    rootfs = path / 'runtime-rootfs.tar'
    cid = command(['docker', 'create', base], capture=True)
    try:
        # Never export a running service or a container with host secrets/data mounted.
        command(['docker', 'export', '-o', str(rootfs), cid])
    finally:
        command(['docker', 'rm', cid], capture=True)
    archive = path / 'flat-api-base.tar'
    layer_hash = flattened_archive(rootfs, info, flat, archive)
    command(['docker', 'load', '-i', str(archive)], log=path / 'flat-api-load.log')
    actual = json.loads(command(['docker', 'image', 'inspect', flat], capture=True))[0]
    require(actual['Config'] == info['Config'] and actual['Architecture'] == info['Architecture']
            and actual['Os'] == info['Os'], 'Flattened runtime configuration mismatch.')
    require(actual['RootFS']['Layers'] == ['sha256:' + layer_hash], 'Flattened filesystem mismatch.')
    manifest['flattenedApiBase'] = {'image': flat, 'originalLayers': len(info['RootFS']['Layers']),
        'rootfsSha256': layer_hash, 'archiveSha256': sha(archive), 'originalRuntimeSha256': image_runtime_hash(info)}
    rootfs.unlink()
    return flat


def server_image_plan(images, used, keep=5):
    """Keep five newest unused API/web image IDs in addition to all container references."""
    candidates = []
    for image in images:
        refs = [ref for ref in image.get('RepoTags') or []
                if re.fullmatch(r'dreamcatch-(?:api|web):[a-zA-Z0-9][a-zA-Z0-9._-]*', ref)]
        if refs and image['Id'] not in used:
            candidates.append((image['Created'], image['Id'], refs))
    candidates.sort(reverse=True)
    kept = {item[1] for item in candidates[:keep]}
    return {'keep': keep, 'protectedContainerImages': sorted(used), 'keptBackupImages': sorted(kept),
            'remove': [{'id': identifier, 'ref': ref} for _, identifier, refs in candidates
                       if identifier not in kept for ref in refs]}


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
    rag_base = getattr(args, 'rag_base', '')
    if 'rag' in args.components.split(','):
        require(bool(SAFE_IMAGE.fullmatch(rag_base)) and rag_base.startswith('dreamcatch-rag:'),
                'Explicit RAG base image required.')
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
        'parityHelperSha256': sha(ROOT / 'backend/scripts/release_parity.py'),
        'tools': {p.name: sha(p) for p in TOOLS.iterdir()
                  if p.suffix == '.py' or p.name.startswith('Dockerfile.')},
        'archives': {}, 'stages': [],
    }
    if getattr(args, 'sync_base', ''):
        require(bool(re.fullmatch(r'dreamcatch-sync:[a-zA-Z0-9._-]+', args.sync_base)), 'Invalid sync base')
        manifest['syncBase'] = args.sync_base
        manifest['syncFiles'] = {p.relative_to(source / 'backend').as_posix(): sha(p)
            for p in (source / 'backend/scripts').glob('*.py') if p.name in
            ('nightly_sync.py','sync_academic.py','sync_eco_competency.py','sync_test_students.py')}
    if rag_base:
        manifest['base']['rag'] = rag_base
        manifest['ragFiles'] = {n: hashlib.sha256((source / 'deploy/rag' / n).read_text(encoding='utf-8').encode()).hexdigest()
                                for n in ('service.py', 'requirements.txt', 'corpus.json')}
        manifest['corpusVersion'] = sha(source / 'deploy/rag/corpus.json')
        manifest['documentCount'] = len(read(source / 'deploy/rag/corpus.json'))
    write(path / 'release.json', manifest)
    print('Prepared frozen commit', ref)


def build(path, manifest):
    require('built' not in manifest['stages'], 'Release already built; use a new name to rebuild.')
    tag = manifest['name']
    source = path / 'source'
    require(tree_hash(source) == manifest['sourceHash'], 'Frozen source changed after prepare.')
    if manifest.get('syncBase'):
        require((path / 'base-sync-verification.json').exists(), 'Fetch and verify nightly runtime before build')
        ctx = path / 'sync-build'
        ctx.mkdir()
        for relative in manifest['syncFiles']:
            target = ctx / relative
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(source / 'backend' / relative, target)
        (ctx / 'Dockerfile').write_text('FROM ' + manifest['syncBase'] +
            '\nCOPY scripts/ /app/backend/scripts/\n', encoding='utf-8')
        command(['docker','build','-t','dreamcatch-sync:' + tag,str(ctx)], log=path / 'sync-build.log')
        raw = path / 'sync.tar'
        command(['docker','save','-o',str(raw),'dreamcatch-sync:' + tag])
        with raw.open('rb') as i, gzip.open(path / 'sync.tar.gz','wb',compresslevel=1) as o:
            shutil.copyfileobj(i,o,1024*1024)
        manifest['archives']['sync.tar.gz'] = sha(path / 'sync.tar.gz')
        raw.unlink()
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
        # The server may swap WEB_BASE for a verified single-layer copy (Server.web_build_base).
        (ctx / 'Dockerfile').write_text('ARG WEB_BASE=' + manifest['base']['web'] + '\nFROM ${WEB_BASE}' +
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
        base = api_build_base(path, manifest)
        command(['docker', 'build', '--build-arg', 'COMPANY_API_BASE=' + base,
                 '-f', str(TOOLS / 'Dockerfile.api'), '-t', image, 'backend'],
                cwd=source, log=path / 'api-build.log')
        raw = path / 'api.tar'
        command(['docker', 'save', '-o', str(raw), image])
        with raw.open('rb') as i, gzip.open(path / 'api.tar.gz', 'wb', compresslevel=1) as o:
            shutil.copyfileobj(i, o, 1024 * 1024)
        manifest['archives']['api.tar.gz'] = sha(path / 'api.tar.gz')
        raw.unlink()
    if 'rag' in manifest['components']:
        # Layer only when the runtime dependency contract matches the reviewed base.
        expected = manifest['ragFiles']['requirements.txt']
        actual = command(['docker', 'run', '--rm', '--entrypoint', 'python', manifest['base']['rag'], '-c',
            "import hashlib,pathlib;print(hashlib.sha256(pathlib.Path('/service/requirements.txt').read_text().encode()).hexdigest())"], capture=True)
        require(actual == expected, 'RAG dependencies changed; review a full runtime build first.')
        command(['docker', 'build', '--build-arg', 'COMPANY_RAG_BASE=' + manifest['base']['rag'],
                 '-f', str(TOOLS / 'Dockerfile.rag'), '-t', 'dreamcatch-rag:' + tag, 'deploy/rag'],
                cwd=source, log=path / 'rag-build.log')
        raw = path / 'rag.tar'
        command(['docker', 'save', '-o', str(raw), 'dreamcatch-rag:' + tag])
        with raw.open('rb') as i, gzip.open(path / 'rag.tar.gz', 'wb', compresslevel=1) as o:
            shutil.copyfileobj(i, o, 1024 * 1024)
        manifest['archives']['rag.tar.gz'] = sha(path / 'rag.tar.gz')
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
             '-e', 'DC_RELEASE_PARITY_FILE=/reviewed/release_parity.py',
             '-v', str(ROOT / 'backend/scripts/release_parity.py') + ':/reviewed/release_parity.py:ro',
             args.audit_image, 'python', '/release-tools/audit.py', '/audit/local-structure.json'])


class Server:
    def repair_courses(self):
        from course_repair import repair_courses
        repair_courses(self)

    def load_courses(self):
        from course_data_release import load_courses
        load_courses(self)

    def configure_job_reco(self):
        from configuration_release import configure_job_reco
        configure_job_reco(self)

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

    def image_inventory(self):
        ids = self.run('docker image ls -aq --no-trunc').split()
        images = json.loads(self.run('docker image inspect ' + ' '.join(sorted(set(ids))))) if ids else []
        containers = self.run('docker ps -aq --no-trunc').split()
        used = {item['Image'] for item in json.loads(self.run('docker container inspect ' + ' '.join(containers)))} if containers else set()
        return images, used

    def image_plan(self):
        images, used = self.image_inventory()
        plan = server_image_plan(images, used)
        write(self.path / 'server-image-plan.json', plan)
        print('Unused API/web tags selected:', len(plan['remove']), '; keep newest 5 backup images plus container references')

    def image_cleanup(self):
        original = read(self.path / 'server-image-plan.json')
        images, used = self.image_inventory()
        current = server_image_plan(images, used)
        require(current == original, 'Images/containers changed after cleanup plan; do not delete.')
        removed = []
        for item in current['remove']:
            # Recheck all container references and immutable tag identity before each removal.
            _, fresh_used = self.image_inventory()
            require(item['id'] not in fresh_used, 'A container now references a selected image.')
            require(self.run('docker image inspect ' + item['ref'] + ' --format "{{.Id}}"').strip() == item['id'],
                    'Tag changed after cleanup plan.')
            self.run('docker image rm --no-prune ' + item['ref'])
            removed.append(item)
            write(self.path / 'server-image-cleanup.json', {'removed': removed})
        print('Removed unused API/web tags:', len(removed), '; running/stopped container images protected')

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
            self.upload(ROOT / 'backend/scripts/release_parity.py' if name == 'release_parity.py' else TOOLS / name, 'tools/' + name)
        for kind in self.m['base']:
            require(self.image(kind) == self.m['base'][kind], 'Current server base differs; re-prepare.')
        if self.m.get('syncBase'):
            require('SYNC_IMAGE=' + self.m['syncBase'] in self.text('/opt/dreamcatch/sync/sync.env').splitlines(), 'Actual nightly worker differs')
        before = self.audit('preflight.json')
        # If API changes are selected, allow only API source drift, never ledger drift.
        if (self.path / 'database-approval.json').exists():
            from database_release import migration_source
            migration_source(before, self)
        else:
            check_source(before, self.m, api='api' not in self.m['components'])
        self.path.joinpath('configs.sha256.json').write_text(json.dumps({name:
            self.run('sha256sum ' + source).split()[0] for name, source in CONFIGS.items()}))
        print('Preflight PASS; exact migration ledger checked')

    def migrate(self):
        from database_release import migrate
        migrate(self)

    def sync_deploy(self):
        from database_release import sync_deploy
        sync_deploy(self)

    def fetch_bases(self):
        """Recover pruned local company runtime tags, verified by image ID and archive SHA."""
        for kind in self.m['components'] + (['sync'] if self.m.get('syncBase') else []):
            if kind == 'web':
                continue
            image = self.m['syncBase'] if kind == 'sync' else self.m['base'][kind]
            if kind == 'sync':
                require('SYNC_IMAGE=' + image in self.text('/opt/dreamcatch/sync/sync.env').splitlines(), 'Sync base changed')
            else:
                require(self.image(kind) == image, 'Server base changed during recovery.')
            remote_info = json.loads(self.run('docker image inspect ' + image))[0]
            archive = 'base-' + kind + '.tar.gz'
            target = self.remote + '/' + archive
            self.run('set -o pipefail; docker save ' + image + ' | gzip -1 > ' + target + ' && chmod 600 ' + target)
            expected = self.run('sha256sum ' + target).split()[0]
            self.sftp.get(target, str(self.path / archive))
            require(sha(self.path / archive) == expected, 'Base archive SHA mismatch.')
            command(['docker', 'load', '-i', str(self.path / archive)], log=self.path / ('base-' + kind + '-load.log'))
            local_info = json.loads(command(['docker', 'image', 'inspect', image], capture=True))[0]
            require(image_runtime_hash(local_info) == image_runtime_hash(remote_info),
                    'Recovered base runtime configuration/layers mismatch.')
            write(self.path / ('base-' + kind + '-verification.json'), {
                'archiveSha256': expected, 'runtimeSha256': image_runtime_hash(remote_info),
                'serverImageId': remote_info['Id'], 'localImageId': local_info['Id']})
        print('Company runtime bases recovered with matching archive/configuration/layer hashes')

    def transfer(self):
        for name, expected in self.m['archives'].items():
            require(sha(self.path / name) == expected, 'Local archive changed.')
            self.upload(self.path / name, name)
        if 'api' in self.m['components']:
            self.run('docker load -i ' + self.remote + '/api.tar.gz')
        if self.m.get('syncBase'):
            self.run('docker load -i ' + self.remote + '/sync.tar.gz')
        if 'rag' in self.m['components']:
            self.run('docker load -i ' + self.remote + '/rag.tar.gz')
        if 'web' in self.m['components']:
            base = self.web_build_base()
            self.run('mkdir -p ' + self.remote + '/web && tar -xzf ' + self.remote +
                '/web-artifact.tar.gz -C ' + self.remote + '/web && cd ' + self.remote +
                '/web && sha256sum -c assets.sha256 --quiet && DOCKER_BUILDKIT=0 docker build --build-arg WEB_BASE=' +
                base + ' -t dreamcatch-web:' + self.m['name'] + ' .')
        print('Archive transfer/build PASS')

    def web_build_base(self):
        """Web is layered on the server; past ~125 layers overlay fails with 'max depth exceeded'."""
        base = self.m['base']['web']
        info = json.loads(self.run('docker image inspect ' + base))[0]
        if len(info['RootFS']['Layers']) < 100:
            return base
        require(not info['Config'].get('Volumes'), 'Flattening an image with declared volumes requires explicit review.')
        flat = 'dreamcatch-web:runtime-' + self.m['name']
        remote_rootfs = self.remote + '/web-runtime-rootfs.tar'
        # Never export a running service or a container with host secrets/data mounted.
        self.run('cid=$(docker create ' + base + ') && { docker export -o ' + remote_rootfs +
                 ' "$cid"; rc=$?; docker rm "$cid" >/dev/null; exit $rc; }')
        rootfs = self.path / 'web-runtime-rootfs.tar'
        self.sftp.get(remote_rootfs, str(rootfs))
        require(sha(rootfs) == self.run('sha256sum ' + remote_rootfs).split()[0], 'Web rootfs SHA mismatch.')
        archive = self.path / 'flat-web-base.tar'
        layer_hash = flattened_archive(rootfs, info, flat, archive)
        self.upload(archive, archive.name)
        self.run('docker load -i ' + self.remote + '/' + archive.name)
        actual = json.loads(self.run('docker image inspect ' + flat))[0]
        require(actual['Config'] == info['Config'] and actual['Architecture'] == info['Architecture']
                and actual['Os'] == info['Os'], 'Flattened web runtime configuration mismatch.')
        require(actual['RootFS']['Layers'] == ['sha256:' + layer_hash], 'Flattened web filesystem mismatch.')
        self.m['flattenedWebBase'] = {'image': flat, 'originalLayers': len(info['RootFS']['Layers']),
            'rootfsSha256': layer_hash, 'archiveSha256': sha(archive), 'originalRuntimeSha256': image_runtime_hash(info)}
        self.run('rm -f ' + remote_rootfs + ' ' + self.remote + '/' + archive.name)
        rootfs.unlink()
        archive.unlink()
        return flat

    def deploy(self):
        if (self.path / 'course-repair-approval.json').exists():
            require('repair-courses' in self.m['stages'], 'Approved course repair must complete before service activation')
        if (self.path / 'course-approval.json').exists():
            require('load-courses' in self.m['stages'], 'Approved course load must complete before service activation')
        if (self.path / 'database-approval.json').exists():
            require('migrate' in self.m['stages'], 'Approved migrations must complete before service activation')
        local = read(self.path / 'local-structure.json')
        check_source(local, self.m)
        # Fresh audit immediately before mutation; reject changed schema/ledger.
        migrated = 'migrate' in self.m.get('stages', [])
        before = self.audit('activate-before.json', candidate=migrated)
        check_source(before, self.m, api='api' not in self.m['components'])
        require(before['schema_hash'] == local['schema_hash'], 'Local/server raw schema mismatch.')
        paths = {'compose.before': '/opt/dreamcatch/compose.yaml',
                 'chatbot.before': '/opt/dreamcatch/compose.chatbot.yaml'}
        bodies = {name: self.text(p) for name, p in paths.items()}
        for name, body in bodies.items():
            require(body == self.text(self.remote + '/' + name), 'Concurrent compose update.')
        for kind in self.m['components']:
            require(self.image(kind) == self.m['base'][kind], 'Concurrent image change.')
            require(sum(body.count(self.m['base'][kind]) for body in bodies.values()) == 1, 'Ambiguous compose image.')
            bodies = {n: b.replace(self.m['base'][kind], 'dreamcatch-' + kind + ':' + self.m['name']) for n, b in bodies.items()}
        if 'api' in self.m['components']:
            # No DB writes here. Migrations require their own approved operation.
            candidate = self.audit('candidate.json', candidate=True)
            check_source(candidate, self.m)
            require(candidate['schema_hash'] == before['schema_hash'], 'Candidate schema mismatch.')
        for name, p in paths.items():
            with self.sftp.open(p + '.release-tmp', 'w') as f:
                f.write(bodies[name])
            self.run('chmod --reference=' + p + ' ' + p + '.release-tmp')
        # Validate BOTH candidates before either active file changes.
        self.run('cd /opt/dreamcatch && docker compose -f compose.yaml.release-tmp -f compose.chatbot.yaml.release-tmp config --quiet && '
            'mv compose.yaml.release-tmp compose.yaml && mv compose.chatbot.yaml.release-tmp compose.chatbot.yaml')
        if 'rag' in self.m['components']:
            self.run('cd /opt/dreamcatch && docker compose -f compose.yaml -f compose.chatbot.yaml up -d --no-deps --wait --wait-timeout 900 rag')
            self.verify_rag()
        self.run('cd /opt/dreamcatch && docker compose -f compose.yaml -f compose.chatbot.yaml up -d --no-deps --wait --wait-timeout 300 ' +
                 ' '.join(self.m['components']))
        print('Services switched and healthy')

    def verify_rag(self):
        code = "import hashlib,json,pathlib,httpx,service; p=pathlib.Path('/service'); print(json.dumps({'files':{n:hashlib.sha256((p/n).read_text().encode()).hexdigest() for n in ('service.py','requirements.txt','corpus.json')},'health':httpx.get('http://127.0.0.1:8090/healthz').json(),'collection':service.COLLECTION,'points':service.qdrant('POST','/collections/'+service.COLLECTION+'/points/count',json={'exact':True})['result']['count']}))"
        result = json.loads(self.run('docker exec dreamcatch-company-rag-1 python -c ' + shlex.quote(code)))
        require(result['files'] == self.m['ragFiles'], 'RAG source mismatch.')
        require(result['health'].get('ready') is True, 'RAG index not ready.')
        require(result['health'].get('version') == self.m['corpusVersion'], 'RAG index version mismatch.')
        require(result['health'].get('documents') == self.m['documentCount'], 'RAG document count mismatch.')
        require(result['points'] >= self.m['documentCount'], 'RAG index points missing.')
        write(self.path / 'rag-health.json', result)

    def verify(self):
        for service in ('api', 'web', 'db', 'rag', 'llm-tunnel'):
            require(self.run('docker inspect dreamcatch-company-' + service +
                '-1 --format "{{.State.Health.Status}}"').strip() == 'healthy', service + ' unhealthy')
        for kind in self.m['base']:
            expected = 'dreamcatch-' + kind + ':' + self.m['name'] if kind in self.m['components'] else self.m['base'][kind]
            require(self.image(kind) == expected, 'Image drift: ' + kind)
        for name, source in CONFIGS.items():
            if name == 'chatbot.before' and 'rag' in self.m['components']:
                expected = self.text(self.remote + '/' + name).replace(self.m['base']['rag'], 'dreamcatch-rag:' + self.m['name'])
                require(self.text(source) == expected, 'Unexpected chatbot configuration change.')
            elif name == 'sync.before' and 'sync-deploy' in self.m['stages']:
                import re
                expected = re.sub(r'^SYNC_IMAGE=.*$', 'SYNC_IMAGE=dreamcatch-sync:' + self.m['name'],
                    self.text(self.remote + '/' + name), flags=re.MULTILINE)
                require(self.text(source) == expected, 'Unexpected nightly configuration change')
            elif name != 'compose.before':
                self.run('cmp ' + source + ' ' + self.remote + '/' + name)
        if 'rag' in self.m['components']:
            self.verify_rag()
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
    p.add_argument('stage', choices=('prepare', 'build', 'local-audit', 'configure-job-reco', 'probe', 'fetch-bases', 'image-plan', 'image-cleanup', 'transfer', 'sync-deploy', 'migrate', 'load-courses', 'repair-courses', 'deploy', 'verify'))
    p.add_argument('--name', required=True)
    p.add_argument('--ref', default='origin/dev')
    p.add_argument('--components', choices=COMPONENTS, default='web')
    p.add_argument('--api-base', default='')
    p.add_argument('--web-base', default='')
    p.add_argument('--rag-base', default='')
    p.add_argument('--sync-base', default='')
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
    require(','.join(manifest['components']) in COMPONENTS, 'Invalid components.')
    for kind in manifest['base']:
        require(bool(SAFE_IMAGE.fullmatch(manifest['base'][kind])) and
                manifest['base'][kind].startswith('dreamcatch-' + kind + ':'), 'Invalid base image.')
    require(all(sha(TOOLS / n) == h for n, h in manifest['tools'].items()), 'Shared tool changed since prepare; use a new bundle.')
    require(manifest.get('parityHelperSha256') == sha(ROOT / 'backend/scripts/release_parity.py'), 'Reviewed parity helper changed; use a new bundle.')
    prerequisites = {'fetch-bases': 'probe', 'image-plan': 'probe', 'image-cleanup': 'image-plan', 'transfer': 'probe', 'sync-deploy':'transfer', 'migrate':'transfer', 'load-courses':'migrate', 'repair-courses':'probe', 'deploy': 'transfer', 'verify': 'deploy'}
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
                getattr(server, args.stage.replace('-', '_'))()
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
