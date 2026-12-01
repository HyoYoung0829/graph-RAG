import type { RagDataSource } from "./data-source";
import { sampleDataSource } from "./sample-data-source";

export type { DemoScenario, DocumentDetail, CorpusOverview, RagDataSource, RequestOptions } from "./data-source";
export { DataSourceError } from "./data-source";

/**
 * 화면이 사용할 데이터 접근 구현.
 *
 * 백엔드 API 계약이 확정되면 같은 인터페이스(RagDataSource)를 구현한 API 클라이언트를 추가하고
 * 여기서 선택한다. 그 전까지는 예시 데이터만 사용하며, 화면에 예시 데이터임을 표시한다.
 */
export const dataSource: RagDataSource = sampleDataSource;

export const isSampleData = dataSource.kind === "sample";
