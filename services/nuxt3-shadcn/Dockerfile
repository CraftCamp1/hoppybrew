# =============================================================================
# HoppyBrew Frontend Dockerfile - Multi-stage build
# =============================================================================

# -----------------------------------------------------------------------------
# Stage 1: Builder - Install dependencies and build application
# -----------------------------------------------------------------------------
FROM node:22-alpine AS builder

WORKDIR /app

# Copy package files for dependency installation
COPY package.json yarn.lock ./

# Install dependencies with the same resolver + lockfile CI uses
RUN corepack enable && yarn install --frozen-lockfile

# Copy source code
COPY . .

# Allow API base URL to be injected at build time
ARG API_URL=http://localhost:8000
ENV NUXT_PUBLIC_API_URL=$API_URL

# Build identity (surfaced in the UI version badge); changes every deploy
ARG GIT_SHA=""
ARG BUILD_DATE=""
ENV NUXT_PUBLIC_GIT_SHA=$GIT_SHA
ENV NUXT_PUBLIC_BUILD_DATE=$BUILD_DATE

# Build the Nuxt application
RUN yarn run build

# -----------------------------------------------------------------------------
# Stage 2: Production - Minimal runtime image
# -----------------------------------------------------------------------------
FROM node:22-alpine AS production

# Install curl for health checks
RUN apk add --no-cache curl

# Create non-root user for security
RUN addgroup -S app && adduser -S app -G app

WORKDIR /app

# Copy built application from builder stage
COPY --from=builder --chown=app:app /app/.output .output
COPY --from=builder --chown=app:app /app/package.json package.json

# Switch to non-root user
USER app

# Expose the port
EXPOSE 3000

# Health check
HEALTHCHECK --interval=30s --timeout=10s --retries=3 --start-period=60s \
    CMD curl -f http://localhost:3000/health || exit 1

# Production command
CMD ["node", ".output/server/index.mjs"]
