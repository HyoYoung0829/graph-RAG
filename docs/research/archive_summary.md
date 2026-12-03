# 철도 보고서 전체 원본 보관

2026-12-02에 [공식 철도사고조사보고서 게시판](https://araib.molit.go.kr/USR/BORD0201/m_34513/LST.jsp)의 158개 게시물과 첨부 PDF 158개를 확보했다. 게시물마다 첨부파일은 1개였다. PDF는 총 673,497,041바이트, 7,164쪽이며 파일 해시는 모두 달랐다. 158개 파일 모두 PDF 리더에서 열렸다.

Supabase의 비공개 `Graph-RAG` 버킷에 `reports/{게시물ID}/{SHA-256}.pdf` 경로로 적재했다. 각 원격 파일을 다시 다운로드해 SHA-256을 대조했다. 완료 후 공식 목록을 다시 읽어 수집 목록과 비교했고, 원격 보고서 폴더 158개도 게시물 ID 집합과 일치했다.

[전체 목록](full_archive_inventory.csv)은 원문 주소, 첨부파일 주소, 파일명, 크기, 해시, Storage 경로와 검증 시각을 기록한다. 원본은 로컬 `data/raw/archive/`에도 보관한다. 상세 실행 상태는 `data/processed/railway_archive.json`과 버킷의 `manifests/railway_archive.json`에 있다. 원격 실행 목록도 로컬 실행 목록과 해시가 일치했다.

재실행 명령은 다음과 같다. 루트 `.env`의 서버용 키를 사용하며 파일은 Git에서 제외된다.

```powershell
uv run --with requests --with truststore --with beautifulsoup4 python -u docs/research/archive_reports.py
```

현재 공개 게시판에 노출된 158개 게시물을 수집 범위로 삼았다. 별도 사고안전정보 게시판의 사례집은 이번 적재 목록에 포함되지 않는다. 파일 확보와 원격 바이트 일치를 확인했으며, 전체 문서의 내용 검토와 OCR은 이후 작업이다.
