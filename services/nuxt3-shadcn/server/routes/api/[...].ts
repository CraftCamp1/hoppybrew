/**
 * Same-origin API proxy - development server and legacy frontend image only.
 *
 * In production HoppyBrew is one container: FastAPI serves `/api/**` and the
 * generated SPA on the same port, so nothing proxies anything (#377, see
 * services/backend/asgi.py). A static build contains no server code, so this
 * route is not part of the shipped app image at all.
 *
 * It still matters in two places: `nuxt dev`, where it gives the dev server the
 * same same-origin `/api` the app has in production, and the standalone
 * frontend image, which is published until the live deployment has moved to
 * the one-app image.
 *
 * The browser calls the API at a relative `/api/**` path (same origin as the
 * page), and this Nitro route forwards the request to the backend. Keeping the
 * API same-origin means the app works identically over plain HTTP (e.g.
 * http://host:3020) and HTTPS (e.g. https://hoppybrew.example.com) with no
 * mixed-content blocking and no CORS configuration.
 *
 * The upstream target is read at *runtime* from NUXT_PUBLIC_API_URL (the
 * internal backend URL, e.g. http://hoppybrew-backend:8000). This is why a
 * server route is used instead of a compiled `routeRules` proxy, whose target
 * is baked in at build time.
 *
 * The backend mounts its routes under `/api/**`, so the incoming path
 * (event.path, already including `/api/...` and the query string) is forwarded
 * verbatim.
 */
import { proxyRequest } from 'h3'

export default defineEventHandler((event) => {
  const target = process.env.NUXT_PUBLIC_API_URL || 'http://localhost:8000'
  return proxyRequest(event, `${target}${event.path}`)
})
