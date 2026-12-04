import type { NextConfig } from "next";

const nextConfig: NextConfig = {
  // Docker 이미지에서 node_modules 없이 실행할 수 있도록 독립 실행 결과물을 만든다.
  output: "standalone",
  devIndicators: false,
  turbopack: {
    root: process.cwd(),
  },
};

export default nextConfig;
