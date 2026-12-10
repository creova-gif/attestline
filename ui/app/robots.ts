import type { MetadataRoute } from "next";

export const dynamic = "force-static";

const SITE_URL = "https://attestline-app.vercel.app";

export default function robots(): MetadataRoute.Robots {
  return {
    rules: {
      userAgent: "*",
      allow: "/",
      disallow: ["/workspace", "/api/"],
    },
    sitemap: `${SITE_URL}/sitemap.xml`,
  };
}
