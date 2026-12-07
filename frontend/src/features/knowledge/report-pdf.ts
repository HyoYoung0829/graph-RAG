/** 원문 PDF 보기에 쓰는 순수 함수. 화면(report-reader.tsx)과 시험이 함께 쓴다. */

/** 브라우저 내장 PDF 뷰어로 N쪽을 여는 주소. 쪽이 없거나 범위를 벗어나면 1쪽(또는 마지막 쪽). */
export function pdfPageSrc(url: string, page: number | null | undefined, pageCount?: number | null): string {
  let target = Number.isFinite(page) && page! >= 1 ? Math.floor(page!) : 1;
  if (pageCount && target > pageCount) target = pageCount;
  return `${url.split("#")[0]}#page=${target}`;
}

/** Storage가 서명 URL을 거절한 응답인가(만료·잘못된 토큰). 이때는 서명 URL을 새로 받아 다시 시도한다. */
export function isExpiredSignature(status: number): boolean {
  return status === 400 || status === 401 || status === 403;
}
