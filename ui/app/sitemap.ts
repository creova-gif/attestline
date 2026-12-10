import type { MetadataRoute } from "next";

export const dynamic = "force-static";

const SITE_URL = "https://attestline-app.vercel.app";

export default function sitemap(): MetadataRoute.Sitemap {
  const routes: { path: string; changeFrequency: "weekly" | "monthly"; priority: number }[] = [
    { path: "", changeFrequency: "weekly", priority: 1 },
    { path: "/docs", changeFrequency: "weekly", priority: 0.9 },
    { path: "/docs/cli", changeFrequency: "weekly", priority: 0.8 },
    { path: "/docs/contracts", changeFrequency: "monthly", priority: 0.7 },
    { path: "/changelog", changeFrequency: "weekly", priority: 0.7 },
    { path: "/compare", changeFrequency: "monthly", priority: 0.6 },
    { path: "/security", changeFrequency: "monthly", priority: 0.5 },
    { path: "/enterprise", changeFrequency: "monthly", priority: 0.6 },
  ];
  return routes.map(({ path, changeFrequency, priority }) => ({
    url: `${SITE_URL}${path}`,
    changeFrequency,
    priority,
  }));
}
