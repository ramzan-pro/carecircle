import type { MetadataRoute } from "next";

export default function manifest(): MetadataRoute.Manifest {
  return {
    name: "CareCircle – Family Health Companion",
    short_name: "CareCircle",
    description: "Family health records, discussion points for doctor visits, food guidance and reminders.",
    start_url: "/",
    display: "standalone",
    background_color: "#f5f7f9",
    theme_color: "#1f7a6d",
    icons: [
      { src: "/icon-192.png", sizes: "192x192", type: "image/png" },
      { src: "/icon-512.png", sizes: "512x512", type: "image/png" },
      { src: "/icon-maskable-512.png", sizes: "512x512", type: "image/png", purpose: "maskable" },
    ],
  };
}
