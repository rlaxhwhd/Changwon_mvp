from pathlib import Path
from typing import Literal

from pydantic import Field, SecretStr, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="DC_", env_file=".env", extra="ignore")
    db_host: str = "127.0.0.1"
    db_port: int = 15432
    db_name: str = "dreamcatch"
    db_user: str = "dc_app"
    db_password: str = ""
    db_password_file: str | None = None
    environment: str = "development"
    development_identity: bool = True
    development_token_file: str | None = None
    demo_password_file: str | None = None
    demo_session_key_file: str | None = None
    # 업로드 파일의 바이트 정본. 웹루트 밖의 관리 볼륨이며 정적 서빙하지 않는다
    # (DB.md #41). 다운로드는 API 가 소유·범위를 확인한 뒤 스트리밍한다.
    # ⚠ DB 백업에 포함되지 않는다 — 별도 백업이 필요하다.
    file_root: str = "var/files"
    file_max_bytes: int = 10 * 1024 * 1024
    roadmap_provider: Literal['disabled', 'openai-compatible', 'fixture', 'development-template', 'local-rag'] = 'disabled'
    roadmap_api_url: str = 'https://api.openai.com/v1/chat/completions'
    roadmap_model: str = ''
    roadmap_api_key: SecretStr = SecretStr('')
    roadmap_api_key_file: str | None = None
    roadmap_timeout_seconds: float = Field(default=45, ge=1, le=60)
    chatbot_enabled: bool = False
    chatbot_api_url: str = 'http://llm-tunnel:11435/v1/chat/completions'
    chatbot_api_host_header: str = ''
    chatbot_model: str = 'qwen3.8-27b-chat'
    chatbot_searxng_url: str = 'http://searxng:8080'
    chatbot_timeout_seconds: float = Field(default=120, ge=10, le=180)
    rag_enabled: bool = False
    rag_url: str = 'http://rag:8090'
    rag_key_file: str | None = None
    hrtest_key_file: str | None = None
    # DeepResume 외부 연동(docs/Deep_API_v7.xlsx). 키 파일이 없으면 연동은 꺼진다.
    deep_key_file: str | None = None
    deep_api_url: str = 'https://testapi.deepresume.kr'
    deep_school_code: str = 'changwon.ac.kr'
    # 고용24 채용정보(210L01) 인증키 파일 — 대학일자리플러스센터 공채속보(work24.py). 없으면 그 목록만 503.
    work24_job_key_file: str | None = None
    # AI 맞춤채용 외부 추천 API(job_recommendations.py) — X-API-Key 파일. 없으면 그 화면만 503.
    job_reco_key_file: str | None = None
    job_reco_api_url: str = 'https://wsu.deepi.kr/v1/recommendations'
    # 학사 증명사진 서버(0025). 파일명(학사 뷰 photo)을 뒤에 붙여 서버가 받아 권한 검사 뒤 내려준다.
    # 빈 문자열이면 사진 기능이 꺼진다(photoUrl=null, 사진 엔드포인트 404) — 서버가 이 주소에 못 닿을 때 끈다.
    academic_photo_base_url: str = 'http://chains.changwon.ac.kr/onestop/haksa/photo/'

    @field_validator('academic_photo_base_url')
    @classmethod
    def _photo_base(cls, value):
        # 경로가 붙는 사고를 막는다 — http(s) 로 시작하고 / 로 끝나며 쿼리·조각이 없어야 한다.
        if value and (not value.startswith(('http://', 'https://')) or not value.endswith('/')
                      or '?' in value or '#' in value):
            raise ValueError('academic_photo_base_url 은 http(s)://… 로 시작하고 / 로 끝나야 하며 ?·# 를 쓸 수 없습니다.')
        return value

    def connection_kwargs(self) -> dict:
        password = self.db_password
        if self.db_password_file:
            password = Path(self.db_password_file).read_text().strip()
        return dict(host=self.db_host, port=self.db_port, dbname=self.db_name,
                    user=self.db_user, password=password, connect_timeout=5,
                    application_name="dreamcatch-api")


settings = Settings()
