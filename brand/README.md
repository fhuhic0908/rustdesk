# 5pd의 원격지원 (RustDesk 브랜드 빌드)

- `brand.json` : 서버 주소, 키, 앱 이름 설정
- `assets/` : 로고에서 만든 아이콘
- `apply_brand.py` : 빌드 직전에 소스에 브랜딩을 적용 (원본 파일은 저장소에서 수정하지 않음)
- `make_workflow.py` : 원본 `flutter-build.yml`에서 `brand-build.yml`(Windows x64 + macOS)을 생성

빌드: GitHub > Actions > "Build 5pd Remote" > Run workflow.
결과물은 Releases의 `5pd-remote` 태그에 올라갑니다.

원본(RustDesk) 업데이트를 받은 뒤에는 `python3 brand/make_workflow.py`로 워크플로를 다시 생성하세요.
이 프로젝트는 AGPL-3.0인 RustDesk를 수정한 것으로, 소스는 이 저장소에 공개되어 있습니다.
