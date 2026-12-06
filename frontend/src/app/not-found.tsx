import Link from "next/link";

export default function NotFound() {
  return (
    <div className="mx-auto max-w-xl py-10">
      <h1 className="text-xl font-semibold">페이지를 찾을 수 없습니다</h1>
      <p className="mt-2 text-sm text-ink-muted">주소가 바뀌었거나 없는 화면입니다.</p>
      <Link href="/" className="mt-4 inline-block text-sm font-medium text-action underline underline-offset-2">질문 비교 화면으로 이동</Link>
    </div>
  );
}
