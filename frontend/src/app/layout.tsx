import type { Metadata, Viewport } from "next";
import localFont from "next/font/local";

import { DemoScenarioProvider } from "@/components/demo-scenario";
import { SiteSidebar, SiteTopBar } from "@/components/site-header";

import "./globals.css";

// Pretendard(OFL)를 패키지에서 직접 불러와 Docker 빌드에도 외부 요청이 없다.
const pretendard = localFont({
  src: "../../node_modules/pretendard/dist/web/variable/woff2/PretendardVariable.woff2",
  variable: "--font-pretendard",
  weight: "45 920",
  display: "swap",
});

export const metadata: Metadata = {
  title: { default: "Rail Record Lens · 철도사고 기록 비교 검토", template: "%s · Rail Record Lens" },
  description: "철도사고 조사보고서에 대한 한국어 질문에 기준선 검색과 GraphRAG의 답변·근거를 비교합니다.",
};

export const viewport: Viewport = {
  themeColor: "#ffffff",
};

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="ko" className={pretendard.variable}>
      <body className="min-h-dvh">
        <DemoScenarioProvider>
          <div className="flex min-h-dvh">
            <SiteSidebar />
            <div className="min-w-0 flex-1">
              <SiteTopBar />
              <main id="main" tabIndex={-1} className="mx-auto w-full max-w-[84rem] px-4 pb-20 pt-6 outline-none sm:px-6 lg:px-10 lg:pt-10">
                {children}
              </main>
            </div>
          </div>
        </DemoScenarioProvider>
      </body>
    </html>
  );
}
