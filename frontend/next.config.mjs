// Static export in production (served by FastAPI from frontend/out); /api is proxied to FastAPI in development.
const dev = process.env.NODE_ENV === 'development';
const config = { trailingSlash: true, images: { unoptimized: true } };
if (dev) config.rewrites = async () => [{ source: '/api/:path*', destination: 'http://127.0.0.1:8000/api/:path*' }];
else config.output = 'export';
export default config;
