"""상담 신청 동의서 기록(146) — 신청과 함께 저장되고, 서식·버전·응답이 맞아야 하며, 고칠 수 없다."""
from uuid import uuid4

import pytest

from test_api import consent, headers, request_body


def post(client, body):
    return client.post('/api/v1/counsel-requests', headers={**headers('chaewon'), 'Idempotency-Key': str(uuid4())}, json=body)


# 학생 심리상담 신청이 없어져(2026-12-15, 207) 심리 동의서 저장 시험은 뺐다 — 학생의 심리 신청은 403 이다.
@pytest.mark.parametrize('change,status', [
    ({'consent': None}, 422),
    ({'consent': consent('PSYCH')}, 422),
    ({'consent': {**consent(), 'answers': {'privacy': 'yes', 'uid': 'no', 'notice': 'yes'}}}, 422),
    ({'consent': {**consent(), 'answers': {'privacy': 'yes', 'uid': 'yes'}}}, 422),
    ({'consent': {**consent(), 'version': '2000-01-01'}}, 409),
])
def test_request_without_valid_consent_is_refused(client, change, status):
    body = {**request_body(30), **change}
    if body['consent'] is None:
        del body['consent']
    response = post(client, body)
    assert response.status_code == status, response.text
