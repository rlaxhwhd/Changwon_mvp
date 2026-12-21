"""Explicitly authorized, file-backed AI job recommendation configuration."""
import re


def job_reco_compose(body):
    """Extend the existing Work24 secret wiring without rewriting other settings."""
    from release import require
    require('job_reco_key' not in body and 'DC_JOB_RECO' not in body,
            'Recommendation configuration already exists; inspect before changing it.')
    body, env = re.subn(r'(?m)^(\s+)DC_WORK24_JOB_KEY_FILE: /run/secrets/work24_job_key\s*$',
        r'\g<0>\n\1DC_JOB_RECO_KEY_FILE: /run/secrets/job_reco_key', body)
    body, grant = re.subn(r'(?m)^(    secrets: \[[^\n\]]*\bwork24_job_key)(\])$',
        r'\1, job_reco_key\2', body)
    body, definition = re.subn(r'(?m)^secrets:$',
        'secrets:\n  job_reco_key:\n    file: ./secrets/job_reco_key', body)
    require((env, grant, definition) == (1, 1, 1), 'Ambiguous recommendation secret wiring.')
    return body


def configure_job_reco(server):
    """Call only after the user authorizes this environment's local-key reuse."""
    from release import ROOT, require, write
    require('probe' not in server.m['stages'], 'Configure before the preserved baseline is captured.')
    path = '/opt/dreamcatch/compose.yaml'
    old = server.text(path)
    candidate = job_reco_compose(old)
    key = (ROOT / 'deploy/secrets/job_reco_key_local').read_bytes()
    require(bool(key.strip()), 'Local recommendation key is empty.')
    secret = '/opt/dreamcatch/secrets/job_reco_key'
    try:
        with server.sftp.open(secret, 'rb') as f:
            require(f.read() == key, 'Server has a different recommendation key; refusing overwrite.')
    except FileNotFoundError:
        with server.sftp.open(secret + '.release-tmp', 'wb') as f:
            f.write(key)
        server.run('chown 10001:10001 ' + secret + '.release-tmp && chmod 400 ' + secret +
                   '.release-tmp && mv -n ' + secret + '.release-tmp ' + secret)
        with server.sftp.open(secret, 'rb') as f:
            require(f.read() == key, 'Recommendation secret changed concurrently.')
    server.run('mkdir -p ' + server.remote + ' && chmod 700 ' + server.remote)
    with server.sftp.open(server.remote + '/job-reco-compose.before', 'w') as f:
        f.write(old)
    server.sftp.chmod(server.remote + '/job-reco-compose.before', 0o600)
    with server.sftp.open(path + '.job-reco-tmp', 'w') as f:
        f.write(candidate)
    server.run('chmod --reference=' + path + ' ' + path + '.job-reco-tmp && cd /opt/dreamcatch && '
               'docker compose -f compose.yaml.job-reco-tmp -f compose.chatbot.yaml config --quiet')
    require(server.text(path) == old, 'Concurrent compose update; candidate not activated.')
    server.run('mv ' + path + '.job-reco-tmp ' + path)
    write(server.path / 'job-reco-configuration.json', {'configured': True,
        'secretFile': secret, 'endpoint': 'https://wsu.deepi.kr/v1/recommendations',
        'runningServicesChanged': False})
    print('Recommendation secret wired; services remain unchanged until deployment.')
