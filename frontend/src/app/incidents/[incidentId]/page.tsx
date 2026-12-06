import type { Metadata } from "next";

import { IncidentDetailView } from "@/features/knowledge/incident-detail";

export const metadata: Metadata = { title: "사고 상세" };

export default async function IncidentPage({ params }: { params: Promise<{ incidentId: string }> }) {
  const { incidentId } = await params;
  return <IncidentDetailView id={decodeURIComponent(incidentId)} />;
}
