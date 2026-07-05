/** @type {import('next').NextConfig} */
const nextConfig = {
  // Lets a second dev server run against its own build dir (two `next dev`
  // on one .next corrupt chunks).
  distDir: process.env.NEXT_DIST_DIR || ".next",
};

export default nextConfig;
